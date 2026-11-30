"""Procedural articulated rig: real joints, keyframes, gait, expressions, IK-ish contact.

No slide/zoom-only animation. Every character action is produced by forward
kinematics over a stable skeleton, so identity and proportions stay consistent.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

from .schema import CharacterSpec

W, H = 1080, 1920
GROUND = 1510

BASE_POSE: dict[str, float] = dict(
    x=540.0, y=1180.0, lean=0.0, head=0.0,
    armL=-0.7, armR=0.7, elbowL=0.5, elbowR=-0.5,
    legL=0.15, legR=-0.15, kneeL=0.25, kneeR=-0.25,
    blink=0.0, mouth=0.0, eye=0.0, breath=0.0, tilt=0.0, contact=0.0,
)


def _blend(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def pose_at(keyframes, phase: float) -> dict[str, float]:
    """Interpolate action keyframes into one pose at normalized scene phase."""
    frames = sorted(keyframes, key=lambda frame: frame.at)
    left, right = frames[0], frames[-1]
    for first, second in zip(frames, frames[1:]):
        if first.at <= phase <= second.at:
            left, right = first, second
            break
    span = max(1e-6, right.at - left.at)
    t = max(0.0, min(1.0, (phase - left.at) / span))
    t = t * t * (3 - 2 * t)  # smoothstep

    action = left.action if t < 0.5 else right.action
    object_state: dict[str, float] = {}
    for frame in (left, right):
        object_state.update(frame.object_state)
    camera: dict[str, float] = {}
    for frame in (left, right):
        camera.update(frame.camera)

    pose = dict(BASE_POSE)
    local = (phase * math.tau)
    breathing = math.sin(local * 2.0) * 0.5 + 0.5
    blink = 1.0 if (phase * 13.0) % 1.0 > 0.94 else 0.0
    pose.update(breath=breathing, blink=blink * 0.9, mouth=0.06, eye=math.sin(local * 0.7) * 0.3)
    pose.update(object_state)
    pose['_action'] = action
    pose['_camera'] = camera

    if action in ('ride', 'pedal'):
        cycle = math.sin(local * 3.0)
        pose.update(x=430.0, y=1300.0, lean=0.16, armL=2.25, armR=2.15,
                    elbowL=-0.15, elbowR=-0.15, legL=0.85 + 0.42 * cycle,
                    legR=0.85 - 0.42 * cycle, kneeL=0.95 + 0.5 * max(0, cycle),
                    kneeR=0.95 + 0.5 * max(0, -cycle), mouth=0.1, eye=0.2)
    elif action == 'lose_balance':
        tilt = 0.15 + 0.8 * t + object_state.get('tilt', 0.0)
        pose.update(x=520.0 + 60 * t, y=1240.0 - 30 * t, lean=tilt,
                    armL=-2.1 - 0.4 * t, armR=1.9 + 0.4 * t, tilt=tilt,
                    legL=0.5, legR=-0.6, mouth=0.6, eye=-0.6)
    elif action == 'fall':
        arc = math.sin(math.pi * min(1.0, t * 1.15))
        pose.update(x=700.0 + 220 * t, y=1150.0 + 260 * t + 120 * arc,
                    lean=0.9 + 1.5 * t, armL=-2.3, armR=2.2, legL=1.1, legR=-0.9,
                    mouth=0.9, eye=-0.8, tilt=0.5 + t)
    elif action == 'land':
        pose.update(x=760.0, y=GROUND - 90, lean=1.15, armL=-1.6, armR=1.4,
                    legL=1.2, legR=-1.0, kneeL=1.3, kneeR=1.1,
                    mouth=0.85, eye=-0.5, tilt=1.0)
    elif action == 'kneel':
        pose.update(x=650.0, y=GROUND - 110, lean=0.55, armL=-1.3, armR=1.0,
                    legL=1.35, legR=-0.4, kneeL=1.6, kneeR=0.5, mouth=0.1,
                    contact=object_state.get('contact', 0.0))
    elif action == 'help_stand':
        rise = t
        pose.update(x=650.0 + 60 * rise, y=GROUND - 110 - 150 * rise,
                    lean=0.6 - 0.5 * rise, armL=-1.1, armR=0.9,
                    legL=1.3 - 0.9 * rise, legR=-0.4 + 0.3 * rise,
                    kneeL=1.5 - 1.2 * rise, kneeR=0.5,
                    mouth=0.25, contact=object_state.get('contact', 0.0))
    elif action in ('approach', 'walk'):
        stride = math.sin(local * 2.6)
        pose.update(x=180.0 + 420 * t, y=1270.0, lean=0.06,
                    legL=0.55 * stride, legR=-0.55 * stride,
                    kneeL=0.35 + 0.3 * max(0, stride), kneeR=0.35 + 0.3 * max(0, -stride),
                    armL=-0.6 - 0.35 * stride, armR=0.6 - 0.35 * stride, mouth=0.15)
    elif action == 'run':
        stride = math.sin(local * 4.2)
        pose.update(x=120.0 + 520 * t, y=1250.0, lean=0.28,
                    legL=0.8 * stride, legR=-0.8 * stride,
                    kneeL=0.6 + 0.4 * max(0, stride), kneeR=0.6 + 0.4 * max(0, -stride),
                    armL=-1.2 - 0.5 * stride, armR=1.2 - 0.5 * stride, mouth=0.4)
    elif action in ('stand', 'emotional', 'gesture'):
        sway = math.sin(local) * 0.04
        pose.update(x=540.0, y=1260.0, lean=sway, head=math.sin(local * 0.5) * 0.12,
                    armL=-0.65, armR=0.65, legL=0.1, legR=-0.1, mouth=0.2,
                    eye=0.1)
        if action == 'emotional':
            pose.update(armL=-1.9, armR=1.9, head=0.18, mouth=0.05, blink=0.0)
        if action == 'gesture':
            pose.update(armR=-1.7, elbowR=-0.6, head=-0.1)
    return pose


def _point(x: float, y: float, length: float, angle: float) -> tuple[float, float]:
    return x + length * math.sin(angle), y - length * math.cos(angle)


def joints(pose: dict[str, float]) -> dict[str, tuple[float, float]]:
    """Forward kinematics from the stable skeleton."""
    pelvis = (pose['x'], pose['y'])
    chest = _point(*pelvis, 165, pose['lean'])
    neck = _point(*chest, 70, pose['lean'] * 0.7 + pose['head'] * 0.2)
    head = (neck[0], neck[1] - 85)
    shoulder_l = (chest[0] - 62, chest[1] + 6)
    shoulder_r = (chest[0] + 62, chest[1] + 6)
    elbow_l = _point(*shoulder_l, 88, pose['armL'])
    elbow_r = _point(*shoulder_r, 88, pose['armR'])
    hand_l = _point(*elbow_l, 82, pose['armL'] + pose['elbowL'])
    hand_r = _point(*elbow_r, 82, pose['armR'] + pose['elbowR'])
    hip_l = (pelvis[0] - 34, pelvis[1])
    hip_r = (pelvis[0] + 34, pelvis[1])
    knee_l = _point(*hip_l, 105, pose['legL'])
    knee_r = _point(*hip_r, 105, pose['legR'])
    foot_l = _point(*knee_l, 100, pose['legL'] + pose['kneeL'])
    foot_r = _point(*knee_r, 100, pose['legR'] + pose['kneeR'])
    return dict(pelvis=pelvis, chest=chest, neck=neck, head=head,
                shoulder_l=shoulder_l, shoulder_r=shoulder_r,
                elbow_l=elbow_l, elbow_r=elbow_r, hand_l=hand_l, hand_r=hand_r,
                hip_l=hip_l, hip_r=hip_r, knee_l=knee_l, knee_r=knee_r,
                foot_l=foot_l, foot_r=foot_r)


def _line(draw: ImageDraw.ImageDraw, a, b, fill, width):
    draw.line((round(a[0]), round(a[1]), round(b[0]), round(b[1])), fill=fill,
              width=round(width), joint='curve')


def draw_character(draw: ImageDraw.ImageDraw, pose: dict[str, float], spec: CharacterSpec,
                   *, behind: bool = False) -> None:
    skin, shirt, dark = spec.colors[0], spec.colors[1], spec.colors[2]
    outline = '#202a40'
    j = joints(pose)
    scale = 0.82 if 'Anak' in spec.name or 'anak' in spec.role else 1.0
    # Back limbs first for correct overlap.
    _line(draw, j['hip_r'], j['knee_r'], outline, 34 * scale)
    _line(draw, j['knee_r'], j['foot_r'], outline, 28 * scale)
    _line(draw, j['shoulder_r'], j['elbow_r'], outline, 30 * scale)
    _line(draw, j['elbow_r'], j['hand_r'], outline, 24 * scale)
    _line(draw, j['hip_r'], j['knee_r'], dark, 24 * scale)
    _line(draw, j['knee_r'], j['foot_r'], dark, 20 * scale)
    _line(draw, j['shoulder_r'], j['elbow_r'], skin, 22 * scale)
    _line(draw, j['elbow_r'], j['hand_r'], skin, 16 * scale)

    draw.polygon([j['hip_l'], j['hip_r'], j['chest']], fill=shirt, outline=outline, width=5)
    top_y = min(j['chest'][1], j['pelvis'][1]) - 20
    bottom_y = max(j['chest'][1], j['pelvis'][1]) + 20
    radius = min(26 * scale, max(2.0, (bottom_y - top_y) / 2 - 1))
    draw.rounded_rectangle((j['chest'][0] - 58 * scale, top_y,
                            j['chest'][0] + 58 * scale, bottom_y),
                           radius=radius, fill=shirt, outline=outline, width=5)

    # Head and face. Expression is driven by pose, not a swapped image.
    hx, hy = j['head']
    radius = 72 * scale
    draw.ellipse((hx - radius, hy - radius, hx + radius, hy + radius),
                 fill=skin, outline=outline, width=5)
    draw.arc((hx - radius, hy - radius - 18, hx + radius, hy + radius - 10),
             186, 354, fill=outline, width=max(6, round(14 * scale)))
    eye_shift = pose['eye'] * 10
    for offset in (-26, 26):
        ex = hx + offset + eye_shift
        if pose['blink'] > 0.4:
            draw.line((ex - 14, hy - 6, ex + 14, hy - 6), fill=outline, width=5)
        else:
            draw.ellipse((ex - 13, hy - 18, ex + 13, hy + 10), fill='#ffffff', outline=outline, width=3)
            draw.ellipse((ex - 5, hy - 9, ex + 5, hy + 1), fill=outline)
    mouth = pose['mouth']
    if mouth > 0.45:
        draw.ellipse((hx - 26, hy + 22, hx + 26, hy + 22 + 28 * mouth),
                     fill='#7b3038', outline=outline, width=3)
    elif mouth < 0.12:
        draw.arc((hx - 24, hy + 14, hx + 24, hy + 40), 15, 165, fill=outline, width=4)
    else:
        draw.line((hx - 20, hy + 28, hx + 20, hy + 28), fill=outline, width=4)

    # Front limbs.
    _line(draw, j['hip_l'], j['knee_l'], outline, 36 * scale)
    _line(draw, j['knee_l'], j['foot_l'], outline, 30 * scale)
    _line(draw, j['hip_l'], j['knee_l'], dark, 26 * scale)
    _line(draw, j['knee_l'], j['foot_l'], dark, 22 * scale)
    _line(draw, j['shoulder_l'], j['elbow_l'], outline, 32 * scale)
    _line(draw, j['elbow_l'], j['hand_l'], outline, 26 * scale)
    _line(draw, j['shoulder_l'], j['elbow_l'], skin, 24 * scale)
    _line(draw, j['elbow_l'], j['hand_l'], skin, 18 * scale)
    draw.ellipse((j['hand_l'][0] - 16, j['hand_l'][1] - 16,
                  j['hand_l'][0] + 16, j['hand_l'][1] + 16), fill=skin, outline=outline, width=3)
    draw.ellipse((j['hand_r'][0] - 16, j['hand_r'][1] - 16,
                  j['hand_r'][0] + 16, j['hand_r'][1] + 16), fill=skin, outline=outline, width=3)
    if pose.get('contact', 0) > 0.3:
        draw.line((j['hand_l'][0], j['hand_l'][1], j['hand_r'][0] + 120, j['hand_r'][1]),
                  fill='#ffe8a8', width=8)


def draw_bicycle(draw: ImageDraw.ImageDraw, x: float, y: float, tilt: float, phase: float,
                 *, fallen: bool = False) -> None:
    angle = tilt * (0.9 if fallen else 0.35)
    def rotate(point):
        dx, dy = point[0] - x, point[1] - y
        return x + dx * math.cos(angle) - dy * math.sin(angle), y + dx * math.sin(angle) + dy * math.cos(angle)
    radius = 105
    back, front = rotate((x - 170, y)), rotate((x + 170, y))
    for center in (back, front):
        draw.ellipse((center[0] - radius, center[1] - radius,
                      center[0] + radius, center[1] + radius),
                     outline='#202a40', width=11)
        for spoke in range(8):
            a = phase * math.tau + spoke * math.pi / 8
            draw.line((center[0], center[1],
                       center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)),
                      fill='#7f8d9f', width=3)
    pedal = rotate((x, y - 40))
    seat = rotate((x - 60, y - 190))
    handle = rotate((x + 130, y - 210))
    for a, b in ((back, pedal), (pedal, seat), (seat, back),
                 (pedal, handle), (handle, front)):
        draw.line((a[0], a[1], b[0], b[1]), fill='#d94f45', width=14)
    draw.line((handle[0] - 25, handle[1], handle[0] + 45, handle[1] - 10),
              fill='#202a40', width=10)


def camera_transform(image: Image.Image, shot: str, movement: str, phase: float) -> Image.Image:
    zoom = {'wide': 1.0, 'medium': 1.16, 'close': 1.42, 'extreme_close': 1.8,
            'over_shoulder': 1.2}.get(shot, 1.0)
    if movement == 'dolly_in':
        zoom *= 0.96 + 0.12 * phase
    elif movement == 'dolly_out':
        zoom *= 1.12 - 0.1 * phase
    elif movement == 'tracking':
        zoom *= 1.04
    pan = 0.0
    if movement == 'pan':
        pan = -90 * phase
    elif movement == 'tracking':
        pan = -160 * phase
    cx, cy = W / 2, H / 2
    a = 1.0 / zoom
    c = cx - cx / zoom + pan
    d = cy - cy / zoom
    image = image.transform((W, H), Image.Transform.AFFINE, (a, 0, c, 0, a, d),
                            resample=Image.Resampling.BICUBIC)
    if shot in ('close', 'extreme_close'):
        image = image.filter(ImageFilter.GaussianBlur(radius=1.1))
    return image


def grade(image: Image.Image, tone: str) -> Image.Image:
    # Cinematic color grading without external assets.
    from PIL import ImageEnhance
    warm = any(word in tone for word in ('hangat', 'warm', 'bahagia', 'haru'))
    image = ImageEnhance.Contrast(image).enhance(1.08)
    if warm:
        r, g, b = image.split()
        r = ImageEnhance.Brightness(r).enhance(1.04)
        b = ImageEnhance.Brightness(b).enhance(0.94)
        image = Image.merge('RGB', (r, g, b))
    return image
