"""Deterministic 2D physics for falls, contact and secondary motion."""
from __future__ import annotations

import math
from dataclasses import dataclass

GROUND_Y = 1510.0
GRAVITY = 1850.0  # px/s^2
RESTITUTION = 0.12


@dataclass
class Body:
    x: float
    y: float
    vx: float
    vy: float
    tilt: float
    spin: float
    squash: float = 0.0


def integrate_fall(start_x: float, start_y: float, velocity_x: float,
                   velocity_y: float, tilt: float, spin: float,
                   seconds: float, steps: int = 48) -> list[Body]:
    """Integrate gravity and ground collision; return one body state per step."""
    dt = seconds / steps
    body = Body(start_x, start_y, velocity_x, velocity_y, tilt, spin)
    frames = [Body(**body.__dict__)]
    landed = False
    for _ in range(steps - 1):
        if not landed:
            body.vy += GRAVITY * dt
            body.x += body.vx * dt
            body.y += body.vy * dt
            body.tilt += body.spin * dt
            body.vx *= 0.995
            if body.y >= GROUND_Y:
                body.y = GROUND_Y
                if body.vy > 90:
                    body.vy = -body.vy * RESTITUTION
                    body.squash = min(0.3, body.vy / 2600 + 0.12)
                    body.spin *= 0.4
                else:
                    body.vy = 0.0
                    body.spin = 0.0
                    landed = True
        else:
            body.squash *= 0.82
            body.x += body.vx * dt
            body.vx *= 0.9
        frames.append(Body(**body.__dict__))
    return frames


def sample(frames: list[Body], phase: float) -> Body:
    index = min(len(frames) - 1, max(0, int(phase * (len(frames) - 1))))
    return frames[index]


def squash_stretch(velocity: float) -> tuple[float, float]:
    speed = min(1.0, abs(velocity) / 1400.0)
    return 1.0 + 0.12 * speed, 1.0 - 0.1 * speed


def secondary_sway(phase: float, strength: float = 1.0) -> float:
    """Hair/cloth follow-through: damped sinusoid with delayed phase."""
    return math.sin(phase * math.tau * 2.4) * math.exp(-1.6 * phase) * strength
