"""Frame-clock facial performance for rigged animatics, without voice synthesis."""
from bisect import bisect_right
from functools import lru_cache
from math import pi, sin
from random import Random
import re

from local_character_motion import film_viseme

from .acting import EXPRESSIONS, blink_closure, ramp, spring
from .v6_world import EXPRESSIVE_ACTIONS

TOKENS = re.compile(r'ng|ny|sy|kh|[a-z]|[,;.!?…]', re.I)
ALIASES = {'tenang': 'calm', 'netral': 'calm', 'lega': 'warm', 'penasaran': 'curious',
           'fokus': 'focused', 'gembira': 'amused', 'malu': 'embarrassed', 'cemas': 'concerned',
           'ragu': 'concerned', 'terkejut': 'surprised', 'sedih': 'concerned'}
REST = film_viseme('')


def _expression(label):
    key = label.strip().casefold()
    return EXPRESSIONS.get(ALIASES.get(key, key), EXPRESSIONS['calm'])


@lru_cache(maxsize=512)
def _phones(text):
    parts = TOKENS.findall(text.casefold())
    weights = [1.65 if part in 'aeiou' else 1.75 if not part.isalpha() else 1.0 for part in parts]
    total = sum(weights)
    starts, shapes = [], []
    at = 0.
    for part, weight in zip(parts, weights, strict=True):
        starts.append(at/total)
        shapes.append(film_viseme(part if part.isalpha() else ''))
        at += weight
    return tuple(starts), tuple(shapes)


def _mouth(line, frame, fps):
    recorded = line.get('recorded_mouth')
    if recorded is not None:
        index = frame-line['start']
        return recorded[index] if index < len(recorded) else REST
    starts, shapes = _phones(line['text'])
    if not starts:
        return REST
    duration = line['end']-line['start']
    elapsed = frame+.5-line['start']
    phase = elapsed/duration
    at = max(0, bisect_right(starts, phase)-1)
    next_at = starts[at+1]*duration if at+1 < len(starts) else duration
    upcoming = shapes[at+1] if at+1 < len(shapes) else REST
    mix = ramp(elapsed, next_at-min(.035*fps, next_at-starts[at]*duration), next_at)
    return tuple(a+(b-a)*mix for a,b in zip(shapes[at], upcoming, strict=True))


@lru_cache(maxsize=1024)
def _breath_period(seed, actor):
    return Random(f'{seed}:{actor}').uniform(3.1, 4.6)


def _gaze(snapshot, positions, actor, target, strength):
    destination = positions.get(target)
    if destination is None and target in snapshot['props']:
        prop = snapshot['props'][target]
        destination = positions.get(prop['holder'], prop['position'])
    if destination is None:
        return (0., 0.)
    return tuple(max(-1., min(1., (axis-origin)*4))*strength
                 for axis, origin in zip(destination, positions[actor], strict=True))


def sample_face(scene, snapshot, positions, actor, frame, fps, seed):
    person = snapshot['actors'][actor]
    time = (scene['start']+frame)/fps
    brow, smile = _expression(person['emotion'])
    target, attention, focus, emphasis = person['gaze'], 1., None, 0.
    for cue in scene.get('cues', ()):
        if cue['actor'] != actor or not cue['start'] <= frame < cue['end']:
            continue
        strength = ramp(frame, cue['start'], min(cue['end'], cue['start']+.18*fps))
        emotion = EXPRESSIVE_ACTIONS.get(cue['kind'], cue.get('emotion'))
        if emotion:
            new_brow, new_smile = _expression(emotion)
            brow += (new_brow-brow)*strength
            smile += (new_smile-smile)*strength
        if cue['kind'] in EXPRESSIVE_ACTIONS:
            rest = ramp(frame, max(cue['start'],cue['end']-.22*fps), cue['end'])
            emphasis = max(emphasis, strength*(1-rest))
        if cue['kind'] == 'look' and cue.get('target'):
            focus = cue['target'], strength
    speech = max((line for line in scene['dialogue'] if line['actor'] == actor and line['start'] <= frame < line['end']),
                 key=lambda line: line['start'], default=None)
    listener, reaction = None, 0.
    for line in scene['dialogue']:
        other = line['actor']
        if other == actor or other not in positions:
            continue
        delay = (frame-line['start'])/fps-.16
        if delay <= 0 or frame >= line['end']+.48*fps:
            continue
        amount = max(0., spring(delay)-spring(delay-.32))
        if amount > reaction:
            listener, reaction = other, amount
    if target is None and speech is None:
        target, attention = listener, min(1., reaction)

    gaze_x, gaze_y = _gaze(snapshot, positions, actor, target, attention)
    if focus is not None:
        new_target, mix = focus
        new_x, new_y = _gaze(snapshot, positions, actor, new_target, 1.)
        gaze_x += (new_x-gaze_x)*mix
        gaze_y += (new_y-gaze_y)*mix
    opening, roundness, spread = _mouth(speech, frame, fps) if speech is not None else REST
    blink = blink_closure(f'{seed}:{actor}', time)
    settle = max((max(0.,spring((frame-move['end'])/fps)-spring((frame-move['end'])/fps-.14))
                  for move in scene['moves'] if move['actor']==actor and 0 <= frame-move['end'] < .45*fps),
                 default=0.)
    return {
        'blink': blink, 'gaze_x': gaze_x*(1-blink), 'gaze_y': gaze_y*(1-blink),
        'brow': max(-1., min(1., brow*2+.26*reaction)), 'smile': max(-1., min(1., smile*2)),
        'frown': max(0.,-smile*2),
        'listen': min(1., reaction), 'breath': sin(time*2*pi/_breath_period(seed, actor)),
        'settle': settle, 'reaction': max(emphasis,min(1.,reaction)),
        'mouth_open': opening, 'mouth_round': roundness, 'mouth_spread': spread,
    }
