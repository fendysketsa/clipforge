"""Render illustrated panels with a local FFmpeg camera and frame-exact edits."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event

import cinematic_media_qc as media
from . import comic_art
from .comic_script import FPS
from .local_capture import run_process

WIDTH, HEIGHT = SIZE = (1920, 1080)
TRANSITION_FRAMES = 12


def verify_installation():
    filters = subprocess.check_output(['ffmpeg', '-hide_banner', '-filters'], text=True, timeout=15)
    decoders = subprocess.check_output(['ffmpeg', '-hide_banner', '-decoders'], text=True, timeout=15)
    encoders = subprocess.check_output(['ffmpeg', '-hide_banner', '-encoders'], text=True, timeout=15)
    if ('librsvg' not in decoders or 'libx264' not in encoders
            or not all(f' {name} ' in filters for name in ('zoompan', 'xfade', 'overlay', 'atempo'))):
        raise RuntimeError('Motion Comic memerlukan FFmpeg dengan librsvg, libx264, zoompan, xfade, overlay dan atempo.')
    return {'renderer': 'ffmpeg', 'fps': FPS, 'size': SIZE}


def artwork_path(folder, index):
    return folder / 'artwork' / f'{index:02d}.jpg'


def _hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _revision():
    return _hash([media.digest(path) for path in (__file__, comic_art.__file__)])


def plan(panels, voice, folder):
    revision = _revision()
    views = Counter()
    shots = []
    for index, (panel, timing) in enumerate(zip(panels, voice['timeline'], strict=True), 1):
        view = panel['view']
        artwork = artwork_path(folder, index)
        custom = media.digest(artwork) if artwork.is_file() else None
        variant = views[view]
        views[view] += 1
        shots.append({**timing, 'index': index, 'view': view, 'caption': panel['caption'],
                      'variant': variant, 'artwork': custom,
                      'camera': ('push', 'pan', 'pull', 'pan-back')[(index-1) % 4],
                      'transition': (None if index == len(panels)
                                     else 'smoothleft' if index % 6 == 0 else 'fade')})
    return {'revision': revision, 'shots': shots}


def _ffmpeg(args, folder, log, check_cancel, *, timeout=150):
    run_process(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-y', *args],
                cwd=folder, log=folder / log, check_cancel=check_cancel, timeout=timeout)


def _art_inputs(folder, scratch, shot):
    index = shot['index']
    badge = scratch / f'caption-{index:02d}.svg'
    badge.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="105" viewBox="0 580 1280 70">'
        f'{comic_art.caption_svg(shot["caption"])}</svg>', encoding='utf-8')
    if shot['artwork']:
        return artwork_path(folder, index), badge
    art = scratch / f'art-{index:02d}.svg'
    art.write_text(comic_art.panel_svg(shot['view'], shot['variant'], (WIDTH*2, HEIGHT*2)), encoding='utf-8')
    return art, badge


def _camera(index, camera, frames, *, stationary=False):
    start_z, end_z, start_x, end_x, start_y, end_y = {
        'push': (1.014, 1.125, .46, .57, .42, .39),
        'pull': (1.116, 1.022, .55, .46, .48, .50),
        'pan': (1.077, 1.092, .14, .84, .43, .57),
        'pan-back': (1.091, 1.077, .89, .13, .58, .37),
    }[camera]
    progress = '0' if stationary else f'(1-cos(PI*on/{max(1, frames-1)}))/2'
    zoom = f'{start_z}+({end_z-start_z:.8f})*{progress}'
    x = f'(iw-iw/zoom)*({start_x}+({end_x-start_x:.8f})*{progress})'
    y = f'(ih-ih/zoom)*({start_y}+({end_y-start_y:.8f})*{progress})'
    # Work at 2x resolution in 4:4:4 to limit the integer crop grid before
    # subsampling. The subtitle overlay never moves with the picture.
    return (f'[{index}:v]scale={WIDTH*2}:{HEIGHT*2}:out_color_matrix=bt709,format=yuv444p,'
            f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}[cam{index}];"
            f'[{index+1}:v]format=yuva444p[badge{index}];'
            f'[cam{index}][badge{index}]overlay=y=870:format=yuv444[shot{index}]')


def _segment(folder, shot, following, art, next_art, check_cancel):
    frames = shot['frames']
    chain = _camera(0, shot['camera'], frames)
    files = list(art)
    source = 'shot0'
    if following:
        chain += ';' + _camera(2, following['camera'], TRANSITION_FRAMES+1, stationary=True)
        start = (frames-TRANSITION_FRAMES-1) / FPS
        chain += (f';[shot0][shot2]xfade=transition={shot["transition"]}'
                  f':duration={TRANSITION_FRAMES/FPS}:offset={start:.8f}[edit]')
        files.extend(next_art)
        source = 'edit'
    target = folder / f'panel-{shot["index"]:02d}.mp4'
    pending = target.with_suffix('.pending.mp4')
    try:
        _ffmpeg([*(arg for file in files for arg in ('-threads', '1', '-i', str(file))),
                 '-filter_complex_threads', '2', '-filter_complex', chain, '-map', f'[{source}]', '-an',
                 '-frames:v', str(frames), '-fps_mode', 'passthrough',
                 '-c:v', 'libx264', '-threads', '4', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
                 '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                 '-video_track_timescale', str(FPS*1000), str(pending)],
                folder, f'panel-{shot["index"]:02d}.log', check_cancel)
        video = media.probe(pending)['streams'][0]
        if int(video.get('nb_frames', 0)) != frames:
            raise ValueError(f'Jumlah frame panel {shot["index"]} berbeda dari timeline.')
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def media_matches(file, sha):
    try:
        return bool(sha) and media.digest(file) == sha
    except OSError:
        return False


def segments_match(folder, receipt):
    return all(media_matches(folder / f'panel-{row["index"]:02d}.mp4', row['sha256'])
               for row in receipt['segments'])


def _workers():
    available_kib = next((int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                          if line.startswith('MemAvailable:')), 0)
    return 2 if len(os.sched_getaffinity(0)) >= 8 and available_kib >= 6 * 1024**2 else 1


def render(storyboard, folder, check_cancel, progress):
    shots = storyboard['shots']
    complete = {}
    stop = Event()

    def check_worker():
        check_cancel()
        if stop.is_set():
            raise RuntimeError('Render panel dihentikan.')

    def render_panel(index, scratch):
        check_worker()
        shot = shots[index]
        following = shots[index+1] if index+1 < len(shots) else None
        visual_fields = ('view', 'caption', 'variant', 'artwork', 'camera')
        key = _hash([storyboard['revision'], shot['frames'], shot['transition'],
                     [shot[k] for k in visual_fields],
                     [following[k] for k in visual_fields] if following else None])
        target = folder / f'panel-{shot["index"]:02d}.mp4'
        cache = target.with_suffix('.json')
        try:
            prior = json.loads(cache.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            prior = {}
        if isinstance(prior, dict) and prior.get('key') == key and media_matches(target, prior.get('sha256')):
            return prior, True
        with TemporaryDirectory(prefix=f'panel-{shot["index"]:02d}-', dir=scratch) as temporary:
            work = Path(temporary)
            art = _art_inputs(folder, work, shot)
            next_art = _art_inputs(folder, work, following) if following else None
            _segment(folder, shot, following, art, next_art, check_worker)
            row = {'index': shot['index'], 'frames': shot['frames'], 'key': key, 'sha256': media.digest(target)}
            pending = work / cache.name
            pending.write_text(json.dumps(row), encoding='utf-8')
            pending.replace(cache)
        return row, False

    with TemporaryDirectory(prefix='scratch-', dir=folder) as scratch, ThreadPoolExecutor(max_workers=_workers()) as pool:
        jobs = [pool.submit(render_panel, index, scratch) for index in range(len(shots))]
        try:
            for job in as_completed(jobs):
                row, reused = job.result()
                complete[row['index']] = row, reused
                progress(len(complete), 'Merender kamera dan transisi panel')
        finally:
            stop.set()
    ordered = [complete[index] for index in sorted(complete)]
    return {'storyboard': storyboard, 'segments': [row for row, _ in ordered],
            'reused': sum(reused for _, reused in ordered)}


def assemble(rendered, folder, check_cancel):
    concat = folder / 'panels.ffconcat'
    concat.write_text('ffconcat version 1.0\n' + ''.join(
        f'file panel-{row["index"]:02d}.mp4\nduration {row["frames"]/FPS:.9f}\n'
        for row in rendered['segments']), encoding='utf-8')
    target = folder / 'candidate.mp4'
    pending = target.with_suffix('.pending.mp4')
    try:
        _ffmpeg(['-f', 'concat', '-safe', '1', '-i', str(concat), '-i', str(folder / 'narration.wav'),
                 '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-video_track_timescale', str(FPS*1000),
                 '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart', str(pending)],
                folder, 'assembly.log', check_cancel)
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    return {'media_sha256': media.digest(target)}


def final_qc(voice, folder, check_cancel):
    check_cancel()
    candidate = folder / 'candidate.mp4'
    report = media.inspect_master(candidate, expected_frames=voice['frames'], size=SIZE,
                                  expected_fps=FPS, film_delivery=True, check_motion=True)
    check_cancel()
    if not report['passed']:
        raise ValueError(' '.join(report['issues']))
    # Keep the assembly checkpoint valid for retry, sharing bytes on disk.
    pending = folder / 'film.pending.mp4'
    pending.unlink(missing_ok=True)
    try:
        pending.hardlink_to(candidate)
        pending.replace(folder / 'film.mp4')
    finally:
        pending.unlink(missing_ok=True)
    return {'passed': True, 'video_path': 'comic/film.mp4', 'video': report}
