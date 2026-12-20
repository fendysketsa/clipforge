"""Independent action tracks, camera shots and frame-aligned audio events."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from scene_motion_director import MotionTrack, TrackKey, _blink_schedule, _breathing, _stable_int
from image_motion_scene import Actor, Point, Scene, Unit

FPS = 30
MAX_SECONDS = 60
Channel = Literal["body.breathe", "head.nod", "head.tilt", "eyes.blink", "eyes.gaze_x",
                  "eyes.gaze_y", "face.mouth", "face.smile", "face.brow", "arm.reach",
                  "hand.tap", "element.effect"]
Seconds = Annotated[float, Field(ge=0, le=MAX_SECONDS, allow_inf_nan=False)]


class Key(BaseModel):
    time: Seconds
    value: float = Field(ge=-1, le=1, allow_inf_nan=False)
    easing: Literal["linear", "ease_in", "ease_out", "ease_in_out"] = "ease_in_out"


class Track(BaseModel):
    subject: str = Field(max_length=48)
    channel: Channel
    keys: list[Key] = Field(min_length=1, max_length=240)

    @model_validator(mode="after")
    def sorted_keys(self):
        if any(b.time - a.time < 1 / FPS - 1e-7 for a, b in zip(self.keys, self.keys[1:])):
            raise ValueError("Keyframe harus berurutan dan terpisah minimal satu frame.")
        return self


class Shot(BaseModel):
    start: Seconds
    center: Point = (.5, .5)
    end_center: Point | None = None
    zoom: float = Field(default=1, ge=1, le=2.6, allow_inf_nan=False)
    end_zoom: float | None = Field(default=None, ge=1, le=2.6, allow_inf_nan=False)


class Event(BaseModel):
    time: Seconds
    kind: Literal["tap", "beep", "touch"]
    strength: Unit = .65


class Dialogue(BaseModel):
    actor: str = Field(max_length=48)
    start: Seconds
    end: Seconds


class Caption(BaseModel):
    start: Seconds
    end: Seconds
    text: str = Field(min_length=1, max_length=300)


class Timeline(BaseModel):
    tracks: list[Track] = Field(default_factory=list, max_length=112)
    shots: list[Shot] = Field(default_factory=list, max_length=24)
    sounds: list[Event] = Field(default_factory=list, max_length=250)
    dialogue: list[Dialogue] = Field(default_factory=list, max_length=30)
    captions: list[Caption] = Field(default_factory=list, max_length=80)

    def check(self, scene: Scene, duration: float) -> None:
        actors = {actor.id for actor in scene.actors if actor.enabled}
        elements = {element.id for element in scene.elements if element.effect != "static"}
        names = {(track.subject, track.channel) for track in self.tracks}
        if len(names) != len(self.tracks):
            raise ValueError("Satu kanal hanya boleh muncul sekali per subjek.")
        for track in self.tracks:
            subjects = elements if track.channel == "element.effect" else actors
            if track.subject not in subjects or track.keys[-1].time > duration:
                raise ValueError("Trek mengacu ke subjek yang tidak aktif atau melewati durasi.")
        if self.shots and (self.shots[0].start != 0 or self.shots[-1].start >= duration
                           or any(b.start - a.start < 1 / FPS for a, b in zip(self.shots, self.shots[1:]))):
            raise ValueError("Shot kamera harus dimulai dari 0 dan berurutan dalam durasi video.")
        if any(event.time >= duration for event in self.sounds):
            raise ValueError("Efek suara harus berada dalam durasi video.")
        for item in [*self.dialogue, *self.captions]:
            if not 0 <= item.start < item.end <= duration:
                raise ValueError("Interval dialog dan subtitle harus berada dalam durasi video.")
        if any(item.actor not in actors for item in self.dialogue):
            raise ValueError("Dialog perlu terhubung ke karakter yang aktif.")
        for segments in (self.dialogue, self.captions):
            if any(b.start < a.end for a, b in zip(segments, segments[1:])):
                raise ValueError("Interval dialog atau subtitle harus berurutan dan tanpa tumpang tindih.")


def keys_from_motion(track: MotionTrack, subject: str) -> Track:
    return Track(subject=subject, channel=track.channel, keys=[
        Key(time=key.time, value=key.value, easing=key.easing) for key in track.keys
    ])


def pulse(times: list[float], duration: float, *, lead: float, tail: float) -> list[Key]:
    keys = [Key(time=0, value=0)]
    for time in times:
        if time + tail >= duration or time - lead - keys[-1].time < 1 / FPS:
            continue
        keys.extend([Key(time=time - lead, value=0), Key(time=time, value=1),
                     Key(time=time + tail, value=0)])
    return keys


def actor_tracks(actor: Actor, duration: float, index: int, seed: int) -> tuple[list[Track], list[Event]]:
    identity = _stable_int(seed, actor.id, index)
    phase = .36 + (identity % 47) / 100
    blink = _blink_schedule(-0.7 + phase, duration, identity)
    # The existing blink planner gives peak/return positions. Screen-space eye
    # patches need an explicit onset, otherwise the first blink closes slowly.
    blinks = pulse([key.time for key in blink if key.value == 1], duration, lead=.085, tail=.11)
    tracks = [
        keys_from_motion(MotionTrack("body.breathe", _breathing(duration, identity)), actor.id),
        Track(subject=actor.id, channel="eyes.blink", keys=blinks),
    ]
    main = {
        "idle": "head.nod", "nod": "head.nod", "tilt": "head.tilt", "look": "eyes.gaze_x",
        "smile": "face.smile", "gesture": "arm.reach", "point": "arm.reach",
        "touch": "arm.reach", "type": "hand.tap",
    }[actor.action]
    if actor.action == "type":
        peaks = [phase + i * .24 + (identity >> (i % 16) & 3) * .012
                 for i in range(min(24, int(duration / .36)))]
        track_keys = pulse(peaks, duration, lead=.07, tail=.07)
    else:
        peaks = [phase + .22]
        if duration >= 4:
            peaks.append(duration * .68 + phase * .18)
        track_keys = pulse(peaks, duration, lead=.21, tail=.55)
        if actor.action == "idle":
            track_keys = [key.model_copy(update={"value": key.value * .28}) for key in track_keys]
    tracks.append(Track(subject=actor.id, channel=main, keys=track_keys))
    if actor.target and main != "eyes.gaze_x":
        tracks.append(Track(subject=actor.id, channel="eyes.gaze_x",
                            keys=pulse([peak - .15 for peak in peaks], duration, lead=.13, tail=.55)))
    expression = {"smile": ("face.smile", .55), "alert": ("face.brow", .58), "sad": ("face.brow", -.35)}
    if actor.expression in expression:
        channel, gain = expression[actor.expression]
        if channel != main:
            tracks.append(Track(subject=actor.id, channel=channel, keys=[
                Key(time=0, value=0), Key(time=min(.55, duration), value=gain),
            ]))
    sound = {"type": "tap", "touch": "touch"}.get(actor.action)
    hand_visible = any(name.startswith(("hand_", "finger_")) for name in actor.anchors)
    events = [Event(time=key.time, kind=sound) for key in track_keys if key.value == 1] if sound and hand_visible else []
    return tracks, events


def inferred_camera(scene: Scene, direction: str) -> str:
    direction = direction.casefold()
    if "kamera mendekat" in direction or "push in" in direction:
        return "push_in"
    if "kamera menjauh" in direction or "pull out" in direction:
        return "pull_out"
    return scene.camera


def compile_timeline(scene: Scene, duration: float, override: Timeline, seed: int) -> Timeline:
    by_channel = {}
    sounds = []
    actor_events = {}
    for index, actor in enumerate(scene.actors):
        if actor.enabled:
            tracks, events = actor_tracks(actor, duration, index, seed)
            by_channel.update(((track.subject, track.channel), track) for track in tracks)
            revised = next((track for track in override.tracks if track.subject == actor.id
                            and track.channel == ("hand.tap" if actor.action == "type" else "arm.reach")), None)
            if revised is not None and events:
                events = [Event(time=key.time, kind=events[0].kind) for key in revised.keys
                          if key.value >= .95 and key.time < duration]
            actor_events[actor.id] = events
            sounds.extend(events)
    for element in scene.elements:
        if element.effect == "static":
            continue
        key = (element.id, "element.effect")
        contact = [event for actor in scene.actors if actor.enabled and actor.target == element.id
                   for event in actor_events.get(actor.id, ()) if event.kind == "touch"]
        element_keys = pulse(sorted({e.time for e in contact}), duration, lead=.08, tail=.18) if contact else [
            Key(time=0, value=0), Key(time=duration * .37, value=.75), Key(time=duration * .71, value=.2),
            Key(time=duration, value=0),
        ]
        by_channel[key] = Track(subject=element.id, channel="element.effect", keys=element_keys)
    by_channel.update(((track.subject, track.channel), track) for track in override.tracks)
    camera = {
        "static": Shot(start=0),
        "push_in": Shot(start=0, zoom=1.025, end_zoom=1.14),
        "pull_out": Shot(start=0, zoom=1.14, end_zoom=1.025),
        "pan_left": Shot(start=0, center=(.535, .5), end_center=(.465, .5), zoom=1.11),
        "pan_right": Shot(start=0, center=(.465, .5), end_center=(.535, .5), zoom=1.11),
    }[scene.camera]
    timeline = Timeline(tracks=list(by_channel.values()), shots=override.shots or [camera],
                        sounds=sorted(override.sounds or sounds, key=lambda event: event.time),
                        dialogue=override.dialogue, captions=override.captions)
    timeline.check(scene, duration)
    return timeline


def as_motion(track: Track) -> MotionTrack:
    return MotionTrack(track.channel, [TrackKey(key.time, key.value, key.easing) for key in track.keys])


def for_storyboard(timeline: Timeline, source_seconds: float, duration: float) -> Timeline:
    """Retarget reviewed picture tracks. The story pipeline owns sound and captions."""
    ratio = duration / source_seconds
    tracks = []
    for track in timeline.tracks:
        keys = []
        for key in track.keys:
            time = min(duration, key.time * ratio)
            if not keys or time - keys[-1].time >= 1 / FPS:
                keys.append(key.model_copy(update={"time": time}))
        if keys:
            tracks.append(track.model_copy(update={"keys": keys}))
    shots = []
    for shot in timeline.shots:
        time = shot.start * ratio
        if time < duration and (not shots or time - shots[-1].start >= 1 / FPS):
            shots.append(shot.model_copy(update={"start": time}))
    return Timeline(tracks=tracks, shots=shots)
