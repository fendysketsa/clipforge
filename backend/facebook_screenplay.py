"""Spoken turns and actor blocking for illustrated Facebook Reels."""
from __future__ import annotations

import re
import math
from types import SimpleNamespace
import facebook_dialogue_motion as facial

VERSION = 1
NARRATOR = 'NARRATOR'
SILENT = 'SILENT'
NARRATOR_VOICE = 'id-ID-ArdiNeural'
CAST_VOICES = ('id-ID-GadisNeural', 'jv-ID-DimasNeural', 'jv-ID-SitiNeural',
               'su-ID-JajangNeural', 'su-ID-TutiNeural')
VOICE_GENDERS = {'id-ID-GadisNeural': 'female', 'jv-ID-DimasNeural': 'male',
                 'jv-ID-SitiNeural': 'female', 'su-ID-JajangNeural': 'male',
                 'su-ID-TutiNeural': 'female', NARRATOR_VOICE: 'male'}


def voice_gender(voice):
    return VOICE_GENDERS.get(voice, 'neutral')


ANGLES = ('eye_level', 'high_angle', 'low_angle', 'profile', 'over_shoulder')
POSITIONS = ('left', 'center_left', 'center', 'center_right', 'right')
QC_CHECKS = ('cast_coverage', 'readable_blocking', 'dialogue_attribution')


def enabled(contract):
    return contract.get('screenplay_version') == VERSION


def silent_film(contract):
    return bool(contract.get('adaptive_version')) and all(
        turn['speaker'] == SILENT for scene in contract['scenes'] for turn in scene['dialogue_turns'])


def text(value, minimum, maximum):
    if (not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum
            or re.search(r'[\x00-\x1f<>]', value)):
        raise ValueError('Teks percakapan atau arahan tokoh belum valid.')
    return value.strip()


def spoken_text(scene):
    return ' '.join(text(turn['text'], 2, 240) for turn in scene['dialogue_turns']
                    if turn.get('speaker') != SILENT)


def validate_script(contract, previous_cast=()):
    cast = contract['characters']
    actors = {actor['id']: actor for actor in cast}
    adaptive = bool(contract.get('adaptive_version'))
    speaking_cast = cast
    if adaptive:
        ids = {turn.get('speaker') for scene in contract['scenes'] for turn in (scene.get('dialogue_turns') or [])
               if isinstance(turn,dict) and isinstance(turn.get('speaker'),str)}
        speaking_cast = [actor for actor in cast if actor['id'] in ids]
    voices = [actor.get('voice') for actor in speaking_cast]
    if any(voice not in CAST_VOICES for voice in voices) or len(set(voices)) != len(voices):
        raise ValueError('Setiap tokoh membutuhkan suara neural yang berbeda dan konsisten.')
    for actor in cast:
        gender = str(actor.get('gender') or '').casefold()
        if gender and gender not in ('female', 'male', 'neutral'):
            raise ValueError('Gender tokoh harus female, male atau neutral.')
        if actor in speaking_cast and gender in ('female', 'male') and voice_gender(actor['voice']) != gender:
            raise ValueError('Suara tokoh tidak cocok dengan gender pada Character Bible.')
    if len({text(actor.get('name'), 2, 30).casefold() for actor in cast}) != len(cast):
        raise ValueError('Nama penutur pada subtitle harus berbeda.')
    for actor in previous_cast:
        if actor.get('voice') and (actors.get(actor['id']) or {}).get('voice') != actor['voice']:
            raise ValueError('Suara tokoh seri berubah dari episode sebelumnya.')
    speakers = set()
    for scene in contract['scenes']:
        text(scene.get('place'), 5, 240)
        participants = scene.get('participants')
        if (not isinstance(participants, list) or any(not isinstance(actor,str) or actor not in actors for actor in participants)
                or len(set(participants)) != len(participants)):
            raise ValueError('Tokoh yang hadir dalam babak harus tercatat dan unik.')
        turns = scene.get('dialogue_turns')
        if not isinstance(turns, list) or not 2 <= len(turns) <= 3:
            raise ValueError('Babak Reel perlu dua atau tiga giliran narasi atau dialog.')
        for turn in turns:
            if not isinstance(turn, dict):
                raise ValueError('Giliran dialog belum valid.')
            speaker, listener = turn.get('speaker'), turn.get('addressee')
            if speaker == SILENT and adaptive:
                seconds = turn.get('silent_seconds')
                if (set(turn) != {'speaker','addressee','text','silent_seconds'} or listener is not None
                        or turn['text'] != '' or type(seconds) not in (int,float) or not 1.5 <= seconds <= 7.5):
                    raise ValueError('Shot tanpa ucapan memerlukan durasi 1,5–7,5 detik dan tanpa penutur.')
                continue
            if 'silent_seconds' in turn:
                raise ValueError('Durasi visual tanpa ucapan tidak berlaku untuk giliran bicara.')
            text(turn.get('text'), 2, 240)
            if turn.get('delivery','neutral') not in facial.EMOTIONS:
                raise ValueError('Mimik dialog belum sesuai pilihan ekspresi.')
            if 'addressee' not in turn:
                raise ValueError('Isi lawan bicara atau null secara eksplisit.')
            if speaker == NARRATOR:
                if listener is not None:
                    raise ValueError('Narator tidak berbicara kepada tokoh.')
            else:
                if (speaker not in participants or
                        (len(participants) > 1 and (listener not in participants or listener == speaker)) or
                        (len(participants) == 1 and listener is not None)):
                    raise ValueError('Penutur dan lawan bicara harus dapat dikenali dalam babak.')
                speakers.add(speaker)
        if scene.get('narration') != spoken_text(scene):
            raise ValueError('Jalur naskah dan urutan dialog berbeda.')
    if not adaptive and len(speakers) < min(2, len(cast)):
        raise ValueError('Percakapan perlu giliran suara dari tokoh yang terlibat.')


def validate_shots(scene):
    shots = scene['shots']
    if len(shots) != len(scene['dialogue_turns']):
        raise ValueError('Setiap giliran bicara harus memiliki tepat satu shot yang jelas.')
    cast = set(scene['participants'])
    orientation = {}
    if len(cast) > 1:
        if shots[0].get('framing') != 'wide' or set(shots[0].get('characters', [])) != cast or 'reframe' in shots[0]:
            raise ValueError('Shot pembuka babak harus memperlihatkan seluruh tokoh yang hadir dari sudut lebar.')
    seen = set()
    for index, (shot, turn) in enumerate(zip(shots, scene['dialogue_turns']), 1):
        if shot.get('angle') not in ANGLES or shot.get('dialogue_turn') != index:
            raise ValueError('Sudut kamera dan nomor giliran bicara wajib mengikuti urutan naskah.')
        visible, blocking = set(shot['characters']), shot.get('blocking')
        if not isinstance(blocking, list) or len(blocking) != len(visible):
            raise ValueError('Setiap tokoh yang terlihat harus memiliki posisi dan aksi pada shot.')
        positions = {}
        for actor in blocking:
            if not isinstance(actor, dict) or actor.get('character') not in visible or actor.get('position') not in POSITIONS:
                raise ValueError('Posisi tokoh di dalam bingkai belum jelas.')
            positions[actor['character']] = POSITIONS.index(actor['position'])
            text(actor.get('action'), 4, 180)
        if set(positions) != visible or len(set(positions.values())) != len(visible) or not visible <= cast:
            raise ValueError('Posisi tokoh bertumpuk atau jumlah tokoh dalam shot berbeda dari naskah.')
        if index == 1:
            orientation = positions
        elif any(orientation[a] > orientation[b] for a in positions for b in positions
                 if a in orientation and b in orientation and positions[a] < positions[b]):
            raise ValueError('Urutan kiri dan kanan tokoh berubah di tengah percakapan.')
        seen.update(visible)
        speaker = turn['speaker']
        if speaker not in (NARRATOR, SILENT) and speaker not in visible:
            raise ValueError('Tokoh yang berbicara harus tampak pada shot gilirannya.')
        if shot.get('motion_2d') == 'speak' and speaker in (NARRATOR, SILENT):
            raise ValueError('Gerak mulut tokoh memerlukan dialog dari tokoh yang terlihat.')
        if speaker not in (NARRATOR, SILENT) and len(visible) == 1 and shot['framing'] in ('medium', 'close'):
            if shot.get('motion_2d') != 'speak':
                raise ValueError('Shot dekat penutur memerlukan gerak mulut selama dialognya.')
    if seen != cast:
        raise ValueError('Ada tokoh yang tercatat di babak namun tidak terlihat.')


def spoken_stages(contract):
    voices = {actor['id']: actor.get('voice') for actor in contract['characters']}
    voices[NARRATOR] = NARRATOR_VOICE
    voices[SILENT] = None
    return [dict(scene_id=scene['scene_id'], speaker=turn['speaker'], addressee=turn['addressee'],
                 text=turn['text'], voice=voices[turn['speaker']],
                 **{key:turn[key] for key in ('delivery','silent_seconds') if key in turn})
            for scene in contract['scenes'] for turn in scene['dialogue_turns']]


def bind_timing(plan, spoken, cues, *, word_timing=False):
    timings = []
    for index, turn in enumerate(spoken):
        windows=[]
        words=[]
        last=turn['start']
        for cue in cues:
            if cue.turn_index == index and min(turn['end'],cue.end)>max(last,cue.start):
                windows.append([max(last,cue.start),min(turn['end'],cue.end)])
                last=windows[-1][1]
                if word_timing:
                    words.append(dict(start=windows[-1][0],end=windows[-1][1],text=cue.text))
        timings.append({**turn, 'speech_windows':windows, **({'words':words} if word_timing else {})})
    for stage, scene in zip(plan['stages'],plan['production']['scenes']):
        turns = [turn for turn in timings if turn['scene_id'] == scene['scene_id']]
        stage.update(start=turns[0]['start'],end=turns[-1]['end'])
    plan['dialogue_timing'] = timings


def timed_turns(plan):
    expected = spoken_stages(plan['production'])
    timings = plan.get('dialogue_timing')
    if not isinstance(timings,list) or len(timings) != len(expected):
        raise ValueError('Timing terukur untuk setiap giliran dialog wajib tersedia.')
    previous = 0.
    for turn, authored in zip(timings,expected):
        if not isinstance(turn,dict) or any(turn.get(key) != value for key,value in authored.items()):
            raise ValueError('Bukti penutur dan audio tidak sesuai naskah.')
        start,end=turn.get('start'),turn.get('end')
        if (any(type(value) not in (float,int) or not math.isfinite(value) for value in (start,end))
                or abs(start-previous)>.001 or end<=start):
            raise ValueError('Timeline audio percakapan terputus.')
        previous=end
        windows=turn.get('speech_windows')
        if turn['speaker'] == SILENT:
            if windows != [] or turn.get('words', []) != [] or 'face_poses' in turn:
                raise ValueError('Shot visual tidak boleh berisi bukti ucapan atau pose mulut.')
            continue
        if not isinstance(windows,list) or not windows:
            raise ValueError('Bukti waktu ucapan dialog belum lengkap.')
        last=start
        for window in windows:
            if (not isinstance(window,list) or len(window)!=2
                    or any(type(t) not in (float,int) or not math.isfinite(t) for t in window)
                    or not last-.001<=window[0]<window[1]<=end+.001):
                raise ValueError('Waktu ucapan berada di luar shot penutur.')
            last=window[1]
        if 'words' in turn:
            words=turn['words']
            if (not isinstance(words,list) or len(words)!=len(windows) or any(
                    not isinstance(word,dict) or [word.get('start'),word.get('end')]!=window
                    or not isinstance(word.get('text'),str) or not word['text'].strip()
                    for word,window in zip(words,windows))):
                raise ValueError('Timing kata tidak cocok dengan audio giliran dialog.')
    return timings


def caption_segments(plan, *, labels):
    names={actor['id']:actor['name'] for actor in plan['production']['characters']}
    return [SimpleNamespace(start=turn['speech_windows'][0][0],end=turn['end'],
            text=f"{names[turn['speaker']]}: {turn['text']}" if labels and turn['speaker'] != NARRATOR else turn['text'])
            for turn in timed_turns(plan) if turn['speaker'] != SILENT]


def shot_script(plan, shots):
    names = {actor['id']: actor['name'] for actor in plan['production']['characters']}
    names[NARRATOR] = 'Narator'
    lines = [plan['title']]
    if (plan.get('adaptive') or {}).get('manuscript'):
        lines.extend(('', 'Naskah utuh', plan['adaptive']['manuscript'], '', 'Arahan per shot'))
    previous_scene = None
    for shot,turn in zip(shots,timed_turns(plan),strict=True):
        if shot['scene_id'] != previous_scene:
            previous_scene = shot['scene_id']
            lines.extend(('', f"{previous_scene} — {shot['scene_place']}"))
        start,end=shot['start_frame']/30,shot['end_frame']/30
        lines.extend(('', f"{shot['shot_id']} · {start:.2f}–{end:.2f} dtk · {shot['framing']} · {shot['angle']}"))
        if plan.get('adaptive'):
            lines.append('Visual: ' + shot['visible_moment'])
        for actor in shot['blocking']:
            lines.append(f"{names[actor['character']]} ({actor['position']}) — {actor['action']}")
        if turn['speaker'] == SILENT:
            lines.append('Tanpa ucapan.')
            continue
        listener=f" → {names[turn['addressee']]}" if turn['addressee'] else ''
        delivery=f" ({turn['delivery']})" if turn.get('delivery','neutral')!='neutral' else ''
        lines.append(f"{names[turn['speaker']]}{listener}{delivery}: {turn['text']}")
    return '\n'.join(lines)+'\n'


def picture_direction(contract, shot):
    if not enabled(contract):
        return ''
    names = {actor['id']: actor['name'] for actor in contract['characters']}
    parts = [f"{names[actor['character']]} at frame {actor['position'].replace('_',' ')}: {actor['action']}"
             for actor in sorted(shot['blocking'], key=lambda item: POSITIONS.index(item['position']))]
    composition = '. '.join(parts) if parts else 'No people in the frame'
    exchange=''
    if shot.get('speaker') in names:
        exchange=f" {names[shot['speaker']]} is the speaker in this view."
        if shot.get('addressee') in names:
            exchange+=f" They address {names[shot['addressee']]}."
    return (f"CAMERA VIEW: {shot['angle'].replace('_',' ')}. Exactly {len(parts)} characters on screen. "
            f"{composition}.{exchange} Keep each listed character visible and separate in this view. ")
