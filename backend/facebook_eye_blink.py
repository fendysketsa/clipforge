"""Art-aware eyelid motion for dialogue cels, preserving pupils and eye corners."""
from hashlib import sha256

import cv2
import numpy as np
from PIL import Image

VERSION = 1
# A fast closure and a slightly slower release at the 30 FPS film timebase.
PROFILE = (.32, .76, 1., .78, .41, .14)
PEAK_OFFSET = 2


def blink_peaks(poses, key, fps):
    """Place the first blink inside a spoken phrase and vary later intervals."""
    voiced = [index for index, pose in enumerate(poses) if pose]
    padding = max(len(PROFILE), round(.26 * fps))
    if not voiced or len(poses) <= 2 * padding:
        return []
    entropy = sha256(key.encode()).digest()
    first, last = voiced[0], voiced[-1]
    left, right = max(first + 2, padding), min(last, len(poses) - padding)
    if left > right:
        left = right = max(padding, min(first + 2, len(poses) - padding))
    target = left + (right - left) * (.34 + entropy[0] / 1020)
    # Favor an inter-word gap or a small articulation close to the target.
    # A blink still belongs to the utterance when there is no such gap.
    peak = min(range(left, right + 1), key=lambda index:
               abs(index - target) + (0 if poses[index] in (0, 1, 5) else 3))
    peaks = [peak]
    for value in entropy[1:4]:
        peak += round((3.2 + value / 100) * fps)
        if peak > len(poses) - padding:
            break
        peaks.append(peak)
    return peaks


def blink_levels(peaks):
    return {peak + offset - PEAK_OFFSET: amount for peak in peaks for offset, amount in enumerate(PROFILE)}


class EyeBlink:
    """Compress only the eye opening and reveal the adjoining skin as it closes."""

    def __init__(self, base: Image.Image, box: list[int], skin_color=None):
        width, height = base.size
        left, top, right, bottom = [round(value * edge / 1000)
                                    for value, edge in zip(box, (width, height, width, height))]
        span, eye_height = right - left, bottom - top
        if span < 6 or eye_height < 4:
            raise ValueError('Area mata terlalu kecil untuk melacak kelopak.')
        pad_x = max(1, round(span * .09))
        pad_y = max(3, round(eye_height * .22))
        x0, y0 = max(0, left - pad_x), max(0, top - pad_y)
        x1, y1 = min(width, right + pad_x), min(height, bottom + pad_y)
        source = np.asarray(base.crop((x0, y0, x1, y1))).astype(np.float32)
        rows, columns = np.indices(source.shape[:2], dtype=np.float32)
        crop = source[top-y0:bottom-y0, left-x0:right-x0]
        typical = np.median(crop, axis=(0, 1)) if skin_color is None else skin_color
        gray = cv2.cvtColor(source.astype(np.uint8), cv2.COLOR_RGB2GRAY)
        dark = gray < min(145, float(typical @ np.array([.299, .587, .114])) * .62)
        # Color beyond the face outline, such as a green hood, cannot be used
        # as an eyelid. Retain neutral ink of the actual lash and iris.
        cool = ((source[..., 0] - source[..., 1] < 12) &
                (source[..., 1] > source[..., 2] + 7) & (source[..., 1] > 64) & (source[..., 1] < 188))
        same_side = ~cv2.medianBlur(cool.astype(np.uint8), 5).astype(bool) if typical[0] - typical[1] > 15 else np.ones(gray.shape, bool)
        reach = np.zeros(gray.shape, dtype=bool)
        reach[top-y0:bottom-y0, left-x0:right-x0] = True
        ink = self.eye_ink(dark & reach & same_side, left-x0, top-y0, span, eye_height)
        signal = np.linalg.norm(source - typical, axis=2) > 31
        # Grow from the pupil/lash into the adjoining sclera, keeping separate
        # dark structures (in particular spectacle rims) outside this aperture.
        other_dark = cv2.dilate(np.uint8(dark & ~ink), np.ones((3, 3), np.uint8)).astype(bool)
        mask = (signal & same_side & reach & ~other_dark) | ink
        _, labels = cv2.connectedComponents(np.uint8(mask))
        eye = np.isin(labels, np.unique(labels[ink]))
        eye &= reach & same_side
        used = np.flatnonzero(eye.any(axis=0))
        if len(used) < max(6, span * .29):
            raise ValueError('Batas kelopak asli tidak mencakup bukaan mata.')
        lo, hi = int(used[0]), int(used[-1]) + 1
        # Fill any gaps in the ink/sclera segmentation along the eye opening.
        upper = self.smooth(np.interp(np.arange(lo, hi), used, np.argmax(eye[:, used], axis=0)))
        lower = self.smooth(np.interp(np.arange(lo, hi), used, len(eye) - 1 - np.argmax(eye[::-1, used], axis=0)))
        self.region = (x0, y0, x1, y1)
        self.source = source.astype(np.uint8)
        self.y, self.x = rows, columns
        self.upper = np.maximum(0, upper - .65)
        self.lower = np.minimum(len(source) - 1, lower + .65)
        self.columns = slice(lo, hi)
        self.corners = np.sin(np.linspace(0, np.pi, hi - lo, dtype=np.float32)).clip(0, 1)
        middle = self.upper * .3 + self.lower * .7
        # A narrow closed lid follows the eye angle with a shallow curve.
        inset = max(1, (hi - lo) // 8)
        anchors = [np.median(middle[:inset]), np.median(middle[-inset:])]
        self.seam = (np.linspace(*anchors, hi-lo) + self.corners * min(4., eye_height * .1)).astype(np.float32)
        self.seam = np.clip(self.seam, self.upper, self.lower)
        self.ink = np.percentile(source[ink], 35, axis=0)
        # Remove the old eye from the background. This prevents displaced skin
        # from pulling a glasses rim or a head covering into the closed lid.
        shape = np.zeros(gray.shape, dtype=np.uint8)
        shape[:, lo:hi] = (self.y[:, lo:hi] >= self.upper) & (self.y[:, lo:hi] <= self.lower)
        trim = cv2.erode(same_side.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        cut = cv2.dilate(shape, np.ones((5, 5), np.uint8)).astype(bool) & trim
        cut |= eye & trim
        distance = np.linalg.norm(source - typical, axis=2)
        skin = np.clip(1 - distance / 58, 0, 1).astype(np.float32) * (~cut & same_side)
        blur = max(4., eye_height * .25)
        weights = cv2.GaussianBlur(skin, (0, 0), blur)
        shades = cv2.GaussianBlur(source * skin[..., None], (0, 0), blur)
        fill = np.where(weights[..., None] > 1e-5, shades / weights[..., None].clip(1e-5), typical)
        alpha = cv2.GaussianBlur(cut.astype(np.float32), (3, 3), .55) * trim
        self.clean = source + (fill - source) * alpha[..., None]
        self.footprint = Image.fromarray(np.uint8(alpha > 0) * 255)
        # Feather only the replacement edge. The original iris is selected by
        # the new aperture, never cross-faded through a painted eyelid.
        self.mask = np.float32(cut)
        self.eye_mask = np.float32(eye & trim)

    @staticmethod
    def smooth(values):
        return np.convolve(np.pad(values, (1, 1), mode='edge'), [.23, .54, .23], mode='valid').astype(np.float32)

    @staticmethod
    def eye_ink(mask, left, top, width, height):
        _, labels, stats, _ = cv2.connectedComponentsWithStats(np.uint8(mask))
        center_x, center_y = left + .5 * width, top + .48 * height
        choices = []
        for component, (x, y, w, h, area) in enumerate(stats[1:], 1):
            if area < max(12, width * height * .018) or h < max(9, w * .35):
                continue
            ys, xs = np.nonzero(labels == component)
            distances = ((xs - center_x) / width)**2 + ((ys - center_y) / height)**2
            edges = sum((x <= left, y <= top, x + w >= left + width, y + h >= top + height))
            choices.append((float(distances.min()) + .20 * max(0, edges - 1), component))
        if not choices:
            raise ValueError('Pupil terbuka belum tampak jelas pada area mata.')
        return labels == min(choices)[1]

    def patch(self, amount, *, gaze=(0., 0.)):
        upper = self.upper + (self.seam - self.upper) * amount
        lower = self.lower + (self.seam - self.lower) * amount
        y = self.y[:, self.columns]
        fraction = np.clip((y - upper) / np.maximum(.3, lower - upper), 0, 1)
        iris = self.upper + fraction * (self.lower - self.upper)
        result = self.clean.copy()
        region = result[:, self.columns]
        if amount == 1.:
            line = np.clip(.25 + self.corners * 1.3 - np.abs(y - self.seam), 0, 1)
            region += (self.ink - region) * (line * self.mask[:, self.columns])[..., None]
        else:
            x = self.x[:, self.columns]
            if gaze != (0., 0.):
                # The corners anchor the original eyelid as the iris shifts.
                weight = self.corners * (1. - amount)
                x = (x - gaze[0] * weight).astype(np.float32)
                iris = np.clip(iris - gaze[1] * weight, self.upper, self.lower)
            moved = cv2.remap(self.source, x, iris.astype(np.float32), cv2.INTER_LINEAR).astype(np.float32)
            alpha = cv2.remap(self.eye_mask, x, iris.astype(np.float32), cv2.INTER_LINEAR)
            alpha *= np.clip(np.minimum(y - upper, lower - y) + .75, 0, 1) * self.mask[:, self.columns]
            region += (moved - region) * alpha[..., None]
        return Image.fromarray(np.rint(result).clip(0, 255).astype(np.uint8))
