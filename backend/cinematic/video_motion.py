"""Source-timed motion and focus for the local video-to-cel renderer."""
from collections import deque

import cv2
import numpy as np

from scene_understanding import FACE_MODEL


FOCUS_SECONDS = .125


def mix(first, second, alpha):
    """Alpha is an 8-bit single channel map."""
    if first.ndim == 3:
        alpha = cv2.merge([alpha] * 3)
    return cv2.add(cv2.multiply(first, cv2.bitwise_not(alpha), scale=1 / 255),
                   cv2.multiply(second, alpha, scale=1 / 255))


class ExpressionMask:
    """Protect the original eyelids and mouth, including closed and silent poses."""

    def __init__(self):
        self.detector = None
        self.frames = 0

    def locate(self, pixels):
        height, width = pixels.shape[:2]
        scale = min(1., 512 / max(height, width))
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        if min(size) < 64:
            return None
        if self.detector is None:
            self.detector = cv2.FaceDetectorYN.create(str(FACE_MODEL), '', size, .56, .3, 50)
        small = cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)
        _, faces = self.detector.detect(small)
        if faces is None:
            return None
        mask = np.zeros(small.shape[:2], np.uint8)
        for face in faces:
            x, y, w, h = face[:4]
            right, left, nose, a, b = face[4:14].reshape(5, 2)
            mouth = (a + b) * .5
            eyes = (right + left) * .5
            span = np.linalg.norm(left - right)
            if (w < 22 or span < .15 * w or span > .8 * w or mouth[1] <= eyes[1] + .12 * h
                    or not x <= nose[0] <= x + w or not y <= nose[1] <= y + h):
                continue
            dx, dy = left - right
            angle = float(np.degrees(np.arctan2(dy, dx)))
            weight = int(255 * np.clip((face[14] - .56) / .23, 0, 1))
            for point, rx, ry in ((left, .18, .115), (right, .18, .115), (mouth, .29, .155)):
                cv2.ellipse(mask, tuple(np.rint(point).astype(int)), (round(w * rx), round(h * ry)),
                            angle, 0, 360, weight, -1, cv2.LINE_AA)
        if not cv2.countNonZero(mask):
            return None
        self.frames += 1
        return cv2.resize(cv2.GaussianBlur(mask, (0, 0), 2.3), (width, height))


def _thumbnail(frame):
    return cv2.resize(frame, (80, 80), interpolation=cv2.INTER_AREA)


def _cut(before, after):
    delta = cv2.absdiff(before, after)
    if delta.mean() < 30 or np.mean(delta.max(axis=2) > 36) < .45:
        return False
    # A brightness ramp or flash with unchanged geometry isn't an edit.
    a = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)
    if min(a.std(), b.std()) < 3:
        return True
    return cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0] < .65


def _half_step(frame, following, amount):
    """Advance only mutually consistent tracks. Never dissolve two poses together."""
    height, width = frame.shape[:2]
    scale = min(1., 448 / max(height, width))
    size = round(width * scale), round(height * scale)
    if min(size) < 64:
        return frame
    a, b = (cv2.cvtColor(cv2.resize(f, size, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            for f in (frame, following))
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    forward = flow.calc(a, b, None)
    backward = flow.calc(b, a, None)
    yy, xx = np.indices(a.shape, np.float32)
    target = np.dstack((xx, yy)) + forward
    reverse = cv2.remap(backward, target, None, cv2.INTER_LINEAR)
    residual = np.linalg.norm(forward + reverse, axis=2)
    error = cv2.absdiff(a, cv2.remap(b, target, None, cv2.INTER_LINEAR))
    speed = np.linalg.norm(forward, axis=2)
    # Exclude occlusions, abrupt changes of expression and static lettering.
    confidence = np.clip(1.4 - residual, 0, 1) * np.clip((26. - error.astype(np.float32)) / 16., 0, 1)
    confidence *= (speed > .45) & (speed < min(size) * .12)
    confidence *= cv2.dilate(cv2.absdiff(a, b), np.ones((5, 5), np.uint8)) > 4
    if confidence.mean() < .006:
        return frame
    shift = cv2.GaussianBlur(forward * confidence[:, :, None], (7, 7), 1.4)
    # The destination grid lies part way along each track.
    shift = cv2.remap(shift, np.dstack((xx, yy)) - amount * shift, None, cv2.INTER_LINEAR)
    mapped = cv2.resize(shift, (width, height)) * (-amount / scale)
    mapped[:, :, 0] += np.arange(width, dtype=np.float32)
    mapped[:, :, 1] += np.arange(height, dtype=np.float32)[:, None]
    return cv2.remap(frame, mapped, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _focus(pixels, distance, correction):
    # Ease into a brief change of focus, entirely within each side of the cut.
    t = max(0., 1 - distance / FOCUS_SECONDS)
    if not t:
        return pixels
    strength = t * t * (3 - 2 * t)
    radius = max(.75, min(pixels.shape[:2]) * .005)
    soft = cv2.GaussianBlur(pixels, (0, 0), radius)
    # A small dip in exposure keeps the bright half of a cut from flashing.
    return cv2.addWeighted(pixels, 1 - .94 * strength, soft, .76 * strength, (3 + correction) * strength)


class Motion:
    """One source frame of lookahead, plus up to eight painted frames."""

    def __init__(self, shader):
        self.shader = shader
        self.faces = ExpressionMask()
        self.cuts = []
        self.steps = 0

    def frames(self, source):
        source = iter(source)
        current = next(source, None)
        if current is None:
            return
        thumb = _thumbnail(current[1])
        previous = previous_time = None
        held = False
        last_cut = focus_center = -1.
        correction = 0.
        buffer = deque()
        while current is not None:
            stamp, frame = current
            following = next(source, None)
            upcoming = _thumbnail(following[1]) if following is not None else None
            boundary = upcoming is not None and _cut(thumb, upcoming)
            repeating = previous is not None and cv2.absdiff(previous, thumb).mean() < .55
            if repeating and not held and upcoming is not None and not boundary:
                elapsed, remaining = stamp - previous_time, following[0] - stamp
                # Only isolated held frames at normal cadence qualify. Never invent
                # movement at long pauses, missing timestamps or a scene boundary.
                if (.008 <= elapsed <= .055 and .008 <= remaining <= .055
                        and cv2.absdiff(thumb, upcoming).mean() > 2.):
                    advanced = _half_step(frame, following[1], elapsed / (elapsed + remaining))
                    self.steps += int(advanced is not frame)
                    frame = advanced

            pixels = self.shader.draw(frame, self.faces.locate(frame))
            # Finish the incoming focus pull now. Keep only enough frames in
            # reserve to ease the outgoing side once the next cut becomes known.
            pixels = _focus(pixels, stamp - focus_center, correction)
            buffer.append((stamp, pixels))
            if boundary:
                center = (stamp + following[0]) / 2
                self.cuts.append(round(following[0], 4))
                if center - last_cut >= .35 and following[0] - stamp <= .06:
                    focus_center = center
                    correction = float(np.clip((thumb.mean() - upcoming.mean()) * .23, -12, 12))
                last_cut = center
                self.shader.reset()
            while buffer and (boundary or following is None or len(buffer) > 8
                              or stamp - buffer[0][0] >= FOCUS_SECONDS):
                time, painted = buffer.popleft()
                if boundary and focus_center == last_cut:
                    painted = _focus(painted, focus_center - time, -correction)
                yield painted
            held = repeating and not boundary
            previous = None if boundary else thumb
            previous_time = stamp
            current, thumb = following, upcoming
