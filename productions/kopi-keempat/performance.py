"""Koreografi dalam ruang meja. Sumbu x positif menuju lawan bicara."""

from dataclasses import dataclass
from math import pi, sin

from actors import art


@dataclass(frozen=True)
class Pose:
    wrist: tuple[float, float]
    angle: float
    grip: float = 0
    opening: float = 0
    point: float = 0
    two: float = 0
    device: tuple[float, float] = (0, 0)
    roll: float = 0
    depth: float = 1
    tap: float = 0
    scratch: float = 0
    scratch_curl: float = 0
    index_curl: float = 0


def pulse(t, a, b, rise=0.35, fall=0.4):
    return art.ease(t, a - rise, a) * (1 - art.ease(t, b, b + fall))


def coffee(t, a):
    up = art.keys(t, (0, 24), (0.29, 0), (a[26] + 0.72, 0), (a[26] + 1.36, 31), (a[26] + 1.82, 0))
    return 187 + 0.22 * up, 579 - up


def harun(t, a, *, cup=None):
    x, y = coffee(t, a)
    release = pulse(t, a[2] + 0.08, a[6] - 0.86, 0.64, 0.62)
    interrupt = pulse(t, a[8] - 0.35, a[9] + 0.5, 0.52, 0.73)
    count = pulse(t, a[14] - 0.16, a[15] - 0.21, 0.51, 0.6)
    story = pulse(t, a[19] - 0.43, a[24] - 0.18, 0.58, 0.64)
    free = max(release, interrupt, count, story)
    ask = pulse(t, a[4] + 0.42, a[4] + 0.87, 0.49, 0.66)
    # The thought trails off when Nisa speaks over him.
    offer = pulse(t, a[8] + 0.32, a[9] - 0.37, 0.68, 0.83)
    point = pulse(t, a[14] + 0.68, a[14] + 1.43, 0.61, 0.54)
    cycle = pulse(t, a[19] + 0.49, a[20] - 0.87, 0.5, 0.71)
    two = pulse(t, a[23] + 0.13, a[23] + 0.96, 0.55, 0.55)
    lift = max(ask, offer, cycle, two)
    # Withdraw laterally before raising the hand so it clears the rim.
    wx = x - 127 - 44 * free + lift * (51 + 18 * cycle) + 9 * point + 34 * two
    wy = y - 39 + 13 * free - 104 * ask - 116 * offer - 102 * cycle - 137 * two - 63 * point
    angle = -0.02 - 0.36 * ask - 0.40 * offer - 0.58 * cycle - 0.95 * two + 0.22 * point
    if cup is not None:
        if cup.y < 579:
            wx, wy = cup.wrist
            angle = cup.hand_angle
        else:
            wy += 579 - y
            wx += 187 - x
    return Pose(
        (wx, wy),
        angle,
        1 - free,
        max(ask * 0.9, offer * 0.69, cycle * 0.88),
        point,
        two,
    )


def nisa(t, a):
    # The long axis rolls towards the table while the back stays in view.
    set_down = a[16] - 0.32
    lower = art.ease(t, set_down - 0.81, set_down)
    roll = art.ease(t, set_down - 0.75, set_down - 0.08)
    pitch = art.ease(t, set_down - 0.48, set_down)
    release = art.ease(t, set_down + 0.045, set_down + 0.57)
    read = pulse(t, a[7] + 0.22, a[10] - 0.47, 0.69, 0.72)
    check = pulse(t, a[9] + 0.16, a[9] + 1.34, 0.48, 0.57)
    listen = pulse(t, a[11], a[15] - 0.55, 0.97, 0.72)
    glance = pulse(t, a[5] + 0.38, a[5] + 0.83, 0.48, 0.62)
    tap = sum(pulse(t, a[9] + q, a[9] + q + 0.016, 0.095, 0.11) for q in (0.12, 0.43, 0.81))
    held = 1 - lower
    x = 146 + held * (-18 + 27 * read - 4 * listen + 11 * glance + 2 * sin(t * 1.7)) + 14 * sin(pi * lower)
    y = 562 + held * (-106 - 71 * read + 28 * listen - 12 * glance - 9 * check + 3 * sin(t * 1.93) + tap * 1.4)
    angle = art.lerp(0.26 - 0.13 * read + 0.09 * listen + 0.045 * glance + 0.025 * sin(t * 1.63), pi / 2, roll)
    depth = 1 - 0.72 * pitch
    # The fingers stay at the same grip until the phone is down.
    lift = pulse(t, a[18] + 0.24, a[18] + 0.76, 0.44, 0.52)
    surprise = pulse(t, a[22] + 0.28, a[23] + 0.13, 0.56, 0.66)
    invite = pulse(t, a[24] + 0.38, a[24] + 1.12, 0.63, 0.58)
    sugar = pulse(t, a[26] + 0.66, a[26] + 1.53, 0.44, 0.53)
    motion = max(lift * 0.8, invite, surprise)
    wx = x - 42 - 87 * release + motion * 55 + 33 * sugar
    wy = y + 24 * held - 11 * sin(pi * release) - 8 * release - 109 * motion - 67 * sugar
    wrist_angle = held * (-0.43 - 0.16 * read + 0.08 * listen) - 0.015 * release - 0.32 * motion - 0.09 * sugar
    return Pose(
        (wx, wy), wrist_angle, 1 - release, motion, sugar, device=(x, y), roll=angle, depth=depth, tap=tap
    )
