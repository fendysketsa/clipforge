"""Rig tiga perempat. Koordinat kepala relatif ke garis mata, tangan di ruang meja."""

import sys
from math import atan2, cos, hypot, pi, sin, tan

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


def eye(x, y, scale, blink, look, down, raise_brow, smile, man):
    height = (1 - blink) * (1 - 0.28 * max(smile, 0))
    with at(x, y, scale):
        p("#90453645", (-23, -7), (-18, -26, 11, -24, 21, -7), (7, -14, -10, -10, -23, -7))
        l("#944c38", 1.4, (-19, -7), (-9, -20, 11, -15, 17, -9))
        path = [
            (-19, 0),
            (-11, -14 * height + 4, 12, -15 * height + 4, 18, 3),
            (10, 4 + 8 * height, -10, 5 + 7 * height, -19, 0),
        ]
        if height > 0.1:
            p("#fff8df", *path, edge=INK, w=1.65)
            with at():
                art.path(*path)
                art.C.clip()
                ix, iy = 4 + 6 * look, 1 + 6 * down
                o(ix, iy, 8.9, 11.5, "#402820", INK, 1.4)
                o(ix, iy + 4, 6, 5, "#915138")
                o(ix, iy - 1, 5.9, 8.2, "#231e23")
                o(ix - 3, iy - 4, 2.45, 2.45, "#fffce7")
                o(ix + 3, iy + 5, 1.1, 1.1, "#ffe9c4")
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


def hair():
    # Temple, sideburn and swept locks.
    p(
        grad(-64, -130, 0, 22, "#a69d92", "#52515b", "#383442"),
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
        edge=INK,
        w=3.3,
    )
    for j in range(6):
        x = -50 + j * 7
        l("#3e3841", 1.65, (x, -56 - j * 3), (x + 10, -90 - j * 7, 55, -119 - j * 6, 78 + j * 3, -66 - j * 4))
        l("#eae1c78c", 2.6, (x + 6, -70 - j * 6), (x + 21, -94 - j * 6, 20, -101 - j * 6, 43, -98 - j * 6))
    for j in range(6):
        l("#36303a", 1.5, (-49 - j * 5, -65), (-70 - j * 6, -58, -56 - j * 6, -23, -58 - j * 5, -6))
        l("#d1c3ab9a", 2, (-47 - j * 6, -81), (-72 - j * 5, -77, -67 - j * 5, -47, -65 - j * 5, -40))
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


def face(man, jaw, vowel, blink, look, down, brow, smile, turn, *, spread=0, scarf_mesh=None, blush=0):
    skin = "#d98a58" if man else "#f1ad78"
    shade = "#ae5940" if man else "#cf7250"
    if not man:
        scarf()
    with at(turn * 7, down * 5):
        chin = 105 + jaw * 6
        profile = [
            (-79, 6),
            (-93, -72, -44, -106, 24, -96),
            (76, -93, 91, -52, 81, -6),
            (92, 32, 77, 55, 75, 69),
            (67, 85, 63, chin, 44, chin),
            (19, chin + 1, -23, 91, -47, 67),
            (-68, 48, -75, 33, -79, 6),
        ]
        p(grad(-57, 47, 73, -29, shade, skin, "#ffcca0" if not man else "#efad78"), *profile, edge=INK, w=3)
        p(
            "#90392743",
            (-64, -3),
            (-55, 55, -6, 85, 26, 94),
            (45, 103, 62, 88, 72, 77),
            (51, 126, 15, 99, -40, 71),
            (-68, 42),
        )
        p("#fff5c828", (-30, 20), (-6, 11, 13, 22, 10, 26), (-17, 31))
        if man:
            if blush > 0:
                o(-19, 31, 21, 8, "#bd5d48" + f"{round(64*blush):02x}")
                o(67, 30, 9, 6, "#bd5d48" + f"{round(50*blush):02x}")
            p(skin, (-61, 4), (-90, -21, -98, 12, -82, 30), (-76, 52, -61, 43, -56, 35), edge=INK, w=2.5)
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
            o(-10, 29, 22, 7, "#e4645236")
            o(72, 27, 9, 6, "#e4645233")
            o(-17, 39, 1.55, 1.55, "#763b36")
        eye(-2, 0, 1.07, blink, look, down, brow, smile, man)
        eye(61, 0, 0.81, blink, look, down, brow * 0.7, smile, man)
        p("#ad523439", (34, -4), (41, 22), (53, 29), (38, 37), (21, 30), (32, 27))
        l("#68332a", 1.95, (36, -5), (37, 13, 42, 18, 51, 25), (53, 30, 45, 31, 42, 34))
        p("#68332a", (24, 32), (25, 27, 32, 30, 34, 34), (28, 32))
        l("#ffdeaa", 2.5, (39, 16), (44, 24))
        # Speech varies the corners, aperture and visibility of teeth independently.
        with at(35, 61, 1 - 0.49 * vowel + .17 * spread, a=0.02):
            w = 23 + 3 * smile
            y = -7 * smile
            hole = jaw * (17 + 7 * vowel)
            if jaw > 0.09:
                outline = [
                    (-w, y),
                    (-10, -hole * 0.36, 9, -hole * 0.44, w, y + 1),
                    (12, hole + 4, -8, hole + 5, -w, y),
                ]
                p("#50242b", *outline, edge=INK, w=2.35)
                with at():
                    art.path(*outline)
                    art.C.clip()
                    if jaw > 0.36:
                        o(-2, hole, 15, hole * 0.48, "#ec8977")
                    if vowel < 0.62:
                        p("#fff5d9", (-w, y - 16), (w, y - 16), (w - 3, y + 3), (8, 4, -9, 5, -w + 3, y + 3))
            else:
                l("#5d2928", 2.7, (-w, y), (-13, 2, 10, 2, w, y + 1))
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
        hair()
    else:
        scarf_outline = [
            (-125, 119),
            (-100, 26, -134, -103, -28, -124),
            (8, -135, 84, -114, 94, -55),
            (79, -78, 43, -81, 29, -76),
            (-33, -60, -57, -18, -36, 40),
            (-12, 89, 44, 110, 81, 118),
            (100, 121, 115, 154, 120, 181),
            (70, 233, -59, 205, -125, 119),
        ]
        p(
            grad(-90, -63, 15, 147, "#3a958a", "#236860", "#163e46"),
            *(scarf_outline if scarf_mesh is None else scarf_mesh(scarf_outline)),
            edge=INK,
            w=2.6,
        )
        l("#98c7ac", 3, (-103, 21), (-122, -91, -30, -154, 56, -103))
        l("#94c7b0", 2, (-30, 55), (-72, -14, -26, -65, 28, -79))
        l("#123c43", 2.3, (-81, -20), (-83, 70, 8, 130, 86, 133))
        p("#183f468a", (-84, 29), (-43, 118, 6, 131, 95, 154), (35, 161, -54, 119, -84, 29))
        l("#529d91", 3, (-100, 53), (-75, 128, -10, 156, 68, 170))
        o(-37, 109, 9, 9, GOLD, INK, 1.6)
        o(-37, 109, 4, 4, "#e6744a")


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
                    with at(x + (y // 39) % 2 * 19, y, 1, pi / 4):
                        for j in range(4):
                            with at(a=j * pi / 2):
                                p("#7b36276b", (0, 0), (-7, -7, -4, -12, 0, -15), (5, -9, 4, -6, 0, 0))
                        o(0, 0, 2, 2, "#ffdf948a")
        if neck_anchors is None:
            p("#be7048", (-41, 49), (43, 75), (45, 131), (35, 189), (-47, 120), edge=INK, w=2.7)
            p("#90432f", (-40, 51), (44, 79), (43, 119), (-39, 79))
            collar_tip, collar_fold = (48, 101), (66, 126)
        else:
            (bx, by), (fx, fy) = neck_anchors
            collar_tip, collar_fold = (46, 113 + 11 * art.ease(fy, 86, 112)), (65, 131)
            neck = [
                (bx, by), (fx, fy),
                (fx - 2, fy + 18, 41, 120, 45, 137),
                (35, 177), (-47, 121),
                (-40, 108, bx + 4, by + 27, bx, by),
            ]
            p(grad(-49, 115, 44, 130, "#a85b41", "#c98156", "#e1a271"), *neck, edge=INK, w=2.4)
            p(grad(fx, fy, fx - 19, fy + 53, "#583328a6", "#75412945", "#75412900"), *neck)
        p("#e89146", (-49, 96), (32, 166), (-14, 147), (-42, 169), (-67, 122), edge=INK)
        p("#e89146", collar_tip, collar_fold, (63, 164), (52, 151), (33, 173), edge=INK)
        l("#6d3726", 2, (33, 167), (36, 332))
        for j in range(3):
            o(43, 190 + j * 53, 4.4, 4.4, "#f8dca4", "#502f23", 1.4)
        p("#b4582c", (-68, 210), (-6, 216), (-6, 268), (-37, 282), (-66, 265), edge="#603025")
        l("#f6af63", 3, (-67, 219), (-8, 225))
    else:
        p("#524049", (-79, 139), (-58, 139), (-44, 242), (-71, 243))
        p("#524049", (80, 123), (99, 134), (109, 254), (77, 255))
        p(grad(0, 230, 0, 342, "#58434a", "#362e3d"), (-71, 226), (113, 215), (146, 335), (-84, 345), edge=INK)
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
            p("#c5784f", (14, 31), (56, 40), (63, 89, 73, 122, 61, 163), (4, 160), edge=INK, w=2.6)
        end = 63 if man else 177
        p(
            grad(3, 0, 66, 3, cloth, "#e6904e" if man else "#ce6343"),
            (-15, -37),
            (31, -40, 52, -22, 60, 15),
            (66, end - 9),
            (7, end),
            edge=INK,
            w=2.7,
        )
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


def arm(man, shoulder, pose, joint=None):
    sx, sy = shoulder
    x, y = pose.wrist
    ex, ey = elbow(shoulder, pose.wrist) if joint is None else joint
    upper = atan2(ey - sy, ex - sx)
    lower = atan2(y - ey, x - ex)
    length = hypot(ex - sx, ey - sy)
    reach = hypot(x - ex, y - ey)
    hem = length * 0.53
    contact = art.ease(ey, 514, 541)
    o(ex + 22, 567, 55, 4 + 2 * contact, "#401923" + f"{round(45 * contact):02x}")
    with at(ex, ey, 1, lower):
        a = upper - lower
        c, s = cos(a), sin(a)
        radius = 24 if man else 22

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
        start = length - hem + 15 if man else length - 32
        outer = [
            upper_edge(start, 32 if man else 35),
            (*upper_edge(start * 0.65, 31), *upper_edge(15, radius + 1), *upper_edge(0, radius)),
            (*upper_edge(-sweep, radius), -sweep, radius, 0, radius),
            (reach * 0.38, radius + 2, *wrist_edge(36, 16), *wrist_edge(5, 12)),
        ]
        inner = [
            wrist_edge(5, -12),
            (*wrist_edge(36, -13), reach * 0.63, -29, bend + 14, -radius),
            (bend + 4, -radius, *upper_edge(bend + 3, -radius), *upper_edge(bend + 15, -radius)),
            (*upper_edge(start * 0.86, -radius - 3), *upper_edge(start, -28 if man else -30)),
        ]
        if man:
            p(grad(55, -30, 55, 27, "#ffc48a", "#e8a06b", "#c87751"), *outer, *inner)
            l(INK, 2.45, *outer)
            l(INK, 2.45, *inner)
            l("#b46748", 1.15, (-4, 17), (4, 19, 13, 18, 18, 19))
            l(
                "#ffdc9f85", 1.5, (bend + 16, -19),
                (reach * 0.59, -23, *wrist_edge(38, -11), *wrist_edge(19, -9)),
            )
        else:
            shoulder_cap = [
                (*upper_edge(length - 13, -36), *upper_edge(length + 14, -33), *upper_edge(length + 25, -20)),
                (*upper_edge(length + 39, -4), *upper_edge(length + 30, 23), *upper_edge(length + 10, 35)),
                (*upper_edge(length, 37), *upper_edge(length - 12, 36), *outer[0]),
            ]
            sleeve = [*outer, *inner, *shoulder_cap]
            p(grad(-68, -48, 38, 38, "#f8986a", "#d97047", "#a44730"), *sleeve)
            l(INK, 2.55, *outer)
            l(INK, 2.55, *inner, *shoulder_cap)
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
            l("#f79962a0", 1.5, (-2, 16), (12, 19, 23, 18, reach * 0.31, 16))
        crease = "#a45940" if man else "#913e2b"
        l(crease, 1.55, (bend + 11, -radius + 3), (bend + 5, -radius + 6, bend - 2, -radius + 10, bend - 9, -radius + 9))
        if not man:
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
    if not man:
        return
    with at(sx, sy, 1, upper):
        sleeve = [
            (-27, -25),
            (-5, -41, 28, -40, hem, -34),
            (hem + 5, -15, hem + 6, 16, hem - 1, 36),
            (34, 41, -13, 50, -34, 23),
            (-40, 12, -42, -7, -36, -17),
            (-32, -22, -29, -24, -27, -25),
        ]
        p(grad(0, -31, 0, 43, "#f4a250", "#d98338", "#913e29"), *sleeve)
        l(INK, 2.55, *sleeve)
        l("#863822", 1.7, (hem - 8, -34), (hem - 4, -12, hem - 5, 12, hem - 10, 37))
        p("#7e312438", (-4, -29), (15, -6, 38, -5, 54, 19), (29, -8, 4, -10, -4, -29))
        l("#913a25", 1.55, (0, -25), (14, -8, 19, -11, 30, -4))
        l("#fcd08d", 1.6, (-32, 17), (-18, 38, 8, 34, 26, 35))
        for i in range(3):
            with at(15 + i * 25, 18 - i % 2 * 31, 0.72, pi / 4):
                for k in range(4):
                    with at(a=k * pi / 2):
                        p("#7b362769", (0, 0), (-7, -7, -4, -12, 0, -15), (5, -9, 4, -6, 0, 0))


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
    if pose.depth < 0.6:
        o(x + 32, 579, 72, 7, "#32182542")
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
    ((30, -15), (45, -18), (53, -13), (50, -4)),
    ((32, -5), (48, -8), (57, -3), (55, 6)),
    ((31, 5), (45, 5), (52, 9), (48, 17)),
    ((27, 13), (39, 14), (44, 18), (39, 23)),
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
    if pose.scratch_curl:
        # Rotate the distal joints without shrinking the fingertips.
        for index, amount in enumerate((pose.scratch_curl**1.55, pose.scratch_curl)):
            digit = fingers[index]
            x, y = digit[-2]
            u, v = digit[-1][0]-x, digit[-1][1]-y
            angle = (.56+.16*index)*amount
            digit[-2] = x-1.6*amount, y+.7*amount
            bx, by = digit[-2]
            digit[-1] = bx+u*cos(angle)-v*sin(angle), by+u*sin(angle)+v*cos(angle)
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
            (37, -18, 41, 10, b[0] + 1, b[1] + 5.3),
            (16, 22, 7, 11, -6, 12.5),
        ]
        fill = grad(0, -24, 3, 25, "#ffcd9b", skin, skin, shade)
        for i in range(3, -1, -1):
            folded = max(grip if man else 0.35 * grip, pose.two if i > 1 else 0,
                         pose.point if i > 0 else 0,
                         pose.scratch*(.82+.12*pose.scratch_curl))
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
