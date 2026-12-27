"""Render frame dan master Kopi Keempat. Semua cue terikat ke waktu rekaman."""

import itertools
import json
import sys
from functools import lru_cache
from math import pi, sin

import cairo
import numpy as np
from scipy.io.wavfile import read

from actors import (
    INK,
    arm,
    art,
    at,
    face,
    far_arm,
    finger_shadow,
    grad,
    grip_thumb,
    hand,
    l,
    o,
    p,
    phone_prop,
    scarf_front,
    torso,
)
from insert import basket
from performance import coffee, harun, nisa, pulse
from story import DURATION, FPS, LINES, OUT, H, N
from village import atmosphere, context, counter, landscape, living_background, show, stall, steam
import natural as cinema


@lru_cache(None)
def score():
    rows = json.loads((OUT / "timeline.json").read_text())
    assert [(r["actor"], r["text"]) for r in rows] == [(actor, text) for _, actor, text in LINES]
    sr, wav = read(OUT / "mix.wav")
    assert len(wav) == DURATION * sr
    level = np.sqrt(np.mean((wav.reshape(DURATION * FPS, -1) / 32768.0) ** 2, axis=1))
    envelope = np.convolve(np.clip((level - 0.016) / 0.16, 0, 1), [0.15, 0.7, 0.15], "same")
    return rows, [r["start"] for r in rows], envelope


def cues(t, man):
    rows, _, env = score()
    jaw = vowel = speaking = 0
    for row in rows:
        if row["actor"] != (H if man else N):
            continue
        start, end = row["start"], row["end"]
        speaking = max(speaking, pulse(t, start, end, 0.19, 0.26))
        if start <= t < end:
            u = (t - start) / (end - start)
            sounds = [c for c in row["text"].lower() if c.isalpha()]
            sound = sounds[int(u * len(sounds))]
            jaw = env[int(t * FPS + 0.0001)] * (0.07 if sound in "bmp" else 0.72 if sound in "srt" else 1)
            vowel = 0.8 if sound in "uow" else 0.14
    return jaw, vowel, speaking


def mug(t, cup=None):
    _, a, _ = score()
    x, y = coffee(t, a) if cup is None else (cup.x, cup.y)
    lift = 579 - y
    alpha = 85 if cup is None else round(art.lerp(85, 13, art.ease(lift, 0, 183)))
    o(x, 586, 68, 9 + lift * .035 if cup is not None else 9, f"#341522{alpha:02x}")
    with at(x, y, a=0 if cup is None else cup.angle):
        o(-47, -43, 24, 25, None, INK, 16)
        o(-47, -43, 24, 25, None, "#fff1ce", 10)
        p(
            grad(-42, 0, 43, 0, "#c39a77", "#ffecc1", "#fff9ea"),
            (-45, -86),
            (-39, -5),
            (-31, 8, 30, 8, 39, -5),
            (45, -86),
            edge=INK,
            w=3,
        )
        o(0, -85, 45, 9, "#fff5da", "#23464d", 5)
        o(0, -82, 39, 5, "#472821")
        l("#225761", 4, (-39, -13), (-12, -6, 16, -6, 39, -13))
        for j in range(6):
            with at(2, -46, a=j * pi / 3):
                o(0, 11, 5, 10, "#c84529")
        o(2, -46, 7, 7, "#faba4e")
        if cup is None:
            for j in range(2):
                x = -9 + 18 * j
                for k in range(10):
                    y = -89 - 9 * k

                    def drift(y, x=x, j=j, k=k):
                        return x + sin(2.6 * t + j + y * 0.07) * (4 + k * 0.6)

                    l("#fffbe5" + format(73 - 7 * k, "02x"), 3 + k * 0.5, (drift(y), y), (drift(y - 9), y - 9))
    if cup is not None:
        steam(t, cup)


def actor(t, man, follow_neck=False, *, natural=False, sample_only=False):
    _, a, _ = score()
    jaw, vowel, talk = cues(t, man)
    acting = cup = joint = body = head = cloth = None
    spread = 0.
    shy = glance_back = settle = 0.
    scratch_target = None
    identity, partner = (H, N) if man else (N, H)
    if natural:
        tracks, mouths = cinema.performance()
        acting = tracks[identity].at(t)
        jaw, vowel, spread = map(float, mouths[identity][min(DURATION * FPS - 1, int(t * FPS + 1e-5))])

    def beats(*ids):
        return max(pulse(t, a[i] - 0.04, a[i] + 0.21, 0.3, 0.48) for i in ids)

    def lookat(i, j):
        return pulse(t, a[i] - 0.08, a[j] - 0.29, 0.23, 0.22)

    nod = beats(*([1, 4, 6, 11, 14, 19, 23, 25] if man else [0, 5, 7, 10, 13, 15, 16, 20, 22, 24, 26]))
    reaction = t - (0.18 if man else 0)
    laugh = pulse(reaction, a[23] + 0.77, a[24] - 0.57, 0.18, 0.32) + pulse(
        reaction, a[26] + 1.44, 58.71, 0.18, 0.35
    )
    if man:
        laugh *= 0.56
        nod += 0.62 * pulse(t, a[16] + 0.83, a[16] + 0.92, 0.21, 0.35)
    else:
        nod += 0.62 * pulse(t, a[12] + 1.79, a[12] + 1.97, 0.52, 0.67)

    if man:
        down = (
            0.86 * lookat(6, 7)
            + 0.9 * lookat(11, 13)
            + 0.72 * lookat(15, 16)
            + 0.72 * pulse(t, a[26] + 1.35, a[26] + 1.76)
        )
        down += 0.7 * pulse(t, 0.05, 1.4)
        smile = art.keys(
            t,
            (0, 0.15),
            (a[3], 0.72),
            (a[7], 0.35),
            (a[9], -0.25),
            (a[11], -0.43),
            (a[14], -0.21),
            (a[15] + 0.3, 0.65),
            (a[17], 0.2),
            (a[20], 0.77),
            (a[23], 0.95),
            (a[24], 0.33),
            (a[26] + 1, 1),
        )
        brow = beats(1, 3, 8, 14, 17, 21, 25) - 0.63 * lookat(9, 13)
        lean = 21 * lookat(8, 9) - 19 * lookat(10, 13) + 18 * lookat(17, 23)
        pose = harun(t, a)
    else:
        down = 0.84 * pulse(t, 0, 1.2) + 0.97 * lookat(7, 10) + 0.7 * pulse(t, a[16] - 0.82, a[16] - 0.33)
        smile = art.keys(
            t,
            (0, 0.3),
            (a[5], 1),
            (a[7], 0.03),
            (a[10], 0.25),
            (a[11], -0.15),
            (a[12], -0.4),
            (a[14], 0.02),
            (a[15], 0.9),
            (a[18], 0.48),
            (a[20], 0.08),
            (a[22], 0.98),
            (a[24], 0.44),
            (a[26], 1),
        )
        brow = beats(0, 2, 5, 10, 13, 15, 18, 20, 22, 26) - 0.47 * lookat(8, 9)
        lean = 13 * lookat(7, 10) + 33 * art.ease(t, a[16] - 0.2, a[16] + 0.53)
        pose = nisa(t, a)
    # A glance precedes a turn or reach. The listener watches the prop before looking back.
    glance = (
        pulse(t, a[7] - 0.3, a[8] - 0.56, 0.12, 0.28) + pulse(t, a[16] - 0.95, a[16] - 0.16, 0.13, 0.34)
        if man
        else pulse(t, a[14] + 0.2, a[14] + 1.18, 0.12, 0.25) + pulse(t, a[26] + 0.68, a[26] + 1.01, 0.12, 0.27)
    )
    down = max(down, glance * 0.55)
    blink = 0
    for tick in (
        [1.4, 4.8, 8.2, 12.81, 17.9, 19.9, 22, 24.1, 28, 32.4, 36.5, 39.4, 43, 51.9, 55.06, 58.61]
        if man
        else [2.6, 5.6, 7.9, 12.5, 15.5, 20, 23.7, 26.8, 28.2, 31.6, 34.3, 37.2, 41.4, 44.54, 52.3, 55.5, 58.73]
    ):
        blink = max(blink, pulse(t, tick, tick + 0.034, 0.073, 0.102))
    blink = max(blink, laugh * 0.87)
    phase = 0 if man else 2
    # Weight transfer precedes a reach and outlasts speech. Keep the hips planted.
    if man:
        lean += -12 * pulse(t, a[1], a[2]) + 17 * pulse(t, a[14] + 0.58, a[15] - 0.55, 0.52, 0.84)
        lean += -21 * pulse(t, a[11] - 0.14, a[12] - 0.32, 0.63, 0.82) + 19 * pulse(t, a[24], a[25] + 0.3)
    else:
        lean += -18 * pulse(t, a[5] + 0.22, a[5] + 1.31) + 15 * pulse(t, a[13] + 0.15, a[14] - 0.15)
        lean -= 28 * pulse(t, a[20], a[21], 0.45, 0.68) + 23 * pulse(t, a[25], a[26] - 0.23)
    breath = sin(t * 1.72 + phase) + 0.3 * sin(t * 2.54)
    sip = 0.
    meet_eyes = 0.
    if natural:
        blink = max(acting.blink, .54 * laugh)
        breath = .35 * breath + .85 * acting.breath
        brow += acting.brow * .82
        smile = max(-1., min(1., smile + acting.smile))
        down = max(down, .64 * acting.focus)
        nod += .42 * acting.reaction * (1-.62*acting.focus)
        lean += 5.6 * acting.anticipation - 6.4 * acting.reaction
        if man:
            sip = cinema.sip_cue(a).weight(t)
            laugh *= 1 - .83 * sip
            cue = cinema.scratch_cue(a[11])
            shy = pulse(t, a[11]+.07, cue.execution, .52, 1.05)
            # A brief look back to Nisa leads the hand away from the temple.
            glance_back = pulse(t, cue.execution+.05, cue.execution+.32, .18, .32)
            settle = pulse(t, cue.contact+.17, cue.contact+.24, .33, .44)
            down = art.lerp(down, .58 + .16*settle, shy) - .43*glance_back
            nod *= 1 - .68*shy
            lean = art.lerp(lean, -3.5 - 4.5*settle, shy)
            smile = art.lerp(smile, .21 + .53*cinema.ramp(t, cue.contact-.10, cue.contact+.28), shy)
            brow += .52*shy - .28*settle + .26*glance_back
            blink = max(blink, .18*shy, .96*pulse(t, a[11]+.22, a[11]+.24, .075, .12))
        else:
            hearing = pulse(t, a[12]+.92, a[12]+2.40, .46, .78)
            smile = art.lerp(smile, -.13, .68 * hearing)
            brow -= .16 * hearing
            phone = cinema.phone_cue(a)
            meet_eyes = cinema.ramp(t, phone.contact+.04, a[16]-.02) * (1-cinema.ramp(t, a[17], a[17]+.42))
            lift_head = cinema.ramp(t, phone.contact+.15, a[16]+.18) * (1-cinema.ramp(t, a[17], a[17]+.42))
            down = art.lerp(down, .07, lift_head)
            smile = art.lerp(smile, .46, .57 * lift_head)
    dx = lean + 2 * breath + talk * 4 + nod * 3
    dy = 2.2 * breath + nod * 6 + 5 * down + laugh * 4 * sin(t * 16 + phase)
    tilt = 0.022 * sin(t * 1.41 + phase) + 0.056 * nod + 0.163 * down - 0.058 * brow - 0.0013 * lean
    if follow_neck and not natural:
        tilt -= 0.045 * down
    tilt = tilt*(1-.66*shy) - .095*shy - .033*settle + .04*glance_back
    y = 233 if man else 222
    pivot = 550 - y
    body_angle = lean * 0.0023 + 0.009 * breath
    shoulder = (-98 + dx * 0.25 + (pivot - 176) * body_angle, y + 174 + dy * 0.36 - 98 * body_angle)
    turn = lean / 40 - down
    gaze = 0.73 - 0.81 * down - 0.21 * glance + 0.09 * sin(3.2 * t + phase)
    if natural:
        shrug = (.83*cue.weight(t+.08) + .17*cue.weight(t-.12) + .16*settle) if man else 0.
        body, head, root = cinema.upper_body(identity, dx, dy, y, body_angle, tilt, acting, shrug=shrug)
        shoulder = root.x, root.y
        gaze = art.lerp(gaze, .14 if man else .28, acting.focus * .74)
        if man:
            gaze = art.lerp(art.lerp(gaze, -.46, shy*.95), .88, glance_back)
            lips = head.point((turn * 7 + 40, down * 5 + 64))
            cup = cinema.cup(t, a, lips)
            pose = harun(t, a, cup=cup)
            pose, scratch_target = cinema.scratch_head(t, cue, head, pose)
        else:
            gaze = art.lerp(gaze, .83, meet_eyes)
            lag = cinema.spring(max(0., t - a[16] + .74)) - cinema.spring(max(0., t - a[16] + .33))
            follow = .53 * sin(1.44 * t + 2) + .34 * acting.breath + .72 * lag
            cloth = lambda outline: cinema.scarf_mesh(outline, follow)
        chain = cinema.solve_arm(shoulder, pose, sip=sip)
        joint = chain.elbow
        neck_anchors = None
        if man:
            # Both ends of the upper seam sit *inside* the drawn jaw.
            neck_anchors = [body.inverse_point(head.point((turn * 7 + x, down * 5 + h)))
                            for x, h in ((-39, 44), (39, 58))]
        if sample_only:
            return dict(actor=identity, peer=partner, acting=acting, jaw=jaw, round=vowel, spread=spread,
                        gaze=gaze, blink=blink, brow=brow, smile=smile, head=(head.x, head.y, head.angle), shoulder=shoulder,
                        elbow=joint, chain=chain, neck=neck_anchors, body=body, turn=turn, down=down,
                        pose=pose, cup=cup, lips=lips if man else None, scratch_target=scratch_target)
    with at(313 if man else 962, 0, 1 if man else -1, sy=1):
        if not natural:
            neck_anchors = None
        if follow_neck and not natural:
            # The top follows the jaw; the bottom stays attached to the shirt collar.
            with at(dx, y + dy, 1, tilt), at(turn * 7, down * 5):
                neck_anchors = [art.C.user_to_device(x, y) for x, y in ((-53, 48), (52, 84))]
        with at():
            art.C.rectangle(-260, 0, 560, 549)
            art.C.clip()
            if natural:
                with at(body.x, body.y, 1, body.angle):
                    far_arm(man)
                    torso(man, neck_anchors)
            else:
                with at(dx * 0.25, 550 + dy * 0.36, 1, body_angle), at(0, -pivot):
                    far_arm(man)
                    torso(man, [art.C.device_to_user(*point) for point in neck_anchors] if neck_anchors else None)
        head_x, head_y, head_tilt = (head.x, head.y, head.angle) if natural else (dx, y+dy, tilt)
        with at(head_x, head_y, 1, head_tilt):
            face(man, jaw, vowel, blink, gaze, down, brow, smile, turn,
                 spread=spread, scarf_mesh=cloth, blush=shy,
                 pressure=.62*pose.scratch_curl + .38*pose.index_curl)
        if man:
            if pose.scratch:
                finger_shadow(head, pose)
            arm(True, shoulder, pose, joint, body=body)
            mug(t, cup)
        else:
            support = art.ease(pose.wrist[1], 516, 554) * art.ease(1 - pose.grip, 0, .55)
            if support:
                o(pose.wrist[0] + 40, 573, 46, 6, f"#411922{round(64 * support):02x}")
            if pose.grip > 0:
                grip_thumb(pose)
            phone_prop(pose)

            def cover_shoulder():
                with at(head.x, head.y, 1, head.angle):
                    scarf_front(cloth)

            arm(False, shoulder, pose, joint, shoulder_cover=cover_shoulder if natural else None)
        hand(man, pose)


def shot_plan(*, natural=False):
    _, a, _ = score()
    forget_start, forget_end = a[11] - 0.56, a[12] + 1.38
    # x, y are the optical centre. Each cut keeps the axis of the conversation.
    cuts = [
        (0, 640, 349, 1, 1.045),
        (a[1] - 0.17, 416, 273, 1.52, 1.6),
        (a[2] - 0.12, 864, 275, 1.51, 1.54),
        (a[3] - 0.12, 628, 345, 1.035, 1.09),
        (a[5] - 0.17, 868, 298, 1.54, 1.56),
        (a[6] - 0.13, 632, 351, 1.025, 1.055),
        (a[8] - 0.3, 378, 277, 1.63, 1.67),
        (a[9] - 0.26, 869, 297, 1.59, 1.65),
        (forget_start, 412, 279, 1.51, 1.73),
        (forget_end, 863, 251, 1.64, 1.74),
        (a[14] - 0.35, 641, 350, 1.02, 1.07),
        (a[16] - 1.07, 840, 501, 1.85, 1.84),
        (a[16] + 0.25, 845, 275, 1.62, 1.66),
        (a[17] - 0.3, 633, 342, 1.07, 1.115),
        (a[19] - 0.16, 419, 251, 1.63, 1.68),
        (a[20] - 0.24, 816, 254, 1.62, 1.73),
        (a[21] - 0.10, 0, 0, 1, 1),
        (a[23] - 0.12, 392, 294, 1.53, 1.55),
        (a[24] - 0.71, 638, 335, 1.095, 1.125),
        (a[25] - 0.16, 637, 346, 1.11, 1.01),
        (DURATION, 0, 0, 1, 1),
    ]
    kinds = [
        'establishing', 'close', 'reaction', 'wide', 'medium', 'wide',
        'close', 'reaction', 'close', 'reaction', 'wide', 'insert_phone',
        'medium', 'two_shot', 'close', 'reaction', 'insert_cat',
        'close', 'two_shot', 'two_shot',
    ]
    if natural:
        cuts[0] = (0, 640, 355, 1., 1.032)
        cuts[7] = (cuts[7][0], 861, 302, 1.50, 1.59)
        cuts[8] = (forget_start, 385, 278, 1.49, 1.59)
        cuts[9] = (a[12] + .88, 863, 264, 1.62, 1.70)
        cuts[11] = (cuts[11][0], 858, 497, 1.76, 1.81)
        # See the phone land and the fingers start to release, then see
        # Nisa meet Harun's eyes before she says she's listening.
        cuts[12] = (cinema.phone_cue(a).execution + .15, 852, 266, 1.57, 1.63)
        cuts[17] = (cuts[17][0], 393, 304, 1.51, 1.56)
        cuts[18] = (cuts[18][0], 629, 344, 1.105, 1.035)
        del cuts[19], kinds[19]
    return [(kind, start, end, x, y, z1, z2)
            for kind, ((start, x, y, z1, z2), (end, *_)) in zip(kinds, itertools.pairwise(cuts), strict=True)]


def scene(t, *, natural=False):
    _, a, _ = score()
    for kind, start, end, x, y, z1, z2 in shot_plan(natural=natural):
        if start <= t < end:
            if kind == 'insert_cat':
                basket(t - start, natural=natural)
                return
            # Legacy pans stopped at the dialogue cut, even while the cat
            # cutaway covered the tail of the preceding reaction.
            if kind == 'reaction' and start == a[20] - 0.24 and not natural:
                end = a[23] - .12
            if natural and end == DURATION:
                u = art.ease(t, a[25]-.05, a[26]+2.6)
            else:
                u = art.ease(t, start, end)
            zoom = z1 + (z2 - z1) * u
            break
    x += (2.8 if natural else 5.) * sin(t * .74)
    y += (1.3 if natural else 2.) * sin(t * 1.3)
    with at(640 - x * zoom, 360 - y * zoom, zoom):
        if natural:
            rail_offset = (x - 640) * .012
            if kind == 'insert_phone':
                focus = .34 + .37 * art.ease(t, a[16] - .76, a[16] - .28)
            else:
                focus = .42 if kind in ('close', 'reaction') else .16
            living_background(t, (x - 640) * .105, focus)
            atmosphere(t)
        else:
            rail_offset = 0.
            show(landscape, (x - 640) * .105)
        show(stall, rail_offset)
        show(counter)
        o(306, 565, 162, 12, "#3f162748")
        o(986, 566, 146, 13, "#3f162747")
        actor(t, True, follow_neck=a[11] - .56 <= t < a[12] + 1.38, natural=natural)
        actor(t, False, natural=natural)


def caption(t):
    c = art.C
    for j, row in enumerate(score()[0]):
        if row["start"] - 0.03 <= t < row["end"] + 0.045:
            text = row["text"]
            c.select_font_face("Lato", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            c.set_font_size(35)
            w = c.text_extents(text).width
            c.move_to(640 - w / 2, 673)
            c.text_path(text)
            c.set_source_rgba(0.12, 0.075, 0.095, 0.97)
            c.set_line_width(7)
            c.stroke_preserve()
            c.set_source_rgb(1, 0.991, 0.93)
            c.fill()
            break


def frame(t, width, *, natural=False):
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, width * 9 // 16)
    c = context(surface)
    c.scale(width / 1280, width / 1280)
    scene(t, natural=natural)
    art.box(0, 0, 1280, 720, art.glow(640, 340, 770, "#ffc16800", "#ffca6405", "#46172e47"))
    caption(t)
    return surface


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        frame(float(arg), 1280).write_to_png(str(OUT / f"frame-{arg}.png"))
