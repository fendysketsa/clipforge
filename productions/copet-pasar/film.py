"""Salah Langkah di Pasar - renderer animasi 2D (Cairo + FFmpeg)."""
from __future__ import annotations

import bisect
import json
import subprocess
import sys
import time
from bisect import bisect_right
from pathlib import Path

import cairo
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from art import *  # noqa: F401,F403
import art
import story
from story import FPS

HERE = Path(__file__).resolve().parent
AUDIO = HERE / 'audio'
OUTPUT = HERE / 'salah-langkah-di-pasar-2d.mp4'
STILLS = HERE / 'stills'
TOTAL_SECONDS = sum(story.SCENE_SECONDS.values())
TOTAL_FRAMES = int(round(TOTAL_SECONDS * FPS))

TIMELINE = json.loads((AUDIO / 'timeline.json').read_text(encoding='utf-8'))
SCENES = {row['id']: row for row in TIMELINE['scenes']}
_env_file = np.load(AUDIO / 'envelopes.npz')
ENV = {key: _env_file[key] for key in _env_file.files}
_env_file.close()
_vis_file = np.load(AUDIO / 'visemes.npz')
VIS = {key: _vis_file[key] for key in _vis_file.files}
_vis_file.close()
LINES = sorted((row for row in TIMELINE['lines']), key=lambda row: row['start'])
LINE_STARTS = [row['start'] for row in LINES]
SEGMENTS = sorted(
    ((row['start'], row['end'], row['speaker'], row['id']) for row in LINES),
    key=lambda item: item[0])


def active_line(t):
    i = bisect_right(LINE_STARTS, t) - 1
    if i >= 0:
        row = LINES[i]
        if row['start'] <= t < row['end']:
            return row
    return None


def talking(who, t):
    row = active_line(t)
    if row and row['speaker'] == who and who != 'narrator':
        frames = ENV[row['id']]
        idx = min(len(frames) - 1, max(0, int((t - row['start']) * FPS)))
        return float(frames[idx]), True
    return 0.0, False


SHOT_LOCAL = {}
for _scene in TIMELINE['scenes']:
    _base = _scene['start']
    SHOT_LOCAL[_scene['id']] = [(_sh['start'] - _base, _sh['end'] - _base) for _sh in _scene['shots']]


def shot(tl, sid):
    times = SHOT_LOCAL[sid]
    for i, (a, b) in enumerate(times):
        if tl < b - 1e-6:
            u = (tl - a) / max(1e-6, b - a)
            return i, a, b, min(1.0, max(0.0, u))
    i = len(times) - 1
    a, b = times[i]
    return i, a, b, 1.0


def cam2(tl, a, b, cam_a, cam_b, drift=2.0, tg=0.0):
    u = ease(tl, a, b)
    cx = cam_a[0] + (cam_b[0] - cam_a[0]) * u
    cy = cam_a[1] + (cam_b[1] - cam_a[1]) * u
    zoom = cam_a[2] + (cam_b[2] - cam_a[2]) * u
    return cam(cx, cy, zoom, drift, tg)


def talk_emo(who, tg, base='neutral'):
    jaw, on = talking(who, tg)
    return jaw, ('talk' if on and base in ('neutral', 'smile') else base)


# --------------------------------------------------------------- scenes ----
def scene_s1(tl, tg):
    idx, a, b, u = shot(tl, 's1')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(950 + e * 30, 560, 1.0 + e * 0.05, 2.0, tg):
            set_gate(tg)
            mx = -220 + (tg * 165) % 2500
            draw_motorbike(mx, 880, 0.82, 1, True, col='#b83a2e')
            bx = 2050 - (tg * 55) % 2500
            draw_becak(bx, 1000, 0.9, -1)
    elif idx == 1:
        with cam(540, 640 + e * 8, 1.32 + e * 0.06, 1.5, tg):
            set_corridor(tg, extras=5)
            jaw, on = talking('slamet', tg)
            draw_person('slamet', tg, 545, 932, 1.06, 1, act='work', emo='smile', jaw=jaw,
                        look=0.25, props=('veg',), arm_l='work', arm_r='work')
            stall_table(545, 932, 480, 'veg', awning='#c94f3a')
    elif idx == 2:
        with cam(1330, 640 + e * 8, 1.32 + e * 0.05, 1.5, tg):
            set_corridor(tg, extras=5)
            jaw, on = talking('udin', tg)
            draw_person('udin', tg, 1360, 930, 1.0, -1, act='work', emo='smirk', jaw=jaw,
                        look=0.3, arm_l='work', arm_r='work')
            stall_table(1360, 930, 470, 'fruit', awning='#c98a3a')
    elif idx == 3:
        with cam(1230 + e * 20, 640, 1.28 + e * 0.04, 1.5, tg):
            set_corridor(tg, extras=4)
            jawp, _ = talking('pembeli', tg)
            jawu, _ = talking('udin', tg)
            draw_person('pembeli', tg, 1090, 932, 1.0, 1, act='stand', emo='surprised' if talking('pembeli', tg)[1] else 'neutral',
                        jaw=jawp, look=0.35, arm_r='hold', props=('basket',))
            draw_person('udin', tg, 1380, 928, 1.0, -1, act='stand',
                        emo='smile' if jawu > 0.05 else 'smirk', jaw=jawu, look=0.3,
                        arm_r='give' if jawu > 0.05 else 'down', props=('veg',))
            stall_table(1380, 928, 450, 'fruit', awning='#c98a3a')
    elif idx == 4:
        with cam(1000 + e * 40, 630, 1.14 + e * 0.03, 1.6, tg):
            set_corridor(tg, extras=4)
            jawb, _ = talking('bowo', tg)
            jawu, _ = talking('udin', tg)
            draw_person('udin', tg, 1290, 930, 0.99, -1, act='stand', emo='worry' if jawu < 0.05 else 'smile',
                        jaw=jawu, look=-0.3, arm_r='point' if jawu > 0.05 else 'down')
            stall_table(1370, 930, 430, 'fruit', awning='#c98a3a')
            bx = 440 + e * 360
            draw_person('bowo', tg, bx, 955, 1.12, 1, act='walk', emo='firm', jaw=jawb,
                        arm_r='carry_sack', props=('sack',), look=0.2)
    elif idx == 5:
        with cam(860 + e * 200, 590, 1.0, 1.8, tg):
            set_corridor(tg, extras=9, left_kind='veg', right_kind='fruit')
            for i in range(3):
                draw_chicken(420 + i * 420 + (tg * 14 % 300), 1010 + i * 10, tg, i * 1.3, 1.0, 1 if i % 2 else -1)
        if e > 0.72:
            box(-200, -100, 2400, 1300, '1a1222%02x' % int(180 * ease(tl, a + (b - a) * 0.72, b)))
    else:
        with cam(960, 590 + e * 10, 1.0 + e * 0.4, 1.6, tg):
            set_corridor(tg, extras=9)
            box(-200, -100, 2400, 1300, '1a1222%02x' % int(150 * ease(tl, a, a + 0.8)))
        # judul film di awal lorong
    if idx == 0:
        fade = ease(tg, 0.3, 1.1) * (1 - ease(tg, 3.4, 4.6))
        if fade > 0.01:
            box(0, 0, W, H, '120c1a%02x' % int(105 * fade))
            text(W / 2 + 4, 86, 'SALAH LANGKAH', 96, '#120e1a%02x' % int(160 * fade))
            text(W / 2, 82, 'SALAH LANGKAH', 96, 'fff8e8%02x' % int(255 * fade))
            text(W / 2 + 4, 170, 'DI PASAR', 96, '#120e1a%02x' % int(160 * fade))
            text(W / 2, 166, 'DI PASAR', 96, 'ffd98a%02x' % int(255 * fade))
            line('ffd98a%02x' % int(200 * fade), 3, (W / 2 - 180, 200), (W / 2 + 180, 200))


def scene_s2(tl, tg):
    idx, a, b, u = shot(tl, 's2')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(920, 590, 1.06 + e * 0.03, 1.8, tg):
            set_gate(tg)
            dx = -140 + e * 640
            jaw, on = talking('doni', tg)
            draw_person('doni', tg, dx, 950, 1.06, 1, act='walk', emo='tired', jaw=jaw, look=-0.2,
                        arm_l='down', arm_r='down', phase=tg * 6.2)
            mx = 2050 - (tg * 60) % 2500
            draw_motorbike(mx, 890, 0.85, -1, True, col='#3f6f9a')
    elif idx == 1:
        with cam(620, 640, 1.35 + e * 0.05, 1.5, tg):
            set_gate(tg, crowd=False)
            jawp, _ = talking('penjual', tg)
            jawd, _ = talking('doni', tg)
            draw_person('penjual', tg, 340, 910, 1.03, 1, act='work', emo='smile', jaw=jawp, look=0.3,
                        props=('veg',), arm_l='work', arm_r='work')
            stall_table(330, 900, 430, 'greens', awning='#4f7a8a', cloth='#7a5a3a')
            for sx in (250, 330, 410):
                for k in range(3):
                    oval(sx + sin(tg * 1.3 + k + sx) * 12, 588 - ((tg * 26 + k * 26 + sx) % 90),
                         16 + k * 3, 12 + k * 3, '#fff8e844')
            draw_person('doni', tg, 760, 955, 1.05, -1, act='stand', emo='tired' if jawd < 0.05 else 'worry',
                        jaw=jawd, look=0.4, turn=0.15)
    elif idx == 2:
        with cam(720, 630, 1.62 + e * 0.06, 1.3, tg):
            set_gate(tg, crowd=False)
            jawp, _ = talking('penjual', tg)
            jawd, _ = talking('doni', tg)
            draw_person('penjual', tg, 330, 910, 1.03, 1, act='stand', emo='smile', jaw=jawp, look=0.6,
                        arm_r='give')
            stall_table(330, 900, 400, 'greens', awning='#4f7a8a', cloth='#7a5a3a')
            draw_person('doni', tg, 790, 955, 1.06, -1, act='stand', emo='sad' if jawd < 0.05 else 'worry',
                        jaw=jawd, look=0.3, turn=0.1)
    elif idx == 3:
        with cam(850, 780, 2.45 + e * 0.1, 1.0, tg):
            set_gate(tg, crowd=False)
            draw_person('doni', tg, 790, 955, 1.06, -1, act='stand', emo='sad',
                        arm_r='down', look=0.4)
            # saku celana yang ditarik keluar, kosong
            with at(735, 760, 1, 0.05):
                shape('#e8e0d0', (-20, 0), (22, 2), (16, 38), (-26, 34), edge='#6a5a4a', w=2.2)
                line('#6a5a4a', 2.0, (-14, 8), (12, 10))
                oval(4, 26, 3, 3, '#4a4038')
            jaw, _ = talking('doni', tg)
    elif idx == 4:
        # Doni berjalan menjauh lalu duduk di bangku dekat pintu pasar
        sit = ease(tl, a + 1.3, a + 2.0)
        dx = 780 - ease(tl, a, a + 1.4) * 240
        with cam(690 + e * 30, 620, 1.28 + e * 0.05, 1.4, tg):
            set_gate(tg, crowd=True)
            draw_bench(535, 968, 1.0)
            jaw, _ = talking('doni', tg)
            if tl < a + 1.5:
                draw_person('doni', tg, dx, 962, 1.06, -1, act='walk', emo='sad', jaw=0.0, look=-0.2)
            else:
                draw_person('doni', tg, 545, 962, 1.05, 1, act='sit', emo='sad' if jaw < 0.05 else 'talk',
                            jaw=jaw, look=-0.2, turn=-0.1)
    else:
        with cam(555, 610, 1.72 + e * 0.08, 1.1, tg):
            set_gate(tg, crowd=True)
            draw_bench(535, 968, 1.0)
            jaw, _ = talking('doni', tg)
            draw_person('doni', tg, 545, 962, 1.05, 1, act='sit', emo='worry', jaw=jaw, look=-0.3,
                        turn=-0.15)


def scene_s3(tl, tg):
    idx, a, b, u = shot(tl, 's3')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(1080 - e * 30, 630, 1.1 + e * 0.05, 1.6, tg):
            set_corridor(tg, extras=6)
            draw_person('slamet', tg, 560, 930, 1.04, 1, act='work', emo='smile', look=0.3)
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            sx = 1830 - e * 660
            jaw, on = talking('siti', tg)
            draw_person('siti', tg, sx, 950, 1.04, -1, act='walk', emo='smile', jaw=0.0, look=0.2, props=('bag',))
    elif idx == 1:
        with cam(820, 640, 1.36 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jaws, _ = talking('siti', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 575, 932, 1.06, 1, act='stand', emo='smile', jaw=jawm, look=0.35)
            stall_table(560, 932, 480, 'veg', awning='#c94f3a')
            draw_person('siti', tg, 1030, 948, 1.05, -1, act='stand', emo='neutral' if jaws < 0.05 else 'talk',
                        jaw=jaws, look=0.3, props=('bag',), arm_r='bag')
    elif idx == 2:
        with cam(800 + e * 25, 640, 1.52 + e * 0.04, 1.2, tg):
            set_corridor(tg, extras=5)
            jaws, _ = talking('siti', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 575, 932, 1.06, 1, act='stand', emo='firm' if jawm > 0.05 else 'smile',
                        jaw=jawm, look=0.35, arm_r='work')
            stall_table(560, 932, 480, 'veg', awning='#c94f3a')
            draw_person('siti', tg, 1010, 948, 1.05, -1,
                        act='stand', emo='surprised' if jaws > 0.05 else 'worry', jaw=jaws, look=0.3,
                        props=('bag',), arm_l='point' if jaws > 0.05 else None)
    elif idx == 3:
        with cam(790, 650, 1.46 + e * 0.03, 1.3, tg):
            set_corridor(tg, extras=4)
            jaws, _ = talking('siti', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 575, 932, 1.06, 1, act='work', emo='smile', jaw=jawm, look=0.3)
            stall_table(560, 932, 480, 'veg', awning='#c94f3a')
            draw_person('siti', tg, 990, 948, 1.05, -1, act='stand', emo='smile' if jaws > 0.05 else 'neutral',
                        jaw=jaws, look=0.3, arm_r='pick' if jaws < 0.05 else 'bag', props=('bag',))
    elif idx == 4:
        with cam(790, 760, 2.2 + e * 0.08, 0.9, tg):
            set_corridor(tg, extras=3)
            jawm, _ = talking('slamet', tg)
            jaws, _ = talking('siti', tg)
            draw_person('slamet', tg, 575, 932, 1.06, 1, act='stand', emo='smile', jaw=jawm,
                        arm_r='give' if jawm > 0.05 else 'work', props=('money',), look=0.4)
            stall_table(560, 932, 480, 'veg', awning='#c94f3a')
            draw_person('siti', tg, 1000, 948, 1.05, -1, act='stand', emo='smile', jaw=jaws,
                        arm_r='give' if jaws > 0.05 else 'bag', props=('bag', 'money'), look=0.4)
    elif idx == 5:
        with cam(800, 630, 1.4 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 575, 932, 1.06, 1, act='stand', emo='smile', jaw=jawm, look=0.35,
                        arm_r='point')
            stall_table(560, 932, 480, 'veg', awning='#c94f3a')
            sx = 1010 + ease(tl, a + (b - a) * 0.55, b) * 260
            emo = 'smile' if jaws_talk(tg) else 'neutral'
            draw_person('siti', tg, sx, 948, 1.05, -1, act='stand' if sx < 1050 else 'walk',
                        emo='smile', jaw=talking('siti', tg)[0], look=0.2, props=('bag',), arm_r='bag')
    else:
        with cam(900 + e * 40, 620, 1.16 + e * 0.04, 1.5, tg):
            set_corridor(tg, extras=5)
            draw_person('slamet', tg, 560, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            sx = 990 + e * 420
            draw_person('siti', tg, sx, 946, 1.04, 1, act='walk', emo='smile', props=('bag',), arm_r='bag')
            # Doni mengawasi dari kejauhan (over-the-shoulder di draw_frame)


def jaws_talk(tg):
    return talking('siti', tg)[1]


def scene_s4(tl, tg):
    idx, a, b, u = shot(tl, 's4')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(1130, 620, 1.16 + e * 0.04, 1.6, tg):
            set_corridor(tg, extras=7)
            draw_person('siti', tg, 760 + e * 90, 946, 0.96, 1, act='walk', emo='neutral', props=('bag',), arm_r='bag')
            box(0, 0, W, H, '#1a122226')
    elif idx == 1:
        with cam(1470, 615, 1.78 + e * 0.06, 1.0, tg):
            set_corridor(tg, extras=3)
            jaw, on = talking('doni', tg)
            draw_person('doni', tg, 1460, 955, 1.08, -1, act='stand', emo='worry' if on else 'sad', jaw=jaw,
                        look=-0.35, turn=-0.1, arm_r='hold', arm_l='hold')
    elif idx == 2:
        with cam(820, 640, 1.3 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            draw_person('beggar', tg, 700, 955, 0.95, 1, act='sit', emo='sad', look=0.3, props=('bowl',), arm_r='hold')
            draw_person('pembeli', tg, 850, 940, 1.0, -1, act='stand', emo='smile', look=-0.3,
                        arm_r='give', props=('money',))
            draw_person('doni', tg, 1300, 945, 0.92, -1, act='stand', emo='worry', look=0.3)
    elif idx == 3:
        with cam(900, 640, 1.42 + e * 0.04, 1.3, tg):
            set_spice(tg, crowd=False)
            jaws, _ = talking('siti', tg)
            jawm, _ = talking('marni', tg)
            draw_person('marni', tg, 1080, 905, 1.05, -1, act='stand', emo='smile', jaw=jawm, look=0.35)
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 770, 945, 1.05, 1, act='stand', emo='smile' if jaws > 0.05 else 'neutral',
                        jaw=jaws, look=0.3, props=('bag',), arm_r='bag')
    elif idx == 4:
        with cam(1010, 630, 1.6 + e * 0.05, 1.1, tg):
            set_spice(tg, crowd=False)
            jawm, _ = talking('marni', tg)
            draw_person('marni', tg, 1080, 905, 1.05, -1, act='work', emo='smile', jaw=jawm, look=0.4,
                        arm_l='work', arm_r='work')
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
    elif idx == 5:
        with cam(1420, 620, 1.68 + e * 0.07, 1.2, tg):
            set_corridor(tg, extras=6)
            dx = 1560 - e * 90
            draw_person('doni', tg, dx, 950, 1.08, -1, act='walk', emo='firm', look=-0.3, phase=tg * 4.2)
            draw_person('siti', tg, 780, 948, 0.95, 1, act='stand', emo='neutral', props=('bag',), arm_r='bag')
    else:
        with cam(980 + e * 120, 620, 1.1 + e * 0.04, 1.8, tg):
            set_corridor(tg, extras=8)
            draw_person('marni', tg, 1080, 905, 1.02, -1, act='stand', emo='smile')
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 770, 945, 1.02, 1, act='stand', emo='neutral', props=('bag',), arm_r='bag')
            cx = -280 + e * 1500
            draw_cart(cx, 1010, 0.95, 1, goods=True)
            draw_person('doni', tg, 1500 - e * 90, 955, 1.05, -1, act='walk', emo='firm', look=-0.3, phase=tg * 4)


def plastic_basket(x, y, s=1.0, angle=0.0, col='#d94f3a'):
    with at(x, y, s, angle):
        shape(grad(-34, -44, 34, 0, col, '#8a2c22'), (-36, -46), (36, -46), (28, 0), (-28, 0), edge=INK, w=2.2)
        for i in range(4):
            line('#ffffff33', 2.2, (-30 + i * 16, -42), (-24 + i * 14, -4))
        oval(0, -46, 38, 9, '#e8705a', edge=INK, w=2.0)
        oval(0, -46, 27, 5, '#8a2c22')


def scene_s5(tl, tg):
    idx, a, b, u = shot(tl, 's5')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(1040, 630, 1.2 + e * 0.05, 1.8, tg):
            set_spice(tg, crowd=True)
            draw_person('marni', tg, 1040, 905, 1.04, 1, act='stand', emo='smile', look=-0.2)
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 780, 946, 1.04, 1, act='stand', emo='neutral', props=('bag',), arm_r='bag')
            cx = -300 + e * 1300
            draw_cart(cx, 1010, 0.95, 1, goods=True)
            for k in range(3):
                ex = 420 + k * 190 + sin(tg * 2 + k) * 6
                draw_person(f'extra_a{k}', tg, ex, 965 + k * 8, 0.98, 1, act='walk', cast=art.EXTRA_CASTS[k % len(art.EXTRA_CASTS)],
                            phase=tg * 3.2 + k)
            dx = 1640 - e * 380
            draw_person('doni', tg, dx, 952, 1.08, -1, act='walk', emo='worry', look=-0.35, phase=tg * 4.0)
    elif idx == 1:
        with cam(855 + e * 14, 745, 2.5 + e * 0.08, 0.8, tg):
            set_spice(tg, crowd=False)
            draw_person('marni', tg, 1070, 905, 1.04, 1, act='stand', emo='smile')
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 790, 946, 1.04, 1, act='stand', emo='neutral', props=('bag',), arm_r='bag')
            reach = ease(tl, a + 0.4, a + 1.3)
            draw_person('doni', tg, 1010 + reach * 26, 950, 1.08, -1, act='stand', emo='firm',
                        arm_r='pick', props=('wallet',), look=0.3)
            oval(838, 760, 60, 90, glow(838, 760, 90, '#ffe9a044', '#ffe9a000'))
    elif idx == 2:
        with cam(1320 + e * 60, 640, 1.48 + e * 0.05, 1.5, tg):
            set_corridor(tg, extras=5)
            dx = 1270 + e * 280
            draw_person('doni', tg, dx, 952, 1.08, 1, act='walk', emo='panic', look=0.3, phase=tg * 9.0,
                        arm_r='hold', props=('wallet',))
            draw_person('siti', tg, 760, 946, 0.92, 1, act='stand', emo='neutral', props=('bag',), arm_r='bag')
    elif idx == 3:
        with cam(890, 640, 1.52 + e * 0.05, 1.3, tg):
            set_spice(tg, crowd=False)
            jawm, _ = talking('marni', tg)
            jaws, _ = talking('siti', tg)
            draw_person('marni', tg, 1030, 905, 1.04, 1, act='stand',
                        emo='worry' if jawm > 0.05 else 'surprised', jaw=jawm, look=-0.3, turn=-0.15,
                        arm_r='point' if jawm > 0.05 else 'down')
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 790, 946, 1.04, 1, act='stand',
                        emo='neutral' if jaws < 0.05 else 'worry', jaw=jaws, look=0.35, props=('bag',), arm_r='bag')
    elif idx == 4:
        with cam(800, 650, 1.7 + e * 0.06, 1.1, tg):
            set_spice(tg, crowd=False)
            jaws, _ = talking('siti', tg)
            draw_person('marni', tg, 1050, 905, 1.04, 1, act='stand', emo='worry', look=-0.4, turn=-0.2)
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 790, 946, 1.04, 1, act='stand', emo='panic', jaw=jaws, look=0.4,
                        turn=0.1, arm_l='hold', arm_r='hold', props=('bag',))
    elif idx == 5:
        with cam(950, 640, 1.5 + e * 0.04, 1.3, tg):
            set_spice(tg, crowd=False)
            jawm, _ = talking('marni', tg)
            jaws, _ = talking('siti', tg)
            draw_person('marni', tg, 1040, 905, 1.04, 1, act='stand', emo='angry', jaw=jawm,
                        look=0.4, arm_r='point')
            stall_table(1050, 905, 640, 'spice', awning='#b5452f', cloth='#6a4630')
            draw_person('siti', tg, 790, 946, 1.04, 1, act='stand', emo='panic' if jaws > 0.05 else 'surprised',
                        jaw=jaws, look=0.45, arm_r='point' if jaws < 0.05 else 'bag', props=('bag',))
            dx = 1640
            draw_person('doni', tg, dx, 940, 0.92, -1, act='stand', emo='surprised', look=-0.3)
    elif idx == 6:
        with cam(1120 + e * 80, 625, 1.22 + e * 0.05, 1.8, tg):
            set_corridor(tg, extras=6)
            freeze = ease(tl, a, a + 0.8)
            dx = 1480 + ease(tl, a + 1.5, b) * 420
            draw_person('doni', tg, dx, 950, 1.08, 1, act='stand' if tl < a + 1.5 else 'run',
                        emo='panic', look=-0.4)
            draw_person('siti', tg, 760, 946, 1.0, 1, act='stand', emo='panic', arm_r='point')
            draw_person('marni', tg, 960, 930, 1.0, 1, act='stand', emo='angry', arm_r='point')
    else:
        dx = 860 + e * 560
        with cam(dx + 30, 640, 1.32 + 0.04 * e, 1.8, tg):
            set_corridor(tg, extras=5)
            hit = ease(tl, a + 1.2, a + 1.7)
            plastic_basket(1280 + hit * 60, 960 + hit * 10, 1.0, hit * 1.1)
            if hit < 0.4:
                plastic_basket(1280, 920, 0.95, -0.1)
            draw_person('doni', tg, dx, 950, 1.08, 1, act='run', emo='panic', look=0.25, phase=tg * 12)
            draw_person('pedagang', tg, 1640, 935, 1.02, -1, act='stand', emo='surprised', look=-0.4)


def scene_s6(tl, tg):
    idx, a, b, u = shot(tl, 's6')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(680, 640, 1.42 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            down = ease(tl, a + 0.5, a + 1.4)
            draw_person('bowo', tg, 520, 955, 1.12, 1, act='stand', emo='surprised' if down > 0.4 else 'neutral',
                        arm_r='down' if down > 0.5 else 'carry_sack', props=() if down > 0.5 else ('sack',), look=0.3)
            if down > 0.5:
                with at(690, 962, 1.0, 0.04):
                    draw_prop(None, 'sack', (-70, -30), CAST['bowo'], tg)
            draw_person('udin', tg, 1280, 930, 1.0, -1, act='work', emo='smile')
            stall_table(1320, 930, 430, 'fruit', awning='#c98a3a')
    elif idx == 1:
        with cam(1180, 640, 1.42 + e * 0.05, 1.4, tg):
            set_corridor(tg, extras=4)
            ux = 1250 + e * 260
            draw_person('udin', tg, ux, 950, 1.0, 1, act='run' if ux > 1280 else 'stand', emo='angry', look=0.3)
            draw_person('bowo', tg, 640 + e * 240, 955, 1.12, 1, act='run' if tl > a + 0.8 else 'walk', emo='angry')
            stall_table(1320, 930, 430, 'fruit', awning='#c98a3a')
    elif idx == 2:
        with cam(1090 + e * 110, 630, 1.2 + e * 0.03, 1.8, tg):
            set_corridor(tg, extras=4)
            jawb, _ = talking('bowo', tg)
            jawu, _ = talking('udin', tg)
            dx = 1300 + e * 180
            draw_person('doni', tg, dx, 950, 1.06, 1, act='run', emo='panic', look=0.2, phase=tg * 12)
            draw_person('bowo', tg, 980 + e * 140, 955, 1.12, 1, act='run', emo='angry', jaw=jawb, look=0.3)
            draw_person('udin', tg, 840 + e * 150, 952, 1.0, 1, act='run', emo='angry', jaw=jawu, look=0.3)
    elif idx == 3:
        dx = 760 + e * 520
        with cam(dx + 40, 630, 1.3 + e * 0.04, 1.8, tg):
            set_corridor(tg, extras=6)
            jaw, _ = talking('doni', tg)
            draw_person('doni', tg, dx, 950, 1.08, 1, act='run', emo='panic', jaw=jaw, look=0.25, phase=tg * 12)
            art.dust_puff(dx - 70, 952, (tg * 2.7) % 1, 1.0)
            for k in range(3):
                ex = 380 + k * 320 + sin(tg * 0.8 + k) * 30
                draw_person('extra', tg, ex, 975, 0.96, -1 if k % 2 else 1, act='stand',
                            emo='surprised', cast=art.EXTRA_CASTS[k], look=0.3)
    elif idx == 4:
        with cam(1100, 640, 1.36 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            jawp, _ = talking('pembeli', tg)
            dx = 870 + e * 180
            draw_person('doni', tg, dx, 952, 1.08, 1, act='run', emo='panic', look=0.2, phase=tg * 12)
            draw_person('pembeli', tg, 1260, 950, 1.04, -1, act='stand', emo='surprised' if jawp > 0.05 else 'neutral',
                        jaw=jawp, look=0.4, arm_l='up', arm_r='hold', props=('basket',))
    elif idx == 5:
        with cam(560 + e * 420, 650, 1.38 + e * 0.03, 1.5, tg):
            set_corridor(tg, extras=4)
            jawi, _ = talking('ikan', tg)
            jawu, _ = talking('udin', tg)
            draw_person('ikan', tg, 330, 928, 1.04, 1, act='stand', emo='surprised' if jawi > 0.05 else 'neutral',
                        jaw=jawi, look=0.4)
            stall_table(330, 928, 470, 'fish', awning='#3f6f9a', cloth='#4a5a66')
            ux = 720 + e * 450
            draw_person('udin', tg, ux, 950, 1.0, 1, act='run', emo='angry', jaw=jawu, look=0.3)
            draw_person('doni', tg, ux + 170, 948, 1.06, 1, act='run', emo='panic', look=0.2, phase=tg * 12)
    elif idx == 6:
        dx = 860 + e * 430
        with cam(dx + 60, 635, 1.28 + e * 0.04, 1.8, tg):
            set_corridor(tg, extras=4)
            jawp, _ = talking('pedagang', tg)
            hit = ease(tl, a + 1.1, a + 2.0)
            plastic_basket(1260 + hit * 70, 952 + hit * 14, 1.05, hit * 1.3)
            plastic_basket(1300 + hit * 120, 975 + hit * 10, 0.95, -hit * 0.9, col='#3f6f9a')
            if hit < 0.35:
                plastic_basket(1270, 900, 1.0, 0.0, col='#3f6f9a')
            draw_person('doni', tg, dx, 950, 1.08, 1, act='run', emo='panic', look=0.3, phase=tg * 12)
            draw_person('pedagang', tg, 1600, 935, 1.04, -1, act='stand', emo='angry', jaw=jawp,
                        look=-0.4, arm_r='point')
    elif idx == 7:
        with cam(960, 610, 1.78 + e * 0.05, 1.2, tg):
            set_corridor(tg, extras=3)
            jaw, _ = talking('bowo', tg)
            draw_person('bowo', tg, 960 + 40 * sin(tg * 6), 950, 1.2, 1, act='run', emo='shout' if jaw > 0.05 else 'angry',
                        jaw=jaw, look=0.3, phase=tg * 11.5)
            art.dust_puff(880, 962, (tg * 2.5) % 1, 1.35)
    elif idx == 8:
        with cam(950, 610, 1.86 + e * 0.05, 1.0, tg):
            set_corridor(tg, extras=2)
            draw_person('doni', tg, 960 + 20 * sin(tg * 6), 950, 1.1, 1, act='run', emo='panic',
                        turn=0.5, look=-0.6, phase=tg * 12.5)
            art.dust_puff(900, 960, (tg * 3.0) % 1, 1.25)
            oval(880, 690, 10, 16, '#bfe8f5cc', edge='#7fb8cc', w=1.6)
    elif idx == 9:
        with cam(980, 645, 1.46 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=3)
            jawu, _ = talking('udin', tg)
            jawb, _ = talking('bowo', tg)
            draw_person('udin', tg, 830, 940, 1.0, 1, act='crouch', emo='tired', jaw=jawu,
                        look=0.3, arm_l='hold', arm_r='hold')
            draw_person('bowo', tg, 1170, 950, 1.14, -1, act='stand', emo='firm' if jawb > 0.05 else 'smirk',
                        jaw=jawb, look=-0.3)
            oval(910, 800, 8, 12, '#bfe8f5bb', edge='#7fb8cc', w=1.4)
    elif idx == 10:
        with cam(1060 + e * 80, 620, 1.14 + e * 0.04, 1.7, tg):
            set_corridor(tg, extras=8)
            for k in range(4):
                ex = 420 + k * 260 - e * 120 + sin(tg + k) * 20
                draw_person('extra', tg, ex, 960 + (k % 2) * 20, 0.95, 1, act='run', emo='surprised',
                            cast=art.EXTRA_CASTS[(k + 3) % len(art.EXTRA_CASTS)], phase=tg * 10 + k, seed=k * 1.1)
            draw_person('doni', tg, 1520 + e * 160, 946, 1.0, 1, act='run', emo='panic', phase=tg * 12)
    else:
        with cam(1280, 700 - e * 20, 1.36 + e * 0.12, 1.2, tg):
            set_corridor(tg, extras=3)
            if e < 0.72:
                draw_person('doni', tg, 1120 + e * 260, 950, 1.08, 1, act='run', emo='panic', phase=tg * 12)
            else:
                draw_person('doni', tg, 1370, 956, 1.08, 1, act='stumble', emo='hurt', look=0.2)
                oval(1370, 962, 90, 16, '#3a241c33')
            draw_person('bowo', tg, 700 + e * 260, 955, 1.1, 1, act='run', emo='angry', phase=tg * 11)
            draw_person('udin', tg, 560 + e * 220, 952, 0.98, 1, act='run', emo='tired', phase=tg * 10)
        if tl > a + (b - a) * 0.78:
            box(0, 0, W, H, '1a1222%02x' % int(150 * ease(tl, a + (b - a) * 0.78, b)))


def scene_s7(tl, tg):
    idx, a, b, u = shot(tl, 's7')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(1150, 660, 1.48 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            bx = 850 + e * 240
            draw_person('bowo', tg, bx, 955, 1.14, 1, act='run' if bx < 1040 else 'stand', emo='angry', look=0.3)
            draw_person('doni', tg, 1210, 950, 1.06, -1, act='kneel', emo='hurt', look=0.3)
    elif idx == 1:
        with cam(1150, 650, 1.52 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jawb, _ = talking('bowo', tg)
            jawd, _ = talking('doni', tg)
            draw_person('bowo', tg, 985, 955, 1.14, 1, act='stand', emo='angry', jaw=jawb, look=0.35,
                        arm_r='point', arm_l='down')
            draw_person('doni', tg, 1215, 950, 1.06, -1, act='kneel', emo='plead' if jawd > 0.05 else 'hurt',
                        jaw=jawd, look=0.3, arm_l='up')
    elif idx == 2:
        with cam(1150, 650, 1.56 + e * 0.05, 1.3, tg):
            set_corridor(tg, extras=5)
            jawb, _ = talking('bowo', tg)
            jawd, _ = talking('doni', tg)
            draw_person('bowo', tg, 985, 955, 1.14, 1, act='stand', emo='shout' if jawb > 0.05 else 'angry',
                        jaw=jawb, look=0.35, arm_r='give')
            draw_person('doni', tg, 1215, 950, 1.06, -1, act='kneel', emo='plead', jaw=jawd, look=0.3)
    elif idx == 3:
        with cam(1400, 640, 1.34 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jawu, _ = talking('udin', tg)
            ux = 1640 - e * 80
            draw_person('udin', tg, ux, 948, 1.0, -1, act='crouch' if tl > a + 1.2 else 'walk', emo='tired',
                        jaw=jawu, look=0.4, arm_l='hold', arm_r='hold')
            draw_person('bowo', tg, 1040, 955, 1.1, 1, act='stand', emo='angry', look=0.4)
            draw_person('doni', tg, 1230, 950, 1.04, -1, act='kneel', emo='hurt', look=0.2)
    elif idx == 4:
        with cam(1080, 640, 1.34 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jaww, _ = talking('warga1', tg)
            jaws, _ = talking('siti', tg)
            s1 = 880 - e * 60
            draw_person('warga1', tg, 720, 952, 1.02, 1, act='stand', emo='angry', jaw=jaww, look=0.35,
                        arm_r='point')
            draw_person('marni', tg, s1 - 130, 942, 1.0, 1, act='walk', emo='worry', phase=tg * 6)
            draw_person('siti', tg, s1, 946, 1.04, 1, act='walk' if tl < a + 1.8 else 'stand', emo='worry',
                        jaw=jaws, look=0.3, props=('bag',), arm_r='bag')
            draw_person('bowo', tg, 1080, 955, 1.12, 1, act='stand', emo='angry', look=0.3)
            draw_person('doni', tg, 1250, 950, 1.04, -1, act='kneel', emo='plead', look=0.25)
    elif idx == 5:
        with cam(1160, 650, 1.62 + e * 0.04, 1.2, tg):
            set_corridor(tg, extras=4)
            jawb, _ = talking('bowo', tg)
            draw_person('bowo', tg, 1020, 955, 1.14, 1, act='stand', emo='angry', jaw=jawb, look=0.35, arm_r='give')
            draw_person('doni', tg, 1215, 950, 1.06, -1, act='kneel', emo='sad', look=0.35,
                        arm_r='give' if tl > a + (b - a) * 0.45 else 'down', props=('wallet',))
    elif idx == 6:
        with cam(1210, 640, 1.36 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jaws, _ = talking('siti', tg)
            jaw2, _ = talking('warga2', tg)
            jaw3, _ = talking('warga3', tg)
            draw_person('siti', tg, 900, 948, 1.04, 1, act='stand', emo='worry' if jaws < 0.05 else 'firm',
                        jaw=jaws, look=0.3, arm_r='hold', props=('wallet',), arm_l='bag')
            draw_person('bowo', tg, 1050, 955, 1.12, 1, act='stand', emo='angry', look=0.3)
            draw_person('doni', tg, 1240, 950, 1.04, -1, act='kneel', emo='sad', look=0.3)
            draw_person('warga2', tg, 1450, 952, 1.02, -1, act='stand', emo='angry', jaw=jaw2, look=0.3,
                        arm_r='point')
            draw_person('warga3', tg, 1620, 950, 1.04, -1, act='stand', emo='angry', jaw=jaw3, look=0.3)
            draw_person('udin', tg, 700, 946, 0.98, 1, act='stand', emo='worry', look=0.4)
    else:
        with cam(1210, 630, 1.26 + e * 0.08, 1.6, tg):
            set_corridor(tg, extras=6)
            for k, (ex, ey, sc, cast) in enumerate(((760, 945, 1.0, 'warga1'), (900, 958, 1.0, 'warga2'),
                                                    (1540, 945, 1.02, 'warga3'), (1660, 958, 1.0, 'pedagang'))):
                close = ease(tl, a, b) * (60 if ex < 1210 else -70)
                draw_person(cast, tg, ex + close, ey, sc, 1 if ex < 1210 else -1, act='walk',
                            emo='angry', phase=tg * 5 + k)
            draw_person('bowo', tg, 1020, 955, 1.14, 1, act='stand', emo='angry', look=0.3)
            draw_person('siti', tg, 880, 948, 1.02, 1, act='stand', emo='worry', look=0.3, arm_r='hold', props=('wallet',))
            draw_person('doni', tg, 1230, 950, 1.04, -1, act='crouch', emo='plead', look=0.2, arm_l='shield', arm_r='shield')


def scene_s8(tl, tg):
    idx, a, b, u = shot(tl, 's8')
    e = ease(tl, a, b)
    shake = sin(tg * 17) * 3 if idx in (1, 2, 3, 4) else 0
    if idx == 0:
        with cam(1240, 650 + shake, 1.38 + e * 0.05, 1.5, tg, roll=sin(tg * 7.1) * 0.010):
            set_corridor(tg, extras=6)
            jawb, _ = talking('bowo', tg)
            jawd, _ = talking('doni', tg)
            draw_person('doni', tg, 1190, 950, 1.04, -1, act='crouch', emo='plead' if jawd > 0.05 else 'hurt',
                        jaw=jawd, look=0.25, arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1460, 955, 1.14, -1, act='stand', emo='shout' if jawb > 0.05 else 'angry',
                        jaw=jawb, look=-0.35, arm_r='point')
            draw_person('siti', tg, 820, 946, 1.02, 1, act='stand', emo='worry', look=0.35, arm_r='hold', props=('wallet',))
            draw_person('udin', tg, 980, 948, 0.98, 1, act='stand', emo='worry', look=0.35, arm_l='give')
            draw_person('warga1', tg, 900, 950, 1.0, 1, act='stand', emo='angry', look=0.3)
            draw_person('warga2', tg, 1600, 950, 1.0, -1, act='stand', emo='angry', look=-0.3)
            draw_person('warga3', tg, 1710, 945, 1.0, -1, act='walk', emo='angry', look=-0.3, phase=tg * 4)
    elif idx == 1:
        with cam(1130, 650 + shake, 1.46 + e * 0.04, 1.6, tg, roll=sin(tg * 8.3) * 0.013):
            set_corridor(tg, extras=5)
            jaw, _ = talking('warga1', tg)
            sway = sin(tg * 6) * 8
            draw_person('warga1', tg, 1020 + sway, 950, 1.04, 1, act='stand', emo='shout' if jaw > 0.05 else 'angry',
                        jaw=jaw, look=0.3, arm_r='give')
            draw_person('warga3', tg, 900 - sway, 955, 1.0, 1, act='stand', emo='angry', look=0.3, arm_r='point')
            for k in range(2):
                ex = 1250 + k * 86 + sin(tg * 5.2 + k * 1.4) * 16
                draw_person(f'extra_b{k}', tg, ex, 965 + k * 8, 1.0, -1, act='stand', emo='angry', look=-0.3,
                            cast=art.EXTRA_CASTS[(k + 3) % len(art.EXTRA_CASTS)],
                            arm_r='up' if k == 0 else 'point', arm_l='give', phase=tg * 7 + k, seed=k * 1.7)
            art.dust_puff(1060, 960, (tg * 1.7) % 1, 1.2)
            draw_person('doni', tg, 1210, 950, 1.04, -1, act='crouch', emo='hurt', look=0.2,
                        arm_l='shield', arm_r='shield')
            draw_person('udin', tg, 1450, 948, 0.98, -1, act='stand', emo='panic', look=-0.35, arm_r='give')
    elif idx == 2:
        with cam(1290, 645 + shake, 1.5 + e * 0.04, 1.6, tg, roll=sin(tg * 7.7 + 1) * 0.012):
            set_corridor(tg, extras=5)
            jaw, _ = talking('warga2', tg)
            draw_person('warga2', tg, 1410, 950, 1.02, -1, act='stand', emo='shout' if jaw > 0.05 else 'angry',
                        jaw=jaw, look=-0.3, arm_r='point')
            draw_person('warga3', tg, 1540, 952, 1.0, -1, act='stand', emo='angry', look=-0.3)
            wv = sin(tg * 5.5) * 18
            draw_person('extra_c0', tg, 1270 + wv, 960, 1.0, -1, act='stand', emo='angry', look=-0.3,
                        cast=art.EXTRA_CASTS[5], arm_r='up', seed=2.1)
            draw_person('extra_c1', tg, 1480 - wv, 958, 1.0, -1, act='stand', emo='angry', look=-0.3,
                        cast=art.EXTRA_CASTS[6], arm_r='point', seed=3.4)
            art.dust_puff(1180, 970, (tg * 1.9) % 1, 1.3)
            draw_person('doni', tg, 1190, 950, 1.04, -1, act='crouch', emo='hurt', look=0.2,
                        arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1330, 955, 1.14, -1, act='stand', emo='angry', look=-0.4)
    elif idx == 3:
        with cam(1460, 645, 1.46 + e * 0.04, 1.5, tg, roll=sin(tg * 6.9) * 0.009):
            set_corridor(tg, extras=5)
            jaw, _ = talking('udin', tg)
            draw_person('udin', tg, 1560, 948, 1.0, -1, act='stand', emo='panic', jaw=jaw, look=-0.3,
                        arm_l='give', arm_r='give')
            draw_person('warga2', tg, 1400, 950, 1.0, -1, act='stand', emo='angry', look=0.2)
            draw_person('warga3', tg, 1680, 950, 1.0, -1, act='stand', emo='angry', look=-0.3, arm_r='give')
            draw_person('bowo', tg, 1290, 955, 1.12, -1, act='stand', emo='angry', look=-0.3)
    elif idx == 4:
        with cam(1410, 635 + shake, 1.58 + e * 0.04, 1.4, tg, roll=sin(tg * 8.1 + 2) * 0.012):
            set_corridor(tg, extras=4)
            jaw, _ = talking('bowo', tg)
            draw_person('bowo', tg, 1470, 955, 1.16, -1, act='stand', emo='shout' if jaw > 0.05 else 'angry',
                        jaw=jaw, look=-0.35, arm_r='point', arm_l='hold')
            draw_person('doni', tg, 1200, 950, 1.02, -1, act='crouch', emo='hurt', look=0.2,
                        arm_l='shield', arm_r='shield')
            draw_person('udin', tg, 1310, 946, 0.96, -1, act='stand', emo='worry', look=-0.3, arm_r='give')
    elif idx == 5:
        with cam(1190, 700 - e * 14, 1.95 + e * 0.08, 1.0, tg):
            set_corridor(tg, extras=2)
            jaw, _ = talking('doni', tg)
            draw_person('doni', tg, 1190 + shake * 0.4, 950, 1.08, -1, act='crouch', emo='plead', jaw=jaw,
                        look=0.15, arm_l='shield', arm_r='shield')
            oval(1170, 720, 12, 20, '#bfe8f5bb', edge='#7fb8cc', w=1.6)
    elif idx == 6:
        with cam(1000, 640, 1.34 + e * 0.04, 1.5, tg):
            set_corridor(tg, extras=6)
            jaw, _ = talking('slamet', tg)
            sx = 560 + e * 470
            draw_person('slamet', tg, sx, 952, 1.08, 1, act='run' if tl < a + (b - a) * 0.72 else 'stand',
                        emo='shout' if jaw > 0.05 else 'stern', jaw=jaw, look=0.3,
                        arm_l='give', arm_r='up')
            draw_person('warga1', tg, 880 - e * 100, 952, 1.0, -1, act='stand', emo='surprised', look=-0.3)
            draw_person('warga3', tg, 1280 + e * 70, 952, 1.0, 1, act='stand', emo='surprised', look=0.3)
            draw_person('doni', tg, 1220, 950, 1.02, -1, act='crouch', emo='plead', look=0.2,
                        arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1470, 955, 1.12, -1, act='stand', emo='angry', look=-0.3)
    elif idx == 7:
        with cam(1250, 640, 1.38 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jaws, _ = talking('slamet', tg)
            jawb, _ = talking('bowo', tg)
            draw_person('slamet', tg, 1050, 952, 1.1, 1, act='stand', emo='stern' if jaws < 0.05 else 'shout',
                        jaw=jaws, look=0.35, arm_r='give', arm_l='hold')
            draw_person('doni', tg, 1215, 950, 1.02, -1, act='crouch', emo='plead', look=0.25,
                        arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1450, 955, 1.14, -1, act='stand', emo='firm' if jawb > 0.05 else 'angry',
                        jaw=jawb, look=-0.35, arm_r='point')
            draw_person('udin', tg, 1600, 946, 0.96, -1, act='stand', emo='worry', look=-0.3)
            draw_person('warga2', tg, 1720, 950, 1.0, -1, act='stand', emo='firm', look=-0.3)
    elif idx == 8:
        with cam(1060, 615, 1.82 + e * 0.06, 1.0, tg):
            set_corridor(tg, extras=3)
            jaw, _ = talking('slamet', tg)
            draw_person('slamet', tg, 1055, 952, 1.12, 1, act='stand', emo='shout' if jaw > 0.05 else 'stern',
                        jaw=jaw, look=0.35, arm_r='give', arm_l='hold')
    elif idx == 9:
        with cam(1000, 640, 1.56 + e * 0.05, 1.2, tg):
            set_corridor(tg, extras=4)
            jaw, _ = talking('siti', tg)
            draw_person('siti', tg, 860, 946, 1.05, 1, act='stand', emo='smile' if jaw > 0.05 else 'worry',
                        jaw=jaw, look=0.35, arm_r='give', arm_l='bag', props=('wallet',))
            draw_person('slamet', tg, 1120, 952, 1.08, -1, act='stand', emo='stern', look=-0.35)
            draw_person('bowo', tg, 1330, 955, 1.1, -1, act='stand', emo='firm', look=-0.3)
    else:
        with cam(1140, 620, 1.22 + e * 0.06, 1.5, tg):
            set_corridor(tg, extras=5)
            jaw, _ = talking('slamet', tg)
            draw_person('slamet', tg, 1055, 952, 1.1, 1, act='stand', emo='firm', jaw=jaw, look=0.3,
                        arm_r='point', arm_l='hold')
            draw_person('doni', tg, 1215, 950, 1.02, -1, act='crouch', emo='sad', look=0.25,
                        arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1460, 955, 1.12, -1, act='stand', emo='firm', look=-0.35)
            draw_person('udin', tg, 1600, 946, 0.96, -1, act='stand', emo='worry', look=-0.3)
            draw_person('siti', tg, 860, 946, 1.02, 1, act='stand', emo='worry', look=0.35, arm_r='hold', props=('wallet',))
            draw_person('warga1', tg, 760, 950, 1.0, 1, act='stand', emo='firm', look=0.3)
            draw_person('warga2', tg, 1710, 950, 1.0, -1, act='stand', emo='firm', look=-0.3)


def scene_s9(tl, tg):
    idx, a, b, u = shot(tl, 's9')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(1020, 630, 1.26 + e * 0.04, 1.6, tg):
            set_corridor(tg, extras=6)
            jaw, _ = talking('joko', tg)
            jx = 440 + e * 460
            draw_person('joko', tg, jx, 952, 1.1, 1, act='walk' if jx < 860 else 'stand',
                        emo='shout' if jaw > 0.05 else 'firm', jaw=jaw, look=0.3,
                        arm_l='give', arm_r='radio', props=('radio',))
            for k in range(4):
                ex = 620 + k * 190 + e * 40
                draw_person(f'extra_j{k}', tg, ex, 965 + (k % 2) * 10, 0.98, 1 if k % 2 else -1, act='stand', emo='surprised',
                            cast=art.EXTRA_CASTS[(k + 4) % len(art.EXTRA_CASTS)], look=0.3, seed=k * 1.3)
            draw_person('doni', tg, 1215, 950, 1.02, -1, act='crouch', emo='hurt', look=0.2,
                        arm_l='shield', arm_r='shield')
            draw_person('bowo', tg, 1450, 955, 1.12, -1, act='stand', emo='angry', look=-0.3)
            draw_person('slamet', tg, 900, 950, 1.04, 1, act='stand', emo='firm', look=0.3)
    elif idx == 1:
        with cam(1230, 640, 1.38 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jawb, _ = talking('bowo', tg)
            jawj, _ = talking('joko', tg)
            draw_person('doni', tg, 1200, 950, 1.02, -1, act='kneel', emo='hurt', look=0.2)
            draw_person('bowo', tg, 1440, 955, 1.12, -1, act='stand', emo='angry', jaw=jawb, look=-0.35,
                        arm_r='point')
            draw_person('joko', tg, 1040, 952, 1.1, 1, act='stand', emo='firm', jaw=jawj, look=0.3,
                        arm_r='give', arm_l='down')
            draw_person('siti', tg, 880, 946, 1.0, 1, act='stand', emo='worry', look=0.35, arm_r='hold', props=('wallet',))
    elif idx == 2:
        with cam(1080, 645, 1.38 + e * 0.05, 1.4, tg):
            set_corridor(tg, extras=5)
            jaw, _ = talking('slamet', tg)
            draw_person('slamet', tg, 860, 950, 1.05, 1, act='stand', emo='firm' if jaw < 0.05 else 'talk',
                        jaw=jaw, look=0.35)
            draw_person('joko', tg, 1050 + e * 60, 952, 1.1, 1, act='walk' if e < 0.7 else 'crouch',
                        emo='firm', look=0.4, arm_r='radio', props=('radio',), arm_l='down')
            draw_person('doni', tg, 1220, 950, 1.02, -1, act='crouch', emo='hurt', look=0.2)
            draw_person('bowo', tg, 1450, 955, 1.12, -1, act='stand', emo='firm', look=-0.3)
    elif idx in (3, 4):
        with cam(1130, 690, 1.68 + e * 0.05, 1.2, tg):
            set_corridor(tg, extras=4)
            jawj, _ = talking('joko', tg)
            jawd, _ = talking('doni', tg)
            draw_person('joko', tg, 1055, 952, 1.1, 1, act='kneel', emo='firm' if jawj < 0.05 else 'talk',
                        jaw=jawj, look=0.35, arm_l='hold', arm_r='work' if jawj < 0.05 else 'give')
            draw_person('doni', tg, 1220, 950, 1.04, -1, act='kneel',
                        emo='hurt' if idx == 4 or jawd < 0.05 else 'worry', jaw=jawd, look=0.3)
            if idx == 4:
                oval(1200, 800, 10, 16, '#bfe8f5bb', edge='#7fb8cc', w=1.5)
    elif idx == 5:
        with cam(1280, 640, 1.38 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            jawj, _ = talking('joko', tg)
            jawu, _ = talking('udin', tg)
            draw_person('joko', tg, 1040, 952, 1.1, 1, act='stand', emo='firm', jaw=jawj, look=0.35, arm_r='point')
            draw_person('doni', tg, 1200, 950, 1.02, -1, act='kneel', emo='hurt', look=0.2)
            ux = 1500 + ease(tl, a + (b - a) * 0.6, b) * 420
            draw_person('udin', tg, ux, 950, 1.0, 1, act='stand' if ux < 1560 else 'run', emo='firm', jaw=jawu,
                        look=0.2, arm_r='give')
            draw_person('bowo', tg, 1380, 952, 1.08, -1, act='stand', emo='firm', look=-0.3)
    elif idx == 6:
        with cam(1000, 640, 1.5 + e * 0.05, 1.3, tg):
            set_corridor(tg, extras=4)
            jawj, _ = talking('joko', tg)
            jaws, _ = talking('siti', tg)
            draw_person('joko', tg, 1060, 952, 1.1, 1, act='stand', emo='firm', jaw=jawj, look=-0.2, arm_r='give')
            draw_person('siti', tg, 880, 946, 1.04, 1, act='stand', emo='smile' if jaws > 0.05 else 'worry', jaw=jaws,
                        look=0.3, arm_r='hold', props=('wallet',))
            draw_person('doni', tg, 1220, 950, 1.0, -1, act='kneel', emo='sad', look=0.25)
    else:
        with cam(1040, 610, 1.18 + e * 0.07, 1.6, tg):
            set_corridor(tg, extras=6)
            jaw, _ = talking('joko', tg)
            draw_person('joko', tg, 1040, 952, 1.1, 1, act='stand', emo='firm' if jaw < 0.05 else 'talk', jaw=jaw,
                        look=-0.1, arm_l='give', arm_r='give')
            draw_person('siti', tg, 880, 946, 1.02, 1, act='stand', emo='worry', look=0.35, arm_r='hold', props=('wallet',))
            draw_person('slamet', tg, 760, 950, 1.04, 1, act='stand', emo='smile', look=0.3)
            draw_person('bowo', tg, 1400, 955, 1.1, -1, act='stand', emo='firm', look=-0.3)
            draw_person('doni', tg, 1200, 950, 1.0, -1, act='kneel', emo='sad', look=0.2)
            for k in range(5):
                ex = 300 + k * 320 + e * (60 if k % 2 else -60)
                draw_person(f'extra_e{k}', tg, ex, 975 + (k % 2) * 12, 0.96, 1 if k % 2 else -1, act='walk',
                            emo='neutral', cast=art.EXTRA_CASTS[(k + 2) % len(art.EXTRA_CASTS)],
                            phase=tg * 5 + k, seed=k * 0.9)


def post_cast(tg, joko_mode='sit', doni_act='sit', doni_emo='sad', arif=None, bowo=None,
              doni_x=900, doni_face=1, arif_x=1200, arif_face=-1, bowo_x=1650, extra_actors=()):
    """Blocking ruang pos keamanan: Bu Siti, Pak Slamet, Doni, Pak Joko."""
    jaws, _ = talking('siti', tg)
    jawm, _ = talking('slamet', tg)
    jawd, _ = talking('doni', tg)
    jawj, _ = talking('joko', tg)
    draw_chair(420, 940, 1.0, 1)
    draw_person('siti', tg, 420, 940, 1.0, 1, act='sit', emo='sad' if jaws < 0.05 else 'talk', jaw=jaws,
                look=0.35, arm_r='hold', props=('wallet',) if tg < 472 else ())
    draw_chair(640, 940, 1.0, 1)
    draw_person('slamet', tg, 640, 940, 1.0, 1, act='sit', emo='firm' if jawm < 0.05 else 'talk', jaw=jawm,
                look=0.35, arm_r='lap')
    draw_chair(doni_x, 940, 1.0, 1)
    draw_person('doni', tg, doni_x, 940, 1.0, doni_face, act=doni_act,
                emo='sad' if (jawd < 0.05 and doni_emo == 'sad') else doni_emo, jaw=jawd, look=0.3,
                turn=0.12 if doni_act == 'sit' else 0.0)
    jx = 1190 if arif else 1310
    draw_chair(jx, 940, 1.0, -1)
    draw_person('joko', tg, jx, 940, 1.04, -1, act=joko_mode, emo='firm' if jawj < 0.05 else 'talk', jaw=jawj,
                look=0.35, arm_r='work' if jawj < 0.05 else 'give')
    if arif:
        jawa, _ = talking('arif', tg)
        draw_person('arif', tg, arif_x, 946, 1.1, arif_face, act='stand', emo='firm' if jawa < 0.05 else 'talk',
                    jaw=jawa, look=0.35, arm_l='down', arm_r='give' if jawa > 0.05 else 'down')
    if bowo:
        jawb, _ = talking('bowo', tg)
        draw_person('bowo', tg, bowo_x, 946, 1.12, -1, act='stand', emo='firm' if jawb < 0.05 else 'talk',
                    jaw=jawb, look=0.3, turn=-0.15)


def scene_s10(tl, tg):
    idx, a, b, u = shot(tl, 's10')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(960, 610 - e * 12, 1.06 + e * 0.05, 1.2, tg):
            set_post(tg)
            post_cast(tg)
    elif idx == 1:
        with cam(1090, 632, 1.42 + e * 0.04, 1.0, tg):
            set_post(tg)
            post_cast(tg)
    elif idx == 2:
        with cam(900, 622, 1.82 + e * 0.06, 0.9, tg):
            set_post(tg)
            jaw, on = talking('doni', tg)
            draw_person('doni', tg, 900, 940, 1.02, 1, act='sit', emo='sad' if not on else 'worry', jaw=jaw,
                        look=0.3, turn=0.12)
    elif idx == 3:
        with cam(1100, 635, 1.44 + e * 0.04, 1.0, tg):
            set_post(tg)
            post_cast(tg)
    elif idx == 4:
        with cam(1300, 625, 1.64 + e * 0.05, 0.8, tg):
            set_post(tg)
            jaw, on = talking('joko', tg)
            draw_person('joko', tg, 1310, 940, 1.06, -1, act='sit', emo='firm' if on else 'neutral', jaw=jaw,
                        look=0.35, arm_r='work', turn=-0.05)
    elif idx == 5:
        with cam(470, 625, 1.68 + e * 0.05, 0.8, tg):
            set_post(tg)
            jaws, _ = talking('siti', tg)
            draw_chair(420, 940, 1.0, 1)
            draw_person('siti', tg, 420, 940, 1.04, 1, act='sit', emo='sad' if jaws < 0.05 else 'worry', jaw=jaws,
                        look=0.35, turn=0.1)
            draw_chair(660, 940, 1.0, 1)
            draw_person('slamet', tg, 660, 940, 1.0, 1, act='sit', emo='sad', look=0.3)
    elif idx == 6:
        with cam(900, 620, 1.86 + e * 0.05, 0.8, tg):
            set_post(tg)
            jaw, on = talking('doni', tg)
            draw_person('doni', tg, 900, 940, 1.04, 1, act='sit', emo='sad' if on else 'sad', jaw=jaw,
                        look=0.35 if on else 0.2, turn=0.1)
    elif idx == 7:
        with cam(770, 635, 1.5 + e * 0.04, 1.0, tg):
            set_post(tg)
            post_cast(tg)
    else:
        with cam(940 + e * 80, 630, 1.44 + e * 0.04, 1.2, tg):
            set_post(tg)
            post_cast(tg)


def scene_s11(tl, tg):
    idx, a, b, u = shot(tl, 's11')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(860, 620, 1.13 + e * 0.04, 1.6, tg):
            set_exterior_post(tg, car=True, drive_away=1 - ease(tl, a, a + (b - a) * 0.65), crowd=True)
            ax = 640 + ease(tl, a + (b - a) * 0.5, b) * 240
            draw_person('arif', tg, ax, 952, 1.08, 1, act='walk' if tl > a + (b - a) * 0.5 else 'stand',
                        emo='firm', look=0.3)
            draw_person('arif', tg, ax + 110, 962, 1.0, 1, act='walk' if tl > a + (b - a) * 0.5 else 'stand',
                        emo='firm', look=0.3, cast=CAST['arif'])
    elif idx == 1:
        with cam(1200, 638, 1.34 + e * 0.04, 1.2, tg):
            set_post(tg)
            ax = 1610 - e * 280
            post_cast(tg, arif=True, arif_x=ax, arif_face=-1)
    elif idx == 2:
        with cam(1030, 642, 1.52 + e * 0.04, 1.0, tg):
            set_post(tg)
            post_cast(tg, arif=True, arif_x=1110, arif_face=-1)
    elif idx == 3:
        with cam(1470, 638, 1.38 + e * 0.04, 1.1, tg):
            set_post(tg)
            post_cast(tg, arif=True, arif_x=1400, arif_face=1, bowo=True, bowo_x=1660)
    elif idx == 4:
        with cam(760, 638, 1.44 + e * 0.04, 1.0, tg):
            set_post(tg)
            post_cast(tg, arif=True, arif_x=1160, arif_face=-1, doni_act='stand', doni_emo='sad', doni_x=870)
    elif idx == 5:
        with cam(1060 + e * 40, 622, 1.22 + e * 0.04, 1.4, tg):
            set_post(tg)
            dx = 900 + e * 520
            ax = dx + 115
            draw_chair(420, 940, 1.0, 1)
            draw_person('siti', tg, 420, 940, 1.0, 1, act='sit', emo='sad', look=0.35)
            draw_chair(640, 940, 1.0, 1)
            draw_person('slamet', tg, 640, 940, 1.0, 1, act='sit', emo='sad', look=0.35)
            draw_chair(1310, 940, 1.0, -1)
            draw_person('joko', tg, 1310, 940, 1.04, -1, act='stand', emo='firm', look=0.35)
            draw_person('arif', tg, ax, 946, 1.08, 1, act='walk', emo='firm', look=0.2)
            draw_person('doni', tg, dx, 946, 1.02, 1, act='walk', emo='sad', look=-0.1, phase=tg * 6)
    else:
        with cam(930, 600, 1.1 + e * 0.04, 1.6, tg):
            set_exterior_post(tg, car=True, drive_away=e, crowd=True)
            draw_person('joko', tg, 1260, 946, 1.02, 1, act='stand', emo='firm', look=-0.3)
            draw_person('slamet', tg, 1380, 950, 1.0, 1, act='stand', emo='smile', look=-0.3)
            draw_person('siti', tg, 1150, 950, 1.0, -1, act='walk', emo='neutral', look=0.2,
                        props=('bag',), phase=tg * 5)


def scene_s12(tl, tg):
    idx, a, b, u = shot(tl, 's12')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(980, 620, 1.13 + e * 0.05, 1.6, tg):
            set_corridor(tg, extras=7)
            draw_person('slamet', tg, 550, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('bowo', tg, 760 + e * 60, 955, 1.12, 1, act='walk', emo='smile',
                        arm_r='hold', props=('basket',), phase=tg * 6)
            draw_person('udin', tg, 1300, 930, 1.0, -1, act='pick' if tl > a + 1 else 'stand', emo='smile',
                        look=0.3)
            stall_table(1330, 930, 430, 'fruit', awning='#c98a3a')
    elif idx == 1:
        with cam(1120, 640, 1.36 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=5)
            jawu, _ = talking('udin', tg)
            jawb, _ = talking('bowo', tg)
            draw_person('bowo', tg, 930, 955, 1.14, 1, act='stand', emo='smirk' if jawb > 0.05 else 'firm',
                        jaw=jawb, look=0.35, arm_r='hold', props=('basket',))
            draw_person('udin', tg, 1320, 938, 1.0, -1, act='stand', emo='smile', jaw=jawu, look=0.3,
                        arm_r='point', arm_l='hold')
            stall_table(1350, 930, 430, 'fruit', awning='#c98a3a')
    elif idx == 2:
        with cam(730, 640, 1.42 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jawm, _ = talking('slamet', tg)
            jawb, _ = talking('bowo', tg)
            draw_person('slamet', tg, 560, 930, 1.05, 1, act='stand', emo='smile' if jawm < 0.05 else 'talk',
                        jaw=jawm, look=0.35, arm_r='work')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('bowo', tg, 840, 950, 1.1, -1, act='stand', emo='sad' if jawb < 0.05 else 'talk',
                        jaw=jawb, look=0.35, arm_r='hold', props=('basket',))
    elif idx == 3:
        with cam(1100, 640, 1.42 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            jawu, _ = talking('udin', tg)
            jawb, _ = talking('bowo', tg)
            draw_person('bowo', tg, 900, 955, 1.12, 1, act='stand', emo='smile' if jawb > 0.05 else 'neutral',
                        jaw=jawb, look=0.35, arm_r='give', props=('basket',))
            draw_person('udin', tg, 1270, 945, 1.0, -1, act='stand', emo='surprised' if jawu > 0.05 else 'smirk',
                        jaw=jawu, look=0.3)
    elif idx == 4:
        with cam(1090, 640, 1.46 + e * 0.04, 1.4, tg):
            set_corridor(tg, extras=4)
            jawu, _ = talking('udin', tg)
            jawb, _ = talking('bowo', tg)
            g = ease(tl, a + (b - a) * 0.78, b)
            draw_person('bowo', tg, 900, 955, 1.13, 1, act='stand', emo='smile' if g > 0.3 else 'firm',
                        jaw=jawb, look=0.35, arm_r='give', props=() if g > 0.4 else ('basket',))
            draw_person('udin', tg, 1230, 942, 1.0, -1, act='stand', emo='smirk' if g < 0.5 else 'smile',
                        jaw=jawu, look=0.3, arm_r='hold' if g > 0.4 else 'down', props=('basket',) if g > 0.4 else ())
            if g > 0.35:
                for k in (0, 1):
                    oval(860 + k * 40, 330 - ((tg * 40 + k * 30) % 60), 8, 4, '#fff8e866')
    elif idx == 5:
        with cam(1120, 640, 1.26 + e * 0.04, 1.6, tg):
            set_corridor(tg, extras=5)
            jaws, _ = talking('siti', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 560, 930, 1.04, 1, act='stand', emo='smile', jaw=jawm, look=0.35)
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            sx = 1760 - e * 580
            draw_person('siti', tg, sx, 948, 1.04, -1, act='walk', emo='smile' if jaws > 0.05 else 'neutral',
                        jaw=jaws, look=0.25, props=('bag',), arm_r='bag')
            draw_person('udin', tg, 1300, 935, 1.0, -1, act='stand', emo='smile', look=-0.3)
            stall_table(1340, 930, 420, 'fruit', awning='#c98a3a')
            draw_person('bowo', tg, 880, 952, 1.1, -1, act='stand', emo='smile', look=-0.3)
    else:
        with cam(960, 600 - e * 16, 1.16 - e * 0.08, 1.7, tg):
            set_corridor(tg, extras=7)
            draw_person('slamet', tg, 560, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('bowo', tg, 850, 952, 1.1, 1, act='stand', emo='smile', look=0.3)
            draw_person('udin', tg, 1280, 940, 1.0, -1, act='work', emo='smile')
            stall_table(1330, 930, 430, 'fruit', awning='#c98a3a')
            draw_person('siti', tg, 1120 + e * 150, 948, 1.0, 1, act='walk', emo='smile', props=('bag',), arm_r='bag')


def scene_s13(tl, tg):
    idx, a, b, u = shot(tl, 's13')
    e = ease(tl, a, b)
    if idx == 0:
        with cam(960, 610, 1.09 + e * 0.04, 1.6, tg):
            set_corridor(tg, extras=7)
            draw_person('slamet', tg, 570, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('udin', tg, 1360, 930, 1.0, -1, act='work', emo='smile')
            stall_table(1360, 930, 460, 'fruit', awning='#c98a3a')
            dx = 100 + e * 520
            draw_person('doni', tg, dx, 952, 1.06, 1, act='walk', emo='smile', variant='late', phase=tg * 6)
        cap = ease(tg, a + 0.4, a + 1.0) * (1 - ease(tg, b - 0.8, b - 0.1))
        if cap > 0.02:
            text(96, 168, 'Beberapa bulan kemudian...', 48, 'fff8e8%02x' % int(245 * cap), centered=False)
            line('ffd98a%02x' % int(200 * cap), 2.4, (100, 188), (680, 188))
    elif idx == 1:
        with cam(720, 640, 1.42 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=5)
            jawd, _ = talking('doni', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 570, 930, 1.05, 1, act='work', emo='surprised' if jawm < 0.05 else 'smile',
                        jaw=jawm, look=0.35)
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('doni', tg, 840 + e * 40, 952, 1.06, -1, act='walk' if e < 0.6 else 'stand',
                        emo='smile' if jawd > 0.05 else 'worry', jaw=jawd, variant='late', look=0.35)
    elif idx == 2:
        with cam(720, 640, 1.46 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jawd, _ = talking('doni', tg)
            jawm, _ = talking('slamet', tg)
            draw_person('slamet', tg, 570, 930, 1.05, 1, act='stand', emo='firm' if jawm > 0.05 else 'smile',
                        jaw=jawm, look=0.35)
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('doni', tg, 890, 952, 1.06, -1, act='stand', emo='plead' if jawd > 0.05 else 'worry',
                        jaw=jawd, variant='late', look=0.35, arm_r='give' if jawd > 0.05 else 'down')
    elif idx == 3:
        with cam(900, 620, 1.82 + e * 0.06, 0.9, tg):
            set_corridor(tg, extras=3)
            jaw, on = talking('doni', tg)
            draw_person('doni', tg, 895, 952, 1.08, -1, act='stand', emo='firm' if on else 'sad', jaw=jaw,
                        variant='late', look=0.35)
    elif idx == 4:
        with cam(760, 645, 1.44 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jawm, _ = talking('slamet', tg)
            jawd, _ = talking('doni', tg)
            draw_person('slamet', tg, 570, 930, 1.05, 1, act='stand', emo='smile' if jawm > 0.05 else 'neutral',
                        jaw=jawm, look=0.35, arm_r='point')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            g = ease(tl, a + (b - a) * 0.45, a + (b - a) * 0.7)
            draw_person('doni', tg, 900, 952, 1.06, -1, act='stand' if g < 0.2 else 'walk',
                        emo='smile' if jawd > 0.05 or g > 0.5 else 'firm', jaw=jawd, variant='late',
                        look=0.35, arm_r='pick' if g < 0.3 else 'hold', props=('basket',) if g > 0.45 else ())
            if g > 0.45:
                plastic_basket(1010, 985, 0.9, 0.0, col='#3f6f9a')
    elif idx == 5:
        with cam(1300, 640, 1.48 + e * 0.04, 1.2, tg):
            set_corridor(tg, extras=4)
            jaw, _ = talking('udin', tg)
            draw_person('udin', tg, 1400, 930, 1.02, -1, act='stand', emo='smile', jaw=jaw, look=-0.35,
                        arm_r='point')
            stall_table(1440, 930, 420, 'fruit', awning='#c98a3a')
            draw_person('doni', tg, 1040, 952, 1.02, 1, act='stand', emo='smile', variant='late', look=0.4,
                        props=('basket',))
            draw_person('bowo', tg, 880, 955, 1.08, 1, act='stand', emo='smile', look=0.3)
    elif idx == 6:
        with cam(950, 640, 1.46 + e * 0.04, 1.3, tg):
            set_corridor(tg, extras=4)
            jaw, _ = talking('bowo', tg)
            draw_person('bowo', tg, 1080, 955, 1.12, -1, act='stand', emo='smile', jaw=jaw, look=-0.35,
                        arm_r='give')
            draw_person('doni', tg, 820, 952, 1.06, 1, act='stand', emo='smile', variant='late', look=0.35,
                        arm_r='hold', props=('basket',))
            draw_person('slamet', tg, 620, 930, 1.0, 1, act='work', emo='smile')
            stall_table(580, 930, 440, 'veg', awning='#c94f3a')
    elif idx == 7:
        with cam(960, 600 - e * 30, 1.17 - e * 0.13, 1.7, tg):
            set_corridor(tg, extras=8)
            draw_person('slamet', tg, 570, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            dx = 880 + e * 120
            draw_person('doni', tg, dx, 952, 1.06, 1, act='walk', emo='smile', variant='late',
                        arm_r='hold', props=('basket',), phase=tg * 5.6)
            draw_person('bowo', tg, dx + 150, 955, 1.1, 1, act='walk', emo='smile', look=-0.3, phase=tg * 5.4)
            draw_person('udin', tg, 1360, 935, 1.0, -1, act='work', emo='smile')
            stall_table(1380, 930, 430, 'fruit', awning='#c98a3a')
            draw_person('siti', tg, 1620 - e * 240, 945, 1.0, -1, act='walk', emo='smile',
                        props=('bag',), arm_r='bag', phase=tg * 5)
    elif idx in (8, 9):
        with cam(960, 575, 1.07 - e * 0.04, 1.5, tg):
            set_corridor(tg, extras=8)
            draw_person('slamet', tg, 570, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('doni', tg, 980, 950, 1.04, 1, act='stand', emo='smile', variant='late',
                        arm_r='hold', props=('basket',), look=0.2)
            draw_person('bowo', tg, 1120, 952, 1.08, 1, act='stand', emo='smile', look=-0.2)
            draw_person('udin', tg, 1380, 935, 1.0, -1, act='work', emo='smile')
            stall_table(1400, 930, 430, 'fruit', awning='#c98a3a')
            draw_person('siti', tg, 800, 945, 1.0, 1, act='walk', emo='smile', props=('bag',), arm_r='bag')
        if idx == 9:
            box(0, 0, W, H, '1a1222%02x' % int(60 * e))
    else:
        with cam(960, 572, 1.04, 1.4, tg):
            set_corridor(tg, extras=8)
            draw_person('slamet', tg, 570, 930, 1.04, 1, act='work', emo='smile')
            stall_table(560, 930, 480, 'veg', awning='#c94f3a')
            draw_person('doni', tg, 980, 950, 1.04, 1, act='stand', emo='smile', variant='late',
                        arm_r='hold', props=('basket',), look=0.2)
            draw_person('bowo', tg, 1120, 952, 1.08, 1, act='stand', emo='smile', look=-0.2)
            draw_person('udin', tg, 1380, 935, 1.0, -1, act='work', emo='smile')
            stall_table(1400, 930, 430, 'fruit', awning='#c98a3a')
        dark = ease(tl, a + (b - a) * 0.18, a + (b - a) * 0.5)
        box(0, 0, W, H, '1a1222%02x' % int(222 * dark))
        if dark > 0.35:
            k = ease(tl, a + (b - a) * 0.3, a + (b - a) * 0.55)
            text(W / 2, 430, 'SALAH LANGKAH DI PASAR', 82, 'fff4d8%02x' % int(255 * k))
            line('ffd98a%02x' % int(210 * k), 2.6, (W / 2 - 300, 472), (W / 2 + 300, 472))
            text(W / 2, 540, 'Kesulitan hidup bukan alasan untuk mengambil hak orang lain.', 34,
                 'f5e8d0%02x' % int(235 * k))
            text(W / 2, 590, 'Selama ada kemauan untuk berubah, selalu ada kesempatan kedua.', 34,
                 'f5e8d0%02x' % int(235 * k))
            text(W / 2, 720, 'TAMAT', 58, 'ffd98a%02x' % int(255 * ease(tl, a + (b - a) * 0.55, b - 0.3)))


SCENE_FUNCS = {'s1': scene_s1, 's2': scene_s2, 's3': scene_s3, 's4': scene_s4, 's5': scene_s5,
               's6': scene_s6, 's7': scene_s7, 's8': scene_s8, 's9': scene_s9, 's10': scene_s10,
               's11': scene_s11, 's12': scene_s12, 's13': scene_s13}
SCENE_ORDER = [row['id'] for row in TIMELINE['scenes']]
SCENE_STARTS = [row['start'] for row in TIMELINE['scenes']]


_PAPER = None


def paper_texture():
    """Tekstur kertas/kanvas halus agar gambar tidak terasa vektor datar."""
    global _PAPER
    if _PAPER is None:
        n = 256
        rng = np.random.default_rng(17)
        v = rng.normal(0.0, 1.0, (n, n))
        v = (v + np.roll(v, 1, 0) + np.roll(v, 1, 1) + np.roll(v, -1, 0) + np.roll(v, -1, 1)) / 3.0
        ad = np.clip(v, 0, None) * 12.0
        al = np.clip(-v, 0, None) * 10.0
        arr = np.zeros((n, n, 4), dtype=np.uint8)
        dark = (ad >= al)
        a = np.where(dark, ad, al)
        b = np.where(dark, 30 * a / 255, 242 * a / 255)
        g = np.where(dark, 22 * a / 255, 232 * a / 255)
        r = np.where(dark, 20 * a / 255, 220 * a / 255)
        arr[..., 0] = b.astype(np.uint8)
        arr[..., 1] = g.astype(np.uint8)
        arr[..., 2] = r.astype(np.uint8)
        arr[..., 3] = a.astype(np.uint8)
        surface = cairo.ImageSurface.create_for_data(memoryview(arr), cairo.FORMAT_ARGB32, n, n, n * 4)
        pat = cairo.SurfacePattern(surface)
        pat.set_extend(cairo.EXTEND_REPEAT)
        pat.set_filter(cairo.FILTER_BILINEAR)
        _PAPER = (pat, surface, arr)
    return _PAPER[0]


def draw_paper():
    ctx = C
    ctx.save()
    ctx.scale(2.0, 2.0)
    ctx.set_source(paper_texture())
    ctx.paint()
    ctx.restore()


def draw_vignette():
    box(0, 0, W, 110, grad(0, 0, 0, 110, '#1a122266', '#1a122200'))
    box(0, H - 170, W, 170, grad(0, H - 170, 0, H, '#1a122200', '#1a122277'))
    box(0, 0, 260, H, grad(0, 0, 260, 0, '#1a122244', '#1a122200'))
    box(W - 260, 0, 260, H, grad(W - 260, 0, W, 0, '#1a122200', '#1a122244'))


def draw_subtitle(tg):
    row = active_line(tg)
    if not row:
        return
    rows = wrap(row['text'], 58)
    size = 40 if len(rows) <= 2 else 34
    lh = size + 10
    base = 1012
    top = base - len(rows) * lh - 14
    width = max(320, max(len(r) * size * 0.53 for r in rows) + 80)
    ctx = art.C
    ctx.new_path()
    r = 14
    x0, y0 = W / 2 - width / 2, top
    w0, h0 = width, len(rows) * lh + 22
    ctx.arc(x0 + w0 - r, y0 + r, r, -pi / 2, 0)
    ctx.arc(x0 + w0 - r, y0 + h0 - r, r, 0, pi / 2)
    ctx.arc(x0 + r, y0 + h0 - r, r, pi / 2, pi)
    ctx.arc(x0 + r, y0 + r, r, pi, 3 * pi / 2)
    ctx.close_path()
    ctx.set_source_rgba(0.07, 0.055, 0.10, 0.82)
    ctx.fill()
    for i, line_text in enumerate(rows):
        text(W / 2, top + 40 + i * lh, line_text, size, '#fff6e2', italic=(row['speaker'] == 'narrator'))


def draw_frame(tg):
    global C
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surface)
    art.C = ctx
    C = ctx
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    idx = bisect_right(SCENE_STARTS, tg) - 1
    idx = max(0, min(len(SCENE_ORDER) - 1, idx))
    sid = SCENE_ORDER[idx]
    base = SCENES[sid]['start']
    tl = min(SCENES[sid]['end'] - base - 1e-4, max(0.0, tg - base))
    art.SPEECH = {}
    row = active_line(tg)
    if row and row['speaker'] != 'narrator' and row['id'] in VIS:
        env_frames = ENV[row['id']]
        vis_frames = VIS[row['id']]
        fi = min(len(env_frames) - 1, max(0, int((tg - row['start']) * FPS)))
        art.SPEECH[row['speaker']] = (float(env_frames[fi]), float(vis_frames[0][fi]),
                                      float(vis_frames[1][fi]), float(vis_frames[2][fi]))
    SCENE_FUNCS[sid](tl, tg)
    shot_idx = shot(tl, sid)[0]
    ots = {('s3', 6): ('right', 'cap'), ('s4', 0): ('right', 'cap'),
           ('s10', 2): ('left', 'uniform'), ('s10', 6): ('left', 'uniform')}.get((sid, shot_idx))
    if ots:
        art.ots_silhouette(ots[0], ots[1])
    dur = SCENES[sid]['end'] - base
    if idx > 0 and tl < 0.26:
        box(0, 0, W, H, '#140e1a%02x' % int(185 * (1 - ease(tl, 0, 0.26))))
    if idx < len(SCENE_ORDER) - 1 and tl > dur - 0.26:
        box(0, 0, W, H, '#140e1a%02x' % int(185 * ease(tl, dur - 0.26, dur)))
    draw_paper()
    art.morning_grade(tg)
    draw_vignette()
    draw_subtitle(tg)
    if tg < 0.7:
        box(0, 0, W, H, '#120e1a%02x' % int(255 * (1 - ease(tg, 0, 0.7))))
    if tg > TOTAL_SECONDS - 0.9:
        box(0, 0, W, H, '#120e1a%02x' % int(255 * ease(tg, TOTAL_SECONDS - 0.9, TOTAL_SECONDS)))
    surface.flush()
    return surface


def render_chunk(job):
    index, start, end, target = job
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-s', f'{W}x{H}', '-pix_fmt', 'bgr0',
           '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast',
           '-crf', '15', '-pix_fmt', 'yuv420p', '-g', '48', target]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for frame in range(start, end):
            encoder.stdin.write(draw_frame(frame / FPS).get_data())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError(f'Encoder gagal pada segmen {index}')
    return index, target


def write_stills(times, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, tg in enumerate(times):
        target = folder / f'still-{i:02d}-{tg:05.1f}s.png'
        draw_frame(tg).write_to_png(str(target))
        paths.append(target)
        print('still', target)
    return paths


def render_full(workers=8, out=OUTPUT):
    from multiprocessing import Pool
    segments_dir = HERE / 'segments'
    segments_dir.mkdir(exist_ok=True)
    for old in segments_dir.glob('seg-*.mp4'):
        old.unlink()
    chunk = 480
    jobs = []
    for start in range(0, TOTAL_FRAMES, chunk):
        end = min(TOTAL_FRAMES, start + chunk)
        jobs.append((len(jobs), start, end, str(segments_dir / f'seg-{len(jobs):03d}.mp4')))
    started = time.time()
    results = {}
    with Pool(processes=workers) as pool:
        for index, target in pool.imap_unordered(render_chunk, jobs):
            results[index] = target
            done = len(results)
            if done % 3 == 0 or done == len(jobs):
                print(f'[render] {done}/{len(jobs)} segmen ({time.time() - started:.0f}s)', flush=True)
    listing = segments_dir / 'list.txt'
    listing.write_text(''.join(f"file '{results[i]}'\n" for i in sorted(results)), encoding='utf-8')
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing),
           '-i', str(AUDIO / 'mix.wav'), '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
           '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(out)]
    subprocess.run(cmd, check=True)
    print(f'[render] selesai: {out} dalam {time.time() - started:.0f}s')


def main():
    args = sys.argv[1:]
    if not args or args[0] == 'stills':
        times = [4.0, 18.0, 35.0, 52.0, 75.0, 95.0, 128.0, 150.0, 168.0, 185.0, 215.0, 240.0,
                 265.0, 290.0, 318.0, 340.0, 372.0, 395.0, 420.0, 448.0, 475.0, 492.0, 520.0, 540.0, 570.0, 592.0]
        write_stills(times, STILLS)
    elif args[0] == 'still':
        write_stills([float(x) for x in args[1:]], STILLS)
    elif args[0] == 'render':
        workers = int(args[1]) if len(args) > 1 else 8
        render_full(workers)
    elif args[0] == 'preview':
        start, end = float(args[1]), float(args[2])
        out = args[3]
        with subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-s', f'{W}x{H}',
                               '-pix_fmt', 'bgr0', '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264',
                               '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', out],
                              stdin=subprocess.PIPE) as encoder:
            frame = int(start * FPS)
            last = int(end * FPS)
            while frame < last:
                encoder.stdin.write(draw_frame(frame / FPS).get_data())
                frame += 1
            encoder.stdin.close()
            encoder.wait()
        print('preview', out)
    else:
        raise SystemExit('pemakaian: film.py [stills|still t..|render [workers]|preview start end out.mp4]')


if __name__ == '__main__':
    main()
