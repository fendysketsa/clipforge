"""Validated data contracts for the Visual Intelligence Engine.

Every LLM and storyboard payload is validated with these models before any
image is generated, so a malformed contract can never reach the generator.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EntityId = str


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)


class CharacterMention(Strict):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=600)
    clothing: str = Field(default='', max_length=300)
    role: str = Field(default='', max_length=120)


class Relationship(Strict):
    from_character: str = Field(min_length=1, max_length=80)
    to_character: str = Field(min_length=1, max_length=80)
    relation: str = Field(min_length=1, max_length=200)


class LocationMention(Strict):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=600)
    time_of_day: str = Field(default='', max_length=80)
    weather: str = Field(default='', max_length=120)
    atmosphere: str = Field(default='', max_length=200)


class StoryEvent(Strict):
    order: int = Field(ge=1, le=999)
    location: str = Field(min_length=1, max_length=100)
    time_of_day: str = Field(default='', max_length=80)
    characters: list[str] = Field(default_factory=list, max_length=12)
    speaker: str | None = Field(default=None, max_length=80)
    listener: str | None = Field(default=None, max_length=80)
    activity: str = Field(min_length=1, max_length=300)
    emotion: str = Field(default='', max_length=120)
    props: list[str] = Field(default_factory=list, max_length=16)
    conflict: str = Field(default='', max_length=240)
    environment_change: str = Field(default='', max_length=240)
    summary: str = Field(min_length=1, max_length=400)
    dialogue: str = Field(default='', max_length=400)


class StoryUnderstanding(Strict):
    """Whole-script context extracted before any storyboard or image prompt."""

    title: str = Field(min_length=1, max_length=120)
    genre: str = Field(min_length=1, max_length=80)
    logline: str = Field(min_length=1, max_length=400)
    whole_story_context: str = Field(min_length=1, max_length=2000)
    characters: list[CharacterMention] = Field(min_length=1, max_length=24)
    relationships: list[Relationship] = Field(default_factory=list, max_length=40)
    speaking_characters: list[str] = Field(default_factory=list, max_length=24)
    listening_characters: list[str] = Field(default_factory=list, max_length=24)
    locations: list[LocationMention] = Field(min_length=1, max_length=24)
    time_of_day: str = Field(default='', max_length=120)
    events: list[StoryEvent] = Field(min_length=1, max_length=80)
    emotions: list[str] = Field(default_factory=list, max_length=30)
    activities: list[str] = Field(default_factory=list, max_length=30)
    props: list[str] = Field(default_factory=list, max_length=30)
    clothing: list[str] = Field(default_factory=list, max_length=30)
    conflict: str = Field(default='', max_length=400)
    mood: str = Field(default='', max_length=200)
    environment_changes: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode='after')
    def ordered_events(self):
        orders = [event.order for event in self.events]
        if len(set(orders)) != len(orders):
            raise ValueError('Urutan peristiwa berulang.')
        if orders != sorted(orders):
            self.events = sorted(self.events, key=lambda event: event.order)
        return self


class CharacterBibleLLM(Strict):
    """LLM-authored identity fields; asset paths are attached after generation."""

    character_id: EntityId = Field(pattern=r'^char_[a-z0-9_]{1,30}$')
    name: str = Field(min_length=1, max_length=80)
    age: str = Field(min_length=1, max_length=60)
    gender: str = Field(min_length=1, max_length=60)
    physical_description: str = Field(min_length=1, max_length=500)
    face_description: str = Field(min_length=1, max_length=400)
    hair_style: str = Field(min_length=1, max_length=200)
    skin_tone: str = Field(min_length=1, max_length=120)
    body_proportion: str = Field(min_length=1, max_length=200)
    outfit: str = Field(min_length=1, max_length=400)
    outfit_color: str = Field(min_length=1, max_length=160)
    accessories: list[str] = Field(default_factory=list, max_length=12)
    personality: str = Field(min_length=1, max_length=300)


class CharacterBible(CharacterBibleLLM):
    reference_image: str | None = None
    expression_sheet: str | None = None
    pose_sheet: str | None = None
    front_view: str | None = None
    side_view: str | None = None
    three_quarter_view: str | None = None


class EnvironmentBibleLLM(Strict):
    location_id: EntityId = Field(pattern=r'^loc_[a-z0-9_]{1,30}$')
    name: str = Field(min_length=1, max_length=100)
    architecture: str = Field(min_length=1, max_length=400)
    furniture: list[str] = Field(default_factory=list, max_length=24)
    background_objects: list[str] = Field(default_factory=list, max_length=24)
    layout: str = Field(min_length=1, max_length=400)
    color_palette: list[str] = Field(min_length=1, max_length=8)
    lighting: str = Field(min_length=1, max_length=300)
    weather: str = Field(default='', max_length=120)
    time_of_day: str = Field(min_length=1, max_length=80)
    camera_positions: list[str] = Field(default_factory=list, max_length=12)


class EnvironmentBible(EnvironmentBibleLLM):
    reference_image: str | None = None


class CharacterPosition(Strict):
    character_id: EntityId
    screen_x: float = Field(ge=0, le=1)
    screen_y: float = Field(ge=0, le=1)
    scale: float = Field(ge=0.1, le=2)
    relative_size: str = Field(default='', max_length=80)
    pose: str = Field(default='', max_length=240)
    head_direction: str = Field(default='', max_length=120)
    body_facing: str = Field(default='', max_length=120)
    held_object: str | None = Field(default=None, max_length=120)
    reference_identity: str | None = Field(default=None, max_length=200)


class SceneAction(Strict):
    character_id: EntityId
    action: str = Field(min_length=1, max_length=300)
    target: str = Field(default='', max_length=120)


class FacialExpression(Strict):
    character_id: EntityId
    expression: str = Field(min_length=1, max_length=160)


class GazeTarget(Strict):
    character_id: EntityId
    target: str = Field(min_length=1, max_length=120)


class MotionPlan(Strict):
    camera_move: str = Field(default='slow_push_in', max_length=60)
    camera_start: list[float] = Field(default_factory=lambda: [0.5, 0.5, 1.0], max_length=3)
    camera_end: list[float] = Field(default_factory=lambda: [0.5, 0.5, 1.06], max_length=3)
    subject_motion: list[dict] = Field(default_factory=list, max_length=12)
    complex_action: bool = False
    keyframes: list[str] = Field(default_factory=list, max_length=10)
    reflection_anomalies: list[str] = Field(default_factory=list, max_length=8)


class SceneVisualContract(Strict):
    """Scene contract from the Visual Intelligence Engine specification."""

    scene_id: EntityId = Field(pattern=r'^scene_\d{3}$')
    narrative_context: str = Field(min_length=1, max_length=1200)
    duration: float = Field(gt=0, le=120)
    location_id: EntityId
    characters: list[EntityId] = Field(default_factory=list, max_length=12)
    character_positions: list[CharacterPosition] = Field(default_factory=list, max_length=12)
    character_actions: list[SceneAction] = Field(default_factory=list, max_length=24)
    facial_expressions: list[FacialExpression] = Field(default_factory=list, max_length=12)
    gaze_targets: list[GazeTarget] = Field(default_factory=list, max_length=12)
    required_props: list[str] = Field(default_factory=list, max_length=20)
    forbidden_elements: list[str] = Field(default_factory=list, max_length=20)
    camera_shot: str = Field(min_length=1, max_length=80)
    camera_angle: str = Field(min_length=1, max_length=80)
    lighting: str = Field(min_length=1, max_length=240)
    weather: str = Field(default='', max_length=120)
    time_of_day: str = Field(min_length=1, max_length=80)
    previous_scene_id: EntityId | None = None
    next_scene_id: EntityId | None = None
    reference_images: list[str] = Field(default_factory=list, max_length=12)
    generation_prompt: str = Field(default='', max_length=6000)
    negative_prompt: str = Field(default='', max_length=2000)
    motion_plan: MotionPlan = Field(default_factory=MotionPlan)

    @model_validator(mode='after')
    def references(self):
        people = set(self.characters)
        for item in (*self.character_positions, *self.character_actions,
                     *self.facial_expressions, *self.gaze_targets):
            if item.character_id not in people:
                raise ValueError(f'{self.scene_id}: {item.character_id} bukan bagian dari adegan.')
        positions = {item.character_id for item in self.character_positions}
        if positions and positions != people:
            missing = people - positions
            raise ValueError(f'{self.scene_id}: posisi karakter belum ditentukan: {sorted(missing)}')
        return self


class SceneDraft(Strict):
    """LLM-facing storyboard draft, mapped into SceneVisualContract by code."""

    title: str = Field(min_length=1, max_length=120)
    narrative_context: str = Field(min_length=1, max_length=700)
    location: str = Field(min_length=1, max_length=100)
    time_of_day: str = Field(min_length=1, max_length=80)
    characters: list[str] = Field(min_length=1, max_length=10)
    character_actions: list[str] = Field(default_factory=list, max_length=10)
    facial_expressions: list[str] = Field(default_factory=list, max_length=10)
    gaze_targets: list[str] = Field(default_factory=list, max_length=10)
    speaker: str | None = Field(default=None, max_length=80)
    listener: str | None = Field(default=None, max_length=80)
    dialogue: str = Field(default='', max_length=400)
    props: list[str] = Field(default_factory=list, max_length=12)
    forbidden_elements: list[str] = Field(default_factory=list, max_length=10)
    camera_shot: str = Field(min_length=1, max_length=80)
    camera_angle: str = Field(min_length=1, max_length=80)
    lighting: str = Field(min_length=1, max_length=200)
    weather: str = Field(default='', max_length=120)
    mood: str = Field(default='', max_length=120)
    action_weight: float = Field(default=1, ge=0.2, le=6)
    complex_action: bool = False
    before_event: str = Field(default='', max_length=200)
    after_event: str = Field(default='', max_length=200)


class StoryboardDraft(Strict):
    title: str = Field(min_length=1, max_length=120)
    scenes: list[SceneDraft] = Field(min_length=1, max_length=40)


class ValidationResult(Strict):
    scene_id: EntityId
    character_match: float | None = None
    location_match: float | None = None
    action_match: float | None = None
    expression_match: float | None = None
    continuity_match: float | None = None
    technical_quality: float | None = None
    issues: list[str] = Field(default_factory=list)
    recommended_fixes: list[str] = Field(default_factory=list)
    status: Literal['passed', 'failed', 'pending_review', 'manual_review_required'] = 'pending_review'
