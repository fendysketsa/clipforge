"""Local animatic for timing and blocking review; this renderer outputs no film master."""
from __future__ import annotations

from colorsys import hsv_to_rgb
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

import cinematic_media_qc as media
from render_process import terminate, track_session

from . import v6_cast, v6_cinematic, v6_voice_track
from .local_capture import run_process
from .v6_world import sample

SIZES = {'16:9': (640, 360), '9:16': (360, 640)}
PREVIEW = 'animatic.mp4'
STAGE = '#202c41'
TEXT = '#efe8d6'
MUTED = '#b8c7df'


def verify_installation():
    if not all(shutil.which(name) for name in ('ffmpeg', 'ffprobe')):
        raise RuntimeError('Animatik V6 memerlukan FFmpeg dan FFprobe lokal.')
    font(14)
    v6_cast.verify_library()


@lru_cache(maxsize=6)
def font(size):
    return ImageFont.truetype('DejaVuSans.ttf', size)


def fingerprint(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@lru_cache(maxsize=256)
def _colour(actor, seed):
    hue = int(fingerprint([actor, seed])[:4], 16) / 65536
    channels = hsv_to_rgb(hue, .44, .91)
    return tuple(round(value*255) for value in channels)


@lru_cache(maxsize=512)
def _wrap(text, max_width, size, lines):
    face = font(size)
    remaining = text.strip()
    wrapped = []
    for index in range(lines):
        sentence = remaining
        if face.getlength(sentence) > max_width:
            suffix = '…' if index == lines-1 else ''
            low, high = 0, len(sentence)
            while low < high:
                middle = (low + high + 1)//2
                if face.getlength(sentence[:middle] + suffix) <= max_width:
                    low = middle
                else:
                    high = middle-1
            end = low
            split = sentence.rfind(' ', 0, end + 1)
            if split > 0 and index < lines-1:
                end = split
            sentence, remaining = sentence[:end] + suffix, remaining[end:].lstrip()
        else:
            remaining = ''
        wrapped.append(sentence)
        if not remaining:
            break
    return tuple(wrapped)


def _text(draw, text, xy, max_width, *, size=14, lines=1, fill=TEXT):
    for index, sentence in enumerate(_wrap(text, max_width, size, lines)):
        draw.text((xy[0], xy[1] + (size+5)*index), sentence, font=font(size), fill=fill)


def draw_frame(shot, scene, cast, objects, size, seed, frame, rigging=None, plates=None):
    snapshot, positions = sample(scene, frame)
    if rigging is not None:
        rigs, cues, fps = rigging
        return v6_cinematic.draw(shot, scene, snapshot, positions, size, rigs, cues, frame, fps, plates, seed=seed)
    width, height = size
    slide = Image.new('RGB', size, '#121a2a')
    draw = ImageDraw.Draw(slide)
    x0, y0, x1, y1 = 20, 88, width-20, height-94
    draw.rounded_rectangle((x0, y0, x1, y1), radius=12, fill=STAGE, outline='#405471', width=2)
    for division in (1, 2, 3):
        x = round(x0 + (x1-x0)*division/4)
        y = round(y0 + (y1-y0)*division/4)
        draw.line((x, y0+3, x, y1-3), fill='#2a3850')
        draw.line((x0+3, y, x1-3, y), fill='#2a3850')

    def point(pos):
        return (round(x0+33+(x1-x0-66)*pos[0]), round(y0+26+(y1-y0-56)*pos[1]))

    for actor, position in positions.items():
        x, y = point(position)
        target = snapshot['actors'][actor]['gaze']
        if target:
            target_pos = positions.get(target)
            if target_pos is None and target in snapshot['props']:
                prop = snapshot['props'][target]
                target_pos = positions.get(prop['holder'], prop['position'])
            if target_pos is not None:
                draw.line((x, y, *point(target_pos)), fill='#8293ae', width=1)

    labels = []
    for actor, position in positions.items():
        x, y = point(position)
        tint = cast[actor].color or _colour(actor, seed)
        radius = 12 if actor == shot['subject'] else 9
        pose = snapshot['actors'][actor]['pose']
        vertical = {'seated': .72, 'sleeping': .40}.get(pose, 1.)
        extent = max(4, round(radius*vertical))
        draw.ellipse((x-radius, y-extent, x+radius, y+extent), fill=tint,
                     outline=TEXT if actor == shot['subject'] else '#101c2d', width=2)
        labels.append((cast[actor].name, x, y+14))
    for identity, prop in snapshot['props'].items():
        position = positions.get(prop['holder'], prop['position'])
        x, y = point(position)
        if prop['holder']:
            x += 15 if prop['hand'] == 'right' else -15
            y -= 10
        radius = 8 if identity == shot['subject'] else 5
        draw.rectangle((x-radius, y-radius, x+radius, y+radius), fill='#efbb72', outline=TEXT)
        if not prop['holder']:
            labels.append((objects[identity], x, y+6))
    for title, x, y in labels:
        _text(draw, title, (max(x0+4, min(x-23, x1-86)), y), 84, size=12)

    _text(draw, f'ANIMATIK  /  {shot["number"]:02}  ·  {shot["framing"].upper()}',
          (20, 12), width-40, size=12, fill='#edb376')
    _text(draw, scene['title'], (20, 33), width-40, size=21)
    setting = ' · '.join(scene[key] for key in ('location', 'time_of_day', 'atmosphere') if scene[key])
    _text(draw, setting, (20, 62), width-40, size=12, fill=MUTED)
    lines = [f'{cast[line["actor"]].name}: {line["text"]}' for line in scene['dialogue']
             if line['start'] <= frame < line['end']]
    _text(draw, '  /  '.join(lines) if lines else shot['purpose'],
          (20, height-83), width-40, size=14, lines=2)
    draw.line((20, height-30, width-20, height-30), fill='#405471', width=1)
    scene_progress = frame/max(1, scene['frames']-1)
    draw.line((20, height-30, 20 + round((width-40)*scene_progress), height-30),
              fill='#edb376', width=2)
    return slide


def image_frames(shot):
    start, count = shot['offset'], shot['frames']
    return dict(first=start, middle=start+(count-1)//2, last=start+count-1)


def scene_art(folder, scene):
    return {plane: media.digest(path) for plane in v6_cinematic.PLANES
            if (path := v6_cinematic.plate_path(folder, scene, plane)).is_file()}


def frame_renderer(folder, options, shot, scene, cast, objects, rigging, art):
    size = SIZES[options.aspect]
    large = tuple(axis*2 for axis in size)
    plates = {plane: v6_cinematic.fitted_plate(v6_cinematic.plate_path(folder, scene['id'], plane), digest, large)
              for plane, digest in art.items()} if rigging is not None else None

    def draw(frame):
        return draw_frame(shot, scene, cast, objects, size, options.seed, frame, rigging, plates)

    return draw


def _encode(path, shot, frames, size, fps, check_cancel, log):
    width, height = size
    command = ['ffmpeg', '-v', 'error', '-nostdin', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24',
               '-video_size', f'{width}x{height}', '-framerate', str(fps), '-i', 'pipe:0',
               '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-threads', '1', '-pix_fmt', 'yuv420p',
               '-video_track_timescale', str(fps*1000), str(path)]
    with log.open('wb') as stream, subprocess.Popen(command, stdin=subprocess.PIPE, stderr=stream,
                                                    start_new_session=True) as process:
        track_session(process)
        try:
            for frame in range(shot['offset'], shot['offset'] + shot['frames']):
                if frame % 4 == 0 or frame == shot['offset']:
                    check_cancel()
                process.stdin.write(frames(frame).tobytes())
            process.stdin.close()
            if process.wait(timeout=20):
                raise RuntimeError('FFmpeg gagal membuat shot animatik.')
        except (BrokenPipeError, subprocess.TimeoutExpired) as error:
            terminate(process)
            raise RuntimeError('FFmpeg gagal membuat shot animatik: ' +
                               log.read_text(errors='replace')[-900:]) from error
        except BaseException:
            terminate(process)
            raise


def _inspect(path, size, fps, count, *, cut_frames=()):
    report = media.inspect_shot(path, expected_frames=count, require_motion=False, cut_frames=cut_frames)
    if not report['passed'] or (report['width'], report['height'], report['fps']) != (*size, fps):
        raise ValueError('QC animatik gagal: ' + ('; '.join(report['issues']) or 'Ukuran/FPS tidak sesuai.'))
    return report


def shot_file(folder, number):
    return folder / f'shot-{number:04d}.mp4'


def cached(path, receipt, key=None):
    try:
        if key is not None and receipt['key'] != key:
            return False
        media.verify_shot(path, receipt['video'])
    except (KeyError, OSError, TypeError, ValueError):
        return False
    return True


def capture(folder, options, story, plan, revision, check_cancel, progress, *, rigging=None, recordings=None):
    size = SIZES[options.aspect]
    scenes = {item['id']: item for item in plan['scenes']}
    cast = {item.id: item for item in story.characters}
    objects = {item.id: item.name for item in story.props}
    receipts, reused = [], 0
    art_by_scene = {scene: scene_art(folder, scene) for scene in scenes} if rigging is not None else {}
    recordings = recordings or {}
    voices = {scene: v6_voice_track.scene_revision(files) for scene, files in recordings.items()} if rigging else {}
    prepared_id = None
    label = 'Image View dan render sinematik' if rigging is not None else 'Animatik blocking'
    progress(0, label, len(plan['shots']))
    for shot in plan['shots']:
        check_cancel()
        scene = scenes[shot['scene']]
        art = art_by_scene.get(scene['id'], {})
        people, props = scene['snapshots'][0]['actors'], scene['snapshots'][0]['props']
        key = fingerprint([revision, size, options.fps, options.seed, shot, scene,
                           {key: cast[key].model_dump(mode='json') for key in people},
                           {key: objects[key] for key in props},
                           {key: rigging[0][key].kit.model_dump(mode='json') for key in people} if rigging else None,
                           art, voices.get(scene['id'], {})])
        path = shot_file(folder, shot['number'])
        metadata = path.with_suffix('.json')
        try:
            receipt = json.loads(metadata.read_text())
        except (OSError, ValueError):
            receipt = {}
        if cached(path, receipt, key):
            reused += 1
        else:
            if scene['id'] != prepared_id:
                prepared_id = scene['id']
                prepared_scene = v6_voice_track.for_picture(scene, recordings.get(prepared_id, {}), options.fps) if rigging else scene
            draw = frame_renderer(folder, options, shot, prepared_scene, cast, objects, rigging, art)
            stills = {frame: draw(frame) for frame in set(image_frames(shot).values())}
            images = {name: dict(frame=shot['start']-shot['offset']+frame,
                                 rgb_sha256=sha256(stills[frame].tobytes()).hexdigest())
                      for name, frame in image_frames(shot).items()}
            with TemporaryDirectory(prefix='render-', dir=folder) as temp:
                pending = Path(temp) / path.name
                for attempt in (1, 2):
                    log = path.with_suffix(f'.attempt-{attempt}.log')
                    try:
                        _encode(pending, shot, lambda frame: stills[frame] if frame in stills else draw(frame),
                            size, options.fps, check_cancel, log)
                        check_cancel()
                        report = _inspect(pending, size, options.fps, shot['frames'])
                    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                        if attempt == 2:
                            raise RuntimeError(f"{shot['scene']}/{shot['id']}: {error}") from error
                    else:
                        break
                receipt = dict(key=key, number=shot['number'], video=report, attempts=attempt, images=images)
                pending_metadata = Path(temp) / metadata.name
                pending_metadata.write_text(json.dumps(receipt), encoding='utf-8')
                check_cancel()
                pending.replace(path)
                pending_metadata.replace(metadata)
        receipts.append(receipt)
        progress(len(receipts), label, len(plan['shots']))
    return {'shots': receipts, 'reused': reused}


def assemble(folder, options, plan, check_cancel, *, recordings=None):
    with TemporaryDirectory(prefix='assemble-', dir=folder) as temp:
        pending = Path(temp) / PREVIEW
        concat = folder / 'shots.ffconcat'
        concat.write_text('ffconcat version 1.0\n' + ''.join(
            f'file {shot_file(folder, shot["number"]).name}\nduration {shot["frames"]/options.fps:.9f}\n'
            for shot in plan['shots']), encoding='ascii')
        inputs, tracks = [], ['-map', '0:v:0', '-c:v', 'copy']
        if any((recordings or {}).values()):
            voice = Path(temp)/'dialogue.wav'
            v6_voice_track.mix_wav(voice, plan, recordings, check_cancel)
            inputs = ['-i', str(voice)]
            tracks.extend(['-map', '1:a:0', '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-b:a', '160k'])
        run_process(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-f', 'concat', '-safe', '1', '-i', str(concat),
                     *inputs, *tracks, '-video_track_timescale', str(options.fps*1000),
                     '-movflags', '+faststart', str(pending)], cwd=folder, log=folder/'assembly.log',
                    check_cancel=check_cancel, timeout=120)
        check_cancel()
        pending.replace(folder / PREVIEW)
    return {'sha256': media.digest(folder / PREVIEW)}


def final_qc(folder, options, plan):
    report = _inspect(folder / PREVIEW, SIZES[options.aspect], options.fps, plan['frames'],
                      cut_frames=[shot['start'] for shot in plan['shots'][1:]])
    return {'passed': True, 'kind': 'blocking_animatic', 'video': report, 'unsupported': plan['unsupported'],
            'needs_review': bool(plan['unsupported']), 'publication_allowed': False}
