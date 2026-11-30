"""Strict storyboard contract. Every field the director requires is mandatory."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CAMERA_ANGLES = ('wide', 'medium', 'close', 'extreme_close', 'over_shoulder')
CAMERA_MOVES = ('static', 'pan', 'dolly_in', 'dolly_out', 'tracking', 'tilt')
TRANSITIONS = ('cut', 'fade', 'dissolve', 'whip')
ACTIONS = ('idle', 'ride', 'pedal', 'lose_balance', 'fall', 'land', 'approach',
           'kneel', 'help_stand', 'stand', 'emotional', 'gesture', 'walk', 'run',
           'sit', 'talk', 'reach')


class CharacterSpec(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    role: str = Field(min_length=1, max_length=80)
    appearance: str = Field(min_length=2, max_length=240)
    clothing: str = Field(min_length=2, max_length=160)
    colors: list[str] = Field(min_length=3, max_length=5)
    proportions: str = Field(min_length=2, max_length=120)
    identity_seed: str = Field(min_length=4, max_length=64)

    @field_validator('colors')
    @classmethod
    def valid_colors(cls, value):
        for color in value:
            if not color.startswith('#') or len(color) != 7:
                raise ValueError('Warna karakter harus hex #RRGGBB')
            int(color[1:], 16)
        return value


class ActionKeyframe(BaseModel):
    at: float = Field(ge=0.0, le=1.0)
    action: Literal[*ACTIONS]
    pose: dict[str, float] = Field(default_factory=dict)
    object_state: dict[str, float] = Field(default_factory=dict)
    camera: dict[str, float] = Field(default_factory=dict)


class SemanticAction(BaseModel):
    model_config = {'extra': 'forbid'}
    actor: str = Field(min_length=1)
    action: str = Field(min_length=1)
    target: str | None = None
    partner: str | None = None
    emotion: str = 'neutral'
    speed: str = 'moderate'
    constraints: list[str] = Field(default_factory=list)


class Scene(BaseModel):
    scene_id: int = Field(ge=1)
    duration: float = Field(ge=1.0, le=30.0)
    location: str = Field(min_length=2, max_length=120)
    environment: str = Field(min_length=2, max_length=240)
    characters: list[str] = Field(min_length=1)
    character_reference: list[str] = Field(min_length=1)
    character_emotion: str = Field(min_length=2, max_length=120)
    facial_expression: str = Field(min_length=2, max_length=120)
    body_action: str = Field(min_length=2, max_length=240)
    object_interaction: str = Field(min_length=2, max_length=240)
    camera_angle: Literal[*CAMERA_ANGLES]
    camera_movement: Literal[*CAMERA_MOVES]
    lighting: str = Field(min_length=2, max_length=160)
    visual_style: str = Field(min_length=2, max_length=120)
    image_prompt: str = Field(min_length=8, max_length=600)
    negative_prompt: str = Field(min_length=4, max_length=400)
    motion_prompt: str = Field(min_length=8, max_length=600)
    narration: str = Field(min_length=8, max_length=600)
    dialogue: str = Field(default='', max_length=300)
    sound_effects: str = Field(min_length=2, max_length=200)
    background_music: str = Field(min_length=2, max_length=200)
    transition: Literal[*TRANSITIONS]
    continuity_state: str = Field(min_length=2, max_length=200)
    props: list[str] = Field(default_factory=list)
    action_keyframes: list[ActionKeyframe] = Field(min_length=1)
    semantic_actions: list[SemanticAction] = Field(default_factory=list)

    @model_validator(mode='after')
    def keyframes_must_span_scene(self):
        frames = sorted(self.action_keyframes, key=lambda frame: frame.at)
        if frames[0].at > 0.0 or frames[-1].at < 0.999:
            raise ValueError('Aksi adegan harus memiliki keyframe awal dan akhir')
        return self


class Storyboard(BaseModel):
    version: int = 1
    topic: str = Field(min_length=3, max_length=240)
    title: str = Field(min_length=3, max_length=160)
    genre: str = Field(min_length=2, max_length=80)
    tone: str = Field(min_length=2, max_length=80)
    message: str = Field(min_length=8, max_length=400)
    audience: str = Field(min_length=2, max_length=120)
    hook: str = Field(min_length=8, max_length=240)
    ending: str = Field(min_length=8, max_length=240)
    factual_basis: str = Field(default='Cerita fiksi orisinal; tidak menyajikan klaim faktual.',
                               max_length=400)
    visual_style: str = Field(default='cinematic_2d_cartoon', max_length=80)
    characters: list[CharacterSpec] = Field(min_length=1, max_length=6)
    scenes: list[Scene] = Field(min_length=2, max_length=12)

    @model_validator(mode='after')
    def continuity_and_references(self):
        ids = {item.id for item in self.characters}
        for scene in self.scenes:
            for reference in scene.character_reference:
                if reference not in ids:
                    raise ValueError(f'Referensi karakter {reference} tidak dikenal')
        states = [scene.continuity_state for scene in self.scenes]
        if len(set(states)) != len(states):
            raise ValueError('Setiap adegan harus memiliki continuity_state yang unik')
        return self
