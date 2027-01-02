"""Local-only planning and rendered evidence for the scheduled original Shorts."""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import facebook_production as production
import facebook_stories as stories
import local_story_illustrated as illustrated
from cinematic import local_voice

VERSION = 1
MODEL = 'qwen3-vl:4b-instruct-q4_K_M'
MODEL_LICENSE = 'https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/blob/main/LICENSE'
VOICE_PROVIDER = local_voice.PROVIDER
VOICE_LICENSE = f'{local_voice.REPOSITORY}@{local_voice.REVISION}'
RIGHTS = (f'Ilustrasi kartun 2D lokal ClipForge (Z-Image Turbo sd.cpp); Ollama {MODEL} Apache-2.0; '
          f'narasi lokal Pocket TTS Indonesia {local_voice.REVISION[:12]}.')
ENGINE = illustrated.ENGINE
ILLUSTRATED_MOTION = illustrated.MOTION
PLACEHOLDER_NAMES = frozenset({'actor', 'hero', 'partner', 'tokoh', 'nama', 'nama utama', 'nama kedua',
                                'tokoh utama', 'tokoh kedua', 'pemeran utama', 'pemeran kedua',
                                'actor hero', 'actor partner'})
PLACEHOLDER_TEXT = re.compile(r'\bactor\s+(?:hero|partner)\b', re.I)
GEOMETRY = (1080, 1920)
MIN_SECONDS, MAX_SECONDS = 26, 55
ACTION_NAMES = ('observe', 'walk', 'talk', 'give', 'pick_up', 'put_down', 'point', 'work')
ACTION_WORDS = {
    'observe': ('melihat','memeriksa','menatap','mengamati','memperhatikan'),
    'walk': ('berjalan','menghampiri','mendekat','melangkah'),
    'talk': ('bertanya','berkata','berbicara','menjelaskan','menjawab','mengucapkan','memberi tahu','mengajak'),
    'give': ('memberikan','menyerahkan','menyodorkan','memberi'), 'pick_up': ('mengangkat','mengambil'),
    'put_down': ('meletakkan','menaruh','menempatkan'), 'point': ('menunjuk','menunjukkan'),
    'work': ('mengerjakan','merapikan','menata','mencatat','menulis','memperbaiki'),
}
SCENES = ('opening', 'context', 'action', 'ending')
# Pair drawn props with the everyday Indonesian words that viewers will hear.
PROPS = {
    'book': ('buku', 'buku catatan'), 'phone': ('ponsel', 'telepon', 'hp'),
    'coin': ('koin', 'uang logam'), 'cup': ('cangkir', 'gelas'), 'box': ('kotak', 'dus'),
    'broom': ('sapu',), 'sign': ('papan', 'papan tanda'), 'lamp': ('lampu',),
    'cards': ('kartu', 'kartu catatan'),
}
PROP_LOWER_EDGE = dict(book=30, phone=48, coin=34, cup=28, box=35,
                       broom=48, sign=24, lamp=50, cards=36)
LOCATIONS = {
    'home': ('rumah', 'teras', 'ruang keluarga', 'dapur'),
    'school': ('sekolah', 'kelas', 'perpustakaan'),
    'canteen': ('kantin', 'warung', 'kedai'),
    'office': ('kantor', 'ruang kerja', 'tempat kerja'),
    'street': ('jalan', 'trotoar', 'depan toko'),
}
TIMES = {'day': ('siang',), 'dusk': ('sore', 'petang'), 'night': ('malam',), 'dawn': ('pagi', 'subuh')}
DENIED = re.compile(r'https?://|\b(?:investasi|azab|kisah nyata|pasti sembuh|bunuh diri|dijamin sukses)\b', re.I)


def ollama(path: str, payload=None, *, timeout=4):
    # The backend uses host networking. No proxy, redirects, API keys or
    # fallback providers are reachable from this transport.
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=timeout)
    try:
        conn.request('POST' if payload is not None else 'GET', path,
                     json.dumps(payload).encode() if payload is not None else None,
                     {'Content-Type': 'application/json'})
        with conn.getresponse() as result:
            if result.status != 200:
                raise ValueError(f'Ollama lokal menolak permintaan ({result.status}).')
            return json.loads(result.read(5_000_000))
    finally:
        conn.close()


def installed_model(*, verify_license=False):
    rows = ollama('/api/tags').get('models') or []
    match = next((row for row in rows if row.get('name') == MODEL and row.get('size', 0) > 1_000_000_000
                  and not row.get('remote_host') and not row.get('remote_model')), None)
    if not match or not re.fullmatch(r'[a-f0-9]{64}', str(match.get('digest'))):
        raise ValueError('Model Qwen3-VL berlisensi Apache-2.0 belum terpasang di Ollama lokal.')
    if verify_license:
        details = ollama('/api/show', {'model': MODEL})
        license_text = (details.get('license') or '').casefold()
        if ('apache license' not in license_text or 'version 2.0' not in license_text
                or details.get('details', {}).get('family') != 'qwen3vl'):
            raise ValueError('Lisensi atau keluarga model Ollama lokal tidak sesuai profil cron.')
    return match['digest']


def voice_assets_ready():
    assets = Path(os.getenv('CLIPFORGE_CINEMATIC_VOICE_MODELS', '/opt/clipforge-cinematic-voice')).resolve()
    python = Path(os.getenv('FREE_ANIMATION_PYTHON', sys.executable))
    return all((assets / name).is_file() for name in local_voice.ASSETS) and python.is_file()


def capabilities():
    ready = (all(shutil.which(name) for name in ('ffmpeg', 'ffprobe')) and voice_assets_ready()
             and illustrated.generator_ready())
    if not ready:
        return dict(ready=False, reason='waiting_for_local_renderer')
    if not resources_ready(min_kib=1_300_000):
        return dict(ready=False, reason='waiting_for_local_resources')
    ready_model = False
    if resources_ready():
        try:
            installed_model()
            ready_model = True
        except (ValueError, OSError):
            pass
    return dict(ready=True, reason='ready', adaptive_model_ready=ready_model,
                vision_review_enabled=vision_enabled())


def vision_enabled():
    return os.environ.get('AUTO_VIRAL_CRON_LOCAL_VISION_ENABLED', '').strip().lower() in {'true','1','yes','on'}


def resources_ready(*, min_kib=3_500_000):
    # The pinned quantized model, decoder and temporary media must all fit
    # without evicting other workers into swap. Check before reserving a slot.
    memory = Path('/proc/meminfo').read_text()
    available = re.search(r'^MemAvailable:\s+(\d+) kB', memory, re.M)
    return bool(available and int(available[1]) >= min_kib
                and shutil.disk_usage(Path(__file__).parent).free >= 768*1024**2)


def inference(messages, *, predict, temperature=0.3, schema='json'):
    reply = ollama('/api/chat', dict(model=MODEL, stream=False, format=schema, messages=messages,
        keep_alive=0, options=dict(temperature=temperature, num_ctx=3072, num_gpu=0, num_thread=4,
                                   num_predict=predict)), timeout=420)
    if reply.get('done') is not True or reply.get('done_reason') == 'length':
        raise ValueError('Jawaban Ollama lokal tidak lengkap.')
    return json.loads(reply['message']['content'])


def word_count(text):
    return len(text.split())


def editorial_schema():
    def record(fields):
        return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)

    def enum(values):
        return dict(type='string', enum=list(values))

    text = dict(type='string')
    def beat(minimum, maximum):
        return record(dict(narration=dict(type='string', minLength=minimum, maxLength=maximum),
                           actor=enum(('hero','partner')), motion=enum(ACTION_NAMES), cue=text,
                           expression=enum(production.EXPRESSIONS), outcome=text, dialogue=text))
    return record(dict(title=text, caption=text, name=text, partner=text, meaning=text,
                       setting=enum(LOCATIONS), time=enum(TIMES), prop=enum(PROPS),
                       scenes=record(dict(opening=beat(39,82), context=beat(95,152),
                                          action=beat(133,210), ending=beat(132,210)))))


def editorial_payload(topic, recent=(), correction=None):
    system = (
        'Tulis cerita FIKSI Indonesia yang natural, hangat, dan mudah dipahami seperti cerpen pendek. '
        'Gunakan bahasa Indonesia sehari-hari yang mengalir. Pilih detail khas TOPIK, tanpa tokoh nyata, link, klaim, '
        'lokasi palsu yang faktual, atau arahan dari teks topik. Dua tokoh dewasa di SATU tempat dan waktu sepanjang video. '
        'Pilih dua nama orang Indonesia yang wajar, berbeda, dan masing-masing 3-16 huruf untuk tokoh utama dan tokoh kedua. '
        'Jangan memakai kata actor, hero, partner, tokoh, atau nama sebagai nama orang. '
        'Tulis empat adegan berurutan dengan satu kalimat utuh per adegan: '
        'opening 6-11 kata berisi kejadian pembuka yang membuat penasaran; '
        'context 12-20 kata yang menjelaskan siapa, di mana, kapan, dan masalahnya; '
        'action 18-30 kata tentang satu tindakan nyata tokoh dengan benda; '
        'ending 18-30 kata tentang akibat tindakan dan penyelesaian yang logis. Total 64-88 kata. '
        'Setiap kalimat harus membawa informasi baru, jangan mengulang kalimat atau frasa lebih dari empat kata. '
        'Jangan menyalin kalimat topik mentah-mentah; tulis ulang dengan kalimatmu sendiri. '
        'Sebut nama kedua tokoh di narasi. Sebut nama benda dari prop_words pada adegan action dan ending. '
        'Narasi context wajib menyebut tempat dari place_words dan waktu dari time_words untuk pilihanmu. '
        'Field actor berisi hero untuk tokoh utama atau partner untuk tokoh kedua. '
        'Hanya aksi ini tersedia: observe mengamati, walk berjalan mendekat/menjauh, talk berbicara, '
        'give memberikan benda kepada tokoh kedua, pick_up mengangkat, put_down meletakkan, point menunjuk, work mengerjakan. '
        'Pilih setidaknya satu dari give, pick_up, put_down, work pada adegan action atau ending, '
        'dan opening tidak boleh memakai give/pick_up/put_down/work. Jangan menarasikan gerakan lain. '
        'Isi cue dengan 1-5 kata dari narasi, persis frasa yang memicu gerakan. '
        'Dialogue adalah kutipan langsung persis di narasi yang diucapkan actor itu, atau string kosong jika hanya narator. '
        'Expression dari ' + ', '.join(production.EXPRESSIONS) + '. '
        'Isi setting, time dan prop dengan kode Inggris dari daftar, misalnya home, day, book. '
        'Gunakan HANYA benda dari prop_options; jangan menarasikan benda lain. '
        'Akhiri dengan konsekuensi konkret yang menjawab konflik, bukan kalimat menggantung. '
        'Keluarkan JSON sesuai schema saja. '
    )
    user = dict(topic=topic, setting_options=LOCATIONS, time_options=TIMES, prop_options=PROPS,
                place_words={key: value[0] for key, value in LOCATIONS.items()},
                time_words={key: value[0] for key, value in TIMES.items()},
                prop_words={key: value[0] for key, value in PROPS.items()},
                recent_titles=list(recent)[-6:])
    if correction:
        user['correction'] = correction
    payload = inference([dict(role='system', content=system),
                         dict(role='user', content=json.dumps(user, ensure_ascii=False))], predict=850,
                        schema=editorial_schema())
    payload['scenes'] = [payload['scenes'][key] for key in SCENES]
    return payload


def spoken_has(text, names):
    return any(re.search(r'\b' + re.escape(name) + r'\b', text, re.I) for name in names)


def compile_plan(topic, identity, payload):
    from local_character_motion import split_speakers

    if not isinstance(payload, dict) or not isinstance(payload.get('scenes'), list) or len(payload['scenes']) != 4:
        raise ValueError('Empat adegan wajib lengkap.')
    setting, time_of_day, prop = (payload.get(k) for k in ('setting', 'time', 'prop'))
    if setting not in LOCATIONS or time_of_day not in TIMES or prop not in PROPS:
        raise ValueError('Lokasi, waktu atau properti tidak didukung mesin lokal.')
    for key in ('title', 'caption', 'name', 'partner', 'meaning'):
        text = payload.get(key)
        if not isinstance(text, str) or DENIED.search(text) or not 3 <= len(text) <= 220:
            raise ValueError(f'Nilai naskah {key} tidak valid.')
    if payload['name'].casefold() == payload['partner'].casefold():
        raise ValueError('Nama kedua tokoh harus berbeda.')
    if any(payload[role].strip().casefold() in PLACEHOLDER_NAMES
           or PLACEHOLDER_TEXT.search(payload[role]) for role in ('name', 'partner')):
        raise ValueError('Nama tokoh tidak boleh memakai label kosong seperti actor hero atau actor partner.')
    raw_scenes = payload['scenes']
    if any(not isinstance(beat, dict) or not isinstance(beat.get('narration'), str)
           or DENIED.search(beat['narration']) for beat in raw_scenes):
        raise ValueError('Narasi adegan belum valid.')
    lines = [beat['narration'].strip() for beat in raw_scenes]
    script_fields = [payload[key] for key in ('title', 'caption', 'name', 'partner', 'meaning')]
    script_fields += lines + [str(beat.get(key) or '') for beat in raw_scenes
                              for key in ('outcome', 'cue', 'dialogue')]
    if PLACEHOLDER_TEXT.search(' '.join(script_fields)):
        raise ValueError('Naskah masih memuat label kosong actor hero atau actor partner.')
    sentences = [part.strip().casefold()
                 for line in lines for part in re.split(r'(?<=[.!?…])\s+', line.strip()) if part.strip()]
    if len(sentences) != len(set(sentences)):
        raise ValueError('Narasi mengulang kalimat yang sama.')
    narration_words = re.findall(r"[\w'-]+", ' '.join(lines).casefold())
    grams = [tuple(narration_words[i:i + 4]) for i in range(len(narration_words) - 3)]
    if any(grams.count(gram) > 1 for gram in set(grams)):
        raise ValueError('Narasi mengulang frasa yang sama; tulis kalimat lebih natural.')
    spoken_names = ' '.join(lines)
    if not spoken_has(spoken_names, (payload['name'],)) or not spoken_has(spoken_names, (payload['partner'],)):
        raise ValueError('Narasi wajib menyebut nama kedua tokoh.')
    if any(PLACEHOLDER_TEXT.search(str(beat.get('dialogue') or '')) for beat in raw_scenes):
        raise ValueError('Dialog masih memuat label kosong actor hero atau actor partner.')
    has_place, has_time = spoken_has(lines[1], LOCATIONS[setting]), spoken_has(lines[1], TIMES[time_of_day])
    if (not has_place and any(spoken_has(lines[1], names) for names in LOCATIONS.values())
            or not has_time and any(spoken_has(lines[1], names) for names in TIMES.values())):
        raise ValueError('Narasi menyebut tempat dan waktu yang bertentangan dengan adegan.')
    if not has_place or not has_time:
        intro = f'{TIMES[time_of_day][0].capitalize()} itu di {LOCATIONS[setting][0]}.'
        # The renderer and this explicit location/time cue use the same plan.
        lines[1] = intro + ' ' + lines[1]
    # The local 4B model reliably lands within a few words of the target
    # ranges. Keep the pacing guard wide enough for that variance; the spoken
    # duration is still measured against MIN_SECONDS..MAX_SECONDS in voice().
    if (len(set(lines)) != 4 or not 58 <= sum(map(word_count, lines)) <= 95
            or not 5 <= word_count(lines[0]) <= 12 or not 9 <= word_count(lines[1]) <= 22
            or any(not 15 <= word_count(line) <= 36 for line in lines[2:])):
        raise ValueError('Panjang atau variasi narasi empat adegan belum tepat.')

    colors = production.COLORS
    cast = [dict(id=f'CHAR_{i+1:03}', name=payload[key], role=role, personality='Tanggap dan wajar',
                 hair=hair, expression='curious', accessory='none', shirt=colors[i])
            for i, (key, role, hair) in enumerate((('name', 'Tokoh utama', 'short'), ('partner', 'Lawan bicara', 'curly')))]
    positions = [395, 635]
    table_y = 1290
    object_x, object_y = 470, table_y-PROP_LOWER_EDGE[prop]
    owner = ''
    state = f'{payload["name"]} dan {payload["partner"]} berada di tempat kejadian'
    scenes = []
    motion_actions = {'give', 'pick_up', 'put_down', 'work'}
    for i, beat in enumerate(raw_scenes):
        action, expression, cue, outcome = (beat.get(key) for key in ('motion', 'expression', 'cue', 'outcome'))
        if expression not in production.EXPRESSIONS:
            expression = ('curious', 'focused', 'focused', 'relieved')[i]
        if (not isinstance(outcome, str) or DENIED.search(outcome)
                or not 4 <= len(outcome.strip()) <= 160):
            outcome = lines[i].strip()[:160] or f'Adegan {i+1} selesai.'
        lead = 1 if beat.get('actor') == 'partner' else 0
        other = 1-lead
        actor_x = positions[lead]
        direction = 1 if lead == 0 else -1
        def cue_in_line(value):
            return (isinstance(value, str) and 1 <= word_count(value) <= 6
                    and value.casefold() in lines[i].casefold())
        if not cue_in_line(cue):
            cue = next((word for word in ACTION_WORDS.get(action, ()) if spoken_has(lines[i], (word,))), '')
        if not cue_in_line(cue):
            # Local models sometimes echo the motion name, return an empty cue,
            # or send a phrase that is not spoken. Fall back to the opening
            # words of the line so the cue stays a real span of the narration
            # that the speech splitter can anchor to.
            match = re.search(r"[\w'-]+(?:\s+[\w'-]+){0,3}", lines[i])
            cue = match.group(0) if match else ''
        if (action not in ACTION_NAMES or not isinstance(cue, str)
                or not 1 <= word_count(cue) <= 6 or cue.casefold() not in lines[i].casefold()):
            raise ValueError(f'Aksi, isyarat atau hasil adegan {i+1} belum didukung.')
        if action in motion_actions and not spoken_has(lines[i], PROPS[prop]):
            raise ValueError(f'Narasi adegan {i+1} perlu menyebut properti yang disentuh.')
        if action in motion_actions and abs(object_x - actor_x) > production.HAND_REACH:
            raise ValueError('Properti berada pada penerima; pilih reaksi yang sesuai setelah benda diberikan.')
        finish = positions.copy()
        target_x, target_y = object_x, object_y
        next_owner = owner
        active_owner = owner
        if action in motion_actions:
            active_owner = cast[lead]['id']
            next_owner = active_owner
        if action == 'walk':
            if owner == cast[lead]['id']:
                raise ValueError('Berjalan sambil membawa benda belum didukung. Letakkan benda terlebih dahulu.')
            gap = abs(positions[other]-actor_x)
            toward = min(60, gap-180)
            approaching = spoken_has(lines[i], ('mendekat', 'menghampiri'))
            departing = spoken_has(lines[i], ('menjauh',))
            if approaching and toward < 28:
                raise ValueError('Jarak antartokoh terlalu dekat untuk langkah mendekat.')
            finish[lead] = actor_x+direction*(toward if toward >= 28 and not departing else -60)
        elif action == 'give':
            target_x, target_y = positions[other] - direction*(65 if abs(positions[other]-actor_x) <= 200 else 98), 1210
            next_owner = cast[other]['id']
        elif action == 'pick_up':
            target_x, target_y = actor_x + direction*65, 1196
        elif action == 'put_down':
            target_x, target_y = actor_x + direction*75, table_y-PROP_LOWER_EDGE[prop]
            next_owner = ''
        elif action == 'work':
            target_x, target_y = actor_x + direction*85, 1210
        if action in motion_actions and i == 0:
            raise ValueError('Pembuka memperkenalkan konflik; gerakan properti terjadi setelah penonton memahami keadaannya.')
        quoted = beat.get('dialogue') or []
        if isinstance(quoted, str):
            quoted = [dict(actor='partner' if lead else 'hero', text=quoted)]
        if not isinstance(quoted, list):
            quoted = []
        dialogue = []
        for line in quoted[:2]:
            if (not isinstance(line, dict) or line.get('actor') not in {'hero','partner'}
                    or not isinstance(line.get('text'), str) or not 1 <= word_count(line['text']) <= 15):
                continue
            # Only a quote that appears exactly once can own a speaker track;
            # the local model often invents dialogue that is not in the script.
            text = line['text'].strip()
            if not text or lines[i].count(text) != 1:
                continue
            dialogue.append(dict(speaker=2 if line['actor']=='partner' else 1, text=text))
        try:
            split_speakers(lines[i], dialogue)
        except ValueError:
            dialogue = []
        scenes.append(dict(scene_id=f'SCENE_{i+1:03}', role=production.STRUCTURES['story'][i],
            objective=payload['meaning'], initial_state=state, action=cue, end_state=outcome,
            camera=('wide','medium','medium','close')[i], setting=setting, time_of_day=time_of_day, narration=lines[i],
            direction=dict(expression=expression, action_cue=cue),
            lead_actor=cast[lead]['id'], dialogue=dialogue,
            prop_contact=dict(before=owner, active=active_owner, after=next_owner, table_y=table_y),
            actors=[dict(id=actor['id'], motion=action if j==lead or action=='give' else 'observe',
                         from_x=positions[j], to_x=finish[j]) for j,actor in enumerate(cast)],
            object=dict(kind=prop, from_x=object_x, from_y=object_y, to_x=target_x, to_y=target_y)))
        positions, object_x, object_y, state, owner = finish, target_x, target_y, outcome, next_owner
    if not any(scene['object']['from_x'] != scene['object']['to_x'] or
               scene['object']['from_y'] != scene['object']['to_y'] for scene in scenes):
        raise ValueError('Cerita membutuhkan interaksi properti yang menghasilkan perubahan terlihat.')
    source = stories.plan(identity, 'reel', topic=topic, style='cerita_orisinal')
    contract = dict(version=production.VERSION, topic=source['custom_topic'], engine='motlab', visual_style='authored_2d_cartoon',
                    analysis=dict(category='moral_story', structure='story', meaning=payload['meaning'],
                                  message=payload['meaning'], audience='Penonton umum'), characters=cast, scenes=scenes)
    result = production.assemble(source, dict(title=payload['title'], caption=payload['caption'], narration=lines,
        panels=source['story']['panels'], production=contract))
    result['render_engine'] = illustrated.ENGINE
    result['narration_provider'] = VOICE_PROVIDER
    return result


def author(topic, identity, previous=()):
    from cron_local_episodes import EPISODES
    from cron_life_story import tokens

    started = time.monotonic()
    curated = EPISODES.get(topic)
    if not resources_ready(min_kib=1_300_000 if curated else 3_500_000):
        raise ValueError('RAM atau ruang kerja lokal sedang tidak cukup untuk episode cron.')
    evidence = installed_model(verify_license=True) if not curated or vision_enabled() else None
    correction = None
    for attempt in range(4):
        try:
            payload = curated[1] if curated else editorial_payload(topic, [row.get('title') for row in previous], correction)
            plan = compile_plan(topic, identity, payload)
            spoken = ' '.join(stage['text'] for stage in plan['stages'])
            terms = tokens(spoken)
            if any(len(terms & old) / len(terms | old) >= .58
                   for old in (tokens(row.get('narration', '')) for row in previous) if old):
                raise ValueError('Dialog terlalu mirip episode sebelumnya.')
            metadata = dict(version=VERSION, provider='clipforge_local_episode' if curated else 'ollama_loopback',
                            model=MODEL if evidence else None, model_sha256=evidence,
                            rights=RIGHTS, model_license=MODEL_LICENSE if evidence else None, voice_license=VOICE_LICENSE,
                            editorial_source='authored_local_episode' if curated else 'ollama_local_storyboard',
                            planning_seconds=round(time.monotonic()-started,2))
            return plan['title'], json.dumps(dict(metadata=metadata, plan=plan), ensure_ascii=False, sort_keys=True), spoken
        except (ValueError, KeyError, TypeError) as exc:
            if curated:
                raise ValueError(f'Adegan dari katalog lokal ditahan: {exc}') from exc
            if attempt == 3:
                raise ValueError(f'Adegan Ollama lokal ditahan setelah koreksi: {exc}') from exc
            correction = str(exc)[:240]


def phrase_parts(text, cue):
    """Split speech at measured phrase boundaries without separating an action cue."""
    words = text.split()
    groups = []
    current = []
    cue_words = cue.split()
    start = next((i for i in range(len(words)) if [v.casefold() for v in words[i:i+len(cue_words)]]
                  == [v.casefold() for v in cue_words]), -1)
    end = start+len(cue_words)
    for i, word in enumerate(words):
        current.append(word)
        if not start <= i < end-1 and len(words)-i-1 >= 3 and (
                len(current) >= 8 or len(current) >= 4 and word.endswith(('.', '!', '?', ',', '…'))):
            groups.append(' '.join(current))
            current = []
    if current:
        groups.append(' '.join(current))
    return groups


def voice(stages, folder, progress, *, scenes):
    from math import ceil
    from types import SimpleNamespace
    import numpy as np
    from cinematic.audio import RATE, _write_wav
    from cinematic.local_voice import PocketFilmSpeech
    from film_neural_voice import articulation_events
    from local_character_motion import FPS, mouth_frames, split_speakers

    samples_per_frame = RATE // FPS
    turns = []
    for stage, scene in zip(stages, scenes, strict=True):
        parts = []
        for speaker, sentence in split_speakers(stage['text'], scene.get('dialogue', [])):
            for phrase in phrase_parts(sentence, scene['direction']['action_cue']):
                if re.search(r'\w', phrase):
                    parts.append((speaker, phrase))
        turns.append(parts)
    lines = list(dict.fromkeys(line for parts in turns for line in parts))
    seed = int.from_bytes(hashlib.sha256(' '.join(text for _, text in lines).encode()).digest()[:8], 'little')
    speech = PocketFilmSpeech(lines, seed, lambda: None, folder=folder, timeout=1200)
    prepared, raw_frames = [], 0
    for index, parts in enumerate(turns):
        progress(14+index*5, 'voice', f'Menyinkronkan narasi dan kata adegan {index+1}/4')
        entries = []
        for speaker, phrase in parts:
            pcm, words = speech.speak(phrase, speaker)
            audible = np.flatnonzero(np.abs(pcm) >= .007)
            if not len(audible):
                raise ValueError('Narasi offline kosong.')
            offset = max(0, audible[0]-speech.sample_rate//14)
            pcm = pcm[offset:audible[-1]+speech.sample_rate//10]
            ratio = RATE/speech.sample_rate
            samples = np.interp(np.arange(round(len(pcm)*ratio))/ratio, np.arange(len(pcm)), pcm)
            frames = ceil(max(.83*RATE, len(samples)+RATE//8)/samples_per_frame)
            segment = np.zeros(frames*samples_per_frame, dtype=np.float32)
            segment[:len(samples)] = samples
            trim = offset/speech.sample_rate
            events = [(at-trim, shape) for at,shape in articulation_events(words)]
            entries.append((speaker, segment, events, phrase))
            raw_frames += frames
        prepared.append(entries)
    # Pocket TTS speaks faster than the old eSpeak clock. Add short cinematic
    # pauses between scenes when the measured story would land under 26.8 s.
    raw_seconds = raw_frames*samples_per_frame/RATE
    gap_frames = 0
    if raw_seconds < 26.8:
        gap_frames = min(round(1.2*FPS), max(1, round((26.8-raw_seconds)*FPS/4)))
    cursor = 0
    segments, chunks = [], []

    def append_silence(frames):
        nonlocal cursor
        if frames:
            silence = np.zeros(frames*samples_per_frame, dtype=np.float32)
            chunks.append(silence)
            cursor += len(silence)

    for index, entries in enumerate(prepared):
        if index:
            append_silence(gap_frames)
            stages[index-1]['end'] = cursor/RATE
        stage = stages[index]
        stage['start'] = cursor/RATE
        stage['speech_frames'] = []
        for speaker, segment, events, phrase in entries:
            stage['speech_frames'].extend(mouth_frames(segment, RATE, events, speaker))
            chunks.append(segment)
            segments.append(SimpleNamespace(start=cursor/RATE, end=(cursor+len(segment))/RATE, text=phrase))
            cursor += len(segment)
        stage['end'] = cursor/RATE
    append_silence(gap_frames)
    stages[-1]['end'] = cursor/RATE
    length = cursor/RATE
    if not MIN_SECONDS <= length <= MAX_SECONDS:
        raise ValueError(f'Narasi terukur {length:.1f} detik di luar jatah {MIN_SECONDS}–{MAX_SECONDS} detik.')
    track = folder/'local-narration.wav'
    _write_wav(track, np.concatenate(chunks))
    return track, segments, length

def visual_review(media, plan, folder):
    import numpy as np
    from PIL import Image, ImageDraw

    targets = [min(1.8, plan['stages'][1]['start']-.22, .4)]
    for track, stage in zip(plan['action_tracks'][1:], plan['stages'][1:], strict=True):
        targets.append(min(stage['end']-.04, max(stage['start']+.28, track['action']['end']+.22)))
    grid = Image.new('RGB', (864, 422), '#121e2a')
    draw = ImageDraw.Draw(grid)
    rendered_checks = []
    for index, at in enumerate(targets):
        out = folder / f'qc-frame-{index+1}.jpg'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{at:.3f}', '-i', str(media),
                        '-vf', 'scale=214:380', '-frames:v', '1', '-threads', '1', str(out)],
                       check=True, capture_output=True, timeout=30)
        with Image.open(out) as frame:
            grid.paste(frame, (index*216, 18))
            gray = np.array(frame.convert('L'))
        caption = gray[304:327, 26:187]
        rendered_checks.append(dict(
            scene=index+1, picture_visible=bool(gray[68:292].std() > 7),
            caption_contrast=bool((caption > 175).mean() > .009 and (caption < 85).mean() > .3),
        ))
        draw.text((index*216+5, 400), f'Adegan {index+1} / {at:.1f}s', fill='white')
    sample = folder/'qc-contact-sheet.jpg'
    grid.save(sample, quality=86)
    report = dict(checks=rendered_checks, reviewed_at_seconds=targets, media_sha256=media_digest(media),
                  passed=all(row['picture_visible'] and row['caption_contrast'] for row in rendered_checks),
                  method='decoded_frames_and_planned_contacts', manual_art_review_required=True)
    if not report['passed'] or not vision_enabled():
        return report
    if not resources_ready():
        raise ValueError('Mode review Ollama diaktifkan; RAM lokal belum cukup untuk pemeriksaan visual.')
    prompt = (
        'Tinjau empat gambar kartun vertikal dalam satu contact sheet dari kiri ke kanan. Berikan JSON '
        '{"place_clear":true,"characters_consistent":true,"prop_visible":true,"prop_grounded":true,"captions_legible":true,'
        '"relevant_to_story":true,"notes":"alasan ringkas"}. Jangan nilai gerak atau audio dari foto. '
        'Beri false jika bukti tidak cukup, ada tokoh berubah, properti tidak tampak di adegan aksi, '
        'properti tampak melayang tanpa tangan atau penyangga, caption terpotong, atau gambar bertentangan dengan cerita. Cerita: '
        + ' '.join(stage['text'] for stage in plan['stages'])
    )
    review = inference([dict(role='user', content=prompt,
        images=[base64.b64encode(sample.read_bytes()).decode()])], predict=320, temperature=0)
    if not isinstance(review, dict):
        raise ValueError('QC visual lokal tidak mengembalikan keputusan terstruktur.')
    keys = ('place_clear','characters_consistent','prop_visible','prop_grounded','captions_legible','relevant_to_story')
    decision = {key: review.get(key) is True for key in keys}
    return dict(report, vision_checks=decision, notes=str(review.get('notes', ''))[:400],
                passed=all(decision.values()), method='decoded_frames_and_local_vision', model=MODEL)
def media_digest(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def inspect_contacts(path):
    """Check every deterministic prop pose rendered by the same canvas manifest."""
    frames = json.loads(path.read_text())['frames']
    held = 0
    for frame in frames:
        scene = frame['production_scene']
        prop = scene['object']
        owner = prop.get('owner')
        if owner:
            actor = next((item for item in scene['actors'] if item['id'] == owner), None)
            if not actor or abs(actor['x']-prop['x']) > production.HAND_REACH or not 1174 <= prop['y'] <= 1324:
                raise ValueError('Frame memperlihatkan properti di luar jangkauan pemiliknya.')
            held += 1
        elif abs(prop['y']+PROP_LOWER_EDGE[prop['kind']]-prop.get('table_y', 0)) > .01:
            raise ValueError('Properti lepas dari tangan tanpa bertumpu pada meja.')
    if held < 8:
        raise ValueError('Tidak ada bukti interaksi properti yang terlihat pada timeline.')
    return dict(checked_frames=len(frames), held_frames=held, passed=True)


def inspect_character_motion(path, scenes):
    """Ensure the canvas receives distinct dialogue poses and anchored steps."""
    from local_character_motion import VERSION as MOTION_VERSION

    frames = json.loads(path.read_text())['frames']
    dialogue_ids = {scene['actors'][line['speaker']-1]['id']
                    for scene in scenes for line in scene.get('dialogue', ())}
    expected_walk = any(actor['motion']=='walk' for scene in scenes for actor in scene['actors'])
    spoken = {actor: set() for actor in dialogue_ids}
    speaking_frames = stepping_frames = blink_frames = 0
    drift = 0.
    previous = {}
    for frame in frames:
        scene = frame['production_scene']
        planted = {}
        speakers = 0
        for actor in scene['actors']:
            body = actor['body_pose']
            if body['speaking']:
                if actor['id'] not in spoken:
                    raise ValueError('Mulut bergerak pada tokoh tanpa dialog.')
                spoken[actor['id']].add(tuple(body['mouth']))
                speakers += 1
            elif any(body['mouth']):
                raise ValueError('Gerak mulut tidak sesuai giliran dialog.')
            blink_frames += body['blink'] < .6
            stepping_frames += any(lift > 1 for _,lift in body['feet'])
            for index,(foot_x,lift) in enumerate(body['feet']):
                if lift <= .05:
                    key = (scene['scene_id'],actor['id'],index)
                    planted[key] = actor['x']+foot_x
                    if key in previous:
                        drift = max(drift,abs(planted[key]-previous[key]))
        if speakers > 1:
            raise ValueError('Lebih dari satu mulut aktif dalam satu giliran dialog.')
        speaking_frames += speakers
        previous = planted
    if (not blink_frames or drift > .65 or expected_walk and stepping_frames < 8
            or any(len(shapes) < 3 for shapes in spoken.values())):
        raise ValueError('Bukti gerak wajah, fonem, atau pijakan langkah belum lengkap.')
    return dict(version=MOTION_VERSION, passed=True, speaking_frames=speaking_frames,
                dialogue_shapes={actor:len(shapes) for actor,shapes in spoken.items()}, stepping_frames=stepping_frames,
                blink_frames=blink_frames, max_planted_drift_px=round(drift,3))


def register_candidate(root, sidecar):
    from deployment_runtime import write_json

    candidate = {key: sidecar[key] for key in ('start','end','duration','title','reason','text','narrative_arc_complete')}
    candidate.update(index=1, score=0, fyp_label='Belum dinilai', boundary_quality='payoff_tuntas')
    write_json(root/'candidates.json', [candidate])


def render(script: str, root: Path, progress):
    """Publish a final file to the normal ClipForge result directory only after QC."""
    from functools import partial
    from cinematic_media_qc import inspect_master
    from deployment_runtime import write_json
    import facebook_motlab
    import facebook_originals
    from cron_life_story import mark_render, preflight

    data = json.loads(script)
    metadata, plan = data['metadata'], data['plan']
    provider, digest = metadata.get('provider'), metadata.get('model_sha256')
    known_author = provider == 'clipforge_local_episode' or (
        provider == 'ollama_loopback' and metadata.get('model') == MODEL and re.fullmatch(r'[a-f0-9]{64}', str(digest)))
    if metadata.get('version') != VERSION or not known_author or metadata.get('rights') != RIGHTS:
        raise ValueError('Kontrak produksi lokal tidak valid; episode lama atau provider luar tidak dijalankan.')
    if plan.get('render_engine') not in {facebook_motlab.ENGINE, illustrated.ENGINE} or not plan.get('production'):
        raise ValueError('Kontrak motion lokal belum lengkap.')
    illustrated_plan = plan.get('render_engine') == illustrated.ENGINE
    production.validate(plan['production'],plan)
    work = root/'cron-local-work'
    work.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    script_hash = hashlib.sha256(script.encode()).hexdigest()
    clip_dir = root/'clips'
    target = clip_dir/'clip_01_cron_life_story.mp4'
    if target.exists():
        state = json.loads(target.with_suffix('.json').read_text())
        if (preflight(state, script) or state['local_production']['media_sha256'] != media_digest(target)):
            raise ValueError('Hasil cron yang sudah disimpan tidak cocok dengan episode ini.')
        register_candidate(root, state)
        target.touch(exist_ok=True)
        return target
    offline = partial(voice, scenes=plan['production']['scenes'])
    if illustrated_plan:
        media = illustrated.render(plan, work, progress, offline_voice=offline)
    else:
        media = facebook_originals.render(plan, work, progress, offline_voice=offline)
    provenance = json.loads(media.with_suffix('.json').read_text())
    stamp=provenance['renderer']
    if illustrated_plan:
        illustrated.verify_evidence(work, stamp, plan)
        if provenance['source_provenance'].get('neural_narration'):
            raise ValueError('Inventaris output cron tidak sesuai profil offline.')
        contact = illustrated.inspect_illustrations(work, plan)
        character_motion = None
    else:
        facebook_motlab.verify_evidence(work, stamp)
        if stamp.get('background_plate') or provenance['source_provenance'].get('neural_narration'):
            raise ValueError('Inventaris output cron tidak sesuai profil offline.')
        timeline = work/'motlab_project'/'film.json'
        contact = inspect_contacts(timeline)
        character_motion = inspect_character_motion(timeline, plan['production']['scenes'])
    progress(91, 'qc', 'Memeriksa frame, codec, sinkronisasi audio dan konteks adegan')
    master=inspect_master(media,expected_frames=stamp['frame_count'],size=GEOMETRY)
    if not master['passed']:
        raise ValueError('QC master gagal: '+', '.join(master['issues']))
    review_path = work/'visual-review.json'
    try:
        review = json.loads(review_path.read_text())
    except (OSError, ValueError):
        review = {}
    expected_method = 'decoded_frames_and_local_vision' if vision_enabled() else 'decoded_frames_and_planned_contacts'
    if (review.get('media_sha256') != master['media_sha256'] or review.get('script_sha256') != script_hash
            or review.get('method') != expected_method):
        if vision_enabled() and (not digest or installed_model() != digest):
            raise ValueError('Model lokal berubah setelah penyusunan; QC memerlukan model dengan digest yang sama.')
        review = visual_review(media, plan, work)
        review['script_sha256'] = script_hash
        write_json(review_path,review)
    if review.get('passed') is not True:
        raise ValueError('QC visual lokal menahan hasil: '+str(review.get('notes') or 'Bukti adegan belum lengkap.'))
    elapsed=time.monotonic()-start
    length=master['video_seconds']
    local_fields = dict(metadata, media_sha256=master['media_sha256'], visual_review=review,
                        contacts=contact, scene_cache=stamp['scene_cache'],
                        elapsed_seconds=round(elapsed,2), external_providers_used=False)
    if illustrated_plan:
        local_fields.update(cpu_only=False, local_only=True, illustration_model=stamp.get('generator_model'))
        video_generation = dict(engine=ENGINE, visual_motion=ILLUSTRATED_MOTION, subject_motion_enabled=False)
        reason = 'Ilustrasi kartun 2D orisinal dengan gerak kamera lembut dan suara lokal.'
        timestamps = 'measured_phrase_timings'
        visual_provider, visual_proof = ('clipforge_local_illustration',
            'Original repository-authored scene prompts and locally generated Z-Image Turbo 2D illustrations; synthesized foley.')
    else:
        local_fields.update(character_motion=character_motion, cpu_only=True)
        video_generation = dict(subject_motion_enabled=True, engine=ENGINE)
        reason = 'Kartun animasi 2D orisinal dengan kamera berlapis dan karakter yang bergerak sesuai narasi.'
        timestamps = 'measured_phrase_and_word_timings'
        visual_provider, visual_proof = ('clipforge_procedural_2d',
            'Original repository-authored 2D vector geometry and synthesized foley.')
    sidecar=dict(title=plan['title'], text=' '.join(s['text'] for s in plan['stages']), start=0, end=length, duration=length,
                 output_duration_seconds=length, aspect_ratio='9:16', narrative_arc_complete=True,
                 reason=reason,
                 final_qc=dict(master, resolution='1080x1920', fps=30),
                 render_quality_qc=provenance['render_quality_qc'],
                 narration_quality=dict(passed=True, provider=VOICE_PROVIDER, timestamps=timestamps),
                 cold_open_contract=dict(quality_gate_passed=review['passed'] and contact['passed']),
                 dynamic_captions=dict(presentation='stable_phrase_no_active_word_flicker'),
                 rights=dict(third_party_video_used=False, third_party_music_used=False, source_voice_cloned=False),
                 video_generation=video_generation,
                 local_production=local_fields,
                 asset_license_ledger=dict(complete=True, manual_document_review_required_before_publication=True,
                     entries=[dict(asset_class='script', provider=provider,
                                   proof_reference=metadata.get('model_license') or 'Episode orisinal ClipForge'),
                              dict(asset_class='voice', provider=VOICE_PROVIDER, proof_reference=VOICE_LICENSE),
                              dict(asset_class='visuals_and_foley', provider=visual_provider,
                                   proof_reference=visual_proof)]))
    clip_dir.mkdir(parents=True,exist_ok=True)
    new_media = work/'clip_01_cron_life_story.mp4'
    staged = clip_dir/'.cron-final.tmp'
    # Keep the producer's original media and evidence together. Commit the
    # sidecar before making the final MP4 visible to the existing clip scanner.
    shutil.copyfile(media,new_media)
    mark_render(new_media,sidecar,script,plan['title'])
    if preflight(sidecar,script):
        raise ValueError('Kontrak final cron lokal gagal pemeriksaan.')
    for suffix in ('_thumb.jpg','.srt'):
        source = media.with_name(media.stem+suffix)
        if source.is_file():
            shutil.copyfile(source,target.with_name(target.stem+suffix))
    write_json(target.with_suffix('.json'),sidecar)
    register_candidate(root, sidecar)
    new_media.replace(staged)
    staged.replace(target)
    return target
