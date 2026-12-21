"""Reusable motion library for Facebook's 2D actor renderer.

Named, validated motion clips (idle, breathe, walk, wave, nod, ...) built from
the pure-Python primitives in :mod:`animation_rig`. A clip is time-addressable,
loopable, blendable and serializable, so a project manifest can persist a
motion plan and a later render can reproduce it exactly.

Design goals:
- Pure Python, deterministic, no model dependency.
- Same pose-dict convention as ``animation_rig.blend_poses``.
- Clips are data, not code paths: renderers sample them at any timestamp.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

from animation_rig import blend_poses, ease_in_out_cubic, smoothstep, walk_cycle

VERSION = 1

Pose = dict[str, float | tuple[float, float]]

EASINGS = {
    'linear': lambda t: max(0.0, min(1.0, t)),
    'smoothstep': smoothstep,
    'ease_in_out': ease_in_out_cubic,
}

CATEGORIES = ('idle', 'locomotion', 'gesture', 'facial', 'interaction')


def _number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return all(not isinstance(v, bool) and isinstance(v, (int, float))
                   and math.isfinite(float(v)) for v in value)
    return False


def _normalized(pose: Mapping[str, Any]) -> Pose:
    """Copy only finite numeric channels; a pose never carries labels."""
    result: Pose = {}
    for key, value in pose.items():
        if not isinstance(key, str) or not key or not _number(value):
            continue
        result[key] = (float(value[0]), float(value[1])) if isinstance(value, (tuple, list)) else float(value)
    return result


@dataclass(frozen=True)
class Keyframe:
    at: float
    pose: Pose
    easing: str = 'smoothstep'

    def __post_init__(self) -> None:
        if not math.isfinite(self.at) or self.at < 0:
            raise ValueError('Waktu keyframe harus angka detik yang valid.')
        if self.easing not in EASINGS:
            raise ValueError(f'Easing tidak dikenal: {self.easing}.')
        for key, value in self.pose.items():
            if not _number(value):
                raise ValueError(f'Nilai kanal gerak tidak valid: {key}.')


@dataclass(frozen=True)
class MotionClip:
    """One named motion, addressable by time in seconds."""

    name: str
    category: str
    duration: float
    keyframes: tuple[Keyframe, ...]
    loop: bool = False
    description: str = ''
    version: int = VERSION

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError('Motion clip harus punya nama.')
        if self.category not in CATEGORIES:
            raise ValueError(f'Kategori gerak tidak dikenal: {self.category}.')
        if not math.isfinite(self.duration) or self.duration <= 0:
            raise ValueError('Durasi clip harus lebih dari nol.')
        if len(self.keyframes) < 2:
            raise ValueError('Motion clip butuh minimal dua keyframe.')
        previous = -1.0
        for frame in self.keyframes:
            if frame.at <= previous and previous >= 0:
                raise ValueError('Keyframe harus berurutan tanpa waktu ganda.')
            previous = frame.at
        if self.keyframes[0].at != 0:
            raise ValueError('Keyframe pertama harus di detik nol.')
        if abs(self.keyframes[-1].at - self.duration) > 1e-9:
            raise ValueError('Keyframe terakhir harus tepat di durasi clip.')

    def local_time(self, t: float) -> float:
        if not math.isfinite(t) or t < 0:
            raise ValueError('Waktu sampling harus detik yang valid.')
        if self.loop:
            return t % self.duration
        return min(t, self.duration)

    def sample(self, t: float) -> Pose:
        moment = self.local_time(t)
        frames = self.keyframes
        for first, second in zip(frames, frames[1:]):
            if moment <= second.at:
                span = second.at - first.at
                raw = 0.0 if span <= 0 else (moment - first.at) / span
                return blend_poses(first.pose, second.pose, EASINGS[first.easing](raw))
        return dict(frames[-1].pose)

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': self.version,
            'name': self.name,
            'category': self.category,
            'duration': self.duration,
            'loop': self.loop,
            'description': self.description,
            'keyframes': [
                {'at': frame.at, 'easing': frame.easing,
                 'pose': {key: list(value) if isinstance(value, tuple) else value
                          for key, value in frame.pose.items()}}
                for frame in self.keyframes
            ],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'MotionClip':
        if not isinstance(payload, Mapping):
            raise ValueError('Data motion clip harus objek.')
        frames = tuple(
            Keyframe(at=float(row['at']), pose=_normalized(row.get('pose') or {}),
                     easing=str(row.get('easing') or 'smoothstep'))
            for row in payload.get('keyframes') or []
        )
        return cls(
            name=str(payload.get('name') or ''),
            category=str(payload.get('category') or ''),
            duration=float(payload.get('duration') or 0),
            keyframes=frames,
            loop=payload.get('loop') is True,
            description=str(payload.get('description') or ''),
            version=int(payload.get('version') or VERSION),
        )


def _clip(name: str, category: str, duration: float,
          rows: list[tuple[float, Mapping[str, Any], str]], *,
          loop: bool = False, description: str = '') -> MotionClip:
    return MotionClip(
        name=name,
        category=category,
        duration=duration,
        loop=loop,
        description=description,
        keyframes=tuple(Keyframe(at=at, pose=_normalized(pose), easing=easing)
                        for at, pose, easing in rows),
    )


def _walk_rows() -> list[tuple[float, dict[str, Any], str]]:
    rows = []
    for index in range(9):
        phase = index / 8
        pose = {key: value for key, value in walk_cycle(phase).items()
                if isinstance(value, (int, float))}
        rows.append((index * 0.125, pose, 'linear'))
    return rows


def _defaults() -> dict[str, MotionClip]:
    clips = [
        _clip('idle', 'idle', 2.0, [
            (0.0, {'torso_y': 0.0, 'head_tilt': 0.0, 'blink': 0.0}, 'smoothstep'),
            (0.8, {'torso_y': -1.5, 'head_tilt': 1.0, 'blink': 0.0}, 'smoothstep'),
            (1.2, {'torso_y': -1.5, 'head_tilt': 1.0, 'blink': 1.0}, 'smoothstep'),
            (1.4, {'torso_y': -0.5, 'head_tilt': 0.5, 'blink': 0.0}, 'smoothstep'),
            (2.0, {'torso_y': 0.0, 'head_tilt': 0.0, 'blink': 0.0}, 'smoothstep'),
        ], loop=True, description='Napas tenang dengan satu kedipan.'),
        _clip('breathe', 'idle', 3.0, [
            (0.0, {'torso_scale': 1.0}, 'smoothstep'),
            (1.5, {'torso_scale': 1.015}, 'smoothstep'),
            (3.0, {'torso_scale': 1.0}, 'smoothstep'),
        ], loop=True, description='Siklus napas tiga detik.'),
        _clip('walk', 'locomotion', 1.0, _walk_rows(), loop=True,
              description='Siklus jalan empat fase dari animation_rig.'),
        _clip('run', 'locomotion', 0.6, [
            (0.0, {'left_foot': 30.0, 'right_foot': -30.0, 'torso_pitch': 8.0}, 'linear'),
            (0.15, {'left_foot': 0.0, 'right_foot': 0.0, 'torso_pitch': 10.0}, 'linear'),
            (0.3, {'left_foot': -30.0, 'right_foot': 30.0, 'torso_pitch': 8.0}, 'linear'),
            (0.45, {'left_foot': 0.0, 'right_foot': 0.0, 'torso_pitch': 10.0}, 'linear'),
            (0.6, {'left_foot': 30.0, 'right_foot': -30.0, 'torso_pitch': 8.0}, 'linear'),
        ], loop=True, description='Lari cepat dengan condong tubuh.'),
        _clip('wave', 'gesture', 1.2, [
            (0.0, {'right_arm': 0.0, 'head_tilt': 0.0}, 'ease_in_out'),
            (0.3, {'right_arm': -120.0, 'head_tilt': -4.0}, 'ease_in_out'),
            (0.5, {'right_arm': -100.0, 'head_tilt': -4.0}, 'ease_in_out'),
            (0.7, {'right_arm': -120.0, 'head_tilt': -4.0}, 'ease_in_out'),
            (0.9, {'right_arm': -100.0, 'head_tilt': -4.0}, 'ease_in_out'),
            (1.2, {'right_arm': 0.0, 'head_tilt': 0.0}, 'ease_in_out'),
        ], description='Melambaikan tangan kanan dua kali.'),
        _clip('nod', 'gesture', 0.6, [
            (0.0, {'head_pitch': 0.0}, 'ease_in_out'),
            (0.2, {'head_pitch': 12.0}, 'ease_in_out'),
            (0.4, {'head_pitch': -4.0}, 'ease_in_out'),
            (0.6, {'head_pitch': 0.0}, 'ease_in_out'),
        ], description='Mengangguk satu kali.'),
        _clip('shake_head', 'gesture', 0.8, [
            (0.0, {'head_yaw': 0.0}, 'ease_in_out'),
            (0.2, {'head_yaw': -10.0}, 'ease_in_out'),
            (0.4, {'head_yaw': 10.0}, 'ease_in_out'),
            (0.6, {'head_yaw': -6.0}, 'ease_in_out'),
            (0.8, {'head_yaw': 0.0}, 'ease_in_out'),
        ], description='Menggelengkan kepala.'),
        _clip('point', 'gesture', 0.8, [
            (0.0, {'right_arm': 0.0, 'right_forearm': 0.0}, 'ease_in_out'),
            (0.3, {'right_arm': -90.0, 'right_forearm': -10.0}, 'ease_in_out'),
            (0.6, {'right_arm': -90.0, 'right_forearm': -10.0}, 'ease_in_out'),
            (0.8, {'right_arm': 0.0, 'right_forearm': 0.0}, 'ease_in_out'),
        ], description='Menunjuk ke depan.'),
        _clip('talk', 'facial', 0.8, [
            (0.0, {'mouth_open': 0.0}, 'linear'),
            (0.15, {'mouth_open': 0.6}, 'linear'),
            (0.3, {'mouth_open': 0.1}, 'linear'),
            (0.45, {'mouth_open': 0.7}, 'linear'),
            (0.6, {'mouth_open': 0.2}, 'linear'),
            (0.8, {'mouth_open': 0.0}, 'linear'),
        ], loop=True, description='Gerak mulut saat berbicara.'),
        _clip('listen', 'facial', 2.0, [
            (0.0, {'head_tilt': 0.0, 'blink': 0.0}, 'smoothstep'),
            (0.6, {'head_tilt': 6.0, 'blink': 0.0}, 'smoothstep'),
            (1.2, {'head_tilt': 6.0, 'blink': 1.0}, 'smoothstep'),
            (1.4, {'head_tilt': 6.0, 'blink': 0.0}, 'smoothstep'),
            (2.0, {'head_tilt': 0.0, 'blink': 0.0}, 'smoothstep'),
        ], loop=True, description='Mendengarkan dengan kepala sedikit miring.'),
        _clip('laugh', 'gesture', 0.7, [
            (0.0, {'torso_y': 0.0, 'head_pitch': 0.0, 'mouth_open': 0.0}, 'ease_in_out'),
            (0.2, {'torso_y': -4.0, 'head_pitch': -6.0, 'mouth_open': 0.8}, 'ease_in_out'),
            (0.4, {'torso_y': 0.0, 'head_pitch': 2.0, 'mouth_open': 0.4}, 'ease_in_out'),
            (0.55, {'torso_y': -3.0, 'head_pitch': -4.0, 'mouth_open': 0.7}, 'ease_in_out'),
            (0.7, {'torso_y': 0.0, 'head_pitch': 0.0, 'mouth_open': 0.0}, 'ease_in_out'),
        ], description='Tertawa ringan dengan gerak tubuh.'),
        _clip('turn_head', 'gesture', 0.6, [
            (0.0, {'head_yaw': 0.0}, 'ease_in_out'),
            (0.3, {'head_yaw': 45.0}, 'ease_in_out'),
            (0.6, {'head_yaw': 45.0}, 'ease_in_out'),
        ], description='Menoleh ke samping dan menahan pandangan.'),
        _clip('pick_up', 'interaction', 1.0, [
            (0.0, {'torso_pitch': 0.0, 'right_arm': 0.0}, 'ease_in_out'),
            (0.4, {'torso_pitch': 18.0, 'right_arm': 35.0}, 'ease_in_out'),
            (0.7, {'torso_pitch': 18.0, 'right_arm': 25.0}, 'ease_in_out'),
            (1.0, {'torso_pitch': 0.0, 'right_arm': 0.0}, 'ease_in_out'),
        ], description='Membungkuk mengambil benda lalu kembali tegak.'),
        _clip('hold_object', 'interaction', 1.0, [
            (0.0, {'right_arm': -35.0, 'right_forearm': -20.0}, 'smoothstep'),
            (0.5, {'right_arm': -37.0, 'right_forearm': -22.0}, 'smoothstep'),
            (1.0, {'right_arm': -35.0, 'right_forearm': -20.0}, 'smoothstep'),
        ], loop=True, description='Tangan menahan benda dengan stabil.'),
    ]
    return {clip.name: clip for clip in clips}


_REGISTRY: dict[str, MotionClip] = _defaults()


def available(category: str | None = None) -> tuple[str, ...]:
    if category is None:
        return tuple(sorted(_REGISTRY))
    if category not in CATEGORIES:
        raise ValueError(f'Kategori gerak tidak dikenal: {category}.')
    return tuple(sorted(name for name, clip in _REGISTRY.items() if clip.category == category))


def motion(name: str) -> MotionClip:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f'Motion tidak dikenal: {name}. Tersedia: {", ".join(available())}.') from None


def register(clip: MotionClip, *, replace: bool = False) -> MotionClip:
    if not isinstance(clip, MotionClip):
        raise ValueError('Hanya MotionClip yang dapat didaftarkan.')
    if clip.name in _REGISTRY and not replace:
        raise ValueError(f'Motion {clip.name} sudah terdaftar.')
    _REGISTRY[clip.name] = clip
    return clip


def sample(name: str | MotionClip, t: float) -> Pose:
    clip = name if isinstance(name, MotionClip) else motion(name)
    return clip.sample(t)


def blend(first: str | MotionClip, second: str | MotionClip, weight: float, t: float) -> Pose:
    """Mix two motions at time ``t``; weight 0 is the first, 1 the second."""
    a = first if isinstance(first, MotionClip) else motion(first)
    b = second if isinstance(second, MotionClip) else motion(second)
    return blend_poses(a.sample(t), b.sample(t), max(0.0, min(1.0, float(weight))))


def sequence(*items: str | MotionClip, name: str = 'sequence',
             category: str = 'gesture', loop: bool = False) -> MotionClip:
    """Concatenate motions into one clip, preserving each segment's poses."""
    if not items:
        raise ValueError('Sequence butuh minimal satu motion.')
    rows: list[Keyframe] = []
    offset = 0.0
    for item in items:
        clip = item if isinstance(item, MotionClip) else motion(item)
        for frame in clip.keyframes:
            at = offset + frame.at
            if rows and abs(rows[-1].at - at) < 1e-9:
                rows[-1] = Keyframe(at=at, pose=frame.pose, easing=frame.easing)
            else:
                rows.append(Keyframe(at=at, pose=dict(frame.pose), easing=frame.easing))
        offset += clip.duration
    return MotionClip(name=name, category=category, duration=offset,
                      keyframes=tuple(rows), loop=loop,
                      description='Gabungan: ' + ', '.join(
                          (item if isinstance(item, str) else item.name) for item in items))
