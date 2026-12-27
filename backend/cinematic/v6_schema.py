"""Versioned V6 screenplay, character bible and editable storyboard contract."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .local_director import Contract

VERSION = 6
EntityId = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_-]{0,39}$')]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Description = Annotated[str, Field(min_length=1, max_length=600)]
Unit = Annotated[float, Field(ge=0, le=1)]
Position = tuple[Unit, Unit]
Seconds = Annotated[float, Field(ge=0, le=1800)]
Color = Annotated[str, Field(pattern=r'^#[0-9a-fA-F]{6}$')]


class Character(Contract):
    id: EntityId
    name: Label
    anatomy: Label
    appearance: Description
    personality: Description
    goal: Description
    costume: str = Field(default='', max_length=120)
    color: Color | None = None
    voice_profile: Label | None = None


class Prop(Contract):
    id: EntityId
    name: Label
    position: Position
    initial_location: Label | None = None


class Placement(Contract):
    actor: EntityId
    position: Position
    costume: Label | None = None


class Dialogue(Contract):
    actor: EntityId
    text: Description
    start: Seconds
    end: Seconds


class Action(Contract):
    id: EntityId
    actor: EntityId
    kind: EntityId
    start: Seconds
    end: Seconds
    target: EntityId | None = None
    recipient: EntityId | None = None
    position: Position | None = None
    hand: Literal['left', 'right'] = 'right'
    emotion: Label | None = None


Zoom = Annotated[float, Field(ge=1, le=4)]


class Camera(Contract):
    center: Position | None = None
    end_center: Position | None = None
    zoom: Zoom | None = None
    end_zoom: Zoom | None = None
    follow_subject: bool = True


class Motes(Contract):
    color: Color
    first: Position = (.18, .12)
    last: Position = (.87, .65)
    count: int = Field(default=22, ge=1, le=96)
    size: float = Field(default=2, ge=.5, le=8)
    drift: tuple[Annotated[float, Field(ge=-.25, le=.25)],
                 Annotated[float, Field(ge=-.25, le=.25)]] = (.025, -.03)
    reveal: Annotated[float, Field(ge=0, le=.95)] = 0

    @model_validator(mode='after')
    def nonempty_area(self):
        if not all(a < b for a, b in zip(self.first, self.last, strict=True)):
            raise ValueError('Area partikel memerlukan dua sudut yang berurutan.')
        return self


class Shot(Contract):
    id: EntityId
    framing: Literal['establishing', 'wide', 'medium', 'close', 'detail', 'reaction',
                     'over_shoulder', 'pov', 'insert']
    purpose: Description
    subject: EntityId | None = None
    weight: float = Field(default=1, gt=0, le=100)
    camera: Camera | None = None


class SceneDirection(Contract):
    staging: Description | None = None
    visual_motif: Description | None = None
    light: Description | None = None
    sound: Description | None = None
    continuity: Description | None = None


class Scene(Contract):
    id: EntityId
    title: Label
    location: Label
    purpose: Description
    seconds: float = Field(ge=.5, le=1800)
    time_of_day: Label | None = None
    atmosphere: Description | None = None
    direction: SceneDirection | None = None
    motes: Motes | None = None
    actors: list[EntityId] = Field(default_factory=list, max_length=64)
    props: list[EntityId] = Field(default_factory=list, max_length=128)
    placements: list[Placement] = Field(default_factory=list, max_length=64)
    dialogue: list[Dialogue] = Field(default_factory=list, max_length=160)
    actions: list[Action] = Field(default_factory=list, max_length=320)
    shots: list[Shot] = Field(min_length=1, max_length=64)


def distinct(values, label):
    if len(set(values)) != len(values):
        raise ValueError(f'{label} berulang.')


class Story(Contract):
    version: Literal[6] = VERSION
    title: Label
    genre: Label
    theme: Description
    arc: Description
    characters: list[Character] = Field(default_factory=list, max_length=64)
    props: list[Prop] = Field(default_factory=list, max_length=128)
    scenes: list[Scene] = Field(min_length=1, max_length=160)

    @model_validator(mode='after')
    def references_and_intervals(self):
        people = {character.id for character in self.characters}
        objects = {prop.id for prop in self.props}
        distinct([item.id for item in (*self.characters, *self.props)], 'ID karakter/objek')
        distinct([scene.id for scene in self.scenes], 'ID adegan')
        distinct([action.id for scene in self.scenes for action in scene.actions], 'ID aksi')
        for scene in self.scenes:
            actors, props = set(scene.actors), set(scene.props)
            distinct(scene.actors, f'{scene.id}: daftar pemain')
            distinct(scene.props, f'{scene.id}: daftar objek')
            distinct([shot.id for shot in scene.shots], f'{scene.id}: ID shot')
            distinct([item.actor for item in scene.placements], f'{scene.id}: posisi awal pemain')
            if not actors <= people or not props <= objects:
                raise ValueError(f'{scene.id}: referensi pemain/objek tidak terdaftar.')
            if any(item.actor not in actors for item in scene.placements):
                raise ValueError(f'{scene.id}: posisi awal milik pemain di luar adegan.')
            if any(shot.subject and shot.subject not in actors | props for shot in scene.shots):
                raise ValueError(f'{scene.id}: subjek kamera di luar adegan.')
            for item in (*scene.dialogue, *scene.actions):
                label = item.id if isinstance(item, Action) else 'dialog'
                if item.actor not in actors:
                    raise ValueError(f'{scene.id}/{label}: pemeran {item.actor!r} tidak ada di roster.')
                if not item.start < item.end <= scene.seconds:
                    raise ValueError(f'{scene.id}/{label}: interval {item.start}–{item.end} detik '
                                     f'harus menaik dan berada dalam 0–{scene.seconds} detik.')
            for item in scene.actions:
                if ((item.recipient is not None and item.recipient not in actors)
                        or (item.target is not None and item.target not in actors | props)):
                    raise ValueError(f'{scene.id}/{item.id}: target di luar adegan.')
        return self


class Settings(Contract):
    script: str = Field(min_length=8, max_length=16000)
    visual_direction: str | None = Field(default=None, max_length=500)
    planner: Literal['ollama', 'authored'] = 'ollama'
    story: Story | None = None
    max_seconds: int = Field(default=60, ge=1, le=1800)
    target_seconds: int | None = Field(default=None, ge=1, le=1800)
    aspect: Literal['16:9', '9:16'] = '16:9'
    fps: Literal[24, 30] = 24
    seed: int = Field(default=0, ge=0, le=2**31 - 1)

    @model_validator(mode='after')
    def authored_has_story(self):
        if self.planner == 'authored' and self.story is None:
            raise ValueError('Mode authored memerlukan storyboard V6.')
        if self.target_seconds is not None and self.target_seconds > self.max_seconds:
            raise ValueError('Target durasi melebihi batas proyek.')
        if self.story and sum(scene.seconds for scene in self.story.scenes) > self.max_seconds + 1e-8:
            raise ValueError('Durasi storyboard melebihi batas proyek.')
        return self
