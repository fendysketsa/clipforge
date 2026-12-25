"""Seni 2D 'Salah Langkah di Pasar': rig karakter sel, latar pasar, dan properti."""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, tau
import random

import cairo

INK = '#3a2932'
C = None
SPEECH = {}  # diisi film.py tiap frame: nama -> (jaw, width, round, open)
W, H = 1920, 1080


# ------------------------------------------------------------ primitives ----
@lru_cache(None)
def rgba(color):
    col = color.lstrip('#')
    if len(col) == 6:
        col += 'ff'
    return tuple(v / 255 for v in bytes.fromhex(col))


def fill(col):
    if isinstance(col, str):
        C.set_source_rgba(*rgba(col))
    else:
        C.set_source(col)


def stops(gradient, cols):
    for i, col in enumerate(cols):
        gradient.add_color_stop_rgba(i / (len(cols) - 1), *rgba(col))
    return gradient


def grad(x, y, u, v, *cols):
    return stops(cairo.LinearGradient(x, y, u, v), cols)


def glow(x, y, r, *cols):
    return stops(cairo.RadialGradient(x, y, 0, x, y, r), cols)


def ease(t, a, b):
    u = min(1.0, max(0.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def keys(t, *knots):
    for (a, u), (b, v) in zip(knots, knots[1:]):
        if t < b:
            return u + (v - u) * ease(t, a, b)
    return knots[-1][1]


def lerp(a, b, u):
    return a + (b - a) * u


@contextmanager
def at(x=0, y=0, s=1, a=0, sy=None):
    C.save()
    C.translate(x, y)
    C.rotate(a)
    C.scale(s, s if sy is None else sy)
    try:
        yield
    finally:
        C.restore()


@contextmanager
def cam(cx, cy, zoom=1.0, drift=0.0, t=0.0, roll=0.0):
    C.save()
    C.translate(W / 2 + sin(t * 0.7) * drift, H / 2 + cos(t * 0.53) * drift * 0.6)
    if roll:
        C.rotate(roll)
    C.scale(zoom, zoom)
    C.translate(-cx, -cy)
    try:
        yield
    finally:
        C.restore()


def draw(col, edge=None, w=2.0):
    if col:
        fill(col)
        C.fill_preserve()
    if edge:
        fill(edge)
        C.set_line_width(w)
        C.stroke()
    C.new_path()


def path(*pts):
    C.new_path()
    C.move_to(*pts[0])
    for p in pts[1:]:
        if len(p) == 2:
            C.line_to(*p)
        elif len(p) == 4:
            x0, y0 = C.get_current_point()
            C.curve_to(x0, y0, p[0], p[1], p[2], p[3])
        else:
            C.curve_to(*p)


def shape(col, *pts, edge=None, w=2.0):
    path(*pts)
    C.close_path()
    draw(col, edge, w)


def line(col, w, *pts):
    path(*pts)
    draw(None, col, w)


def oval(x, y, rx, ry, col, edge=None, w=2.0):
    with at(x, y, rx, sy=ry):
        C.new_path()
        C.arc(0, 0, 1, 0, tau)
    draw(col, edge, w)


def box(x, y, w, h, col, edge=None, lw=2.0):
    C.rectangle(x, y, w, h)
    draw(col, edge, lw)


def round_rect(x, y, w, h, r, col, edge=None, lw=2.0):
    r = min(r, w / 2, h / 2)
    C.new_sub_path()
    C.arc(x + w - r, y + r, r, -pi / 2, 0)
    C.arc(x + w - r, y + h - r, r, 0, pi / 2)
    C.arc(x + r, y + h - r, r, pi / 2, pi)
    C.arc(x + r, y + r, r, pi, 3 * pi / 2)
    C.close_path()
    draw(col, edge, lw)


def capsule(x0, y0, x1, y1, w, col, edge=None):
    C.set_line_cap(cairo.LINE_CAP_ROUND)
    C.new_path()
    C.move_to(x0, y0)
    C.line_to(x1, y1)
    fill(col)
    C.set_line_width(w)
    C.stroke_preserve()
    if edge:
        fill(edge)
        C.set_line_width(w + 3)
        C.stroke()
        C.new_path()
        C.move_to(x0, y0)
        C.line_to(x1, y1)
        fill(col)
        C.set_line_width(w)
        C.stroke()
    else:
        C.new_path()




def mix(c1, c2, u):
    a, b = rgba(c1), rgba(c2)
    return '#%02x%02x%02x' % tuple(int(round((a[i] + (b[i] - a[i]) * u) * 255)) for i in range(3))


def darken(c, u):
    return mix(c, '#1e1218', u)


def lighten(c, u):
    return mix(c, '#fff4de', u)


def limb(x0, y0, x1, y1, w0, w1, col, edge=None, lw=2.2):
    dx, dy = x1 - x0, y1 - y0
    if hypot(dx, dy) < 0.01:
        oval(x0, y0, w0 / 2, w0 / 2, col, edge, lw)
        return
    a = atan2(dy, dx)
    r0, r1 = w0 / 2, w1 / 2
    nx, ny = cos(a + pi / 2), sin(a + pi / 2)
    C.new_path()
    C.move_to(x0 + nx * r0, y0 + ny * r0)
    C.line_to(x1 + nx * r1, y1 + ny * r1)
    C.arc(x1, y1, r1, a + pi / 2, a + 3 * pi / 2)
    C.line_to(x0 - nx * r0, y0 - ny * r0)
    C.arc_negative(x0, y0, r0, a - pi / 2, a + pi / 2)
    C.close_path()
    draw(col, edge, lw)


def draw_shoe(x, y, g=1.0, col='#2a2a30', kind='sneaker'):
    edge = INK
    hi, lo = lighten(col, 0.22), darken(col, 0.3)
    with at(x, y):
        round_rect(-10 * g, 2.5, 46 * g, 7.5, 3.5, lo if kind != 'flat' else '#4a3a30', edge=edge, lw=1.8)
        if kind == 'flat':
            shape(grad(0, -4, 0, 5, hi, col), (-9 * g, -2), (-5 * g, -8, 8 * g, -9, 18 * g, -5),
                  (28 * g, -2, 34 * g, 1, 33 * g, 4), (-9 * g, 4), edge=edge, w=2.0)
            line(hi, 1.5, (-5 * g, -5), (10 * g, -6))
            line(lo, 1.6, (8 * g, -4), (12 * g, 2))
            oval(20 * g, 1.2, 4.5 * g, 1.7 * g, lighten(col, 0.35))
        else:
            shape(grad(0, -10, 0, 5, hi, col, lo), (-10 * g, -2), (-8 * g, -9 * g, 4 * g, -11 * g, 14 * g, -8 * g),
                  (25 * g, -5 * g, 35 * g, -1, 34 * g, 4), (-9 * g, 4), edge=edge, w=2.1)
            shape(lighten(col, 0.14), (19 * g, -3 * g), (28 * g, -1.5 * g, 35 * g, 0.5, 33.5 * g, 4),
                  (20 * g, 4), (17 * g, 2), edge=edge, w=1.4)
            if kind == 'sneaker':
                for i in range(3):
                    line('#e8e2d6cc', 1.9, (4 * g + i * 5 * g, -8 * g + i * 1.6 * g),
                         (10 * g + i * 5 * g, -5 * g + i * 1.5 * g))
                line(hi, 1.5, (-6 * g, -6 * g), (2 * g, -8.5 * g))
            else:
                line(hi, 1.6, (-6 * g, -6 * g), (8 * g, -8 * g))
            oval(22 * g, -1.5 * g, 5 * g, 1.6 * g, lighten(col, 0.4) + '99')
            line(lo, 1.5, (-8 * g, 3.6), (32 * g, 3.6))
        shape(col, (-12 * g, -3), (-8 * g, -8, -2 * g, -8, 0, -3), (-4 * g, 5), (-12 * g, 5), edge=edge, w=1.7)


def draw_leg(hx, hy, kx, ky, ax, ay, th, ca, pant_col, bare, skin, shoe_col, shoe_kind='sneaker', g=1.0, back=False):
    edge = INK
    if back:
        pant_col = darken(pant_col, 0.10)
        skin = darken(skin, 0.10)
        shoe_col = darken(shoe_col, 0.12)
    if bare:
        skin_grad = grad(hx, hy, ax, ay, lighten(skin, 0.12), skin, darken(skin, 0.14))
        limb(hx, hy, kx, ky, th * g * 0.85, ca * g * 1.15, skin_grad, edge, 1.85)
        limb(kx, ky, ax, ay - 3, ca * g * 1.12, ca * g * 0.68, skin_grad, edge, 1.85)
        oval(kx, ky, ca * g * 0.4, ca * g * 0.34, lighten(skin, 0.12), edge=None)
        line(darken(skin, 0.22) + '88', 1.8, (kx - 4 * g, ky - 6), (kx + 4 * g, ky + 2))
        oval(ax, ay - 4, ca * g * 0.32, ca * g * 0.28, skin, edge, 1.8)
    else:
        pant_grad = grad(hx, hy, ax, ay, lighten(pant_col, 0.12), pant_col, darken(pant_col, 0.16))
        limb(hx, hy, kx, ky, th * g, ca * g * 1.12, pant_grad, edge, 1.85)
        limb(kx, ky, ax, ay - 4, ca * g * 1.08, ca * g * 0.78, pant_grad, edge, 1.85)
        line(darken(pant_col, 0.22) + '99', 1.9, (kx - 6 * g, ky + 4), (kx + 6 * g, ky + 13))
        line(lighten(pant_col, 0.22) + '66', 1.8, (hx + 4 * g, hy + 16), (kx - 2 * g, ky - 12))
        line(darken(pant_col, 0.3), 2.2, (ax - 9 * g, ay - 10), (ax + 9 * g, ay - 10))
        oval(ax, ay - 3, ca * g * 0.42, ca * g * 0.3, pant_col, edge, 2.0)
    draw_shoe(ax, ay, g, shoe_col, shoe_kind)


def text(x, y, txt, size, col, centered=True, bold=True, italic=False):
    C.select_font_face('Lato', cairo.FONT_SLANT_ITALIC if italic else cairo.FONT_SLANT_NORMAL,
                       cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    C.set_font_size(size)
    if centered:
        x -= C.text_extents(txt).width / 2
    fill(col)
    C.move_to(x, y)
    C.show_text(txt)


def wrap(txt, limit=52):
    words = txt.split()
    rows, current = [], ''
    for word in words:
        if len(current) + len(word) + (1 if current else 0) > limit:
            rows.append(current)
            current = word
        else:
            current = (current + ' ' + word).strip()
    if current:
        rows.append(current)
    return rows


# ------------------------------------------------------------------ cast ----
CAST = {
    'doni': dict(skin='#e8a473', shade='#c97f58', hair='#1f1c26', style='tshirt', shirt='#888d94',
                 shirt2='#6c7178', pants='#3e5a78', shoes='#2b2b33', headgear='cap', cap='#20222a',
                 brow='#1f1c26', eye='#4a2c22', build='slim', sleeve='short'),
    'siti': dict(skin='#ecb48a', shade='#cf8c66', hair='#2a2428', style='dress', shirt='#96603d',
                 shirt2='#7a4a2c', skirt='#8a5636', shoes='#5a3a2a', headgear='hijab',
                 hijab='#7a4a2a', hijab2='#5c3419', brow='#3a2a26', eye='#3f2820',
                 build='female', sleeve='long', pattern=True),
    'slamet': dict(skin='#d99a6c', shade='#b97b52', hair='#b9b3ad', style='collared', shirt='#c9b37e',
                   shirt2='#a48f5d', pants='#4b4a4a', shoes='#3a3028', headgear='peci', cap='#1f1f24',
                   mustache='#c7c0b8', brow='#8a827a', eye='#3f2a20', build='normal', sleeve='short',
                   age=0.8),
    'bowo': dict(skin='#c98a5e', shade='#a86d48', hair='#221f24', style='tank', shirt='#3f6f52',
                 shirt2='#2e5440', pants='#4a4036', shoes='#3a3028', headgear=None,
                 brow='#221f24', eye='#3a241c', build='big', girth=1.22, sleeve='none'),
    'udin': dict(skin='#e2a273', shade='#c48155', hair='#25212a', style='apron', shirt='#e0a32e',
                 shirt2='#c0851e', apron='#6b4a30', pants='#4a4f63', shoes='#33343c',
                 headgear='cap', cap='#3a6e5f', brow='#25212a', eye='#3a241c', build='slim',
                 sleeve='short'),
    'joko': dict(skin='#c98e63', shade='#a97049', hair='#1f1d24', style='uniform_joko',
                 shirt='#3c4a66', shirt2='#2c374e', pants='#252b38', shoes='#1b1b22',
                 headgear='security_cap', cap='#2c374e', mustache='#2a2630', brow='#1f1d24',
                 eye='#33221a', build='normal', sleeve='long'),
    'marni': dict(skin='#e0a87f', shade='#c2865c', hair='#8f8a87', style='kebaya', shirt='#9c3f62',
                  shirt2='#7a2c4a', skirt='#6a4630', shoes='#4d3428', headgear='bun',
                  glasses=True, brow='#6a625c', eye='#3a241c', build='female', sleeve='long',
                  age=0.7),
    'arif': dict(skin='#d59a6d', shade='#b57a4f', hair='#1e1c26', style='uniform_arif',
                 shirt='#345f8f', shirt2='#274a70', pants='#263445', shoes='#1b1b22',
                 headgear='police_cap', cap='#274a70', brow='#1e1c26', eye='#33221a',
                 build='normal', sleeve='long'),
    'penjual': dict(skin='#e3aa80', shade='#c4885c', hair='#2a2428', style='apron', shirt='#c96f4c',
                    shirt2='#a8553a', apron='#e8dcc0', pants='#6a5a4a', shoes='#5a3a2a',
                    headgear='hijab', hijab='#d9b06a', hijab2='#b98d48', brow='#3a2a26',
                    eye='#3f2820', build='female', sleeve='long'),
    'pembeli': dict(skin='#e6ad84', shade='#c98a62', hair='#2a2428', style='dress', shirt='#4f7f9a',
                    shirt2='#3c647c', skirt='#4f6a7a', shoes='#46342a', headgear='hijab',
                    hijab='#3f6f7a', hijab2='#2e545e', brow='#3a2a26', eye='#3f2820',
                    build='female', sleeve='long'),
    'ikan': dict(skin='#c98a5e', shade='#a86d48', hair='#232028', style='apron', shirt='#e9e2d2',
                 shirt2='#c9c0ad', apron='#3f6a80', pants='#3b3b44', shoes='#2a2a30',
                 headgear='cap', cap='#3a4a58', mustache='#2a2630', brow='#232028',
                 eye='#3a241c', build='normal', sleeve='short'),
    'warga1': dict(skin='#d99a6c', shade='#b97b52', hair='#231f28', style='tshirt', shirt='#7a5f8a',
                   shirt2='#604870', pants='#3c3c48', shoes='#2a2a30', headgear=None,
                   brow='#231f28', eye='#3a241c', build='normal', sleeve='short'),
    'warga2': dict(skin='#e6ad84', shade='#c98a62', hair='#2a2428', style='dress', shirt='#c98a5a',
                   shirt2='#a86a40', skirt='#8a5a3a', shoes='#46342a', headgear='hijab',
                   hijab='#8a3a3a', hijab2='#6a2828', brow='#3a2a26', eye='#3f2820',
                   build='female', sleeve='long'),
    'warga3': dict(skin='#c98e63', shade='#a97049', hair='#1f1d24', style='collared', shirt='#6a8a4f',
                   shirt2='#54703c', pants='#3e3a36', shoes='#2a2a30', headgear='peci',
                   cap='#22242a', brow='#1f1d24', eye='#33221a', build='normal', sleeve='short'),
    'pedagang': dict(skin='#c98a5e', shade='#a86d48', hair='#232028', style='apron', shirt='#b35a3a',
                     shirt2='#8f4528', apron='#d8c8a8', pants='#3b3b44', shoes='#2a2a30',
                     headgear='cap', cap='#6a4a30', mustache='#2a2630', brow='#232028',
                     eye='#3a241c', build='normal', sleeve='short'),
    'beggar': dict(skin='#d6a077', shade='#b8845c', hair='#cfcac4', style='dress', shirt='#7a6a5a',
                   shirt2='#5e5044', skirt='#6a5a4a', shoes='#4a3a30', headgear='hijab',
                   hijab='#8a8070', hijab2='#6c6254', brow='#8a8078', eye='#3a241c',
                   build='female', sleeve='long', age=0.9),
}
EXTRA_CASTS = [
    dict(skin='#e0a67c', shade='#c08660', hair='#26222c', style='tshirt', shirt='#b76a6a',
         shirt2='#965050', pants='#3c4658', shoes='#2a2a30', headgear='hijab', hijab='#7a5a9a',
         hijab2='#5e4378', brow='#2a2630', eye='#3a241c', build='female', sleeve='long'),
    dict(skin='#c98a5e', shade='#a86d48', hair='#232028', style='collared', shirt='#4f8a7a',
         shirt2='#3c6c5e', pants='#3e3a36', shoes='#2a2a30', headgear='peci', cap='#1f2026',
         brow='#232028', eye='#33221a', build='normal', sleeve='short'),
    dict(skin='#d99a6c', shade='#b97b52', hair='#231f28', style='tshirt', shirt='#d0a040',
         shirt2='#b0842c', pants='#454a5a', shoes='#2a2a30', headgear=None, brow='#231f28',
         eye='#3a241c', build='normal', sleeve='short'),
    dict(skin='#e6ad84', shade='#c98a62', hair='#2a2428', style='dress', shirt='#b55a7a',
         shirt2='#964460', skirt='#8a5a4a', shoes='#46342a', headgear='hijab', hijab='#c98a4a',
         hijab2='#a86c34', brow='#3a2a26', eye='#3f2820', build='female', sleeve='long'),
    dict(skin='#e0b088', shade='#c08c64', hair='#b9b3ad', style='dress', shirt='#4f8a8a',
         shirt2='#3c6c6c', skirt='#3f6a6a', shoes='#4a3a30', headgear='bun', glasses=True,
         brow='#7a726c', eye='#3a241c', build='female', sleeve='long', age=0.8),
    dict(skin='#d99a6c', shade='#b97b52', hair='#1f1c26', style='tshirt', shirt='#b84a3a',
         shirt2='#933628', pants='#3f5570', shoes='#2a2a30', headgear='cap', cap='#2c3e5a',
         brow='#1f1c26', eye='#3a241c', build='slim', sleeve='short'),
    dict(skin='#e6ad84', shade='#c98a62', hair='#2a2428', style='dress', shirt='#d9b56a',
         shirt2='#b89348', skirt='#8a6a3a', shoes='#5a3e2c', headgear='hijab', hijab='#3f7a5a',
         hijab2='#2e5c42', brow='#3a2a26', eye='#3f2820', build='female', sleeve='long'),
    dict(skin='#c98e63', shade='#a97049', hair='#2a2630', style='collared', shirt='#7a3f4a',
         shirt2='#5e2e38', pants='#3a3a42', shoes='#2a2a30', headgear='peci', cap='#22242a',
         mustache='#2a2630', brow='#2a2630', eye='#33221a', build='normal', sleeve='short', age=0.7),
    dict(skin='#d59a6d', shade='#b57a4f', hair='#231f28', style='collared', shirt='#4a6f9a',
         shirt2='#385478', pants='#3c3e48', shoes='#2a2a30', headgear=None, brow='#231f28',
         eye='#33221a', build='normal', sleeve='short'),
    dict(skin='#e0a87f', shade='#c2865c', hair='#2a2428', style='dress', shirt='#6a8a4f',
         shirt2='#52703c', skirt='#4e6238', shoes='#4a3628', headgear='hijab', hijab='#7a3540',
         hijab2='#5e262f', brow='#3a2a26', eye='#3f2820', build='female', sleeve='long'),
]


def blink_at(t, seed):
    cycle = (t + seed * 1.37) % 3.6
    if cycle < 0.16:
        return sin(pi * cycle / 0.16)
    cycle2 = (t + seed * 2.11) % 8.3
    if cycle2 < 0.14:
        return sin(pi * cycle2 / 0.14)
    return 0.0


EMO = {
    'neutral': dict(worry=0, sad=0, angry=0, wide=0, squint=0, brow=0, smile=0),
    'talk': dict(worry=0, sad=0, angry=0, wide=0, squint=0, brow=0, smile=0.15),
    'smile': dict(worry=0, sad=0, angry=0, wide=0, squint=0, brow=0, smile=0.85),
    'smirk': dict(worry=0, sad=0, angry=0, wide=0, squint=0, brow=0, smile=0.45),
    'worry': dict(worry=0.85, sad=0, angry=0, wide=0, squint=0, brow=6, smile=0),
    'sad': dict(worry=0.65, sad=1, angry=0, wide=0, squint=0, brow=5, smile=0, lid=0.22),
    'angry': dict(worry=0, sad=0, angry=0.9, wide=0, squint=0.32, brow=-5, smile=0),
    'shout': dict(worry=0, sad=0, angry=0.75, wide=0.55, squint=0.05, brow=-7, smile=0),
    'surprised': dict(worry=0.2, sad=0, angry=0, wide=1, squint=0, brow=8, smile=0),
    'firm': dict(worry=0, sad=0, angry=0.35, wide=0, squint=0.1, brow=-2, smile=0),
    'hurt': dict(worry=0.8, sad=0.3, angry=0, wide=0, squint=0.55, brow=5, smile=0),
    'panic': dict(worry=0.7, sad=0, angry=0, wide=0.9, squint=0, brow=7, smile=0),
    'plead': dict(worry=0.95, sad=0.4, angry=0, wide=0.15, squint=0.1, brow=7, smile=0),
    'tired': dict(worry=0.3, sad=0.2, angry=0, wide=0, squint=0.1, brow=2, smile=0, lid=0.25),
    'stern': dict(worry=0, sad=0, angry=0.45, wide=0, squint=0.18, brow=-4, smile=0),
}


def draw_eye(x, y, side, blink_amt, look, wide, squint, lid, female=False):
    open_y = 9.7 * (1 - 0.86 * max(blink_amt, lid)) + 1.9 * wide - 2.1 * squint
    open_x = 11.7 + 1.2 * wide - 0.9 * squint
    lash = '#33222a'
    if blink_amt > 0.82 or open_y < 2.2:
        line(lash, 3.4 if female else 2.8, (x - open_x, y + 1),
             (x - open_x * 0.35, y + 2.6, x + open_x * 0.35, y + 2.6, x + open_x * 1.02, y - 0.4))
        if female:
            line(lash, 2.0, (x + side * open_x * 0.72, y - 1.0), (x + side * (open_x + 4.2), y - 4.0))
        return
    # putih mata berbentuk almond
    shape('#fffaf0', (x - open_x, y + 0.6),
          (x - open_x * 0.58, y - open_y * 1.08, x + open_x * 0.58, y - open_y * 1.08, x + open_x, y + 0.2),
          (x + open_x * 0.6, y + open_y * 0.98, x - open_x * 0.6, y + open_y * 0.98, x - open_x, y + 0.6),
          edge='#4a3238', w=1.5)
    ix = x + look * 4.8
    iy = y + 0.5
    irx = min(open_x * 0.54, 6.2)
    iry = min(open_y * 0.82, 6.9)
    oval(ix, iy, irx, iry, grad(ix, iy - iry, ix, iy + iry, '#96643c', '#573424', '#2a1716'))
    oval(ix, iy + 0.4, irx * 0.47, iry * 0.5, '#141014')
    oval(ix - irx * 0.32, iy - iry * 0.36, irx * 0.27, iry * 0.27, '#fffdf2')
    oval(ix + irx * 0.3, iy + iry * 0.3, irx * 0.13, iry * 0.13, '#fff2d4cc')
    # kelopak atas tebal, bulu mata, lipatan, dan garis bawah tipis
    line(lash, 3.0 if female else 2.5, (x - open_x - 1, y - open_y * 0.34),
         (x - open_x * 0.5, y - open_y * 1.18, x + open_x * 0.5, y - open_y * 1.18, x + open_x + 1, y - open_y * 0.22))
    if female:
        line(lash, 1.7, (x + side * open_x * 0.66, y - open_y * 0.86),
             (x + side * (open_x + 4.4), y - open_y * 0.66 - 2.0))
    line('#c88e6ae0', 1.1, (x - open_x * 0.66, y - open_y - 3.2),
         (x - open_x * 0.14, y - open_y - 5.2, x + open_x * 0.46, y - open_y - 5.0))
    line('#a86a52aa', 1.0, (x - open_x * 0.42, y + open_y * 0.96), (x + open_x * 0.42, y + open_y * 0.96))


def draw_hair_back(cast, shy, gear):
    hair_c = cast.get('hair')
    if not hair_c or gear == 'hijab':
        return
    hi, lo = lighten(hair_c, 0.16), darken(hair_c, 0.3)
    if gear == 'bun':
        shape(grad(0, -72, 0, 16, lighten(hair_c, 0.22), hair_c),
              (-shy - 4, 2), (-shy - 2, -42, -shy * 0.62, -68, 2, -70),
              (shy * 0.68, -70, shy + 5, -44, shy + 4, -4),
              (shy - 6, -26, shy - 26, -40, 4, -44), (-shy * 0.56, -40, -shy + 8, -36, -shy - 4, 2),
              edge=INK, w=1.8)
        oval(-shy - 9, -30, 21, 22, grad(-shy - 20, -48, -shy, -10, lighten(hair_c, 0.18), hair_c),
             edge=INK, w=1.8)
        line(darken(hair_c, 0.25), 1.7, (-shy - 20, -38), (-shy - 8, -42, -shy - 2, -32, -shy - 6, -22))
        line(hi, 1.7, (-shy - 22, -24), (-shy - 16, -38, -shy - 8, -42, -shy - 4, -34))
    else:
        shape(grad(0, -70, 0, 34, hair_c, lo),
              (-shy - 3, 12), (-shy - 5, -34, -shy * 0.72, -64, -6, -67),
              (shy * 0.75, -67, shy + 4, -38, shy + 3, 10),
              (shy + 2, 24, shy - 8, 34, shy - 16, 36), (shy - 30, 22, shy - 38, -8, shy - 36, -26),
              (-shy + 34, -26, shy - 34, -26, shy - 34, -26),
              (-shy + 32, -24, -shy + 28, 20, -shy + 10, 36), (-shy - 2, 30),
              edge=INK, w=1.8)


def draw_hair_front(cast, shy, gear, t, seedv):
    hair_c = cast.get('hair')
    if not hair_c or gear == 'hijab':
        return
    hi, lo = lighten(hair_c, 0.24), darken(hair_c, 0.28)
    if gear == 'bun':
        shape(grad(0, -70, 0, -8, lighten(hair_c, 0.28), hair_c),
              (-shy - 2, -2), (-shy - 2, -40, -shy * 0.55, -70, 6, -72),
              (shy * 0.55, -72, shy + 6, -46, shy + 4, -8),
              (shy * 0.3, -34, 16, -52, -2, -56), (-shy * 0.45, -56, -shy + 6, -40, -shy - 2, -2),
              edge=INK, w=1.8)
        line(hi, 1.7, (-shy + 4, -44), (-shy * 0.3, -62, 8, -70, shy - 2, -56))
        line(lo, 1.5, (shy - 8, -38), (shy - 4, -22, shy + 2, -10, shy + 1, -2))
        line(hi, 1.5, (-shy + 12, -34), (-shy + 4, -18, -shy + 2, -8, -shy, -2))
        return
    if gear in ('cap', 'peci', 'security_cap', 'police_cap'):
        # potongan rambut samping & cambang di bawah topi
        for d in (-1, 1):
            shape(hair_c, (d * (shy - 2), -18), (d * (shy + 2), -24), (d * (shy + 4), 2),
                  (d * (shy - 2), 12), (d * (shy - 7), 2), edge=None)
        return
    # rambut pria pendek bergaya, belah samping dengan jambul lembut
    wav = 1.4 * sin(t * 0.9 + seedv)
    shape(grad(-shy * 0.5, -82, shy * 0.5, -28, hi, hair_c, lo),
          (-shy - 2, -24), (-shy - 6, -52, -shy * 0.56, -78, -4, -80),
          (shy * 0.4, -82, shy + 8, -64, shy + 4, -32),
          (shy * 0.62, -46, shy * 0.34, -38, 6, -40),
          (-8 + wav, -48, -shy * 0.6, -46, -shy - 2, -24),
          edge=INK, w=1.8)
    line(hi, 2.0, (-shy * 0.7, -58), (-shy * 0.28, -72, 12, -76, shy * 0.42, -64))
    line(lo, 1.6, (-2, -52), (12, -60, shy * 0.32, -62, shy * 0.52, -50))
    line(lo, 1.4, (18, -50), (42, -54, 58, -48, 66, -36))
    for d in (-1, 1):
        shape(hair_c, (d * (shy - 3), -22), (d * (shy + 3), -16), (d * (shy + 4), 4),
              (d * (shy - 2), 14), (d * (shy - 8), 4), edge=None)


def draw_head(cast, t, name, jaw=0.0, emo='neutral', look=0.0, turn=0.0, tilt=0.0, variant=''):
    E = EMO.get(emo, EMO['neutral'])
    blink_amt = blink_at(t, sum(ord(ch) for ch in name) * 0.13)
    wide, squint, lid = E['wide'], E['squint'], E.get('lid', 0.0)
    worry, sad, angry, smile = E['worry'], E['sad'], E['angry'], E['smile']
    brow_lift = E['brow']
    seedv = sum(ord(ch) for ch in name) * 0.11
    if jaw < 0.06 and emo in ('neutral', 'smile', 'firm', 'worry', 'sad', 'talk'):
        brow_lift += 1.6 * (0.5 + 0.5 * sin(t * 0.62 + seedv))
        look += 0.07 * sin(t * 0.47 + seedv * 1.7) if abs(look) < 0.45 else 0.0
    vis = SPEECH.get(name)
    shape_w, shape_r, shape_o = (vis[1], vis[2], vis[3]) if vis else (1.0, 0.0, 1.0)
    female = cast.get('build') == 'female' or name == 'beggar'
    sky_big = cast.get('build') == 'big'
    shy = 58 if sky_big else (46 if female else 51)
    if cast.get('age', 0) > 0.6:
        shy -= 1.5
    gear = 'none' if (name == 'doni' and variant == 'late') else cast.get('headgear')
    skin, shade = cast['skin'], cast['shade']
    brow_col = cast.get('brow', INK)
    face = grad(-36, -54, 38, 56, lighten(skin, 0.32), skin, darken(shade, 0.06))
    with at(0, 0, 1, tilt):
        # rambut belakang / kain penutup kepala belakang
        draw_hair_back(cast, shy, gear)
        if gear == 'hijab':
            hij, hij2 = cast['hijab'], cast['hijab2']
            shape(grad(0, -86, 18, 96, darken(hij2, 0.12), hij2, hij),
                  (-shy - 21, 96), (-shy - 26, 8, -shy - 22, -64, -6, -77),
                  (shy - 10, -81, shy + 19, -50, shy + 19, 8),
                  (shy + 23, 58, shy + 17, 88, shy + 9, 105), (0, 117, -shy - 11, 111, -shy - 21, 96),
                  edge=INK, w=1.8)
            shape(darken(hij2, 0.16), (-shy - 4, 70), (-shy + 2, 96), (0, 108), (shy - 4, 94), (shy, 68),
                  (shy * 0.45, 88, -shy * 0.45, 88, -shy - 4, 70), edge=None)
        # telinga dengan detail lengkung
        if gear != 'hijab':
            for d in (-1, 1):
                oval(d * (shy + 1), 9, 9.0, 13.0, grad(d * shy, -4, d * (shy + 8), 20, lighten(shade, 0.1), shade),
                     edge=INK, w=1.6)
                line(darken(shade, 0.22), 1.5, (d * (shy + 2), 2), (d * (shy + 6), 7, d * (shy + 6), 13, d * (shy + 2), 17))
        # leher dengan bayangan dagu
        shape(grad(0, 42, 0, 82, shade, darken(shade, 0.16)),
              (-15, 40), (15, 40), (19, 72), (0, 81), (-19, 72), edge=INK, w=1.6)
        shape(darken(shade, 0.22), (-14, 46), (14, 46), (12, 56), (-12, 56), edge=None)
        # bentuk wajah: dagu membulat lembut, pipi sedikit penuh
        chin = shy * (0.42 if female else 0.5)
        shape(face, (-shy, -4),
              (-shy * 0.99, -34, -shy * 0.62, -53, -shy * 0.18, -57),
              (shy * 0.22, -57, shy * 0.64, -53, shy * 0.99, -32),
              (shy, -4), (shy * 0.96, 20, shy * 0.84, 40, chin + 8, 52),
              (chin * 0.6, 63, -chin * 0.6, 63, -chin - 8, 52),
              (-shy * 0.84, 40, -shy * 0.96, 20, -shy, -4), edge=INK, w=1.65)
        # bayangan lembut sisi kanan & bawah bibir, kilau dahi
        oval(shy * 0.42, 8, shy * 0.52, 36, glow(shy * 0.42, 8, shy * 0.52, '#8a4a3a2e', '#8a4a3a00'))
        if not sky_big:
            oval(-shy * 0.34, -34, 17, 8, glow(-shy * 0.34, -34, 17, '#fff4dc55', '#fff4dc00'))
        for d in (-1, 1):
            if female or cast.get('age', 0) > 0.4:
                oval(d * 28, 25, 13, 7, glow(d * 28, 25, 14, '#ef786655', '#ef786600'))
        if cast.get('age', 0) > 0.5:
            line(shade, 1.5, (-30, 16), (-24, 19))
            line(shade, 1.5, (30, 16), (24, 19))
            line(shade, 1.5, (-22, 41), (-13, 44))
            line(shade, 1.5, (22, 41), (13, 44))
            line(darken(shade, 0.1), 1.3, (-21, -43), (0, -45), (21, -43))
        if gear in ('cap', 'peci', 'security_cap', 'police_cap') or cast.get('headgear') == 'hijab':
            oval(0, -43, shy * 0.82, 9, glow(0, -43, 10, '#3a221c30', '#3a221c00'))
        # rambut depan / poni sebelum mata
        draw_hair_front(cast, shy, gear, t, seedv)
        with at(turn * 14, 0):
            # mata
            for d in (-1, 1):
                draw_eye(d * 22, -6, d, blink_amt, look, wide, squint, lid, female=female)
            # alis menyerupai bulu mata berbentuk meruncing
            by = -29 - brow_lift * 0.55 + (4 if angry else 0)
            for d in (-1, 1):
                inner_y = by + (7 if angry else 0) - (6 if worry and not angry else 0) - (4 if sad and not worry else 0)
                outer_y = by + (2 if angry else 0) + (3 if worry and not angry else 0)
                mid_y = (inner_y + outer_y) / 2 - 1.5
                shape(brow_col, (d * 9, inner_y - 2.1), (d * 21, mid_y - 2.8),
                      (d * 35, outer_y - 0.5), (d * 35, outer_y + 1.3),
                      (d * 21, mid_y + 1.0), (d * 9, inner_y + 2.0),
                      edge=None)
            # hidung: batang lembut, ujung membulat, lubang tipis
            line(lighten(skin, 0.24), 1.8, (-2.5, 4), (-3.0, 12))
            shape(mix(shade, '#8a4a36', 0.22), (0, 17), (6, 18), (8, 22), (5, 26),
                  (-1, 27), (-6, 24), (-6, 21), (0, 20), edge=None)
            line('#8a4a36', 1.6, (-4, 25), (-1, 27, 2, 27, 4, 25))
            oval(1.5, 19.5, 2.4, 1.8, lighten(skin, 0.5))
            # kumis tebal bergaya
            if cast.get('mustache'):
                mcol = cast['mustache']
                for d in (-1, 1):
                    shape(mcol, (d * 2, 26), (d * 11, 22.5), (d * 21, 26), (d * 20, 29.5),
                          (d * 11, 29.5), (d * 2, 30.5), edge=darken(mcol, 0.25), w=1.1)
                    line(lighten(mcol, 0.25), 1.2, (d * 8, 25.5), (d * 14, 26.5))
            # mulut
            my = 36
            open_jaw = max(0.0, min(1.0, jaw))
            if open_jaw > 0.12:
                mw = (12.0 + 4.2 * wide + 1.8 * smile + (2.5 if emo == 'shout' else 0)) * shape_w
                if shape_r > 0.55:
                    mw *= 0.84
                mw = min(mw, 21.5)
                mh = (2.4 + (16 if emo != 'shout' else 19.5) * open_jaw) * shape_o * (1.0 + 0.16 * shape_r)
                mh = min(mh, 19.5)
                # bibir luar tipis
                shape('#b4584e', (-mw - 1.4, my),
                      (-mw * 0.72, my - mh * 0.44 - 1.2, mw * 0.72, my - mh * 0.44 - 1.2, mw + 1.4, my),
                      (mw * 0.66, my + mh * 0.64, 0, my + mh + 1.4, -mw * 0.66, my + mh * 0.64),
                      edge='#6f2a2c', w=1.4)
                shape('#4c1c24', (-mw, my),
                      (-mw * 0.72, my - mh * 0.38, mw * 0.72, my - mh * 0.38, mw, my),
                      (mw * 0.66, my + mh * 0.62, 0, my + mh, -mw * 0.66, my + mh * 0.62),
                      edge='#7d313a', w=1.2)
                if open_jaw > 0.2:
                    shape('#fff4e2', (-mw * 0.66, my - mh * 0.2), (-mw * 0.35, my - mh * 0.3),
                          (mw * 0.35, my - mh * 0.3), (mw * 0.66, my - mh * 0.2),
                          (mw * 0.52, my - mh * 0.02, -mw * 0.52, my - mh * 0.02, -mw * 0.66, my - mh * 0.2),
                          edge=None)
                if open_jaw > 0.3:
                    oval(0, my + mh * 0.6, mw * 0.42, mh * 0.26, '#d9655e')
                    oval(-mw * 0.18, my + mh * 0.52, mw * 0.16, mh * 0.1, '#ef8a80')
            else:
                corner = -smile * 5.8 - sad * 4 + worry * 2.5
                mid = my + (4.5 * smile) - (worry + sad) * 2.0
                # bibir bawah lembut
                shape(mix(skin, '#b9584f', 0.55 + 0.15 * smile),
                      (-12, my + corner + 1), (-5, mid + 2.6, 5, mid + 2.6, 12, my + corner + 1),
                      (6, mid + 6.8, -6, mid + 6.8, -12, my + corner + 1), edge=None)
                line('#6f2c34', 3.0, (-15, my + corner), (-6, mid, 6, mid, 15, my + corner))
                if smile > 0.45:
                    line('#a3474c', 1.7, (-8, my + corner + 2.4), (-2.5, mid + 3.0, 2.5, mid + 3.0, 8, my + corner + 2.4))
                    for d in (-1, 1):
                        line(shade, 1.5, (d * 17, my + corner - 3), (d * 19, my + corner - 7))
                if sad > 0.4 or worry > 0.4:
                    line(shade, 1.4, (-14, my - 3), (-17, my - 6))
                    line(shade, 1.4, (14, my - 3), (17, my - 6))
        # penutup kepala depan
        if gear == 'hijab':
            hij, hij2 = cast['hijab'], cast['hijab2']
            shape(grad(-shy * 0.5, -82, shy * 0.6, -18, lighten(hij, 0.14), hij, darken(hij2, 0.08)),
                  (-shy - 10, -8), (-shy - 2, -50, -30, -67, -4, -67),
                  (28, -69, shy - 2, -50, shy + 8, -8),
                  (shy - 10, -22, 32, -46, 2, -47), (-30, -46, -shy + 2, -48, -shy - 10, -8),
                  edge=INK, w=1.8)
            # lipatan kain di sekitar wajah & hiasan tepi
            line(hij2, 2.0, (-shy - 2, -14), (-shy + 20, -46), (-8, -58), (22, -52), (shy - 4, -16))
            line(darken(hij2, 0.2), 1.7, (-shy + 2, -4), (-shy + 18, -32), (-10, -44))
            line(darken(hij2, 0.2), 1.7, (shy - 4, -4), (shy - 18, -32), (14, -44))
            line(lighten(hij, 0.3), 1.6, (-shy + 8, -40), (-18, -58, 8, -62, 34, -52))
            for i in range(5):
                px = -shy + 4 + i * (shy * 2 - 8) / 4
                py = -8 - 22 * sin(pi * i / 4)
                oval(px * 0.82, py - 4, 2.3, 2.3, mix(hij, '#f0d08a', 0.55))
        elif gear == 'cap':
            c1, c2 = cast.get('cap', '#22242a'), darken(cast.get('cap', '#22242a'), 0.45)
            shape(grad(0, -86, 0, -34, lighten(c1, 0.16), c1, c2), (-shy - 5, -38),
                  (-shy - 6, -64, -shy * 0.5, -86, 4, -86), (shy * 0.65, -86, shy + 8, -64, shy + 6, -40),
                  (20, -36, -20, -36, -shy - 5, -38), edge=darken(c1, 0.42), w=2.2)
            # panel & jahitan
            line(c2, 1.6, (4, -84), (-6, -60, -14, -46, -20, -37))
            line(c2, 1.6, (4, -84), (18, -62, 26, -48, 28, -38))
            line(lighten(c1, 0.3), 1.8, (-shy + 4, -64), (-24, -78, 4, -82, 30, -74))
            oval(4, -86, 5.2, 4.2, grad(0, -90, 4, -82, lighten(c1, 0.25), c1), edge=c2, w=1.3)
            # brim melengkung dengan bayangan bawah
            shape(c2, (shy - 16, -44), (shy + 22, -46), (shy + 48, -38), (shy + 54, -30),
                  (shy + 46, -25), (shy + 16, -33), (shy - 8, -36), edge=darken(c1, 0.5), w=2.0)
            shape(c1, (shy - 10, -43), (shy + 24, -43), (shy + 44, -36), (shy + 26, -35), (shy, -39),
                  edge=None)
            line(lighten(c1, 0.32), 1.7, (shy + 4, -39), (shy + 24, -40), (shy + 40, -34))
            line(c2, 1.8, (-shy - 4, -40), (-16, -46, 22, -46, shy + 4, -40))
            for i in range(2):
                oval(-14 + i * 12, -50, 1.8, 1.8, c2)
        elif gear == 'peci':
            c1 = cast.get('cap', '#1f1f24')
            shape(grad(-shy, -86, shy, -46, lighten(c1, 0.24), c1, darken(c1, 0.25)),
                  (-shy + 5, -46), (-shy + 8, -78, -26, -87, 0, -87),
                  (26, -87, shy - 8, -78, shy - 5, -46),
                  (20, -42, -20, -42, -shy + 5, -46), edge='#121216', w=1.9)
            shape(darken(c1, 0.3), (-shy + 5, -50), (shy - 5, -50), (shy - 6, -44),
                  (20, -40, -20, -40, -shy + 6, -44), edge=None)
            line(lighten(c1, 0.34), 1.8, (-shy + 12, -74), (-20, -82, 18, -82, shy - 12, -74))
            for i in range(3):
                line(lighten(c1, 0.18), 1.3, (-shy + 12, -56 - i * 8), (0, -59 - i * 8), (shy - 12, -56 - i * 8))
        elif gear in ('security_cap', 'police_cap'):
            c1, c2 = cast.get('cap', '#2c374e'), darken(cast.get('cap', '#2c374e'), 0.5)
            shape(grad(0, -100, 0, -44, lighten(c1, 0.22), c1, c2), (-shy - 7, -44),
                  (-shy - 22, -62, -shy - 18, -92, -6, -94), (16, -98, shy + 6, -88, shy + 8, -62),
                  (shy + 4, -46, 0, -40, -shy - 7, -44), edge='#10141e', w=1.9)
            shape(grad(0, -72, 0, -48, lighten(c1, 0.14), c1), (-shy - 4, -54),
                  (shy + 6, -54), (shy + 4, -42), (-shy - 4, -42), edge='#10141e', w=1.8)
            shape('#12161f', (-shy + 4, -43), (shy - 2, -43), (shy + 28, -32), (shy + 20, -26),
                  (-shy + 12, -30), (-shy + 2, -34), edge='#0c0f16', w=1.8)
            line(lighten(c1, 0.3), 2.0, (-shy + 6, -42), (0, -40), (shy + 2, -41))
            oval(0, -66, 9.5, 10.5, grad(0, -76, 0, -56, '#f2cb66', '#c89632'), edge='#7a5c20', w=1.6)
            oval(0, -66, 4.6, 5.2, '#fff2b8')
            line(lighten(c1, 0.28), 1.7, (-shy + 8, -86), (-20, -94, 16, -95, shy - 6, -86))
        elif gear == 'bun':
            hair_c = cast.get('hair', '#8f8a87')
            # garis rambut rapi di dahi
            shape(grad(0, -70, 0, -44, lighten(hair_c, 0.2), hair_c),
                  (-shy + 2, -38), (-shy * 0.5, -68, 2, -70), (shy * 0.6, -68, shy - 2, -44, shy - 8, -30),
                  (shy - 18, -50, 16, -58, -2, -54), (-shy * 0.5, -56, -shy + 12, -44, -shy + 2, -38),
                  edge=None)
        # kacamata
        if cast.get('glasses'):
            for d in (-1, 1):
                C.new_path()
                C.arc(d * 22 + turn * 14, -6, 17.5, 0, tau)
                fill('#cfe6f03a')
                C.fill_preserve()
                fill('#3a3038')
                C.set_line_width(1.9)
                C.stroke()
                line('#6a6068', 1.2, (d * 22 + turn * 14 - 10, -16), (d * 22 + turn * 14 - 2, -20))
            line('#3a3038', 2.2, (turn * 14 - 5, -6), (turn * 14 + 5, -6))
            line('#3a3038', 1.8, (-39 + turn * 14, -9), (-shy, -14))
            line('#3a3038', 1.8, (39 + turn * 14, -9), (shy, -14))


def draw_torso(cast, name, g=1.0, variant=''):
    style = cast.get('style', 'tshirt')
    sw, hw = 53 * g, 39 * g
    top = -172
    shirt, shirt2 = cast['shirt'], cast['shirt2']
    body_edge = INK
    # siluet tubuh: bahu melandai, pinggang sedikit mengecil
    def torso_path():
        return ((-hw - 1, 16),
                (-hw - 2, 0, -sw + 8, top + 16, -sw, top + 6),
                (-sw + 5, top - 3, -30, top - 11, -21, top - 12),
                (0, top - 8, 21, top - 12, 30, top - 11),
                (sw - 5, top - 3, sw, top + 6, sw, top + 6),
                (sw - 8, top + 16, hw + 2, 0, hw + 1, 16))
    if style == 'dress':
        shape(grad(-sw, top, sw, 130, shirt2, shirt, shirt2), *torso_path()[:-1],
              (hw + 2, 30), (sw + 10, 80), (sw + 30, 122), (10, 132, -10, 132, -sw - 30, 122),
              (-sw - 10, 80), (-hw - 2, 30), edge=body_edge, w=1.85)
        # bayangan sisi & lipatan kain
        shape(darken(shirt2, 0.08) + '55', (sw * 0.35, top + 2), (sw - 2, top + 16), (hw + 2, 34),
              (sw + 12, 86), (sw + 20, 120), (sw * 0.55, 124), (sw * 0.4, 60), edge=None)
        for fx, fy, lenx in ((-sw * 0.45, 60, -14), (sw * 0.42, 78, 12), (-8, 96, -4)):
            line(darken(shirt2, 0.2) + '88', 1.8, (fx, fy), (fx + lenx * 0.4, fy + 24, fx + lenx, fy + 52))
        # garis pinggang / ikat pinggang kain
        shape(shirt2, (-hw - 3, 20), (hw + 3, 20), (hw + 5, 35), (4, 38, -4, 38, -hw - 5, 35),
              edge=body_edge, w=1.8)
        oval(0, 28, 8, 6, lighten(shirt, 0.3), edge=darken(shirt2, 0.25), w=1.3)
        if cast.get('pattern'):
            cols = ['#e8c07a99', '#f5d9a6aa', '#c96a5a99']
            for row_i, py in enumerate(range(int(top + 42), 116, 26)):
                half_w = sw * (0.45 + 0.55 * (py - top) / 155)
                n = 4 if row_i % 2 == 0 else 3
                for k in range(n):
                    px = (-half_w + (k + 0.5 + (0.0 if row_i % 2 == 0 else 0.25)) * 2 * half_w / n) * 0.82
                    colp = cols[(row_i + k) % 3]
                    for a in range(5):
                        ang = a * tau / 5 + row_i * 0.5
                        oval(px + cos(ang) * 5.2, py + sin(ang) * 5.2, 3.4, 3.4, colp)
                    oval(px, py, 2.6, 2.6, '#f7efd0cc')
        # kerah
        shape(lighten(shirt, 0.12), (-20, top - 8), (0, top + 14), (20, top - 8),
              (9, top - 2, -9, top - 2, -20, top - 8), edge=body_edge, w=1.8)
    elif style == 'kebaya':
        shape(grad(-sw, top, sw, 70, shirt2, shirt, shirt2), *torso_path()[:-1],
              (hw + 2, 30), (sw + 2, 62), (0, 68, -sw - 2, 62, -hw - 2, 30), edge=body_edge, w=1.85)
        # kain batik bawah
        shape(grad(0, 44, 0, 152, '#8a5a3a', '#6a4630'), (-sw + 2, 46), (sw - 2, 46),
              (sw + 10, 148), (0, 154, -sw - 10, 148, -sw + 2, 46), edge=body_edge, w=1.85)
        for i in range(8):
            x0 = -sw + 8 + i * 15
            line('#d9a46877', 1.8, (x0, 52), (x0 + 10, 82, x0 - 8, 112, x0 + 6, 146))
            line('#a8784888', 1.4, (x0 + 6, 52), (x0 - 6, 82, x0 + 10, 112, x0 - 4, 146))
        line('#e0b47a55', 1.5, (-sw + 4, 84), (sw - 4, 84))
        # bukaan kebaya & kancing bros
        line(body_edge, 2.4, (0, top - 4), (0, 48))
        for k in range(3):
            oval(0, -130 + k * 44, 3.6, 5.2, '#f0c478', edge='#8a6a30', w=1.0)
            oval(-1, -131 + k * 44, 1.2, 1.6, '#fff4c8')
        # kerah kebaya
        shape(lighten(shirt, 0.16), (-22, top - 8), (-4, top + 16), (4, top + 16), (22, top - 8),
              (10, top - 2, -10, top - 2, -22, top - 8), edge=body_edge, w=1.8)
        line(shirt2, 1.5, (-sw + 8, top + 24), (-sw + 14, 26))
        line(shirt2, 1.5, (sw - 8, top + 24), (sw - 14, 26))
    else:
        shape(grad(-sw, top, sw, 40, lighten(shirt, 0.06), shirt, shirt2),
              *torso_path()[:-1], (hw + 1, 16), (0, 21, -hw * 0.55, 19, -hw - 1, 16), edge=body_edge, w=1.85)
        # bayangan sisi kanan, lipatan, dan kilau bahu
        shape(darken(shirt2, 0.06) + '44', (sw * 0.36, top + 2), (sw - 2, top + 14), (hw + 1, 34),
              (hw * 0.6, 38), (sw * 0.5, 0), (sw * 0.42, top + 30), edge=None)
        line(darken(shirt2, 0.2) + '88', 1.7, (-sw + 9, top + 18), (-sw + 14, 4))
        line(darken(shirt2, 0.2) + '88', 1.7, (sw - 9, top + 18), (sw - 14, 4))
        line(lighten(shirt, 0.25) + '66', 2.0, (-sw * 0.55, top + 2), (-sw * 0.2, top - 4))
        # cahaya dada & lipatan kain lembut
        oval(-sw * 0.26, top + 56, 22, 50, glow(-sw * 0.26, top + 56, 50, '#fff6e428', '#fff6e400'))
        line(lighten(shirt, 0.2) + '55', 1.8, (-sw * 0.34, top + 30), (-sw * 0.26, top + 64, -sw * 0.18, top + 96))
        for fx, fy, lenx in ((-hw * 0.62, 6, -7), (hw * 0.56, 2, 8), (hw * 0.3, 10, 6)):
            line(darken(shirt2, 0.25) + '55', 1.5, (fx, fy), (fx + lenx * 0.4, fy - 8, fx + lenx, fy - 14))
        # bayangan tepi bawah hem
        shape(darken(shirt2, 0.16) + '3a', (-hw * 0.94, 4), (hw * 0.94, 4), (hw + 1, 16),
              (0, 21, -hw - 1, 16, -hw * 0.94, 4), edge=None)
        if style == 'tshirt':
            shape(shirt2, (-23, top - 5), (-11, top + 12), (11, top + 12), (23, top - 5),
                  (12, top + 18, -12, top + 18, -23, top - 5), edge=body_edge, w=1.7)
            line(lighten(shirt, 0.25) + '88', 1.5, (-sw + 8, top + 20), (-sw + 15, 24))
            line(lighten(shirt, 0.25) + '88', 1.5, (sw - 8, top + 20), (sw - 15, 24))
            line(darken(shirt2, 0.15) + '77', 1.5, (-hw + 4, 11), (hw - 4, 11))
            line(darken(shirt2, 0.2) + '88', 1.6, (-14, 6), (18, 10))
            if variant == 'late':
                oval(0, -118, 15.5, 15.5, '#f5efe0', edge='#c9c0ad', w=1.5)
                line('#5a9a5a', 2.2, (-8, -118), (-2, -112, 4, -112, 9, -122))
                line('#8aa8c0', 1.4, (-8, -124), (0, -128, 8, -124))
        elif style == 'collared':
            # kerah santai berlipat
            shape(lighten(shirt, 0.14), (-23, top - 7), (-4, top + 17), (-18, top + 25), (-32, top + 3),
                  edge=body_edge, w=1.7)
            shape(lighten(shirt, 0.08), (23, top - 7), (4, top + 17), (18, top + 25), (32, top + 3),
                  edge=body_edge, w=1.7)
            line(body_edge, 1.8, (0, top + 17), (0, 34))
            for k in range(4):
                oval(0, top + 42 + k * 31, 3.3, 3.7, grad(-2, top + 38 + k * 31, 2, top + 46 + k * 31, '#fff8e8', '#d9cfb4'),
                     edge='#8f8060', w=1.0)
            shape(shirt2, (sw - 36, -112), (sw - 4, -112), (sw - 4, -76), (sw - 36, -76),
                  edge=body_edge, w=1.6)
            line(lighten(shirt, 0.2) + '99', 1.5, (sw - 32, -108), (sw - 8, -108))
            line(darken(shirt2, 0.2) + '88', 1.7, (-20, 18), (18, 16))
        elif style == 'apron':
            ap_col = cast.get('apron', '#6b4a30')
            ap2 = darken(ap_col, 0.25)
            # tali leher & ikat pinggang
            line(ap2, 8, (-27, -112), (-35, -170))
            line(ap2, 8, (27, -112), (35, -170))
            shape(grad(-34, -112, 38, 72, lighten(ap_col, 0.1), ap_col, ap2),
                  (-31, -112), (31, -112), (40, 34), (36, 66), (-38, 66), (-40, 34),
                  edge=body_edge, w=2.3)
            # lipatan & kantong
            line(ap2 + '99', 1.8, (-26, -88), (-31, 10))
            line(lighten(ap_col, 0.28) + '88', 1.8, (22, -104), (27, -60))
            shape(darken(ap_col, 0.12), (-23, -16), (24, -16), (26, 32), (-25, 32), edge=body_edge, w=1.7)
            line('#f0e2c488', 1.4, (-21, -12), (22, -12))
            # label kecil di kantong
            box(-9, 2, 18, 13, '#f2e8d0', edge='#9a8868', lw=1.1)
            line('#8a7a5a', 1.2, (-5, 7), (5, 7))
            line('#8a7a5a', 1.2, (-4, 11), (4, 11))
            # ikat pinggang
            line(ap2, 7, (-39, 14), (39, 14))
            shape(ap2, (30, 8), (50, 6), (49, 20), (32, 22), edge=body_edge, w=1.4)
            line(ap2, 4, (12, 16), (4, 34), (14, 42))
            line(ap2, 4, (16, 16), (26, 34), (16, 44))
            line(darken(ap_col, 0.35) + '77', 1.6, (-30, 48), (30, 48))
        elif style == 'tank':
            shape(cast['shade'], (-sw + 10, top - 3), (-sw + 32, top + 8, -24, top + 22, -10, top + 25),
                  (-26, top - 13), edge=body_edge, w=2.0)
            shape(cast['shade'], (sw - 10, top - 3), (sw - 32, top + 8, 24, top + 22, 10, top + 25),
                  (26, top - 13), edge=body_edge, w=2.0)
            # rib perut & lipatan
            line(shirt2, 2.2, (-20, top + 68), (-14, -80))
            line(shirt2, 2.2, (20, top + 68), (14, -80))
            line(darken(shirt2, 0.15) + '99', 1.6, (-16, top + 44), (0, top + 48), (16, top + 44))
            line(lighten(shirt, 0.25) + '66', 2.0, (-sw * 0.55, top + 2), (-sw * 0.2, top - 4))
        elif style in ('uniform_joko', 'uniform_arif'):
            shape(lighten(shirt, 0.14), (-25, top - 7), (-6, top + 16), (-20, top + 26), (-35, top + 3),
                  edge=body_edge, w=1.7)
            shape(lighten(shirt, 0.08), (25, top - 7), (6, top + 16), (20, top + 26), (35, top + 3),
                  edge=body_edge, w=1.7)
            line(body_edge, 1.8, (0, top + 17), (0, 34))
            for k in range(3):
                oval(0, top + 48 + k * 37, 3.3, 3.8, grad(-2, top + 44 + k * 37, 2, top + 52 + k * 37, '#f5d470', '#c89a34'),
                     edge='#7a6024', w=1.0)
            # epaulet, badge, dan papan nama
            shape(shirt2, (-sw + 4, top + 4), (-sw + 34, top - 2), (-sw + 36, top + 10), (-sw + 8, top + 16),
                  edge=body_edge, w=1.5)
            shape(shirt2, (sw - 4, top + 4), (sw - 34, top - 2), (sw - 36, top + 10), (sw - 8, top + 16),
                  edge=body_edge, w=1.5)
            line(lighten(shirt, 0.3) + '88', 1.4, (-sw + 12, top + 6), (-sw + 28, top + 3))
            shape(grad(sw - 46, top + 40, sw - 16, top + 74, '#f0c65c', '#b88a2c'),
                  (sw - 44, top + 43), (sw - 22, top + 39), (sw - 16, top + 63), (sw - 32, top + 74),
                  (sw - 47, top + 64), edge='#7a6024', w=1.5)
            oval(sw - 32, top + 56, 4.4, 5.4, '#fff0b0')
            box(-hw - 8, 2, (hw + 8) * 2, 14, '#1f2028', edge=body_edge, lw=1.7)
            box(-9, 0, 18, 18, grad(-9, 0, 9, 18, '#e8c25c', '#b89034'), edge='#7a6024', lw=1.5)
            oval(-3, 5, 2.4, 2.4, '#fff0b0')
            if style == 'uniform_arif':
                shape('#1f2a3a', (-9, top + 13), (0, top + 25), (9, top + 13), (11, top + 63), (0, top + 77),
                      (-11, top + 63), edge=body_edge, w=1.5)
                for k in range(3):
                    line('#e0b84a', 2.0, (-5, top + 34 + k * 10), (0, top + 40 + k * 10), (5, top + 34 + k * 10))
            else:
                box(sw - 46, -32, 36, 24, '#e2dcc8', edge=shirt2, lw=1.5)
                box(sw - 42, -28, 28, 8, '#3a3e46')
                line('#8a8474', 1.3, (sw - 40, -14), (sw - 16, -14))
            line(darken(shirt2, 0.2) + '88', 1.7, (-hw + 6, 11), (hw - 6, 11))
    # drape hijab di bahu
    if cast.get('headgear') == 'hijab':
        hij, hij2 = cast['hijab'], cast['hijab2']
        shape(grad(-sw, top, sw, -40, lighten(hij, 0.08), hij, hij2),
              (-sw - 10, top + 24), (-sw + 6, top + 4, -26, top - 12, 0, top - 12),
              (26, top - 12, sw - 6, top + 4, sw + 10, top + 24),
              (sw - 6, top + 72, 24, top + 102, 0, top + 104),
              (-22, top + 102, -sw + 6, top + 72, -sw - 10, top + 24), edge=body_edge, w=2.3)
        # lipatan drape
        line(hij2, 2.0, (-sw + 10, top + 38), (-32, top + 64, -22, top + 84, -8, top + 98))
        line(hij2, 2.0, (sw - 10, top + 38), (32, top + 64, 22, top + 84, 8, top + 98))
        line(lighten(hij, 0.26) + '88', 1.8, (-sw + 20, top + 16), (-16, top + 36, 6, top + 46))
        line(darken(hij2, 0.2) + '88', 1.6, (20, top + 18), (36, top + 40, 44, top + 66))
        for i in range(5):
            oval(-sw + 18 + i * 22, top + 96 - 8 * sin(pi * i / 4), 2.2, 2.2,
                 mix(hij, '#f0d08a', 0.45))


def draw_arm(cast, side, sx, sy, mode, s=0.0, g=1.0, phase=0.0, back=False):
    sleeve = cast.get('sleeve', 'short')
    skin, shade = cast['skin'], cast['shade']
    shirt, shirt2 = cast['shirt'], cast['shirt2']
    if back:
        skin, shade = darken(skin, 0.10), darken(shade, 0.10)
        shirt, shirt2 = darken(shirt, 0.10), darken(shirt2, 0.10)
    # posisi relatif terhadap bahu; x positif = depan (arah hadap)
    if mode == 'swing':
        elbow = (16 + 22 * s, 66); wrist = (10 + 58 * s, 126 - 14 * abs(s))
    elif mode == 'run':
        elbow = (26 + 18 * s, 50); wrist = (42 + 56 * s, 82 - 28 * abs(s))
    elif mode == 'point':
        elbow = (34, 10); wrist = (91, -7)
    elif mode == 'up':
        elbow = (34, -40); wrist = (14, -112)
    elif mode == 'shield':
        elbow = (30, -24); wrist = (6, -74)
    elif mode == 'carry_sack':
        elbow = (40, -44); wrist = (16, -112)
    elif mode == 'bag':
        elbow = (18, 70); wrist = (12, 140)
    elif mode == 'give':
        elbow = (37, 14); wrist = (86, 5)
    elif mode == 'radio':
        elbow = (32, 4); wrist = (26, -50)
    elif mode == 'water':
        elbow = (44, 10); wrist = (108, 6)
    elif mode == 'work':
        wave = sin(phase * 2.2 + (0 if side > 0 else 1.7))
        elbow = (30 + 8 * wave, 56); wrist = (82 + 14 * wave, 102 + 10 * cos(phase * 2.2))
    elif mode == 'pick':
        elbow = (34, 46); wrist = (72, 104)
    elif mode == 'lap':
        elbow = (26, 74); wrist = (46, 144)
    elif mode == 'push':
        elbow = (35, 9); wrist = (82, 6)
    elif mode == 'hold':
        elbow = (30, 52); wrist = (70, 82)
    elif mode == 'relax':
        sway = 2.2 * sin(phase * 0.9 + (0.4 if side > 0 else 0))
        elbow = (17 + sway * 0.4, 64); wrist = (17 + sway, 126)
    elif mode == 'hip':
        elbow = (28, 22); wrist = (-4, 74)
    elif mode == 'fold':
        elbow = (22, 54); wrist = (-14, 86)
    else:  # down
        sway = 2.0 * sin(phase * 0.9 + (0.4 if side > 0 else 0))
        elbow = (14 + sway * 0.4, 68); wrist = (8 + sway, 136)
    ex, ey = sx + side * elbow[0], sy + elbow[1]
    wx, wy = sx + side * wrist[0], sy + wrist[1]
    upper_col = skin if sleeve == 'none' else shirt
    fore_col = shirt if sleeve == 'long' else skin
    edge = INK
    # pangkal lengan masuk ke dalam siluet tubuh agar tanpa sambungan bola
    sx0 = sx - side * 7 * g
    sy0 = sy + 8
    # lengan atas & bawah bertaper (bukan pipa)
    upper_grad = grad(sx0, sy0, ex, ey, lighten(upper_col, 0.10), upper_col, darken(upper_col, 0.12)) if sleeve in ('none', 'short') else upper_col
    fore_grad = fore_col if sleeve == 'long' else grad(ex, ey, wx, wy, lighten(fore_col, 0.10), fore_col, darken(fore_col, 0.14))
    limb(sx0, sy0, ex, ey, 27 * g, 21.5 * g, upper_grad, edge, 1.75)
    limb(ex, ey, wx, wy, 20.5 * g, 14.5 * g, fore_grad, edge, 1.75)
    # bayangan & kilau otot/lengan
    if sleeve == 'none' or sleeve == 'short':
        line(darken(shade, 0.16) + '88', 2.2, (ex - side * 5, ey + 4), (wx - side * 4, wy - 6))
    else:
        line(darken(shirt2, 0.18) + '88', 2.0, (ex - side * 4, ey + 6), (wx - side * 4, wy - 8))
        line(lighten(shirt, 0.28) + '66', 1.8, (sx0 + side * 6, sy0 + 12), (ex - side * 8, ey - 10))
    if sleeve == 'short':
        # lengan baju sampai tengah lengan atas dengan ujung manset
        ux, uy = sx0 + (ex - sx0) * 0.66, sy0 + (ey - sy0) * 0.66
        limb(sx0, sy0, ux, uy, 29.5 * g, 25.5 * g, shirt, edge, 1.75)
        limb(ux - side * 2, uy - 2, ux + side * 3, uy + 3, 26.5 * g, 26 * g,
             lighten(shirt, 0.08), None)
        line(shirt2, 2.2, (ux - side * 10, uy - 5), (ux + side * 4, uy + 9))
        line(lighten(shirt, 0.25) + '77', 1.6, (sx0 + side * 2, sy0 + 10), (sx0 + side * 14, sy0 + 24))
    elif sleeve == 'long':
        # manset lengan panjang menyatu, tanpa cincin berlebih
        bx, by = ex + (wx - ex) * 0.86, ey + (wy - ey) * 0.86
        limb(bx, by, wx, wy, 16 * g, 15 * g, shirt2, None)
        line(darken(shirt2, 0.28), 1.9, (bx - side * 8 * g, by), (bx + side * 8 * g, by + 1))
        line(lighten(shirt, 0.28) + '77', 1.6, (sx0 + side * 6, sy0 + 14), (bx - side * 2, by - 12))
        line(darken(shirt2, 0.2) + '88', 1.8, (ex - side * 3, ey + 10), (bx, by))
        if cast.get('style', '').startswith('uniform'):
            oval(wx, wy + 1, 2.2, 2.2, '#e0b84a', edge='#7a6024', w=0.8)
    # tutup garis sambungan bahu agar lengan menyatu dengan tubuh
    if sleeve == 'short':
        oval(sx0, sy0, 15.0 * g, 15.0 * g, shirt, None)
    elif sleeve == 'long':
        oval(sx0, sy0, 13.8 * g, 13.8 * g, shirt, None)
    else:
        oval(sx0, sy0, 13.8 * g, 13.8 * g, skin, None)
    # tangan: telapak montok, jempol, dan jari menyatu bergaya kartun
    ang = atan2(wy - ey, wx - ex)
    grip = mode in ('bag', 'basket', 'lap', 'hold', 'work', 'pick', 'water', 'radio', 'carry_sack', 'up', 'hip', 'fold')
    point = mode in ('point', 'give', 'push')
    with at(wx, wy, g, ang - pi / 2):
        # lokal: +y searah lengan
        palm = grad(-8, -2, 8, 26, lighten(skin, 0.24), skin, shade)
        if point:
            oval(0, 12.5, 10.8, 11.2, palm, edge, 1.8)
            limb(0, 16, 1, 34, 7.0, 5.6, skin, edge, 2.0)
            for off in (-5.4, 0.0, 5.4):
                line(darken(shade, 0.24) + 'cc', 1.4, (off, 19), (off + 0.6, 23))
            limb(-8.5, 7, -10, 16, 6.8, 5.6, skin, edge, 1.9)
            line(darken(shade, 0.22), 1.4, (6, 13), (8, 18))
            oval(1.2, 34, 2.2, 1.8, lighten(skin, 0.24))
        elif grip:
            shape(palm, (-10, 3), (-11.4, 12, -10.4, 21, -7, 25.5),
                  (-2, 29, 4, 29, 7.6, 25), (10.8, 20, 10.8, 10, 9.6, 3),
                  (4, 8.5, -4, 8.5, -10, 3), edge=edge, w=1.8)
            for yy in (16.5, 21.0, 25.0):
                line(darken(shade, 0.24) + 'cc', 1.5, (-6.6, yy), (0, yy + 2.0, 6.4, yy - 0.4))
            limb(-9.0, 6.5, -4.5, 17, 7.2, 5.8, skin, edge, 1.9)
            oval(-2, 13, 3.6, 1.6, lighten(skin, 0.22) + '99')
        else:
            shape(palm, (-9.8, 2), (-10.6, 10, -11.2, 18, -8.4, 25.5),
                  (-3.6, 30, 4.6, 30, 8.2, 25.2), (11.2, 18.6, 10.4, 10, 9.8, 2),
                  (4, 7.5, -4, 7.5, -9.8, 2), edge=edge, w=1.8)
            limb(-8.6, 7, -13, 15, 7.2, 5.8, skin, edge, 1.9)
            for off in (-4.8, -0.8, 3.2):
                line(darken(shade, 0.24) + 'cc', 1.5, (off, 20), (off + 0.4, 28))
            line(darken(shade, 0.2) + '88', 1.5, (-5, 12), (5.5, 12.4))
            oval(-2.2, 23.5, 3.8, 1.8, lighten(skin, 0.22) + '99')
        # tutup bekas sambungan pergelangan lengan
        oval(0, 2.2, 8.4, 5.4, skin, None)
    return (wx, wy)


def draw_prop(c, kind, wrist, cast, t, hearing=1):
    wx, wy = wrist
    if kind == 'bag':
        ox, oy = wx - 26, wy + 14
        line('#4a3020', 5, (wx - 4, wy), (ox + 14, oy - 12, ox + 34, oy - 12, wx + 6, wy))
        shape(grad(ox, oy, ox + 52, oy + 66, '#e0c48a', '#c09a5a'),
              (ox, oy), (ox + 52, oy), (ox + 58, oy + 66), (ox - 6, oy + 66), edge=INK, w=1.7)
        shape('#b8874a', (ox, oy), (ox + 52, oy), (ox + 54, oy + 14), (ox - 2, oy + 14))
        for i in range(3):
            oval(ox + 12 + i * 14, oy + 36 + i % 2 * 10, 4, 5, '#a88048')
    elif kind == 'basket':
        ox, oy = wx - 34, wy - 6
        shape(grad(ox, oy, ox + 68, oy + 44, '#d9a660', '#a8783a'), (ox, oy + 6), (ox + 68, oy + 6),
              (ox + 58, oy + 46), (ox + 10, oy + 46), edge=INK, w=1.7)
        line('#8a5a2a', 2.0, (ox + 2, oy + 18), (ox + 66, oy + 18))
        line('#8a5a2a', 2.0, (ox + 5, oy + 32), (ox + 63, oy + 32))
        for i in range(3):
            line('#8a5a2a', 2.0, (ox + 12 + i * 18, oy + 8), (ox + 16 + i * 18, oy + 44))
        line('#5a3a20', 4, (ox + 4, oy + 6), (ox + 14, oy - 16, ox + 54, oy - 16, ox + 64, oy + 6))
    elif kind == 'wallet':
        shape(grad(wx - 6, wy - 10, wx + 26, wy + 16, '#8a5a34', '#5e3a20'),
              (wx - 6, wy - 10), (wx + 26, wy - 10), (wx + 26, wy + 14), (wx - 6, wy + 14), edge=INK, w=1.7)
        line('#d9b478', 2.0, (wx - 2, wy - 4), (wx + 22, wy - 4))
        oval(wx + 16, wy + 4, 3.2, 3.2, '#e8c46a', edge='#8a6a24', w=1.2)
    elif kind == 'radio':
        shape('#2c3038', (wx - 12, wy - 14), (wx + 12, wy - 14), (wx + 10, wy + 20), (wx - 10, wy + 20), edge=INK, w=1.8)
        line('#1c1e24', 3.0, (wx + 8, wy - 14), (wx + 12, wy - 44))
        box(wx - 7, wy - 10, 14, 9, '#cdd6d0')
        for i in range(3):
            oval(wx - 4 + i * 4, wy + 4, 1.6, 1.6, '#e8b84a')
    elif kind == 'sack':
        ox, oy = wx - 130, wy - 34
        with at(ox + 60, oy + 20, 1, -0.12):
            shape(grad(-70, -26, 70, 26, '#f2e6c8', '#d9c8a0'),
                  (-74, -24), (46, -30, 84, -10, 78, 14), (72, 30, 10, 34, -74, 24), (-80, 0), edge=INK, w=1.8)
            shape('#e0cfaa', (-80, -2), (-104, -8), (-110, 6), (-86, 14), edge=INK, w=1.8)
            line('#8a7850', 2.0, (-78, -18), (-84, -8, -84, 8, -78, 18))
            text(14, 12, 'BERAS', 20, '#8a7448')
    elif kind == 'veg':
        with at(wx, wy, 1, 0.2):
            for i in range(5):
                shape(['#4f8a4a', '#3c7240', '#6aa85a'][i % 3], (-6 + i * 4, 0),
                      (-24 + i * 12, -34), (-8 + i * 12, -40), (2 + i * 4, -6), edge='#2c5530', w=1.4)
            line('#d9c070', 3.0, (-2, 2), (10, 8))
    elif kind == 'water':
        shape(grad(wx - 10, wy - 18, wx + 10, wy + 20, '#d8f0f4cc', '#9ac8d8cc'),
              (wx - 9, wy - 16), (wx + 6, wy - 16), (wx + 10, wy + 20), (wx - 13, wy + 20), edge='#4a7080', w=1.8)
        box(wx - 11, wy - 22, 20, 7, '#e8f4f8', edge='#4a7080', lw=1.4)
    elif kind == 'money':
        for i in range(2):
            with at(wx + i * 4, wy - 6 - i * 3, 1, -0.08 + i * 0.12):
                round_rect(-24, -11, 48, 22, 3, ['#b8a070', '#d8c890'][i], edge='#6a5a3a', lw=1.6)
                oval(-13, 0, 5, 5, '#8a7a5a')
    elif kind == 'bowl':
        oval(wx, wy, 26, 9, '#8a8070', edge=INK, w=1.8)
        oval(wx, wy - 2, 20, 6, '#5a5448')
        oval(wx - 4, wy - 3, 5, 2, '#d8b060')


def draw_person(name, t, x, y, s=1.0, facing=1, act='stand', emo='neutral', jaw=0.0, look=0.0,
                props=(), variant='', turn=0.0, arm_l=None, arm_r=None, phase=None, seed=0.0,
                girth=None, cast=None, talk=False):
    cast = cast or CAST.get(name) or EXTRA_CASTS[0]
    g = girth or cast.get('girth', 1.0)
    if isinstance(props, str):
        props = (props,)
    style = cast.get('style', 'tshirt')
    off = seed * 1.7 + sum(ord(ch) for ch in name) * 0.07
    if phase is None:
        phase = t * 7.2 + off
    emo = emo or 'neutral'
    if talk and emo in ('neutral',):
        emo = 'talk'
    bob = sin(t * 2.4 + off) * 1.6
    hip_y = -215.0
    lean = 0.0
    if act == 'walk':
        hip_y += -abs(sin(phase)) * 5 + 3
    elif act == 'run':
        hip_y += -abs(sin(phase)) * 12
        lean = -0.11
    elif act == 'sit':
        hip_y = -155 + bob * 0.2
    elif act == 'crouch':
        hip_y = -142 + bob * 0.2
    elif act == 'kneel':
        hip_y = -116 + bob * 0.2
    elif act == 'stumble':
        hip_y = -128
        lean = -0.55
    idle = 1.0 if act in ('stand', 'sit', 'work') else 0.0
    swayx = idle * 2.3 * sin(t * 0.72 + off)
    idle_lean = idle * 0.014 * sin(t * 0.53 + off * 1.1)
    # bayangan
    oval(x, y + 5, 66 * s * g * (1.2 if act == 'sit' else 1.0), 14 * s,
         glow(0, 0, 1, '#2a1a1450', '#2a1a1422', '#2a1a1400'))
    with at(x + swayx, y + (bob if act in ('stand', 'sit', 'work') else 0), s * facing, sy=s):
        with at(0, 0, 1, (lean + idle_lean) * (1 if facing else 1)):
            # lengan belakang
            sx = -46 * g
            shoulder_y = hip_y - 170
            fem_style = style in ('dress', 'kebaya') or cast.get('headgear') == 'hijab'
            left_mode = arm_l or ({'walk': 'swing', 'run': 'run', 'sit': 'lap', 'crouch': 'shield',
                                   'kneel': 'down', 'work': 'work', 'stumble': 'shield'}.get(act)
                                  or ('relax' if act == 'stand' else 'down'))
            s_l = (sin(phase + pi) if act == 'walk' else (sin(phase + pi) if act == 'run' else 0))
            lw = draw_arm(cast, -1, sx, shoulder_y, left_mode, s_l, g, phase, back=True)
            # kaki
            pant_col = cast['pants'] if style not in ('dress', 'kebaya') else cast['skirt']
            bare = style in ('dress', 'kebaya')
            shoe_kind = 'flat' if bare else ('dress' if style.startswith('uniform') else 'sneaker')
            if act == 'sit':
                for d in (-1, 1):
                    hx = d * 21 * g
                    kx = 74 + d * 6
                    ky = hip_y + 14
                    ax = 72 + d * 8
                    ay = -10
                    pc = cast['skirt'] if style == 'kebaya' else (cast.get('shirt2') if bare else pant_col)
                    draw_leg(hx, hip_y, kx, ky, ax, ay, 32, 25, pc, bare, cast['skin'], cast['shoes'], shoe_kind, g, back=(d < 0))
            elif act in ('crouch', 'kneel'):
                for d in (-1, 1):
                    hx = d * 21 * g
                    kx = 42 + d * 14
                    ky = -42 if act == 'crouch' else -22
                    ax = 62 + d * 12
                    ay = -8
                    draw_leg(hx, hip_y, kx, ky, ax, ay, 31, 24, pant_col, bare, cast['skin'], cast['shoes'], shoe_kind, g, back=(d < 0))
            else:
                if bare:
                    shape(darken(cast['skin'], 0.18), (-20 * g - 7, hip_y - 14), (20 * g + 7, hip_y - 14),
                          (20 * g + 5, hip_y + 12), (-20 * g - 5, hip_y + 12), edge=None)
                for d in (-1, 1):
                    stride, lift = 0.0, 0.0
                    if act == 'walk':
                        sw = sin(phase + (0 if d > 0 else pi))
                        stride, lift = sw * 34, max(0.0, cos(phase + (0 if d > 0 else pi))) * 18
                    elif act == 'run':
                        sw = sin(phase + (0 if d > 0 else pi))
                        stride, lift = sw * 54, max(0.0, cos(phase + (0 if d > 0 else pi))) * 40
                    elif act == 'stumble':
                        stride, lift = d * 12, 30 if d > 0 else 0
                    hx = d * 20 * g
                    ay = -10 - lift
                    if act in ('stand', 'work') and not stride and not lift:
                        # kontraposto: kaki depan menumpu, kaki belakang sedikit santai
                        st = sin(t * 0.46 + off) * 2.4
                        hx += st
                        if d > 0:
                            ax = hx + 8 * g
                            kx = (hx + ax) / 2 + 3 * g
                            ky = (hip_y + ay) / 2
                        else:
                            ax = hx - 9 * g
                            kx = hx + 6 * g
                            ky = (hip_y + ay) / 2 - 3 * g
                    else:
                        ax = hx + stride
                        kx = (hx + ax) / 2 + (14 if act in ('walk', 'run') else 2) + (stride * 0.22)
                        ky = (hip_y + ay) / 2 - (10 if act == 'walk' else (20 if act == 'run' else 0))
                    draw_leg(hx, hip_y, kx, ky, ax, ay, 32 if not bare else 25, 24 if not bare else 19,
                             pant_col, bare, cast['skin'], cast['shoes'], shoe_kind, g, back=(d < 0))
                if not bare:
                    phw = 39 * g * 0.9
                    shape(pant_col, (-phw, hip_y - 20), (phw, hip_y - 20), (phw + 1, hip_y + 30),
                          (0, hip_y + 36, -phw - 1, hip_y + 30, -phw, hip_y - 20), edge=INK, w=1.8)
                    line(darken(pant_col, 0.28) + 'cc', 1.8, (0, hip_y - 4), (0, hip_y + 30))
            # tubuh
            with at(0, hip_y, 1):
                draw_torso(cast, name, g, variant)
            # kepala
            head_tilt = keys(t, (0, 0.015 * sin(t * 1.1 + off))) + (-0.05 if act in ('run',) else 0)
            head_tilt += idle * 0.042 * sin(t * 0.55 + off * 1.3)
            turn_eff = turn + idle * 0.12 * sin(t * 0.37 + off * 0.9)
            look_eff = look + idle * 0.1 * sin(t * 0.49 + off * 1.2)
            jaw_eff = jaw
            if act == 'run' and jaw_eff < 0.12:
                # napas terengah saat berlari
                jaw_eff = 0.15 + 0.07 * sin(phase * 1.7)
            with at(turn_eff * 8, hip_y - 228 + (-3 if act == 'run' else 0), 0.62, head_tilt):
                draw_head(cast, t, name, jaw=jaw_eff, emo=emo, look=look_eff, turn=turn_eff, variant=variant)
            if act == 'run' or emo in ('panic', 'tired', 'hurt'):
                for k in range(2):
                    dx_s = 36 + k * 16
                    dy_s = -486 + k * 20 + ((t * 90 + k * 30) % 40)
                    oval(dx_s, dy_s, 4.0, 6.2, '#cfeaf4d8', edge='#7fb8c8', w=1.2)
            # lengan depan
            if arm_r:
                right_mode = arm_r
            elif act == 'stand':
                if props:
                    right_mode = 'down'
                elif fem_style:
                    right_mode = 'fold'
                elif style in ('tshirt', 'collared', 'tank', 'uniform_joko', 'uniform_arif'):
                    right_mode = 'hip'
                else:
                    right_mode = 'relax'
            else:
                right_mode = {'walk': 'swing', 'run': 'run', 'sit': 'lap', 'crouch': 'shield',
                              'kneel': 'down', 'work': 'work', 'stumble': 'shield'}.get(act, 'down')
            s_r = sin(phase) if act in ('walk', 'run') else 0
            rw = draw_arm(cast, 1, 46 * g, shoulder_y, right_mode, s_r, g, phase)
            # properti
            for kind in props:
                if kind == 'sack':
                    anchor = (rw[0] + 52, rw[1] + 6)
                    draw_prop(None, 'sack', anchor, cast, t)
                elif kind == 'bag':
                    draw_prop(None, 'bag', rw, cast, t)
                elif kind == 'basket':
                    draw_prop(None, 'basket', rw, cast, t)
                elif kind == 'wallet':
                    draw_prop(None, 'wallet', rw, cast, t)
                elif kind == 'radio':
                    draw_prop(None, 'radio', rw, cast, t)
                elif kind == 'veg':
                    draw_prop(None, 'veg', rw, cast, t)
                elif kind == 'water':
                    draw_prop(None, 'water', rw, cast, t)
                elif kind == 'money':
                    draw_prop(None, 'money', rw, cast, t)
                elif kind == 'bowl':
                    draw_prop(None, 'bowl', (rw[0] + 28, -8), cast, t)
            if 'basket' in props and arm_l == 'hold':
                draw_prop(None, 'basket', (lw[0] - 30, lw[1] - 4), cast, t)
            if 'money' in props and arm_l == 'give':
                draw_prop(None, 'money', (lw[0] - 10, lw[1] - 6), cast, t)


# ------------------------------------------------------------ latar -------
def morning_sky(t):
    box(-260, -220, 2440, 1020, grad(0, -160, 0, 760, '#f2a866', '#ffd39a', '#fff1d6'))
    oval(1480, 190, 420, 420, glow(1480, 190, 420, '#fff2c088', '#ffcf7a33', '#ffcf7a00'))
    oval(1480, 190, 74, 74, '#fff4cf')
    for i in range(4):
        cx = (i * 520 + t * (7 + i * 2)) % 2400 - 240
        cy = 120 + i * 52
        for k in range(3):
            oval(cx + k * 76, cy + (k % 2) * 14, 82 - k * 8, 26, '#fff8e8aa')


def houses_row(t, base_y=700, seed=3, scale=1.0):
    rng = random.Random(seed)
    x = -180
    while x < 2140:
        w = rng.randint(180, 290) * scale
        h = rng.randint(100, 170) * scale
        wall = rng.choice(['#d9b98a', '#c9a878', '#e0c49a', '#b99a78'])
        roof = rng.choice(['#a8523a', '#8a4636', '#b5613f', '#7a4a40'])
        box(x, base_y - h, w, h, grad(0, base_y - h, 0, base_y, wall, '#9a7a58'))
        # bayangan bawah atap & dasar dinding
        box(x, base_y - h, w, 14 * scale, '#5a3a2422')
        box(x, base_y - 16 * scale, w, 16 * scale, '#5a3a2422')
        shape(grad(x, base_y - h - 62 * scale, x, base_y - h, lighten(roof, 0.18), roof, darken(roof, 0.16)),
              (x - 18, base_y - h), (x + w * 0.5, base_y - h - 64 * scale), (x + w + 18, base_y - h),
              (x + w + 10, base_y - h + 6), (x + w * 0.5, base_y - h - 55 * scale), (x - 10, base_y - h + 6),
              edge='#5e2f24', w=2)
        for t_i in range(1, 4):
            y_t = base_y - h - 64 * scale + t_i * 15 * scale
            half = (w * 0.5 + 18) * t_i / 4.3
            line('#5e2f2433', 1.3, (x + w * 0.5 - half, y_t), (x + w * 0.5 + half, y_t))
        # jendela berbingkai dengan kaca & tirai
        for k in range(2):
            wx = x + w * (0.16 + k * 0.46)
            wy = base_y - h + 26 * scale
            ww, wh = w * 0.22, 34 * scale
            box(wx - 3, wy - 3, ww + 6, wh + 6, '#d8c49c', edge='#6a4a32', lw=1.4)
            box(wx, wy, ww, wh, grad(0, wy, 0, wy + wh, '#ffe6b4', '#9ab8c0'))
            line('#6a4a32', 1.6, (wx + ww / 2, wy), (wx + ww / 2, wy + wh))
            line('#6a4a32', 1.4, (wx, wy + wh * 0.5), (wx + ww, wy + wh * 0.5))
            shape('#b85a4233', (wx, wy), (wx + ww * 0.26, wy), (wx + ww * 0.14, wy + wh), (wx, wy + wh), edge=None)
        # pintu & kanopi kecil
        dw = w * 0.2
        dx = x + w * 0.68
        box(dx, base_y - 70 * scale, dw, 70 * scale, grad(0, base_y - 70 * scale, 0, base_y, '#6e4a32', '#4a2f20'),
            edge='#3e2816', lw=1.6)
        oval(dx + dw * 0.78, base_y - 36 * scale, 2.2 * scale, 2.2 * scale, '#e0b84a')
        shape('#8a5a3a', (dx - 8, base_y - 78 * scale), (dx + dw + 8, base_y - 78 * scale),
              (dx + dw + 14, base_y - 68 * scale), (dx - 14, base_y - 68 * scale), edge='#4a2f20', w=1.4)
        # pot kecil / semak di depan
        if rng.random() < 0.6:
            px0 = x + w * 0.34
            oval(px0, base_y - 12 * scale, 16 * scale, 12 * scale, '#4f7a52')
            box(px0 - 8 * scale, base_y - 8 * scale, 16 * scale, 12 * scale, '#a86a48', edge='#6a4028', lw=1.2)
        x += w + rng.randint(12, 46)
    for i in range(12):
        tx = 40 + i * 168 + (i % 3) * 24
        ty = 590 - (i % 4) * 14
        oval(tx, ty, 64, 56, '#3a5a4033')
        oval(tx - 4, ty - 4, 58, 50, ['#4d7a56', '#3f6a4e', '#5e8a5e'][i % 3])
        oval(tx + 16, ty - 20, 30, 24, '#6a9a6644')
        oval(tx - 22, ty + 8, 26, 20, '#2e4e3a44')
        box(tx - 7, ty + 10, 14, 100, grad(tx - 7, 0, tx + 7, 0, '#6a4a34', '#46301f'))


def produce_pile(x, y, kind, seed=1, w=150):
    rng = random.Random(seed)
    if kind == 'veg':
        for i in range(int(w / 14)):
            px = x - w * 0.42 + i * 14 + rng.uniform(-3, 3)
            shape(['#4f8a4a', '#3f7a44', '#6aa85a', '#548f50'][i % 4],
                  (px - 12, y), (px - 4, y - 34 - rng.uniform(0, 16)), (px + 10, y - 12), edge='#2c5530', w=1.4)
            line('#7ab86a', 1.8, (px, y - 2), (px + 2, y - 28))
    elif kind == 'chili':
        for i in range(int(w / 8)):
            px = x - w * 0.45 + i * 8 + rng.uniform(-2, 2)
            py = y - rng.uniform(4, 26)
            oval(px, py, 7, 4, ['#c93a2a', '#e04a34', '#a82a20'][i % 3], edge='#7a1c16', w=1.0)
    elif kind == 'fruit':
        for row in range(4):
            count = int(w / 26) - row
            for i in range(max(0, count)):
                px = x - (count - 1) * 13 + i * 26
                py = y - 12 - row * 20
                oval(px, py, 15, 14, grad(px - 6, py - 8, px + 8, py + 8, '#ffc04a', '#f08a2a'), edge='#a85a1a', w=1.8)
                oval(px - 4, py - 5, 3.4, 3.0, '#fff2c0')
                line('#5a7a3a', 2.2, (px, py - 13), (px + 3, py - 19))
    elif kind == 'fish':
        box(x - w / 2, y - 22, w, 26, '#d8e8ee', edge='#9ab0b8', lw=1.6)
        for i in range(int(w / 30)):
            px = x - w * 0.42 + i * 30
            with at(px, y - 28, 1, -0.1 + (i % 3) * 0.1):
                shape(grad(-16, -10, 16, 10, '#b8c8d0', '#6f8998'),
                      (-18, 0), (-4, -10, 12, -8, 22, 0), (12, 8, -4, 10, -18, 0), edge='#4a606c', w=1.5)
                shape('#5f7a88', (18, 0), (28, -8), (28, 8), edge='#4a606c', w=1.2)
                oval(-8, -2, 2.2, 2.2, '#1f2a30')
    elif kind == 'spice':
        for i, col in enumerate(['#b83a28', '#8a5a34', '#d9a03a', '#e8dcc0']):
            sx = x - w / 2 + 14 + i * (w / 4)
            shape(grad(0, y - 40, 0, y, col, '#ffffff30'), (sx, y - 38), (sx + w / 4 - 8, y - 38),
                  (sx + w / 4 - 4, y), (sx + 4, y), edge='#5a4028', w=1.6)
            oval(sx + w / 8 - 2, y - 38, w / 8 - 2, 8, col, edge='#5a4028', w=1.4)
            for k in range(8):
                oval(sx + rng.uniform(8, w / 4 - 10), y - 38 - rng.uniform(0, 8), 3, 2.4,
                     ['#7a1c16', '#5a3a1c', '#a85a1c', '#fff8e8'][i])
    elif kind == 'sacks':
        for i in range(2):
            sx = x - w / 2 + 12 + i * (w / 2)
            shape(grad(0, y - 70, 0, y, '#efe2c4', '#cdbb96'), (sx, y - 76),
                  (sx + w / 2 - 24, y - 78), (sx + w / 2 - 14, y), (sx + 8, y), edge='#7a6a4a', w=1.8)
            line('#8a7a56', 2.0, (sx + 12, y - 66), (sx + 22, y - 60, sx + 30, y - 62, sx + w / 2 - 36, y - 66))
    elif kind == 'greens':
        for i in range(5):
            gx = x - w * 0.36 + i * (w * 0.18)
            shape('#f0e6cc', (gx - 12, y), (gx - 10, y - 34), (gx + 10, y - 34), (gx + 12, y), edge='#b8a880', w=1.4)
            for k in range(4):
                shape(['#3f7a44', '#4f8a4a', '#6aa85a'][k % 3], (gx - 8 + k * 5, y - 34),
                      (gx - 18 + k * 10, y - 68), (gx - 6 + k * 10, y - 72), edge='#2c5530', w=1.3)


def stall_table(x, base_y, w, kind='veg', awning='#c94f3a', canopy=True, cloth='#8a5a3a'):
    top = base_y - 170
    if canopy:
        for px in (x - w / 2 + 8, x + w / 2 - 8):
            box(px - 7, base_y - 600, 14, 450, grad(px - 7, 0, px + 7, 0, '#6a4a34', '#44301f'))
        with at(x, base_y - 560, 1, -0.025):
            shape(awning, (-w / 2 - 40, 0), (0, -54), (w / 2 + 40, 0), (w / 2 + 24, 26), (-w / 2 - 24, 26), edge='#5a2a20', w=2.2)
            for i in range(7):
                sx = -w / 2 - 30 + i * (w + 60) / 7
                line('#ffffff28', 3, (sx, 4), (sx + (w + 60) / 7 * 0.5, 20))
            for i in range(9):
                sx = -w / 2 - 24 + i * (w + 48) / 8
                oval(sx, 28, (w + 48) / 16, 14, awning, edge='#5a2a20', w=1.6)
    box(x - w / 2, top + 14, w, base_y - top - 54, grad(0, top, 0, base_y, cloth, '#54341f'))
    for i in range(6):
        lx = x - w / 2 + 12 + i * (w - 24) / 5
        box(lx - 4, top + 14, 8, base_y - top - 54, '#442a18')
    box(x - w / 2 - 8, top, w + 16, 18, grad(0, top, 0, top + 18, '#c9a470', '#8a6840'), edge=INK, lw=2.0)
    for i in range(4):
        if kind in ('vegetable', 'veg', 'greens'):
            produce_pile(x - w * 0.36 + i * w * 0.24, top, 'veg' if i % 2 == 0 else 'greens', seed=i + int(x), w=w * 0.2)
        elif kind == 'fruit':
            produce_pile(x - w * 0.3 + i * w * 0.2, top - 6, 'fruit', seed=i + int(x), w=w * 0.18)
        elif kind == 'fish':
            produce_pile(x, top - 2, 'fish', w=w * 0.72)
        elif kind == 'spice':
            produce_pile(x - w * 0.32 + i * w * 0.2, top, ['spice', 'chili', 'spice', 'sacks'][i], seed=i, w=w * 0.2)
        else:
            produce_pile(x - w * 0.3 + i * w * 0.2, top, 'veg', seed=i, w=w * 0.18)
    # lampu gantung di sisi kanan lapak agar tidak menutupi wajah penjual
    lx = x + w * 0.34
    line('#2a2028', 3, (lx, base_y - 545), (lx, base_y - 505))
    shape(grad(lx - 24, base_y - 505, lx + 24, base_y - 473, '#e8b04a', '#8a5a28'),
          (lx - 26, base_y - 505), (lx + 26, base_y - 505), (lx + 14, base_y - 473), (lx - 14, base_y - 473),
          edge=INK, w=1.8)
    oval(lx, base_y - 473, 14, 6, '#fff2b8')


def bg_crowd(t, seed=1, y=780, scale=0.52, count=7, x0=60, x1=1860, walk=True):
    rng = random.Random(seed)
    for i in range(count):
        cast = EXTRA_CASTS[(i + seed) % len(EXTRA_CASTS)]
        speed = rng.uniform(18, 46) * (1 if i % 2 == 0 else -1)
        start = x0 + ((i * 276 + rng.uniform(0, 120) + seed * 53) % (x1 - x0))
        px = ((start + t * speed) % (x1 - x0 + 220)) + x0 - 110
        facing = 1 if speed > 0 else -1
        carry = (i + seed) % 4 == 0
        draw_person(f'crowd{seed}_{i}', t, px, y + (i % 3) * 14,
                    s=scale * rng.uniform(0.9, 1.1), facing=facing,
                    act='walk' if walk else 'stand', cast=cast, phase=t * 6.4 + i * 1.3,
                    seed=i + seed, look=rng.uniform(-0.25, 0.25), turn=rng.uniform(-0.12, 0.12),
                    props=('bag',) if carry else (), arm_r='bag' if carry else None)

def draw_chicken(x, y, t, seed=0, s=1.0, facing=1):
    peck = max(0.0, sin(t * 2.2 + seed)) ** 3
    with at(x, y, s * facing, sy=s):
        shape('#f2ede2', (-18, -22), (0, -34, 16, -28, 22, -22), (10, 2, -10, 4, -18, -10), edge='#8a8070', w=1.6)
        shape('#b8784a', (-16, -26), (-24, -38), (-10, -32), edge='#6a4a2a', w=1.2)
        with at(16, -30 + peck * 16, 1, 0.4 + peck * 0.5):
            oval(0, 0, 9, 8, '#f7f2e8', edge='#8a8070', w=1.4)
            shape('#e0a03a', (7, -2), (15, 0), (7, 3), edge='#8a6020', w=1.0)
            oval(3, -3, 1.7, 1.7, '#2a2420')
            shape('#c93a2a', (1, -8), (4, -14, 7, -8, 1, -8))
        line('#b8784a', 2.4, (-6, -6), (-8, 2), (-14, 4))
        line('#b8784a', 2.4, (6, -6), (8, 2), (2, 4))


def draw_motorbike(x, y, s=1.0, facing=1, rider=True, col='#b83a2e'):
    with at(x, y, s * facing, sy=s):
        for wx in (-52, 56):
            oval(wx, -22, 24, 24, '#2a2a30', edge='#14141a', w=3)
            oval(wx, -22, 11, 11, '#8a8a90')
        shape(grad(-50, -70, 60, -20, col, '#7a241c'), (-56, -26), (-32, -66), (16, -74), (48, -58), (66, -34),
              (40, -26), (10, -34), (-20, -30), edge=INK, w=1.8)
        shape('#2a242c', (-28, -78), (22, -86), (34, -78), (-18, -70), edge=INK, w=1.8)
        line('#3a3a42', 5, (42, -62), (56, -96))
        line('#3a3a42', 4, (56, -96), (40, -104))
        oval(60, -92, 6, 5, '#e8d48a', edge=INK, w=1.2)
        if rider:
            draw_person('rider_m', 0, -4, -108, s=0.4, facing=1, act='sit', cast=EXTRA_CASTS[5], arm_r='point')


def draw_becak(x, y, s=1.0, facing=1):
    with at(x, y, s * facing, sy=s):
        # roda & gerobak penumpang
        for wx in (-120, 60, 150):
            oval(wx, -26, 26, 26, '#2a2a30', edge='#14141a', w=3)
            oval(wx, -26, 12, 12, '#8a8a90')
        shape(grad(-110, -110, 60, -20, '#3f6f9a', '#27465f'), (-120, -80), (-96, -112), (20, -112), (54, -80), (54, -34), (-120, -34), edge=INK, w=1.8)
        shape('#e8e0c8', (-104, -100), (0, -100), (10, -66), (-112, -66), edge=INK, w=1.8)
        shape('#c94f3a', (-126, -118), (28, -126), (66, -112), (24, -102), (-120, -100), edge=INK, w=1.7)
        # pengendara di belakang
        with at(118, -48, 1):
            draw_person('rider_b', 0, 0, 0, s=0.44, facing=-1, act='sit', cast=EXTRA_CASTS[1], arm_r='point')
        line('#3a3038', 6, (66, -40), (138, -84))
        oval(150, -30, 14, 14, '#3a3a42', edge=INK, w=2)


def draw_cart(x, y, s=1.0, facing=1, goods=True):
    with at(x, y, s * facing, sy=s):
        oval(-70, -50, 36, 36, '#3a3a42', edge=INK, w=3)
        oval(-70, -50, 18, 18, '#8a8a90')
        shape(grad(-140, -130, 120, 0, '#a87848', '#6a4528'), (-150, -120), (110, -120), (120, -60), (-130, -60), edge=INK, w=1.8)
        for i in range(4):
            line('#5a3a20', 2.2, (-140 + i * 66, -116), (-132 + i * 66, -64))
        if goods:
            produce_pile(-100, -120, 'veg', 2, 70)
            produce_pile(-14, -120, 'fruit', 3, 70)
            produce_pile(66, -120, 'veg', 5, 60)
        line('#3a3038', 6, (108, -100), (160, -170))
        line('#3a3038', 6, (108, -70), (164, -80))
        with at(150, 0, 1):
            draw_person('pedagang', 0, 0, 0, s=0.92, facing=1, act='walk', arm_r='push')


def set_gate(t, crowd=True, warung=True):
    morning_sky(t)
    houses_row(t, 720, 5)
    # tanah lapang pasar
    box(-260, 700, 2440, 620, grad(0, 700, 0, 1080, '#d9b488', '#b88e62', '#8f6a48'))
    for i in range(9):
        line('#a17c58', 2.2, (960 + (i - 4) * 90, 700), (960 + (i - 4) * 330, 1100))
    for y in (760, 830, 930, 1040):
        line('#a17c5888', 2.0, (-200, y), (2120, y))
    # gapura pasar
    for px in (840, 1330):
        box(px - 22, 300, 44, 470, grad(px - 22, 0, px + 22, 0, '#b5452f', '#7a2c1e'))
        box(px - 34, 290, 68, 22, '#8a3324', edge=INK, lw=2)
        box(px - 28, 750, 56, 26, '#7a6a5a', edge=INK, lw=2)
    shape(grad(0, 240, 0, 340, '#c94f3a', '#8e3324'), (790, 280), (960, 220), (1380, 270), (1390, 350),
          (960, 300), (780, 360), edge=INK, w=2.6)
    shape('#f7e9c8', (900, 268), (1240, 276), (1236, 328), (900, 322), edge='#6a3a24', w=2.2)
    text(1070, 310, 'PASAR TRADISIONAL', 31, '#7a2c1e')
    for i in range(7):
        oval(810 + i * 88, 376 + sin(i) * 8, 12, 16, ['#e0b04a', '#c94f3a', '#4f8a5a'][i % 3])
    # warung makan kiri
    if warung:
        stall_table(330, 900, 430, 'greens', awning='#4f7a8a', cloth='#7a5a3a')
        for sx in (250, 330, 410):
            for k in range(3):
                oval(sx + sin(t * 1.3 + k + sx) * 12, 610 - ((t * 26 + k * 26 + sx) % 90), 16 + k * 3, 12 + k * 3, '#fff8e844')
    # lapak kanan
    stall_table(1650, 900, 380, 'fruit', awning='#c98a3a', cloth='#6a4a3a')
    # becak & motor parkir
    draw_becak(1560, 990, 0.95, facing=-1)
    draw_motorbike(1280, 990, 0.95, facing=-1, rider=False, col='#3f6f9a')
    draw_motorbike(1410, 1000, 0.9, facing=-1, rider=False, col='#b83a2e')
    if crowd:
        bg_crowd(t, 2, y=780, scale=0.54, count=8)
    draw_chicken(1130, 1010, t, 1, 1.15, facing=-1)
    draw_chicken(1040, 1020, t, 2.4, 1.0, facing=1)
    draw_chicken(1750, 1025, t, 3.1, 1.05, facing=-1)
    for i in range(10):
        px = (i * 233 + 20 * sin(t * 0.4 + i)) % 2020 - 40
        py = (i * 127 - 12 * t) % 700
        oval(px, py, 2.2, 2.2, '#fff4c866')


def corridor_wall(left_cols=('#c94f3a', '#3f6f9a', '#c98a3a'), stalls=('veg', 'fruit', 'veg')):
    # atap terpal dan dinding lorong
    shape('#c94f3a', (-220, -80), (720, 60), (640, 218), (-220, 260), edge='#5a2a20', w=2.6)
    shape('#3f6f9a', (2140, -80), (1200, 60), (1280, 218), (2140, 260), edge='#1e364e', w=2.6)
    shape('#c98a3a', (-220, 250), (640, 218), (700, 250), (-220, 300))
    shape('#c98a3a', (2140, 250), (1280, 218), (1220, 250), (2140, 300))
    for i in range(8):
        line('#5a2a2066', 2.2, (-200 + i * 110, 20 + i * 2), (-200 + i * 110, 250))
        line('#1e364e66', 2.2, (2120 - i * 110, 20 + i * 2), (2120 - i * 110, 250))
    # langit & kejauhan di tengah
    box(560, 180, 800, 520, grad(0, 180, 0, 660, '#ffe6b8', '#f2c690'))
    # siluet pohon jauh
    for i in range(4):
        gx = 600 + i * 195
        oval(gx, 400, 46, 40, '#7a9a6a55')
        box(gx - 5, 400, 10, 90, '#7a6a4a55')
    # deretan rumah toko kecil di kejauhan dengan jendela, pintu, tenda
    for i in range(5):
        hx = 630 + i * 150
        hy = 400 + (i % 2) * 14
        hw_, hh = 122, 250
        wall = ['#d9b98a', '#c9a878', '#e0c49a', '#cfae84', '#d4b48c'][i % 5]
        box(hx, hy, hw_, hh, grad(0, hy, 0, hy + hh, wall, '#9a7a58'))
        shape(grad(0, hy - 40, 0, hy + 4, ['#b5613f', '#8a4636'][i % 2], '#6e3326'),
              (hx - 10, hy), (hx + hw_ / 2, hy - 42), (hx + hw_ + 10, hy),
              (hx + hw_ + 5, hy + 5), (hx + hw_ / 2, hy - 34), (hx - 5, hy + 5),
              edge='#5e2f24', w=1.8)
        # jendela atas
        for k in range(2):
            wx0 = hx + 16 + k * 54
            box(wx0, hy + 36, 34, 42, '#6a5440', edge='#4a3424', lw=1.3)
            box(wx0 + 4, hy + 40, 26, 34, grad(0, hy + 40, 0, hy + 74, '#ffe8b8', '#9ab8c0'))
            line('#4a3424', 1.4, (wx0 + 17, hy + 40), (wx0 + 17, hy + 74))
        # tenda warung
        shape(['#c94f3a', '#4f8a5a', '#c98a3a', '#3f6f9a', '#a85a8a'][i % 5],
              (hx + 6, hy + 104), (hx + hw_ - 6, hy + 104), (hx + hw_ + 4, hy + 130), (hx - 4, hy + 130),
              edge='#5a2a20', w=1.6)
        for s_i in range(4):
            sx0 = hx + 12 + s_i * 30
            line('#ffffff33', 3, (sx0, hy + 108), (sx0 - 2, hy + 128))
        # pintu gelap + etalase
        box(hx + 18, hy + 136, 42, 94, grad(0, hy + 136, 0, hy + 230, '#5a3e2a', '#3c281a'), edge='#3e2816', lw=1.4)
        box(hx + 68, hy + 142, 38, 56, '#8a6a4a', edge='#4a3424', lw=1.3)
        for k in range(2):
            oval(hx + 72 + k * 16, hy + 170, 5, 6, ['#e0b04a', '#c94f3a'][k], edge='#6a4a24', w=0.9)
        # pot & bayangan alas
        box(hx, hy + hh - 10, hw_, 10, '#5a3a2433')
        oval(hx + 106, hy + hh - 10, 12, 10, '#4f7a52')
        box(hx + 98, hy + hh - 8, 16, 10, '#a86a48', edge='#6a4028', lw=1.0)


def set_corridor(t, crowd=True, left_kind='veg', right_kind='fruit', extras=7):
    # dasar langit pagi + atap rumah kampung agar tidak ada bidang kosong
    box(-320, -320, 2600, 1720, grad(0, -240, 0, 720, '#f2a866', '#ffd39a', '#fff1d6'))
    oval(1480, 190, 420, 420, glow(1480, 190, 420, '#fff2c088', '#ffcf7a33', '#ffcf7a00'))
    houses_row(t, 640, 6, 0.92)
    corridor_wall()
    # lantai lorong
    shape(grad(0, 640, 0, 1080, '#d9b488', '#c09a6e', '#96704c'), (-220, 650), (2140, 650), (2180, 1120), (-260, 1120))
    for i in range(11):
        line('#a17c5888', 2.2, (960 + (i - 5) * 95, 650), (960 + (i - 5) * 380, 1110))
    for y in (700, 756, 826, 918, 1040):
        line('#a17c5877', 2.0, (-220, y), (2140, y))
    # lapak depan kiri-kanan (bingkai lorong)
    for sx, kind, aw in ((-30, left_kind, '#4f8a5a'), (1950, right_kind, '#c94f3a')):
        with at(sx, 1004, 1.06):
            box(-170, -170, 340, 170, grad(0, -170, 0, 0, '#8a5a3a', '#5e3c24'), edge=INK, lw=2.2)
            box(-186, -184, 372, 20, grad(0, -184, 0, -164, '#c9a470', '#8a6840'), edge=INK, lw=2.0)
            produce_pile(-90, -184, 'veg' if kind == 'veg' else 'fruit', 6, 150)
            produce_pile(80, -184, 'veg' if kind == 'veg' else 'fruit', 8, 150)
            shape(aw, (-200, -470), (0, -530), (200, -470), (188, -440), (-188, -440), edge='#5a2a20', w=2.4)
            for px in (-186, 186):
                box(px - 8, -460, 16, 300, '#5e4028')
    # lapak kiri kanan berjajar (perspektif)
    for depth, (sc, yy, xx_l, xx_r) in enumerate(((0.62, 766, 250, 1670), (0.86, 850, 150, 1770))):
        kind_l = left_kind if depth == 0 else ('veg' if left_kind == 'veg' else right_kind)
        kind_r = right_kind if depth == 0 else ('fruit' if right_kind == 'fruit' else left_kind)
        with at(xx_l, yy - 150 * sc, sc):
            box(-170, -20, 340, 170, grad(0, 0, 0, 160, '#8a5a3a', '#5e3c24'), edge=INK, lw=2)
            box(-186, -34, 372, 22, grad(0, -34, 0, -12, '#c9a470', '#8a6840'), edge=INK, lw=2)
            produce_pile(-90, -34, 'veg' if kind_l == 'veg' else 'fruit', 1 + depth, 150)
            produce_pile(80, -34, 'veg' if kind_l == 'veg' else 'fruit', 2 + depth, 150)
            shape('#c94f3a' if depth == 0 else '#3f6f9a', (-210, -330), (0, -390), (210, -330), (196, -300), (-196, -300), edge='#5a2a20', w=2.4)
            for px in (-186, 186):
                box(px - 7, -320, 14, 300, '#5e4028')
        with at(xx_r, yy - 150 * sc, sc):
            box(-170, -20, 340, 170, grad(0, 0, 0, 160, '#8a5a3a', '#5e3c24'), edge=INK, lw=2)
            box(-186, -34, 372, 22, grad(0, -34, 0, -12, '#c9a470', '#8a6840'), edge=INK, lw=2)
            produce_pile(-90, -34, 'veg' if kind_r == 'veg' else 'fruit', 4 + depth, 150)
            produce_pile(80, -34, 'veg' if kind_r == 'veg' else 'fruit', 5 + depth, 150)
            shape('#c98a3a' if depth == 0 else '#4f8a5a', (-210, -330), (0, -390), (210, -330), (196, -300), (-196, -300), edge='#5a2a20', w=2.4)
            for px in (-186, 186):
                box(px - 7, -320, 14, 300, '#5e4028')
    # tali lampu
    line('#3a2c2c', 3.5, (-40, 150), (520, 236, 1400, 236, 1960, 150))
    for i in range(9):
        lx = 140 + i * 205 + 4.0 * sin(t * 1.45 + i * 0.9)
        ly = 210 + 26 * (1 - abs((lx - 960) / 960))
        line('#3a2c2c', 2.4, (lx - 2 * sin(t * 1.45 + i * 0.9), ly), (lx, ly + 26))
        oval(lx, ly + 34, 13, 17, glow(lx, ly + 34, 46, '#fff2c0cc', '#ffcf7a00'))
        oval(lx, ly + 34, 7, 10, '#fff6cc')
    # debu & cahaya kecil yang melayang
    for i in range(9):
        px = (i * 237 + 22 * sin(t * 0.5 + i)) % 2020 - 40
        py = 240 + ((i * 113 + 16 * t) % 560)
        oval(px, py, 2.2, 2.2, '#fff4c855')
    if crowd:
        bg_crowd(t, 7, y=790, scale=0.5, count=extras + 2, x0=120, x1=1800)


def set_spice(t, crowd=True):
    morning_sky(t)
    houses_row(t, 720, 8)
    box(-260, 700, 2440, 620, grad(0, 700, 0, 1080, '#d9b488', '#b88e62'))
    for i in range(8):
        line('#a17c5888', 2.0, (960 + (i - 4) * 110, 700), (960 + (i - 4) * 350, 1100))
    # lapak bumbu Bu Marni (kiri-tengah) & lapak lain di latar
    with at(260, 760, 0.65):
        stall_table(0, 160, 360, 'veg', awning='#4f8a5a', canopy=False)
    with at(1700, 760, 0.65):
        stall_table(0, 160, 360, 'fruit', awning='#c98a3a', canopy=False)
    stall_table(1050, 900, 640, 'spice', awning='#b5452f', cloth='#6a4630')
    # gantungan bawang
    line('#4a3020', 4, (770, 300), (1330, 300))
    for i in range(9):
        gx = 800 + i * 62
        with at(gx, 306 + (i % 2) * 8, 1, 0.06 * sin(t * 1.6 + i)):
            line('#e0d4b0', 3, (0, 0), (0, 26))
            for k in range(4):
                oval(0, 38 + k * 20, 15, 13, ['#f0e6cc', '#e8dcc0', '#f5ecd8'][k % 3], edge='#a89878', w=1.4)
                line('#b8a880', 1.4, (0, 24 + k * 20), (0, 32 + k * 20))
    if crowd:
        bg_crowd(t, 12, y=790, scale=0.52, count=7, x0=100, x1=1820)


def set_post(t, door=True, window=True):
    # dinding & lantai ruang pos keamanan
    box(-260, -220, 2440, 1000, grad(0, -100, 0, 760, '#e0cfae', '#c9b48e', '#b39a72'))
    for i in range(14):
        line('#b39e7880', 2.0, (-100 + i * 160, 0), (-100 + i * 160, 700))
    box(-260, 690, 2440, 520, grad(0, 690, 0, 1080, '#9a744c', '#6e4f32', '#523722'))
    for i in range(9):
        line('#6e4f3288', 2.0, (-200, 720 + i * 42), (2120, 720 + i * 42))
    line('#4a3222', 4, (-260, 690), (2180, 690))
    if window:
        # jendela dengan pemandangan pasar
        box(150, 190, 420, 300, '#6a5438')
        box(166, 206, 388, 268, grad(0, 206, 0, 474, '#ffe2b0', '#e8a86a'))
        box(166, 410, 388, 64, '#c9a070')
        for px in (176, 330, 470):
            box(px, 344, 70, 70, '#4f7a8a')
            shape('#c94f3a', (px - 14, 344), (px + 35, 314), (px + 84, 344))
        for k in range(3):
            bx = 190 + ((t * 26 + k * 120) % 340)
            draw_person('extra', t, bx, 452 + (k % 2) * 8, s=0.28, facing=1 if k % 2 else -1,
                        act='walk', cast=EXTRA_CASTS[(k + 1) % len(EXTRA_CASTS)], phase=t * 6 + k, seed=k * 1.3)
        box(350, 206, 12, 268, '#6a5438')
        box(166, 330, 388, 10, '#6a5438')
        box(140, 480, 440, 22, '#8a6a44', edge=INK, lw=2)
    # papan pengumuman
    box(680, 170, 330, 230, '#8a6a44', edge=INK, lw=2.2)
    box(696, 186, 298, 198, '#d9c8a0')
    for i in range(4):
        box(712 + (i % 2) * 146, 204 + (i // 2) * 86, 132, 72, ['#f2ead4', '#e8dcc0'][i % 2], edge='#a89878', lw=1.4)
        for k in range(3):
            line('#8a7a5a', 2.2, (722 + (i % 2) * 146, 222 + (i // 2) * 86 + k * 15),
                 (820 + (i % 2) * 146, 222 + (i // 2) * 86 + k * 15))
    # jam dinding
    oval(1180, 220, 56, 56, '#f2ead4', edge='#5a4028', w=5)
    for k in range(12):
        a = k * tau / 12
        line('#4a3a28', 2.4, (1180 + sin(a) * 42, 220 - cos(a) * 42), (1180 + sin(a) * 48, 220 - cos(a) * 48))
    line('#2a2420', 4, (1180, 220), (1180 + sin(t * 0.52) * 24, 220 - cos(t * 0.52) * 24))
    line('#2a2420', 5, (1180, 220), (1180 + sin(t / 60) * 36, 220 - cos(t / 60) * 36))
    oval(1180, 220, 6, 6, '#a83a2a')
    # rak & radio
    box(1440, 260, 360, 420, grad(1440, 0, 1800, 0, '#8a5a3a', '#6a4228'), edge=INK, lw=2.2)
    for k in range(3):
        box(1456, 286 + k * 124, 328, 16, '#a87850')
        for j in range(4):
            box(1468 + j * 78, 302 + k * 124 - 70, 58, 70, ['#c9b48e', '#3f6f9a', '#c94f3a', '#d9c8a0'][(j + k) % 4], edge='#5a4028', lw=1.4)
    box(1490, 420, 110, 56, '#3a3a42', edge=INK, lw=2)
    oval(1528, 448, 16, 16, '#8a8a90', edge='#1c1c22', w=1.6)
    oval(1576, 448, 8, 8, '#e0b84a')
    # meja & kursi
    box(1030, 610, 400, 34, grad(0, 610, 0, 644, '#b9885a', '#8a5e38'), edge=INK, lw=2.4)
    box(1056, 644, 28, 200, '#7a5232', edge=INK, lw=2)
    box(1376, 644, 28, 200, '#7a5232', edge=INK, lw=2)
    box(1180, 590, 120, 22, '#3a3038', edge=INK, lw=1.8)  # radio di meja
    line('#2a2420', 5, (1264, 592), (1290, 540))
    box(1120, 570, 96, 40, '#f2ead4', edge='#8a7a5a', lw=1.6)  # buku laporan
    for k in range(2):
        line('#8a7a5a', 2, (1130, 580 + k * 12), (1206, 580 + k * 12))
    if door:
        box(1760, 180, 190, 600, grad(1760, 0, 1950, 0, '#7a5232', '#5a3a22'), edge='#3e2816', lw=3)
        box(1790, 300, 130, 160, '#e8d8b8', edge='#5a3a22', lw=2)
        oval(1780, 520, 8, 8, '#e0b84a', edge='#7a6024', w=1.6)
        # cahaya pintu
        shape('#fff2c022', (1950, 200), (2140, 160), (2140, 800), (1950, 780))
    # lampu bawah
    line('#2a2420', 4, (960, -120), (960, 70))
    shape(grad(900, 70, 1020, 130, '#e8c46a', '#b88a38'), (900, 80), (1020, 80), (990, 130), (930, 130), edge=INK, w=2)
    oval(960, 132, 28, 10, '#fff4c0')
    oval(960, 130, 260, 200, glow(960, 130, 260, '#fff2c033', '#fff2c000'))


def draw_chair(x, y, s=1.0, facing=1, col='#7a5232'):
    with at(x, y, s * facing, sy=s):
        box(-34, -150, 68, 14, col, edge=INK, lw=2)
        box(-30, -136, 10, 136, '#5e3e24', edge=INK, lw=1.8)
        box(20, -136, 10, 136, '#5e3e24', edge=INK, lw=1.8)
        box(-34, -270, 12, 128, col, edge=INK, lw=2)
        box(-34, -270, 80, 12, col, edge=INK, lw=2)
        box(36, -270, 10, 128, col, edge=INK, lw=1.8)


def draw_bench(x, y, s=1.0):
    with at(x, y, s, sy=s):
        box(-150, -96, 300, 20, grad(0, -96, 0, -76, '#b9885a', '#8a5e38'), edge=INK, lw=2.2)
        box(-150, -230, 300, 18, '#a87848', edge=INK, lw=2.0)
        for px in (-132, 118):
            box(px, -230, 14, 120, '#8a5e38', edge=INK, lw=1.8)
            box(px, -78, 16, 80, '#6e4a2c', edge=INK, lw=1.8)
        for k in range(4):
            line('#6e4a2c', 2, (-108 + k * 70, -212), (-108 + k * 70, -106))


def set_exterior_post(t, car=True, car_x=0.0, crowd=True, drive_away=0.0):
    morning_sky(t)
    houses_row(t, 720, 9)
    box(-260, 700, 2440, 620, grad(0, 700, 0, 1080, '#d9b488', '#b88e62'))
    # bangunan pos keamanan
    box(760, 340, 700, 410, grad(0, 340, 0, 750, '#e6d6b4', '#bfa77e'), edge=INK, lw=2.6)
    shape('#8a4636', (730, 340), (1110, 270), (1490, 340), (1490, 372), (730, 372), edge=INK, w=1.8)
    shape('#f2e6c8', (880, 380), (1340, 380), (1340, 440), (880, 440), edge='#6a4a2a', w=2.0)
    text(1110, 424, 'POS KEAMANAN PASAR', 30, '#5a3a22')
    box(820, 500, 170, 180, grad(0, 500, 0, 680, '#6f9aa8', '#3e6878'), edge='#4a3a28', lw=2.4)
    box(1280, 470, 130, 280, grad(1280, 0, 1410, 0, '#7a5232', '#5a3a22'), edge='#3e2816', lw=2.6)
    oval(1298, 620, 7, 7, '#e0b84a')
    box(850, 720, 520, 22, '#b8a078')
    # lapak di kiri-kanan
    stall_table(280, 900, 390, 'veg', awning='#c94f3a')
    stall_table(1720, 900, 380, 'fruit', awning='#4f8a5a')
    # mobil polisi
    if car:
        cx = 560 - drive_away * 1500 + car_x
        with at(cx, 900, 1.05, sy=1.05):
            oval(0, 6, 250, 22, '#3a241c44')
            shape(grad(-200, -110, 200, 0, '#f5f2ea', '#cfcabf'), (-210, -48), (-196, -100), (-100, -112),
                  (-58, -162), (66, -162), (118, -114), (196, -100), (212, -48), (206, -18), (-206, -18), edge=INK, w=2.6)
            shape(grad(-150, -150, 110, -110, '#bfe0ec', '#7fa8bc'), (-50, -154), (-24, -122), (96, -122), (60, -154), edge='#3a4a52', w=2.0)
            line('#2a3a5a', 2.2, (-26, -122), (-26, -154))
            box(-190, -72, 380, 22, '#2f5d8f')
            text(0, -54, 'POLISI', 24, '#ffffff')
            shape('#c93a2a', (-70, -180), (4, -180), (4, -164), (-70, -164), edge=INK, w=1.6)
            shape('#3f6fca', (6, -180), (80, -180), (80, -164), (6, -164), edge=INK, w=1.6)
            for wx in (-122, 122):
                oval(wx, -8, 40, 40, '#26262c', edge='#121216', w=4)
                oval(wx, -8, 19, 19, '#9a9aa0')
                oval(wx, -8, 7, 7, '#4a4a52')
            oval(196, -74, 10, 10, '#fff2b0', edge='#8a7a4a', w=1.4)
    if crowd:
        bg_crowd(t, 16, y=820, scale=0.58, count=7, x0=80, x1=1840)
    draw_chicken(1540, 1000, t, 1.2, 1.1, facing=-1)


def draw_wallet_exclaim(x, y, t):
    pass


def ots_silhouette(side='right', kind='cap', scale=1.0, lift=0.0):
    """Bahu & kepala latar depan (over-the-shoulder) dalam koordinat layar."""
    sx = 0 if side == 'left' else W
    flip = 1 if side == 'left' else -1
    with at(sx, H + 20 - lift, scale * flip, sy=scale):
        # bahu besar
        shape('#241a24', (-10, 40), (-40, -160, 150, -250, 330, -230), (470, -210, 560, -120, 560, 40), edge=None)
        shape('#241a24', (30, -200), (70, -290, 160, -330, 230, -320), (320, -310, 360, -230, 350, -170), edge=None)
        oval(210, -420, 118, 132, '#241a24')
        # rim light hangat
        line('#ffcf8a77', 5, (90, -420), (100, -500, 160, -545, 235, -545))
        line('#ffcf8a55', 4, (12, -190), (120, -240, 250, -255, 340, -220))
        if kind == 'cap':
            shape('#1b131c', (100, -470), (140, -560, 250, -585, 330, -540), (340, -490, 250, -510, 100, -470))
            shape('#1b131c', (300, -510), (400, -500), (440, -470), (320, -478), edge=None)
        elif kind == 'hijab':
            shape('#2c1e22', (86, -390), (110, -540, 210, -575, 300, -540), (340, -450, 330, -320, 350, -180),
                  (220, -150, 110, -230, 86, -390), edge=None)
        elif kind == 'uniform':
            shape('#1e1c28', (120, -470), (150, -565, 250, -575, 320, -535), (320, -520, 120, -520, 120, -470))
            shape('#1e1c28', (300, -520), (390, -505), (420, -475), (310, -485), edge=None)


def dust_puff(x, y, phase, scale=1.0):
    for k in range(3):
        u = (phase + k * 0.33) % 1.0
        px = x - 46 * u - k * 14
        py = y - 26 * u - k * 6
        r = (16 + 26 * u) * scale
        oval(px, py, r, r * 0.55, '#e8d2b0%02x' % int(150 * (1 - u)))


def morning_grade(t):
    """Lapisan hangat, berkas cahaya, dan debu halus di atas frame."""
    box(0, 0, W, H, grad(0, 0, W, H, '#ffdf9e1c', '#ffcf8a08', '#5a3a5a14'))
    with at(W * 0.86, -40, 1):
        for i in range(4):
            sway = 0.035 * sin(t * 0.35 + i * 1.3)
            with at(0, 0, 1, 0.52 + i * 0.09 + sway):
                shape('#fff2c00b', (0, 0), (-220 - i * 60, 0), (-900 - i * 140, 1400), (-520 - i * 90, 1400),
                      edge=None)
    oval(W * 0.78, 160, 640, 520, glow(W * 0.78, 160, 640, '#fff4d02a', '#fff4d000'))
    for i in range(7):
        px = (i * 317 + 24 * sin(t * 0.45 + i)) % W
        py = (i * 151 + 14 * sin(t * 0.32 + i * 2)) % H
        oval(px, py, 2.4, 2.4, '#fff6d030')


# <<ART-APPEND>>
