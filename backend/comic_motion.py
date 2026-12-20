"""Motion for illustrated 2D panels: stable camera, local warps and captions.

The artwork is never redrawn. A frame is a fixed-scale camera window over the
source plus soft local shifts for the parts that should move (mouth, body,
props). Keeping the scale constant avoids the subpixel shimmer that a changing
zoom produces on line art.
"""
from __future__ import annotations

import math
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator, Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 30
DEFAULT_SIZE = (720, 1280)
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def ease(value: float) -> float:
    """Smoothstep, clamped to the 0..1 interval."""
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


@dataclass(frozen=True)
class Camera:
    """Fixed-scale dolly pan. Equal start/end zoom means no scaling at all."""
    start_zoom: float = 1.06
    end_zoom: float = 1.06
    start_center: tuple[float, float] = (.46, .52)
    end_center: tuple[float, float] = (.54, .50)

    def at(self, fraction: float) -> tuple[float, float, float]:
        eased = ease(fraction)
        zoom = self.start_zoom + (self.end_zoom - self.start_zoom) * eased
        cx = self.start_center[0] + (self.end_center[0] - self.start_center[0]) * eased
        cy = self.start_center[1] + (self.end_center[1] - self.start_center[1]) * eased
        return zoom, cx, cy


@dataclass(frozen=True)
class Region:
    """A soft elliptical area shifted by (dx, dy) pixels in output space."""
    center: tuple[int, int]
    radii: tuple[int, int]
    dx: float = 0.0
    dy: float = 0.0


RegionSource = Callable[[float, float], Iterable[Region]]


def warp_regions(frame: Image.Image, regions: Iterable[Region]) -> Image.Image:
    """Shift each region in place; pixels outside every region stay identical."""
    result = frame
    for region in regions:
        if abs(region.dx) < .05 and abs(region.dy) < .05:
            continue
        cx, cy = region.center
        rx, ry = region.radii
        width, height = result.size
        box = (max(0, round(cx - 1.6 * rx)), max(0, round(cy - 1.6 * ry)),
               min(width, round(cx + 1.6 * rx)), min(height, round(cy + 1.6 * ry)))
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        region_pixels = np.asarray(result.crop(box))
        rows, cols = region_pixels.shape[:2]
        y, x = np.indices((rows, cols), dtype=np.float32)
        weight = np.clip(1 - ((x - (cx - box[0])) / rx) ** 2 - ((y - (cy - box[1])) / ry) ** 2, 0, 1) ** 1.4
        map_x = np.ascontiguousarray(x - weight * region.dx, dtype=np.float32)
        map_y = np.ascontiguousarray(y - weight * region.dy, dtype=np.float32)
        warped = cv2.remap(region_pixels, map_x, map_y, cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT_101)
        result = result.copy()
        result.paste(Image.fromarray(warped), box[:2])
    return result


def camera_window(source: Image.Image, camera: Camera, fraction: float,
                  size: tuple[int, int]) -> Image.Image:
    width, height = size
    zoom, cx, cy = camera.at(fraction)
    crop_w, crop_h = source.width / zoom, source.height / zoom
    left = min(source.width - crop_w, max(0, cx * source.width - crop_w / 2))
    top = min(source.height - crop_h, max(0, cy * source.height - crop_h / 2))
    return source.crop((left, top, left + crop_w, top + crop_h)).resize(
        (width, height), Image.Resampling.LANCZOS)


def render_frame(source: Image.Image, fraction: float, *, camera: Camera,
                 regions: RegionSource = lambda _fraction, _envelope: (),
                 envelope: float = 0.0, size: tuple[int, int] = DEFAULT_SIZE) -> Image.Image:
    frame = camera_window(source, camera, fraction, size)
    return warp_regions(frame, regions(fraction, envelope))


def decode_audio(path: Path, rate: int = 24000) -> np.ndarray:
    raw = subprocess.check_output(
        ['ffmpeg', '-v', 'error', '-i', str(path), '-f', 's16le', '-ac', '1',
         '-ar', str(rate), '-'])
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def speech_envelope(samples: np.ndarray, frames: int, *, fps: int = FPS,
                    rate: int = 24000, smoothing: int = 11) -> np.ndarray:
    """Per-frame loudness in 0..1, smoothed so a jaw does not chatter."""
    values = []
    for index in range(frames):
        chunk = samples[round(index / fps * rate):round((index + 1) / fps * rate)]
        values.append(float(np.sqrt(np.mean(chunk ** 2))) if len(chunk) else 0.0)
    values = np.asarray(values)
    reference = np.percentile(values[values > 0], 90) if (values > 0).any() else 1.0
    values = np.clip(values / max(reference, 1e-6), 0, 1)
    values = np.clip((values - .10) / .80, 0, 1)
    if smoothing > 1:
        kernel = np.hanning(smoothing)
        values = np.convolve(values, kernel / kernel.sum(), mode='same')
    return values


def caption_layer(text: str, size: tuple[int, int], *, position: str = 'bottom',
                  font_size: int = 38, fill=(255, 255, 255, 255),
                  stroke=(18, 14, 10, 255)) -> Image.Image:
    width, height = size
    layer = Image.new('RGBA', size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    font = ImageFont.truetype(FONT, font_size)
    lines, current = [], ''
    for word in text.split():
        trial = (current + ' ' + word).strip()
        if current and draw.textlength(trial, font=font) > width - 120:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    step = round(font_size * 1.27)
    if position == 'top':
        y = round(height * .045)
    else:
        y = height - round(height * .11) - step * len(lines)
    for line in lines:
        draw.text((width / 2, y), line, font=font, fill=fill, anchor='mt',
                  stroke_width=3, stroke_fill=stroke)
        y += step
    return layer


def compose_caption(frame: Image.Image, caption: Image.Image, reveal: float) -> Image.Image:
    if reveal <= 0:
        return frame
    layer = caption.copy()
    layer.putalpha(caption.getchannel('A').point(lambda value: round(value * min(1.0, reveal))))
    return Image.alpha_composite(frame.convert('RGBA'), layer)


def frame_stream(source_path: Path, duration: float, *, camera: Camera,
                 regions: RegionSource = lambda _fraction, _envelope: (),
                 envelope: Sequence[float] | None = None, caption: str = '',
                 caption_position: str = 'bottom', size: tuple[int, int] = DEFAULT_SIZE,
                 fps: int = FPS) -> Iterator[Image.Image]:
    source = Image.open(source_path).convert('RGB').resize(
        (size[0] * 2, size[1] * 2), Image.Resampling.LANCZOS)
    total = max(1, round(duration * fps))
    cap = caption_layer(caption, size, position=caption_position) if caption else None
    for index in range(total):
        fraction = index / max(1, total - 1)
        level = float(envelope[index]) if envelope is not None and index < len(envelope) else 0.0
        frame = render_frame(source, fraction, camera=camera, regions=regions,
                             envelope=level, size=size)
        if cap is not None:
            frame = compose_caption(frame, cap, ease((fraction - .05) / .15))
        yield frame


def probe_duration(path: Path) -> float:
    return float(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
         '-of', 'default=nw=1:nk=1', str(path)], text=True).strip())


def animate(image_path: Path, audio_path: Path, out_path: Path, *,
            caption: str = '', caption_position: str = 'bottom',
            camera: Camera | None = None,
            regions: RegionSource = lambda _fraction, _envelope: (),
            size: tuple[int, int] = DEFAULT_SIZE, fps: int = FPS,
            extra_audio: Iterable[tuple[Path, float, float]] = ()) -> dict:
    """Render frames for the narration and encode them with its audio."""
    duration = probe_duration(Path(audio_path)) + .6
    envelope = speech_envelope(decode_audio(Path(audio_path)), round(duration * fps), fps=fps)
    work = Path(tempfile.mkdtemp(prefix='comic-motion-'))
    for index, frame in enumerate(frame_stream(
            Path(image_path), duration, camera=camera or Camera(), regions=regions,
            envelope=envelope, caption=caption, caption_position=caption_position,
            size=size, fps=fps)):
        frame.save(work / f'frame-{index:04d}.png')
    command = ['ffmpeg', '-v', 'error', '-y', '-framerate', str(fps),
               '-i', str(work / 'frame-%04d.png'), '-i', str(audio_path)]
    filters = ['[1:a]volume=1.0[voice]']
    mix = ['[voice]']
    for index, (path, delay, gain) in enumerate(extra_audio, start=2):
        milliseconds = round(delay * 1000)
        filters.append(f'[{index}:a]adelay={milliseconds}|{milliseconds},volume={gain}[extra{index}]')
        mix.append(f'[extra{index}]')
        command.extend(['-i', str(path)])
    if len(mix) > 1:
        filters.append(''.join(mix) + f'amix=inputs={len(mix)}:duration=first:normalize=0[mix]')
        audio_map = '[mix]'
    else:
        audio_map = '1:a'
    command.extend(['-filter_complex', ';'.join(filters)] if len(mix) > 1 else [])
    command.extend(['-map', '0:v', '-map', audio_map, '-c:v', 'libx264', '-preset', 'medium',
                    '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', '-movflags', '+faststart', str(out_path)])
    subprocess.run(command, check=True)
    return dict(output=str(out_path), duration=duration, frames=round(duration * fps),
                size=list(size), fps=fps)
