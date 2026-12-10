"""Validated, optional screenplay directions shared by the editor and the renderer."""
from __future__ import annotations
from typing import NotRequired, TypedDict


class DialogueTurn(TypedDict):
    speaker: str
    gender: str
    text: str
    register: NotRequired[str]
    delivery: NotRequired[str]
    shot: NotRequired[str]
    pause_ms: NotRequired[int]
    spoken_text: NotRequired[str]

REGISTERS = ('neutral', 'informal', 'javanese', 'sundanese', 'betawi')
DELIVERIES = ('natural', 'soft', 'tense', 'firm', 'relieved', 'whisper')
SHOTS = ('auto', 'wide', 'two_shot', 'medium', 'close', 'reaction', 'over_shoulder', 'insert')
CAMERA_MOVES = ('static', 'push_in', 'pull_out', 'pan_left', 'pan_right', 'drift_up', 'tilt_down')

# Words per minute, pitch offset, pitch range and mix level for Indonesian eSpeak.
PROSODY = {
    'natural': (151, 0, 50, 1.0),
    'soft': (138, -3, 42, .83),
    'tense': (161, 5, 66, 1.04),
    'firm': (143, -4, 54, 1.05),
    'relieved': (141, 2, 60, .92),
    'whisper': (132, -5, 28, .68),
}
REACTIONS = {'soft':'calm', 'tense':'worried', 'firm':'focused',
             'relieved':'relieved', 'whisper':'worried'}


def optional_choice(value: object, options: tuple[str, ...]) -> str | None:
    if isinstance(value, str):
        key = value.strip().casefold().replace('-', '_')
        if key in options:
            return key
    return None


def bounded_pause(value: object) -> int | None:
    if type(value) is int:
        return max(0, min(1500, value))
    return None
