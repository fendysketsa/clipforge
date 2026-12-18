"""Intelligent Scene & Motion Director for ClipForge.

Tahap perencanaan gerak: menganalisis adegan (dari metadata visi bila tersedia,
atau narasi sebagai fallback), lalu menyusun *motion plan* terstruktur JSON per
karakter dan per elemen lingkungan, memvalidasinya, dan menilai kualitasnya.

Modul ini sengaja tidak menduplikasi renderer. Ia memakai kembali
``animation_rig`` untuk model rig, easing, IK dan secondary motion, lalu
menghasilkan rencana yang bisa dikonsumsi ``long_animate``/Motlab/Remotion atau
backend deformasi/image-to-video bila tersedia.

Prinsip:
- Deterministik dan bisa diuji (tidak ada panggilan jaringan).
- Analisis visi bersifat opsional: bila tidak ada model, jatuh ke metadata/narasi.
- Tidak ada gerakan yang melanggar kontak fisik atau anatomi dasar.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
import hashlib
import json
import math
import re

import animation_rig as rig

SCHEMA_VERSION = 1

# ---------------------------------------------------------------------------
# Analisis adegan
# ---------------------------------------------------------------------------

ROLE_HINTS: dict[str, tuple[str, ...]] = {
    "grandmother": ("nenek", "grandma", "grandmother", "oma", "eyang putri"),
    "mother": ("ibu", "mama", "mother", "bunda", "emak"),
    "father": ("ayah", "papa", "father", "bapak"),
    "child": ("anak", "child", "gadis", "girl", "boy", "adik", "bayi"),
    "animal": ("kucing", "cat", "dog", "anjing", "burung", "bird"),
}

ENVIRONMENT_HINTS: dict[str, tuple[str, ...]] = {
    "water": ("air", "sungai", "river", "water", "danau", "laut"),
    "foliage": ("daun", "pohon", "leaves", "foliage", "tanaman", "rumput"),
    "fog": ("kabut", "fog", "mist", "asap"),
    "light": ("lampu", "lantern", "sinar", "light", "matahari"),
}

ACTION_HINTS: dict[str, tuple[str, ...]] = {
    "nod": ("mengangguk", "angguk", "nod"),
    "smile": ("tersenyum", "senyum", "smile"),
    "hug": ("memeluk", "peluk", "hug", "memeluk erat", "mempererat pelukan"),
    "stroke": ("mengusap", "usap", "stroke", "membelai"),
    "blink": ("berkedip", "kedip", "blink"),
    "open_eyes": ("membuka mata", "open eyes", "terbangun"),
    "tilt": ("memiringkan kepala", "miring", "tilt"),
    "laugh": ("tertawa", "laugh", "terkekeh"),
    "cry": ("menangis", "cry", "meneteskan air mata"),
    "walk": ("berjalan", "jalan", "walk"),
    "run": ("berlari", "lari", "run"),
}

FACE_CHANNELS = ("face.smile", "eyes.blink", "eyes.open", "face.brow", "face.mouth")
HEAD_CHANNELS = ("head.nod", "head.tilt", "head.turn")
ARM_CHANNELS = ("arm_l.reach", "arm_r.reach", "hand_l.stroke", "hand_r.stroke")
BODY_CHANNELS = ("body.breathe", "body.sway", "body.lean")
SECONDARY_CHANNELS = ("hair.sway", "cloth.sway")


def _text(value: object) -> str:
    return str(value or "").strip().casefold()


def _hits(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


def _stable_int(*parts: object) -> int:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return int(digest[:12], 16)


@dataclass
class SceneObject:
    id: str
    kind: str                      # character | animal | prop | environment
    label: str = ""
    identity: str = ""             # deskripsi visual stabil (tidak boleh berubah antar frame)
    expression: str = "neutral"
    pose: str = ""
    bbox: tuple[float, float, float, float] | None = None
    depth: float = 0.5             # 0 = paling jauh, 1 = paling dekat
    occluded_by: list[str] = field(default_factory=list)

    def role(self) -> str:
        text = _text(f"{self.label} {self.identity}")
        for role, words in ROLE_HINTS.items():
            if _hits(text, words):
                return role
        return "character" if self.kind == "character" else self.kind


@dataclass
class Interaction:
    kind: str                     # hug | touch | hold_hands | look_at
    parties: list[str]
    anchor: str = "chest"
    tolerance: float = 0.04


@dataclass
class SceneAnalysis:
    scene_id: str
    width: int = 1080
    height: int = 1920
    objects: list[SceneObject] = field(default_factory=list)
    interactions: list[Interaction] = field(default_factory=list)
    environment: list[str] = field(default_factory=list)
    narration: str = ""
    confidence: float = 0.0
    source: str = "fallback"       # vision | metadata | narration | fallback

    def characters(self) -> list[SceneObject]:
        return [o for o in self.objects if o.kind in ("character", "animal")]


def analyze_scene(metadata: dict | None = None, narration: str = "", *, scene_id: str = "scene") -> SceneAnalysis:
    """Bangun analisis dari metadata model visi, atau inferensi narasi sebagai fallback.

    ``metadata`` adalah keluaran model visi (opsional) dengan bentuk::

        {"objects": [{"id","kind","label","identity","expression","pose","bbox","depth"}],
         "interactions": [{"kind","parties","anchor"}],
         "environment": ["water","fog"]}

    Bila kosong/tidak lengkap, narasi dipakai untuk menebak peran dan aksi
    (confidence lebih rendah, ditandai ``source``).
    """
    analysis = SceneAnalysis(scene_id=scene_id, narration=narration)
    meta = metadata or {}
    for index, raw in enumerate(meta.get("objects") or []):
        if not isinstance(raw, dict):
            continue
        bbox = raw.get("bbox")
        analysis.objects.append(SceneObject(
            id=str(raw.get("id") or f"obj_{index + 1}"),
            kind=str(raw.get("kind") or "character"),
            label=str(raw.get("label") or ""),
            identity=str(raw.get("identity") or ""),
            expression=str(raw.get("expression") or "neutral"),
            pose=str(raw.get("pose") or ""),
            bbox=tuple(float(v) for v in bbox) if isinstance(bbox, (list, tuple)) and len(bbox) == 4 else None,
            depth=float(raw.get("depth", 0.5)),
            occluded_by=[str(v) for v in raw.get("occluded_by") or []],
        ))
    for raw in meta.get("interactions") or []:
        if isinstance(raw, dict) and raw.get("parties"):
            analysis.interactions.append(Interaction(
                kind=str(raw.get("kind") or "touch"),
                parties=[str(p) for p in raw["parties"]],
                anchor=str(raw.get("anchor") or "chest"),
            ))
    analysis.environment = [str(v) for v in meta.get("environment") or []]

    text = _text(narration)
    if analysis.objects:
        analysis.source = "vision" if meta.get("objects") else "metadata"
        analysis.confidence = float(meta.get("confidence", 0.85))
    else:
        # fallback: tebak jumlah & peran dari narasi
        roles: list[str] = []
        for role, words in ROLE_HINTS.items():
            if _hits(text, words):
                roles.append(role)
        for index, role in enumerate(roles):
            analysis.objects.append(SceneObject(
                id=f"{role}_{index + 1}", kind="animal" if role == "animal" else "character",
                label=role, identity=role, depth=0.5 + 0.1 * index,
            ))
        analysis.source = "narration" if roles else "fallback"
        analysis.confidence = 0.45 if roles else 0.2

    if not analysis.environment:
        analysis.environment = [name for name, words in ENVIRONMENT_HINTS.items() if _hits(text, words)]

    # interaksi dari narasi bila metadata tidak menyebutkannya
    if not analysis.interactions:
        ids = [o.id for o in analysis.characters()]
        if ids and _hits(text, ACTION_HINTS["hug"]):
            analysis.interactions.append(Interaction(kind="hug", parties=ids[:3]))
        elif len(ids) >= 2 and _hits(text, ACTION_HINTS["stroke"]):
            analysis.interactions.append(Interaction(kind="touch", parties=ids[:2]))

    # peran yang disebut narasi tapi tidak terdeteksi visi tetap masuk sebagai karakter virtual
    # (mis. wajah nenek tertutup atau di luar frame); identitasnya stabil dan ditandai.
    if analysis.objects and text:
        present = {o.role() for o in analysis.objects}
        for role, words in ROLE_HINTS.items():
            if role in present or not _hits(text, words):
                continue
            analysis.objects.append(SceneObject(
                id=f"{role}_{len(analysis.objects) + 1}", kind="character", label=role,
                identity=f"{role} (dari narasi)", depth=0.4,
            ))
    return analysis


# ---------------------------------------------------------------------------
# Struktur motion plan
# ---------------------------------------------------------------------------

EASINGS = ("linear", "ease_in", "ease_out", "ease_in_out")


@dataclass
class TrackKey:
    time: float
    value: float
    easing: str = "ease_in_out"
    source: str = "primary"        # primary | anticipation | follow_through | overlap | breathing | blink | secondary


@dataclass
class MotionTrack:
    channel: str
    keys: list[TrackKey] = field(default_factory=list)
    constraint: str | None = None

    def values(self) -> list[float]:
        return [k.value for k in self.keys]

    def signature(self) -> str:
        return self.channel.split(".")[-1] + ":" + ",".join(f"{k.time:.2f}={k.value:.2f}" for k in self.keys)


@dataclass
class Contact:
    parties: list[str]
    anchor: str
    start: float
    end: float
    tolerance: float = 0.04


@dataclass
class CharacterPlan:
    character_id: str
    role: str
    identity: str
    engine: str = "deform"         # layer | deform | i2v
    tracks: list[MotionTrack] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)

    def channel(self, name: str) -> MotionTrack | None:
        return next((t for t in self.tracks if t.channel == name), None)


@dataclass
class EnvironmentPlan:
    element_id: str
    kind: str
    tracks: list[MotionTrack] = field(default_factory=list)


@dataclass
class MotionPlan:
    schema_version: int
    scene_id: str
    duration: float
    fps: int
    characters: list[CharacterPlan]
    environment: list[EnvironmentPlan]
    interactions: list[Interaction]
    engine_chain: list[str]
    source: str = "fallback"
    confidence: float = 0.0

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, payload: str | dict) -> "MotionPlan":
        data = json.loads(payload) if isinstance(payload, str) else payload
        characters = []
        for raw in data.get("characters") or []:
            tracks = [MotionTrack(channel=t["channel"], constraint=t.get("constraint"),
                                  keys=[TrackKey(**k) for k in t.get("keys") or []])
                      for t in raw.get("tracks") or []]
            contacts = [Contact(**c) for c in raw.get("contacts") or []]
            characters.append(CharacterPlan(
                character_id=raw["character_id"], role=raw.get("role", "character"),
                identity=raw.get("identity", ""), engine=raw.get("engine", "deform"),
                tracks=tracks, contacts=contacts, constraints=list(raw.get("constraints") or [])))
        environment = [EnvironmentPlan(element_id=e["element_id"], kind=e.get("kind", "environment"),
                                       tracks=[MotionTrack(channel=t["channel"], constraint=t.get("constraint"),
                                                           keys=[TrackKey(**k) for k in t.get("keys") or []])
                                               for t in e.get("tracks") or []])
                       for e in data.get("environment") or []]
        interactions = [Interaction(**{**i, "parties": list(i.get("parties") or [])}) for i in data.get("interactions") or []]
        return cls(schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
                   scene_id=str(data.get("scene_id", "scene")), duration=float(data.get("duration", 0)),
                   fps=int(data.get("fps", 30)), characters=characters, environment=environment,
                   interactions=interactions, engine_chain=list(data.get("engine_chain") or []),
                   source=str(data.get("source", "fallback")), confidence=float(data.get("confidence", 0)))


# ---------------------------------------------------------------------------
# Motion planner
# ---------------------------------------------------------------------------

def _ease_for(kind: str) -> str:
    return {
        "nod": "ease_in_out", "tilt": "ease_out", "hug": "ease_in_out",
        "stroke": "ease_in_out", "blink": "ease_in", "smile": "ease_out",
        "breathe": "ease_in_out", "water": "linear", "fog": "linear",
        "foliage": "ease_in_out", "anticipation": "ease_in", "settle": "ease_out",
    }.get(kind, "ease_in_out")


def _keys(start: float, duration: float, peak: float, *, kind: str = "primary",
          overshoot: float = 0.12, settle: bool = True, limit: float | None = None) -> list[TrackKey]:
    """Keyframe: anticipation kecil -> gerak utama -> overshoot -> settle."""
    anticipation = TrackKey(max(0.0, start - duration * 0.18), -peak * 0.12, _ease_for("anticipation"), "anticipation")
    main = TrackKey(start + duration * 0.38, peak, _ease_for(kind), "primary")
    over = TrackKey(start + duration * 0.72, peak * (1 + overshoot), _ease_for("settle"), "follow_through")
    keys = [anticipation, main, over]
    if settle:
        keys.append(TrackKey(start + duration, 0.0, "ease_out", "overlap"))
    if limit is not None:
        for key in keys:
            key.time = min(key.time, limit)
        unique: dict[float, TrackKey] = {}
        for key in keys:
            unique[round(key.time, 3)] = key
        keys = sorted(unique.values(), key=lambda k: k.time)
    return keys


def _blink_schedule(start: float, end: float, seed: int) -> list[TrackKey]:
    """Kedipan tidak seragam: interval dan durasi bervariasi per karakter."""
    start = max(0.0, min(start, end))
    if start >= end - 0.05:
        return [TrackKey(max(0.0, start), 0.0, "linear", "blink")]
    keys: list[TrackKey] = [TrackKey(start, 0.0, "linear", "blink")]
    t = start + 1.4 + (seed % 7) * 0.11
    index = 0
    while t < end - 0.25:
        jitter = ((seed * (index + 3) * 2654435761) >> 8) % 900
        close = 0.06 + (jitter % 4) * 0.012
        keys.append(TrackKey(t, 1.0, "ease_in", "blink"))
        keys.append(TrackKey(t + close, 0.0, "ease_out", "blink"))
        t += 2.1 + jitter / 1000.0
        index += 1
    if end > keys[-1].time:
        keys.append(TrackKey(end, 0.0, "linear", "blink"))
    return keys


def _breathing(duration: float, seed: int, amplitude: float = 0.35) -> list[TrackKey]:
    period = 2.6 + (seed % 5) * 0.18
    phase = (seed % 13) / 13.0
    keys = []
    t = 0.0
    while t <= duration + 1e-6:
        value = amplitude * (0.5 + 0.5 * math.sin((t / period + phase) * math.tau))
        keys.append(TrackKey(round(t, 3), round(value, 4), "ease_in_out", "breathing"))
        t += period / 4
    return keys


def _secondary(track: MotionTrack, duration: float, lag: float = 0.12, gain: float = 0.3) -> MotionTrack:
    """Gerak susulan rambut/kain: tertinggal dan lebih kecil dari gerak utama."""
    keys = []
    for key in track.keys:
        time = min(duration, key.time + lag)
        keys.append(TrackKey(time, key.value * gain, "ease_out", "secondary"))
    return MotionTrack(channel=track.channel, keys=keys, constraint="secondary_of:" + track.channel)


def _role_context(role: str, narration: str, own_label: str = "") -> str:
    """Ambil kalimat narasi yang relevan untuk satu peran.

    Mencegah semua karakter menerima aksi yang sama dari narasi utuh.
    """
    words = ROLE_HINTS.get(role, ())
    label = _text(own_label)
    sentences = re.split(r"(?<=[.!?])\s+", narration or "")
    picked = [s for s in sentences if _hits(_text(s), words) or (label and label in _text(s))]
    return " ".join(picked)


def _character_actions(role: str, text: str, expression: str) -> list[str]:
    actions: list[str] = []
    for action, words in ACTION_HINTS.items():
        if _hits(text, words):
            actions.append(action)
    if expression and expression != "neutral":
        actions.append(expression)
    defaults = {
        "grandmother": ["nod", "smile"],
        "mother": ["tilt", "stroke"],
        "child": ["open_eyes", "blink", "smile"],
        "father": ["nod"],
    }.get(role, [])
    for action in defaults:
        if action not in actions:
            actions.append(action)
    # anak selalu berkedip; karakter lain juga, tapi lebih jarang
    if role == "child" and "blink" not in actions:
        actions.append("blink")
    return actions


def _character_plan(char: SceneObject, index: int, analysis: SceneAnalysis, duration: float, seed: int) -> CharacterPlan:
    role = char.role()
    context = _role_context(role, analysis.narration, char.label)
    text = _text(f"{context} {char.expression} {char.pose}")
    actions = _character_actions(role, text, char.expression)
    plan = CharacterPlan(character_id=char.id, role=role, identity=char.identity or role)

    # stagger tidak seragam: offset dan durasi bergantung hash identitas
    local_seed = _stable_int(seed, char.id)
    offset = 0.12 + (local_seed % 23) * 0.013 + index * 0.17
    span = max(0.8, duration - offset - 0.3)

    for action_index, action in enumerate(actions):
        start = offset + (action_index * span / max(1, len(actions))) * (0.72 + (local_seed % 5) * 0.05)
        length = min(1.9, max(0.8, span / max(1, len(actions)) * 0.9))
        peak = 1.0
        channel = ""
        if action in ("nod",):
            channel = "head.nod"
        elif action in ("tilt",):
            channel = "head.tilt"
        elif action in ("smile", "laugh", "cry"):
            channel = "face.smile" if action != "cry" else "face.mouth"
        elif action in ("blink",):
            plan.tracks.append(MotionTrack("eyes.blink", _blink_schedule(offset, duration - 0.2, local_seed)))
            continue
        elif action in ("open_eyes",):
            channel = "eyes.open"
        elif action in ("hug",):
            channel = "arm_l.reach"
            plan.constraints.append("contact:hug")
        elif action in ("stroke",):
            channel = "hand_r.stroke"
        elif action in ("walk", "run"):
            channel = "body.sway"
        if not channel:
            continue
        plan.tracks.append(MotionTrack(channel, _keys(start, length, peak, kind=action, limit=duration)))
        # follow-through / overlapping action untuk bagian lain
        if channel.startswith("head."):
            plan.tracks.append(MotionTrack("hair.sway", [TrackKey(min(duration, k.time + 0.1), k.value * 0.35, "ease_out", "secondary")
                                                        for k in _keys(start, length, peak, kind=action, limit=duration)]))
        if channel.startswith("arm_"):
            plan.tracks.append(MotionTrack("cloth.sway", [TrackKey(min(duration, k.time + 0.08), k.value * 0.25, "ease_out", "secondary")
                                                         for k in _keys(start, length, peak, kind=action, limit=duration)]))

    # napas selalu ada, amplitude bervariasi antar karakter
    amplitude = 0.22 + (local_seed % 7) * 0.04
    plan.tracks.append(MotionTrack("body.breathe", _breathing(duration, local_seed, amplitude)))
    plan.tracks.append(MotionTrack("body.sway", _keys(offset, min(2.2, span), 0.35 + (local_seed % 3) * 0.08, kind="tilt", limit=duration)))

    # kontak dari interaksi
    for interaction in analysis.interactions:
        if char.id in interaction.parties:
            plan.contacts.append(Contact(parties=list(interaction.parties), anchor=interaction.anchor,
                                         start=max(0.0, offset - 0.2), end=duration - 0.1,
                                         tolerance=interaction.tolerance))
    if plan.contacts:
        # semua pihak dalam kontak harus punya track lengan/tangan sebagai anchor
        if not any(t.channel.startswith(("arm_", "hand_")) for t in plan.tracks):
            plan.tracks.append(MotionTrack("arm_r.reach", _keys(offset, min(1.5, span), 0.7, kind="hug", limit=duration)))
        plan.constraints.append("root_motion_limited")
        plan.constraints.append("hand_anchor_preserved")
    return plan


def _environment_plan(kind: str, index: int, duration: float, seed: int) -> EnvironmentPlan:
    local_seed = _stable_int(seed, kind, index)
    plan = EnvironmentPlan(element_id=f"{kind}_{index + 1}", kind=kind)
    if kind == "water":
        keys = []
        t = 0.0
        while t <= duration:
            value = 0.55 + 0.3 * math.sin(t * 1.1 + local_seed % 10)
            keys.append(TrackKey(round(t, 3), round(value, 4), "linear", "primary"))
            t += 0.5
        plan.tracks.append(MotionTrack("water.flow", keys))
        plan.tracks.append(MotionTrack("water.shimmer", [TrackKey(k.time, round(k.value * 0.6, 4), "linear", "secondary") for k in keys]))
    elif kind == "foliage":
        keys = []
        t = 0.0
        while t <= duration:
            gust = max(0.0, math.sin(t * 0.7 + local_seed % 7)) ** 2
            keys.append(TrackKey(round(t, 3), round(0.15 + 0.8 * gust, 4), _ease_for("foliage"), "primary"))
            t += 0.35
        plan.tracks.append(MotionTrack("foliage.sway", keys))
    elif kind == "fog":
        keys = [TrackKey(round(t, 3), round(0.4 + 0.2 * math.sin(t * 0.25 + local_seed % 5), 4), "linear", "primary")
                for t in (0.0, duration / 2, duration)]
        plan.tracks.append(MotionTrack("fog.drift", keys))
    else:
        plan.tracks.append(MotionTrack(f"{kind}.pulse", [TrackKey(0.0, 0.5, "ease_in_out", "primary"),
                                                        TrackKey(duration, 0.7, "ease_in_out", "primary")]))
    return plan


def engine_chain(availability: dict | None, *, complex_characters: int = 0) -> list[str]:
    """Rantai engine hybrid dengan fallback otomatis.

    Urutan preferensi: i2v (bila backend tersedia dan gerak kompleks) -> deform -> layer.
    ``layer`` selalu tersedia sebagai jaring akhir.
    """
    have = {"i2v": False, "deform": True, "layer": True, **(availability or {})}
    chain: list[str] = []
    if have.get("i2v") and complex_characters:
        chain.append("i2v")
    if have.get("deform"):
        chain.append("deform")
    chain.append("layer")
    return chain


def plan_motion(analysis: SceneAnalysis, *, duration: float = 8.0, fps: int = 30,
                seed: int = 0, availability: dict | None = None) -> MotionPlan:
    """Hasilkan motion plan terstruktur dari analisis adegan + narasi."""
    if duration <= 0:
        raise ValueError("duration must be positive")
    characters = [ _character_plan(char, i, analysis, duration, seed) for i, char in enumerate(analysis.characters()) ]
    environment = [ _environment_plan(kind, i, duration, seed) for i, kind in enumerate(analysis.environment) ]
    complex_count = sum(1 for c in characters if len(c.tracks) >= 6)
    return MotionPlan(schema_version=SCHEMA_VERSION, scene_id=analysis.scene_id, duration=duration, fps=fps,
                      characters=characters, environment=environment, interactions=list(analysis.interactions),
                      engine_chain=engine_chain(availability, complex_characters=complex_count),
                      source=analysis.source, confidence=analysis.confidence)


# ---------------------------------------------------------------------------
# Validasi & QA
# ---------------------------------------------------------------------------

MIN_KEY_GAP = 0.04     # anti-flicker: dua key tidak boleh terlalu rapat


def validate_plan(plan: MotionPlan, rigs: dict[str, rig.Rig] | None = None) -> list[str]:
    errors: list[str] = []
    if plan.schema_version != SCHEMA_VERSION:
        errors.append(f"schema_version {plan.schema_version} != {SCHEMA_VERSION}")
    if plan.duration <= 0 or plan.fps <= 0:
        errors.append("duration/fps tidak valid")
    ids = [c.character_id for c in plan.characters]
    if len(ids) != len(set(ids)):
        errors.append("character_id duplikat")
    for character in plan.characters:
        if not character.identity:
            errors.append(f"{character.character_id}: identity kosong (risiko karakter berubah)")
        for track in character.tracks:
            times = [k.time for k in track.keys]
            if times != sorted(times):
                errors.append(f"{character.character_id}/{track.channel}: key tidak berurutan")
            if times and (times[0] < -1e-6 or times[-1] > plan.duration + 1e-6):
                errors.append(f"{character.character_id}/{track.channel}: key di luar durasi")
            for a, b in zip(times, times[1:]):
                if b - a < MIN_KEY_GAP - 1e-9:
                    errors.append(f"{character.character_id}/{track.channel}: key terlalu rapat ({b - a:.3f}s) -> flicker")
            if any(not math.isfinite(k.value) for k in track.keys):
                errors.append(f"{character.character_id}/{track.channel}: nilai non-finite")
        if "hand_anchor_preserved" in character.constraints:
            anchors = [t for t in character.tracks if t.channel.startswith(("hand_", "arm_"))]
            if not anchors or not all(any(0 <= k.value <= 1 for k in t.keys) for t in anchors):
                errors.append(f"{character.character_id}: kontak tidak punya anchor tangan yang valid")
        if "root_motion_limited" in character.constraints:
            for track in character.tracks:
                if track.channel.startswith("body.") and max((abs(k.value) for k in track.keys), default=0) > 1.2:
                    errors.append(f"{character.character_id}: root motion terlalu besar saat kontak -> pelukan bisa lepas")
        if rigs and character.character_id in rigs:
            bones = rigs[character.character_id].bone_names()
            for track in character.tracks:
                head = track.channel.split(".")[0]
                if head.startswith(("arm", "hand")) and "upper_arm_l" not in bones:
                    errors.append(f"{character.character_id}: rig tidak punya bone lengan untuk {track.channel}")
    # anti-seragam: tidak boleh semua karakter punya urutan track identik
    signatures = [tuple(t.channel for t in c.tracks) for c in plan.characters]
    if len(signatures) > 1 and len(set(signatures)) == 1:
        errors.append("semua karakter punya urutan track identik -> gerakan seragam")
    # kontak harus menyebut pihak yang ada
    known = set(ids)
    for interaction in plan.interactions:
        for party in interaction.parties:
            if party not in known:
                errors.append(f"interaksi {interaction.kind}: pihak {party!r} tidak dikenal")
    if not plan.engine_chain or plan.engine_chain[-1] != "layer":
        errors.append("engine_chain harus berakhir dengan fallback 'layer'")
    return errors


def assess_motion_quality(plan: MotionPlan) -> dict:
    """Skor 0-100 dengan alasan; bukan jaminan estetika, hanya konsistensi terukur."""
    scores = {"temporal_consistency": 100.0, "smoothness": 100.0, "contact": 100.0,
              "variation": 100.0, "coverage": 100.0}
    warnings: list[str] = []
    tracks = [t for c in plan.characters for t in c.tracks]
    if not tracks:
        return {"overall": 0.0, "scores": scores, "warnings": ["tidak ada track karakter"]}

    for character in plan.characters:
        for track in character.tracks:
            times = [k.time for k in track.keys]
            gaps = [b - a for a, b in zip(times, times[1:])]
            if any(g > 2.5 for g in gaps):
                scores["temporal_consistency"] -= 6
                warnings.append(f"{character.character_id}/{track.channel}: jeda key > 2.5s")
            jumps = [abs(b.value - a.value) for a, b in zip(track.keys, track.keys[1:])]
            if jumps and max(jumps) > 1.5:
                scores["smoothness"] -= 5
                warnings.append(f"{character.character_id}/{track.channel}: lompatan nilai besar")

    total_contacts = sum(len(c.contacts) for c in plan.characters)
    if total_contacts:
        anchored = sum(1 for c in plan.characters for t in c.tracks if t.channel.startswith(("arm_", "hand_")))
        if anchored == 0:
            scores["contact"] = 20
            warnings.append("ada kontak tapi tidak ada track tangan")
    else:
        scores["contact"] = 100

    easings = {k.easing for t in tracks for k in t.keys}
    sources = {k.source for t in tracks for k in t.keys}
    scores["variation"] = min(100.0, 25 * len(easings) + 10 * len(sources))

    expected = {"grandmother": ("head.", "face."), "mother": ("head.", "hand_"),
                "child": ("eyes.", "face.", "arm_")}
    covered = 0
    checked = 0
    for character in plan.characters:
        channels = {t.channel for t in character.tracks}
        for prefix in expected.get(character.role, ("body.",)):
            checked += 1
            covered += any(ch.startswith(prefix) for ch in channels)
    scores["coverage"] = 100.0 * covered / max(1, checked)

    for name in scores:
        scores[name] = max(0.0, min(100.0, scores[name]))
    overall = (scores["temporal_consistency"] * 0.25 + scores["smoothness"] * 0.25 +
               scores["contact"] * 0.2 + scores["variation"] * 0.15 + scores["coverage"] * 0.15)
    return {"overall": round(overall, 1), "scores": {k: round(v, 1) for k, v in scores.items()},
            "warnings": warnings}


# ---------------------------------------------------------------------------
# Integrasi
# ---------------------------------------------------------------------------

CHANNEL_BONES = {
    "head": ("head",), "face": ("head",), "eyes": ("head",), "hair": ("head",),
    "arm_l": ("upper_arm_l", "forearm_l"), "arm_r": ("upper_arm_r", "forearm_r"),
    "hand_l": ("hand_l",), "hand_r": ("hand_r",), "body": ("spine", "chest"),
    "cloth": ("chest",),
}


def to_rig_channels(plan: MotionPlan, rigs: dict[str, rig.Rig] | None = None) -> dict[str, dict[str, list[tuple[float, float]]]]:
    """Petakan track ke bone rig yang sudah ada (animasi_rig.default_rig)."""
    result: dict[str, dict[str, list[tuple[float, float]]]] = {}
    for character in plan.characters:
        bones: set[str] = set(rigs[character.character_id].bone_names()) if rigs and character.character_id in rigs else set(rig.default_rig(character.character_id).bones)
        mapped: dict[str, list[tuple[float, float]]] = {}
        for track in character.tracks:
            head = track.channel.split(".")[0]
            for bone in CHANNEL_BONES.get(head, ()):
                if bone in bones:
                    mapped.setdefault(bone, []).extend((k.time, k.value) for k in track.keys)
        for bone in mapped:
            mapped[bone].sort()
        result[character.character_id] = mapped
    return result


def summary(plan: MotionPlan) -> dict:
    return {
        "scene_id": plan.scene_id,
        "duration": plan.duration,
        "characters": [{"id": c.character_id, "role": c.role, "engine": c.engine,
                        "tracks": len(c.tracks), "contacts": len(c.contacts)} for c in plan.characters],
        "environment": [{"id": e.element_id, "kind": e.kind, "tracks": len(e.tracks)} for e in plan.environment],
        "engine_chain": plan.engine_chain,
        "source": plan.source,
        "confidence": plan.confidence,
    }
