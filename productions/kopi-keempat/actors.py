"""Rig tiga perempat. Koordinat kepala relatif ke garis mata, tangan di ruang meja."""

import sys
from math import atan2, cos, hypot, pi, sin, tan

from character_model import HARUN_FACE, NISA_FACE
from story import HERE

sys.path.insert(1, str(HERE.parent / "copet-pasar"))
import art
from art import at, grad
from art import line as l
from art import oval as o
from art import round_rect as rr
from art import shape as p

INK = "#34232a"
SHADOW = "#934a39"
GOLD = "#ffd68d"
DEEP = "#163f45"
JADE = "#26746f"
RUST = "#aa4831"


def eye(x, y, scale, blink, look, down, raise_brow, smile, man, *, model=None):
    if model is None:
        model = HARUN_FACE if man else NISA_FACE
    height = max(0., 1 - blink) * (1 - 0.28 * max(smile, 0))
    arch = model.eyelid_arch * height
    with at(x, y, scale):
        p("#90453645", (-23, -7), (-18, -26, 11, -24, 21, -7), (7, -14, -10, -10, -23, -7))
        l("#944c38", 1.4, (-19, -7), (-9, -20, 11, -15, 17, -9))
        path = [
            (-19, 0),
            (-11, 2 - arch, 12, 3 - arch - 2*height, 18, model.outer_corner),
            (12, 3 + 9 * height, -11, 2 + 10 * height, -19, 0),
        ]
        # Both lids meet on the same curve at full closure.
        if height > 0:
            p("#fff8df", *path)
            with at():
                art.path(*path)
                art.C.clip()
                ix, iy = 4 + 6 * look, 1 + 6 * down
                o(ix, iy, 8.9, 11.5, "#402820", INK, 1.4)
                o(ix, iy + 4, 6, 5, model.iris)
                o(ix, iy - 1, 5.9, 8.2, "#231e23")
                o(ix - 3, iy - 4, 2.45, 2.45, "#fffce7")
                o(ix + 3, iy + 5, 1.1, 1.1, "#ffe9c4")
                l("#44182740", 6, *path[:2])
        l(INK, 1.65, path[1][-2:], path[2])
        l(INK, 3 if man else 4, *path[:2])
        if man:
            l("#944c38", 1.5, (-18, 9), (-9, 16, 5, 15, 10, 12))
            l("#884434", 1.3, (-21, 3), (-28, 5))
            l("#884434", 1, (-21, 6), (-27, 10))
        else:
            p(INK, (-15, -2), (-24, -5), (-19, 0), (-24, 0), (-15, 3))
        with at(-1, -22 - raise_brow * 9, a=-0.16 * raise_brow):
            p(
                "#473433" if man else INK,
                (-25, 3),
                (-12, -11, 1, -8, 19, -4),
                (22, -3, 22, 2, 18, 3),
                (-2, 0, -10, -5, -25, 3),
            )
            if man:
                l("#a59282", 1.7, (-19, -2), (-9, -8, 0, -6, 9, -5))


HAIR = (
    (-85, 19),
    (-90, 29, -115, -15, -95, -64),
    (-105, -71),
    (-92, -70),
    (-94, -94, -71, -120, -42, -116),
    (-33, -144, 14, -149, 42, -122),
    (61, -131, 94, -113, 95, -89),
    (102, -92),
    (98, -74, 89, -66, 78, -61),
    (68, -82, 45, -84, 31, -83),
    (-12, -78, -36, -67, -52, -38),
    (-48, -6),
    (-57, 14),
    (-65, 4),
    (-78, -3),
    (-87, 3),
)


def hair(pressure):
    p(grad(-64, -130, 0, 22, "#a69d92", "#52515b", "#383442"), *HAIR, edge=INK, w=3.3)
    with at():
        art.path(*HAIR)
        art.C.clip()
        highlight = grad(6, 0, 49, 0, "#eae1c78c", "#eae1c700")
        for j in range(6):
            x = -50 + j * 7
            l("#3e3841", 1.65, (x, -56 - j * 3), (x + 10, -90 - j * 7, 55, -119 - j * 6, 78 + j * 3, -66 - j * 4))
            l(highlight, 2.6, (x + 6, -70 - j * 6),
              (x + 21, -94 - j * 6, 20, -101 - j * 6, 43, -98 - j * 6))
        # Only the temple locks yield under the fingertips.
        for j in range(6):
            shift = pressure * (1 - abs(j-3)/4)
            l("#36303a", 1.5, (-49 - j*5, -65),
              (-70 - j*6 + 6*shift, -58 + 6*shift, -56 - j*6, -23, -58 - j*5, -6))
            l("#d1c3ab9a", 2, (-47 - j*6, -81),
              (-72 - j*5, -77, -67 - j*5 + 5*shift, -47 + 4*shift, -65 - j*5 + 3*shift, -40 + 6*shift))
        l("#fff4cb", 3, (-91, -74), (-89, -103, -66, -109, -42, -111), (-32, -126, -13, -136, 4, -135))


def scarf():
    p(
        grad(-90, -115, 0, 175, "#57a296", JADE, DEEP),
        (-133, 140),
        (-98, 89, -123, -28, -94, -82),
        (-67, -154, 62, -151, 90, -87),
        (110, -46, 82, -20, 84, 28),
        (80, 87, 106, 137, 121, 184),
        (73, 255, 8, 252, -49, 219),
        (-151, 164),
        edge=INK,
        w=3.2,
    )
    l("#e0efc2", 3, (-105, -20), (-108, -124, -30, -148, 27, -126))
    p("#14383d", (-61, -63), (29, -120, 87, -38, 87, -5), (84, 73, 64, 130, 12, 145), (-89, 33))


def face(man, jaw, vowel, blink, look, down, brow, smile, turn, *,
         spread=0, scarf_mesh=None, blush=0, pressure=0, model=None):
    if model is None:
        model = HARUN_FACE if man else NISA_FACE
    if not man:
        scarf()
    with at(turn * 7, down * 5):
        profile = model.contour(jaw)
        p(grad(-57, 47, 73, -29, *model.skin), *profile, edge=INK, w=model.outline_width)
        with at():
            art.path(*profile)
            art.C.clip()
            if man:
                p("#90392743", (-64, -3),
                  (-55, 55, -6, 85, 26, 94), (45, 103, 62, 88, 72, 77),
                  (51, 126, 15, 99, -40, 71), (-68, 42))
                p("#fff5c82d", (-31, 19), (-14, 12, 8, 17, 12, 23), (-2, 29, -22, 27, -31, 19))
            else:
                # The side of the face under the fabric stays cooler and
                # falls away into the chin instead of sharing Harun's cheek.
                p(grad(-57, 40, -10, 53, "#79374491", "#9f4a4d00"), (-80, -57),
                  (-48, -42, -64, 13, -36, 54), (-15, 85, 14, 94, 41, 103), (-79, 114))
                o(-8, 27, 28, 13, art.glow(-8, 27, 27, "#dc63575c", "#dc635700"))
                o(68, 24, 12, 9, art.glow(68, 24, 12, "#dd6b534a", "#dd6b5300"))
                l("#ffe6bb87", 1.45, (-17, 21), (-11, 18, -4, 18, 3, 20))
        if man:
            if blush > 0:
                o(-19, 31, 23, 11, art.glow(-19, 31, 22, "#b24135"+f"{round(97*blush):02x}", "#b2413500"))
                o(67, 30, 12, 8, art.glow(67, 30, 12, "#b24135"+f"{round(82*blush):02x}", "#b2413500"))
            p(model.skin[1], (-61, 4), (-90, -21, -98, 12, -82, 30), (-76, 52, -61, 43, -56, 35),
              edge=INK, w=2.5)
            l("#74382e", 2, (-82, 15), (-85, -1, -68, 4, -68, 16), (-75, 23, -67, 26, -67, 29))
            for j in (0, 1):
                l("#98432f99", 1.35, (-7, -50 + j * 8), (12, -56 + j * 8, 38, -47 + j * 8, 56, -51 + j * 8))
            l("#893c32", 1.6, (2, 39), (-13, 47, -13, 65, -18, 68))
            l("#884437", 1.6, (66, 35), (74, 42, 70, 51, 73, 57))
            for j in range(12):
                x = -35 + j * 7
                y = 66 + j * 2.5 + 3 * sin(j * 0.4)
                l("#5d373399", 1.15, (x, y), (x - 2, y + 4))
        else:
            o(-17, 39, 1.55, 1.55, "#763b36")
        eye(-2, 0, 1.07, blink, look, down, brow + .28*blush, smile, man, model=model)
        eye(61, 0, 0.81, blink, look, down, brow * 0.7, smile, man, model=model)
        if man:
            p("#ad523439", (34, -4), (41, 22), (53, 29), (38, 37), (21, 30), (32, 27))
            l("#68332a", 1.95, (36, -5), (37, 13, 42, 18, 51, 25), (53, 30, 45, 31, 42, 34))
            p("#68332a", (24, 32), (25, 27, 32, 30, 34, 34), (28, 32))
            l("#ffdeaa", 2.5, (39, 16), (44, 24))
        else:
            p("#bc615333", (34, 4), (39, 18, 45, 20, 48, 26), (43, 35, 33, 33, 29, 29), (38, 25))
            l("#87473b", 1.6, (35, 1), (37, 12, 41, 18, 47, 23), (50, 26, 45, 30, 40, 31))
            l("#ffe4b7", 1.9, (38, 17), (41, 21, 45, 22, 44, 24))
        # Speech varies the corners, aperture and visibility of teeth independently.
        with at(35, 61, 1 - 0.49 * vowel + .17 * spread, a=0.02):
            w = 23 + 3 * smile
            y = -7 * smile
            hole = jaw * (17 + 7 * vowel)
            outline = [
                (-w, y),
                (-13, 2 - hole * 0.55, 10, 2 - hole * 0.64, w, y + 1),
                (10, 2 + hole * 1.16, -13, 2 + hole * 1.22, -w, y),
            ]
            p("#50242b", *outline, edge="#5d2928", w=2.35)
            if hole > 0:
                with at():
                    art.path(*outline)
                    art.C.clip()
                    tongue = round(255 * art.ease(jaw, .24, .52))
                    teeth = round(255 * (1 - art.ease(vowel, .46, .78)))
                    o(-2, hole, 15, hole * 0.48, f"#ec8977{tongue:02x}")
                    p(f"#fff5d9{teeth:02x}", (-w, y - 16), (w, y - 16),
                      (w - 3, y + 3), (8, 4, -9, 5, -w + 3, y + 3))
            l(
                "#aa4f39",
                1.9,
                (-8, 10 + hole * 0.7),
                (-1, 13 + hole * 0.7, 6, 11 + hole * 0.7, 9, 10 + hole * 0.7),
            )
            l("#944733", 1.35, (-w - 2, y + 4), (-w + 1, y - 3))
        if man:
            p(
                "#4b4040",
                (37, 40),
                (62, 36, 64, 46, 68, 56),
                (56, 51, 46, 52, 36, 47),
                (20, 54, 13, 50, 1, 56),
                (6, 44, 15, 36, 37, 40),
                edge=INK,
                w=1.7,
            )
            for x in (13, 20, 27, 51, 58):
                l("#cabba392", 1.3, (x, 43), (x + (-6 if x < 34 else 5), 49))
    if man:
        hair(pressure)
    else:
        scarf_front(scarf_mesh)


def scarf_front(scarf_mesh):
    deform = tuple if scarf_mesh is None else scarf_mesh
    outline = deform((
        (-133, 144),
        (-100, 26, -134, -103, -28, -124),
        (8, -135, 84, -114, 94, -55),
        (79, -78, 43, -81, 29, -76),
        (-33, -60, -57, -18, -36, 40),
        (-12, 89, 44, 110, 81, 118),
        (100, 121, 115, 154, 120, 181),
        (70, 233, -73, 211, -133, 144),
    ))
    light, shade = deform(((-90, -63), (15, 147)))
    p(grad(*light, *shade, "#3a958a", "#236860", "#163e46"), *outline, edge=INK, w=2.6)
    with at():
        art.path(*outline)
        art.C.clip()
        l("#98c7ac", 3, *deform(((-103, 21), (-122, -91, -30, -154, 56, -103))))
        l("#94c7b0", 2, *deform(((-30, 55), (-72, -14, -26, -65, 28, -79))))
        l("#123c43", 2.3, *deform(((-81, -20), (-83, 70, 8, 130, 86, 133))))
        p("#183f468a", *deform(((-84, 29), (-43, 118, 6, 131, 95, 154), (35, 161, -54, 119, -84, 29))))
        l("#529d91", 3, *deform(((-100, 53), (-75, 128, -10, 156, 68, 170))))
        l("#7db9a445", 1.25, *deform(((-115, 110), (-84, 181, 22, 223, 107, 178))))
        with at():
            art.C.set_dash((2.2, 4.2))
            l("#b3caa453", 1.2, *deform(((-119, 137), (-68, 197, 44, 219, 113, 181))))
        pin, = deform(((-37, 109),))
        with at(*pin):
            o(1.5, 2.2, 9.8, 9.5, "#112e3870")
            o(0, 0, 9, 9, grad(-4, -8, 5, 8, "#fff0b9", GOLD, "#b37141"), INK, 1.45)
            o(0, 0, 4.2, 4.2, grad(-2, -3, 3, 4, "#ffd59f", "#d66b44"))
            o(-1.4, -1.5, 1.2, 1.2, "#fff2c8")


def batik_flower(x, y, scale=1, angle=pi/4):
    """The same wax-resist flower on every panel, in each panel's coordinates."""
    with at(x, y, scale, angle):
        for j in range(4):
            with at(a=j*pi/2):
                p("#76342968", (0, -2), (-7, -7, -4, -12, 0, -15),
                  (4, -12, 7, -7, 0, -2))
                l("#f4ba676a", 1.05, (0, -6), (-1, -8, 0, -10, 0, -11))
                o(9, -9, 1.2, 1.2, "#6b312261")
        o(0, 0, 2.45, 2.45, "#ffdd999f")


def torso(man, neck_anchors=None):
    cloth = "#ce7b37" if man else "#d26b46"
    shadow = "#8c4025" if man else "#8e3829"
    body = [
        (-137, 354),
        (-117, 260, -166, 159, -105, 137),
        (-40, 106),
        (52, 113),
        (117, 146),
        (152, 177, 131, 274, 142, 354),
    ]
    p(grad(-127, 300, 130, 135, shadow, cloth, "#ffc063" if man else "#f89662"), *body, edge=INK, w=3)
    if man:
        with at():
            art.path(*body)
            art.C.clip()
            for y in range(142, 365, 39):
                for x in range(-145, 153, 39):
                    batik_flower(x + (y // 39) % 2 * 19, y)
        if neck_anchors is None:
            p("#be7048", (-41, 49), (43, 75), (45, 131), (35, 189), (-47, 120), edge=INK, w=2.7)
            p("#90432f", (-40, 51), (44, 79), (43, 119), (-39, 79))
            collar_tip, collar_fold = (48, 101), (66, 126)
        else:
            (bx, by), (fx, fy) = neck_anchors
            collar_tip, collar_fold = (43, 107), (65, 129)
            neck = [
                (bx, by), (fx, fy),
                (fx - 3, fy + 20, 38, 110, 45, 134),
                (33, 166), (-51, 117),
                (-38, 103, bx + 3, by + 20, bx, by),
            ]
            p(grad(-49, 115, 44, 130, "#a85b41", "#c98156", "#e1a271"), *neck, edge=INK, w=2.4)
            p(grad(fx, fy+28, fx - 15, fy + 81, "#583328a6", "#75412945", "#75412900"), *neck)
        p("#e89146", (-49, 96), (32, 166), (-14, 147), (-42, 169), (-67, 122), edge=INK)
        p("#e89146", collar_tip, collar_fold, (63, 164), (52, 151), (33, 173), edge=INK)
        l("#6d3726", 2, (33, 167), (36, 332))
        for j in range(3):
            o(43, 190 + j * 53, 4.4, 4.4, "#f8dca4", "#502f23", 1.4)
        pocket = [(-68, 210), (-6, 216), (-6, 268), (-37, 282), (-66, 265)]
        p(grad(-37, 211, -28, 282, "#c26a38", "#ae542d", "#8e442c"), *pocket, edge="#603025")
        with at():
            art.path(*pocket)
            art.C.clip()
            batik_flower(-37, 248, .81)
            art.C.set_dash((2, 3))
            l("#ffbc775d", 1.25, (-63, 228), (-61, 262), (-37, 276), (-11, 265), (-11, 231))
        l("#f6af63", 3, (-67, 219), (-8, 225))
    else:
        p("#524049", (-79, 139), (-58, 139), (-44, 242), (-71, 243))
        p("#524049", (80, 123), (99, 134), (109, 254), (77, 255))
        apron = [(-71, 226), (113, 215), (146, 335), (-84, 345)]
        p(grad(-34, 224, 116, 345, "#6a5155", "#493946", "#322936"), *apron, edge=INK)
        with at():
            art.path(*apron)
            art.C.clip()
            p("#bf8b7e24", (-67, 257), (-10, 278, 54, 263, 112, 246),
              (47, 286, -11, 303, -71, 278))
            art.C.set_dash((3, 4))
            l("#d0a1916e", 1.15, (-62, 247), (-71, 331), (130, 322), (106, 236))
        l("#f7cc92", 1.8, (-67, 234), (108, 225))
        for x in (-58, 88):
            o(x, 231, 6, 6, "#cf8e47", INK)
    p("#5123334d", (-123, 303), (-91, 252, -112, 184, -83, 174), (-81, 256, -49, 295, 2, 308))
    l(shadow, 2, (117, 194), (103, 226, 110, 249, 119, 256))


def far_arm(man):
    """Lengan sisi jauh turun di samping tubuh, di belakang meja."""
    with at(94, 175):
        cloth = "#bc6229" if man else "#a0402c"
        if man:
            p(grad(18, 65, 62, 115, "#854137", "#be6a46", "#d1885d"),
              (14, 31), (56, 40), (59, 75, 68, 88, 64, 110),
              (62, 126, 68, 142, 60, 163), (4, 160), edge=INK, w=2.6)
        end = 63 if man else 177
        sleeve = (
            (-15, -37),
            (31, -40, 52, -22, 60, 15),
            (62, 30, 66, 47, 66, end-9) if man else (63, 65, 73, 91, 60, end-9),
            (7, end),
        )
        p(
            grad(3, 0, 66, 3, cloth, "#e6904e" if man else "#ce6343"),
            *sleeve,
            edge=INK,
            w=2.7,
        )
        if man:
            with at():
                art.path(*sleeve)
                art.C.clip()
                for x, y in ((32, -18), (51, 13), (29, 42), (59, 43)):
                    batik_flower(x, y, .7, .62)
        l("#702f27", 1.8, (12, end - 9), (61, end - 17))
        l("#78321f", 1.5, (47, 7), (50, 21, 43, 34, 31, 46))


def elbow(shoulder, wrist):
    """Blend the projected reach into an elbow supported by the counter."""
    sx, sy = shoulder
    x, y = wrist
    dx, dy = x - sx, y - sy
    d = hypot(dx, dy)
    along = (d * d + 144**2 - 176**2) / (2 * d)
    cross = max(0, 144**2 - along**2) ** 0.5
    ex = sx + (dx * along - dy * cross) / d
    ey = sy + (dy * along + dx * cross) / d
    rest = art.ease(y, 465, 533)
    rest_x = sx - 23 + 39 * art.ease(x, 30, 126)
    return art.lerp(rest_x, ex, 0.70 * (1 - rest)), art.lerp(ey - 8, 541, rest)


def arm(man, shoulder, pose, joint=None, *, body=None, shoulder_cover=None):
    sx, sy = shoulder
    x, y = pose.wrist
    ex, ey = elbow(shoulder, pose.wrist) if joint is None else joint
    upper = atan2(ey - sy, ex - sx)
    lower = atan2(y - ey, x - ex)
    length = hypot(ex - sx, ey - sy)
    reach = hypot(x - ex, y - ey)
    hem = length * 0.53
    contact = art.ease(ey, 514, 541)
    if contact:
        # Ground the elbow at the counter. Shadow shortens as the wrist rises.
        width = 34 + .34*reach*art.ease(y, 420, 540)
        with at(ex + .44*width, 565, width, sy=5+3*contact):
            o(0, 0, 1, 1, art.glow(0, 0, 1, "#39171c"+f"{round(97*contact):02x}", "#411c2100"))
    if man:
        bend = upper - lower
        side = 1 if sin(bend) >= 0 else -1
        with at(ex, ey, 1, lower, sy=side):
            finish = bare_arm(reach, pose.angle-lower, bend, length-hem+10, contact)
        with at(sx, sy):
            collar = body.point((-65, 118)) if body else (sx+33, sy-56)
            sleeve_cap(hem, upper, (collar[0]-sx, collar[1]-sy), (ex-sx, ey-sy), (x-sx, y-sy))
        with at(ex, ey, 1, lower, sy=side):
            finish()
        return
    with at(ex, ey, 1, lower):
        a = upper - lower
        c, s = cos(a), sin(a)
        radius = 22

        def upper_edge(d, w):
            return -d * c - w * s, -d * s + w * c

        angle = pose.angle - lower
        cu, su = cos(angle), sin(angle)

        def wrist_edge(d, w):
            return reach - d * cu - w * su, -d * su + w * cu

        # The outer elbow is tangent to both segments. Round the inside
        # corner separately so the fold doesn't pinch or cross itself.
        sweep = radius * 4 / 3 * tan(a / 4)
        bend = radius * tan(a / 2)
        start = length - 32
        outer = [
            upper_edge(start, 35),
            (*upper_edge(start*.65, 31), *upper_edge(25, radius), *upper_edge(9, radius+2)),
            (*upper_edge(-sweep, radius+2), -sweep, radius+4, 5, radius+2-contact),
            (reach*.34, radius+5, *wrist_edge(42, 15), *wrist_edge(5, 12)),
        ]
        inner = [
            wrist_edge(5, -12),
            (*wrist_edge(36, -13), reach * 0.63, -29, bend + 14, -radius),
            (bend + 4, -radius, *upper_edge(bend + 3, -radius), *upper_edge(bend + 15, -radius)),
            (*upper_edge(start * 0.86, -radius - 3), *upper_edge(start, -30)),
        ]
        shoulder_cap = [
            (*upper_edge(length - 13, -36), *upper_edge(length + 14, -33), *upper_edge(length + 25, -20)),
            (*upper_edge(length + 39, -4), *upper_edge(length + 30, 23), *upper_edge(length + 10, 35)),
            (*upper_edge(length, 37), *upper_edge(length - 12, 36), *outer[0]),
        ]
        sleeve = [*outer, *inner, *shoulder_cap]
        p(grad(-68, -48, 38, 38, "#f8986a", "#d97047", "#a44730"), *sleeve)
        l(INK, 2.55, *outer)
        l(INK, 2.55, *inner, *shoulder_cap)
        # Folds radiate from the crook of the elbow and soften into the sleeve.
        p("#7d31223d", upper_edge(bend+6, -17),
          (*upper_edge(bend+13, -6), *upper_edge(bend+20, -8), *upper_edge(bend+36, -1)),
          (*upper_edge(bend+18, -5), *upper_edge(bend+14, -1), *upper_edge(bend+6, -17)))
        l("#ffc58a7f", 1.5, upper_edge(bend+9, -18),
          (*upper_edge(bend+18, -7), *upper_edge(bend+27, -12), *upper_edge(bend+32, -6)))
        l(
            "#a74732", 1.5, upper_edge(length - 25, -22),
            (*upper_edge(length - 42, -18), *upper_edge(length - 48, -8), *upper_edge(length - 61, -7)),
        )
        l(
            "#f9a97780", 1.65, upper_edge(length - 6, 29),
            (*upper_edge(length - 24, 34), *upper_edge(length - 41, 32), *upper_edge(length - 55, 30)),
        )
        l(
            "#ffb17d62", 1.5, (reach * 0.39, -radius + 8),
            (reach * 0.54, -radius + 7, *wrist_edge(48, -12), *wrist_edge(33, -10)),
        )
        l("#f79962a0", 1.35, (6, 18), (21, 19, 32, 19, reach*.36, 16))
        p("#8235225c", (bend+6, -18), (bend+21, -10, bend+30, -13, bend+39, -10),
          (bend+21, -15, bend+21, -17, bend+6, -18))
        crease = "#913e2b"
        l(crease, 1.55, (bend + 11, -radius + 3), (bend + 5, -radius + 6, bend - 2, -radius + 10, bend - 9, -radius + 9))
        l("#a34732", 1.5, (bend - 2, -radius + 12), (bend - 13, -radius + 18, bend - 16, 3, bend - 20, 6))
        with at(*wrist_edge(13, 0), 1, angle):
            p("#e8a572", (4, -12), (16, -11), (16, 12), (4, 12), edge=INK, w=1.8)
            p(
                grad(0, -19, 0, 20, "#d9744d", "#ba5437", "#8f3c2d"),
                (-16, -19), (7, -17), (10, -9, 10, 10, 7, 17), (-16, 20),
                (-12, 6, -12, -7, -16, -19), edge=INK, w=2.15,
            )
            l("#f18a5a", 1.6, (1, -15), (4, -6, 4, 7, 1, 15))
            o(-5, 8, 3.4, 3.4, "#edb268", "#803221", 1.2)

    if shoulder_cover is not None:
        # The scarf occludes the shoulder, while the wrist and forearm pass
        # in front. Follow the upper sleeve instead of a screen-aligned box.
        stage = art.C.get_matrix()
        with at(sx, sy, 1, upper):
            art.C.rectangle(-45, -43, 117, 86)
            art.C.clip()
            art.C.push_group()
            try:
                with at():
                    art.C.set_matrix(stage)
                    shoulder_cover()
            finally:
                art.C.pop_group_to_source()
            art.C.mask(grad(46, 0, 72, 0, "#000000ff", "#00000000"))


def bare_arm(reach, angle, bend, start, support):
    """One asymmetric silhouette from the sleeve through the elbow to the wrist.

    Work along the forearm with the outside of the bend at positive y. The
    arm may fold past itself in projection. Keep the crook bounded by the
    available upper arm and redraw only the wrist side over the fabric.
    """
    side = 1 if sin(bend) >= 0 else -1
    c, s = cos(bend), abs(sin(bend))
    angle *= side
    cu, su = cos(angle), sin(angle)

    def upper(d, w):
        return -d*c - w*s, -d*s + w*c

    def wrist(d, w):
        return reach - d*cu - w*su, -d*su + w*cu

    # Two shallow curves around the olecranon, with a flatter bearing
    # surface on the counter. The forearm belly peaks beyond the joint.
    half = atan2(s, c)*.5
    dx, dy = cos(half), sin(half)
    tip = (-27*dy, (27-2*support)*dx)
    rounding = 12 + 6*art.ease(-c, .4, 1.)

    def tangent(offset):
        return tip[0]+dx*offset, tip[1]+dy*offset

    outer = [
        upper(start, 29),
        (*upper(start*.7, 30), *upper(36, 24), *upper(18, 24)),
        (*upper(4, 24), *tangent(-rounding), *tip),
        (*tangent(rounding), 3, 23, 21, 23),
        (reach*.44, 25, *wrist(49, 14), *wrist(5, 12)),
    ]
    # The crook reaches its limit as the bones overlap in projection.
    # Using sin(bend) / (1 + cos(bend)) with a floored denominator
    # pulls it back into the elbow just as the arm crosses edge-on.
    crook = min(24*tan(half), start-22)
    inner = [
        wrist(5, -12),
        (*wrist(43, -13), reach*.43, -30, crook+14, -24),
        (crook+5, -23, *upper(crook+5, -23), *upper(crook+13, -24)),
        (*upper(start-5, -26), *upper(start, -29)),
    ]
    skin = grad(0, -26*side, 0, 26*side, "#ffcd9b", "#e8a06b", "#e8a06b", "#b66742")
    fold = art.ease(-c, .34, .66)
    p(skin, *outer, *inner)
    with at():
        art.path(*outer, *inner)
        art.C.clip()
        # The cast shadow follows the cuff and dissipates above the bend.
        with at(*upper(start, 0), start, atan2(s, c), sy=48):
            art.C.set_source(art.glow(0, 0, 1, "#733222da", "#9d462b85", "#ac503300"))
            art.C.paint()
    l(INK, 2.6, *outer)
    l(INK, 2.6, *inner)

    def overlap():
        # The bright side of a folded forearm reappears over the sleeve.
        # A soft mask prevents a transverse seam where the two passes meet.
        outside = [(21, 23), outer[-1]]
        art.C.rectangle(9, -41, reach, 82)
        art.C.clip()
        art.C.push_group()
        p(skin, *outside, *inner[:2], (crook+2, -22, 28, -23, 12, -21))
        l(INK, 2.6, *outside)
        l(INK, 2.6, *inner[:2], (crook+3, -22, 28, -23, 12, -21))
        art.C.pop_group_to_source()
        art.C.mask(grad(14, 0, 36, 0, "#00000000", "#000000"+f"{round(255*fold):02x}"))

    def finish():
        if fold:
            with at():
                overlap()
        # Limit the crease to the inside fold and fade it when seen edge-on.
        ink = 1 - art.ease(-c, .38, .72)
        l("#994931"+f"{round(220*ink):02x}", 1.4, (crook+11, -23),
          (crook+5, -21, crook-1, -14, crook-11, -15))
        p("#9c4526"+f"{round(52*ink):02x}", (crook+10, -23),
          (crook, -19, crook-5, -13, crook-18, -13), (crook-8, -11, crook+5, -18, crook+10, -23))
        # Keep the key light on the same edge through a projected crossover.
        if side > 0:
            l("#ffe5af96", 1.55, (crook+17, -19),
              (reach*.47, -23, *wrist(46, -10), *wrist(23, -10)))
        else:
            l("#ffe5af96", 1.55, (reach*.34, 18),
              (reach*.50, 21, *wrist(46, 10), *wrist(23, 10)))

    return finish


def sleeve_cap(hem, angle, collar, joint, wrist):
    """Anchor the shoulder to the shirt while the cuff turns with the humerus."""
    c, s = cos(angle), sin(angle)

    def along(x, y):
        return c*x - s*y, s*x + c*y

    raised = art.ease(-c, 0., 1.)
    crown = (-11 - 5*raised, -41 + 2*raised)
    # The outer silhouette runs uninterrupted from the collar to the cuff.
    outline = [
        collar,
        (collar[0]-14, collar[1]+5, crown[0]+11, crown[1]-4*raised-2, *crown),
        (crown[0]-22, crown[1]+8*(1-raised), *along(hem-29, 43), *along(hem, 38)),
        (*along(hem+6, 16), *along(hem+5, -19), *along(hem-1, -35)),
        (*along(hem-20, -37), *along(25, -34), *along(5, -31)),
    ]
    base = (*along(-11, -30), 31, -28, *collar)
    # Light falls from above regardless of arm rotation.
    p(grad(-24, -42, 12, 48, "#ef9d4c", "#d77c35", "#963e28"), *outline, base)
    l(INK, 2.65, *outline)
    l("#7f39255f", 1.2, outline[-1][-2:], base)
    l(INK, 2, (collar[0]+2, collar[1]-3), (collar[0]-2, collar[1]+4))
    with at():
        art.path(*outline, base)
        art.C.clip()
        for i, (x, y) in enumerate(((-9, 6), (.34*hem, -15), (.42*hem, 19), (.81*hem, -2))):
            batik_flower(*along(x, y), .73, pi/4 + .15*i - raised*.34)
        # Underarm folds gather when raised. The forearm casts onto the fabric.
        with at(a=angle):
            p("#79342057", (-9, -33), (4, -20, 16, -18, 29, -6),
              (17, -20, 16, -25, 39, -31), (49, -40))
            l("#773220b5", 1.6, (-12, -30), (0, -18, 14, -23, 30, -7))
            l("#ffd99395", 1.3, (-9, -24), (5, -14, 9, -20, 19, -12))
            l("#883925", 1.6, (hem-9, -35), (hem-4, -13, hem-5, 12, hem-9, 39))
            l("#ffc277", 1.2, (hem-7, -35), (hem-2, -13, hem-3, 12, hem-7, 39))
        l("#ffd497", 1.9, (crown[0]+10, crown[1]+2),
          (crown[0]-20, crown[1]+5, *along(hem-39, 37), *along(hem-22, 35)))
        with at(3, 7):
            l("#58222731", 52, joint, wrist)
            l("#58222736", 44, joint, wrist)


def handset(x, y, roll, depth):
    """One 64 x 124 phone. Rotate in its own plane before pitching onto the counter."""
    with at(x, y, 1, sy=depth), at(a=roll):
        # Origin lies at the lower third, where the fingers grip.
        rr(-32, -94, 64, 124, 10, "#1d2631", "#171828", 2.4)
        rr(-29, -92, 60, 119, 9, grad(-29, -69, 29, 25, "#6c8095", "#435771", "#35465a"), "#253548", 1.6)
        l("#b6cde1", 1.3, (-26, 14), (-26, -80), (-25, -88, -19, -89, -13, -89))
        rr(3, -87, 23, 38, 7, "#374456", "#162331", 1.4)
        for j in (0, 1):
            o(15, -77 + j * 17, 6.9, 6.9, "#111824", "#b4c3cb", 1.4)
            o(13, -79 + j * 17, 2.3, 2.3, "#547f9e")
            o(16, -81 + j * 17, 0.9, 0.9, "#e1f2f6")
        o(-4, -81, 2.8, 2.8, "#f7dc97")
        l("#969fb5", 2, (-31, -53), (-31, -37))
        o(0, -32, 7.5, 7.5, "#7588a0")


def phone_prop(pose):
    x, y = pose.device
    support = art.ease(y, 534, 562) * (1 - art.ease(pose.depth, .28, .68))
    if support:
        o(x + 32, 579, 72, 7, f"#321825{round(66 * support):02x}")
    # Thickness is visible as the handset lies down. Both faces share the same projection.
    if pose.depth < 0.98:
        with at(x, y + (1 - pose.depth) * 10, 1, sy=pose.depth), at(a=pose.roll):
            rr(-32, -94, 64, 124, 10, "#202834", INK, 2)
    handset(x, y, pose.roll, pose.depth)


def grip_thumb(pose):
    # The thumb is on the screen side. Only its outer contour passes the far edge.
    x, y = pose.device
    offset = -16 * (1 - art.ease(pose.depth, 0.3, 0.85))
    with at(x, y, 1, sy=pose.depth), at(a=pose.roll), at(offset - 15 * (1 - pose.grip), pose.tap * 12 - 7):
        p(
            grad(27, 0, 43, 0, "#c87955", "#f5ac78"),
            (11, 20),
            (26, 4, 28, -10, 28, -26),
            (29, -38, 33, -44, 39, -40),
            (46, -36, 40, -24, 39, -18),
            (38, 3, 29, 22, 17, 24),
            edge=INK,
            w=1.8,
        )


# Four points per digit describe the knuckle, proximal joint, last joint and
# fingertip in the plane of the back of the hand. Curled tips tuck behind the
# handle or palm. Each pose has its own thumb, finger lengths and overlap.
REST = (
    ((32, -17), (53, -17), (66, -11), (71, -5)),
    ((34, -6), (58, -5), (71, 2), (77, 9)),
    ((33, 5), (53, 7), (64, 13), (68, 19)),
    ((29, 14), (44, 15), (52, 20), (54, 25)),
)
CUP = (
    ((32, -16), (52, -20), (62, -16), (60, -10)),
    ((35, -5), (55, -9), (64, -5), (63, 2)),
    ((34, 6), (52, 3), (60, 7), (59, 13)),
    ((30, 15), (44, 14), (51, 17), (49, 22)),
)
PHONE = (
    ((32, -17), (51, -20), (64, -18), (72, -14)),
    ((35, -6), (55, -7), (69, -6), (77, -1)),
    ((34, 5), (52, 5), (63, 7), (70, 12)),
    ((29, 14), (44, 15), (53, 18), (56, 22)),
)
OPEN = (
    ((34, -18), (54, -23), (70, -26), (82, -26)),
    ((37, -6), (60, -8), (77, -7), (90, -5)),
    ((35, 5), (56, 7), (72, 11), (82, 14)),
    ((30, 15), (46, 19), (58, 25), (65, 29)),
)
POINT = (
    ((34, -17), (56, -19), (71, -18), (83, -16)),
    ((36, -4), (52, -5), (57, 0), (53, 6)),
    ((34, 7), (49, 6), (54, 12), (49, 17)),
    ((28, 15), (41, 15), (46, 20), (42, 24)),
)
TWO = (
    ((34, -18), (54, -26), (69, -31), (80, -33)),
    ((36, -5), (58, -3), (74, 1), (86, 5)),
    ((34, 7), (49, 7), (55, 13), (51, 20)),
    ((28, 16), (41, 16), (46, 22), (42, 26)),
)
SCRATCH = (
    ((37, -17), (56, -22), (69, -18), (72, -8)),
    ((39, -5), (60, -9), (73, -4), (74, 7)),
    ((37, 7), (53, 6), (62, 11), (60, 20)),
    ((32, 17), (45, 17), (51, 22), (47, 28)),
)


def blend_fingers(man, pose):
    shapes = [(CUP if man else PHONE, pose.grip), (OPEN, pose.opening),
              (TWO, pose.two), (POINT, pose.point), (SCRATCH, pose.scratch)]
    weights = [(shape, w) for shape, w in shapes if w > 0]
    weights.append((REST, 1 - sum(w for _, w in weights)))
    fingers = [
        [tuple(sum(shape[d][j][k] * weight for shape, weight in weights) for k in range(2)) for j in range(4)]
        for d in range(4)
    ]
    if pose.index_curl or pose.scratch_curl:
        # Rotate the two hinges in sequence, preserving both phalanges.
        for i, amount in enumerate((pose.index_curl, pose.scratch_curl)):
            finger = fingers[i]
            for joint, angle in ((1, .19*amount), (2, .48*amount)):
                x, y = finger[joint]
                for k in range(joint+1, len(finger)):
                    u, v = finger[k][0]-x, finger[k][1]-y
                    finger[k] = x+u*cos(angle)-v*sin(angle), y+u*sin(angle)+v*cos(angle)
    return fingers


def digit(points, index, fold, fill, shadow):
    """Tapered curves, a small pad at the tip and a crease on bent joints."""
    sizes = (6.75, 7.15, 6.35, 4.95)
    w = sizes[index]
    # Local axes follow each joint bisector so bent fingers keep their thickness.
    edges = []
    for i, (x, y) in enumerate(points):
        a, b = points[max(i - 1, 0)], points[min(i + 1, 3)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = hypot(dx, dy)
        u, v = dx / length, dy / length
        radius = w * (1.09, 0.98, 0.79, 0.67)[i]
        edges.append(((x + radius * v, y - radius * u), (x - radius * v, y + radius * u)))
    (a, h), (b, g), (c, f), (d, e) = edges
    x, y = points[-1]
    tip = (d[0] + u * w * 0.77, d[1] + v * w * 0.77, e[0] + u * w * 0.77, e[1] + v * w * 0.77, *e)

    # Keep the outer edge tangent through all three phalanges.
    def arc(q, r, s):
        return (
            tuple(q[k] + (r[k] - q[k]) * 0.5 for k in (0, 1))
            + tuple(s[k] + (r[k] - s[k]) * 0.82 for k in (0, 1))
            + tuple(s)
        )

    outline = [a, arc(a, b, c), (*c, *d), tip, arc(e, f, g), (*g, *h)]
    p(fill, *outline)
    l(INK, 1.65 if index == 0 else 1.45, *outline)
    if fold > 0.01:
        with at(x, y, 1, atan2(v, u)):
            p(
                "#7d371d" + format(round(fold * 80), "02x"),
                (-w, w * 0.55),
                (1, 0.6, 3, 1, 3, -2),
                (4, 2, 0, w * 0.7, -w, w * 0.55),
            )
    hx, hy = points[2][0] - points[0][0], points[2][1] - points[0][1]
    with at(*points[1], 1, atan2(hy, hx)):
        l(shadow, 1.05, (-1.7, -w * 0.68), (0, -2.8, 0.5, -0.8, 0.2, 0.6))
    # Tucked tips turn the nail away and leave only the finger pad visible.
    if fold < 0.92:
        with at(x, y, w / 7, atan2(v, u), sy=w / 7 * (1 - fold)):
            p("#f5bf9d", (-5, -2), (-4.8, -3.4, 0.7, -3.4, 1.8, -1.9), (3, -0.3, 2.4, 1.6, 0, 2.1), (-5, 2.6, -6, 0.4, -5, -2))
            l(shadow, 0.8, (-4.7, 1.9), (-6.2, 1.3, -6, -0.9, -5, -1.8))


def finger_shadow(head, pose):
    """Cast the pads onto the hair only as the hand comes into contact."""
    opacity = art.ease(pose.scratch, .86, 1.)
    if opacity <= 0:
        return
    with at(head.x, head.y, 1, head.angle):
        art.path(*HAIR)
        art.C.clip()
        with at(*head.inverse_point(pose.wrist), 1, pose.angle-head.angle):
            for finger in blend_fingers(True, pose):
                for radius, alpha in ((19, 45), (13, 90)):
                    offset = [(x-3, y+3) for x,y in finger]
                    l("#201327"+f"{round(alpha*opacity):02x}", radius, *offset)


def hand(man, pose):
    skin, shade = ("#e8a06b", "#b66742") if man else ("#f7b682", "#c77a55")
    fingers = blend_fingers(man, pose)
    grip = pose.grip
    tucked = max(pose.two, pose.point, .63*pose.scratch)
    with at(*pose.wrist, 1 if man else 0.96, pose.angle, sy=1 if man else 0.94):
        # Thumb is on the opposite side of the phone. On the cup it rests on
        # the top of the handle, with the thumb pad higher than the knuckles.
        thumb = (1 if man else 1 - grip) * (1 - 0.60 * tucked) * (1 - .36 * pose.scratch)
        if thumb > 0.02:
            with at(8, -6, 1 - 0.39 * tucked, -0.19 * pose.opening, sy=thumb):
                p(
                    grad(0, -26, 0, 0, "#ffca8d", skin, shade),
                    (-4, 0),
                    (6, -7, 10, -18, 23, -20),
                    (30, -21, 38, -23, 45, -25),
                    (54, -28, 60, -22, 54, -17),
                    (51, -13, 44, -13, 38, -11),
                    (29, -6, 23, 2, 6, 5),
                    edge=INK,
                    w=1.75,
                )
                l(shade, 1.1, (28, -19), (30, -18, 30, -15, 31, -14))
                p("#f8c39a", (47, -22), (51, -25, 56, -24, 54, -20), (53, -17, 48, -17, 47, -22))
        # Cover the digit roots with the palm so only the interdigital folds show.
        a, b = fingers[0][0], fingers[3][0]
        palm = [
            (-6, -12.5),
            (9, -11, 19, -21, a[0], a[1] - 7.15),
            (a[0]+9, -18, b[0]+14, 10, b[0] + 1, b[1] + 5.3),
            (16, 22, 7, 11, -6, 12.5),
        ]
        fill = grad(0, -24, 3, 25, "#ffcd9b", skin, skin, shade)
        for i in range(3, -1, -1):
            folded = max(grip if man else 0.35 * grip, pose.two if i > 1 else 0,
                         pose.point if i > 0 else 0,
                         pose.scratch*(.50+.40*(pose.index_curl if i == 0 else pose.scratch_curl)))
            digit(fingers[i], i, folded, fill, shade)
        p(fill, *palm)
        l(INK, 2, *palm[:2])
        l(INK, 2, (b[0] + 1, b[1] + 5.3), palm[-1])
        l("#ffdfa5a8", 1.35, (5, -9), (16, -10, 21, -16, 27, -17))
        l(shade, 1.05, (10, 7), (20, 7, 24, 12, 29, 12))
        if tucked > 0.01:
            # A folded thumb lies diagonally across the base of the closed fingers.
            crease = shade + f"{round(175 * tucked):02x}"
            p(
                "#ffd2a3" + f"{round(155 * tucked):02x}",
                (17, -8), (26, -12, 32, -6, 36, -1), (43, 3, 45, 9, 40, 11),
                (32, 14, 31, 9, 28, 5), (26, 1, 22, -6, 17, -8),
            )
            l(crease, 1.35, (24, -5), (30, 0, 29, 12, 38, 11), (43, 11, 44, 8, 43, 6))
