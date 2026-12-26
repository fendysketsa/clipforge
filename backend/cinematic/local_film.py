"""Build, capture and check a local film using the Studio's existing illustrated rig."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

import numpy as np

import cinematic_media_qc as media_qc
from cinematic import local_capture, local_voice
from cinematic.local_director import Direction, Settings
from deployment_runtime import write_json
from film_motion import bake_scene, inspect_world, scene_timeline
from scripted_story_2d import (ANIMATION_FPS, RENDERER_ARTWORK, RENDERER_DIR,
                               RENDERER_MODULES, SAMPLES_PER_FRAME, SHIRTS,
                               _write_wav, audio_mix, speaker_key, stage_scene, synthesize_scene, write_project)

VERSION = 1
PROFILES = {'low': ((640, 360), 'draft'), 'balanced': ((1280, 720), 'looks'),
            'high': ((1920, 1080), 'delivery')}
TIMES = {'golden': 'dusk', 'daylight': 'day', 'moody': 'dawn', 'night': 'night'}


def source_revision():
    root = Path(__file__).resolve().parents[1]
    paths = [
        Path(__file__), Path(local_capture.__file__), Path(local_voice.__file__), Path(media_qc.__file__),
        Path(__file__).with_name('acting.py'),
        *(local_capture.RUNTIME / name for name in ('clock.js', 'chrome-local.sh', 'package-lock.json')),
        *(root / name for name in ('scripted_story_2d.py', 'film_motion.py', 'local_character_motion.py', 'cinematic/audio.py',
                                   'facebook_timeline.py', 'facebook_motion_library.py',
                                   'facebook_object_interaction.py', 'animation_rig.py')),
        *(RENDERER_DIR / name for name in (*RENDERER_ARTWORK, *RENDERER_MODULES)),
    ]
    return hashlib.sha256(''.join(media_qc.digest(p) for p in paths).encode()).hexdigest()


def scene_plan(options: Settings, direction: Direction):
    size, quality = PROFILES[options.profile]
    if options.aspect == '9:16':
        size = size[::-1]
    # Quantize the cut points on the delivery clock. Sample the continuous 60 Hz
    # performance on that same clock, including at 24 fps where ticks alternate.
    total = options.seconds * options.fps
    boundaries = [0, round(total*.22), round(total*.50), round(total*.74), total]
    if not options.demo:
        # Protect the walking/blocking half, and give more screen time to the
        # denser line within each pair of shots. An authored camera stays intact.
        for cut, pair in ((1, direction.beats[:2]), (3, direction.beats[2:])):
            left, right = boundaries[cut - 1], boundaries[cut + 1]
            weights = [base + (len(beat.dialogue.text.split()) / 3. if beat.dialogue else 0.)
                       for base, beat in zip((2.0, 2.35) if cut == 1 else (2.1, 2.3), pair, strict=True)]
            share = max(.31, min(.69, weights[0] / sum(weights)))
            boundaries[cut] = left + round((right-left) * share)
    shots = [dict(id=f'shot-{i+1:02}', start=start, count=end-start,
                  source_start=round(start*ANIMATION_FPS/options.fps), **beat.model_dump(mode='json'))
             for i, (start, end, beat) in enumerate(zip(boundaries[:-1], boundaries[1:], direction.beats, strict=True))]
    return {'version': VERSION, 'size': list(size), 'quality': quality, 'fps': options.fps,
             'expected_frames': total, 'source_revision': source_revision(), 'shots': shots}


def gesture_for(action, default):
    return next((gesture for pattern, gesture in (
        (r'\b(?:salaman|bersalaman|berjabat\s+tangan|jabat\s+tangan)\b', 'handshake'),
        (r'\b(?:menunjuk|tunjuk|menuding)\b', 'point'),
        (r'\b(?:angkat|mengangkat)\s+bahu\b', 'shrug'),
        (r'\b(?:melambai|lambaikan|lambaian|melambaikan)\b', 'wave'),
        (r'\b(?:angguk|anggukan|mengangguk)\b', 'nod'),
        (r'\b(?:diam|mendengarkan|menyimak)\b', 'listen'),
    ) if re.search(pattern, action, re.IGNORECASE)), default)


def performance(options, direction, plan, *, folder=None, check_cancel=lambda: None):
    cast = {}
    for i, name in enumerate(direction.names):
        cast[speaker_key(name)] = dict(id=f'CHAR_{i+1:03}', name=name, speaker=i+1,
                                      shirt=SHIRTS[i], portrait=(4, 1)[i], profile=(local_voice.VOICES[i],))
    actors = list(cast.values())
    stage = stage_scene({'title': direction.title, 'director_direction':
                         f'set={direction.setting};time={TIMES[options.style]}'},
                        [{'speaker': actor['name']} for actor in actors], cast, None)
    stage.update(cinematic=True, action='walk', acting_seed=options.seed)
    scale = options.seconds / 15
    # Compact the opening in portrait so both silhouettes fit on the shared stage.
    portrait = options.aspect == '9:16'
    blocking = (
        ((592, 751), (2.0, 2.6, 5.6, 6.65)) if portrait else ((381, 715), (.82, 1.48, 5.85, 6.85)),
        ((1054, 974), (4.1, 4.55, 5.55, 6.3)) if portrait else ((1197, 986), (2.55, 3.12, 5.7, 6.52)),
    )
    for actor, ((start, stop), walk) in zip(stage['actors'], blocking, strict=True):
        actor.update(motion='walk', from_x=start, to_x=stop, walk_window=[x*scale for x in walk],
                     gesture_windows=[], expression=direction.emotion)
    shots = [dict(frame=shot['source_start'], camera=shot['camera'], move=shot['move'],
                  lead=actors[shot['lead']-1]['id']) for shot in plan['shots']]
    speech = [[0, 0., 0., 0.]] * (options.seconds*ANIMATION_FPS)
    timings, cues = [], []
    track = None
    spoken = {}
    if options.audio == 'local_voice':
        track = np.zeros(len(speech)*SAMPLES_PER_FRAME, dtype=np.float32)
        turns = []
        for shot in plan['shots']:
            line = shot['dialogue']
            if line is None:
                continue
            actor = line['actor']
            turn = {'speaker': actors[actor-1]['name'], 'text': line['text'], 'gesture': 'still'}
            if options.demo and actor == 1:
                # Guide the short call's prosody while retaining the screenplay in captions.
                turn['spoken_text'] = 'Nara, Selamat Sore.'
            turns.append((shot, actor, turn))
        voice = local_voice.PocketFilmSpeech(
            [(actor, turn.get('spoken_text', turn['text'])) for _, actor, turn in turns],
            options.seed, check_cancel, folder=folder,
        )
        for shot, _, turn in turns:
            check_cancel()
            lead_in = round(.31*ANIMATION_FPS)
            start = shot['source_start'] + lead_in
            capacity = round(shot['count']*ANIMATION_FPS/options.fps) - lead_in
            pcm, mouth, subtitles, clocks = synthesize_scene(voice, [turn], cast)
            length = clocks[0]['end']
            if length > capacity:
                raise ValueError(f'Dialog {shot["id"]} melebihi durasi shot. Persingkat dialog di Director.')
            speech[start:start+length] = mouth[:length]
            track[start*SAMPLES_PER_FRAME:(start+length)*SAMPLES_PER_FRAME] = pcm[:length*SAMPLES_PER_FRAME]
            active = [i for i, row in enumerate(mouth[:length]) if row[0]]
            if not active:
                raise ValueError(f'Dialog {shot["id"]} tidak memiliki frame suara aktif.')
            first, last = start+active[0], start+active[-1]+1
            timings.append(dict(clocks[0], start=first, end=last))
            spoken[shot['id']] = (first/ANIMATION_FPS, last/ANIMATION_FPS)
            cues.extend({'start': a+start/ANIMATION_FPS, 'end': b+start/ANIMATION_FPS, 'text': text}
                        for a,b,text in subtitles)
    greeting, reply = plan['shots'][2:]
    wave_on, wave_off = spoken.get(greeting['id'], (8.03*scale, 9.75*scale))
    nod_on, reply_off = spoken.get(reply['id'], (11.55*scale, 13.5*scale))
    greeter = (greeting['dialogue'] or {}).get('actor', greeting['lead'])
    responder = (reply['dialogue'] or {}).get('actor', reply['lead'])
    for index, actor in enumerate(stage['actors'], 1):
        actor['look_window'] = (wave_on-.87, wave_on-.29) if index == greeter else (wave_on-.05, wave_on+.47)
    if options.demo:
        stage['actors'][greeter-1]['gesture_windows'].append(
            ('wave', wave_on-.40, wave_on+.06, min(nod_on-.13, max(wave_on+1.04, wave_off+.12))))
        stage['actors'][responder-1]['gesture_windows'].append(
            ('nod', nod_on-.16, nod_on+.23, nod_on+.74))
    else:
        for index, shot in enumerate(plan['shots']):
            start, end = (shot['start']/plan['fps'], (shot['start']+shot['count'])/plan['fps'])
            on, off = spoken.get(shot['id'], (start+.57, min(end-.22, start+1.36)))
            moment = min(end-.46, max(start+.36, on+.13))
            gesture = gesture_for(shot['action'], {2: 'wave', 3: 'nod'}.get(index, 'listen'))
            if gesture == 'listen':
                continue
            if gesture == 'handshake':
                settle = max(actor['walk_window'][-1] for actor in stage['actors'])
                moment = max(moment, settle+.38)
                if moment+.38 < end:
                    for actor in stage['actors']:
                        actor['gesture_windows'].append(
                            (gesture, moment-.36, moment, min(end-.02, max(moment+.48, off+.18))))
                continue
            leader = (shot['dialogue'] or {}).get('actor', shot['lead'])
            stage['actors'][leader-1]['gesture_windows'].append(
                (gesture, max(start, moment-.36), moment, min(end-.08, max(moment+.45, off+.18))))
    finish = max(nod_on+.86, reply_off-.34)
    if finish+.38 < options.seconds:
        stage['actors'][responder-1]['gesture_windows'].append(
            ('finish', finish, finish+.30, min(options.seconds, finish+1.05)))
    timeline = scene_timeline(stage, speech, timings, shots)
    frames = bake_scene(stage, speech, timings, shots, index=1, timeline=timeline)
    report = inspect_world(frames, speech)
    if folder is not None and track is not None:
        footsteps = [index/ANIMATION_FPS for index, (old, new) in enumerate(zip(frames, frames[1:]), 1)
                     for a, b in zip(old['production_scene']['actors'], new['production_scene']['actors'], strict=True)
                     for fa, fb in zip(a['body_pose']['legs'], b['body_pose']['legs'], strict=True)
                     if not fa['planted'] and fb['planted']]
        _write_wav(folder / 'voice.wav', audio_mix(track, stage, options.seed, footfalls=footsteps))
    return frames, timeline, report, cues


def bake(options, direction, plan, folder, check_cancel):
    folder.mkdir(parents=True, exist_ok=True)
    frames, timeline, report, cues = performance(options, direction, plan, folder=folder,
                                                 check_cancel=check_cancel)
    write_json(folder / 'timeline.json', timeline)
    receipts = []
    for shot in plan['shots']:
        check_cancel()
        start, count, fps = shot['start'], shot['count'], plan['fps']
        start_tick = shot['source_start']
        # Keep data on the 60 Hz pose clock; the renderer seeks the slice.
        end_tick = min(len(frames), round((start+count)*ANIMATION_FPS/fps)+1)
        shot_dir = folder / shot['id']
        write_project(shot_dir, frames[start_tick:end_tick], direction.title, tuple(plan['size']),
                      start/fps, cinematic={'seed': options.seed, 'wind': direction.wind,
                                           'poseOffset': start/fps-start_tick/ANIMATION_FPS})
        local_capture.write_composition(shot_dir, plan['size'], fps, count)
        receipts.append({'id': shot['id'], 'input_sha256': composition_digest(shot_dir, plan)})
    voiced = options.audio == 'local_voice'
    return {'version': VERSION, 'shots': receipts, 'world_qc': report, 'caption_cues': cues,
            'voice': local_voice.PROVIDER if voiced else None,
            'voice_revision': local_voice.REVISION if voiced else None,
            'voice_sha256': media_qc.digest(folder / 'voice.wav') if voiced else None}


def composition_digest(folder, plan):
    files = ('index.html', 'film-data.js', 'clock.js', 'gsap.min.js', *RENDERER_MODULES, *RENDERER_ARTWORK)
    fingerprint = plan['source_revision'] + ''.join(media_qc.digest(folder / name) for name in files)
    return hashlib.sha256(fingerprint.encode()).hexdigest()


def _cached(shot_dir, output, key):
    try:
        receipt = json.loads((shot_dir / 'receipt.json').read_text())
        if receipt['input_sha256'] == key:
            media_qc.verify_shot(output, receipt['qc'])
            return receipt
    except (OSError, ValueError, KeyError):
        pass
    return None


def _geometry(report, plan):
    if [report['width'], report['height']] != plan['size'] or report['fps'] != plan['fps']:
        raise ValueError('Dimensi atau FPS hasil render berbeda dari shot plan.')
    if not report['passed']:
        raise ValueError(' '.join(report['issues']))


def _workers():
    available = next((int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                      if line.startswith('MemAvailable:')), 0)
    return 2 if available >= 5*1024**2 and len(os.sched_getaffinity(0)) >= 4 else 1


def capture(plan, manifest, folder, check_cancel, progress):
    results = []
    workers = 1 if plan['quality'] == 'draft' else _workers()
    for index, (shot, item) in enumerate(zip(plan['shots'], manifest['shots'], strict=True)):
        check_cancel()
        shot_dir = folder / shot['id']
        key = composition_digest(shot_dir, plan)
        if key != item['input_sha256']:
            raise ValueError('Komposisi berubah setelah pose dibake. Ulangi tahap rig.')
        output = shot_dir / 'picture.mp4'
        receipt = _cached(shot_dir, output, key)
        if receipt:
            results.append(dict(receipt, reused=True))
            progress(index+1, f'{shot["id"]} dari cache')
            continue
        pending = shot_dir / 'pending.mp4'
        attempts = []
        for attempt in (1, 2):
            progress(index, f'{shot["id"]} · render {attempt}/2')
            pending.unlink(missing_ok=True)
            check_cancel()
            try:
                local_capture.capture(shot_dir, pending, fps=plan['fps'], workers=workers if attempt == 1 else 1,
                                      quality=plan['quality'], check_cancel=check_cancel, attempt=attempt)
                report = media_qc.inspect_shot(pending, expected_frames=shot['count'],
                    static_limit=2., motion_floor=.001)
                _geometry(report, plan)
            except (RuntimeError, OSError, ValueError) as error:
                attempts.append(str(error)[-1800:])
                if attempt == 2:
                    raise RuntimeError(f'{shot["id"]}: {attempts[-1]}') from error
            else:
                check_cancel()
                pending.replace(output)
                receipt = {'version': VERSION, 'id': shot['id'], 'input_sha256': key,
                           'encoder': 'libx264', 'attempts': attempt, 'errors': attempts, 'qc': report}
                write_json(shot_dir / 'receipt.json', receipt)
                results.append(dict(receipt, reused=False))
                progress(index+1, f'{shot["id"]} lolos QC')
                break
    return {'version': VERSION, 'shots': results, 'engine': f'hyperframes@{local_capture.HYPERFRAMES}'}


def assemble(options, plan, rendered, folder, check_cancel):
    listing = []
    for shot, receipt in zip(plan['shots'], rendered['shots'], strict=True):
        check_cancel()
        relative = f'{shot["id"]}/picture.mp4'
        media_qc.verify_shot(folder / relative, receipt['qc'])
        listing.append(f"file '{relative}'\nduration {shot['count']/plan['fps']:.9f}\n")
    (folder / 'concat.txt').write_text(''.join(listing), encoding='utf-8')
    voice = options.audio == 'local_voice'
    candidate = folder / 'candidate.mp4'
    local_capture.run_process([
        shutil.which('ffmpeg') or 'ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y',
        '-f', 'concat', '-safe', '1', '-i', 'concat.txt',
        *(['-i', 'voice.wav', '-map', '1:a:0', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=9',
           '-c:a', 'aac', '-ar', '48000', '-ac', '2'] if voice else []),
        '-map', '0:v:0', '-c:v', 'copy', '-movflags', '+faststart', str(candidate),
    ], cwd=folder, log=folder / 'assemble.log', check_cancel=check_cancel, timeout=90)
    return {'version': VERSION, 'media_sha256': media_qc.digest(candidate)}


def final_qc(options, plan, assembly, folder, check_cancel):
    candidate, output = folder / 'candidate.mp4', folder / 'film.mp4'
    if media_qc.digest(candidate) != assembly['media_sha256']:
        raise ValueError('Master berubah sebelum QC final.')
    video = media_qc.inspect_shot(candidate, expected_frames=plan['expected_frames'],
        cut_frames=[shot['start'] for shot in plan['shots'][1:]], static_limit=2., motion_floor=.001)
    _geometry(video, plan)
    info = media_qc.probe(candidate)
    picture = next(stream for stream in info['streams'] if stream['codec_type'] == 'video')
    if picture['codec_name'] != 'h264' or Fraction(picture['r_frame_rate']) != plan['fps']:
        raise ValueError('Master harus H.264 dengan FPS konstan.')
    voice = options.audio == 'local_voice'
    audio = None
    if voice:
        audio = media_qc.inspect_master(candidate, expected_frames=plan['expected_frames'],
                                       size=tuple(plan['size']), expected_fps=plan['fps'])
        if not audio['passed']:
            raise ValueError(' '.join(audio['issues']))
    elif any(stream['codec_type'] == 'audio' for stream in info['streams']):
        raise ValueError('Track audio ditemukan pada ekspor tanpa audio.')
    check_cancel()
    # Keep the assembly checkpoint valid for subsequent final-QC retries.
    temporary = folder / 'verified.mp4'
    temporary.unlink(missing_ok=True)
    os.link(candidate, temporary)
    temporary.replace(output)
    return {'version': VERSION, 'passed': True, 'video': video, 'audio': audio,
            'video_path': 'cinematic/film.mp4', 'publication_allowed': False}
