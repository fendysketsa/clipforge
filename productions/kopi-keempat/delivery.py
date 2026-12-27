"""V5 local render queue, per-shot receipts, master timeline and comparison."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import fcntl
from functools import partial
from hashlib import sha256
import json
from math import atan2, ceil, cos, dist, hypot, remainder, sin, tau
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

import cairo
import cv2

from film import actor, score, shot_plan
from actors import HAIR, arm, art, blend_fingers
from character_model import HARUN_FACE
import natural
import render
from story import DURATION, FPS, H, HERE, N, OUT
from village import context, crown_plate, live_landscape, plate, soft_landscape, stall, counter

import cinematic_media_qc as media_qc
import facebook_timeline as tracks

SIZE = (render.WIDTH, render.HEIGHT)
BASELINE = OUT / 'Kopi-Keempat-v4.mp4'
MASTER = OUT / 'Kopi-Keempat-v5.mp4'
COMPARE = OUT / 'Kopi-Keempat-v4-vs-v5.mp4'
CACHE = OUT / '.v5-cache'
MEDIA = HERE.parents[1] / 'backend/outputs/kopi-keempat-v5'


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def shots():
    return [
        dict(id=f'shot-{index:02d}', kind=kind, start=ceil(start*FPS), end=ceil(end*FPS),
             lens=[x, y, z0, z1], axis='harun-left/nisa-right', location='warung' if kind != 'insert_cat' else 'jalan desa')
        for index, (kind, start, end, x, y, z0, z1) in enumerate(shot_plan(natural=True), 1)
    ]


def clock(frame):
    return frame / FPS


def scene_data(plan):
    """Bake the actual authored curves to independent, seekable frame tracks."""
    from itertools import groupby

    rows, a, _ = score()
    timeline = tracks.create(fps=FPS, duration=DURATION, actors=(H, N), objects=('cup', 'phone', 'Oyen'))

    def add(kind, name=None, identity=None):
        return tracks.add_track(timeline, kind, track_id=name, actor=identity)['id']

    def event(track, first, last, action, **payload):
        tracks.add_event(timeline, track, clock(first), clock(last), action, payload=payload, easing='hold')

    camera, transition, dialogue, subtitle = (add(kind) for kind in ('camera', 'transition', 'dialogue', 'subtitle'))
    for shot in plan:
        event(camera, shot['start'], shot['end'], shot['kind'], lens=shot['lens'], axis=shot['axis'], scene=shot['id'])
        event(transition, shot['start'], shot['start']+1, 'cut', scene=shot['id'])
    for row in rows:
        first, last = (ceil(row[k]*FPS-.5) for k in ('start', 'end'))
        if last > first:
            event(dialogue, first, last, 'speak', actor=row['actor'], text=row['text'])
        first, last = ceil((row['start']-.03)*FPS), ceil((row['end']+.045)*FPS)
        if first < last:
            event(subtitle, first, last, 'display', text=row['text'])
    for kind, name, label in (
        ('background', 'background', 'rice-fields'), ('midground', 'midground', 'stall'),
        ('foreground', 'foreground', 'counter'), ('environment', 'environment', 'wind'),
        ('lighting', 'lighting', 'golden-hour'), ('particle', 'particle', 'dust-and-steam'),
        ('music', 'ambience', 'approved-local-bed'),
    ):
        event(add(kind, name), 0, FPS*DURATION, label)

    # Decimal precision is sufficient for metadata; the renderer solves the same
    # curve at exact frame indices using its original full-precision values.
    def values(*items):
        return [round(value, 5) for value in items]

    data = {}
    samples = {who: [actor(clock(i), who == H, natural=True, sample_only=True)
                     for i in range(FPS*DURATION)] for who in (H, N)}
    for who, series in samples.items():
        body = add('character', identity=who)
        face = add('facial', f'face:{who}')
        gaze = add('facial', f'gaze:{who}')
        mouth = add('mouth', f'mouth:{who}')
        for key, grouped in groupby(enumerate(series), key=lambda item: (
            item[1]['acting'].state, item[1]['acting'].emotion, item[1]['acting'].intention, item[1]['acting'].target)):
            items = list(grouped)
            lo, hi = items[0][0], items[-1][0]+1
            state, emotion, intention, target = key
            event(body, lo, hi, state, actor=who, emotion=emotion, intention=intention, target=target)
        event(face, 0, len(series), 'blend', actor=who)
        event(gaze, 0, len(series), 'follow-attention', actor=who)
        event(mouth, 0, len(series), 'pcm-visemes', actor=who)
        data[body] = [values(*item['head'], *item['shoulder'], *item['elbow'], *item['pose'].wrist,
                             item['pose'].angle, item['pose'].grip, item['pose'].opening,
                             item['pose'].point, item['pose'].two, item['pose'].scratch,
                             item['pose'].scratch_curl, item['chain'].elbow_z, item['chain'].wrist_z,
                             item['pose'].index_curl)
                      for item in series]
        data[face] = [values(item['blink'], item['brow'], item['smile'],
                             item['acting'].reaction) for item in series]
        data[gaze] = [values(item['gaze'], item['acting'].focus) for item in series]
        data[mouth] = [values(item['jaw'], item['round'], item['spread']) for item in series]

    for kind, cue, owner in (('cup', natural.sip_cue(a), H), ('phone', natural.phone_cue(a), N)):
        identifier = add('props', kind)
        marks = [0, *(ceil(t*FPS) for t in cue.moments), FPS*DURATION]
        for phase, lo, hi in zip(('idle', 'preparation', 'anticipation', 'approach', 'contact',
                                   'execution', 'release', 'recovery'), marks[:-1], marks[1:], strict=True):
            if lo < hi:
                event(identifier, lo, hi, phase, object=kind, actor=owner)
        if kind == 'cup':
            data[kind] = [values(item['cup'].x, item['cup'].y, item['cup'].angle)
                          for item in samples[H]]
        else:
            data[kind] = [values(*item['pose'].device, item['pose'].roll, item['pose'].depth,
                                 item['pose'].grip, item['pose'].tap) for item in samples[N]]
    animal = add('props', 'oyen')
    insert = next(shot for shot in plan if shot['kind'] == 'insert_cat')
    event(animal, insert['start'], insert['end'], 'sleep', object='Oyen')
    sfx = add('sfx')
    for name, start, end in (
        ('cup-table-opening', .29, .63),
        ('phone-notification', a[7]-.48, a[7]+.05),
        ('phone-input', a[9]+.12, a[9]+.95),
        ('harun-breath', a[11]-.24, a[11]),
        ('phone-table', a[16]-.32, a[16]+.52),
        ('bike-rattle', a[21], a[23]-.12),
        ('sleeve-cup', natural.sip_cue(a).approach, natural.sip_cue(a).approach+.53),
        ('sip', natural.sip_cue(a).contact+.07, natural.sip_cue(a).contact+.36),
        ('cup-set-down', natural.sip_cue(a).release, natural.sip_cue(a).release+.30),
    ):
        event(sfx, ceil(start*FPS), ceil(end*FPS), name)

    return dict(timeline=tracks.manifest(timeline), samples=data,
                columns={
                    'character': ['head_x','head_y','head_angle','shoulder_x','shoulder_y','elbow_x','elbow_y',
                                  'wrist_x','wrist_y','wrist_angle','grip','open','point','two','scratch','scratch_curl',
                                  'elbow_z','wrist_z','index_curl'],
                    'face': ['blink','brow','smile','reaction'], 'gaze': ['eye','target_weight'],
                    'mouth': ['jaw','round','spread'], 'cup': ['x','y','tilt'],
                    'phone': ['x','y','roll','depth','grip','tap'],
                }, scenes=plan, seed=natural.SEED), samples


def silhouette(outline):
    """Use the actual drawing paths without touching the renderer's context."""
    path = cairo.Context(cairo.RecordingSurface(cairo.CONTENT_ALPHA, None))
    path.move_to(*outline[0])
    for segment in outline[1:]:
        if len(segment) == 2:
            path.line_to(*segment)
        else:
            path.curve_to(*segment)
    path.close_path()
    return path


def anatomy_issues(take):
    shoulder, joint, pose = take['shoulder'], take['elbow'], take['pose']
    wrist, chain = pose.wrist, take['chain']
    model = natural.ARM
    upper = dist((*shoulder, 0.), (*joint, chain.elbow_z))
    lower = dist((*joint, chain.elbow_z), (*wrist, chain.wrist_z))
    if abs(upper-model.upper) > .01 or abs(lower-model.lower) > .01:
        yield 'bone_length'
    # Enough projected space for the cuff, elbow and palm silhouettes.
    if dist(shoulder, joint) < .55*model.upper or dist(joint, wrist) < .50*model.lower:
        yield 'collapsed_arm'
    angle = atan2(wrist[1]-joint[1], wrist[0]-joint[0])
    if abs(remainder(pose.angle-angle, tau)) > .62:
        yield 'wrist_bend'
    if take['actor'] != H:
        return
    head = natural.Transform2D(*take['head'])
    face = head.compose(natural.Transform2D(take['turn']*7, take['down']*5))
    profile = silhouette(HARUN_FACE.contour(take['jaw']))
    if not take['neck'] or not all(profile.in_fill(*face.inverse_point(take['body'].point(pt)))
                                   for pt in take['neck']):
        yield 'exposed_neck_seam'
    if pose.scratch:
        hand = natural.Transform2D(*wrist, pose.angle)
        tips = [hand.point(finger[-1]) for finger in blend_fingers(True, pose)]
        if any(abs(y) < 20 and -33 < x < 84 for x, y in map(face.inverse_point, tips)):
            yield 'fingers_over_eyes'
        if take['scratch_target'] is not None:
            hair = silhouette(HAIR)
            if not all(hair.in_fill(*head.inverse_point(pt)) for pt in tips[:2]):
                yield 'missed_hair'
            if joint[0] >= shoulder[0] or dist(tips[1], take['scratch_target']) > 1.:
                yield 'scratch_alignment'


def elbow_artifact(take, surface):
    """Check the same ink and fill the renderer draws, with no backdrop to mask holes."""
    man = take['actor'] == H
    pose = take['pose']
    ex, ey = joint = take['elbow']
    dx, dy = pose.wrist[0]-ex, pose.wrist[1]-ey
    length = hypot(dx, dy)
    if not length:
        return True
    ux, uy = dx/length, dy/length
    center = surface.get_width()//2
    old = art.C
    try:
        ctx = context(surface)
        ctx.set_operator(cairo.OPERATOR_CLEAR)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        ctx.translate(center-ex, center-ey)
        arm(man, take['shoulder'], pose, joint, body=take['body'])
    finally:
        art.C = old

    surface.flush()
    pixels = memoryview(surface.get_data()).cast('I')  # native Cairo ARGB32
    stride = surface.get_stride()//4
    red_floor = 175 if man else 120
    # Sample the core of the bend where neither a crease nor edge ink belongs.
    for along in range(-8, 28):
        for across in (-4, 0, 4):
            x = round(center + along*ux - across*uy)
            y = round(center + along*uy + across*ux)
            pixel = pixels[y*stride+x]
            if pixel >> 24 < 250 or (pixel >> 16) & 255 < red_floor:
                return True
    return False


def inspect_poses(plan, samples):
    rows, a, _ = score()
    report = {}
    if plan[0]['start'] != 0 or plan[-1]['end'] != FPS*DURATION or any(
            x['end'] != y['start'] for x, y in zip(plan, plan[1:])):
        raise ValueError('Shot tidak menutup timeline frame dengan tepat.')

    phone_rest = (146., 562.)
    sip = natural.sip_cue(a)
    scratch = natural.scratch_cue(a[11])
    elbow_patch = cairo.ImageSurface(cairo.FORMAT_ARGB32, 96, 96)
    for shot in plan:
        contact = {'held_phone': 0, 'held_cup': 0, 'rim_at_lips': 0, 'scratch_at_temple': 0}
        movement = {H: [], N: []}
        spoken = {H: 0, N: 0}
        checks = []
        max_elbow_step = 0.
        peak_hinge = 0.
        start, end = shot['start'], shot['end']
        for seq in zip(samples[H][start:end], samples[N][start:end], strict=True):
            h, n = seq
            f = start + len(movement[H])
            time = clock(f)
            cup, phone = h['cup'], n['pose']
            if cup.y < 579 - 1e-5:
                contact['held_cup'] += 1
                if h['pose'].grip < .999 or dist(cup.wrist, h['pose'].wrist) > .2:
                    checks.append((f, 'cup_grip'))
            if sip.contact <= time < sip.execution:
                contact['rim_at_lips'] += 1
                if dist(cup.point(natural.MUG_LIP), h['lips']) > .1:
                    checks.append((f, 'sip_rim'))
            if scratch.contact <= time <= scratch.execution:
                contact['scratch_at_temple'] += 1
                if h['scratch_target'] is None or h['pose'].scratch < .999 or h['pose'].grip > .01 or cup.y != 579:
                    checks.append((f, 'scratch_contact'))
            if phone.grip >= .99999:
                contact['held_phone'] += 1
                u, v = blend_fingers(False, phone)[1][1]
                c, s = cos(phone.angle), sin(phone.angle)
                dx = phone.wrist[0] + .96*u*c - .94*v*s - phone.device[0]
                dy = (phone.wrist[1] + .96*u*s + .94*v*c - phone.device[1]) / phone.depth
                c, s = cos(phone.roll), sin(phone.roll)
                if not (-32 < dx*c + dy*s < 32 and -94 < dy*c - dx*s < 30):
                    checks.append((f, 'phone_grip'))
            if time >= natural.phone_cue(a).contact and (dist(phone.device, phone_rest) > .01 or abs(phone.depth-.28) > .001):
                checks.append((f, 'phone_support'))
            # Counter support and the two independently blocked props.
            if cup.y > 579 + .01 or abs((962-phone.device[0])-(313+cup.x)) < 113:
                checks.append((f, 'prop_collision_or_support'))
            for take in seq:
                who, elbow, wrist = take['actor'], take['elbow'], take['pose'].wrist
                checks.extend((f, issue) for issue in anatomy_issues(take))
                if elbow_artifact(take, elbow_patch):
                    checks.append((f, f'elbow_ink_or_gap:{who}'))
                # A near arm can cross its own projection. Measure the hinge
                # in three dimensions before projecting it onto the drawing.
                bend = take['chain'].flexion
                peak_hinge = max(peak_hinge, bend)
                movement[who].append(tuple(round(v, 1) for v in (*take['head'], take['blink'], take['gaze'])))
                if not .535 <= bend <= 2.445 or not -.55 <= take['gaze'] <= 1.05:
                    checks.append((f, 'gaze_or_hinge'))
                if f > 0:
                    previous = samples[who][f-1]
                    step = dist(elbow, previous['elbow'])
                    max_elbow_step = max(max_elbow_step, step)
                    if step > 22 or dist(wrist, previous['pose'].wrist) > 24 or dist(take['head'], previous['head']) > 12:
                        checks.append((f, 'pose_jump'))
                if take['jaw'] > .06:
                    spoken[who] += 1
                    if not any(row['actor'] == who and row['start']-1/FPS <= time < row['end']+1/FPS for row in rows):
                        checks.append((f, 'lip_sync'))
        variety = {who: len(set(history)) / len(history) for who, history in movement.items()}
        if shot['kind'] != 'insert_cat' and min(variety.values()) < .23:
            checks.append((start, 'static_or_repeated_actor'))
        report[shot['id']] = dict(passed=not checks, issues=checks[:24], contact_frames=contact,
                                  raster_checked_arms=2*(end-start),
                                  max_elbow_step_px=round(max_elbow_step, 3), max_hinge_rad=round(peak_hinge, 4),
                                  motion_variety=variety, voiced_frames=spoken,
                                  visual_identity='fixed assets; inspect silhouette and expression in comparison')
    return report


def run_ffmpeg(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-y', *map(str, args)],
                   check=True, timeout=300)


def choose_encoder(preferred):
    if preferred != 'cpu':
        try:
            run_ffmpeg('-f', 'lavfi', '-i', 'color=size=1920x1080:rate=24', '-frames:v', 1,
                       '-c:v', 'h264_nvenc', '-f', 'null', '-')
            return 'h264_nvenc'
        except (OSError, subprocess.SubprocessError):
            if preferred == 'gpu':
                raise
            print('NVENC tidak dapat dipakai; memakai libx264.', flush=True)
    return 'libx264'


def workers():
    memory = next((int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:')), 0)
    return max(1, min(4, len(os.sched_getaffinity(0))//3, memory//(850*1024)))


def revision():
    assets = [
        *(HERE/name for name in ('actors.py', 'character_model.py', 'film.py', 'insert.py', 'natural.py', 'performance.py',
                                 'render.py', 'story.py', 'village.py')),
        HERE.parent / 'copet-pasar/art.py', HERE.parent / 'figure_rig.py',
        HERE.parents[1] / 'backend/animation_rig.py',
        Path(natural.viseme_track.__code__.co_filename),
        HERE.parents[1] / 'backend/local_character_motion.py',
        HERE.parents[1] / 'backend/film_neural_voice.py', Path(media_qc.__file__),
        OUT / 'timeline.json', OUT / 'mix.wav',
    ]
    signatures = ''.join(media_qc.digest(path) for path in assets)
    version = subprocess.check_output(['ffmpeg', '-version']).splitlines()[0]
    return sha256(signatures.encode() + version).hexdigest()


def load_receipt(path, key):
    try:
        data = json.loads(path.with_suffix('.json').read_text())
        if data['key'] == key:
            media_qc.verify_shot(path, data['media'])
            return data['media']
    except (OSError, ValueError, KeyError):
        return None
    return None


def capture(plan, encoder, force):
    key = revision()
    queue, selected, results = [], {}, {}
    if force and force not in {shot['id'] for shot in plan}:
        raise ValueError(f'Shot tidak tersedia: {force}')
    for shot in plan:
        identity = shot['id']
        cache_key = sha256(f'{key}:{identity}:{shot["start"]}:{shot["end"]}:{encoder}:{FPS}:{SIZE}'.encode()).hexdigest()
        path = CACHE / f'{identity}-{cache_key[:20]}.mp4'
        selected[identity] = path
        existing = load_receipt(path, cache_key)
        if existing is not None and force != identity:
            results[identity] = dict(reused=True, media=existing)
        elif not force or force == identity:
            queue.append((shot, cache_key, path))

    if queue:
        for layer in (live_landscape, stall, counter):
            plate(layer)
        crown_plate()
        soft_landscape()
        with TemporaryDirectory(prefix='shot-', dir=CACHE) as temporary, ProcessPoolExecutor(max_workers=workers()) as pool:
            work = Path(temporary)

            def submit(shot):
                return pool.submit(partial(render.segment, natural=True, encoder=encoder),
                                   (work/f'{shot["id"]}.mp4', shot['start'], shot['end']))

            pending = [(shot, cache_key, path, submit(shot)) for shot, cache_key, path in queue]
            for shot, cache_key, path, task in pending:
                identity = shot['id']
                movie = work / f'{identity}.mp4'
                for attempt in (1, 2):
                    try:
                        task.result()
                        media = media_qc.inspect_shot(movie, expected_frames=shot['end']-shot['start'],
                                                      static_limit=2.0, motion_floor=.00055)
                        if not media['passed'] or (media['width'], media['height']) != SIZE or media['fps'] != FPS:
                            raise ValueError(f'{identity}: {media["issues"]}')
                    except (RuntimeError, OSError, ValueError):
                        if attempt == 2:
                            raise
                        task = submit(shot)
                    else:
                        metadata = movie.with_suffix('.json')
                        write_json(metadata, dict(key=cache_key, media=media))
                        movie.replace(path)
                        metadata.replace(path.with_suffix('.json'))
                        results[identity] = dict(reused=False, attempts=attempt, media=media)
                        print(f'{identity} lolos ({media["decoded_frames"]} frame)', flush=True)
                        break
    if len(results) != len(plan):
        print(f'{force} telah disimpan. Jalankan --v5 untuk melengkapi {len(plan)-len(results)} shot cache.', flush=True)
        return None, results
    return [selected[shot['id']] for shot in plan], results


def assemble(folder, plan, paths):
    listing = folder / 'cuts.txt'
    listing.write_text(''.join(f"file '{path}'\nduration {(shot['end']-shot['start'])/FPS:.9f}\n"
                               for shot, path in zip(plan, paths, strict=True)), encoding='utf-8')
    pcm = folder / 'mix-v5.wav'
    natural.mix_audio(pcm)
    candidate = folder / MASTER.name
    run_ffmpeg('-f', 'concat', '-safe', 0, '-i', listing, '-i', pcm, '-map', '0:v:0', '-map', '1:a:0',
               '-c:v', 'copy', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', '48000', '-c:a', 'aac',
               '-b:a', '192k', '-metadata', 'title=Kopi Keempat V5', '-movflags', '+faststart', candidate)
    return candidate


def comparison(before, after, path):
    # Five excerpts, kept on the dialogue clock. Only V5 audio is played.
    ranges = ((0., 3.5), (17.5, 19.9), (21.82, 25.4), (33.72, 35.3), (55.0, 60.))
    filters = (
        '[0:v]scale=960:540[old];[1:v]scale=960:540[new];[old][new]hstack,'
        "drawtext=font=DejaVu Sans:text='V4  Baseline':x=26:y=24:fontsize=25:fontcolor=white:box=1:boxcolor=black@0.64,"
        "drawtext=font=DejaVu Sans:text='V5  Acting + IK':x=986:y=24:fontsize=25:fontcolor=white:box=1:boxcolor=black@0.64[view]"
    )
    playlist = path.parent / 'compare.txt'
    entries = []
    for index, (start, end) in enumerate(ranges):
        start_frame, end_frame = round(start*FPS), round(end*FPS)
        start, duration = f'{start_frame/FPS:.9f}', f'{(end_frame-start_frame)/FPS:.9f}'
        excerpt = path.parent / f'compare-{index}.mkv'
        # Decode at most one excerpt on each input. Keeping five trim
        # branches in one graph buffers entire frames for later branches.
        run_ffmpeg('-filter_complex_threads', 2, '-threads', 2, '-ss', start, '-i', before,
                   '-threads', 2, '-ss', start, '-i', after, '-t', duration,
                   '-filter_complex', filters, '-map', '[view]', '-map', '1:a:0',
                   '-c:v', 'libx264', '-threads', 3, '-preset', 'veryfast', '-crf', 19,
                   '-c:a', 'pcm_s16le', excerpt)
        entries.append(f"file '{excerpt.name}'\nduration {duration}\n")
    playlist.write_text(''.join(entries), encoding='utf-8')
    run_ffmpeg('-f', 'concat', '-i', playlist, '-c:v', 'copy', '-c:a', 'aac', '-movflags', '+faststart', path)


def prepare_audio():
    filenames = ('mix.wav', 'timeline.json')
    if all((OUT / name).is_file() for name in filenames):
        return
    from voice import mix
    with TemporaryDirectory(prefix='score-', dir=OUT) as staging:
        work = Path(staging)
        mix(work)
        # Never combine a regenerated soundtrack with an incompatible edit.
        for name in filenames:
            old = OUT / name
            if old.is_file() and media_qc.digest(old) != media_qc.digest(work / name):
                raise ValueError(f'{name} yang sudah ada berbeda dari hasil naskah; pulihkan pasangan audio asli.')
        for name in filenames:
            if not (OUT / name).is_file():
                (work / name).replace(OUT / name)


def write_subtitles(destination):
    def stamp(seconds):
        millis = round(seconds*1000)
        whole, millis = divmod(millis, 1000)
        minute, second = divmod(whole, 60)
        hour, minute = divmod(minute, 60)
        return f'{hour:02d}:{minute:02d}:{second:02d},{millis:03d}'
    rows, _, _ = score()
    content = []
    for index, row in enumerate(rows, 1):
        lo = clock(ceil((row['start']-.03)*FPS))
        hi = clock(ceil((row['end']+.045)*FPS))
        content.append(f"{index}\n{stamp(lo)} --> {stamp(hi)}\n{row['text']}\n")
    destination.write_text('\n'.join(content), encoding='utf-8')


def expose(path, name=None):
    MEDIA.mkdir(parents=True, exist_ok=True)
    destination = MEDIA / (name or path.name)
    with TemporaryDirectory(prefix='.publish-', dir=MEDIA) as folder:
        pending = Path(folder) / destination.name
        try:
            os.link(path, pending)
        except OSError:
            shutil.copyfile(path, pending)
        pending.replace(destination)


def run(preferred='auto', force=None):
    cv2.setNumThreads(1)
    CACHE.mkdir(parents=True, exist_ok=True)
    started = monotonic()
    with (CACHE / 'render.lock').open('a') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Render V5 lain sedang berjalan.') from exc
        prepare_audio()
        plan = shots()
        timeline, samples = scene_data(plan)
        rig_qc = inspect_poses(plan, samples)
        if failures := {shot: result['issues'] for shot, result in rig_qc.items() if not result['passed']}:
            write_json(OUT / 'qc-v5-rig-failed.json', failures)
            raise ValueError(f'QC pose perlu revisi: {failures}')
        encoder = choose_encoder(preferred)
        print(f'{len(plan)} shot · {encoder} · {workers()} worker', flush=True)
        try:
            rendered, visual = capture(plan, encoder, force)
        except (RuntimeError, OSError) as exc:
            if preferred != 'auto' or encoder == 'libx264':
                raise
            encoder = 'libx264'
            print(f'NVENC terhenti; kembali ke libx264: {exc}', flush=True)
            rendered, visual = capture(plan, encoder, force)
        if rendered is None:
            return
        if not BASELINE.is_file():
            render.render(BASELINE)
        with TemporaryDirectory(prefix='delivery-', dir=OUT) as temporary:
            folder = Path(temporary)
            candidate = assemble(folder, plan, rendered)
            qc = media_qc.inspect_master(candidate, expected_frames=FPS*DURATION, size=SIZE,
                                         expected_fps=FPS, film_delivery=True)
            if not qc['passed']:
                raise ValueError(qc['issues'])
            baseline_qc = media_qc.inspect_master(BASELINE, expected_frames=FPS*DURATION, size=SIZE,
                                                  expected_fps=FPS, film_delivery=True)
            if not baseline_qc['passed']:
                raise ValueError(baseline_qc['issues'])
            side = folder / COMPARE.name
            comparison(BASELINE, candidate, side)
            subtitles = MASTER.with_suffix('.srt').name
            write_subtitles(folder / subtitles)
            payload = dict(master=qc, baseline=baseline_qc, encoder=encoder, workers=workers(),
                           seconds=round(monotonic() - started, 2),
                           reused=sum(item['reused'] for item in visual.values()),
                           scenes={shot['id']: dict(
                               kind=shot['kind'], start_frame=shot['start'], end_frame=shot['end'],
                               rig=rig_qc[shot['id']], media=visual[shot['id']]['media'],
                               reused=visual[shot['id']]['reused']) for shot in plan})
            write_json(folder/'qc-v5.json', payload)
            write_json(folder/'timeline-v5.json', timeline)
            pairs = [(candidate, MASTER), (side, COMPARE)]
            pairs.extend((folder/name, OUT/name) for name in ('qc-v5.json', 'timeline-v5.json', subtitles))
            for src, dst in pairs:
                src.replace(dst)
                expose(dst, 'qc.json' if dst.name == 'qc-v5.json' else None)
            expose(BASELINE)
            print(f'{MASTER.name} siap; {payload["seconds"]:.2f}s, {payload["reused"]} shot dari cache.', flush=True)
