"""Render a screenplay with ClipForge's local procedural 2D characters."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

import numpy as np

import facebook_timeline as scene_tracks
from cinematic.audio import RATE, _decode, _write_wav, foley
from cinematic_media_qc import inspect_master, inspect_shot, verify_shot
from cron_local_story import LOCATIONS, PROPS, TIMES, media_digest, phrase_parts, spoken_has
from animation_rig import (default_rig, SceneGraph, SceneNode, validate_rigs_and_scene,
                       camera_director, environment_preset)
from film_motion import bake_scene, direct_step, inspect_world, place_actors, prop_on_table, scene_timeline
from film_neural_voice import PROVIDER, NeuralFilmSpeech, articulation_events, voice_name, voice_profile
from local_character_motion import ANIMATION_FPS, FPS, CAST_VOICES, LocalSpeech, mouth_frames
from motlab_story_renderer import MotlabRenderError, RENDERER_DIR, render_canvas_with_motlab, require_motlab_runtime
from story_performance import CAMERA_MOVES, optional_choice

MODE = 'local_procedural_2d'
VERSION = 6
RENDERER_MODULES = ('film-stage.mjs', 'film-illustration.mjs', 'film-body.mjs', 'film-cartoon.mjs')
RENDERER_ARTWORK = ('film-portraits.png', 'film-bodies.png')
BODY_ART = 'articulated_painted_sprites'
NARRATOR = {'narator', 'narrator', 'voice over', 'voice-over', 'vo'}
SHIRTS = ('#438d81', '#b6634f', '#6976aa', '#b78945', '#725084', '#647549')
SAMPLES_PER_FRAME = RATE // ANIMATION_FPS
SUBSTEPS = ANIMATION_FPS // FPS

DIRECTION = (
    'Film memakai ilustrasi kartun 2D bergambar tangan. Untuk fiksi, tulis dialog aksi–reaksi antara dua tokoh bernama '
    'dalam satu adegan, lalu ulangi percakapan di adegan lain saat konflik berubah atau tuntas. '
    'Gunakan subteks alami, pertanyaan dan respons yang mengubah keputusan. Sisakan narator untuk transisi '
    'atau informasi yang tidak dapat terlihat. Pertahankan ucapan pengguna apa adanya jika sudah ditulis. '
    'Pakai nama dan gender stabil, maksimal enam tokoh bersuara dan utamakan dua yang terlihat per adegan. '
    'Isi register tiap tokoh dengan neutral|informal|javanese|sundanese|betawi sesuai tempat dan relasi. '
    'Tulis pilihan kata yang sesuai register langsung di text. Gunakan bahasa daerah jika diminta atau masuk akal '
    'dalam konteks. Hindari karikatur dialek dan penulisan fonetik berlebihan. '
    'Per giliran, gunakan delivery=natural|soft|tense|firm|relieved|whisper, pause_ms=0 sampai 1500 untuk jeda '
    'setelah bicara, dan shot=auto|wide|two_shot|medium|close|reaction|over_shoulder|insert. Gunakan reaction ketika respons diam '
    'membuat adegan lebih jelas, dan gunakan insert hanya untuk properti yang penting. '
    'Opsional gesture=still|explain|indicate_prop|nod|hand_to_chest. Beri gestur pada kata atau benda yang penting; '
    'sisakan giliran lain tenang. Pilih indicate_prop hanya saat benda terkait ada di panggung. '
    'Awali director_direction dengan set=home|school|canteen|office|street dan time=day|dusk|night|dawn, '
    'pilih satu nilai untuk masing-masing. Opsional move=static|push_in|pull_out|pan_left|pan_right|drift_up, '
    'action=walk|walk_together|pick_up|give|put_down dan actor=nama tokoh pada aksi '
    'tersebut. Arahkan intent=tujuan tokoh dan prop_id=nama identitas per benda yang berulang. Bila ada benda yang penting, awali property_direction dengan prop=book|phone|coin|cup|box|broom|'
    'sign|lamp|cards, pilih satu nilai. Pisahkan tag dengan titik koma, lalu tulis arahannya secara bebas. '
)


def factual_script(script: str) -> bool:
    return bool(re.match(r'^\s*/film-artikel\b', script, re.I))


def settings() -> dict:
    return dict(version=VERSION, engine=MODE, ordered_character_dialogue=True,
                measured_word_animation=True, image_keyframes_required=False,
                character_art='illustrated_portrait_atlas', body_art=BODY_ART, dialogue_voice=PROVIDER,
                renderer='canvas_2d', performance_direction=True, regional_dialogue_text=True,
                simulation_fps=ANIMATION_FPS, output_fps=[30,60], temporal_scene_qc=True)


def require_story_runtime():
    node = require_motlab_runtime()
    if not all((RENDERER_DIR/name).is_file() for name in (*RENDERER_MODULES, *RENDERER_ARTWORK)):
        raise RuntimeError('Renderer ilustrasi 2D belum lengkap di image backend.')
    return node


def verify_story_runtime():
    from PIL import Image
    from film_neural_voice import verify_installation

    node = require_story_runtime()
    for name in RENDERER_ARTWORK:
        with Image.open(RENDERER_DIR/name) as artwork:
            if artwork.size != (1536, 1024) or artwork.mode != 'RGBA':
                raise RuntimeError(f'Ilustrasi tokoh 2D tidak sesuai spesifikasi: {name}.')
            artwork.verify()
    village = RENDERER_DIR/'village.png'
    if village.is_file():
        with Image.open(village) as backdrop:
            backdrop.verify()
    verify_installation()
    for name in RENDERER_MODULES:
        subprocess.run([node, '--check', str(RENDERER_DIR/name)], check=True, timeout=15)


def prepare_script(script, ai_config, target):
    from long_animate import _scene_sections, expand_story_outline

    correction = ''
    for attempt in range(2):
        production, expansion = expand_story_outline(script, ai_config, target_duration=target,
                                                       procedural_story=True, script_correction=correction)
        sections = _scene_sections(production)
        try:
            if len(sections) < 3:
                raise ValueError('Naskah film memerlukan minimal tiga adegan yang lengkap.')
            turns, cast = scene_script(sections, factual=factual_script(script))
            # Validate the procedural 2D animation rig + scene graph before rendering.
            rigs = {actor['id']: default_rig(actor['id']) for actor in cast.values()}
            scene_graph = SceneGraph(scene_id='story_2d')
            for actor in cast.values():
                scene_graph.nodes[actor['id']] = SceneNode(id=actor['id'], kind='character', rig_id=actor['id'])
            rig_errors = validate_rigs_and_scene(rigs, scene_graph)
            if rig_errors:
                raise ValueError('Validasi rig/scene 2D gagal: ' + '; '.join(rig_errors))
        except ValueError as exc:
            if attempt or not expansion.get('expanded'):
                raise
            correction = f'Perbaiki naskah sebelumnya: {exc}'
        else:
            return production, expansion, sections, turns, cast


def speaker_key(name: str) -> str:
    key = name.strip().casefold()
    return '' if key in NARRATOR else key


def scene_script(sections: list[dict], *, factual: bool) -> tuple[list[list[dict]], dict]:
    """Use the edited dialogue as the single source of spoken lines."""
    cast = {}
    exchanges = 0
    turns_by_scene = []
    for index, section in enumerate(sections, 1):
        turns = section.get('dialogue_turns') or []
        if not turns and section.get('narration'):
            turns = [dict(speaker='NARATOR', gender='neutral', text=section['narration'])]
        turns_by_scene.append(turns)
        named_turns = []
        for turn in turns:
            key = speaker_key(turn['speaker'])
            if not key:
                continue
            if factual:
                raise ValueError(f'Adegan {index}: film artikel faktual hanya memakai ucapan narator.')
            gender = turn['gender']
            actor = cast.setdefault(key, dict(id=f'CHAR_{len(cast)+1:03}', name=turn['speaker'],
                                               speaker=len(cast)+1, gender='neutral'))
            if gender != 'neutral':
                if actor['gender'] not in ('neutral', gender):
                    raise ValueError(f'Pilihan suara {actor["name"]} berbeda antaradegan.')
                actor['gender'] = gender
            named_turns.append(key)
        exchanges += any(first != second for first, second in zip(named_turns, named_turns[1:]))
    if not factual and not exchanges:
        raise ValueError('Naskah fiksi memerlukan percakapan dalam satu adegan, dengan ucapan dan respons dari dua tokoh bernama.')
    if len(cast) > len(SHIRTS):
        raise ValueError('Renderer lokal mendukung maksimal enam tokoh bersuara per film.')
    profiles_used = Counter()
    for index, actor in enumerate(cast.values()):
        gender = actor['gender'] if actor['gender'] != 'neutral' else ('male', 'female')[index % 2]
        slot = profiles_used[gender]
        portrait = (0 if gender == 'female' else 3) + slot % 3
        actor.update(profile=voice_profile(gender, slot), shirt=SHIRTS[index], portrait=portrait,
                     local_profile=CAST_VOICES[gender][slot % 3])
        profiles_used[gender] += 1
    return turns_by_scene, cast


def tag(text: str, field: str) -> str:
    match = re.search(rf'(?:^|[;\n])\s*{field}\s*=\s*([^;\n]+)', text, re.I)
    return match[1].strip().casefold() if match else ''


def stage_scene(section: dict, turns: list[dict], cast: dict, previous: dict | None) -> dict:
    visual = section.get('visual', '')
    direction = section.get('director_direction', '')
    properties = section.get('property_direction', '')
    fallback_setting = previous['setting'] if previous else 'home'
    fallback_time = previous['time_of_day'] if previous else 'day'
    setting = tag(direction, 'set')
    clock = tag(direction, 'time')
    prop = tag(properties, 'prop')
    if setting not in LOCATIONS:
        setting = next((key for key, names in LOCATIONS.items() if spoken_has(visual, (key, *names))), fallback_setting)
    if clock not in TIMES:
        clock = next((key for key, names in TIMES.items() if spoken_has(visual, (key, *names))), fallback_time)
    if prop not in PROPS:
        prop = next((key for key, names in PROPS.items() if spoken_has(properties, (key, *names))), 'none')
    same_set = bool(previous and setting == previous['setting'])
    object_id = tag(properties, 'prop_id').strip()
    object_id = re.sub(r'[^a-z0-9_-]+', '-', object_id).strip('-')[:48] or prop
    object_id = f'PROP:{setting}:{object_id}'
    previous_object = previous.get('final_object', {}) if same_set else {}
    continuation = previous_object.get('id') == object_id and previous_object.get('kind') == prop
    if prop == 'none' and same_set and previous_object.get('owner'):
        prop, object_id = previous_object['kind'], previous_object['id']
        continuation = True
    identity = tag(direction, 'actor')
    named = {speaker_key(turn['speaker']) for turn in turns} - {''}
    named.update(key for key, actor in cast.items() if key == identity or spoken_has(visual, (actor['name'],)))
    if continuation and previous_object.get('owner'):
        named.update(key for key, actor in cast.items() if actor['id']==previous_object['owner'])
    actors = [{field: actor[field] for field in ('id','name','speaker','shirt','portrait')}
              for key, actor in cast.items() if key in named]
    if not actors and previous:
        actors = [dict(actor) for actor in previous['actors']]
    if not actors:
        actors = [dict(id='PRESENTER', name='Presenter', speaker=-1, shirt=SHIRTS[0], portrait=4)]
    blocking = dict(previous.get('blocking', {})) if same_set else {}
    place_actors(actors, tuple(blocking.values()) if blocking else previous['actors'] if same_set else ())
    action = optional_choice(tag(direction, 'action'), ('walk','walk_together','pick_up','give','put_down')) or ''
    existing_owner = previous_object.get('owner') if continuation else ''
    lead = next((actor for actor in actors if actor['name'].casefold() == identity), None)
    if not lead and existing_owner and action in ('pick_up','give','put_down'):
        lead = next((actor for actor in actors if actor['id']==existing_owner), None)
    lead = lead or actors[0]
    if action in ('pick_up','give','put_down') and existing_owner and existing_owner != lead['id']:
        raise ValueError('Aktor aksi properti harus memegang properti sebelumnya atau menerima dari pemiliknya.')
    if action == 'walk':
        direct_step(lead, actors)
    if action == 'walk_together':
        if len(actors) != 2 or prop != 'none':
            raise ValueError('Jalan beriringan memerlukan dua tokoh tanpa properti meja.')
        for actor in actors:
            actor['motion'] = 'walk_together'
            if not same_set:
                actor['from_x'] = actor['to_x'] = 800 + (actor['from_x']-800)*.73
    candidates = [actor for actor in actors if actor['id'] != lead['id']]
    partner = min(candidates, key=lambda actor: abs(actor['from_x']-lead['from_x']), default=None)
    hand_side = -1 if partner and partner['from_x'] < lead['from_x'] else 1
    table_x = (lead['from_x']+partner['from_x'])/2 if partner else lead['from_x']+hand_side*132
    obj = previous_object if continuation else prop_on_table(prop, table_x, object_id)
    move = optional_choice(tag(direction, 'move'), CAMERA_MOVES) or 'push_in'
    blocking.update((actor['id'], actor) for actor in actors)
    return dict(setting=setting, time_of_day=clock, actors=actors, lead=lead['id'], object=obj,
                action=action, hand_side=hand_side, partner=partner, move=move,
                blocking=blocking,
                environment=environment_preset(setting, clock),
                objective=section.get('title') or visual, intention=tag(direction, 'intent') or action or 'listen',
                establishing=not same_set)


class OfflineFilmSpeech:
    """Explicit local speech with measured word and phoneme events from the same PCM."""
    provider = 'espeak_ng_local_id'

    def speak(self, text, speaker, *, profile=None, delivery='natural'):
        from types import SimpleNamespace
        with LocalSpeech() as engine:
            self.sample_rate = engine.sample_rate
            local_profile = (profile[0].encode('ascii'), profile[1]) if profile else None
            pcm, self.phones = engine.speak(text, speaker, profile=local_profile, delivery=delivery)
            boundaries = engine.word_events
        ends = [row[2] for row in boundaries[1:]] + [len(pcm) / self.sample_rate]
        words = [SimpleNamespace(text=text[start:start+length], start=at, end=end)
                 for (start, length, at), end in zip(boundaries, ends) if end > at]
        if not words or not np.isfinite(pcm).all() or words[-1].end > len(pcm) / self.sample_rate + .01:
            raise ValueError('Timing kata suara lokal belum lengkap.')
        return pcm, words


class RecordedFilmSpeech:
    """Read one local recording per turn, in screenplay order."""
    provider = 'local_recording'
    sample_rate = RATE

    def __init__(self, recordings, turns):
        if len(recordings) != sum(map(len, turns)):
            raise ValueError('Jumlah rekaman harus sama dengan jumlah giliran bicara.')
        self.recordings = iter(recordings)

    def speak(self, text, speaker, *, profile=None, delivery='natural'):
        from types import SimpleNamespace

        path = Path(next(self.recordings))
        pcm = _decode(path)
        if not pcm.size or not np.isfinite(pcm).all() or np.max(np.abs(pcm)) < .01:
            raise ValueError(f'Rekaman {path.name} kosong atau terlalu pelan.')
        pcm *= .72 / np.max(np.abs(pcm))
        # Estimate word boundaries from the recorded speech envelope. Keep
        # pauses in the PCM so the mouth closes between spoken phrases.
        words = text.split()
        weights = np.array([max(1, len(word.strip('.,!?'))) for word in words])
        energy = np.cumsum(np.abs(pcm), dtype=np.float64)
        bounds = np.searchsorted(energy, np.r_[0, weights.cumsum()] * energy[-1] / weights.sum())
        boundaries = bounds / RATE
        return pcm, [SimpleNamespace(text=word, start=start, end=end)
                     for word, start, end in zip(words, boundaries[:-1], boundaries[1:], strict=True)]


def synthesize_scene(synth, turns, cast):
    chunks, mouth, cues, timings = [], [], [], []
    for turn in turns:
        actor = cast.get(speaker_key(turn['speaker']), {})
        speaker = actor.get('speaker', 0)
        delivery = turn.get('delivery') or 'natural'
        turn_start = len(mouth)
        spoken = turn.get('spoken_text') or turn['text']
        pcm, words = synth.speak(spoken, speaker, profile=actor.get('profile'), delivery=delivery)
        audible = np.flatnonzero(np.abs(pcm) >= .007)
        if not len(audible):
            raise ValueError('Salah satu baris naskah menghasilkan suara kosong.')
        offset = max(0, int(audible[0])-synth.sample_rate//14)
        pcm = pcm[offset:int(audible[-1])+synth.sample_rate//12]
        ratio = RATE/synth.sample_rate
        if ratio != 1:
            pcm = np.interp(np.arange(round(len(pcm)*ratio))/ratio, np.arange(len(pcm)), pcm)
        frames = math.ceil((len(pcm)+RATE//7)/(SAMPLES_PER_FRAME*SUBSTEPS))*SUBSTEPS
        segment = np.zeros(frames*SAMPLES_PER_FRAME, dtype=np.float32)
        segment[:len(pcm)] = pcm
        chunks.append(segment)
        trim = offset/synth.sample_rate
        phones = synth.phones if isinstance(synth, OfflineFilmSpeech) else articulation_events(words)
        events = [(at-trim, shape) for at, shape in phones]
        mouth.extend(mouth_frames(segment, RATE, events, speaker, fps=ANIMATION_FPS, film=True))
        turn_end = len(mouth)
        # Preserve the screenplay spelling while timing captions against the spoken line.
        display_parts = phrase_parts(turn['text'], '')
        offsets = np.cumsum([0, *(len(part.split()) for part in display_parts)])
        word_starts = [word.start for word in words] + [words[-1].end]
        cue_times = np.interp(offsets*len(words)/offsets[-1], np.arange(len(word_starts)), word_starts)
        cue_times = turn_start/ANIMATION_FPS + np.clip(cue_times-trim, 0, frames/ANIMATION_FPS)
        cues.extend((float(start), float(end), text) for start, end, text in
                    zip(cue_times[:-1], cue_times[1:], display_parts, strict=True) if end > start)
        timings.append(dict(start=turn_start, end=turn_end, speaker=speaker, delivery=delivery,
                            shot=turn.get('shot') or 'auto', gesture=turn.get('gesture'),
                            voice=actor['profile'][0] if actor else getattr(synth, 'provider', voice_name('male'))))
        pause = round((turn.get('pause_ms') or 0)*FPS/1000)*SUBSTEPS
        if pause:
            chunks.append(np.zeros(SAMPLES_PER_FRAME*pause, dtype=np.float32))
            mouth.extend([[0, 0, 0, 0]]*pause)
    hold = (14 if turns else 54)*SUBSTEPS
    chunks.append(np.zeros(SAMPLES_PER_FRAME*hold, dtype=np.float32))
    mouth.extend([[0, 0, 0, 0]]*hold)
    return np.concatenate(chunks), mouth, cues, timings


def shot_plan(staging, timings):
    """Plan cuts from measured turn boundaries, keeping an action visible in shared framing."""
    actors = staging['actors']
    cast = {actor['speaker']:actor['id'] for actor in actors}
    first = cast.get(timings[0]['speaker']) if timings else None
    lead = staging['lead']
    initial_camera = 'wide' if staging['establishing'] or staging['action'] in ('walk', 'walk_together') else 'two_shot'
    shots = [dict(frame=0, lead=first or lead, camera=initial_camera)]
    previous_speaker = first
    for timing in timings:
        current = cast.get(timing['speaker'])
        start, requested = timing['start'], timing['shot']
        if staging['action'] in ('pick_up', 'give', 'put_down') and requested not in ('wide', 'auto'):
            requested = 'two_shot'
        if requested == 'insert':
            # A spoken action needs the cast, both hands and the object in frame.
            if current or staging['action'] or staging['object']['owner'] or staging['object']['kind']=='none':
                requested = 'two_shot'
        if requested == 'auto':
            if not current or current == previous_speaker or len(actors)>2 or staging['action']:
                previous_speaker = current
                continue
            requested = 'close'
        target = current or lead
        if requested == 'reaction':
            target = next((actor['id'] for actor in actors if actor['id'] != target), target)
        previous_speaker = current
        last = shots[-1]
        same_composition = requested == last['camera'] and (
            requested in ('wide', 'two_shot', 'insert') or target == last['lead'])
        if (start and start-last['frame'] < ANIMATION_FPS) or same_composition:
            continue
        update = dict(frame=start, lead=target, camera=requested)
        if start:
            shots.append(update)
        else:
            shots[0] = update
    return camera_director(shots)


def scene_frames(staging, speech, timings, *, index, offset=0.):
    shots = shot_plan(staging, timings)
    return bake_scene(staging, speech, timings, shots, index=index, time_offset=offset)


def write_project(folder: Path, frames: list, title: str, size: tuple[int, int], offset: float, *,
                  suspense=False, timeline=None, cinematic=None) -> Path:
    width, height = size
    folder.mkdir(parents=True, exist_ok=True)
    payload = dict(width=width, height=height, fps=ANIMATION_FPS, durationSeconds=len(frames)/ANIMATION_FPS,
                   title=title, frames=frames, timelineOffsetSeconds=offset, suspense=suspense)
    if timeline is not None:
        payload['timeline'] = timeline
    stage = frames[0]['production_scene']
    village = RENDERER_DIR/'village.png'
    if cinematic is not None:
        payload['cinematic'] = cinematic
    elif width < height and stage['setting'] == 'street' and stage['time_of_day'] == 'day' and village.is_file():
        shutil.copyfile(village, folder/'village.png')
        payload['village'] = True
    for name in (*RENDERER_MODULES, *RENDERER_ARTWORK):
        shutil.copyfile(RENDERER_DIR/name, folder/name)
    serialized = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    (folder/'film.json').write_text(serialized)
    if cinematic is not None:
        (folder/'film-data.js').write_text('window.filmData = '+serialized+';\n', encoding='utf-8')
    page = folder/'film.html'
    page.write_text('<!doctype html><html lang="id"><meta charset="utf-8">'
                    '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; '
                    'script-src \'self\'; style-src \'unsafe-inline\'">'
                    f'<style>html,body{{margin:0}}</style><canvas id="c" width="{width}" height="{height}"></canvas>'
                    '<script type="module" src="film-stage.mjs"></script></html>', encoding='utf-8')
    return page


def audio_mix(voice, staging, index, *, footfalls=None):
    # Build original room tone and local foley on the speech clock.
    rng = np.random.default_rng(index)
    seconds = len(voice)/RATE
    count = len(voice)
    times = np.arange(count)/RATE
    ambience = np.interp(times, np.arange(math.ceil(seconds*150)+1)/150,
                         rng.uniform(-.008, .008, math.ceil(seconds*150)+1))
    action = staging['action']
    if footfalls is not None:
        step = foley('langkah', .18)
        # Under speech, reduce physical details without changing its PCM timing.
        for at in footfalls:
            start = min(count, round(at*RATE))
            window = voice[start:start+len(step)]
            if not len(window):
                continue
            duck = 1. / (1. + 8.*np.sqrt(np.mean(window**2)))
            ambience[start:start+len(window)] += step[:len(window)] * (.22*duck)
    elif action in ('walk', 'walk_together'):
        steps = foley('langkah', min(seconds, 2.57))[:count]
        ambience[:len(steps)] += steps*.16
    if action in ('pick_up','give','put_down') and staging['object']['kind'] in ('book','cards'):
        start = min(count, round(RATE*.67))
        length = min(count-start, round(RATE*.21))
        phase = np.linspace(0, 1, length, endpoint=False)
        ambience[start:start+length] += rng.uniform(-.025,.025,length)*np.sin(np.pi*phase)**2
    if count:
        ambience *= np.minimum(1, np.minimum(times, seconds-times)*8)
    return (voice + ambience).astype(np.float32)


def render(script, root, ai_config, *, video_quality, required_hashtags, burn_subtitles,
           progress, subtitle_style=None, output_fps=FPS, offline_voice=False, recordings=None):
    from long_animate import (_output_geometry, _srt_time, _subtitle_force_style,
                              _target_duration_seconds, prompt_requested_duration_seconds)
    from deployment_runtime import write_json
    from horror_cinema import selected as horror_selected

    if output_fps not in (30,60):
        raise ValueError('Pilih 30 atau 60 FPS untuk ekspor film 2D.')
    output_step = ANIMATION_FPS // output_fps
    require_story_runtime()
    suspense = horror_selected(script)
    aspect, width, height = ('16:9', 1920, 1080) if suspense else _output_geometry()
    requested = 600.0 if suspense else prompt_requested_duration_seconds(script, _target_duration_seconds())
    progress(8, 'selection', 'Menyusun naskah produksi dan dialog antartokoh')
    production_script, expansion, sections, turns, cast = prepare_script(script, ai_config, requested)
    title_match = re.search(r'^JUDUL:\s*(.+)$', production_script, re.M | re.I)
    title = title_match[1].strip()[:100] if title_match else sections[0]['title']
    work = root/'story-2d'
    work.mkdir(parents=True, exist_ok=True)
    (work/'production_script.txt').write_text(production_script+'\n', encoding='utf-8')
    clips = root/'clips'
    clips.mkdir(parents=True, exist_ok=True)
    filename = 'clip_01_long_animate_2d'
    output = clips/f'{filename}.mp4'
    cursor = 0
    pictures, sounds, cues, arc = [], [], [], []
    previous = None
    if recordings is not None:
        synth = RecordedFilmSpeech(recordings, turns)
        provider = synth.provider
        for actor in cast.values():
            actor['profile'] = (actor['name'],)
    elif offline_voice:
        synth = OfflineFilmSpeech()
        provider = synth.provider
        for actor in cast.values():
            voice, pitch = actor['local_profile']
            actor['profile'] = (voice.decode('ascii'), pitch)
    else:
        synth = NeuralFilmSpeech(work)
        provider = PROVIDER
    for index, (section, speech_lines) in enumerate(zip(sections, turns, strict=True), 1):
        progress(10+round(18*(index-1)/len(sections)), 'voice', f'Merekam dialog {provider} adegan {index}/{len(sections)}')
        pcm, speech, scene_cues, timings = synthesize_scene(synth, speech_lines, cast)
        stage = stage_scene(section, speech_lines, cast, previous)
        time_offset = cursor/ANIMATION_FPS
        shots = shot_plan(stage, timings)
        scene_timeline_data = scene_timeline(stage, speech, timings, shots, index=index)
        timeline_manifest = scene_tracks.manifest(scene_timeline_data)
        frames = bake_scene(stage, speech, timings, shots, index=index, time_offset=time_offset,
                            timeline=scene_timeline_data)
        world_qc = inspect_world(frames, speech)
        previous = dict(stage, final_object=frames[-1]['production_scene']['object'])
        folder = work/f'scene-{index:02}'
        write_project(folder, frames, title, (width, height), time_offset, suspense=suspense,
                      timeline=timeline_manifest)
        _write_wav(folder/'speech.wav', audio_mix(pcm, stage, index))
        sounds.append(folder/'speech.wav')
        pictures.append(folder/'picture.mp4')
        cues.extend((start+time_offset, end+time_offset, text) for start, end, text in scene_cues)
        active = Counter(row[0] for row in speech if row[0])
        expected = {timing['speaker'] for timing in timings if timing['speaker']}
        if set(active) != expected:
            raise ValueError(f'Gerak mulut belum sesuai dialog di adegan {index}.')
        arc.append(dict(index=index, title=section['title'], start=time_offset, duration=len(speech)/ANIMATION_FPS,
                        image_provider='illustrated_portrait_atlas', voice_provider=provider,
                        dialogue_turns=speech_lines, shots=shots, turn_timing=timings,
                        timeline=timeline_manifest,
                        objective=stage['objective'], intention=stage['intention'], action=stage['action'],
                        world_qc=world_qc,
                        voiced_frames={a['name']:active[a['speaker']]
                            for a in cast.values() if a['speaker'] in active}))
        cursor += len(speech)
    for index, picture in enumerate(pictures, 1):
        folder = picture.parent
        base = 29+round(54*(index-1)/len(pictures))
        end = 29+round(54*index/len(pictures))
        def report(percent, stage, message):
            progress(min(end, base+round((end-base)*max(0, percent-82)/6)),
                     stage, f'Adegan 2D {index}/{len(pictures)} · {message}')
        receipt = folder/'picture.json'
        inputs = ('film.json','film.html',*RENDERER_MODULES,*RENDERER_ARTWORK)
        if (folder/'village.png').is_file():
            inputs += ('village.png',)
        recipe = dict(engine=VERSION, quality=video_quality, fps=output_fps,
                      assets={name: media_digest(folder/name) for name in inputs})
        temporal = None
        try:
            cached = json.loads(receipt.read_text())
            if cached['recipe'] == recipe:
                verify_shot(picture, cached['temporal'])
                temporal = cached['temporal']
        except (OSError, ValueError, KeyError, TypeError):
            pass
        reuse = temporal is not None
        if reuse:
            progress(end, 'render', f'Adegan 2D {index}/{len(pictures)} memakai hasil render yang cocok')
        else:
            pending = folder/'picture-next.mp4'
            scene = arc[index-1]
            cut_frames = [(shot['frame']+output_step-1)//output_step for shot in scene['shots'][1:]]
            for attempt in range(2):
                picture_quality = 'max' if attempt else video_quality
                pending.unlink(missing_ok=True)
                try:
                    render_canvas_with_motlab(page=folder/'film.html', output=pending, width=width, height=height,
                                              duration=scene['duration'], scene_dir=folder, video_quality=picture_quality,
                                              progress=report, fps=output_fps, adaptive_encoder=attempt==0)
                    requires_visible_action = bool(scene['voiced_frames'] or scene['action'])
                    temporal = inspect_shot(pending, expected_frames=scene['world_qc']['samples']//output_step,
                                            require_motion=requires_visible_action, cut_frames=cut_frames,
                                            static_limit=2.2, motion_floor=.0008)
                    if not temporal['passed'] or temporal['black_frames'] or temporal['longest_duplicate_seconds']>=1.9:
                        detail = ', '.join(temporal['issues'])
                        raise ValueError(detail or (
                            f"Frame hitam {temporal['black_frames']}, "
                            f"frame berulang {temporal['longest_duplicate_seconds']:.2f} detik."
                        ))
                except (MotlabRenderError, ValueError, subprocess.SubprocessError, OSError) as exc:
                    if attempt:
                        pending.unlink(missing_ok=True)
                        raise ValueError(f'QC adegan {index} gagal setelah satu render ulang: {exc}') from exc
                    progress(end, 'qc', f'Merender ulang adegan {index} dengan kualitas maksimum · {str(exc)[:160]}')
                else:
                    pending.replace(picture)
                    write_json(receipt, dict(recipe=recipe, temporal=temporal, picture_quality=picture_quality))
                    break
        arc[index-1]['render_reused'] = reuse
        arc[index-1]['temporal_qc'] = temporal

    subtitle = work/'dialogue.srt'
    subtitle.write_text('\n'.join(f'{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{line}\n'
                                  for i, (a, b, line) in enumerate(cues, 1)), encoding='utf-8')
    for label, paths in (('picture', pictures), ('speech', sounds)):
        (work/f'{label}.ffconcat').write_text(''.join(f"file '{p.relative_to(work).as_posix()}'\n" for p in paths))
    progress(86, 'render', 'Merakit gambar 2D, suara tokoh, dan subtitle sesuai waktu ucapan')
    style = subtitle_style or _subtitle_force_style(aspect)
    from animation_rig import ffmpeg_encoder_args, select_video_encoder
    encoder = select_video_encoder('auto')
    subtitle_filter = ['-vf', f"subtitles=dialogue.srt:force_style='{style}'"] if burn_subtitles else []
    # Loudness normalization may flush an extra buffer. The measured film clock
    # defines exactly how many samples go to the encoder after normalization.
    master_samples = cursor * (48000 // ANIMATION_FPS)
    filter_audio = (
        'highpass=f=65,loudnorm=I=-17:TP=-1.5:LRA=8,aresample=48000,'
        f'apad=whole_len={master_samples},atrim=end_sample={master_samples},asetpts=N/SR/TB'
    )
    encoders = (encoder, 'libx264') if encoder != 'libx264' else ('libx264',)
    for selected in encoders:
        try:
            subprocess.run([
                'ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', 'picture.ffconcat',
                '-f', 'concat', '-safe', '1', '-i', 'speech.ffconcat', '-map', '0:v:0', '-map', '1:a:0',
                *subtitle_filter, *ffmpeg_encoder_args(selected, video_quality),
                '-r', str(output_fps), '-fps_mode', 'cfr', '-colorspace', 'bt709', '-color_trc', 'bt709',
                '-color_primaries', 'bt709', '-af', filter_audio,
                '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-b:a', '192k', '-movflags', '+faststart', 'final.mp4',
            ], cwd=work, check=True, capture_output=True, timeout=3600)
        except subprocess.SubprocessError:
            if selected == 'libx264':
                raise
        else:
            break
    final = work/'final.mp4'
    progress(92, 'qc', 'Memeriksa frame hasil render dan sinkronisasi audio')
    master = inspect_master(final, expected_frames=cursor//output_step, size=(width, height),
                            expected_fps=output_fps, film_delivery=True, check_motion=True)
    if not master['passed']:
        raise ValueError('QC film 2D gagal: '+', '.join(master['issues']))
    subprocess.run(['ffmpeg','-v','error','-y','-ss','0.5','-i',str(final),'-frames:v','1',
                    '-threads','1',str(clips/f'{filename}_thumb.jpg')], check=True, capture_output=True, timeout=30)
    shutil.copyfile(subtitle, output.with_suffix('.srt'))
    tags = [tag.strip().lstrip('#') for tag in required_hashtags or [] if tag.strip()]
    (clips/f'{filename}_caption.txt').write_text(title+'\n\n'+' '.join('#'+tag for tag in tags), encoding='utf-8')
    length = cursor/ANIMATION_FPS
    sidecar = dict(index=1, title=title, start=0, end=length, duration=length, output_duration_seconds=length,
                   text=' '.join(line['text'] for lines in turns for line in lines), aspect_ratio=aspect,
                   reason='Film kartun 2D dari naskah produksi dan dialog yang disuarakan per tokoh.',
                   story_arc=arc, requested_duration_seconds=requested, production_script=str(work/'production_script.txt'),
                   script_sha256=hashlib.sha256(production_script.encode()).hexdigest(),
                   expansion=expansion, final_qc=master,
                   render_quality_qc=dict(quality_gate_passed=True, blocking=False, status='passed'),
                   video_generation=dict(engine=MODE, renderer='canvas_2d', subject_motion_enabled=True,
                                         animation_fps=ANIMATION_FPS, output_fps=output_fps,
                                         lip_sync='estimated_word_timing_and_pcm' if recordings is not None else (
                                             'local_phonemes_and_pcm' if offline_voice else 'neural_word_boundaries_and_pcm'),
                                         speech_audio=provider,
                                         character_art='illustrated_portrait_atlas', body_art=BODY_ART),
                   dynamic_captions=dict(presentation='stable_phrase', burned=burn_subtitles),
                   altered_content_disclosure_required=True,
                   synthetic_content=dict(ai_or_procedural_images=True, synthetic_or_neural_voice=recordings is None),
                   rights=dict(third_party_video_used=False, third_party_music_used=False, source_voice_cloned=False),
                   publication_review_required=True)
    write_json(output.with_suffix('.json'), sidecar)
    write_json(root/'candidates.json', [{key:sidecar[key] for key in ('index','start','end','duration','title','reason','text')}])
    final.replace(output)
    return output, sidecar
