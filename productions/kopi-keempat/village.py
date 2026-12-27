"""Sawah, jalan kampung dan warung senja. Cat latar sekali per ukuran."""

import random
from functools import lru_cache
from math import cos, sin

import cairo

from actors import INK, art, at, grad, l, o, p, rr

SWAYING_PALMS = ((435, .86), (400, .67), (853, .88))


def palm(x, y, size, col, *, crown=True):
    with at(x, y, size):
        p(col, (-13, 5), (-5, -57, -17, -148, 0, -212), (6, -207), (1, -130, 9, -74, 5, 5))
        if crown:
            with at(3, -210):
                fronds(col)


def fronds(col):
    for j in range(10):
        with at(s=1 if j % 2 else -1, a=(j // 2 - 2) * 0.5, sy=1):
            l(col, 4, (0, 0), (30, -32, 67, -32, 96, 4))
            for k in range(24):
                xx = 4 * k + sin(j * k * 3.1) * 1.4
                yy = 0.011 * xx**2 - 1.02 * xx
                h = 6 + sin(k * 0.13) * 23 + sin(k * 3.5 + j) * 4
                p(col, (xx, yy - 3), (xx + 5, yy), (xx + h * 0.65, yy + h), (xx + 6, yy + 10))


def canopy(r, x, y, radius, colors):
    for i in range(70):
        x1, y1 = x + r.uniform(-1, 1) * radius, y + r.uniform(-0.45, 0.45) * radius
        s = radius * r.uniform(0.08, 0.24)
        col = colors[int((y1 - y) / radius * 2 + 1)]
        o(x1, y1, s, 0.77 * s, col)
        for j in range(10):
            with at(x1 + r.uniform(-s, s), y1 + r.uniform(-s, s), s * 0.13, r.uniform(-1, 1)):
                p(col, (-2, 0), (0, -1.9, 2, 0), (0, 1.95, -2, 0))


def landscape(*, living=False):
    r = random.Random(773)
    art.box(-50, -50, 1380, 800, grad(0, 0, 0, 360, "#85bbbf", "#ffe8b2", "#ffca86"))
    for x, y in [(510, 97), (842, 188), (112, 226), (1105, 120)]:
        for j in range(46):
            a = r.gauss(0, 60)
            o(
                x + a,
                y + r.gauss(0, 5),
                r.uniform(5, 76),
                r.uniform(1, 25) * max(0.2, 1 - abs(a / 120)),
                "#fff4cd64",
            )
    o(714, 187, 185, 185, art.glow(714, 187, 185, "#fffbd1", "#ffe18a00"))
    o(714, 187, 42, 42, "#fff9d8")
    for i, color in enumerate(("#b4afa0", "#819693", "#6b8478")):
        path = [
            (x, 299 + i * 24 + sin(x * 0.013 + i) * 26 + sin(x * 0.021 + i) * 14 + r.uniform(-3, 3))
            for x in range(-50, 1340, 10)
        ]
        p(color, *path, (1340, 500), (-50, 500))
    for x in range(-20, 1340, 105):
        palm(x, 366, r.uniform(0.24, 0.62), "#526d65")
        canopy(r, x, 361, 69, ("#80905f", "#566d57"))
    art.box(-50, 377, 1380, 380, grad(0, 377, 0, 550, "#ffde79", "#b7b64f", "#68783e"))
    for i in range(1050):
        x, y = r.randrange(-30, 1310), r.uniform(377, 550)
        l(
            r.choice(("#8c762e75", "#fff69394", "#73834291")),
            r.uniform(1, 3),
            (x, y),
            (x + r.uniform(3, 37), y - 2),
        )
    for y in [391, 407, 430, 466, 502]:
        p("#7a743c", (-30, y + 3), (1300, y - 11), (1300, y - 8), (-30, y + 10))
        l("#ffe797", 1.6, (-20, y + 1), (1300, y - 12))
    for x, y, s in [(210, 400, 1.2), (1071, 418, 1.4), (530, 392, 0.68)]:
        with at(x, y, s):
            art.box(-58, -47, 116, 47, "#e8ac6d", "#633b31")
            art.box(-53, -44, 24, 44, "#633b31")
            art.box(5, -36, 31, 21, "#744b39")
            p("#ac4832", (-76, -40), (-37, -80), (39, -80), (77, -40), edge="#5f3734")
            for j in range(-5, 6):
                l("#74312e", 1.85, (j * 7, -80), (j * 13, -41))
            l("#ffbd7b", 3, (-40, -81), (42, -81))
            l("#5f3734", 4, (-77, -40), (77, -40))
    for x, s in [(1120, 1.33), (1247, 1), *SWAYING_PALMS]:
        palm(x, 423, s, "#425a43", crown=not living or (x, s) not in SWAYING_PALMS)
    for x in range(0, 1310, 85):
        if 470 < x < 852:
            continue
        canopy(r, x, 424, 52, ("#9b9c45", "#536b41"))
    for x in (80, 1213):
        with at(x, 533, 1 if x == 80 else -1, sy=1):
            p(
                "#524034",
                (-50, 21),
                (-4, -170, -91, -351, -43, -528),
                (12, -555),
                (-10, -294, 68, -276, 201, -423),
                (116, -269, 7, -260, 11, -212),
                (18, -24),
                (61, 20),
                edge=INK,
            )
            for j in range(9):
                l("#7d6041", 2, (-18 + j * 3, 0), (-28 + j * 4, -161, -9 + j * 3, -200, -47 + j * 4, -320))
            for dx in (0, 155, 236):
                canopy(r, dx, -389 - abs(dx) * 0.49, 152, ("#91a24e", "#374f40"))
    art.box(-40, 503, 1370, 230, "#c49b68")
    for i in range(260):
        x, y = r.randrange(-20, 1320), r.uniform(498, 620)
        o(x, y, r.uniform(1, 23), r.uniform(0.7, 2.7), r.choice(("#97633e", "#f8d398", "#87603f")))
    for i in range(900):
        x, y = r.uniform(-50, 1320), r.uniform(481, 505)
        h = r.uniform(3, 37)
        p(r.choice(("#616b31", "#869537", "#cdba47")), (x, y), (x + r.uniform(-20, 20), y - h), (x + 4, y))
    art.box(-40, 0, 1360, 610, art.glow(706, 247, 507, "#ffcb6b96", "#ffe2a100"))


def wood(x, y, w, h, vert=False):
    r = random.Random(int(x + y))
    col = grad(x, y, x + (w if vert else 0), y + (0 if vert else h), "#d88e50", "#995033", "#703e31")
    art.box(x, y, w, h, col, "#432a2b", 3)
    for i in range(int(w * h / 840)):
        u, v = r.random(), r.random()
        d = r.random() * 0.3
        a, b = x + u * w, y + v * h
        l(
            r.choice(("#492c2988", "#ffe1a350")),
            r.uniform(0.5, 2.5),
            (a, b),
            (a + (1.5 if vert else min(d, 1 - u) * w), b + (min(d, 1 - v) * h if vert else 1.5)),
        )


def stall():
    for x in (57, 1174):
        wood(x, -40, 53, 770, True)
        for j in (30, 47, 422, 450):
            o(x + 20, j, 5, 5, "#422e29")
            o(x + 19, j - 1, 3, 3, "#8c6e57")
    for y in (435, 475):
        wood(-40, y, 1370, 35)
    wood(-40, -40, 1370, 65)
    l("#412623", 3, (52, 2), (385, 95, 950, 71, 1200, 6))
    for x, y in [(178, 28), (494, 59), (817, 53), (1090, 27)]:
        l(INK, 3, (x, y), (x, y + 26))
        rr(x - 11, y + 21, 22, 22, 5, "#51312b", INK)
        o(x, y + 49, 15, 18, "#fff3b4", "#814e35")
        o(x, y + 50, 58, 58, art.glow(x, y + 50, 58, "#fffec5a6", "#ffbb4e00"))
    # Hanging sachets and enamel kettle shelf
    for i in range(3):
        for j in range(5):
            with at(1233 + i * 34, 66 + j * 54, 1, 0.04 * cos(i + j)):
                col = ["#cf5536", "#e9b54c", "#457f66"][i]
                rr(0, 0, 33, 53, 3, col, INK, 1.5)
                o(16, 22, 12, 10, "#fff1c7")
                p("#743b29", (8, 20), (23, 20), (21, 28), (11, 28))
                l("#fffecd", 2, (4, 39), (28, 39))
                l("#632d22", 1, (0, 48), (31, 48))


def counter():
    for i in range(4):
        wood(-60, 548 + i * 54, 1400, 54)
        if i == 0:
            l("#ffdf81", 3, (-30, 549), (1340, 549))
    # Clear the near elbow's sweep across the counter.
    for i in range(5):
        o(-32 + i * 16, 582, 50, 9, "#46202329")
    # glass jar of curled crackers
    with at(0, 565, .72):
        rr(-66, -133, 132, 149, 29, "#ffefb054", "#4f3730", 3)
        r = random.Random(8)
        for i in range(20):
            with at(r.uniform(-42, 42), r.uniform(-87, -7), 1, r.random() * 3):
                o(0, 0, 19, 17, "#fada94", "#99562c", 1.8)
                for j in range(3):
                    o(-9 + j * 9, 0, 4, 11, None, "#c68849", 1.6)
        rr(-57, -149, 114, 25, 6, "#c9412e", INK, 2)
        rr(-59, -106, 9, 83, 4, "#ffffff89")
        rr(41, -99, 12, 41, 6, "#ffffff59")
    with at(1210, 578):
        for j in range(10):
            with at(0, 0, 1, (j - 4) * 0.067):
                rr(-4, -160 - j * 3, 9, 160, 4, ["#fff1d8", "#c94532", "#edbe53"][j % 3], INK, 1.7)
        rr(-50, -105, 100, 112, 12, "#447e7d", INK, 3)
        l("#ffd788", 4, (-47, -80), (47, -80))
        l("#ffd788", 2, (-47, -74), (47, -74))


def context(surface):
    c = art.C = cairo.Context(surface)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    return c


@lru_cache(None)
def plate(draw):
    old = art.C
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2760, 1640)
    c = context(surface)
    c.scale(2, 2)
    c.translate(50, 50)
    draw()
    art.C = old
    return surface


def show(draw, dx=0):
    with at(dx - 50, -50, 0.5):
        art.C.set_source_surface(plate(draw))
        art.C.paint()


def live_landscape():
    landscape(living=True)


@lru_cache(maxsize=1)
def crown_plate():
    old = art.C
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 500, 500)
    c = context(surface)
    c.translate(250, 250)
    c.scale(2, 2)
    fronds("#4a6047")
    art.C = old
    return surface


@lru_cache(maxsize=1)
def soft_landscape():
    import cv2
    import numpy as np

    surface = plate(live_landscape)
    image = np.frombuffer(surface.get_data(), np.uint8).reshape(1640, 2760, 4)
    soften = cv2.GaussianBlur(image, (0, 0), 4.8).copy()
    return cairo.ImageSurface.create_for_data(soften, cairo.FORMAT_ARGB32, 2760, 1640)


def wind(t, phase=0.):
    return .68 * sin(t * 1.08 + phase) + .24 * sin(t * 2.51 + 1.8 * phase)


def living_background(t, dx, focus):
    show(live_landscape, dx)
    if focus > .02:
        with at(dx - 50, -50, .5):
            art.C.set_source_surface(soft_landscape())
            art.C.paint_with_alpha(focus)
    for j, (x, size) in enumerate(SWAYING_PALMS):
        with at(x + 3 * size + dx, 423 - 210 * size, size, .055 * wind(t, j * .88)):
            with at(-125, -125, .5):
                art.C.set_source_surface(crown_plate())
                art.C.paint_with_alpha(1 - .23 * focus)


@lru_cache(maxsize=1)
def dust_particles():
    rng = random.Random(84201)
    return tuple((rng.uniform(135, 1155), rng.uniform(95, 515), rng.uniform(3., 8.),
                  rng.random(), rng.uniform(.65, 1.85)) for _ in range(29))


def atmosphere(t):
    for index, (x, y, life, phase, size) in enumerate(dust_particles()):
        age = (phase + t / life) % 1.
        opacity = round(28 * sin(age * 3.14159)**2)
        o(x + 27 * age + 7 * wind(t, index), y - 38 * age, size, size, f"#fff7c5{opacity:02x}")
    light = round(10 + 5 * wind(t, .7))
    o(771, 283, 442, 442, art.glow(771, 283, 442, f"#ffda8b{light:02x}", "#ffe9bb00"))


def steam(t, cup):
    # Rise in world space even when the cup rotates. The freshest curl shares
    # its emitter with the rim; older wisps drift and fade.
    for index in range(6):
        u = (t * .57 + index / 6) % 1.
        width = 2.3 + 6.4 * u
        alpha = round(43 * sin(u * 3.14159)**1.5 * (1 - .76 * abs(cup.angle) / .22))
        x, y = cup.point((-18 + index * 5, -90))
        x += (24 * wind(t, .26 * index) + 11 * sin(9 * u + index)) * u
        y -= 74 * u
        l(f"#fff5db{alpha:02x}", width, (x, y),
          (x + 4, y - 8, x - 5 + 5 * wind(t), y - 13, x + 6 * wind(t), y - 22))
