"""Connected 2D anatomy, 2-bone IK, physics-driven poses and cinematic camera."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from .animation import BASE, motion_pose, two_bone_ik
from .physics import GROUND_Y, integrate_fall, sample
from .schema import CharacterSpec

W, H = 1080, 1920
BASE_POSE = BASE


def pose_at(keyframes, phase: float, *, handlebar=None, pedals=None,
            hand_target=None) -> dict[str, float]:
    frames = sorted(keyframes, key=lambda frame: frame.at)
    left, right = frames[0], frames[-1]
    for first, second in zip(frames, frames[1:]):
        if first.at <= phase <= second.at:
            left, right = first, second
            break
    action = left.action if phase < (left.at + right.at) / 2 else right.action
    object_state: dict[str, float] = {}
    for frame in (left, right):
        object_state.update(frame.object_state)
    camera: dict[str, float] = {}
    for frame in (left, right):
        camera.update(frame.camera)

    body = None
    if action in ('fall', 'land'):
        body_states = integrate_fall(560.0, 1160.0, 110.0, -250.0, 0.55, 1.6, 1.4)
        body = sample(body_states, phase)
    pose = motion_pose(action, phase, body=body, handlebar=handlebar,
                       pedals=pedals, hand_target=hand_target)
    pose.update(object_state)
    pose['_action'] = action
    pose['_camera'] = camera
    return pose


def _point(x: float, y: float, length: float, angle: float) -> tuple[float, float]:
    return x + length * math.sin(angle), y - length * math.cos(angle)


def joints(pose: dict[str, float]) -> dict[str, tuple[float, float]]:
    """Forward kinematics with optional 2-bone IK for hands and feet."""
    pelvis = (pose['x'], pose['y'])
    chest = _point(*pelvis, 168, pose['lean'])
    neck = _point(*chest, 66, pose['lean'] * 0.6 + pose['head'] * 0.25)
    head = (neck[0], neck[1] - 78)
    shoulder_l = (chest[0] - 60, chest[1] + 8)
    shoulder_r = (chest[0] + 60, chest[1] + 8)
    hip_l = (pelvis[0] - 32, pelvis[1])
    hip_r = (pelvis[0] + 32, pelvis[1])

    if 'handL_target' in pose:
        elbow_l, hand_l = two_bone_ik(shoulder_l, pose['handL_target'], 92, 82, -1.0)
    else:
        elbow_l = _point(*shoulder_l, 92, pose['armL'])
        hand_l = _point(*elbow_l, 82, pose['armL'] + pose['elbowL'])
    if 'handR_target' in pose:
        elbow_r, hand_r = two_bone_ik(shoulder_r, pose['handR_target'], 92, 82, 1.0)
    else:
        elbow_r = _point(*shoulder_r, 92, pose['armR'])
        hand_r = _point(*elbow_r, 82, pose['armR'] + pose['elbowR'])
    if 'footL_target' in pose:
        knee_l, foot_l = two_bone_ik(hip_l, pose['footL_target'], 108, 102, 1.0)
    else:
        knee_l = _point(*hip_l, 108, pose['legL'])
        foot_l = _point(*knee_l, 102, pose['legL'] + pose['kneeL'])
    if 'footR_target' in pose:
        knee_r, foot_r = two_bone_ik(hip_r, pose['footR_target'], 108, 102, -1.0)
    else:
        knee_r = _point(*hip_r, 108, pose['legR'])
        foot_r = _point(*knee_r, 102, pose['legR'] + pose['kneeR'])
    return dict(pelvis=pelvis, chest=chest, neck=neck, head=head,
                shoulder_l=shoulder_l, shoulder_r=shoulder_r,
                elbow_l=elbow_l, elbow_r=elbow_r, hand_l=hand_l, hand_r=hand_r,
                hip_l=hip_l, hip_r=hip_r, knee_l=knee_l, knee_r=knee_r,
                foot_l=foot_l, foot_r=foot_r)


def _shade(color, factor: float) -> tuple[int, int, int]:
    if isinstance(color, tuple):
        rgb = color
    else:
        value = color.lstrip('#')
        rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(max(0, min(255, round(channel * factor))) for channel in rgb)


def _limb(draw: ImageDraw.ImageDraw, a, b, width_a: float, width_b: float,
          color, outline='#1e2a42', width: int = 5) -> None:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = max(1e-3, math.hypot(dx, dy))
    nx, ny = -dy / length, dx / length
    polygon = [(a[0] + nx * width_a, a[1] + ny * width_a),
               (a[0] - nx * width_a, a[1] - ny * width_a),
               (b[0] - nx * width_b, b[1] - ny * width_b),
               (b[0] + nx * width_b, b[1] + ny * width_b)]
    draw.polygon(polygon, fill=color, outline=outline, width=width)
    shade_pts = [polygon[0], polygon[1],
                 (a[0] + nx * width_a * 0.25 + (b[0] - a[0]) * 0.5,
                  a[1] + ny * width_a * 0.25 + (b[1] - a[1]) * 0.5)]
    draw.polygon(shade_pts, fill=_shade(color, 0.86))


def _joint(draw, point, radius: float, color, outline='#1e2a42') -> None:
    draw.ellipse((point[0] - radius, point[1] - radius,
                  point[0] + radius, point[1] + radius),
                 fill=color, outline=outline, width=4)


def draw_character(draw: ImageDraw.ImageDraw, pose: dict[str, float], spec: CharacterSpec) -> None:
    """One connected silhouette: limbs overlap at joints, neck joins head to torso."""
    skin, shirt, dark = spec.colors[0], spec.colors[1], spec.colors[2]
    outline = '#1c2538'
    child = 'anak' in (spec.name + spec.role).casefold()
    scale = 0.84 if child else 1.0
    squash = max(-0.3, min(0.3, float(pose.get('squash', 0.0))))
    j = joints(pose)
    sway = float(pose.get('sway', 0.0)) * 9
    brow = float(pose.get('brow', 0.0))

    # Back limbs, then torso and neck, then front limbs. Every joint is covered.
    _limb(draw, j['hip_r'], j['knee_r'], 22 * scale, 17 * scale, _shade(dark, 0.82))
    _limb(draw, j['knee_r'], j['foot_r'], 17 * scale, 12 * scale, _shade(dark, 0.82))
    _joint(draw, j['knee_r'], 16 * scale, _shade(dark, 0.82))
    _limb(draw, j['shoulder_r'], j['elbow_r'], 17 * scale, 13 * scale, _shade(skin, 0.82))
    _limb(draw, j['elbow_r'], j['hand_r'], 13 * scale, 10 * scale, _shade(skin, 0.82))
    _joint(draw, j['elbow_r'], 13 * scale, _shade(skin, 0.82))

    # Torso: waist narrower than shoulders, follows lean.
    wide = 58 * scale * (1 - squash * 0.5)
    chest, pelvis, neck = j['chest'], j['pelvis'], j['neck']
    torso = [(pelvis[0] - 38 * scale, pelvis[1]),
             (chest[0] - wide, chest[1]),
             (chest[0] + wide, chest[1]),
             (pelvis[0] + 38 * scale, pelvis[1])]
    draw.polygon(torso, fill=shirt, outline=outline, width=6)
    draw.polygon([torso[0], torso[1], (chest[0] - wide * 0.2, chest[1])],
                 fill=_shade(shirt, 0.82))
    _limb(draw, (neck[0], neck[1] + 10), (neck[0], neck[1] - 28),
          20 * scale, 20 * scale, skin)

    # Head with hair cap. Coordinates are tied to neck: never floats away.
    hx, hy = j['head']
    radius = 70 * scale * (1 + squash * 0.6)
    draw.ellipse((hx - radius, hy - radius, hx + radius, hy + radius),
                 fill=skin, outline=outline, width=6)
    draw.pieslice((hx - radius - 2, hy - radius - 12, hx + radius + 2, hy + radius - 20),
                  180, 360, fill=_shade(dark, 0.55))
    draw.ellipse((hx - radius - 8, hy - 22, hx - radius + 14, hy + 20),
                 fill=_shade(dark, 0.55))
    draw.ellipse((hx + radius - 14, hy - 22, hx + radius + 8, hy + 20),
                 fill=_shade(dark, 0.55))
    # Hair tuft provides secondary motion.
    draw.arc((hx - radius - 10 + sway, hy - radius - 30,
              hx + radius + 10 + sway, hy - radius + 30),
             200, 340, fill=outline, width=9)

    eye_shift = float(pose.get('eye', 0.0)) * 9
    for offset in (-25, 25):
        ex = hx + offset + eye_shift
        brow_y = hy - 34 + brow * 7
        draw.line((ex - 14, brow_y, ex + 14, brow_y - brow * 8),
                  fill=outline, width=5)
        if float(pose.get('blink', 0.0)) > 0.45:
            draw.line((ex - 13, hy - 6, ex + 13, hy - 6), fill=outline, width=5)
        else:
            draw.ellipse((ex - 13, hy - 17, ex + 13, hy + 8), fill='#ffffff', outline=outline, width=3)
            draw.ellipse((ex - 5, hy - 8, ex + 5, hy + 2), fill=outline)
    draw.line((hx, hy - 4, hx - 4, hy + 14), fill=_shade(skin, 0.72), width=4)
    mouth = float(pose.get('mouth', 0.1))
    if mouth > 0.5:
        draw.ellipse((hx - 24, hy + 22, hx + 24, hy + 22 + 30 * mouth),
                     fill='#7c3038', outline=outline, width=3)
        draw.ellipse((hx - 12, hy + 22 + 24 * mouth, hx + 12, hy + 30 + 30 * mouth),
                     fill='#f0a0a0')
    elif mouth < 0.12:
        draw.arc((hx - 24, hy + 14, hx + 24, hy + 42), 15, 165, fill=outline, width=5)
    else:
        draw.line((hx - 18, hy + 28, hx + 18, hy + 28), fill=outline, width=4)
    if float(pose.get('brow', 0.0)) > 0.5:
        draw.ellipse((hx - radius - 14, hy + 8, hx - radius + 10, hy + 32),
                     fill=(230, 150, 160))
        draw.ellipse((hx + radius - 10, hy + 8, hx + radius + 14, hy + 32),
                     fill=(230, 150, 160))

    # Front limbs over the torso.
    _limb(draw, j['hip_l'], j['knee_l'], 24 * scale, 19 * scale, dark)
    _limb(draw, j['knee_l'], j['foot_l'], 19 * scale, 13 * scale, dark)
    _joint(draw, j['knee_l'], 18 * scale, dark)
    _limb(draw, j['shoulder_l'], j['elbow_l'], 19 * scale, 15 * scale, skin)
    _limb(draw, j['elbow_l'], j['hand_l'], 15 * scale, 11 * scale, skin)
    _joint(draw, j['elbow_l'], 15 * scale, skin)
    for hand in (j['hand_l'], j['hand_r']):
        draw.ellipse((hand[0] - 15, hand[1] - 15, hand[0] + 15, hand[1] + 15),
                     fill=skin, outline=outline, width=3)
    for foot in (j['foot_l'], j['foot_r']):
        draw.ellipse((foot[0] - 22, foot[1] - 12, foot[0] + 26, foot[1] + 12),
                     fill=_shade(dark, 0.6), outline=outline, width=4)
    if float(pose.get('contact', 0.0)) > 0.3:
        draw.line((j['hand_l'][0], j['hand_l'][1], j['hand_r'][0], j['hand_r'][1]),
                  fill=(255, 232, 160), width=10)


def draw_bicycle(draw: ImageDraw.ImageDraw, x: float, y: float, tilt: float, phase: float,
                 *, fallen: bool = False) -> tuple[tuple[float, float], tuple[tuple[float, float], tuple[float, float]]]:
    angle = tilt * (1.15 if fallen else 0.35)

    def rotate(point):
        dx, dy = point[0] - x, point[1] - y
        return x + dx * math.cos(angle) - dy * math.sin(angle), y + dx * math.sin(angle) + dy * math.cos(angle)

    radius = 105
    back, front = rotate((x - 168, y)), rotate((x + 168, y))
    for center in (back, front):
        draw.ellipse((center[0] - radius, center[1] - radius,
                      center[0] + radius, center[1] + radius),
                     outline='#1a2338', width=12)
        for spoke in range(10):
            a = phase * math.tau + spoke * math.pi / 5
            draw.line((center[0], center[1],
                       center[0] + radius * 0.92 * math.cos(a),
                       center[1] + radius * 0.92 * math.sin(a)), fill='#8796aa', width=3)
        draw.ellipse((center[0] - 12, center[1] - 12, center[0] + 12, center[1] + 12),
                     fill='#1a2338')
    pedal_center = rotate((x, y - 42))
    seat = rotate((x - 62, y - 192))
    handle_center = rotate((x + 132, y - 210))
    for a, b in ((back, pedal_center), (pedal_center, seat), (seat, back),
                 (pedal_center, handle_center), (handle_center, front)):
        draw.line((a[0], a[1], b[0], b[1]), fill='#d95045', width=15)
    draw.line((handle_center[0] - 32, handle_center[1],
               handle_center[0] + 52, handle_center[1] - 8), fill='#1a2338', width=11)
    draw.ellipse((seat[0] - 52, seat[1] - 12, seat[0] + 52, seat[1] + 12),
                 fill='#1a2338')
    left_pedal = rotate((x - 34, y - 78))
    right_pedal = rotate((x + 34, y - 6))
    draw.line((left_pedal[0], left_pedal[1], right_pedal[0], right_pedal[1]), fill='#1a2338', width=8)
    return seat, ((left_pedal[0], left_pedal[1]), (right_pedal[0], right_pedal[1]))


def camera_transform(image: Image.Image, shot: str, movement: str, phase: float) -> Image.Image:
    zoom = {'wide': 1.0, 'medium': 1.16, 'close': 1.42, 'extreme_close': 1.8,
            'over_shoulder': 1.2}.get(shot, 1.0)
    if movement == 'dolly_in':
        zoom *= 0.96 + 0.12 * phase
    elif movement == 'dolly_out':
        zoom *= 1.12 - 0.1 * phase
    elif movement == 'tracking':
        zoom *= 1.04
    # Positive offset moves the picture left, keeping a right-moving subject framed.
    pan_x = 60 * phase if movement == 'pan' else 70 * phase if movement == 'tracking' else 0.0
    cx, cy = W / 2, H / 2
    a = 1.0 / zoom
    image = image.transform((W, H), Image.Transform.AFFINE,
                            (a, 0, cx - cx / zoom + pan_x, 0, a, cy - cy / zoom),
                            resample=Image.Resampling.BICUBIC)
    if shot in ('close', 'extreme_close'):
        image = image.filter(ImageFilter.GaussianBlur(radius=1.0))
    return image


def grade(image: Image.Image, tone: str) -> Image.Image:
    warm = any(word in tone for word in ('hangat', 'warm', 'bahagia', 'haru', 'senyum'))
    image = ImageEnhance.Contrast(image).enhance(1.1)
    if warm:
        red, green, blue = image.split()
        red = ImageEnhance.Brightness(red).enhance(1.05)
        blue = ImageEnhance.Brightness(blue).enhance(0.93)
        image = Image.merge('RGB', (red, green, blue))
    return image
