"""Depth-weighted raster keyframe transitions for Facebook's 2D film renderer."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

VERSION = 1

VARIANTS = {
    'blink': {'eyes_closed': 'Both visible eyes are fully closed in a natural blink, with curved eyelash lines and no visible pupils.'},
    'speak': {
        'mouth_parted': 'The visible character is speaking with lips slightly parted and a narrow dark gap between the lips.',
        'mouth_open': 'The visible character speaks a vowel with a clearly open mouth, a rounded opening and dark mouth interior.',
    },
    'hair_sway': {'hair_shifted': 'Shift only the tips of the visible character’s loose hair slightly with the breeze.'},
}


def depth_hint(image: Image.Image) -> np.ndarray:
    """Use blurred luminance as a cheap foreground weight, favouring darker areas."""
    grey = image.convert('L').filter(ImageFilter.GaussianBlur(6))
    values = 1.0 - np.asarray(grey, dtype=np.float32) / 255.0
    low, high = float(values.min()), float(values.max())
    return (values - low) / (high - low) if high > low else np.zeros_like(values)


def eased(value: float) -> float:
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def check_variant(base: Image.Image, variant: Image.Image) -> None:
    """Withhold edits that barely change the shot or replace substantial artwork."""
    scale = 192 / max(base.size)
    size = tuple(max(1, round(value * scale)) for value in base.size)
    first = np.asarray(base.resize(size, Image.Resampling.LANCZOS), dtype=np.int16)
    second = np.asarray(variant.resize(size, Image.Resampling.LANCZOS), dtype=np.int16)
    changed = np.mean(np.max(np.abs(first - second), axis=2) > 16)
    if changed < .0007 or changed > .20:
        raise ValueError('Varian gerak 2D harus mengubah detail subjek sambil menjaga komposisi shot.')


def patch_variant(base: Image.Image, variant: Image.Image, boxes: list[list[int]]) -> Image.Image:
    """Blend the approved local edits into the neutral artwork with feathered edges."""
    if not isinstance(boxes, list) or not 1 <= len(boxes) <= 3:
        raise ValueError('Area perubahan gerak 2D belum terverifikasi.')
    width, height = base.size
    result = base.copy()
    for box in boxes:
        if not isinstance(box, list) or len(box) != 4 or any(type(value) is not int for value in box):
            raise ValueError('Koordinat area gerak 2D tidak valid.')
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 1000 and
                300 <= (x1-x0)*(y1-y0) <= 160_000):
            raise ValueError('Area perubahan gerak 2D harus terbatas pada detail subjek.')
        left, top = round(width*x0/1000), round(height*y0/1000)
        right, bottom = round(width*x1/1000), round(height*y1/1000)
        feather = max(3, round(min(right-left, bottom-top)*.13))
        crop = (max(0, left-2*feather), max(0, top-2*feather),
                min(width, right+2*feather), min(height, bottom+2*feather))
        mask = Image.new('L', (crop[2]-crop[0], crop[3]-crop[1]))
        ImageDraw.Draw(mask).rounded_rectangle((left-crop[0]-feather, top-crop[1]-feather,
            right-crop[0]+feather, bottom-crop[1]+feather), radius=feather, fill=255)
        result.paste(variant.crop(crop), crop[:2], mask.filter(ImageFilter.GaussianBlur(feather/2)))
    check_variant(base, result)
    return result


def mouth_cel(base: Image.Image, box: list[int], cel: str) -> Image.Image:
    """Draw one cel-shaded speaking pose within a located mouth region."""
    if not isinstance(box,list) or len(box)!=4 or any(type(value) is not int for value in box):
        raise ValueError('Koordinat mulut tokoh belum terverifikasi.')
    left, top, right, bottom = box
    if not (0<=left<right<=1000 and 0<=top<bottom<=1000 and
            18<=right-left<=250 and 4<=bottom-top<=125 and cel in VARIANTS['speak']):
        raise ValueError('Area mulut harus kecil dan berada di dalam bingkai tokoh.')
    base=base.convert('RGB')
    width,height=base.size
    x0,y0,x1,y1=round(left*width/1000),round(top*height/1000),round(right*width/1000),round(bottom*height/1000)
    span=x1-x0
    x,y=(x0+x1)/2,(y0+y1)/2
    rx,ry=span*.53,max((y1-y0)*.55,span*(.11 if cel=='mouth_parted' else .23))
    skin=ImageStat.Stat(base.crop((x0,max(0,y0-round(span*.19)),x1,max(1,y0)))).median
    interior=tuple(round(value*.36 + warm) for value,warm in zip(skin,(10,1,2)))
    lower=tuple(round(value*.60 + warm) for value,warm in zip(skin,(16,0,3)))
    # Supersample only the edited patch so the outline follows the original line work.
    radius=round(max(rx,ry))+3
    patch=Image.new('RGBA',(radius*8,radius*8))
    brush=ImageDraw.Draw(patch)
    center=radius*4
    brush.ellipse((center-rx*4,center-ry*4,center+rx*4,center+ry*4),fill=(*interior,255))
    brush.ellipse((center-rx*2,center+ry*.55,center+rx*2,center+ry*3.5),fill=(*lower,255))
    patch=patch.resize((radius*2,radius*2),Image.Resampling.LANCZOS)
    result=base.copy()
    result.paste(patch,(round(x)-radius,round(y)-radius),patch)
    return result


def displaced(variant: Image.Image, depth: np.ndarray, parallax: float, sway: float) -> Image.Image:
    """Shift near pixels further, using subpixel sampling and clamped edges."""
    y, x = np.indices(depth.shape, dtype=np.float32)
    moved = cv2.remap(np.asarray(variant), x - depth*parallax, y + depth*sway,
                      cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(moved)


def transition(base: Image.Image, variant: Image.Image, steps: int) -> Iterator[Image.Image]:
    for index in range(1, steps + 1):
        yield Image.blend(base, variant, eased(index / steps))


def compose(base: Image.Image, variant: Image.Image, frames: int, *,
            parallax: float = 2.5, sway: float = 1.0) -> list[Image.Image]:
    """Return a smooth transition from the exact base to the displaced variant."""
    if frames < 2:
        raise ValueError('Butuh minimal dua frame untuk gerak 2D.')
    if variant.size != base.size:
        raise ValueError('Varian shot harus berukuran sama dengan dasarnya.')
    base = base.convert('RGB')
    target = displaced(variant.convert('RGB'), depth_hint(base), parallax, sway)
    return [base, *transition(base, target, frames - 1)]


def keyframes(action: str, frames: int, *, speech=None) -> tuple[tuple[int, int], ...]:
    """Frame offsets and cel indices in a 30 FPS shot; cel zero is neutral."""
    middle = frames // 2
    if action == 'speak' and speech is not None:
        marks = []
        for begin, finish in speech:
            stop=min(finish,frames-1)
            for start in range(max(1,begin),stop-2,11):
                marks.extend(((start,1),(start+2,2)))
                if start+5<stop:
                    marks.append((start+5,1))
                marks.append((min(start+8,stop),0))
        return tuple(sorted(dict(((0,0),*marks,(frames-1,0))).items()))
    if action == 'blink':
        marks = ((middle-3, 0), (middle-2, 1), (middle+1, 1), (middle+2, 0))
    elif action == 'speak':
        marks = ((middle-9, 1), (middle-6, 2), (middle-3, 1), (middle, 0),
                 (middle+3, 1), (middle+6, 2), (middle+9, 1), (middle+12, 0))
    else:  # Hair responds gradually to a breeze over the shot.
        marks = ((middle, 1),)
    return ((0, 0), *marks, (frames-1, 0))


def shot_frames(base: Image.Image, variants: list[Image.Image], action: str, frames: int, *, speech=None) -> Iterator[Image.Image]:
    if frames < 30 or len(variants) != len(VARIANTS[action]):
        raise ValueError('Keyframe gerak 2D tidak lengkap.')
    base = base.convert('RGB')
    depth = depth_hint(base)
    cels = [base]
    for variant in variants:
        variant = variant.convert('RGB')
        if variant.size != base.size:
            raise ValueError('Varian shot harus berukuran sama dengan dasarnya.')
        difference = ImageChops.difference(base, variant)
        change = difference.convert('L').filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(3))
        local_depth = depth * np.clip(np.asarray(change, dtype=np.float32)/32, 0, 1)
        cels.append(displaced(variant, local_depth, 2.5, 1.0))
    cues = keyframes(action, frames, speech=speech)
    yield base
    for (start, first), (end, second) in zip(cues, cues[1:]):
        if first == second or action in ('blink', 'speak'):
            # Hold a facial drawing until the next cel. Dissolving both drawings
            # can superimpose the old iris or lip contour on the new one.
            for _ in range(end - start - 1):
                yield cels[first]
            yield cels[second]
        else:
            yield from transition(cels[first], cels[second], end - start)


def write_frames(frames: list[Image.Image], folder: Path, prefix: str = 'frame') -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, frame in enumerate(frames):
        target = folder / f'{prefix}-{index:04d}.png'
        frame.save(target)
        paths.append(target)
    return paths
