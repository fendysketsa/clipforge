"""World-space motion library. Pure Python, shared by Blender and contact QC.

Coordinates are metres, Z up. Feet and props use the same ground plane.
No scene number, LLM coordinates or frame-rate-dependent integration is used.
"""
from __future__ import annotations

import math

TAU = math.tau
SUPPORTED = frozenset({'idle', 'walk', 'run', 'approach', 'ride', 'pedal',
                       'lose_balance', 'fall', 'land', 'sit', 'kneel', 'stand',
                       'help_stand', 'emotional', 'gesture', 'talk', 'reach'})


def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def mul(a, value): return tuple(x * value for x in a)
def length(a): return math.sqrt(sum(x * x for x in a))
def mix(a, b, t): return add(mul(a, 1 - t), mul(b, t))
def smooth(t):
    t = min(1., max(0., t))
    return t * t * t * (10 + t * (-15 + 6 * t))


def ik(root, target, upper, lower, pole=(0., -1., 0.)):
    """Two-bone analytic IK. Report reach error instead of inventing contact."""
    delta = sub(target, root)
    distance = max(1.e-8, length(delta))
    direction = mul(delta, 1 / distance)
    projected = sub(pole, mul(direction, sum(x * y for x, y in zip(pole, direction))))
    if length(projected) < 1.e-6:
        projected = (1., 0., 0.)
    projected = mul(projected, 1 / length(projected))
    reach = min(upper + lower - 1.e-6, max(abs(upper - lower) + 1.e-6, distance))
    along = (upper * upper - lower * lower + reach * reach) / (2 * reach)
    height = math.sqrt(max(0., upper * upper - along * along))
    joint = add(root, add(mul(direction, along), mul(projected, height)))
    end = add(root, mul(direction, reach))
    return joint, end, length(sub(end, target))


def planted_foot(t, side, speed, period, origin=0.):
    """Stance holds one world-space anchor; swing alone moves to the next one."""
    offset = 0. if side == 'L' else .5
    cycle = t / period + offset
    number = math.floor(cycle)
    phase = cycle - number
    stance = .62
    anchor = origin + speed * ((number - offset + stance / 2) * period)
    if phase < stance:
        return (anchor, -.15 if side == 'L' else .15, .085), True
    u = (phase - stance) / (1 - stance)
    return (anchor + speed * period * smooth(u), -.15 if side == 'L' else .15,
            .085 + (.22 if period > .7 else .32) * math.sin(math.pi * u)), False


def bicycle(t, origin=0., speed=.8, fallen=0.):
    x = origin + speed * t
    wheel_radius = .46
    crank = t * speed / wheel_radius / 2.2
    return {'x': x, 'y': .0, 'tilt': fallen,
            'distance': speed * t, 'wheel_angle': -speed * t / wheel_radius,
            'crank_angle': crank,
            'seat': (x - .18, .0, 1.20),
            'handleL': (x + .61, -.20, 1.48),
            'handleR': (x + .61, .20, 1.48),
            'pedalL': (x + .15 * math.cos(crank), -.18, .62 + .15 * math.sin(crank)),
            'pedalR': (x - .15 * math.cos(crank), .18, .62 - .15 * math.sin(crank))}


def skeleton(root=(0., 0., 1.10), *, lean=0., scale=1., hands=None, feet=None,
             emotion=0., time=0., face=0.):
    """Connected anatomy with authored lengths, solved endpoints and contact errors."""
    x, y, z = root
    # Small shoulder/head response accompanies the facial transition.
    chest = (x + math.sin(lean) * .55 * scale, y, z + math.cos(lean) * .55 * scale - .025 * abs(emotion))
    neck = add(chest, (math.sin(lean*.6)*.14*scale,0.,math.cos(lean*.6)*.14*scale))
    head = add(neck, (.015 * math.sin(time * 1.3), 0., .34 * scale))
    result = dict(pelvis=root, chest=chest, neck=neck, head=head)
    errors = {}
    for side, sign in (('L', -1), ('R', 1)):
        # Arms separated along X for front-view character silhouettes.
        shoulder = add(chest, (sign * .245 * scale * math.cos(face), sign * .245 * scale * math.sin(face), -.025))
        hip = add(root, (sign * .125 * scale * math.cos(face), sign * .125 * scale * math.sin(face), 0.))
        hand = (hands or {}).get(side, add(shoulder, (sign * .075, -.03, -.70 * scale)))
        foot = (feet or {}).get(side, (x + sign * .16 * scale, y, .085))
        elbow, hand_end, hand_error = ik(shoulder, hand, .41 * scale, .38 * scale)
        knee, foot_end, foot_error = ik(hip, foot, .55 * scale, .52 * scale, (0., -.8, .15))
        result.update({f'shoulder{side}': shoulder, f'elbow{side}': elbow,
                       f'hand{side}': hand_end, f'hip{side}': hip,
                       f'knee{side}': knee, f'foot{side}': foot_end,
                       f'toe{side}':add(foot_end,(.20*math.sin(face),-.20*math.cos(face),0.)),
                       f'sole{side}':add(foot_end,(0.,0.,-.085))})
        errors[f'hand{side}'] = hand_error
        errors[f'foot{side}'] = foot_error
    return {'joints': result, 'errors': errors, 'emotion': emotion, 'time': time,
            'face': face, 'scale': scale, 'lean': lean, 'stance': {}}


def sample_action(action, seconds, duration=5., origin=0., *, emotion=0.):
    if action not in SUPPORTED:
        raise ValueError(f'Unsupported production action: {action}')
    t = max(0., min(duration, seconds))
    u = t / duration
    state = {'actors': {}, 'bike': None, 'contacts': [], 'action': action}
    hands, feet = {}, {}
    root, lean = (origin, 0., 1.10), 0.
    stance = {}
    face = 0.
    if action in {'walk', 'run', 'approach'}:
        face = math.pi / 2
        speed, period = (1.35, .62) if action == 'run' else (.75, .96)
        root = (origin + speed * t, 0., 1.07 - .025 * math.cos(TAU * t / period * 2))
        for side in ('L', 'R'):
            feet[side], stance[side] = planted_foot(t, side, speed, period, origin)
        swing = math.sin(TAU * t / period) * .18
        hands = {'L': (root[0] + swing, -.27, 1.0), 'R': (root[0] - swing, .27, 1.0)}
        lean = .12 if action == 'run' else .035
    elif action in {'ride', 'pedal', 'lose_balance'}:
        bike = bicycle(t, origin)
        face = math.pi / 2
        state['bike'] = bike
        wobble = .09 * math.sin(t * 9) * smooth(u) if action == 'lose_balance' else 0.
        root = add(bike['seat'], (0., wobble, .08))
        lean = .25 + wobble
        hands = {side: bike[f'handle{side}'] for side in ('L', 'R')}
        feet = {side: add(bike[f'pedal{side}'],(0.,0.,.085)) for side in ('L','R')}
        emotion = smooth(u) if action == 'lose_balance' else -.6
        state['contacts'] = [('c1', f'hand{side}', 'bike', f'handle{side}') for side in ('L', 'R')]
        state['contacts'] += [('c1', f'sole{side}', 'bike', f'pedal{side}') for side in ('L', 'R')]
    elif action in {'fall', 'land'}:
        # Closed-form ballistic root, then a supported seated recovery pose.
        flight = min(t, .60) if action == 'fall' else .60
        impact = 1.22 + .55 * flight - 4.2 * flight * flight
        ground_hip = .38
        z = max(ground_hip, impact)
        x = origin + .68 * min(t, .6)
        settle = smooth((t - .45) / .35)
        root = (x, 0., z)
        lean = .25 + .65 * settle
        feet = {'L': (x - .24, -.22, max(.085, z-1.02)), 'R': (x + .30, -.10, max(.085, z-1.02))}
        hands = {'L': (x - .48, -.15, max(.12, z - .05)),
                 'R': (x + .48, -.16, max(.12, z - .05))}
        emotion = .8
        state['bike'] = bicycle(0., origin + .18, 0., min(1., t / .65))
        state['impact'] = abs(z - ground_hip) < .001
    elif action == 'help_stand':
        # A paired clip, one shared hand target, staggered feet, planted rise.
        rise = smooth((u - .28) / .60)
        root = (origin + .55, -.08, .38 + .72 * rise)
        lean = .35 * (1 - rise)
        feet = {'L': (origin + .36, -.18, .085), 'R': (origin + .72, .10, .085)}
        contact = (origin + .02, -.24, .94 + .32 * rise)
        hands = {'L': contact}
        helper_root = (origin - .65, .12, .83 + .43 * rise)
        helper = skeleton(helper_root, scale=1.15, lean=.22 * (1 - rise),
                          hands={'R': contact}, feet={'L': (origin - .88, .04, .085),
                                                     'R': (origin - .40, .25, .085)},
                          time=t, emotion=-.35)
        state['actors']['c2'] = helper
        if u >= .18:
            state['contacts'] = [('c1', 'handL', 'c2', 'handR')]
        else:
            # Reach toward contact without snapping into the shared endpoint.
            hands['L'] = mix(add(root, (-.25, -.04, -.18)), contact, smooth(u / .18))
        emotion = mix((.75,), (-.6,), rise)[0]
    elif action in {'sit', 'kneel'}:
        root = (origin, 0., .45 if action == 'sit' else .68)
        feet = {'L': (origin - .36, -.15, .085), 'R': (origin + .40, .08, .085)}
        lean = .25
    elif action == 'stand':
        root = (origin, 0., .45 + .65 * smooth(u))
        feet = {'L': (origin - .18, -.08, .085), 'R': (origin + .18, .08, .085)}
    elif action in {'emotional', 'gesture', 'talk', 'reach'}:
        emotion = .7 - 1.3 * smooth(u) if action == 'emotional' else emotion
        hands = {'R': (origin + .52, -.25, 1.32 + .12 * math.sin(t * 2))}
        lean = -.045 * smooth(u)
    actor = skeleton(root, hands=hands, feet=feet, lean=lean, emotion=emotion, time=t, face=face)
    actor['stance'] = stance
    state['actors']['c1'] = actor
    return state
