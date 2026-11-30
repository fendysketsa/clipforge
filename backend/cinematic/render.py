"""Scene renderer: environments, articulated actors, camera, subtitles, ffmpeg output."""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from .rig import GROUND, W, H, camera_transform, draw_bicycle, draw_character, grade, pose_at
from .schema import Scene, Storyboard

FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_REG = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

_PALETTES = {
    'street': ((18, 38, 74), (104, 151, 194), (46, 72, 56)),
    'park': ((24, 70, 58), (142, 197, 162), (36, 96, 58)),
    'home': ((74, 53, 80), (200, 160, 168), (92, 68, 56)),
    'school': ((36, 63, 102), (154, 184, 216), (76, 91, 112)),
    'generic': ((27, 42, 74), (127, 155, 196), (46, 70, 50)),
}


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


def _background(scene: Scene, phase: float) -> Image.Image:
    top, bottom, foliage = _PALETTES[_kind(scene)]
    image = Image.new('RGB', (W, H))
    draw = ImageDraw.Draw(image)
    for y in range(GROUND + 120):
        ratio = y / (GROUND + 120)
        draw.line((0, y, W, y), fill=tuple(round(a + (b - a) * ratio) for a, b in zip(top, bottom)))
    draw.ellipse((790, 210, 970, 390), fill=(255, 246, 205))
    draw.rectangle((0, GROUND + 120, W, H), fill=tuple(round(c * 0.55) for c in foliage))
    draw.polygon((0, GROUND, W, GROUND - 40, W, H, 0, H), fill=tuple(round(c * 0.8) for c in foliage))
    drift = -phase * 120
    for index in range(6):
        x = (index * 240 + drift) % (W + 240) - 120
        draw.rectangle((x, GROUND - 300, x + 170, GROUND), fill=(58, 82, 64), outline=(28, 44, 36), width=5)
        draw.ellipse((x - 60, GROUND - 470, x + 230, GROUND - 180), fill=foliage)
    for index in range(5):
        x = (index * 310 + drift * 1.4) % (W + 310) - 150
        draw.line((x, GROUND + 40, x - 70, H), fill=(212, 214, 196), width=6)
    return image


def _caption(draw: ImageDraw.ImageDraw, scene: Scene, phase: float) -> None:
    words = scene.narration.split()
    per = max(1, math.ceil(len(words) / 4))
    chunk_index = min(3, int(phase * 4))
    chunk = ' '.join(words[chunk_index * per:(chunk_index + 1) * per])
    if not chunk:
        return
    draw.rectangle((0, 1560, W, 1830), fill=(16, 22, 38))
    f = font(52)
    lines: list[str] = []
    current = ''
    for word in chunk.split():
        candidate = f'{current} {word}'.strip()
        if draw.textlength(candidate, font=f) > W - 110 and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    y = 1630
    for line in lines[:3]:
        width = draw.textlength(line, font=f)
        draw.text(((W - width) / 2 + 3, y + 3), line, font=f, fill=(0, 0, 0))
        draw.text(((W - width) / 2, y), line, font=f, fill=(255, 255, 255))
        y += 66


def render_frame(storyboard: Storyboard, scene: Scene, phase: float, *, fade: float = 0.0,
                 background: Image.Image | None = None) -> Image.Image:
    image = background.copy() if background is not None else _background(scene, phase)
    draw = ImageDraw.Draw(image)
    pose = pose_at(scene.action_keyframes, phase)
    action = str(pose.get('_action', 'idle'))
    specs = {item.id: item for item in storyboard.characters}
    primary = specs.get(scene.character_reference[0])
    helper = specs.get(scene.character_reference[1]) if len(scene.character_reference) > 1 else None

    needs_bike = action in {'ride', 'pedal', 'lose_balance', 'fall'} or 'sepeda' in scene.object_interaction.casefold()
    if needs_bike:
        tilt = float(pose.get('tilt', 0.0))
        draw_bicycle(draw, 430 + 120 * phase, GROUND - 100, tilt, phase * math.tau,
                     fallen=action == 'land')

    if helper and action in {'help_stand', 'kneel', 'stand', 'approach', 'run'}:
        if action in {'approach', 'run'}:
            helper_pose = dict(pose)
            helper_pose.update(x=120 + 640 * phase, y=1280, lean=0.12,
                               armL=-0.8, armR=0.8,
                               legL=math.sin(phase * math.tau * 2) * 0.6,
                               legR=-math.sin(phase * math.tau * 2) * 0.6, mouth=0.1)
        else:
            helper_pose = pose_at(scene.action_keyframes, max(0.0, phase - 0.1))
            helper_pose.update(x=820 - 120 * phase, y=1290, lean=0.5,
                               armL=-1.5, armR=-1.8, elbowL=0.4, elbowR=0.3,
                               legL=1.3, legR=-0.4, kneeL=1.5, mouth=0.1,
                               contact=0.9)
        draw_character(draw, helper_pose, helper)

    if primary:
        draw_character(draw, pose, primary)

    if action == 'emotional':
        for index in range(3):
            cx = 540 + (index - 1) * 130
            cy = 620 - 60 * math.sin(phase * math.tau + index)
            draw.ellipse((cx - 34, cy - 26, cx + 34, cy + 18), fill=(232, 92, 110))
            draw.polygon((cx - 26, cy - 6, cx + 26, cy - 6, cx, cy + 46), fill=(232, 92, 110))

    _caption(draw, scene, phase)
    image = camera_transform(image, scene.camera_angle, scene.camera_movement, phase)
    image = grade(image, scene.tone if hasattr(scene, 'tone') else scene.character_emotion)
    if fade > 0.0:
        image = ImageEnhance.Brightness(image).enhance(max(0.02, 1.0 - fade))
    return image


def render_scenes(storyboard: Storyboard, output: Path, *, fps: int = 30,
                  backgrounds: list[Image.Image | None] | None = None,
                  progress=None) -> list[float]:
    """Stream all frames to ffmpeg; return per-scene durations."""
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
                fade_in = 1.0 - min(1.0, frame_index / (fps * 0.2))
                last = index == len(storyboard.scenes) - 1
                fade_out = 0.0 if last else 1.0 - min(1.0, (total - frame_index) / (fps * 0.2))
                fade = max(fade_in, fade_out)
                background = backgrounds[index] if backgrounds and index < len(backgrounds) else None
                frame = render_frame(storyboard, scene, phase, fade=fade, background=background)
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
