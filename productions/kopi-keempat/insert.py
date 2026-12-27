"""Oyen tertidur di keranjang sepeda."""

from math import sin

from actors import INK, art, at, grad, l, o, p, rr
from village import landscape, living_background, show, wind


def basket(t, *, natural=False):
    with at(-480 - 162 * t, -378, 2.36):
        if natural:
            living_background(t + 46, 0., .58)
        else:
            show(landscape)
    with at(615 + 18 * t, 383 + 5 * sin(t * 14) + 4 * sin(8 * t), 1, 0.013 * sin(7 * t)):
        # Cropped handlebar, brake lever, cable and stem
        l(INK, 37, (-321, 422), (-286, -123), (-229, -198), (-352, -211), (-468, -211))
        l("#98a0a0", 29, (-321, 422), (-286, -123), (-229, -198), (-352, -211), (-468, -211))
        l("#fff6cd", 6, (-310, 300), (-280, -123), (-228, -198))
        rr(-499, -238, 142, 50, 20, "#483132", INK, 4)
        for i in range(12):
            l("#775246", 4, (-488 + i * 11, -231), (-488 + i * 11, -196))
        l(INK, 8, (-369, -206), (-23, -235, 120, 120, -292, 266))
        o(-321, -216, 37, 27, "#f4b147", INK, 4)
        o(-332, -226, 12, 5, "#ffeb9a")
        rr(-252, -62, 568, 165, 65, "#673c2a", INK, 6)
        lift = 1 + 4 * sin(11 * t + 0.25)
        if natural:
            lift += 2.8 * sin(t * 2.6 + .4)
        with at(35, lift, 1 + 0.017 * sin(t * 3)):
            orange = "#e7782e"
            cream = "#fff0cc"
            o(85, 3, 168, 133, grad(61, -120, 96, 51, "#ffbf56", orange), INK, 5)
            for x, y in [(103, -128), (151, -119), (194, -94)]:
                p("#b44c23", (x - 21, y), (x + 6, y + 95), (x + 9, y + 30, x + 16, y + 5), edge="#a74626")
            with at(-77, -42, 1, -0.11 + 0.016 * sin(10 * t)):
                twitch = .13 * sin(19 * t) * art.ease(t, 2, 2.10) * (1 - art.ease(t, 2.40, 2.52))
                for side in (-1, 1):
                    with at(0, 0, side, sy=1, a=twitch):
                        p(
                            orange,
                            (42, -62),
                            (117, -143, 123, -129, 117, -104),
                            (119, -43),
                            (107, 4),
                            edge=INK,
                            w=5,
                        )
                        p("#f59a84", (64, -55), (107, -106), (101, -22))
                o(0, 0, 119, 95, "#f5933d", INK, 5)
                for j in (-1, 0, 1):
                    x = j * 29
                    p("#b74b22", (x - 9, -90 + abs(j) * 4), (x + 12, -90 + abs(j) * 4), (x, -39 + abs(j) * 17))
                p(
                    cream,
                    (-93, 57),
                    (-88, 17, -23, 26, 0, -30),
                    (32, 23, 81, 14, 97, 50),
                    (65, 111, -63, 108, -93, 57),
                )
                for side in (-1, 1):
                    with at(0, 0, side, sy=1):
                        l(INK, 5, (24, 1), (45, 16, 63, 10, 74, -2))
                        l(INK, 3.5, (0, 33), (3, 50, 22, 51, 28, 38))
                        for j in range(3):
                            l("#56372f", 2.5, (60, 28 + j * 8), (144, 12 + j * 24))
                p("#bf5f55", (-12, 22), (1, 19, 17, 21, 12, 26), (0, 35), edge=INK, w=3)
        p("#bb6d36", (-256, 20), (303, 20), (235, 327), (-192, 327), edge=INK, w=6)
        for j in range(13):
            y = 29 + j * 24
            for i in range(10):
                x = -247 + (i + 0.5) * (549 - j * 10) / 10 + j * 5
                rr(x - 23, y, 47 - j * 0.7, 21, 7, ("#d59448", "#ffbe69")[(i + j) % 2], "#794225", 2)
        rr(-272, 7, 596, 44, 18, "#e89b42", INK, 5)
        for i in range(25):
            l("#794124", 3, (-240 + i * 22, 11), (-255 + i * 22, 47))
        for x in (-173, -27):
            o(x, 32, 43, 31, "#fff0cc", INK, 4)
            for j in (-1, 1):
                l("#83533d", 3, (x + j * 11, 43), (x + j * 12, 57))
        with at(260, -16, 1, (0.075 * wind(t, .5) if natural else 0.12 * sin(t * 3))):
            l(INK, 54, (0, 0), (81, 129, 8, 180, 62, 215))
            l("#ed8029", 46, (0, 0), (81, 129, 8, 180, 62, 215))
            l("#fff0cc", 45, (39, 185), (45, 208, 62, 215))
