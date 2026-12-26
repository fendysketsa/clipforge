"""Deterministic performance layers, evaluated by position on the film clock."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from math import cos, exp, pi, sin, sqrt
from random import Random
from types import SimpleNamespace


def ramp(t, start, end):
    """Cubic Bézier with evenly spaced time controls and flat endpoint slopes."""
    u = max(0., min(1., (t - start) / (end - start)))
    return u * u * (3. - 2. * u)


def spring(t, frequency=17., damping=.78):
    """Unit step of an underdamped spring; no mutable state or timestep drift."""
    if t <= 0:
        return 0.
    natural = frequency * sqrt(1 - damping**2)
    return 1 - exp(-damping * frequency * t) * (
        cos(natural * t) + damping * frequency / natural * sin(natural * t))


@lru_cache(maxsize=64)
def _blinks(seed, minutes):
    rng = Random(str(seed))
    time = rng.uniform(1.1, 3.3)
    result = []
    while time < minutes * 60 + 1.0:
        result.append((time, rng.uniform(.055, .078), rng.uniform(.085, .13)))
        time += rng.uniform(2.4, 5.9)
    return tuple(result)


def blink_closure(seed, time):
    events = _blinks(seed, max(1, int(time / 60) + 1))
    index = bisect_right(events, (time,)) - 1
    # Pick up the next blink while the lid is still closing.
    return max((_blink_at(time, event) for event in events[max(index, 0):index+2]), default=0.)


def _blink_at(t, event):
    center, close, reopen = event
    return ramp(t, center - close, center) * (1 - ramp(t, center + .016, center + reopen))


@dataclass(frozen=True)
class Action:
    """Authored beats in seconds, sampled with the same timing for hand and prop."""
    preparation: float
    anticipation: float
    approach: float
    contact: float
    execution: float
    release: float
    recovery: float

    def __post_init__(self):
        moments = self.moments
        if any(a >= b for a, b in zip(moments, moments[1:])):
            raise ValueError("Fase aksi harus naik secara berurutan.")

    @property
    def moments(self):
        return (self.preparation, self.anticipation, self.approach, self.contact,
                self.execution, self.release, self.recovery)

    def phase(self, t):
        stages = ('idle', 'preparation', 'anticipation', 'approach', 'contact',
                  'execution', 'release', 'recovery')
        return stages[bisect_right(self.moments, t)]

    def weight(self, t):
        return ramp(t, self.approach, self.contact) * (1 - ramp(t, self.execution, self.release))


@dataclass(frozen=True)
class Beat:
    actor: str
    start: float
    end: float
    emotion: str
    intention: str


@dataclass(frozen=True)
class Focus:
    actor: str
    target: str
    start: float
    end: float


@dataclass(frozen=True)
class Acting:
    state: str
    emotion: str
    intention: str
    target: str
    focus: float
    breath: float
    blink: float
    anticipation: float
    reaction: float
    brow: float
    smile: float


EXPRESSIONS = {
    'calm': (0., .0), 'curious': (.19, .02), 'focused': (-.20, -.06),
    'amused': (.08, .24), 'embarrassed': (-.05, -.13), 'warm': (.10, .22),
    'concerned': (-.16, -.13), 'surprised': (.35, .04),
}


class ActingTrack:
    def __init__(self, actor, partner, beats, focus=(), *, seed=1842):
        self.actor, self.partner = actor, partner
        self.beats = tuple(sorted(beats, key=lambda b: b.start))
        self.starts = tuple(beat.start for beat in self.beats)
        self.focus = tuple(cue for cue in focus if cue.actor == actor)
        self.seed = f'{seed}:{actor}'
        self.breath_period = Random(self.seed).uniform(3.1, 4.55)

    def at(self, t):
        i = bisect_right(self.starts, t)
        beat = self.beats[i - 1] if i else None
        upcoming = self.beats[i] if i < len(self.beats) else None
        speaking = beat is not None and t < beat.end
        state, emotion, intention = 'idle', 'calm', 'attend'
        reaction = preparation = brow = smile = 0.
        if beat is not None:
            mine = beat.actor == self.actor
            delay = .0 if mine else .16
            onset = beat.start + delay
            weight = ramp(t, onset, onset + .28) * (1 - ramp(t, beat.end + .08, beat.end + .46))
            emotion = beat.emotion if weight > .25 else 'calm'
            brow, smile = (value * weight * (1. if mine else .75) for value in EXPRESSIONS[beat.emotion])
            if speaking:
                state = 'speaking' if mine else 'listening'
                intention = beat.intention if mine else 'attend'
            if not mine and weight > 0:
                elapsed = t - onset - .14
                reaction = max(0., spring(elapsed) - spring(elapsed - .28)) * weight
                if not speaking:
                    state = 'reacting'
        if upcoming and upcoming.actor == self.actor:
            preparation = ramp(t, upcoming.start - .33, upcoming.start)
            if preparation > 0 and state == 'idle':
                state, intention = 'preparing', upcoming.intention
        if speaking and beat.actor == self.actor:
            preparation = 1 - ramp(t, beat.start, beat.start + .27)

        target, focus = self.partner, 0.
        for cue in self.focus:
            amount = ramp(t, cue.start - .24, cue.start) * (1 - ramp(t, cue.end, cue.end + .31))
            if amount > focus:
                target, focus = cue.target, amount
        cycle = t * 2 * pi / self.breath_period
        breath = sin(cycle + .32) + .16 * sin(2 * cycle - 1.1)
        return Acting(state, emotion, intention, target, focus, breath, blink_closure(self.seed, t),
                      preparation, reaction, brow, smile)


def viseme_track(pcm, rate, fps, rows):
    """Align text phones to audible PCM, preserving dialogue and internal pauses.

    For neural/recorded speech there is no ground-truth phoneme stream. Estimated
    word boundaries follow speech energy, then use the existing Indonesian
    articulation model and coarticulation. Silence gates use the actual mix.
    """
    import numpy as np
    from film_neural_voice import articulation_events
    from local_character_motion import mouth_frames

    samples = rate // fps
    if rate % fps or len(pcm) % samples:
        raise ValueError("Clock viseme harus sejajar dengan PCM.")
    actors = {row['actor']: np.zeros((len(pcm) // samples, 3), np.float32) for row in rows}
    blocks = np.asarray(pcm, dtype=np.float32).reshape(-1, samples)
    for row in rows:
        lo, hi = (max(0, round(row[key] * fps)) for key in ('start', 'end'))
        track = blocks[lo:hi].copy()
        if not track.size:
            continue
        rms = np.sqrt(np.mean(track**2, axis=1))
        active = np.flatnonzero(rms >= max(.011, float(rms.max()) * .065))
        if not active.size:
            continue
        track[rms < max(.011, float(rms.max()) * .065)] = 0
        words = row['text'].split()
        weights = [max(1, sum(ch.isalpha() for ch in word)) for word in words]
        mass = np.cumsum(rms[active] ** .45)
        bounds = active[np.searchsorted(mass, (np.cumsum([0, *weights]) / sum(weights)) * mass[-1]).clip(0, len(active)-1)]
        bounds[-1] = active[-1] + 1
        weighted = [SimpleNamespace(text=word, start=a/fps, end=b/fps)
                    for word, a, b in zip(words, bounds[:-1], bounds[1:], strict=True) if b > a]
        mouths = mouth_frames(track.ravel(), rate, articulation_events(weighted), 1, fps=fps, film=True)
        actors[row['actor']][lo:hi] = np.asarray(mouths)[:, 1:]
    return actors
