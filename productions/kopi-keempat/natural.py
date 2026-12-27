"""Kopi Keempat's V5 performance adapter; all distances are in the stage plane."""
from __future__ import annotations

from functools import lru_cache
from math import pi, sin
import sys
from dataclasses import dataclass, replace

from story import DURATION, FPS, H, HERE, N, OUT

sys.path.append(str(HERE.parents[1] / 'backend'))
from animation_rig import Skeleton2D, Transform2D, default_rig
sys.path.append(str(HERE.parent))
from figure_rig import ArmRig
from cinematic.acting import Action, ActingTrack, Beat, Focus, ramp, spring, viseme_track
from performance import coffee
from actors import art, elbow, blend_fingers

SEED = 1842
MUG_HANDLE = (-127., -39.)
MUG_LIP = (-34., -83.)
PALM_GRIP = (58., -4.)
BASE_GRIP = Transform2D(*MUG_HANDLE, -.02).point(PALM_GRIP)


def direction(text):
    text = text.casefold()
    if 'lupa' in text or 'dari tadi' in text:
        return 'embarrassed', 'recover'
    if 'pesanan' in text or 'dua es' in text:
        return 'focused', 'read_order'
    if 'besok' in text or 'dengerin' in text:
        return 'warm', 'reconnect'
    if 'gula' in text or 'putaran' in text or 'keranjang' in text:
        return 'amused', 'tease'
    if '?' in text:
        return 'curious', 'ask'
    if text.endswith('...'):
        return 'concerned', 'interrupt'
    return 'calm', 'explain'


def beats(rows):
    return [Beat(row['actor'], row['start'], row['end'], *direction(row['text'])) for row in rows]


def focus_cues(a):
    return (
        Focus(H, 'cup', 0, 1.25),
        Focus(N, 'phone', 0, 1.1),
        Focus(N, 'phone', a[7] - .27, a[10] - .44),
        Focus(N, 'phone', a[16] - 1.04, a[16] - .30),
        Focus(H, 'cup', a[26] + .06, a[26] + 1.25),
    )


@lru_cache(maxsize=1)
def performance():
    from film import score
    from scipy.io.wavfile import read
    import numpy as np

    rows, anchors, _ = score()
    rate, wav = read(OUT / 'mix.wav')
    mono = np.mean(wav.astype(np.float32), axis=1) / 32768
    mouths = viseme_track(mono, rate, FPS, rows)
    turns = beats(rows)
    targets = focus_cues(anchors)
    return {actor: ActingTrack(actor, peer, turns, targets, seed=SEED)
            for actor, peer in ((H, N), (N, H))}, mouths


@lru_cache(maxsize=2)
def skeleton(actor):
    return Skeleton2D(default_rig(actor), {
        'spine': (-.09, .09), 'chest': (-.1, .1),
        'neck': (-.12, .12), 'head': (-.26, .26),
    })


def upper_body(actor, dx, dy, y, body_angle, tilt, acting, *, shrug=0.):
    pivot = 550 - y
    head_angle = max(-.26, min(.26, tilt - .47 * body_angle))
    pivot_of_skull = (-4., 66.)
    rotated = Transform2D(angle=head_angle).point(pivot_of_skull)
    correction = tuple(a-b for a, b in zip(pivot_of_skull, rotated))
    body = skeleton(actor).forward({
        'root': Transform2D(dx * .25, 550 + dy * .36, body_angle),
        'spine': Transform2D(0., -pivot, .008 * acting.breath),
        'chest': Transform2D(0., .65 * acting.breath, .012 * acting.reaction),
        'neck': Transform2D(dx * .22, dy * .47, -.53 * body_angle),
        'head': Transform2D(correction[0], correction[1], head_angle),
        'shoulder_l': Transform2D(-98. - 4*shrug, 174. - 13*shrug, -.035 * acting.anticipation),
    })
    return body['chest'], body['head'], body['shoulder_l']


def scratch_cue(onset):
    return Action(onset-.56, onset-.45, onset-.42, onset+.61,
                  onset+1.29, onset+2.40, onset+2.65)


def scratch_head(t, cue, head, hand):
    """Move the finger pads in hair space. The wrist follows the curled hand."""
    lift = cue.weight(t)
    release = ramp(t, cue.preparation, cue.approach) * (1-ramp(t, cue.release, cue.recovery))
    if release == 0:
        return hand, None

    phase = (t-cue.contact) / (cue.execution-cue.contact)

    def pull(start, peak, end):
        return ramp(phase, start, peak) * (1-ramp(phase, peak, end))
    # Index leads the middle finger by about one frame. Allow a short
    # rest between the deeper first stroke and its lighter echo.
    index = pull(0, .17, .41) + .78*pull(.48, .65, .90)
    curl = pull(.05, .23, .46) + .80*pull(.54, .72, 1.)
    target = head.point((-77. + 2*curl, -56. + 15*curl))
    angle = head.angle - 1.02 - .075*curl
    pose = replace(hand, grip=hand.grip*(1-release), scratch=lift, scratch_curl=curl, index_curl=index)
    pad = blend_fingers(True, pose)[1][-1]
    offset = Transform2D(angle=angle).point(pad)
    wx, wy = hand.wrist
    retract = ramp(t, cue.execution, cue.release)
    clearance = (54 + 7*retract) * (.35 + lift) * sin(pi*lift)
    return replace(pose,
        wrist=(art.lerp(wx-29*release, target[0]-offset[0], lift)-clearance,
               art.lerp(wy-3*release, target[1]-offset[1], lift)),
        angle=art.lerp(hand.angle, angle, lift) - .34*sin(pi*lift),
    ), target if cue.contact <= t <= cue.execution else None


def scarf_mesh(outline, follow):
    """Skin the vector mesh controls to the forehead and the soft hanging hem."""
    points = [tuple(pair) for segment in outline for pair in zip(segment[::2], segment[1::2])]
    vertices = []
    for x, y in points:
        w = ramp(y, 35, 200)
        vertices.append(((x, y), (('head', 1-w), ('hem', w))))
    rest = {'head': Transform2D(), 'hem': Transform2D(0, 86)}
    pose = {**rest, 'hem': Transform2D(1.7 * follow, 86 + .7 * follow, .011 * follow)}
    deformed = iter(Skeleton2D.deform(vertices, rest, pose))
    return [tuple(value for _ in range(len(segment)//2) for value in next(deformed)) for segment in outline]


ARM = ArmRig(162., 202.)


def solve_arm(shoulder, pose, *, sip=0.):
    # The resting elbow is supported by the table. The two raised poses
    # have different depth and pole directions but share the same skeleton.
    if pose.scratch:
        rest = (31., 537.)
        options = dict(lift=pose.scratch, pole=(-188., 40., 148.), depth=68., arc=96.)
    elif sip:
        rest = (60., 540.)
        options = dict(lift=sip, pole=(-70., 96., 100.), depth=151., arc=12.)
    else:
        rest = pose.wrist
        options = {}
    return ARM.solve(shoulder, pose.wrist, elbow(shoulder, rest), rest, **options)


def sip_cue(a):
    start = a[26]
    return Action(start-.21, start+.06, start+.53, start+1.32, start+1.74, start+2.76, start+3.12)


def phone_cue(a):
    start = a[16] - .32
    return Action(start-1.15, start-.97, start-.81, start, start+.045, start+.57, start+.82)


@dataclass(frozen=True)
class Cup:
    x: float
    y: float
    angle: float
    hand_angle: float
    phase: str

    def point(self, local):
        return Transform2D(self.x, self.y, self.angle).point(local)

    @property
    def wrist(self):
        gx, gy = self.point(BASE_GRIP)
        hx, hy = Transform2D(angle=self.hand_angle).point(PALM_GRIP)
        return gx - hx, gy - hy


def cup(t, a, lips):
    # The first set-down remains the existing tagged ceramic contact. The
    # final sip replaces the former small lift, then parks on the same mark.
    x, y = coffee(t, a) if t < 1 else (187., 579.)
    action = sip_cue(a)
    amount = action.weight(t)
    angle = -.16 * amount
    dx, dy = Transform2D(angle=angle).point(MUG_LIP)
    travel = amount * (.66 + .34 * amount)
    return Cup(x + (lips[0] - dx - x) * travel, y + (lips[1] - dy - y) * amount,
               angle, -.02 + angle - .62 * amount, action.phase(t))


def mix_audio(path):
    """Add only V5's physical contacts to the approved dialogue/master bed."""
    import numpy as np
    from scipy.io.wavfile import read, write
    from scipy.signal import butter, sosfilt
    from film import score

    rate, source = read(OUT / 'mix.wav')
    signal = source.astype(np.float32) / 32768
    _, a, _ = score()
    action = sip_cue(a)
    rng = np.random.default_rng(SEED)
    seconds = DURATION

    def add(at, duration, gain, band, pan, ceramic=False):
        start = round(at * rate)
        length = min(round(duration * rate), round(seconds*rate) - start)
        t = np.arange(length) / rate
        noise = sosfilt(butter(2, band, fs=rate, btype='bandpass', output='sos'), rng.normal(size=length))
        envelope = np.sin(np.pi * t / duration)**2
        target = signal[start:start+length]
        # Let the approved dialogue lead. Smooth the ducking window so the
        # cloth/sip sounds do not pump at individual waveform peaks.
        window = max(1, rate//40)
        power = np.mean(target**2, axis=1)
        smooth = sosfilt(butter(1, 9, fs=rate, output='sos'), power)
        duck = 1 / (1 + 10*np.sqrt(np.maximum(smooth, .00001)))
        sound = noise * envelope
        if ceramic:
            sound += (np.sin(2*np.pi*815*t) + .36*np.sin(2*np.pi*2160*t))*np.exp(-32*t)*np.minimum(1., np.arange(length)/max(1, window//10))
        target += (sound * gain * duck)[:, None] * (1-pan, 1+pan)

    add(action.approach, .53, .015, (170, 1460), -.28)
    add(action.contact + .07, .29, .045, (290, 1750), -.28)
    add(action.release, .30, .045, (160, 2300), -.28, ceramic=True)
    add(a[11] - .24, .24, .009, (420, 2870), -.2)
    add(a[16] + .10, .28, .013, (170, 1580), .25)
    gain = min(1., .98 / float(np.max(np.abs(signal))))
    write(path, rate, np.round(signal * gain * 32767).astype(np.int16))
