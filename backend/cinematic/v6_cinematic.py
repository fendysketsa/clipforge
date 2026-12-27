"""Cinematic staging shared by V6 Image View and the local video renderer."""
from functools import lru_cache
from io import BytesIO
from math import sin
from random import Random

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

from . import v6_environment
from .v6_locomotion import facing_at, stage_point, stage_scale, travel_at
from .v6_performance import sample_face
from .v6_rig import smooth
from .v6_world import sample

PLANES = ('background', 'foreground')
UPLOAD_LIMIT = 12 * 1024 * 1024
LENSES = {
    'establishing': (1., .5), 'wide': (1., .5), 'medium': (1.48, .61),
    'close': (2.38, .83), 'reaction': (2.15, .79), 'detail': (2.9, .78),
    'insert': (2.45, .58), 'over_shoulder': (1.7, .70), 'pov': (1.35, .65),
}
PALETTES = {
    'night': ((21, 32, 59), (72, 88, 132), (43, 51, 72), (104, 132, 206, 26)),
    'twilight': ((72, 60, 99), (234, 163, 126), (79, 68, 83), (255, 173, 113, 18)),
    'day': ((69, 108, 133), (195, 212, 190), (102, 113, 112), (255, 229, 178, 10)),
    'neutral': ((54, 67, 91), (146, 158, 172), (79, 88, 105), (183, 190, 223, 10)),
}


def plate_path(folder, scene, plane):
    return folder / 'scene-art' / f'{scene}-{plane}.png'


def decode_plate(file):
    data = file.read(UPLOAD_LIMIT + 1)
    if len(data) > UPLOAD_LIMIT:
        raise ValueError('Gambar adegan maksimal 12 MB.')
    try:
        with Image.open(BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as source:
            if source.width * source.height > 26_000_000 or getattr(source, 'is_animated', False):
                raise ValueError('Gunakan gambar diam hingga 26 megapiksel.')
            image = ImageOps.exif_transpose(source).convert('RGBA')
            image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            return image
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError('Gunakan gambar JPEG, PNG, atau WebP yang dapat dibaca.') from error


@lru_cache(maxsize=6)
def fitted_plate(path, digest, size):
    # Digest keeps an overwrite from returning a previously fitted plate.
    with Image.open(path) as image:
        return ImageOps.fit(image.convert('RGBA'), size, Image.Resampling.LANCZOS)


def _palette(value):
    time = set((value or '').casefold().replace('-', ' ').split())
    if time & {'malam', 'night', 'midnight'}:
        return 'night'
    if time & {'senja', 'fajar', 'subuh', 'dawn', 'dusk', 'sunset', 'sunrise'}:
        return 'twilight'
    if time & {'pagi', 'siang', 'sore', 'day', 'morning', 'noon', 'afternoon'}:
        return 'day'
    return 'neutral'


@lru_cache(maxsize=8)
def _stage(size, palette):
    """Backdrop without story-specific scenery; uploaded plates supply the location."""
    width, height = size
    top, bottom, floor, _ = PALETTES[palette]
    base = Image.new('RGB', size)
    draw = ImageDraw.Draw(base)
    horizon = .65
    for y in range(height):
        level = y / height
        if level < horizon:
            a, b = top, bottom
            u = smooth(level / horizon)
        else:
            a = tuple(round(value * 1.23) for value in floor)
            b = floor
            u = (level - horizon) / (1 - horizon)
        color = tuple(round(c + (d - c) * u) for c, d in zip(a, b, strict=True))
        draw.line((0, y, width, y), fill=color)
    return base


@lru_cache(maxsize=6)
def _vignette(size):
    mask = Image.radial_gradient('L').resize(size, Image.Resampling.BICUBIC)
    return mask.point(lambda value: round(max(0, value-70)*.53))


def _blend(start, end, amount):
    return start + (end-start)*amount


def camera_at(shot, scene, snapshot, positions, rigs, size, frame):
    """Return an aspect-preserving camera center and zoom on the stage clock."""
    width, height = size
    subject, framing = shot['subject'], shot['framing']
    settings = shot.get('camera') or {}
    focal_frame = frame
    if not settings.get('follow_subject', True):
        snapshot, positions = sample(scene, shot['offset'])
        focal_frame = shot['offset']
    zoom, eye_line = LENSES[framing]
    actor = positions.get(subject)
    prop = snapshot['props'].get(subject)
    center = (.5, .5)
    if actor is not None and zoom > 1:
        x, y = stage_point(actor)
        rig = rigs[subject]
        stature = rig.kit.stage_height * min(width, height) / height
        center = (x, y - stature*eye_line)
        if framing in {'close', 'detail', 'reaction'}:
            zoom = max(zoom, min(3.5, .99/stature))
            focus = rig.kit.camera_focus
            if focus is not None:
                anchor_x, anchor_y = rig.rest_world[focus.joint].point(focus.offset)
                scale = stage_scale(size, rig.kit)
                facing = facing_at(scene,snapshot,subject,focal_frame,rig.kit)
                center = (x+anchor_x*scale*facing/width, y+anchor_y*scale/height+.055/zoom)
        if framing in {'pov', 'over_shoulder'}:
            gaze = snapshot['actors'][subject]['gaze']
            target = positions.get(gaze)
            if target is not None:
                target_x, target_y = stage_point(target)
                other = rigs[gaze].kit.stage_height * min(width, height) / height
                portion = .79 if framing == 'pov' else .61
                center = (_blend(x, target_x, portion), _blend(center[1], target_y-other*.70, portion))
    elif prop is not None and zoom > 1:
        x, y = stage_point(positions.get(prop['holder'], prop['position']))
        center = (x, y - (.18 if prop['holder'] else .03))
    elif positions and zoom > 1:
        center = (sum(stage_point(pos)[0] for pos in positions.values()) / len(positions), .50)
    phase = smooth(max(0., min(1., (frame-shot['offset'])/max(1, shot['frames']-1))))
    center = settings.get('center') or center
    if settings.get('end_center') is not None:
        center = tuple(_blend(a, b, phase) for a, b in zip(center, settings['end_center'], strict=True))
    zoom = settings.get('zoom') or zoom
    if settings.get('end_zoom') is not None:
        zoom = _blend(zoom, settings['end_zoom'], phase)
    edge = .5 / zoom
    return tuple(max(edge, min(1-edge, axis)) for axis in center), zoom


def _crop(size, camera, depth):
    (x, y), zoom = camera
    if depth != 1:
        x, y, zoom = _blend(.5, x, depth), _blend(.5, y, depth), _blend(1, zoom, depth)
    edge = .5 / zoom
    x, y = (max(edge, min(1-edge, axis)) for axis in (x, y))
    width, height = size
    return (width*(x-edge), height*(y-edge), width*(x+edge), height*(y+edge))


def _project(size, crop, position):
    left, top, right, bottom = crop
    width, height = size
    x, y = position
    return ((width*x-left)*width/(right-left), (height*y-top)*height/(bottom-top))


@lru_cache(maxsize=96)
def _mote_pattern(seed, scene, count):
    noise = Random(f'{seed}:{scene}')
    return tuple((noise.random(), noise.random(), noise.uniform(.4, 1.3), noise.random()*10,
                  noise.uniform(.4, 1.4)) for _ in range(count))


def _draw_motes(base, scene, camera, frame, fps, seed):
    settings = scene.get('motes')
    if settings is None:
        return
    progress = frame / max(1, scene['frames']-1)
    fade = smooth(max(0., min(1., (progress-settings['reveal'])/.14)))
    if fade == 0:
        return
    crop = _crop(base.size, camera, .87)
    color = ImageColor.getrgb(settings['color'])
    lights = Image.new('RGBA', base.size)
    pen = ImageDraw.Draw(lights)
    time = (scene['start']+frame)/fps
    x0, y0 = settings['first']
    x1, y1 = settings['last']
    dx, dy = settings['drift']
    base_radius = settings['size'] * camera[1] * 1.4
    for x, y, speed, phase, scale in _mote_pattern(seed, scene['id'], settings['count']):
        drift_x = (x + time*dx*speed) % 1
        drift_y = (y + time*dy*speed + .022*sin(time*.8+phase)) % 1
        # Fade at the edges of the drift area so wrapped motes cannot pop in.
        edge = min(1., 8*min(drift_x, 1-drift_x, drift_y, 1-drift_y))
        strength = round(235*fade*edge*(.73 + .27*sin(time*2+phase)))
        sx, sy = _project(base.size, crop, (_blend(x0, x1, drift_x), _blend(y0, y1, drift_y)))
        r = base_radius*scale
        pen.ellipse((sx-r, sy-r, sx+r, sy+r), fill=(*color, strength))
    halo = lights.filter(ImageFilter.GaussianBlur(max(2, base_radius*1.4)))
    base.alpha_composite(halo)
    base.alpha_composite(lights)


def draw(shot, scene, snapshot, positions, size, rigs, cues, frame, fps, plates=None, seed=0):
    # Supersampling keeps vector outlines smooth at an authored close-up.
    canvas_size = tuple(2*axis for axis in size)
    width, height = canvas_size
    camera = camera_at(shot, scene, snapshot, positions, rigs, canvas_size, frame)
    crop = _crop(canvas_size, camera, 1)
    palette = _palette(scene['time_of_day'])
    plates = plates or {}
    illustrated = (v6_environment.paint(canvas_size, scene['location'], v6_environment.family(scene), PALETTES[palette], seed)
                   if 'background' not in plates else None)
    backdrop = illustrated if illustrated is not None else _stage(canvas_size, palette)
    base = backdrop.resize(canvas_size, Image.Resampling.BICUBIC,
                           box=_crop(canvas_size, camera, .65)).convert('RGBA')
    if 'background' in plates:
        base.alpha_composite(plates['background'].resize(canvas_size, Image.Resampling.BICUBIC,
                                                        box=_crop(canvas_size, camera, .65)))
    _draw_motes(base, scene, camera, frame, fps, seed)
    pen = ImageDraw.Draw(base)
    shadows = Image.new('L', canvas_size)
    shadow_pen = ImageDraw.Draw(shadows)
    zoom = camera[1]
    posed = {}
    for actor, position in positions.items():
        rig = rigs[actor]
        origin = _project(canvas_size, crop, stage_point(position))
        scale = stage_scale(canvas_size, rig.kit)*zoom
        radius = max(8, scale*rig.kit.units*.21)
        x, y = origin
        shadow_pen.ellipse((x-radius, y-4*zoom, x+radius, y+7*zoom), fill=105)
        travel = None
        facing = facing_at(scene, snapshot, actor, frame, rig.kit)
        stride = next((move for move in scene['moves'] if move['actor'] == actor and
                       move.get('kind') in rig.gaits and move['start'] <= frame < move['end']), None)
        if stride is not None:
            travel = travel_at(stride, frame, canvas_size, rig.kit, facing)
        view = rig.shot_view(shot, scene, actor)
        acting = (sample_face(scene,snapshot,positions,actor,frame,fps,seed)
                  if rig.performance_channels[view] or rig.kit.acting_joints else None)
        if acting:
            acting['gaze_x'] *= facing
        world = rig.motions_at(frame, fps, snapshot['actors'][actor]['pose'], cues[scene['id']][actor], travel, acting)
        posed[actor] = (rig, origin, scale, world, view, acting, facing)
    base.paste((27, 25, 40), mask=shadows.filter(ImageFilter.GaussianBlur(radius=3*zoom)))

    def draw_prop(location):
        x, y = location
        radius = 7*zoom
        pen.polygon([(x, y-radius), (x+radius, y), (x, y+radius), (x-radius, y)],
                    fill='#e9b772', outline='#604332', width=max(1, round(zoom)))

    for prop in snapshot['props'].values():
        if prop['holder'] is None:
            x, y = _project(canvas_size, crop, stage_point(prop['position']))
            draw_prop((x, y-5*zoom))
    for actor in sorted(posed, key=lambda identity: positions[identity][1]):
        rig, (x, y), scale, world, view, acting, facing = posed[actor]
        rig.draw(base, view, world, (x, y), scale, acting, facing=facing)
        for prop in snapshot['props'].values():
            if prop['holder'] != actor:
                continue
            socket = rig.kit.hands.get(prop['hand'])
            if socket is not None:
                sx, sy = world[socket.joint].point(socket.offset)
                draw_prop((x+sx*scale*facing, y+sy*scale))
    if 'foreground' in plates:
        front = plates['foreground'].resize(canvas_size, Image.Resampling.BICUBIC,
                                            box=_crop(canvas_size, camera, 1.25))
        base.alpha_composite(front)
    base.alpha_composite(Image.new('RGBA', canvas_size, PALETTES[palette][-1]))
    base.paste((15, 15, 28), mask=_vignette(canvas_size))
    return base.convert('RGB').resize(size, Image.Resampling.LANCZOS)
