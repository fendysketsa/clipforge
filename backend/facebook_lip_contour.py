"""Open an illustrated mouth along its existing seam, retaining the lip artwork."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

# Aperture width and depth relative to the observed lip span. Round vowels
# concentrate movement at the centre while the actual corners stay anchored.
POSES = {
    'open': (.21, .86),
    'wide': (.12, .64),
    'round': (.19, 2.10),
    'soft': (.075, .95),
    'teeth': (.095, .72),
}


def chromaticity(pixels):
    values = pixels.astype(np.float32)
    return values / np.maximum(values.sum(axis=2, keepdims=True), 1)


def trace_lip_line(pixels):
    """Trace the connected dark seam through an annotated mouth crop."""
    height, width = pixels.shape[:2]
    if height < 3 or width < 9:
        raise ValueError('Bibir terlalu kecil untuk dilacak presisi.')
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # A narrow vertical comparison favours a continuous lip line over a flat
    # dark region, even when the two lips have a different base paint colour.
    radius = min(11, max(2, round(width * .095)))
    local = cv2.GaussianBlur(gray, (1, 2 * radius + 1), 0)
    score = local - gray
    chroma = chromaticity(pixels)
    typical = np.median(chroma[:, width//4:width-width//4], axis=(0, 1))
    offset = max(1, round(width * .035))
    columns = np.arange(width)
    left = chroma[:, np.maximum(0, columns - offset)]
    right = chroma[:, np.minimum(width - 1, columns + offset)]
    # A profile's jaw/hijab edge can be darker than the lips. It is bordered
    # by a different material on one side, unlike the true lip seam.
    outside = np.maximum(np.linalg.norm(left - typical, axis=2), np.linalg.norm(right - typical, axis=2))
    score -= np.clip((outside - .057) * 390, 0, 42)
    ys = np.arange(height)
    # Keep continuity through the sloped lip line in a side-view cel.
    movement = np.abs(ys[:, None] - ys[None, :])
    penalty = np.where(movement <= 2, .85 * movement, 1000)
    center_bias = .10 * np.abs(ys - (height - 1) * .46)
    total = score[:, 0] - center_bias
    previous_row = np.empty((width, height), dtype=np.int16)
    for column in range(1, width):
        choices = total[None, :] - penalty
        previous_row[column] = np.argmax(choices, axis=1)
        total = score[:, column] - center_bias + choices[ys, previous_row[column]]
    seam = np.empty(width, dtype=np.int16)
    seam[-1] = int(np.argmax(total))
    for column in range(width - 1, 0, -1):
        seam[column - 1] = previous_row[column, seam[column]]
    signal = score[seam, columns]
    if float(np.percentile(signal, 55)) < 1.4 or np.mean(signal > 1.15) < .42:
        raise ValueError('Garis bibir asli belum cukup jelas untuk digerakkan.')
    pad = np.pad(seam.astype(np.float32), (2, 2), mode='edge')
    return np.convolve(pad, np.array([.08, .22, .40, .22, .08], dtype=np.float32), mode='valid')


class LipContour:
    """Separate upper and lower lip pixels with a perspective-preserving slit."""

    def __init__(self, base: Image.Image, box: list[int]):
        if not isinstance(box, list) or len(box) != 4 or any(type(value) is not int for value in box):
            raise ValueError('Koordinat bibir tokoh belum terverifikasi.')
        left, top, right, bottom = box
        if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000 and
                18 <= right-left <= 250 and 4 <= bottom-top <= 125):
            raise ValueError('Area bibir harus kecil dan berada di dalam bingkai tokoh.')
        width, height = base.size
        x0, y0, x1, y1 = [round(value * edge / 1000) for value, edge in zip(box, (width, height, width, height))]
        span = x1 - x0
        y0 = max(0, y0 - 2)
        y1 = min(height, y1 + 2)
        image = np.asarray(base.convert('RGB'))
        self.seam = trace_lip_line(image[y0:y1, x0:x1]) + y0
        self.span = span
        top = max(0, int(self.seam.min()) - round(span * .39) - 3)
        bottom = min(height, int(self.seam.max()) + round(span * .52) + 4)
        self.region = (x0, top, x1, bottom)
        self.source = np.ascontiguousarray(image[top:bottom, x0:x1])
        self.y, self.x = np.indices(self.source.shape[:2], dtype=np.float32)
        self.distance = self.y - (self.seam - top)
        self.arch = np.sin(np.linspace(0, np.pi, span, dtype=np.float32)).clip(0, 1)
        self.arch[[0, -1]] = 0
        core = np.rint(self.seam).astype(int)
        colors = image[core, np.arange(x0, x1)].astype(np.float32)
        lip = np.median(colors[span//5:span-span//5], axis=0)
        surface = chromaticity(image[y0:y1, x0:x1])
        typical = np.median(surface[:, span//4:span-span//4], axis=(0, 1))
        # Pigmented lips may still be warm, but a dark ink silhouette must
        # stay pinned even when its RGB proportions resemble the skin.
        material = chromaticity(self.source)
        lip_chroma = lip / max(lip.sum(), 1)
        compatible = np.linalg.norm(material - typical, axis=2) < .088
        compatible |= np.linalg.norm(material - lip_chroma, axis=2) < .065
        compatible &= self.source.sum(axis=2) >= lip.sum() * .62
        distance = cv2.distanceTransform(compatible.astype(np.uint8), cv2.DIST_L2, 3)
        self.face_weight = np.clip((distance - .7) / 2.4, 0, 1)
        self.interior = np.clip(lip * .52 + np.array([11., 4., 4.]), 0, 255)
        self.lower = np.clip(lip * .76 + np.array([24., 7., 9.]), 0, 255)

    def patch(self, shape: str, strength: float = 1.) -> Image.Image:
        height, curve = POSES[shape]
        gap = self.span * height * strength * self.arch**curve
        upper = gap * .27 * self.face_weight
        lower = gap * .73 * self.face_weight
        # Move real pixels outward from the seam. The only newly painted area
        # is the slit created between those moving surfaces.
        support = max(5., self.span * .40)
        above = np.maximum(-self.distance - upper, 0)
        below = np.maximum(self.distance - lower, 0)
        lift = upper * np.clip(1 - above / support, 0, 1)**2
        drop = lower * np.clip(1 - below / support, 0, 1)**2
        y = self.y + np.where(self.distance < 0, lift, -drop)
        moved = cv2.remap(self.source, self.x, y.astype(np.float32), cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)
        alpha = np.clip(np.minimum(self.distance + upper, lower - self.distance) + .42, 0, 1)
        alpha *= np.clip(gap, 0, 1) * self.face_weight
        depth = np.clip((self.distance + upper) / np.maximum(gap, 1.), 0, 1)
        # The lower interior borrows its colour from the real lip shading.
        warm = np.clip((depth - .42) * 1.17, 0, .64)
        cavity = self.interior + (self.lower - self.interior) * warm[..., None]
        if shape == 'teeth':
            tooth = np.clip((.30 - depth) * 4, 0, .60) * np.clip((self.arch - .60) * 2.5, 0, 1)
            cavity += (np.array([224, 203, 179]) - cavity) * tooth[..., None]
        result = np.rint(moved + (cavity - moved) * alpha[..., None]).clip(0, 255).astype(np.uint8)
        return Image.fromarray(result)
