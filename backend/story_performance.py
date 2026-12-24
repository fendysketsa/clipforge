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
    gesture: NotRequired[str]
    pause_ms: NotRequired[int]
    spoken_text: NotRequired[str]

REGISTERS = ('neutral', 'informal', 'javanese', 'sundanese', 'betawi')
DELIVERIES = ('natural', 'soft', 'tense', 'firm', 'relieved', 'whisper')
SHOTS = ('auto', 'wide', 'two_shot', 'medium', 'close', 'reaction', 'over_shoulder', 'insert')
GESTURES = ('still', 'explain', 'indicate_prop', 'nod', 'hand_to_chest')
CAMERA_MOVES = ('static', 'push_in', 'pull_out', 'pan_left', 'pan_right', 'drift_up', 'tilt_down')

# Words per minute, pitch offset, pitch range and mix level for Indonesian eSpeak.
PROSODY = {
    'natural': (145, 2, 58, 1.0),
    'soft': (132, -2, 48, .85),
    'tense': (158, 6, 70, 1.05),
    'firm': (140, -3, 60, 1.06),
    'relieved': (138, 3, 64, .94),
    'whisper': (128, -4, 32, .70),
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
