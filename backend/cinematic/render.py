"""Scene renderer with world continuity, layered depth, staging and readable captions."""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .animation import motion_pose
from .rig import (W, H, camera_transform, draw_bicycle, draw_character,
                  grade, joints, pose_at)
from .schema import Scene, Storyboard

FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_REG = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

_PALETTES = [
    ((15, 34, 66), (92, 138, 184), (36, 62, 48)),
    ((26, 52, 88), (132, 168, 198), (44, 80, 56)),
    ((38, 48, 72), (166, 156, 162), (58, 70, 62)),
    ((52, 66, 92), (192, 174, 156), (78, 86, 70)),
    ((70, 76, 96), (226, 196, 160), (96, 92, 70)),
]


def _kind(scene: Scene) -> str:
    text = f'{scene.location} {scene.environment}'.casefold()
    for key, needles in (('street', ('jalan', 'gang', 'raya', 'street')),
                         ('park', ('taman', 'hutan', 'kebun')),
                         ('home', ('rumah', 'kamar', 'dapur')),
                         ('school', ('sekolah', 'kelas'))):
        if any(word in text for word in needles):
            return key
    return 'generic'


def font(size: int, bold: bool = True):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def _background(scene: Scene, phase: float, index: int) -> Image.Image:
    top, bottom, foliage = _PALETTES[index % len(_PALETTES)]
    image = Image.new('RGB', (W, H), top)
    draw = ImageDraw.Draw(image)
    horizon = 1180 + (index % 3) * 40
    for y in range(horizon):
        ratio = y / horizon
        draw.line((0, y, W, y), fill=tuple(round(a + (b - a) * ratio) for a, b in zip(top, bottom)))
    draw.ellipse((820, 200, 1000, 380), fill=(255, 246, 208))
    # Far layer: rolling hills with parallax.
    drift = -phase * 90
    for layer in range(2):
        offset = layer * 180
        points = [(-200 + drift * (0.4 + layer * 0.4), horizon - 40)]
        for x in range(-200, W + 400, 260):
            points.append((x + drift * (0.4 + layer * 0.4),
                           horizon - 140 - (x % 520) // 8 - offset))
        points.append((W + 400, horizon))
        draw.polygon(points, fill=tuple(round(c * (0.72 - layer * 0.1)) for c in foliage))
    # Mid layer: buildings/trees with stronger parallax.
    for number in range(6):
        x = (number * 240 + drift * 1.2) % (W + 240) - 120
        draw.rectangle((x, horizon - 250, x + 165, horizon + 20),
                       fill=tuple(round(c * 0.62) for c in bottom), outline=(26, 38, 52), width=4)
        draw.ellipse((x - 50, horizon - 420, x + 215, horizon - 130), fill=foliage)
    # Near ground with contact plane.
    draw.polygon((0, horizon + 20, W, horizon, W, H, 0, H),
                 fill=tuple(round(c * 0.48) for c in foliage))
    for x in range(-100, W + 200, 180):
        draw.line((x + drift * 1.8, horizon + 90, x - 60 + drift * 1.8, H),
                  fill=tuple(round(c * 0.78) for c in bottom), width=5)
    return image


def _shadow(draw: ImageDraw.ImageDraw, x: float, y: float, width: float, strength: float = 0.35) -> None:
    draw.ellipse((x - width, y - 18, x + width, y + 18),
                 fill=(round(12 * strength + 14), round(18 * strength + 20), round(26 * strength + 28)))


def _caption(draw: ImageDraw.ImageDraw, scene: Scene, phase: float) -> None:
    words = scene.narration.split()
    per = max(1, math.ceil(len(words) / 4))
    chunk_index = min(3, int(phase * 4))
    chunk = ' '.join(words[chunk_index * per:(chunk_index + 1) * per])
    if not chunk:
        return
    draw.rounded_rectangle((46, 1610, W - 46, 1815), radius=26, fill=(14, 20, 34))
    f = font(42)
    lines: list[str] = []
    current = ''
    for word in chunk.split():
        candidate = f'{current} {word}'.strip()
        if draw.textlength(candidate, font=f) > W - 150 and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    y = 1660
    for line in lines[:3]:
        width = draw.textlength(line, font=f)
        draw.text(((W - width) / 2 + 2, y + 2), line, font=f, fill=(0, 0, 0))
        draw.text(((W - width) / 2, y), line, font=f, fill=(248, 250, 255))
        y += 52


def render_frame(storyboard: Storyboard, scene: Scene, phase: float, *, fade: float = 0.0,
                 background: Image.Image | None = None, index: int = 0) -> Image.Image:
    image = background.copy() if background is not None else _background(scene, phase, index)
    draw = ImageDraw.Draw(image)
    specs = {item.id: item for item in storyboard.characters}
    primary = specs.get(scene.character_reference[0])
    helper = specs.get(scene.character_reference[1]) if len(scene.character_reference) > 1 else None

    # World state: the bicycle persists after the fall instead of vanishing.
    bike_x = 430 + 100 * phase if index == 0 else 430 + 190 * phase if index in (1, 2) else 320.0
    bike_y = 1410 if index in (0, 1, 2) else 1480
    fallen = index >= 3
    seat, pedals = draw_bicycle(draw, bike_x, bike_y, 0.0 if index < 2 else (0.35 + 0.5 * phase),
                                phase * math.tau * 6, fallen=fallen)
    handlebar = (bike_x + 182, bike_y - 206)
    _shadow(draw, bike_x, bike_y + 90, 190)

    preview = pose_at(scene.action_keyframes, phase, handlebar=handlebar, pedals=pedals)
    action = str(preview.get('_action', 'idle'))

    helper_pose = None
    if helper and action in {'kneel', 'stand', 'help_stand', 'approach', 'run'}:
        child_joints = joints(preview)
        target = child_joints['hand_l']
        if phase < 0.35:
            helper_pose = motion_pose('run', phase, hand_target=target)
            helper_pose.update(x=140 + 520 * (phase / 0.35), y=1280, lean=0.3)
        else:
            helper_pose = motion_pose('kneel' if phase < 0.7 else 'help_stand', phase,
                                      hand_target=target)
            helper_pose.update(x=790 - 60 * phase, y=1290, contact=1.0)
        _shadow(draw, helper_pose['x'], 1480, 95)
        draw_character(draw, helper_pose, helper)
        helper_joints = joints(helper_pose)
        pose = dict(preview)
        pose['handL_target'] = helper_joints['hand_l']
        pose['handR_target'] = helper_joints['hand_r']
    else:
        pose = preview
    _shadow(draw, pose['x'], max(1460, pose['y'] + 150), 100 * (1 + pose.get('squash', 0)))
    if primary:
        draw_character(draw, pose, primary)

    if action == 'emotional':
        for number in range(3):
            cx = 540 + (number - 1) * 125
            cy = 640 - 45 * math.sin(phase * math.tau + number)
            draw.ellipse((cx - 28, cy - 22, cx + 28, cy + 14), fill=(232, 96, 112))
            draw.polygon((cx - 20, cy - 4, cx + 20, cy - 4, cx, cy + 42), fill=(232, 96, 112))

    image = camera_transform(image, scene.camera_angle, scene.camera_movement, phase)
    image = grade(image, scene.character_emotion)
    _caption(ImageDraw.Draw(image), scene, phase)
    if fade > 0.0:
        image = ImageEnhance.Brightness(image).enhance(max(0.02, 1.0 - fade))
    return image


def render_scenes(storyboard: Storyboard, output: Path, *, fps: int = 30,
                  backgrounds: list[Image.Image | None] | None = None,
                  progress=None) -> list[float]:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = ['ffmpeg', '-y', '-loglevel', 'error',
               '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps),
               '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
               '-pix_fmt', 'yuv420p', str(output)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    durations: list[float] = []
    try:
        for index, scene in enumerate(storyboard.scenes):
            total = round(scene.duration * fps)
            durations.append(scene.duration)
            for frame_index in range(total):
                phase = frame_index / max(1, total - 1)
                fade_in = 0.0  # direct cuts preserve exposure and avoid black flashes
                last = index == len(storyboard.scenes) - 1
                fade_out = 0.0
                frame = render_frame(storyboard, scene, phase,
                                     fade=max(fade_in, fade_out),
                                     background=backgrounds[index] if backgrounds else None,
                                     index=index)
                process.stdin.write(frame.tobytes())
            if progress:
                progress(index + 1, len(storyboard.scenes))
        process.stdin.close()
        code = process.wait()
        if code:
            raise RuntimeError(f'ffmpeg gagal menyusun video (kode {code})')
    finally:
        if process.poll() is None:
            process.kill()
    return durations
