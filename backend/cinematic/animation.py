"""Animation state machine: anticipation, contact, follow-through, IK targets."""
from __future__ import annotations

import math

from .physics import GROUND_Y, Body, secondary_sway

BASE: dict[str, float] = dict(
    x=540.0, y=1260.0, lean=0.0, head=0.0,
    armL=-0.6, armR=0.6, elbowL=0.3, elbowR=-0.3,
    legL=0.12, legR=-0.12, kneeL=0.2, kneeR=-0.2,
    blink=0.0, mouth=0.08, eye=0.0, breath=0.0, tilt=0.0,
    contact=0.0, squash=0.0, sway=0.0, brow=0.0,
)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


def segment(phase: float) -> tuple[str, float]:
    """Entry -> anticipation -> action -> contact -> follow-through -> recovery."""
    if phase < 0.12:
        return 'anticipation', ease(phase / 0.12)
    if phase < 0.62:
        return 'action', ease((phase - 0.12) / 0.5)
    if phase < 0.78:
        return 'contact', ease((phase - 0.62) / 0.16)
    if phase < 0.92:
        return 'follow', ease((phase - 0.78) / 0.14)
    return 'recovery', ease((phase - 0.92) / 0.08)


def two_bone_ik(root: tuple[float, float], target: tuple[float, float],
                upper: float, lower: float, bend: float = 1.0) -> tuple[tuple[float, float], tuple[float, float]]:
    """Solve 2-bone IK. Returns (joint, end). End is clamped to reachable target."""
    dx, dy = target[0] - root[0], target[1] - root[1]
    distance = max(1e-3, math.hypot(dx, dy))
    reach = upper + lower - 1e-3
    if distance > reach:
        dx, dy = dx * reach / distance, dy * reach / distance
        distance = reach
    base = math.atan2(dy, dx)
    cos_angle = (upper * upper + distance * distance - lower * lower) / (2 * upper * distance)
    cos_angle = max(-1.0, min(1.0, cos_angle))
    offset = math.acos(cos_angle) * bend
    joint = (root[0] + upper * math.cos(base + offset),
             root[1] + upper * math.sin(base + offset))
    end = (root[0] + distance * math.cos(base), root[1] + distance * math.sin(base))
    return joint, end


def motion_pose(action: str, phase: float, *, body: Body | None = None,
                handlebar: tuple[float, float] | None = None,
                pedals: tuple[tuple[float, float], tuple[float, float]] | None = None,
                hand_target: tuple[float, float] | None = None) -> dict[str, float]:
    """Produce a pose with IK targets so limbs can actually touch objects."""
    pose = dict(BASE)
    stage, t = segment(phase)
    local = phase * math.tau
    pose.update(breath=0.5 + 0.5 * math.sin(local * 2.2),
                blink=1.0 if (phase * 13.0) % 1.0 > 0.95 else 0.0,
                sway=secondary_sway(phase, 1.0 if action in {'fall', 'run', 'stand'} else 0.4),
                eye=math.sin(local * 0.6) * 0.25,
                brow=0.0)
    hooks = {'anticipation': 0.18, 'action': 1.0, 'contact': 0.85,
             'follow': 0.42, 'recovery': 0.12}
    weight = hooks[stage]

    if action in {'ride', 'pedal'}:
        cycle = math.sin(local * 2.8)
        pose.update(x=430.0, y=1300.0, lean=0.16 + 0.04 * cycle,
                    head=-0.05, legL=0.85 + 0.38 * cycle, legR=0.85 - 0.38 * cycle,
                    kneeL=0.9 + 0.4 * max(0, cycle), kneeR=0.9 + 0.4 * max(0, -cycle),
                    mouth=0.06, brow=-0.1, tilt=0.0)
        if handlebar:
            pose['handL_target'] = (handlebar[0] - 28, handlebar[1] + 8)
            pose['handR_target'] = (handlebar[0] + 28, handlebar[1] + 8)
        if pedals:
            pose['footL_target'] = pedals[0]
            pose['footR_target'] = pedals[1]
    elif action == 'lose_balance':
        pose.update(x=500.0 + 60 * t, y=1260.0 - 20 * t,
                    lean=(0.12 + 0.75 * weight) * (0.6 + t),
                    armL=-2.0 - 0.3 * weight, armR=1.8 + 0.3 * weight,
                    mouth=0.75, brow=0.8, eye=-0.6,
                    tilt=0.25 + 0.55 * weight)
    elif action == 'fall' and body is not None:
        pose.update(x=body.x, y=body.y, lean=0.8 + body.tilt,
                    armL=-2.2 - 0.3 * t, armR=2.1 + 0.2 * t,
                    legL=0.9, legR=-0.7, mouth=0.95, brow=1.0, eye=-0.8,
                    tilt=body.tilt, squash=body.squash)
    elif action == 'land' and body is not None:
        pose.update(x=body.x, y=body.y, lean=1.05, armL=-1.2, armR=1.0,
                    legL=1.1, legR=-0.9, mouth=0.85, brow=0.9, eye=-0.5,
                    tilt=0.85, squash=body.squash)
    elif action == 'kneel':
        descend = t if stage == 'anticipation' else 1.0
        pose.update(x=820.0 - 30 * descend, y=GROUND_Y - 120 + 60 * descend,
                    lean=0.2 + 0.42 * descend, armL=-1.35, armR=-1.05,
                    legL=0.5 + 0.9 * descend, legR=-0.3 - 0.2 * descend,
                    kneeL=0.4 + 1.2 * descend, kneeR=0.35, mouth=0.1, brow=0.15,
                    contact=0.9 if stage in {'contact', 'follow'} else 0.0)
        if hand_target:
            pose['handR_target'] = hand_target
            pose['handL_target'] = (hand_target[0] - 60, hand_target[1] + 20)
    elif action == 'help_stand':
        rise = 0.15 + 0.85 * t
        pose.update(x=650.0 + 70 * rise, y=GROUND_Y - 110 - 170 * rise,
                    lean=0.55 - 0.42 * rise, armL=-1.2, armR=-0.9,
                    legL=1.25 - 0.95 * rise, legR=-0.35 + 0.3 * rise,
                    kneeL=1.4 - 1.1 * rise, kneeR=0.4, mouth=0.2, brow=0.3,
                    contact=1.0 if stage != 'recovery' else 0.3)
        if hand_target:
            pose['handL_target'] = hand_target
    elif action in {'approach', 'walk', 'run'}:
        speed = 2.4 if action == 'run' else 1.6
        stride = math.sin(local * speed)
        pose.update(x=140.0 + 620 * t, y=1260.0, lean=0.08 if action == 'walk' else 0.3,
                    legL=0.6 * stride, legR=-0.6 * stride,
                    kneeL=0.3 + 0.35 * max(0, stride), kneeR=0.3 + 0.35 * max(0, -stride),
                    armL=-0.65 - 0.45 * stride, armR=0.65 - 0.45 * stride,
                    mouth=0.25 if action == 'run' else 0.1, brow=0.2)
    elif action == 'stand':
        rise = t
        pose.update(x=540.0, y=1260.0 - 10 * rise,
                    lean=0.18 - 0.16 * rise, head=-0.12 * rise,
                    armL=-0.7, armR=0.7, legL=0.12, legR=-0.12,
                    mouth=0.12, brow=-0.1)
        if hand_target:
            pose['handR_target'] = hand_target
    elif action == 'emotional':
        pose.update(x=540.0, y=1260.0, lean=0.05, head=0.16,
                    armL=-1.7 - 0.2 * weight, armR=1.7 + 0.2 * weight,
                    legL=0.1, legR=-0.1, mouth=0.05, brow=-0.3, eye=0.0)
    elif action == 'gesture':
        pose.update(x=540.0, y=1260.0, armR=-1.5 - 0.3 * weight, head=-0.1,
                    elbowR=-0.5, mouth=0.12, brow=0.1)
    else:  # idle
        pose.update(mouth=0.06, armL=-0.55, armR=0.55)
    return pose
