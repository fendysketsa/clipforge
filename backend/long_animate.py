from __future__ import annotations

import ast
import base64
import hashlib
import html
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from http.client import RemoteDisconnected
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Callable, Generator
from story_performance import DialogueTurn
from urllib.parse import urlencode, urlparse

import cv2
import imageio_ffmpeg
import numpy as np
import horror_cinema

from llm import AIConfig, chat_completion, extract_json
from islamic_text import islamic_indonesian_tts_text, repair_islamic_asr_text
from channel_branding import watermark_filter, watermark_metadata
from remotion_story_renderer import (
    RemotionRenderError,
    render_story_with_remotion,
    write_hypit_script,
    write_story_article,
)
from motlab_story_renderer import MotlabRenderError, render_story_with_motlab, require_motlab_runtime, story_render_experiment

# Configure logging for Long Animate
_logger = logging.getLogger("long_animate")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(logging.Formatter('%(asctime)s [%(name)s] %(levelname)s: %(message)s'))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)


ProgressCallback = Callable[[int, str, str], None]
MAX_STORY_SCENES = 36


class LongAnimateImageError(RuntimeError):
    """Remote image generation failed and local fallback is not acceptable."""


class LongAnimateVideoError(RuntimeError):
    """Image-to-video generation failed and silent fallback is not acceptable."""


class StoryOutlineExpansionError(RuntimeError):
    """A short story premise could not be expanded into a production-ready script."""


@dataclass
class RenderMetrics:
    """Tracking metrics untuk Long Animate render."""
    total_time_seconds: float = 0.0
    storyboard_time: float = 0.0
    tts_time: float = 0.0
    tts_parallel_workers: int = 1
    image_gen_time: float = 0.0
    image_retry_count: int = 0
    motion_gen_time: float = 0.0
    render_shots_time: float = 0.0
    composite_time: float = 0.0
    qc_time: float = 0.0
    provider_used: str = "unknown"
    error_count: int = 0
    warning_count: int = 0
    disk_space_mb: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            k: v for k, v in self.__dict__.items()
            if not k.startswith("_")
        }


@dataclass
class AnimateScene:
    index: int
    title: str
    narration: str
    visual_prompt: str
    on_screen_text: str
    camera_motion: str
    color_mood: str
    narrative_role: str
    animation_direction: str = ""
    director_direction: str = ""
    property_direction: str = ""
    transition: str = "cinematic_dissolve"
    continuity_anchor: str = ""
    duration_hint: float = 0.0
    duration: float = 0.0
    voice_duration: float = 0.0
    image_provider: str = ""
    voice_provider: str = ""
    voice_gender: str = "neutral"
    voice_name: str = ""
    shot_prompts: list[str] = field(default_factory=list)
    qa_attempts: int = 0
    qa_score: float = 0.0
    visuals_locked: bool = False
    speech_tempo: float = 1.0
    # Word-boundary evidence emitted by the accepted TTS performance.  These
    # times are local to the fitted scene audio and are consumed by Remotion;
    # the displayed wording still comes from ``narration``.
    speech_words: list[dict[str, object]] = field(default_factory=list)
    dialogue_turns: list[DialogueTurn] = field(default_factory=list)
    keyframe_file: str = ""
    voice_rate: str = ""
    voice_pitch: str = ""


@dataclass
class AnimateStoryboard:
    title: str
    hook: str
    core_message: str
    art_bible: str
    character_bible: str
    scenes: list[AnimateScene]
    location_bible: str = ""
    director_bible: str = ""
    property_bible: str = ""


@dataclass
class AnimateShot:
    index: int
    scene_index: int
    shot_index: int
    shot_count: int
    title: str
    narration: str
    visual_prompt: str
    on_screen_text: str
    camera_motion: str
    color_mood: str
    framing: str = "medium"
    subject_placement: str = "center"
    camera_angle: str = "eye_level"
    animation_direction: str = ""
    director_direction: str = ""
    property_direction: str = ""
    transition: str = "cinematic_dissolve"
    continuity_anchor: str = ""
    visuals_locked: bool = False
    duration: float = 0.0
    image_provider: str = ""
    motion_provider: str = ""
    motion_source_url: str = ""
    motion_source_page: str = ""
    motion_creator: str = ""
    motion_license: str = ""
    motion_license_url: str = ""
    qa_attempts: int = 0
    qa_score: float = 0.0
    qa_reasons: list[str] = field(default_factory=list)
    keyframe_file: str = ""


@dataclass(frozen=True)
class StoryAudioAsset:
    path: Path
    title: str
    artist: str
    license: str
    license_url: str
    source_url: str
    moods: tuple[str, ...] = ()
    kinds: tuple[str, ...] = ()
    trim_start: float = 0.0
    max_duration: float = 0.8
    mix_gain: float = 0.1


@dataclass(frozen=True)
class StorySoundCue:
    time: float
    kind: str
    asset: StoryAudioAsset


STORYBOARD_SYSTEM_PROMPT = (
    "You are an animation director and storyboard editor fluent in Indonesian. Turn a user-authored script "
    "into a coherent, original story composed for the requested output aspect ratio. "
    "Every scene must materially advance the narrative. "
    "The first scene is a cold-open contract: show the concrete conflict, risk, result, or visual question immediately; "
    "never spend the opening on a logo, greeting, generic establishing shot, or context that does not prove the title promise. "
    "Treat the user's script as the only source of truth. Vary composition, scale, and camera around the scene's actual action. "
    "For every shot, establish where and when the action takes place using a recognizable feature of that location, "
    "motivated light, or a story-supported time cue. Make flashbacks and returns recognizable through those cues. "
    "Use a recurring prop to connect its state before and after the action. Show who handles it, how they interact "
    "with it, and what changes. Keep its appearance continuous. Whole-location views establish geography; close-ups "
    "show a specific action or change and cut back to the same place. "
    "Leave the sky and backgrounds quiet unless weather, celestial objects, or landmarks matter to that exact shot. "
    "Night alone calls for the location's practical light and visibility, not a decorative moon. "
    "For an explicit narrated process, on_screen_text may name two or three concrete objects in source order "
    "separated by an arrow (Air → Turbin → Listrik), only when every label occurs verbatim in that narration "
    "and the relationship is actually explained. This enables a word-timed animated diagram. "
    "Do not force diagrams onto emotional scenes or invent labels, statistics, relationships or an ending. "
    "Never default to an Indonesian, Islamic, child, family, "
    "school, mosque, or human scene unless that identity or setting is supported by the script. Never replace a "
    "requested subject with a generic boy, girl, Muslim child, teacher, ustaz, or family. A requested animal, "
    "object, vehicle, creature, profession, historical setting, fantasy world, or non-Indonesian location must remain "
    "that exact subject and world. Preserve explicit subject count, age, gender, species, clothing, props, action, "
    "location, time of day, weather, and visual style scene by scene. "
    "Avoid public-figure likenesses, logos, copyrighted characters, embedded text, fake quotations, graphic harm, "
    "and depictions of prophets or sacred figures. Define a precise character_bible only for characters that actually "
    "occur in the script; if there is no recurring character, say so and do not invent one. "
    "Each visual_prompt must describe exactly one uninterrupted camera shot and one visible moment: subject, action, setting, composition, camera, "
    "and lighting. The action must be concrete and physically visible; never use abstract actions such as "
    "preparing, realizing, thinking, or feeling without stating exactly what the hands and body are doing. "
    "Derive that physical action from the verbs and objects in the same narration, not merely from its broad theme. "
    "Do not repeat one pose or symbolic gesture across scenes. An invitation to viewers, a statement of belief, or "
    "an Islamic topic never implies a cheering crowd, raised palms, prayer pose, mosque, or hands toward camera. "
    "Raised hands are allowed only when the user's narration or user-authored VISUAL direction explicitly requests them. "
    "For any child bathing, swimming, wading, or playing in water, require fully covering age-appropriate modest "
    "swimwear or play clothes and wholesome wide/medium framing; never show nudity, transparent wet clothing, "
    "intimate washing, sensualization, voyeuristic angles, or body-part emphasis. "
    "Only include religious or cultural clothing when the script requests it or the stated setting unambiguously "
    "requires it. When it is requested, apply culturally correct gendered clothing: a woman wearing a hijab never "
    "wears a peci, kopiah, songkok, or any second hat over it; those caps are reserved for male characters. "
    "Whenever hands are visible, describe a relaxed natural pose with anatomically correct fingers and make every "
    "hand visibly connected through its wrist and forearm to its owner. Never introduce disembodied hands, floating "
    "limbs, anonymous foreground body parts, or extra background people not requested by the script. "
    "Return art_bible, character_bible, and visual_prompt as short plain descriptive strings, never JSON objects. "
    "Also define a location_bible for recurring places. Treat art_bible, character_bible, and location_bible as "
    "immutable continuity contracts, not suggestions. "
    "Act as a live-action film director as well as a storyboard artist. Define a director_bible covering motivated "
    "camera language, actor blocking, screen direction, depth staging, practical lighting, and emotional pacing. "
    "Define a property_bible listing only story-required hero props, set dressing, food, tools, vehicles, furniture, "
    "their material, condition, ownership, placement, and state changes. For each scene return director_direction and "
    "property_direction. Those fields must make the situation visually unmistakable and physically plausible. "
    "Never substitute a generic portrait for a workplace, shop, food stall, vehicle, room, or event named by the story. "
    "When the story names a profession or business, show its defining workspace and working properties at readable scale. "
    "Copy explicit NARASI/Narator wording verbatim; visual directions and production instructions are never narration. "
    "Never copy narration labels, scene headings, timestamps, or on-screen text into visual_prompt. "
    "Do not add claims that are absent from the script. "
    "Return strict JSON only."
)


_SCENE_HEADER_RE = re.compile(
    r"(?im)^\s*#{1,6}\s*(?:scene|adegan)\s*(\d+)\s*(?:[—–:-]\s*)?([^\n]*)$"
)


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _image_motion_strength() -> float:
    """Return a safe, bounded motion multiplier even with a malformed env value."""
    try:
        value = float(os.environ.get("LONG_ANIMATE_IMAGE_MOTION_STRENGTH", "1.35"))
    except (TypeError, ValueError):
        value = 1.35
    return max(0.70, min(1.80, value))


_OUTPUT_ASPECT_OVERRIDE: ContextVar[str | None] = ContextVar(
    "long_animate_output_aspect_override",
    default=None,
)


@contextmanager
def output_aspect_ratio(aspect: str) -> Generator[None, None, None]:
    """Apply request-local geometry without mutating process-wide environment."""
    token = _OUTPUT_ASPECT_OVERRIDE.set(aspect if aspect in {"9:16", "16:9"} else "16:9")
    try:
        yield
    finally:
        _OUTPUT_ASPECT_OVERRIDE.reset(token)


def _output_geometry() -> tuple[str, int, int]:
    aspect = (
        _OUTPUT_ASPECT_OVERRIDE.get()
        or os.environ.get("LONG_ANIMATE_OUTPUT_ASPECT_RATIO", "16:9").strip()
    )
    if aspect == "9:16":
        return aspect, 1080, 1920
    return "16:9", 1920, 1080


def _plain_text_value(value: object) -> str:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[", "(")) and stripped.endswith(("}", "]", ")")):
            try:
                parsed = ast.literal_eval(stripped)
            except (ValueError, SyntaxError):
                parsed = None
            if isinstance(parsed, (dict, list, tuple, set)):
                return _plain_text_value(parsed)
        return value
    if isinstance(value, dict):
        parts: list[str] = []
        for raw_key, raw_value in value.items():
            key = str(raw_key).replace("_", " ").strip()
            nested = _plain_text_value(raw_value)
            parts.append(f"{key}: {nested}" if nested else key)
        return ", ".join(part for part in parts if part)
    if isinstance(value, (list, tuple, set)):
        return ", ".join(part for item in value if (part := _plain_text_value(item)))
    return str(value or "")


def _clean_text(value: object, limit: int) -> str:
    clean = re.sub(r"\s+", " ", _plain_text_value(value)).strip()
    return repair_islamic_asr_text(clean)[:limit]


def _verified_story_audio_assets(kind: str) -> list[StoryAudioAsset]:
    """Load only bundled, hash-verified CC0 audio used by Generator Video."""
    if kind == "music":
        configured = os.environ.get("BACKGROUND_MUSIC_LIBRARY_DIR", "").strip()
        root = Path(configured) if configured else Path(__file__).resolve().parent / "assets" / "background_music"
        collection = "tracks"
    else:
        configured = os.environ.get("SOUND_EFFECT_LIBRARY_DIR", "").strip()
        root = Path(configured) if configured else Path(__file__).resolve().parent / "assets" / "sound_effects"
        collection = "effects"
    catalog_path = root / "catalog.json"
    try:
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    assets: list[StoryAudioAsset] = []
    for raw in payload.get(collection, []):
        if not isinstance(raw, dict) or str(raw.get("kind") or "") != kind:
            continue
        path = root / Path(str(raw.get("file") or "")).name
        expected_hash = str(raw.get("sha256") or "").casefold()
        if not path.is_file() or len(expected_hash) != 64:
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest().casefold() != expected_hash:
            continue
        assets.append(
            StoryAudioAsset(
                path=path,
                title=_clean_text(raw.get("title"), 120),
                artist=_clean_text(raw.get("artist"), 120),
                license=_clean_text(raw.get("license"), 60),
                license_url=_clean_text(raw.get("license_url"), 300),
                source_url=_clean_text(raw.get("source_url"), 500),
                moods=tuple(_clean_text(item, 40).casefold() for item in raw.get("moods", []) if item),
                kinds=tuple(_clean_text(item, 40).casefold() for item in raw.get("kinds", []) if item),
                trim_start=max(0.0, float(raw.get("trim_start") or 0.0)),
                max_duration=max(0.03, float(raw.get("max_duration") or 0.8)),
                mix_gain=max(0.01, min(0.35, float(raw.get("mix_gain") or 0.1))),
            )
        )
    return assets


def _story_music_mood(storyboard: AnimateStoryboard) -> str:
    text = " ".join(
        [storyboard.title, storyboard.hook, storyboard.core_message]
        + [f"{scene.narration} {scene.color_mood}" for scene in storyboard.scenes]
    ).casefold()
    if _has_any(text, ("bahaya", "misteri", "tegang", "ancaman", "gagal", "gelap", "jahat", "takut", "suspense")):
        return "suspense"
    if _has_any(text, ("berhasil", "bahagia", "harapan", "menang", "lucu", "ceria", "inspirasi", "uplifting")):
        return "hopeful"
    return "reflective"


def _select_story_music(storyboard: AnimateStoryboard) -> StoryAudioAsset | None:
    tracks = _verified_story_audio_assets("music")
    if not tracks:
        return None
    mood = _story_music_mood(storyboard)
    wanted = {
        "suspense": {"suspense", "tense", "dramatic", "dark"},
        "hopeful": {"hopeful", "happy", "uplifting", "inspirational", "bright"},
        "reflective": {"reflective", "calm", "ambient", "educational"},
    }[mood]
    return max(
        tracks,
        key=lambda track: (
            len(wanted.intersection(track.moods)),
            -len(track.title),
            track.path.name,
        ),
    )


def _plan_story_sound_cues(
    storyboard: AnimateStoryboard,
    shots: list[AnimateShot],
    *,
    transition_seconds: float,
) -> list[StorySoundCue]:
    """Place a few semantic accents, never a random effect on every cut."""
    effects = _verified_story_audio_assets("sound_effect")
    if not effects or not shots:
        return []
    by_kind = {
        cue_kind: asset
        for asset in effects
        for cue_kind in asset.kinds
    }
    scene_roles = {scene.index: scene.narrative_role for scene in storyboard.scenes}
    cursor = 0.0
    planned: list[StorySoundCue] = []
    last_time = -10.0
    for index, shot in enumerate(shots):
        text = f"{shot.narration} {shot.title}".casefold()
        role = scene_roles.get(shot.scene_index, "development")
        kind = ""
        if _has_any(text, ("tertawa", "tawa", "ngakak", "lucu")):
            kind = "laugh"
        elif role == "cold_open" and _has_any(
            text,
            ("bahaya", "misteri", "gagal", "ancaman", "jahat", "takut", "mengejutkan", "peringatan"),
        ):
            kind = "shock"
        elif role == "payoff_conclusion" or _has_any(
            text,
            ("akhirnya", "ternyata", "jawaban", "berhasil", "terungkap", "solusi"),
        ):
            kind = "emphasis"
        event_time = 0.18 if index == 0 else cursor + 0.04
        asset = by_kind.get(kind)
        if asset is not None and event_time - last_time >= 2.5:
            planned.append(StorySoundCue(time=event_time, kind=kind, asset=asset))
            last_time = event_time
        if len(planned) >= 3:
            break
        cursor += max(0.0, shot.duration - (transition_seconds if index < len(shots) - 1 else 0.0))
    return planned


def _story_audio_filter(
    *,
    duration: float,
    music_input_index: int | None,
    cues: list[StorySoundCue],
    cue_input_indices: list[int],
) -> str:
    filters = [
        "[1:a]highpass=f=65,lowpass=f=15500,aresample=48000,asplit=2[voice][sidechain]"
        if music_input_index is not None
        else "[1:a]highpass=f=65,lowpass=f=15500,aresample=48000[voice]"
    ]
    mix_labels = ["[voice]"]
    if music_input_index is not None:
        fade_out_start = max(0.0, duration - min(1.25, duration * 0.12))
        filters.append(
            f"[{music_input_index}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={min(0.8, duration / 4):.3f},"
            f"afade=t=out:st={fade_out_start:.3f}:d={max(0.2, duration - fade_out_start):.3f},"
            "highpass=f=45,lowpass=f=14500,volume=0.13[music]"
        )
        filters.append(
            "[music][sidechain]sidechaincompress=threshold=0.010:ratio=10:attack=14:release=300[ducked]"
        )
        mix_labels.append("[ducked]")
    for cue_index, (cue, input_index) in enumerate(zip(cues, cue_input_indices, strict=True)):
        delay_ms = max(0, round(cue.time * 1000))
        label = f"sfx{cue_index}"
        filters.append(
            f"[{input_index}:a]atrim=start={cue.asset.trim_start:.3f}:duration={cue.asset.max_duration:.3f},"
            f"asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, cue.asset.max_duration - 0.12):.3f}:d=0.12,"
            f"volume={cue.asset.mix_gain:.3f},adelay={delay_ms}|{delay_ms}[{label}]"
        )
        mix_labels.append(f"[{label}]")
    filters.append(
        "".join(mix_labels)
        + f"amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        "loudnorm=I=-16:TP=-1.2:LRA=10,alimiter=limit=0.96:attack=5:release=80,"
        f"apad,atrim=0:{duration:.3f}[aout]"
    )
    return ";".join(filters)


def _sentence_chunks(script: str, target_words: int = 38, max_chunks: int = 14) -> list[str]:
    """Prefer one complete narration sentence per scene without dropping long scripts."""
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n+", script) if item.strip()]
    sentences: list[str] = []
    for paragraph in paragraphs or [script]:
        sentences.extend(
            item.strip()
            for item in re.split(r"(?<=[.!?])\s+", paragraph)
            if item.strip()
        )
    if len(sentences) <= max_chunks:
        return sentences
    total_words = sum(len(sentence.split()) for sentence in sentences)
    target_words = max(target_words, math.ceil(total_words / max_chunks))
    chunks: list[str] = []
    current: list[str] = []
    word_count = 0
    for sentence in sentences:
        words = sentence.split()
        if current and word_count + len(words) > target_words:
            chunks.append(" ".join(current))
            current = []
            word_count = 0
        current.append(sentence)
        word_count += len(words)
    if current:
        chunks.append(" ".join(current))
    while len(chunks) > max_chunks:
        tail = chunks.pop()
        chunks[-1] = f"{chunks[-1]} {tail}"
    return chunks


def _strip_script_markup(value: str) -> str:
    value = re.sub(r"(?m)^\s*#{1,6}\s*", "", value)
    value = re.sub(r"\*{1,3}|_{1,3}|`+", "", value)
    value = value.strip().strip("\"'“”‘’ ")
    return re.sub(r"\s+", " ", value).strip()


def _visual_only(value: str) -> str:
    value = re.split(
        r"(?is)(?:teks\s*(?:layar|di\s+layar)|on[- ]screen\s+text|narasi|narration)\s*:",
        value,
        maxsplit=1,
    )[0]
    value = re.split(r"(?im)^\s*#{1,6}\s*(?:scene|adegan)\b", value, maxsplit=1)[0]
    return _strip_script_markup(value)


def _single_visible_moment(value: str) -> str:
    """Keep an image prompt on one renderable shot instead of a contact sheet."""
    clean = _visual_only(value)
    sentences = [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+|\n+", clean)
        if item.strip()
    ]
    rejected = (
        "montase",
        "kalender",
        "variasi shot",
        "variasi medium",
        "transisi",
        "tampilkan teks",
        "tambahkan teks",
        "subtitle",
        "negative prompt",
        "durasi akhir",
    )
    candidates = [
        sentence
        for sentence in sentences
        if not any(token in sentence.casefold() for token in rejected)
    ]

    def visible_score(sentence: str) -> int:
        lowered = sentence.casefold()
        score = 0
        if re.search(
            r"\b(?:anak|bayi|remaja|pria|wanita|laki-laki|perempuan|ibu|ayah|guru|"
            r"ustaz|ustadz|dokter|petani|nelayan|astronaut|ilmuwan|robot|hewan|kucing|"
            r"anjing|burung|ikan|mobil|motor|kapal|pesawat|kereta|rumah|gedung|gunung|"
            r"hutan|laut|planet|ia|nenek|kakek|pemuda|gadis|lelaki|pedagang)\b",
            lowered,
        ):
            score += 4
        if any(
            token in lowered
            for token in (
                "tangan", "berdiri", "duduk", "berjalan", "berlari", "terbang", "berenang",
                "membaca", "menulis", "membuka", "meletakkan", "membasuh", "menutup",
                "menyimpan", "menoleh", "mengangkat", "mendorong", "menarik", "memasak",
                "menanam", "memperbaiki", "mendarat", "meledak", "runtuh", "menyala",
                "membeli", "sarapan", "menyeberang", "menghampiri", "menggandeng", "berpamitan",
            )
        ):
            score += 2
        if any(token in lowered for token in ("suasana", "cahaya matahari", "burung terdengar")):
            score -= 2
        if "?" in sentence or re.match(r'^["“]', sentence):
            score -= 6
        if re.search(r"(?i)^(?:pesan moral|pertanyaan penutup|terkadang,|kebaikan terbesar)", sentence):
            score -= 8
        return score

    selected = max(candidates, key=visible_score) if candidates else clean
    selected = re.sub(
        r"(?i)^(?:awali video dengan|lanjutkan dengan|selanjutnya,?|perlihatkan|tampilkan)\s+",
        "",
        selected,
    )
    selected = re.sub(r"(?i)^(?:pada\s+hari\s+berikutnya|setelah\s+selesai|pada\s+bagian\s+penutup),\s*", "", selected)
    selected = re.split(
        r"(?i),\s*(?=(?:lalu|kemudian|tersenyum|membaca|meletakkan|menutup|menyimpan)\b)|\s+(?:lalu|kemudian)\s+",
        selected,
        maxsplit=1,
    )[0]
    words = selected.split()
    if len(words) > 58:
        selected = " ".join(words[:58]).rstrip(" ,;:-") + "."
    return selected


def _grounded_narration_visual(narration: str) -> str:
    """Use an action from this narration when an AI scene has lost its meaning."""
    action_text = re.sub(r'["“][^"”]*["”]', ' ', narration)
    action_text = re.sub(r"(?is)\b(?:pesan moral|pertanyaan penutup)\s*:.*$", "", action_text)
    action_text = re.sub(r"\s+", " ", action_text).strip(' "“”')
    return _clean_text(_single_visible_moment(action_text or narration), 650)


def _placeholder_direction(value: str) -> bool:
    return bool(
        not value.strip()
        or len(value.split()) < 6
        or re.search(r"(?i)\b(?:blocking,? kamera,? depth,? cahaya|posisi,? kondisi)\b", value)
    )


def _nonvisual_story_copy(value: str) -> bool:
    return bool(re.search(
        r"(?i)^\s*(?:[\"“]|terima kasih|tidak perlu|iya,? nak|mau menyeberang|"
        r"pesan moral|pertanyaan penutup|kalau kamu|semoga allah|doakan saja)", value,
    ))


def _align_scene_direction(scene: dict[str, object], *, force: bool = False) -> None:
    """Keep visual/blocking/props coupled when source narration replaces AI copy."""
    narration = str(scene["narration"])
    visual = str(scene.get("visual") or "")
    if force or _nonvisual_story_copy(visual) or len(visual.split()) < 8:
        visual = _grounded_narration_visual(narration)
        scene["visual"] = visual
    context = f"{visual} {narration}"
    if force or _placeholder_direction(str(scene.get("director_direction") or "")):
        scene["director_direction"] = _scene_director_direction(context, "push_in")
    if force or _placeholder_direction(str(scene.get("property_direction") or "")):
        scene["property_direction"] = _scene_property_direction(context)


def _visible_shot_moments(value: str, max_shots: int = 3) -> list[str]:
    """Split sequential physical actions into renderable still-image shots."""
    clean = _visual_only(value)
    if not clean:
        return []
    pieces = re.split(
        r"(?<=[.!?])\s+|\s*[;]\s*|\s+(?:lalu|kemudian|setelah itu|sesudah itu)\s+",
        clean,
        flags=re.IGNORECASE,
    )
    action_prefix = (
        r"(?:membuka|menutup|berjalan|berlari|duduk|berdiri|menoleh|mengangkat|meletakkan|"
        r"menempelkan|memindai|memperbaiki|mengunci|menarik|mendorong|turun|naik|terbang|"
        r"opens?|closes?|walks?|runs?|sits?|stands?|turns?|lifts?|places?|scans?|repairs?|locks?|flies?)"
    )
    subject = ""
    first_piece = pieces[0].strip() if pieces else ""
    subject_match = re.match(rf"(?i)^(.{{2,90}}?)\s+(?={action_prefix}\b)", first_piece)
    if subject_match:
        subject = subject_match.group(1).strip(" ,;:-")
    shots: list[str] = []
    for piece_index, piece in enumerate(pieces):
        if piece_index > 0 and subject and re.match(rf"(?i)^\s*{action_prefix}\b", piece):
            piece = f"{subject} {piece.strip()}"
        moment = _single_visible_moment(piece)
        if len(moment.split()) < 3:
            continue
        if moment.casefold() not in {item.casefold() for item in shots}:
            shots.append(_clean_text(moment, 650))
        if len(shots) >= max(1, max_shots):
            break
    return shots or [_single_visible_moment(clean)]


def _short_on_screen_text(value: str, max_words: int = 6, max_chars: int = 48) -> str:
    clean = _strip_script_markup(value)
    words = clean.split()
    selected = words[:max_words]
    if (
        len(words) > len(selected)
        and selected
        and selected[-1].casefold().strip(".,") in {"dan", "atau", "yang", "untuk", "dari"}
    ):
        selected.append(words[len(selected)])
    shortened = " ".join(selected)
    if len(shortened) > max_chars:
        shortened = shortened[:max_chars].rsplit(" ", 1)[0]
    return shortened.rstrip(" ,;:-")


def _viewer_on_screen_text(value: str) -> str:
    """Remove internal storyboard headings while preserving real viewer copy."""
    clean = _short_on_screen_text(value, max_words=12, max_chars=96)
    if re.match(
        r"(?i)^\s*(?:adegan|scene|bagian|chapter)\s*\d+\s*(?:[:\-—–]|$)",
        clean,
    ):
        return ""
    return clean


def _extract_quoted_text(value: str, marker_pattern: str) -> str:
    match = re.search(
        rf"(?is){marker_pattern}.{{0,90}}?[\"“]([^\"”]+)[\"”]",
        value,
    )
    return _strip_script_markup(match.group(1)) if match else ""


def _clean_dialogue_turns(value: object) -> list[DialogueTurn]:
    """Normalize an ordered speaker script without inventing dialogue."""
    from story_performance import DELIVERIES, GESTURES, REGISTERS, SHOTS, bounded_pause, optional_choice
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            value = []
    if not isinstance(value, list):
        return []
    turns: list[DialogueTurn] = []
    for raw in value[:24]:
        if not isinstance(raw, dict):
            continue
        speaker = _clean_text(raw.get("speaker") or raw.get("character"), 48).strip(" :")
        text = _clean_text(raw.get("text") or raw.get("dialogue") or raw.get("line"), 900)
        gender = _clean_text(raw.get("gender"), 16).casefold()
        if not speaker or not text:
            continue
        if gender not in {"male", "female", "neutral"}:
            gender = "neutral"
        turn: DialogueTurn = {"speaker": speaker, "gender": gender, "text": text}
        if register := optional_choice(raw.get("register"), REGISTERS):
            turn["register"] = register
        if delivery := optional_choice(raw.get("delivery"), DELIVERIES):
            turn["delivery"] = delivery
        if shot := optional_choice(raw.get("shot"), SHOTS):
            turn["shot"] = shot
        if gesture := optional_choice(raw.get("gesture"), GESTURES):
            turn["gesture"] = gesture
        if phrasing := _clean_text(raw.get("spoken_text"), 900):
            turn["spoken_text"] = phrasing
        if (pause := bounded_pause(raw.get("pause_ms"))) is not None:
            turn["pause_ms"] = pause
        turns.append(turn)
    return turns


def _parse_scene_dialogue(body: str) -> list[DialogueTurn]:
    match = re.search(r"(?im)^\s*DIALOG\s+JSON\s*:\s*(\[[^\n]*\])\s*$", body)
    return _clean_dialogue_turns(match.group(1)) if match else []


def _safe_keyframe_file(value: object) -> str:
    clean = str(value or "").strip().replace("\\", "/").lstrip("/")
    if not clean or ".." in Path(clean).parts:
        return ""
    if not re.fullmatch(r"storyboards/[a-f0-9]{16,64}/scene_\d{2}\.png", clean):
        return ""
    return clean


def _resolve_storyboard_keyframe(value: str) -> Path | None:
    relative = _safe_keyframe_file(value)
    if not relative:
        return None
    root = (Path(__file__).resolve().parent / "outputs").resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _render_storyboard_character_motion(shot: AnimateShot, image_path: Path, scene_dir: Path) -> Path | None:
    from image_motion_scene import Scene, open_image, storyboard_rig_path
    root = Path(__file__).resolve().parent / "data" / "image-motion"
    binding = storyboard_rig_path(root, _safe_keyframe_file(shot.keyframe_file))
    if not binding.is_file():
        return None
    from hashlib import sha256
    from image_motion_render import render
    from image_motion_timeline import FPS, Timeline, compile_timeline, for_storyboard
    try:
        settings = json.loads(binding.read_text(encoding="utf-8"))
        art = image_path.read_bytes()
        if settings["version"] != 1 or settings["image_sha256"] != sha256(art).hexdigest():
            shot.qa_reasons.append("Rig karakter berasal dari keyframe lama. Perbarui preview di editor.")
            return None
        scene = Scene.model_validate(settings["scene"])
        duration = max(1, round(shot.duration * FPS)) / FPS
        override = for_storyboard(Timeline.model_validate(settings["timeline"]), settings["source_seconds"], duration)
        timeline = compile_timeline(scene, duration, override, settings["seed"])
        output = scene_dir / f"character-motion_{shot.index:02}.mp4"
        qc = render(open_image(art), scene, timeline, output, duration=duration, size=_output_geometry()[1:],
                    intensity=settings["intensity"], seed=settings["seed"], video_only=True)
        if not qc["passed"] or not qc["rendered_layers"]:
            raise ValueError("Pemeriksaan teknis gerak karakter gagal.")
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise LongAnimateVideoError(f"Animasi karakter adegan {shot.scene_index} gagal: {exc}") from exc
    shot.motion_provider = "local_character_cutout"
    shot.qa_reasons.extend(qc["notes"])
    return output


def _directed_paragraph_sections(script: str) -> list[dict[str, object]]:
    """Parse prose prompts that explicitly separate narrator copy from visuals."""
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n+", script) if item.strip()]
    sections: list[dict[str, object]] = []
    narrator_marker = re.compile(
        r"(?is)\bnarator\s+(?:berkata|menjelaskan|menutup(?:\s+dengan\s+kalimat)?)\s*"
    )
    for paragraph in paragraphs:
        marker = narrator_marker.search(paragraph)
        if marker is None:
            continue
        tail = paragraph[marker.end() :].lstrip(" :,.-")
        quoted = re.match(r'^[\"“]([^\"”]+)[\"”]', tail, flags=re.DOTALL)
        if quoted:
            narration = _strip_script_markup(quoted.group(1))
        else:
            narration = re.sub(r"(?i)^bahwa\s+", "", tail).strip()
            narration = _strip_script_markup(narration)

        visual_source = paragraph[: marker.start()]
        label_positions = [
            match.start()
            for pattern in (
                r"(?is)\btampilkan\s+(?:judul|teks)",
                r"(?is)\btambahkan\s+teks",
            )
            if (match := re.search(pattern, visual_source)) is not None
        ]
        if label_positions:
            visual_source = visual_source[: min(label_positions)]
        visuals = _visible_shot_moments(visual_source)
        visual = visuals[0] if visuals else ""
        on_screen_text = _short_on_screen_text(_extract_quoted_text(
            paragraph,
            r"(?:tampilkan|tambahkan)\s+(?:judul\s+di\s+layar|teks(?:\s+penutup)?(?:\s+secara\s+bergantian)?)\s*:?,?",
        ))
        if len(narration.split()) < 3 or not visual:
            continue
        sections.append(
            {
                "title": _clean_text(on_screen_text, 48) or _scene_title(narration, len(sections)),
                "narration": _clean_text(narration, 900),
                "visual": _clean_text(visual, 650),
                "visuals": visuals,
                "on_screen_text": _clean_text(on_screen_text, 48),
            }
        )
    return _collapse_repeated_voice_sections(sections) if len(sections) >= 3 else []


def _spoken_section_fingerprint(section: dict[str, object]) -> str:
    """Return a conservative identity for a substantial spoken passage.

    Short dramatic replies may intentionally repeat.  The guard therefore
    targets only full-sentence passages, which is the failure mode that used to
    create several identical TTS scenes at the end of generated stories.
    """
    turns = _clean_dialogue_turns(section.get("dialogue_turns"))
    spoken = " ".join(turn["text"] for turn in turns) if turns else str(section.get("narration") or "")
    normalized = re.sub(r"[^\w]+", " ", spoken.casefold(), flags=re.UNICODE).strip()
    return normalized if len(normalized.split()) >= 6 and len(normalized) >= 28 else ""


def _collapse_repeated_voice_sections(
    sections: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Remove consecutive duplicate voice scenes before TTS and ImageGen.

    At least three storyboard cards are retained.  If collapsing would make a
    valid storyboard too short, the redundant card becomes a silent visual
    beat instead of replaying the same voice-over.
    """
    if len(sections) < 3:
        return sections
    duplicate_indexes: set[int] = set()
    previous_fingerprint = ""
    for index, section in enumerate(sections):
        fingerprint = _spoken_section_fingerprint(section)
        if fingerprint and fingerprint == previous_fingerprint:
            duplicate_indexes.add(index)
        previous_fingerprint = fingerprint
    if not duplicate_indexes:
        return sections
    if len(sections) - len(duplicate_indexes) >= 3:
        return [section for index, section in enumerate(sections) if index not in duplicate_indexes]
    result: list[dict[str, object]] = []
    for index, section in enumerate(sections):
        copy = dict(section)
        if index in duplicate_indexes:
            copy["narration"] = ""
            copy["dialogue_turns"] = []
        result.append(copy)
    return result


def _scene_sections(script: str) -> list[dict[str, object]]:
    """Parse explicit Markdown Scene/Adegan blocks without leaking production labels."""
    matches = list(_SCENE_HEADER_RE.finditer(script))
    if len(matches) < 3:
        return _directed_paragraph_sections(script)
    sections: list[dict[str, object]] = []
    for index, match in enumerate(matches[:MAX_STORY_SCENES]):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(script)
        body = script[match.end() : end].strip()
        title = re.sub(r"\s*\([^)]*\)\s*$", "", match.group(2)).strip(" —–:-")

        text_match = re.search(
            r"(?is)(?:teks\s*(?:layar|di\s+layar)|on[- ]screen\s+text)\s*:\s*"
            r"(?:[\"“](.*?)[\"”]|([^\n]+))",
            body,
        )
        on_screen_text = _short_on_screen_text(
            (text_match.group(1) or text_match.group(2)) if text_match else ""
        )
        dialogue_turns = _parse_scene_dialogue(body)
        keyframe_match = re.search(
            r"(?im)^\s*KEYFRAME\s*:\s*([^\n]+)\s*$",
            body,
        )
        keyframe_file = _safe_keyframe_file(keyframe_match.group(1) if keyframe_match else "")

        narration_match = re.search(
            r"(?is)(?:narasi|narration)\s*:\s*(.*?)"
            r"(?=\n\s*(?:visual|gambar|arahan\s+sutradara|director\s+direction|properti\s+adegan|scene\s+props|"
            r"dialog\s+json|keyframe|teks\s*(?:layar|di\s+layar)|on[- ]screen\s+text)\s*:|\Z)",
            body,
        )
        narration = _strip_script_markup(narration_match.group(1)) if narration_match else ""
        if narration.casefold() in {"-", "hening", "[hening]", "tanpa narasi", "no narration"}:
            narration = ""

        visual_match = re.search(
            r"(?is)(?:visual|gambar)\s*:\s*(.*?)"
            r"(?=\n\s*(?:narasi|narration|arahan\s+sutradara|director\s+direction|properti\s+adegan|scene\s+props|"
            r"dialog\s+json|keyframe|teks\s*(?:layar|di\s+layar)|on[- ]screen\s+text)\s*:|\Z)",
            body,
        )
        director_match = re.search(
            r"(?im)^\s*(?:arahan\s+sutradara|director\s+direction)\s*:\s*(.+)$",
            body,
        )
        property_match = re.search(
            r"(?im)^\s*(?:properti\s+adegan|scene\s+props)\s*:\s*(.+)$",
            body,
        )

        label_positions = [
            item.start()
            for item in (
                re.search(r"(?is)teks\s*(?:layar|di\s+layar)\s*:", body),
                re.search(r"(?is)on[- ]screen\s+text\s*:", body),
                re.search(r"(?is)(?:narasi|narration)\s*:", body),
                re.search(r"(?is)(?:visual|gambar)\s*:", body),
                re.search(r"(?is)(?:arahan\s+sutradara|director\s+direction)\s*:", body),
                re.search(r"(?is)(?:properti\s+adegan|scene\s+props)\s*:", body),
                re.search(r"(?im)^\s*DIALOG\s+JSON\s*:", body),
                re.search(r"(?im)^\s*KEYFRAME\s*:", body),
            )
            if item is not None
        ]
        visual_source = (
            visual_match.group(1)
            if visual_match
            else (body[: min(label_positions)] if label_positions else body)
        )
        visuals = _visible_shot_moments(visual_source)
        visual_source = visuals[0] if visuals else ""
        if not narration and narration_match is None:
            narration = visual_source
        if not visual_source:
            visual_source = narration
        if not visual_source:
            continue
        sections.append(
            {
                "title": _clean_text(title, 64),
                # Narration is also the TTS source. A 900-character cap used
                # to silently cut long outline-derived scenes mid-sentence.
                "narration": _clean_text(narration, 5000),
                "visual": _clean_text(visual_source, 900),
                "visuals": visuals,
                "on_screen_text": on_screen_text,
                "dialogue_turns": dialogue_turns,
                "keyframe_file": keyframe_file,
                "director_direction": _clean_text(
                    director_match.group(1) if director_match else "",
                    900,
                ),
                "property_direction": _clean_text(
                    property_match.group(1) if property_match else "",
                    1100,
                ),
            }
        )
    return _collapse_repeated_voice_sections(sections) if len(sections) >= 3 else []


def _character_bible(script: str) -> str:
    explicit = re.search(
        r"(?im)^\s*(?:karakter\s+konsisten|character\s+bible|karakter)\s*:\s*(.+)$",
        script,
    )
    if explicit:
        details = _clean_text(explicit.group(1), 900)
        # Labels such as "komedi sekolah, drama, persahabatan" describe a
        # genre, not a reusable character design. Treating them as identity
        # facts makes the image model fill in arbitrary stock pupils instead
        # of preserving the named subject from the narration.
        identity_evidence = (
            r"\b(?:bernama|berusia|seorang|mengenakan|memakai|berambut|berkulit|bertubuh|"
            r"named|aged|wearing|woman|man|girl|boy|hair|fur|scales|"
            r"robot|android|cyborg|kucing|anjing|burung|ikan|naga|dinosaurus)\b"
        )
        if (
            details
            and details.casefold() not in {"-", "tidak ada", "none", "no recurring character"}
            and re.search(identity_evidence, details, flags=re.IGNORECASE)
        ):
            return (
                "Recurring character continuity: preserve only these explicitly requested identities, including "
                "their face or defining shape, age, species, body proportions, clothing, equipment, and colors in "
                f"every applicable scene. Script character facts: {details}"
            )
    cues = (
        "anak",
        "pria",
        "wanita",
        "laki-laki",
        "perempuan",
        "ustaz",
        "ustadz",
        "guru",
        "ibu",
        "ayah",
        "tokoh",
        "karakter",
        "nenek", "kakek", "pemuda", "gadis", "lelaki", "pedagang",
        "mengenakan",
        "memakai",
    )
    identity_markers = (
        "seorang",
        "berusia",
        "mengenakan",
        "memakai",
        "berbaju",
        "berpeci",
        "berjilbab",
        "berambut",
        "berkulit",
        "ramah",
        "tinggi",
        "pendek",
    )
    candidates: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", script):
        clean = _strip_script_markup(sentence)
        lowered = clean.casefold()
        named_action = re.search(
            r"\b(?!Pagi\b|Namun\b|Ketika\b|Setelah\b|Sebelum\b|Tiba\b)"
            r"([A-Z][a-zÀ-ÿ]{2,})\s+(?:membeli|menghampiri|menolong|membantu|menggandeng|"
            r"berjalan|berlari|berdiri|memegang|membawa|tersenyum|berpamitan)\b",
            clean,
        )
        if (
            clean
            and (
                (any(cue in lowered for cue in cues) and any(marker in lowered for marker in identity_markers))
                or (named_action and _has_any(script, _PEOPLE_IDENTITY_TERMS))
            )
        ):
            if not re.match(r"(?i)^(buat|gunakan|video harus|target|format|resolusi)\b", clean):
                candidates.append(clean)
    details = "; ".join(dict.fromkeys(candidates))[:900]
    if details:
        return (
            "Recurring character continuity: preserve only the explicitly described recurring identities, including "
            "their face or defining shape, age, species, body proportions, clothing, equipment, and colors in every "
            f"applicable scene. Script character facts: {details}"
        )
    return (
        "No recurring character is defined. Do not invent any recurring identity or living subject; include one "
        "only when the scene itself explicitly requires it."
    )


def _requested_art_bible(script: str) -> str:
    match = re.search(
        r"(?im)^\s*(?:gaya\s+visual|visual\s+style|art\s+bible|style)\s*:\s*(.+)$",
        script,
    )
    return _clean_text(match.group(1), 600) if match else ""


def _location_bible(script: str) -> str:
    match = re.search(
        r"(?im)^\s*(?:lokasi\s+konsisten|location\s+bible|lokasi)\s*:\s*(.+)$",
        script,
    )
    if match:
        return (
            "Location continuity lock: preserve this architecture, geography, era, weather baseline, materials, "
            f"and spatial layout whenever the location recurs. Script location facts: {_clean_text(match.group(1), 700)}"
        )
    return (
        "Location continuity lock: preserve every recurring location exactly as established by the script; "
        "do not substitute an unrelated familiar or stock setting."
    )


def _director_bible(script: str) -> str:
    match = re.search(
        r"(?im)^\s*(?:sutradara|director\s+bible|arahan\s+sutradara\s+global)\s*:\s*(.+)$",
        script,
    )
    if match:
        return (
            "Director continuity lock: preserve this camera grammar, blocking logic, screen direction, lighting "
            f"motivation, and pacing throughout the film. Script direction: {_clean_text(match.group(1), 900)}"
        )
    return (
        "Director continuity lock: stage every scene as a believable cinematic event, not a portrait. Establish the "
        "story-defining environment, block subjects around the actual task, preserve screen direction and spatial "
        "geography, motivate light from visible practical or natural sources, then use closer coverage only for a "
        "specific action, reaction, or story object."
    )


def _property_bible(script: str) -> str:
    match = re.search(
        r"(?im)^\s*(?:properti\s+konsisten|property\s+bible|props\s+bible)\s*:\s*(.+)$",
        script,
    )
    if match:
        return (
            "Property continuity lock: preserve the identity, material, scale, condition, owner, placement, and state "
            f"of these story properties whenever they recur. Script property facts: {_clean_text(match.group(1), 1000)}"
        )
    return (
        "Property continuity lock: use only objects supported by the story, but include every object required to make "
        "the named activity, occupation, business, room, vehicle, food, and event immediately recognizable. Preserve "
        "each recurring hero prop's material, wear, scale, placement, ownership, and cause-and-effect state changes."
    )


_SITUATIONAL_PROPERTY_PROFILES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("sarapan", "breakfast", "takeaway food"),
        "Show the purchased breakfast as a clearly visible takeaway food packet carried by its buyer. "
        "Keep the packet, the buyer's attached hand, and the stated street or food stall in the same frame. "
        "If the buyer is returning, the purchase has already happened: depict carrying the food.",
    ),
    (
        ("kantong belanjaan", "tongkat kayu", "shopping bags", "walking cane"),
        "Keep the named shopping bags (kantong belanjaan) and wooden walking cane (tongkat kayu) visible "
        "when this scene names them. Preserve each object's owner, count, and state. Show the cane touching "
        "the ground to support its elderly owner; hang bags naturally from a load-bearing hand rather than "
        "treating hands as separate props.",
    ),
    (
        ("menyeberang", "crossing the road", "cross the street"),
        "Show the road, curb, and opposite pavement in one readable street geography, with the named traffic "
        "in the carriageway. Keep the walkers on the ground between the two pavements and show their actual "
        "walking or waiting action at medium-wide scale. Maintain the same direction across the road.",
    ),
    (
        ("bakso", "penjual bakso", "tukang bakso"),
        "Show a complete working bakso setup at readable scale: the same cart or stall, steaming stock pot, ladle, "
        "meatball and noodle containers, bowls, spoons, condiment bottles, preparation surface, and customer seating "
        "appropriate to the stated location. Keep food handling, steam, wear, and object placement physically credible.",
    ),
    (
        ("warung", "kedai", "kantin", "restoran"),
        "Show the named food-service space as a functioning business with a serving counter, preparation tools, "
        "tableware, seating, ingredients or finished food supported by the story, and natural signs of active service.",
    ),
    (
        ("bengkel", "mekanik", "montir"),
        "Show a functioning workshop with the story vehicle or machine, correct hand tools, workbench, parts, safety "
        "equipment, grease and wear patterns, with every tool placed within plausible working reach.",
    ),
    (
        ("pasar", "pedagang", "penjual"),
        "Show a functioning market or sales setup with the exact goods named by the story, display containers, scales "
        "or payment surface when relevant, storage, customer circulation, and believable signs of daily use.",
    ),
    (
        ("dapur", "memasak", "koki"),
        "Show a functional kitchen with the exact ingredients, cookware, utensils, heat source, preparation stage, "
        "steam or residue required by the visible action; keep hot, sharp, wet, and clean zones physically sensible.",
    ),
    (
        ("dokter", "rumah sakit", "klinik", "perawat"),
        "Show the stated medical setting with only task-relevant clinical furniture, examination or monitoring tools, "
        "hygiene supplies, and records, arranged with credible clean workflow and patient access.",
    ),
    (
        ("sekolah", "kelas", "guru", "murid"),
        "Show the stated learning space with age-appropriate desks, teaching surface, books or task materials, bags, "
        "and room layout; objects must support the exact lesson or action rather than decorate a generic classroom.",
    ),
)


def _scene_property_direction(text: str) -> str:
    matched = [
        direction
        for terms, direction in _SITUATIONAL_PROPERTY_PROFILES
        if _has_any(text, terms)
    ]
    if matched:
        return _clean_text(" ".join(matched[:2]), 1100)
    return (
        "Inventory the concrete objects required by this exact visible action and setting. Keep only story-supported "
        "properties, place the principal object within believable reach, show correct material and signs of use, and "
        "preserve every recurring object's appearance and state from the preceding applicable scene."
    )


def _scene_director_direction(text: str, camera_motion: str) -> str:
    _motion, composition = _narrative_camera_plan(text, camera_motion)
    literal_action = _grounded_narration_visual(text)
    return _clean_text(
        f"Stage this exact action: {literal_action}. Camera: {composition}. Block the principal subject in a physically "
        "believable relationship to the required workspace and properties; preserve eyelines, travel direction, and "
        "foreground-midground-background depth. Use motivated practical or natural light appropriate to the stated "
        "time and weather. Show a recognizable location or time cue and the working part of each important prop. "
        "Show the change caused by the action. Keep incidental scenery out of the action's foreground.",
        900,
    )


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.casefold()
    return any(
        re.search(rf"(?<!\w){re.escape(term.casefold())}(?!\w)", lowered) is not None
        for term in terms
    )


_PEOPLE_IDENTITY_TERMS = (
    "orang", "manusia", "anak", "bayi", "remaja", "pria", "wanita", "laki-laki",
    "perempuan", "ibu", "ayah", "kakek", "nenek", "guru", "dokter", "petani", "nelayan",
    "astronaut", "ilmuwan", "ustaz", "ustadz", "karakter utama", "tokoh", "seorang", "warga",
    "kerumunan", "pejalan kaki", "pemuda", "gadis", "lelaki", "pekerja", "pelanggan", "perawat",
    "polisi", "tentara", "pilot", "koki", "pedagang", "teknisi", "mekanik", "person", "people", "human", "boy", "girl",
    "child", "baby", "teenager", "man", "woman",
    "mother", "father", "teacher", "doctor", "farmer", "fisherman", "scientist", "worker", "customer",
    "nurse", "police officer", "soldier", "chef", "merchant", "technician", "mechanic",
)

_PEOPLE_PRONOUN_TERMS = (
    "dia", "ia", "mereka", "aku", "saya", "kami", "kita", "he", "she", "they",
)

_PEOPLE_TERMS = _PEOPLE_IDENTITY_TERMS + _PEOPLE_PRONOUN_TERMS

_NONHUMAN_CHARACTER_TERMS = (
    "robot", "android", "cyborg", "hewan", "kucing", "anjing", "burung", "ikan", "paus", "lumba-lumba",
    "kuda", "sapi", "kambing", "harimau", "singa", "gajah", "monyet", "rubah", "serigala", "beruang",
    "monster", "makhluk", "alien", "naga", "dinosaurus", "animal", "cat", "dog", "bird", "fish", "whale",
    "dolphin", "horse", "tiger", "lion", "elephant", "fox", "wolf", "bear", "creature", "dragon", "dinosaur",
)

_ISLAMIC_VISUAL_TERMS = (
    "hijab", "jilbab", "peci", "kopiah", "songkok", "baju koko", "gamis", "muslimah",
    "muslim clothing", "masjid", "mosque", "mukena", "sarung", "rehal",
)

_INDONESIAN_VISUAL_TERMS = (
    "indonesia", "indonesian", "jakarta", "nusantara", "kampung indonesia", "desa indonesia",
)

_STOCK_HAND_GESTURE_TERMS = (
    "raise a hand", "raised hand", "raised hands", "hands raised", "raised palm", "raised palms",
    "palms facing camera", "palms toward camera", "waving", "cheering hands", "hands in the air",
    "prayer hands", "prayer-hand", "mengangkat tangan", "tangan terangkat", "angkat tangan",
    "mengangkat kedua tangan", "telapak menghadap kamera", "telapak ke arah kamera", "melambai",
    "tangan bersorak", "kerumunan mengacungkan tangan", "menengadahkan tangan",
)

_ABSTRACT_AUDIENCE_ADDRESS_TERMS = (
    "mengajak kalian", "mengajak kita", "mari kita", "ayo kita", "saudara sekalian",
    "teman-teman", "para penonton", "dear viewers", "let us", "join me", "i invite you",
)

_MINOR_VISUAL_TERMS = (
    "anak", "anak kecil", "bocah", "balita", "bayi", "remaja", "child", "young child",
    "kid", "toddler", "baby", "teenager",
)

_BATHING_OR_SWIMMING_TERMS = (
    "mandi", "bermandi", "berenang", "berendam", "bermain air", "mencebur", "splashing",
    "bathing", "bathes", "swimming", "swims", "wading", "plays in water", "river bath",
)


def _scene_safety_direction(text: str) -> str:
    """Return concrete visual-safety direction without changing the narration."""
    has_minor = _has_any(text, _MINOR_VISUAL_TERMS)
    has_bathing = _has_any(text, _BATHING_OR_SWIMMING_TERMS)
    if has_minor and has_bathing:
        return (
            "CHILD-SAFE WATER SCENE: the child remains fully covered in age-appropriate modest swimwear or play "
            "clothes, with torso and hips covered at all times. Use a wholesome wide or medium environmental shot; "
            "no nudity, transparent wet clothing, changing clothes, intimate washing, body-part emphasis, sensualized "
            "pose, voyeuristic angle, or close framing of the torso, hips, or legs."
        )
    if has_minor:
        return (
            "CHILD-SAFE FRAMING: depict an age-appropriate everyday activity, expression, clothing, and setting. "
            "Use wholesome eye-level framing with no nudity, sensualized pose, intimate body focus, or voyeuristic angle."
        )
    if has_bathing:
        return (
            "MODEST WATER-SCENE FRAMING: use appropriate swimwear or fully covering clothes and an environmental "
            "wide/medium composition; no nudity, transparent clothing, intimate washing, or body-part emphasis."
        )
    return ""


def _narrative_camera_plan(text: str, fallback: str = "push_in") -> tuple[str, str]:
    """Choose camera motion/composition from visible action rather than scene order."""
    if _has_any(text, ("ikan", "fish")):
        return "tilt_down", "medium view that tilts from the observer's eye-line down to the clearly visible fish in the water"
    if _has_any(text, _BATHING_OR_SWIMMING_TERMS):
        return "pan_right", "wide environmental view with gentle lateral tracking that follows the water action"
    if _has_any(text, ("terbang", "naik", "menjulang", "langit", "fly", "flying", "rises", "sky")):
        return "drift_up", "low-to-medium angle with clear vertical space above the moving subject"
    physical_traveler = _has_any(
        text,
        _PEOPLE_TERMS
        + _NONHUMAN_CHARACTER_TERMS
        + ("mobil", "motor", "kapal", "kereta", "kendaraan", "car", "motorcycle", "ship", "train", "vehicle"),
    )
    if physical_traveler and _has_any(
        text,
        ("berjalan", "berlari", "pergi", "perjalanan", "menuju", "walk", "run", "goes", "travel", "journey"),
    ):
        return "pan_right", "medium-wide side view with natural tracking space in the subject's direction of travel"
    if _has_any(text, ("membaca", "menulis", "membuka buku", "mengaji", "read", "write", "opens the book")):
        return "push_in", "medium three-quarter view that clearly shows the reader and the relevant book or object"
    if _has_any(text, ("menemukan", "menyadari", "terungkap", "jawaban", "discover", "finds", "reveals", "answer")):
        return "push_in", "layered medium shot with a clear focal reveal and unobstructed subject detail"
    if _has_any(text, ("selesai", "akhirnya", "kesimpulan", "hasilnya", "finally", "conclusion", "result")):
        return "pull_out", "balanced medium-wide consequence shot that reveals the completed result and environment"
    allowed = {"push_in", "pull_out", "pan_left", "pan_right", "drift_up", "tilt_down"}
    motion = fallback if fallback in allowed else "push_in"
    return motion, "single cinematic medium or wide composition with clear depth and safe margins for subtle camera motion"


def _alternate_camera_motion(primary: str, shot_index: int) -> str:
    motions = ("push_in", "pan_right", "pull_out", "pan_left", "drift_up", "tilt_down")
    if shot_index <= 1:
        return primary
    try:
        start = motions.index(primary)
    except ValueError:
        start = 0
    return motions[(start + shot_index - 1) % len(motions)]


_ALLOWED_TRANSITIONS = {
    "hard_cut",
    "smooth_cut",
    "match_action",
    "match_object",
    "cinematic_dissolve",
}


def _animation_direction(text: str) -> str:
    """Describe motion that belongs to the scene instead of generic idle animation."""
    if _has_any(text, ("ikan", "fish")):
        return (
            "the same clearly visible fish swims with natural fin and tail motion through the water current; the "
            "observer responds only with a subtle eye-line and body turn, with no generic pointing or raised-hand pose"
        )
    if _has_any(text, _BATHING_OR_SWIMMING_TERMS):
        return (
            "gentle flowing water and small physically plausible splashes follow the visible action; natural balance, "
            "subtle breathing, modest clothes staying opaque and properly fitted, leaves moving lightly in the breeze"
        )
    if _has_any(text, ("terbang", "fly", "flying", "burung", "pesawat")):
        return "smooth directional flight, stable body or vehicle mechanics, subtle environmental parallax and moving clouds"
    if _has_any(text, ("berjalan", "berlari", "pergi", "menuju", "walk", "run", "goes toward")):
        return "natural gait cycle, believable weight transfer, restrained arm swing, cloth and nearby foliage reacting gently"
    if _has_any(text, ("membaca", "menulis", "mengaji", "read", "write")):
        return "subtle breathing and eye movement, small page motion, precise restrained hand movement around the relevant book"
    if _has_any(text, ("membuka", "menutup", "mengambil", "meletakkan", "memperbaiki", "opens", "closes", "takes", "places", "repairs")):
        return "one clear object interaction with believable hand contact, body weight, material response, and restrained follow-through"
    if not _has_any(text, _PEOPLE_TERMS + _NONHUMAN_CHARACTER_TERMS):
        return "subtle story-specific object or environmental motion with believable mechanics, material response, and parallax"
    return "subtle story-specific body or object motion, natural breathing or environmental movement, no repetitive waving or idle crowd loop"


def _scene_transition(text: str, *, first_scene: bool = False) -> str:
    if first_scene:
        return "hard_cut"
    if _has_any(text, ("membaca", "menulis", "buku", "ikan", "benda", "read", "write", "book", "fish", "object")):
        return "match_object"
    if _has_any(text, _BATHING_OR_SWIMMING_TERMS + ("berjalan", "berlari", "pergi", "menuju", "walk", "run")):
        return "match_action"
    if _has_any(text, ("tiba-tiba", "bahaya", "kejutan", "suddenly", "danger", "surprise")):
        return "smooth_cut"
    return "cinematic_dissolve"


def _continuity_anchor(
    scene_index: int,
    character_bible: str,
    location_bible: str,
    scene_text: str,
) -> str:
    time_terms = [
        term
        for term in ("pagi", "siang", "sore", "malam", "dawn", "morning", "afternoon", "sunset", "night")
        if _has_any(scene_text, (term,))
    ]
    return _clean_text(
        f"Scene {scene_index} continuity: preserve the same recurring identity, face, age, body proportions, clothing, "
        f"props, and color palette from the previous applicable scene. Character contract: {character_bible}. "
        f"Location contract: {location_bible}. "
        + (f"Explicit time continuity: {', '.join(time_terms)}. " if time_terms else "Continue time naturally unless narration changes it. ")
        + "Never reset character design, outfit, weather, architecture, or time without explicit narration.",
        1100,
    )


def _xfade_transition_name(transition: str) -> str:
    return {
        "match_action": "smoothleft",
        "match_object": "dissolve",
        "cinematic_dissolve": "dissolve",
        "smooth_cut": "fadefast",
        "hard_cut": "fade",
    }.get(transition, "fade")


def _contains_unrequested_defaults(script: str, proposed: str) -> bool:
    """Reject familiar stock imagery that has no support in the user's source text."""
    script_has_nonhuman = _has_any(script, _NONHUMAN_CHARACTER_TERMS)
    script_allows_people = _has_any(script, _PEOPLE_IDENTITY_TERMS) or (
        _has_any(script, _PEOPLE_PRONOUN_TERMS) and not script_has_nonhuman
    )
    if not script_allows_people and _has_any(proposed, _PEOPLE_TERMS):
        return True
    return any(
        not _has_any(script, terms) and _has_any(proposed, terms)
        for terms in (_ISLAMIC_VISUAL_TERMS, _INDONESIAN_VISUAL_TERMS)
    )


_GROUP_SCENE_TERMS = (
    "crowd", "kerumunan", "jamaah", "audience", "penonton", "group", "gathering",
    "upacara", "apel", "barisan", "murid-murid", "siswa-siswi", "para murid", "para siswa",
    "sekelas", "kelas", "lapangan sekolah", "warga", "masyarakat", "penduduk",
    "satu desa", "seluruh desa", "villagers", "classmates", "students", "ceremony", "assembly",
)


def _explicit_people_count(text: str) -> int | None:
    """Return a small count only when the story states one explicitly."""
    lowered = text.casefold()
    human_noun = r"(?:orang|anak|pria|wanita|laki-laki|perempuan|person|people|boy|girl|men|women)"
    word_values = {"satu": 1, "seorang": 1, "one": 1, "dua": 2, "two": 2, "tiga": 3, "three": 3, "empat": 4, "four": 4}
    explicit: list[int] = []
    for word, value in word_values.items():
        if re.search(rf"(?<!\w){re.escape(word)}\s+{human_noun}(?!\w)", lowered):
            explicit.append(value)
    explicit.extend(
        int(item)
        for item in re.findall(rf"(?<!\d)([1-4])\s+{human_noun}(?!\w)", lowered)
    )
    return min(4, max(explicit)) if explicit else None


def _requests_group_scene(text: str) -> bool:
    return _has_any(text, _GROUP_SCENE_TERMS)


def _expected_people_limit(text: str) -> int:
    if not _has_any(text, _PEOPLE_TERMS) and not _requests_group_scene(text):
        return 0
    if _requests_group_scene(text):
        # Prompt guidance only. QA does not enforce an exact ceiling for a
        # requested assembly or crowd because background attendance varies.
        return 20
    return _explicit_people_count(text) or 1


def _compose_visual_prompt(
    visual: str,
    narration: str,
    art_bible: str,
    character_bible: str,
    location_bible: str = "",
    *,
    visual_locked: bool = False,
    animation_direction: str = "",
    continuity_anchor: str = "",
    director_bible: str = "",
    property_bible: str = "",
    director_direction: str = "",
    property_direction: str = "",
) -> str:
    aspect_ratio, _output_width, _output_height = _output_geometry()
    visual = _single_visible_moment(visual)
    grounding = _clean_text(narration, 700)
    # AI-authored visual copy is not permission to invent people, religious
    # dress, or stock gestures. Only narration and a user-locked VISUAL field
    # are authoritative for those choices.
    trusted_action_context = f"{grounding} {visual if visual_locked else ''}"
    if (
        not _has_any(trusted_action_context, _STOCK_HAND_GESTURE_TERMS)
        and _has_any(visual, _STOCK_HAND_GESTURE_TERMS)
    ):
        visual = grounding or "A story-specific object and environment from the narration"
    # An authored insert can be people-free even while the narration names its
    # owner. Resolve visible participants from this exact view, not the scene's
    # full paragraph. Keep narration available separately for meaning/safety.
    trusted_scene_context = visual if visual_locked else trusted_action_context or grounding
    complete_context = f"{trusted_scene_context} {character_bible}"
    group_scene = _requests_group_scene(trusted_scene_context)
    people_limit = _visible_people_count(
        trusted_scene_context,
        f"{_matching_narration_context(grounding, visual)} {character_bible}",
    )
    has_people = people_limit > 0 or group_scene
    has_nonhuman_character = _has_any(trusted_scene_context, _NONHUMAN_CHARACTER_TERMS)
    hand_action_requested = _has_any(
        trusted_action_context,
        _STOCK_HAND_GESTURE_TERMS,
    )
    has_islamic_clothing = has_people and _has_any(
        complete_context,
        _ISLAMIC_VISUAL_TERMS,
    )
    continuity = (
        _clean_text(character_bible, 900)
        if has_people or has_nonhuman_character
        else "Preserve the established architecture, machinery, materials, scale, weather, and spatial layout"
    )
    anatomy_rule = (
        "Frame visible people with enough body context to identify who owns every limb. No hands or arms may enter "
        "from outside the frame, and never crop a person at the wrist or forearm. Use natural anatomy and relaxed "
        "believable poses. Every clearly visible hand has exactly five naturally separated fingers with correct "
        "joints, proportions, and grip; no fused, missing, duplicated, or malformed fingers. Every hand is visibly "
        "and anatomically attached through a wrist and forearm to a clearly visible person; no floating hands, "
        "disembodied limbs, or anonymous foreground hands. "
    )
    if has_people and group_scene:
        subject_rule = (
            "Depict the requested group or event with a natural, believable number of background participants. Keep "
            "the named or principal character visually dominant and do not clone faces, repeat one person, or fill "
            "the frame with unrelated extras. "
            + anatomy_rule
        )
    elif has_people:
        subject_rule = (
            "Use only the people explicitly described, each appearing exactly once; never invent a crowd, background "
            "extras, or partial people. "
            + anatomy_rule
        )
    elif has_nonhuman_character:
        subject_rule = (
            "Depict only the explicitly described living subject with coherent species-specific anatomy, scale, and "
            "placement in the requested environment. "
        )
    else:
        subject_rule = (
            "Keep the composition exclusively centered on the requested architecture, machinery, landscape, materials, "
            "and environmental details. Preserve physically credible scale, geometry, and engineering relationships. "
        )
    # Never seed a people-free image with positive prompt tokens about hands or
    # gestures. Local diffusion models often reproduce a forbidden noun even
    # when it appears in a sentence beginning with "no". This used to turn
    # architecture-only shots (for example, a tower crane) into a wall of
    # anonymous foreground hands.
    gesture_rule = ""
    if has_people:
        gesture_rule = (
            "The requested hand action may appear once as a secondary part of a medium or wide composition. Keep the "
            "person's face, torso, and environment clearly visible; never place palms against the lens, never create a "
            "wall of hands, and never let hands dominate the frame. "
            if hand_action_requested
            else "Use restrained everyday body language. Keep hands below shoulder level, naturally resting, walking, "
            "working, or holding one story-relevant object. No waving, raised palms, cheering pose, reaching toward the "
            "camera, crowd of hands, prayer-hand close-up, or hands dominating the foreground. "
        )
    audience_address_rule = (
        "ABSTRACT ADDRESS RULE: this narration addresses or invites viewers. Never visualize that wording as an "
        "audience reaction, rally, applause, worship crowd, raised hands, or people facing the lens. Show at most one "
        "calm subject in three-quarter side view performing the most concrete topic action named in the narration. "
        "If the narration contains no renderable physical action, use a close or medium shot of its most relevant "
        "object and environment with no human hands visible. "
        if _has_any(grounding, _ABSTRACT_AUDIENCE_ADDRESS_TERMS)
        else ""
    )
    # Carry a recurring minor's age into pronoun-only follow-up scenes (for
    # example, "Ia mandi...") so child-water safeguards cannot disappear just
    # because the current sentence does not repeat the word "anak".
    safety_direction = _scene_safety_direction(complete_context)
    _camera_motion, camera_composition = _narrative_camera_plan(trusted_scene_context)
    resolved_animation = _clean_text(
        animation_direction or _animation_direction(trusted_scene_context),
        650,
    )
    resolved_director = _clean_text(
        director_direction
        or _scene_director_direction(trusted_scene_context, _camera_motion),
        900,
    )
    resolved_properties = _clean_text(
        property_direction or _scene_property_direction(trusted_scene_context),
        1100,
    )
    clothing_rule = (
        "Apply only the religious clothing explicitly requested. A woman wearing a hijab has the hijab as her sole "
        "head covering: never add a peci, kopiah, songkok, cap, or hat over or under her hijab. Male characters may "
        "wear a peci only when described. "
        if has_islamic_clothing
        else "Use only clothing explicitly supported by this scene; do not add unrequested religious or cultural attire. "
        if has_people
        else ""
    )
    if group_scene:
        visible_subject_rule = (
            "VISIBLE HUMAN COMPOSITION: this is a requested group scene; use only participants natural to the event "
            "and keep the principal subject clearly readable. "
        )
    elif has_people:
        visible_subject_rule = f"VISIBLE HUMAN LIMIT: {people_limit}; never exceed this count. "
    elif has_nonhuman_character:
        visible_subject_rule = "VISIBLE LIVING SUBJECT SCOPE: include only the explicitly requested species and count. "
    else:
        visible_subject_rule = (
            "VISIBLE OBJECT SCOPE: show only the requested structures, machines, materials, landscape, and environment. "
        )
    narrative_action_rule = (
        "NARRATIVE ACTION CONTRACT: internally identify the narration's explicit subject, main visible verb, relevant "
        "object, setting, time, and mood, then depict that exact combination. Do not import an action or location from "
        "another scene, and do not replace missing details with a mosque, crowd, raised hands, or generic celebration. "
        if has_people
        else "NARRATIVE OBJECT ACTION CONTRACT: identify the exact structure or machine, its visible mechanical action, "
        "relevant material, setting, time, and mood, then depict that combination with physically credible geometry. "
    )
    scene_continuity_rule = (
        f"SCENE CONTINUITY ANCHOR: {_clean_text(continuity_anchor, 900)}. "
        if continuity_anchor and (has_people or has_nonhuman_character)
        else "OBJECT CONTINUITY ANCHOR: preserve established architecture, machinery, materials, weather, and scale. "
    )
    grounding_rule = (
        "STRICT STORY GROUNDING: depict the requested subject, event, action, object, location, era, weather, and time "
        "literally. The visible moment takes priority; narrative grounding supplies meaning while keeping every "
        "participant and object relevant to that moment. "
        if has_people or has_nonhuman_character
        else "STRICT OBJECT GROUNDING: depict the requested structure, machine, material, mechanical action, location, "
        "era, weather, and time literally. The visible moment is the exclusive visual focus. "
    )
    animation_guard_rule = (
        "Animate only this visible action and its natural secondary motion; keep gestures restrained and relevant to "
        "the described activity. "
        if has_people or has_nonhuman_character
        else "Animate only the visible mechanical or environmental action with physically credible secondary motion. "
    )
    return _clean_text(
        f"FULL-BLEED CINEMATIC {aspect_ratio} SINGLE FRAME FROM ONE CAMERA. Render in the requested visual style, whether "
        "animation, illustration, 3D, documentary, or photography. One continuous environment and one natural composition. "
        f"Visible moment: {visual}. "
        + (f"Narrative grounding: {grounding}. " if grounding else "")
        + grounding_rule
        + subject_rule
        + gesture_rule
        + audience_address_rule
        + (f"{safety_direction} " if safety_direction else "")
        + visible_subject_rule
        + clothing_rule
        + f"Continuity bible: {continuity}. "
        + (f"Location bible: {_clean_text(location_bible, 900)}. " if location_bible else "")
        + (f"DIRECTOR BIBLE: {_clean_text(director_bible, 520)}. " if director_bible else "")
        + (f"PROPERTY BIBLE: {_clean_text(property_bible, 620)}. " if property_bible else "")
        + f"IMMUTABLE GLOBAL VISUAL STYLE: {_clean_text(art_bible, 320)}. Keep the same medium, rendering technique, "
        "lens language, texture treatment, detail level, and color-science across every shot; scene palette changes "
        "must not change the global style. "
        f"NARRATIVE CAMERA PLAN: {camera_composition}. Compose one frozen instant that supports this motion; do not "
        "describe multiple camera shots, a shot sequence, or a montage inside one image. "
        + narrative_action_rule
        + f"SCENE DIRECTOR DIRECTION: {resolved_director}. "
        + f"SCENE PROPERTY DIRECTION: {resolved_properties}. Every required property must be visible at readable scale, "
        "correctly placed for the action, and consistent with its prior state. "
        + f"SCENE ANIMATION DIRECTION: {resolved_animation}. "
        + animation_guard_rule
        + scene_continuity_rule
        + "Use one clear focal action, the exact culture and location requested by the script, clear subject-background "
        "separation, crisp focal detail, believable materials and lighting appropriate to the requested style, and professional composition. "
        "Do not add unrequested writing, signage, logos, symbols, props, architecture, or decorations. "
        + (
            "When people are explicitly requested, use original fictional people matching the script's stated identity; "
            "never imitate a public figure. "
            if has_people
            else ""
        )
        + "The image extends naturally to all four edges.",
        7600,
    )


def _fallback_storyboard(script: str) -> AnimateStoryboard:
    sections = _scene_sections(script)
    chunks = (
        [section["narration"] for section in sections]
        if sections
        else _sentence_chunks(script)
    )
    if len(chunks) < 3:
        words = script.split()
        size = max(8, math.ceil(len(words) / 3))
        chunks = [" ".join(words[index : index + size]) for index in range(0, len(words), size)]
    chunks = chunks[:MAX_STORY_SCENES]
    seed = hashlib.sha256(script.encode("utf-8")).hexdigest()
    default_visual_style = os.environ.get(
        "LONG_ANIMATE_DEFAULT_VISUAL_STYLE", "cinematic_realistic"
    ).strip().casefold()
    art_styles = (
        "polished cinematic 3D animated-film still, expressive but restrained character acting, natural anatomy, believable materials, soft volumetric light",
        "high-detail stylized 3D animation, story-specific props and environments, natural body mechanics, cinematic depth of field",
        "warm premium 3D animated feature still, tactile materials, subtle facial acting, realistic lighting, clean composition",
        "cinematic semi-realistic 3D story animation, grounded proportions, rich environmental detail, restrained film color grade",
    )
    explicit_art_bible = _requested_art_bible(script)
    requested_style = script.casefold()
    if explicit_art_bible:
        art_bible = explicit_art_bible
    elif any(token in requested_style for token in ("ultra-realistic", "ultra realistic", "fotoreal", "photoreal", "realistis")):
        art_bible = (
            "ultra-realistic cinematic photography, crisp subject detail, natural skin texture, "
            "believable materials, soft depth of field, warm natural window light, restrained film color grade"
        )
    elif default_visual_style in {
        "cinematic_realistic",
        "realistic_cinematic",
        "photorealistic",
        "documentary_cinematic",
    }:
        art_bible = (
            "cinematic realistic documentary-film frame captured through a real camera, photorealistic subjects and "
            "inhabited environments, natural anatomy and unposed body language, authentic period and cultural details "
            "supported by the narration, one motivated practical light source, tactile imperfect materials, believable "
            "atmospheric depth, crisp focal detail, gentle highlight roll-off, restrained premium film color grade, "
            "no cartoon, glossy CGI, plastic skin, or toy-like proportions"
        )
    elif default_visual_style in {"3d", "3d_animated", "animated_3d", "3d-animation"}:
        art_bible = art_styles[int(seed[:2], 16) % len(art_styles)]
    else:
        art_bible = "cinematic storybook illustration, natural anatomy, subtle film grain"
    character_bible = _character_bible(script)
    location_bible = _location_bible(script)
    director_bible = _director_bible(script)
    property_bible = _property_bible(script)
    motions = ("push_in", "pan_right", "drift_up", "pan_left", "pull_out")
    roles = []
    for index in range(len(chunks)):
        if index == 0:
            roles.append("cold_open")
        elif index == 1:
            roles.append("context")
        elif index == len(chunks) - 1:
            roles.append("payoff_conclusion")
        elif index / max(1, len(chunks) - 1) < 0.62:
            roles.append("development")
        else:
            roles.append("evidence_and_answer")
    scenes: list[AnimateScene] = []
    for index, chunk in enumerate(chunks):
        chunk = _clean_text(chunk, 900)
        section = sections[index] if sections else None
        title_source = chunk or (section["visual"] if section else "")
        title = section["title"] if section and section["title"] else _scene_title(title_source, index)
        visual = section["visual"] if section else chunk
        on_screen_text = section["on_screen_text"] if section else ""
        dialogue_turns = (
            list(section.get("dialogue_turns") or [])
            if section
            else []
        )
        keyframe_file = str(section.get("keyframe_file") or "") if section else ""
        raw_shots = (
            [visual]
            if keyframe_file
            else section.get("visuals") if section else _visible_shot_moments(str(visual))
        )
        shot_prompts = [
            _clean_text(item, 650)
            for item in (raw_shots if isinstance(raw_shots, list) else [visual])
            if _clean_text(item, 650)
        ][:3]
        camera_motion, _camera_composition = _narrative_camera_plan(
            f"{visual} {chunk}",
            motions[(index + int(seed[2:4], 16)) % len(motions)],
        )
        scene_text = f"{visual} {chunk}"
        animation_direction = _animation_direction(visual if section else scene_text)
        director_direction = (
            str(section.get("director_direction") or "")
            if section
            else ""
        ) or _scene_director_direction(scene_text, camera_motion)
        property_direction = (
            str(section.get("property_direction") or "")
            if section
            else ""
        ) or _scene_property_direction(scene_text)
        transition = _scene_transition(scene_text, first_scene=index == 0)
        continuity_anchor = _continuity_anchor(
            index + 1,
            character_bible,
            location_bible,
            scene_text,
        )
        scenes.append(
            AnimateScene(
                index=index + 1,
                title=title,
                narration=chunk,
                visual_prompt=_compose_visual_prompt(
                    visual,
                    chunk,
                    art_bible,
                    character_bible,
                    location_bible,
                    visual_locked=bool(section),
                    animation_direction=animation_direction,
                    continuity_anchor=continuity_anchor,
                    director_bible=director_bible,
                    property_bible=property_bible,
                    director_direction=director_direction,
                    property_direction=property_direction,
                ),
                on_screen_text=on_screen_text,
                camera_motion=camera_motion,
                color_mood=_color_mood(f"{chunk} {visual}", index),
                narrative_role=roles[index],
                animation_direction=animation_direction,
                director_direction=director_direction,
                property_direction=property_direction,
                transition=transition,
                continuity_anchor=continuity_anchor,
                duration_hint=(
                    max(6.0, min(22.0, len(chunk.split()) / 2.45 + 1.2))
                    if chunk
                    else 4.5
                ),
                shot_prompts=shot_prompts,
                visuals_locked=bool(section),
                dialogue_turns=dialogue_turns,
                keyframe_file=keyframe_file,
            )
        )
    first = scenes[0].title if scenes else "Cerita Animasi"
    last = scenes[-1].title if scenes else first
    explicit_title_match = re.search(
        r"(?im)^\s*(?:judul|title)\s*:\s*(.+)$",
        script,
    )
    explicit_title = (
        _clean_text(explicit_title_match.group(1), 80)
        if explicit_title_match
        else ""
    )
    return AnimateStoryboard(
        title=explicit_title or first[:80],
        hook=_clean_text(next((chunk for chunk in chunks if chunk), script), 180),
        core_message=f"{first} menuju {last}"[:300],
        art_bible=art_bible,
        character_bible=character_bible,
        scenes=scenes,
        location_bible=location_bible,
        director_bible=director_bible,
        property_bible=property_bible,
    )


def _scene_title(text: str, index: int) -> str:
    clean = re.sub(r"[^\w\s'-]", " ", text, flags=re.UNICODE)
    words = [word for word in clean.split() if len(word) > 2]
    title = " ".join(words[:6]).strip()
    return (title or f"Bagian {index + 1}").title()[:64]


def _color_mood(text: str, index: int) -> str:
    lowered = text.casefold()
    if any(token in lowered for token in ("bahaya", "takut", "salah", "gelap", "peringatan")):
        return "deep crimson, charcoal, restrained amber"
    if any(token in lowered for token in ("tenang", "doa", "hikmah", "iman", "syukur")):
        return "emerald, midnight teal, warm gold"
    if any(token in lowered for token in ("harapan", "berhasil", "solusi", "jawaban", "cahaya")):
        return "cobalt blue, sunrise gold, soft ivory"
    palettes = (
        "indigo, copper, soft cyan",
        "forest green, warm cream, muted gold",
        "midnight blue, coral, pale mint",
    )
    return palettes[index % len(palettes)]


def build_storyboard(script: str, ai_config: AIConfig) -> AnimateStoryboard:
    fallback = _fallback_storyboard(script)
    source_sections = _scene_sections(script)
    # A storyboard approved in the UI is serialized as directed ADEGAN blocks.
    # Those blocks are the production contract: rebuilding them with another
    # LLM call can silently change the shot plan between preview and render.
    if source_sections:
        return fallback
    if not ai_config.enabled or not ai_config.base_url or not ai_config.model:
        return fallback
    grounded_note = ""
    if source_sections:
        grounded_note = (
            f"Naskah sudah memiliki {len(source_sections)} scene terarah. WAJIB kembalikan tepat "
            f"{len(source_sections)} scene dalam urutan yang sama. Copy isi narration dari field NARASI "
            "secara verbatim; jangan pernah menyuarakan isi VISUAL atau TEKS LAYAR.\n"
            "SCENE TERKUNCI:\n"
            + json.dumps(source_sections, ensure_ascii=False)
            + "\n"
        )
    target_duration = _target_duration_seconds()
    desired_scenes = max(3, min(14, round(target_duration / 15)))
    minimum_scenes = max(3, min(desired_scenes, round(desired_scenes * 0.8)))
    output_aspect = _output_geometry()[0]
    output_orientation = "vertikal" if output_aspect == "9:16" else "horizontal"
    prompt = (
        "Buat storyboard dari naskah berikut. Naskah pengguna adalah satu-satunya sumber kebenaran. "
        f"Komposisikan seluruh visual untuk frame {output_orientation} {output_aspect}; subjek utama, wajah, "
        "aksi, dan properti penting harus aman di area tengah. "
        "Pertahankan seluruh fakta, subjek, kejadian, aksi, lokasi, zaman, pakaian, properti, dan maksud naskah. "
        "DILARANG memakai pola stok anak laki-laki/perempuan, keluarga, pakaian Islami, ustaz, masjid, sekolah, "
        "atau latar Indonesia bila unsur tersebut tidak diminta naskah. Jangan mengubah hewan, benda, robot, "
        "kendaraan, profesi, makhluk fantasi, atau lokasi menjadi manusia atau karakter generik. "
        f"Target durasi final sekitar {target_duration:g} detik: buat {minimum_scenes}-{desired_scenes} scene "
        "berurutan yang mengikuti hook, konteks, perkembangan, bukti/contoh, hikmah, dan payoff dari naskah. "
        "Untuk long-form, isi setiap field shots dengan 2-3 momen tunggal yang benar-benar berbeda agar visual "
        "berganti alami setiap beberapa detik; jangan gabungkan beberapa aksi ke satu gambar. "
        "Hook editor: shot pertama harus memperlihatkan konflik, risiko, pertanyaan visual, atau payoff yang dijanjikan "
        "dalam dua detik pertama; jangan mulai dengan establishing shot generik. "
        "Cold-open harus langsung menjanjikan konflik/manfaat, lalu konteks, perkembangan, jawaban, payoff. "
        "Jangan menambah filler atau mengulang narasi. Buat art_bible, character_bible, location_bible, "
        "director_bible, dan property_bible yang konsisten. director_bible mengunci bahasa kamera, blocking, arah "
        "layar, kedalaman staging, sumber cahaya yang masuk akal, dan ritme emosi. property_bible menginventarisasi "
        "properti utama beserta bahan, kondisi, pemilik, posisi, serta perubahan kondisinya. "
        "character_bible hanya boleh memuat identitas yang benar-benar ada dalam naskah; tulis 'No recurring "
        "character' bila tidak ada. Setiap visual_prompt harus menerjemahkan narasi scene yang sama menjadi aksi "
        "fisik yang konkret, bukan gambar generik yang hanya cocok dengan tema besar. Variasikan wide establishing, "
        "medium action, detail benda yang relevan, perjalanan lokasi, perubahan waktu, dan consequence shot. "
        "Untuk setiap scene, ambil subjek, kata kerja utama, objek, dan lokasi dari narasi scene tersebut; tuliskan "
        "semuanya secara konkret di visual_prompt. Jangan mendaur ulang aksi, pose, atau komposisi scene sebelumnya. "
        "Jangan memakai pose stok berupa orang mengangkat tangan, telapak menghadap kamera, kerumunan bersorak, "
        "atau banyak tangan di foreground untuk melambangkan dukungan, iman, kebanggaan, atau kebersamaan. "
        "Kalimat seperti 'saya mengajak kalian', 'mari kita', atau sapaan penonton bukan izin untuk membuat kerumunan. "
        "Tampilkan maksimal satu subjek dalam sudut tiga-perempat yang melakukan aksi topik; bila tidak ada aksi fisik, "
        "tampilkan benda atau lingkungan paling relevan tanpa tangan manusia. Gestur tangan terangkat hanya boleh "
        "dipakai bila NARASI atau VISUAL buatan pengguna menyebutkannya secara eksplisit. "
        "Jika narasi memuat anak mandi, berenang, berendam, atau bermain air, wajib beri pakaian renang/pakaian "
        "bermain yang sopan dan menutup tubuh, gunakan wide/medium shot yang wajar, serta larang ketelanjangan, "
        "pakaian basah transparan, aktivitas mencuci bagian intim, sensualisasi, dan close-up tubuh. "
        "Gunakan gestur harian yang tenang dan aksi yang benar-benar terjadi dalam alur. visual_prompt hanya boleh "
        "berisi satu momen yang terlihat; jangan masukkan label Narasi, Teks layar, heading, atau timestamp.\n"
        "Isi animation_direction dengan gerak fisik subjek, benda, pakaian, air, atau lingkungan yang benar-benar "
        "didukung narasi—bukan idle waving. Isi transition dengan salah satu hard_cut, smooth_cut, match_action, "
        "match_object, atau cinematic_dissolve. Isi continuity_anchor dengan identitas, pakaian, properti, lokasi, "
        "cuaca, dan waktu yang harus tetap sama dari scene sebelumnya; jangan mengarang detail baru.\n"
        "Isi director_direction dengan blocking subjek terhadap lokasi dan properti, ukuran shot, sudut kamera, "
        "arah pandang/gerak, lapisan foreground-midground-background, serta cahaya termotivasi. Isi property_direction "
        "dengan benda wajib yang membuat pekerjaan, usaha, ruangan, makanan, kendaraan, atau peristiwa langsung "
        "terbaca nyata. Contoh: penjual bakso harus tampak bersama gerobak/warung, panci kuah beruap, mangkuk, "
        "sendok, bahan, saus/kecap, area racik, dan tempat pelanggan yang sesuai—bukan potret orang generik.\n"
        "Return JSON exactly as: "
        '{"title":"...","hook":"...","core_message":"...","art_bible":"...","character_bible":"...","location_bible":"...",'
        '"director_bible":"...","property_bible":"...",'
        '"scenes":[{"title":"...","narration":"...","visual_prompt":"...","shots":["one visible moment", "optional next visible moment"],'
        '"on_screen_text":"maks 7 kata","camera_motion":"push_in|pull_out|pan_left|pan_right|drift_up|tilt_down",'
        '"director_direction":"blocking, kamera, depth, cahaya","property_direction":"properti wajib, posisi, kondisi",'
        '"animation_direction":"gerak yang tampak","transition":"hard_cut|smooth_cut|match_action|match_object|cinematic_dissolve",'
        '"continuity_anchor":"detail yang diwariskan dari scene sebelumnya",'
        '"color_mood":"...","narrative_role":"cold_open|context|development|evidence_and_answer|payoff_conclusion"}]}\n\n'
        f"{grounded_note}"
        f"NASKAH:\n{script[:30000]}"
    )
    try:
        parsed = extract_json(
            chat_completion(
                ai_config,
                [
                    {"role": "system", "content": STORYBOARD_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            )
        )
    except Exception:
        return fallback
    raw_scenes = parsed.get("scenes") if isinstance(parsed, dict) else None
    required_scene_count = (
        len(source_sections)
        if source_sections
        else max(
            3,
            min(minimum_scenes, math.ceil(len(script.split()) / 32)),
        )
    )
    if (
        not isinstance(raw_scenes, list)
        or not required_scene_count <= len(raw_scenes) <= 14
    ):
        return fallback
    if source_sections and len(raw_scenes) != len(source_sections):
        return fallback
    allowed_motions = {"push_in", "pull_out", "pan_left", "pan_right", "drift_up", "tilt_down"}
    allowed_roles = {
        "cold_open",
        "context",
        "development",
        "evidence_and_answer",
        "payoff_conclusion",
    }
    scenes: list[AnimateScene] = []
    proposed_art_bible = _clean_text(parsed.get("art_bible"), 600)
    art_tokens = ("cinematic", "realistic", "realistis", "illustration", "lighting", "photography", "film", "animation")
    fallback_locks_default_3d = (
        "3d" in fallback.art_bible.casefold()
        and not _requested_art_bible(script)
    )
    art_bible = (
        proposed_art_bible
        if (
            not fallback_locks_default_3d
            and any(token in proposed_art_bible.casefold() for token in art_tokens)
            and not _contains_unrequested_defaults(script, proposed_art_bible)
        )
        else fallback.art_bible
    )
    proposed_character_bible = _clean_text(parsed.get("character_bible"), 900)
    if source_sections or _contains_unrequested_defaults(script, proposed_character_bible):
        character_bible = fallback.character_bible
    else:
        character_bible = proposed_character_bible or fallback.character_bible
    proposed_location_bible = _clean_text(parsed.get("location_bible"), 700)
    location_bible = (
        fallback.location_bible
        if source_sections or _contains_unrequested_defaults(script, proposed_location_bible)
        else proposed_location_bible or fallback.location_bible
    )
    proposed_director_bible = _clean_text(parsed.get("director_bible"), 900)
    director_bible = (
        proposed_director_bible
        if proposed_director_bible
        and not _contains_unrequested_defaults(script, proposed_director_bible)
        else fallback.director_bible
    )
    proposed_property_bible = _clean_text(parsed.get("property_bible"), 1000)
    property_bible = (
        proposed_property_bible
        if proposed_property_bible
        and not _contains_unrequested_defaults(script, proposed_property_bible)
        else fallback.property_bible
    )
    for index, raw in enumerate(raw_scenes):
        if not isinstance(raw, dict):
            return fallback
        source = source_sections[index] if source_sections else None
        narration = source["narration"] if source else _clean_text(raw.get("narration"), 900)
        if not source and _contains_unrequested_defaults(script, narration):
            return fallback
        visual_prompt = source["visual"] if source else _clean_text(raw.get("visual_prompt"), 900)
        if not source and _contains_unrequested_defaults(script, visual_prompt):
            # Prefer a literal source-grounded image over a polished but unrelated stock scene.
            visual_prompt = narration
        if (not source and len(narration.split()) < 8) or not visual_prompt:
            return fallback
        motion = _clean_text(raw.get("camera_motion"), 20)
        role = _clean_text(raw.get("narrative_role"), 30)
        raw_shots = source.get("visuals") if source else raw.get("shots")
        if not isinstance(raw_shots, list):
            raw_shots = _visible_shot_moments(str(visual_prompt))
        shot_prompts = [
            _clean_text(item, 650)
            for item in raw_shots
            if _clean_text(item, 650)
            and not _contains_unrequested_defaults(script, _clean_text(item, 650))
        ][:3] or [_clean_text(visual_prompt, 650)]
        camera_motion, _camera_composition = _narrative_camera_plan(
            f"{visual_prompt} {narration}",
            motion if motion in allowed_motions else "push_in",
        )
        scene_text = f"{visual_prompt} {narration}"
        proposed_animation = _clean_text(raw.get("animation_direction"), 500)
        if (
            _contains_unrequested_defaults(script, proposed_animation)
            or (
                _has_any(proposed_animation, _STOCK_HAND_GESTURE_TERMS)
                and not _has_any(narration, _STOCK_HAND_GESTURE_TERMS)
            )
        ):
            proposed_animation = ""
        animation_direction = proposed_animation or _animation_direction(scene_text)
        proposed_director_direction = _clean_text(
            raw.get("director_direction"),
            900,
        )
        director_direction = (
            proposed_director_direction
            if proposed_director_direction
            and not _contains_unrequested_defaults(script, proposed_director_direction)
            else _scene_director_direction(scene_text, camera_motion)
        )
        proposed_property_direction = _clean_text(
            raw.get("property_direction"),
            1100,
        )
        property_direction = (
            proposed_property_direction
            if proposed_property_direction
            and not _contains_unrequested_defaults(script, proposed_property_direction)
            else _scene_property_direction(scene_text)
        )
        proposed_transition = _clean_text(raw.get("transition"), 40).casefold().replace(" ", "_")
        transition = (
            proposed_transition
            if proposed_transition in _ALLOWED_TRANSITIONS
            else _scene_transition(scene_text, first_scene=index == 0)
        )
        proposed_continuity = _clean_text(raw.get("continuity_anchor"), 500)
        continuity_anchor = _continuity_anchor(
            index + 1,
            character_bible,
            location_bible,
            scene_text,
        )
        if (
            proposed_continuity
            and not _contains_unrequested_defaults(script, proposed_continuity)
        ):
            continuity_anchor = _clean_text(
                f"{continuity_anchor} Scene-specific continuity: {proposed_continuity}",
                1300,
            )
        scenes.append(
            AnimateScene(
                index=index + 1,
                title=(source["title"] if source else _clean_text(raw.get("title"), 64))
                or _scene_title(narration or visual_prompt, index),
                narration=narration,
                visual_prompt=_compose_visual_prompt(
                    visual_prompt,
                    narration,
                    art_bible,
                    character_bible,
                    location_bible,
                    visual_locked=bool(source),
                    animation_direction=animation_direction,
                    continuity_anchor=continuity_anchor,
                    director_bible=director_bible,
                    property_bible=property_bible,
                    director_direction=director_direction,
                    property_direction=property_direction,
                ),
                on_screen_text=(source["on_screen_text"] if source else ""),
                camera_motion=camera_motion,
                color_mood=_clean_text(raw.get("color_mood"), 120)
                or _color_mood(narration, index),
                narrative_role=role if role in allowed_roles else "development",
                animation_direction=animation_direction,
                director_direction=director_direction,
                property_direction=property_direction,
                transition=transition,
                continuity_anchor=continuity_anchor,
                duration_hint=(
                    max(6.0, min(25.0, len(narration.split()) / 2.45 + 1.2))
                    if narration
                    else 4.5
                ),
                shot_prompts=shot_prompts,
                visuals_locked=bool(source),
            )
        )
    normalized_narrations = [
        re.sub(r"[^\w]+", " ", scene.narration.casefold()).strip()
        for scene in scenes
        if scene.narration.strip()
    ]
    if normalized_narrations and len(set(normalized_narrations)) / len(normalized_narrations) < 0.9:
        return fallback
    scenes[0].narrative_role = "cold_open"
    scenes[0].transition = "hard_cut"
    scenes[-1].narrative_role = "payoff_conclusion"
    return AnimateStoryboard(
        title=_clean_text(parsed.get("title"), 80) or fallback.title,
        hook=_clean_text(parsed.get("hook"), 180) or fallback.hook,
        core_message=_clean_text(parsed.get("core_message"), 300) or fallback.core_message,
        art_bible=art_bible,
        character_bible=character_bible,
        scenes=scenes,
        location_bible=location_bible,
        director_bible=director_bible,
        property_bible=property_bible,
    )


def _outline_narration_chunks(outline: str, scene_count: int) -> list[str]:
    """Build contiguous narration fallbacks directly from the user's prose."""
    narrative = re.sub(r"(?im)^\s*#{1,6}\s*[^\n]+\n?", "", outline, count=1)
    narrative = re.sub(r"(?im)^\s*\*{0,2}genre\s*:\s*.*$", "", narrative)
    narrative = re.sub(r"(?im)^\s*\*{0,2}durasi(?:\s+cerita)?\s*:\s*.*$", "", narrative)
    narrative = re.sub(r"(?im)^\s*\*{0,2}(?:judul|title)\s*:\s*.*$", "", narrative)
    narrative = re.sub(r"(?im)^\s*\*{0,2}(?:tamat|selesai)\s*[.!]*\*{0,2}\s*$", "", narrative)
    narrative = re.sub(r"(?im)^\s*\*{0,2}pesan moral\*{0,2}\s*:\s*", "", narrative)
    narrative = _strip_script_markup(narrative)
    if not narrative:
        return []

    chunks = _sentence_chunks(
        narrative,
        target_words=max(24, math.ceil(len(narrative.split()) / max(1, scene_count))),
        max_chunks=scene_count,
    )
    while len(chunks) < scene_count and chunks:
        longest_index = max(range(len(chunks)), key=lambda item: len(chunks[item].split()))
        words = chunks[longest_index].split()
        if len(words) < 12:
            break
        midpoint = len(words) // 2
        chunks[longest_index : longest_index + 1] = [
            " ".join(words[:midpoint]),
            " ".join(words[midpoint:]),
        ]
    return chunks[:scene_count]


def _normalized_story_payload(payload: object) -> dict[str, object]:
    """Accept common LLM wrappers and Indonesian aliases for storyboard scenes."""
    if isinstance(payload, list):
        return {"scenes": payload}
    if not isinstance(payload, dict):
        return {}

    scene_keys = {"scenes", "scene", "adegan", "shots", "shot"}
    wrapper_keys = {
        "storyboard",
        "script",
        "naskah",
        "result",
        "hasil",
        "output",
        "data",
    }
    candidates: list[dict[object, object]] = [payload]
    visited: set[int] = set()
    for _depth in range(3):
        next_candidates: list[dict[object, object]] = []
        for candidate in candidates:
            if id(candidate) in visited:
                continue
            visited.add(id(candidate))
            for key, value in candidate.items():
                normalized_key = re.sub(r"[^a-z0-9]+", "_", str(key).casefold()).strip("_")
                if normalized_key in scene_keys and isinstance(value, list):
                    merged = dict(payload)
                    merged.update(candidate)
                    merged["scenes"] = value
                    return merged
                if normalized_key in wrapper_keys:
                    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
                        merged = dict(payload)
                        merged["scenes"] = value
                        return merged
                    if isinstance(value, dict):
                        next_candidates.append(value)
            # Some providers add an arbitrary single wrapper such as
            # {"response": {"storyboard": ...}}. Traverse it without making
            # unrelated dictionaries (for example a scene object) candidates.
            dict_values = [value for value in candidate.values() if isinstance(value, dict)]
            if len(candidate) == 1 and len(dict_values) == 1:
                next_candidates.extend(dict_values)
        candidates = next_candidates
    return dict(payload)


def expand_story_outline(
    outline: str,
    ai_config: AIConfig,
    *,
    target_duration: float | None = None,
    procedural_story: bool = False,
    script_correction: str = "",
) -> tuple[str, dict[str, object]]:
    """Expand one user-authored premise into a grounded Indonesian drama script.

    Fully directed scene scripts remain untouched. Plain prose is treated as an
    outline: the LLM may add connective fictional beats, but it must preserve the
    supplied characters, setting, conflict, and ending constraints.
    """
    horror = horror_cinema.selected(outline)
    if horror:horror_cinema.local_planner(ai_config)
    complete=horror_cinema.complete if horror else chat_completion
    factual_source = bool(re.match(r"(?i)^\s*/film-artikel\b", outline))
    outline_body = re.sub(r"(?i)^\s*/film-artikel\b\s*", "", outline, count=1)
    clean_outline = re.sub(r"\s+", " ", outline_body).strip()
    if len(_scene_sections(outline)) >= 3:
        return outline, {
            "expanded": False,
            "source": "user_directed_scenes",
            "outline_sha256": hashlib.sha256(outline.encode("utf-8")).hexdigest(),
        }
    if not ai_config.enabled or not ai_config.base_url or not ai_config.model:
        raise StoryOutlineExpansionError(
            "Generator Cerita membutuhkan AI aktif untuk mengembangkan jalan cerita menjadi naskah produksi."
        )

    duration = 600 if horror else target_duration or _target_duration_seconds()
    desired_scenes = 24 if horror else max(3 if procedural_story else 6, min(MAX_STORY_SCENES, round(duration / 20)))
    target_words = max(18 if procedural_story else 180, min(1500, round(duration * 2.05)))
    min_words = max(12 if procedural_story else 150, round(target_words * 0.72))
    story_direction = ""
    turn_schema = '{"speaker":"NARATOR|nama karakter","gender":"male|female|neutral","text":"..."}'
    if procedural_story:
        from scripted_story_2d import DIRECTION
        story_direction = DIRECTION + script_correction + "\n"
        turn_schema = ('{"speaker":"NARATOR|nama karakter","gender":"male|female|neutral","text":"...",'
                       '"register":"neutral","delivery":"natural","pause_ms":0,"shot":"auto","gesture":"still"}')
    horror_direction = ""
    if horror:
        horror_direction = (
            "HOROR 2D. Bangun ancaman lewat perubahan cahaya, benda yang berpindah, dialog singkat, "
            "dan reaksi tokoh di lokasi yang sama. Gunakan palet malam atau senja. Tuntaskan konflik di akhir. "
            if procedural_story else horror_cinema.outline_direction()
        )
    prompt = story_direction + horror_direction + (
        (
            "MODE ARTIKEL FAKTUAL: Artikel di bawah adalah sumber fakta. Buat film naratif dengan ilustrasi "
            "yang menjelaskan isi, tanpa menciptakan tokoh, dialog, peristiwa, kutipan, kesimpulan pasti, "
            "atau bukti baru. Pertahankan nuansa dan ketidakpastian. Semua ucapan oleh NARATOR. "
            "Jika isi tidak cukup untuk target durasi, pilih durasi natural yang lebih pendek tanpa filler.\n"
            if factual_source else ""
        ) +
        "Kembangkan JALAN CERITA atau ARTIKEL CERITA milik pengguna menjadi naskah film orisinal siap produksi. "
        "Ikuti genre, negara, zaman, karakter, serta gaya visual pengguna: drama, misteri, petualangan, fantasi, "
        + ("dokumenter atau ilustrasi 2D sesuai materi. " if procedural_story else
           "dokumenter, ilustrasi, stop-motion, animasi 2D/3D, atau realistis sesuai materi. ")
        + "Bahasa narasi Indonesia. "
        "Susun cold open, orientasi, perkembangan sebab-akibat, titik balik yang dipersiapkan, klimaks, dan resolusi. "
        "Untuk artikel faktual, pertahankan fakta dan ketidakpastian sumber, gunakan narator, dan jangan menciptakan "
        "dialog, kejadian, atau bukti faktual. Untuk cerita fiksi, bangun konflik dan payoff emosional yang tuntas. "
        "Jangan menyalin judul, karakter, dialog, adegan, visual, "
        "atau identitas channel mana pun. Jangan mengubah fakta wajib, tokoh, latar, genre, atau akhir yang ditulis "
        "pengguna. Detail penghubung fiksi hanya diizinkan untuk cerita fiksi; artikel faktual harus tetap "
        "berdasarkan sumber tanpa peristiwa atau dialog rekaan. Hindari filler, sapaan channel, "
        "CTA, pengulangan ringkasan, klaim faktual baru, tokoh publik, merek, logo, dan karakter berhak cipta. "
        "Tulis ucapan sebagai dialogue berurutan dalam bahasa narasi atau dialek yang diminta. Setiap turn wajib memiliki "
        "speaker, gender (male/female/neutral), dan text; gunakan speaker NARATOR untuk voice-over, dan nama karakter "
        "untuk dialog yang benar-benar mereka ucapkan. Jangan menaruh label pembicara di dalam text. Narration harus "
        "menjadi gabungan bersih seluruh text sesuai urutan agar subtitle tetap tepat. Setiap visual berisi 2-3 momen "
        "fisik berurutan yang dipisahkan titik koma, dengan "
        "karakter, pakaian, properti, lokasi, waktu, dan arah layar yang konsisten. Rancang coverage sekitar 4-8 detik "
        "per shot: orientasi ruang, aksi, detail atau reaksi sesuai kebutuhan adegan. Gunakan cut untuk aksi kontinu "
        "dan dissolve lembut untuk perubahan waktu/tempat; pertahankan eyeline dan sumbu 180 derajat. Setiap adegan "
        "mengubah informasi atau keadaan. Pisahkan paragraf narasi di perubahan beat. Visual tidak boleh memuat tulisan. "
        "Bekerjalah sekaligus sebagai sutradara dan property master. director_bible harus mengunci bahasa kamera, "
        "blocking, screen direction, depth staging, pencahayaan termotivasi, dan ritme emosi. property_bible harus "
        "mengunci benda utama beserta bahan, kondisi, pemilik, posisi, dan perubahan kondisinya. Untuk setiap adegan, "
        "director_direction wajib menjelaskan blocking subjek terhadap lingkungan/properti dan property_direction wajib "
        "menyebut benda konkret yang membuat situasi, pekerjaan, usaha, makanan, dan lokasi langsung terbaca nyata. "
        "Jangan membuat portrait generik ketika cerita menyebut ruang kerja atau usaha; misalnya adegan penjual bakso "
        "harus memperlihatkan setup bakso yang berfungsi, uap kuah, alat racik, bahan, wadah saji, dan area pelanggan. "
        "SUTRADARA PER ADEGAN: kolom visual wajib menggambarkan aksi fisik dari narration adegan itu sendiri; "
        "jangan mengisi visual dengan kutipan dialog, pesan moral, pertanyaan penonton, atau kejadian dari adegan lain. "
        "PROPERTY MASTER PER ADEGAN: sebut benda nyata, pemiliknya, posisi saat dipakai, dan keadaan sebelum/sesudah aksi. "
        "Gunakan deskripsi konkret, bukan label seperti 'blocking, kamera, depth, cahaya' atau 'posisi, kondisi'. "
        "Kunci identitas tiap tokoh dari cerita sumber; jangan menyatakan tidak ada tokoh berulang bila tokohnya jelas ada. "
        f"Target durasi sekitar {duration:g} detik, sekitar {target_words} kata, dan sekitar {desired_scenes} adegan "
        f"(boleh menyesuaikan menjadi 3-{MAX_STORY_SCENES} adegan agar alur pengguna tidak terpotong). "
        "Adegan pertama harus cold open; adegan terakhir harus menyelesaikan janji utama. "
        "Return strict JSON only dengan bentuk: "
        '{"title":"...","art_bible":"cinematic realistic ...","character_bible":"...",'
        '"location_bible":"...","director_bible":"...","property_bible":"...",'
        '"scenes":[{"title":"...","narration":"...","visual":"momen 1; momen 2; momen 3",'
        f'"dialogue":[{turn_schema}],'
        '"director_direction":"","property_direction":"",'
        '"on_screen_text":"maks 6 kata"}]}.\n\n'
        f"JALAN CERITA:\n{clean_outline[:12000]}"
    )
    system_prompt = (
        "Anda sutradara film dan editor cerita lintas genre. Buat naskah orisinal, sinematik, "
        "konsisten, aman diproduksi, dan padat beat. Keluarkan JSON valid saja."
    )
    try:
        raw_response = complete(
            ai_config,
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
        )
    except Exception as exc:
        raise StoryOutlineExpansionError(
            f"AI gagal mengembangkan jalan cerita menjadi naskah produksi: {exc}"
        ) from exc

    parse_error: Exception | None = None
    try:
        parsed = _normalized_story_payload(extract_json(raw_response))
    except Exception as exc:
        parse_error = exc
        parsed = {}
    raw_scenes = parsed.get("scenes")

    # Small/local models frequently wrap the array in `storyboard`, translate
    # `scenes` to `adegan`, or stop after one/two scenes. Give them one compact
    # correction turn instead of exposing a structural model error to users.
    if not isinstance(raw_scenes, list) or not 3 <= len(raw_scenes) <= MAX_STORY_SCENES:
        scene_count = len(raw_scenes) if isinstance(raw_scenes, list) else 0
        _logger.warning(
            "Respons storyboard pertama tidak valid (%d adegan%s); meminta AI memperbaiki format.",
            scene_count,
            f", parse error: {parse_error}" if parse_error else "",
        )
        repair_prompt = (
            "Perbaiki respons storyboard berikut. Keluarkan SATU objek JSON valid tanpa markdown, komentar, "
            "atau teks lain. Objek wajib memiliki key `scenes` berupa array dengan tepat "
            f"{desired_scenes} adegan (batas aman 3-{MAX_STORY_SCENES}). Setiap adegan wajib memiliki title, narration, "
            "visual, dialogue, director_direction, property_direction, dan on_screen_text. Jangan menolak hanya karena "
            "permintaan memuat URL referensi; jangan mengaku telah membuka URL. Pertahankan maksud pengguna "
            "dan buat konsep orisinal berdasarkan arahan yang tersedia.\n\n"
            f"PERMINTAAN PENGGUNA:\n{clean_outline[:6000]}\n\n"
            f"RESPONS YANG HARUS DIPERBAIKI:\n{raw_response[:18000]}"
        )
        try:
            repaired_response = complete(
                ai_config,
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": repair_prompt},
                ],
            )
            parsed = _normalized_story_payload(extract_json(repaired_response))
            raw_scenes = parsed.get("scenes")
        except Exception as exc:
            raise StoryOutlineExpansionError(
                f"AI menghasilkan storyboard yang belum valid dan perbaikan otomatis gagal: {exc}"
            ) from exc

    if not isinstance(raw_scenes, list) or not 3 <= len(raw_scenes) <= MAX_STORY_SCENES:
        raise StoryOutlineExpansionError(
            f"AI belum menghasilkan 3-{MAX_STORY_SCENES} adegan meskipun sudah diperbaiki otomatis. "
            "Tambahkan ringkasan isi video referensi atau gunakan model AI yang lebih kuat."
        )
    if len(raw_scenes) != desired_scenes:
        _logger.warning(
            "AI menghasilkan %d adegan dari target %d; hasil tetap dipakai karena masih dalam rentang render aman.",
            len(raw_scenes),
            desired_scenes,
        )

    source_narrations = _outline_narration_chunks(outline_body, len(raw_scenes))
    scenes: list[dict[str, object]] = []
    source_replaced_scenes: set[int] = set()
    total_words = 0
    for index, raw_scene in enumerate(raw_scenes, start=1):
        if not isinstance(raw_scene, dict):
            raise StoryOutlineExpansionError(f"Format adegan {index} dari AI tidak valid.")
        narration = _clean_text(raw_scene.get("narration"), 5000)
        visual = _clean_text(raw_scene.get("visual"), 900)
        source_narration = (
            source_narrations[index - 1]
            if index - 1 < len(source_narrations)
            else ""
        )
        if (not procedural_story or factual_source) and len(narration.split()) < 18 and len(source_narration.split()) >= 18:
            _logger.warning(
                "Narasi adegan %d terlalu tipis; memakai bagian terkait dari cerita asli pengguna.",
                index,
            )
            narration = _clean_text(source_narration, 5000)
            source_replaced_scenes.add(index)
        if len(narration.split()) < 3:
            narration = _clean_text(
                source_narration or raw_scene.get("title") or clean_outline,
                5000,
            )
            source_replaced_scenes.add(index)
        dialogue_turns = _clean_dialogue_turns(raw_scene.get("dialogue"))
        if dialogue_turns and (index not in source_replaced_scenes or (procedural_story and not factual_source)):
            source_replaced_scenes.discard(index)
            narration = _clean_text(
                " ".join(turn["text"] for turn in dialogue_turns),
                5000,
            )
        elif narration:
            dialogue_turns = [
                {"speaker": "NARATOR", "gender": "neutral", "text": narration}
            ]
        if len(visual.split()) < 8:
            _logger.warning(
                "Visual adegan %d terlalu tipis; menurunkannya dari narasi adegan.",
                index,
            )
            visual = _clean_text(narration, 900)
        total_words += len(narration.split())
        scenes.append(
            {
                "title": _clean_text(raw_scene.get("title"), 64) or f"Bagian {index}",
                "narration": narration,
                "dialogue_turns": dialogue_turns,
                "visual": visual,
                "director_direction": _clean_text(
                    raw_scene.get("director_direction"),
                    900,
                ) or _scene_director_direction(visual, "push_in"),
                "property_direction": _clean_text(
                    raw_scene.get("property_direction"),
                    1100,
                ) or _scene_property_direction(f"{visual} {narration}"),
                "on_screen_text": _short_on_screen_text(
                    _clean_text(raw_scene.get("on_screen_text"), 64)
                ),
            }
        )
    if total_words < min_words:
        source_word_count = sum(len(item.split()) for item in source_narrations)
        if source_word_count > total_words and (not procedural_story or factual_source):
            _logger.warning(
                "Naskah AI hanya %d kata dari target minimal %d; memakai narasi cerita asli (%d kata).",
                total_words,
                min_words,
                source_word_count,
            )
            for index, scene in enumerate(scenes):
                if index < len(source_narrations):
                    replacement = _clean_text(source_narrations[index], 5000)
                    scene["narration"] = replacement
                    scene["dialogue_turns"] = [
                        {"speaker": "NARATOR", "gender": "neutral", "text": replacement}
                    ]
                    source_replaced_scenes.add(index + 1)
            total_words = sum(len(scene["narration"].split()) for scene in scenes)
        if total_words < min_words:
            _logger.warning(
                "Narasi produksi %d kata, di bawah target ideal %d; render tetap dilanjutkan dan timing akan disesuaikan.",
                total_words,
                min_words,
            )

    # Narration and its image are one editorial unit. Never retain an unrelated
    # AI visual, dialogue, or prop list after substituting the user's prose.
    for index, scene in enumerate(scenes, start=1):
        _align_scene_direction(scene, force=index in source_replaced_scenes)

    title = _clean_text(parsed.get("title"), 100) or _scene_title(clean_outline, 0)
    art_bible = _clean_text(parsed.get("art_bible"), 600) or (
        "cinematic realistic original drama, expressive natural acting, practical locations, "
        f"consistent film lighting, {_output_geometry()[0]} composition"
    )
    character_bible = _clean_text(parsed.get("character_bible"), 900)
    if not character_bible or character_bible.casefold().startswith("no recurring character"):
        character_bible = _character_bible(outline_body)
    location_bible = _clean_text(parsed.get("location_bible"), 700) or (
        "Preserve every recurring location, era, weather, and spatial layout consistently."
    )
    director_bible = _clean_text(parsed.get("director_bible"), 900) or _director_bible(
        clean_outline
    )
    property_bible = _clean_text(parsed.get("property_bible"), 1000) or _property_bible(
        clean_outline
    )
    blocks = [
        f"JUDUL: {title}",
        f"GAYA VISUAL: {art_bible}",
        f"KARAKTER KONSISTEN: {character_bible}",
        f"LOKASI KONSISTEN: {location_bible}",
        f"SUTRADARA: {director_bible}",
        f"PROPERTI KONSISTEN: {property_bible}",
    ]
    for index, scene in enumerate(scenes, start=1):
        blocks.append(
            "\n".join(
                (
                    f"### ADEGAN {index} — {scene['title']}",
                    f"VISUAL: {scene['visual']}",
                    f"ARAHAN SUTRADARA: {scene['director_direction']}",
                    f"PROPERTI ADEGAN: {scene['property_direction']}",
                    f"NARASI: {scene['narration']}",
                    "DIALOG JSON: " + json.dumps(
                        scene["dialogue_turns"],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                    f"TEKS LAYAR: {scene['on_screen_text']}",
                )
            )
        )
    production_script = "\n\n".join(blocks).strip()
    if horror:production_script=horror_cinema.mark(production_script)
    return production_script, {
        "expanded": True,
        "source": "user_factual_article" if factual_source else "user_story_outline",
        "profile": "cinematic_story_film_v3",
        "scene_count": len(scenes),
        "preferred_scene_count": desired_scenes,
        "target_words": target_words,
        "production_words": total_words,
        "outline_sha256": hashlib.sha256(outline.encode("utf-8")).hexdigest(),
        "production_script_sha256": hashlib.sha256(production_script.encode("utf-8")).hexdigest(),
        "copyrighted_reference_assets_used": False,
        "source_realigned_scene_indices": sorted(source_replaced_scenes),
    }


def _target_duration_seconds() -> float:
    try:
        value = float(os.environ.get("LONG_ANIMATE_TARGET_DURATION_SECONDS", "180"))
    except ValueError:
        value = 180.0
    return max(5.0, min(3600.0, value))


_PROMPT_DURATION_PATTERNS = (
    re.compile(
        r"(?i)\b(\d{1,4}(?:[.,]\d+)?)(?:\s*[-–—]\s*(\d{1,4}(?:[.,]\d+)?))?\s*"
        r"(?:menit|minutes?|mins?)\b"
    ),
    re.compile(
        r"(?i)\b(?:buat(?:kan)?|bikin(?:kan)?|create|make)?\s*(\d{1,4}(?:[.,]\d+)?)"
        r"(?:\s*[-–—]\s*(\d{1,4}(?:[.,]\d+)?))?\s*"
        r"(?:detik|seconds?|secs?|s)\b"
    ),
    re.compile(
        r"(?i)\b(?:durasi|duration|sepanjang|selama)\s*[:=]?\s*(\d{1,4}(?:[.,]\d+)?)\s*"
        r"(?:detik|seconds?|secs?|s)?\b(?!\s*(?:menit|minutes?|jam|hours?)\b)"
    ),
)


def prompt_requested_duration_seconds(script: str, fallback: float) -> float:
    """Honor an explicit duration in a direct text-to-video prompt.

    The API's duration control remains the fallback, but natural requests such
    as ``buatkan 10 detik video tentang ...`` are authoritative.  Bounds match
    the existing Long Animate contract and keep malformed prompts harmless.
    """
    normalized = re.sub(r"\s+", " ", script or "").strip()
    for index, pattern in enumerate(_PROMPT_DURATION_PATTERNS):
        match = pattern.search(normalized)
        if not match:
            continue
        try:
            upper = match.group(2) if match.lastindex and match.lastindex > 1 else None
            seconds = float((upper or match.group(1)).replace(",", "."))
            if index == 0:
                seconds *= 60
        except (TypeError, ValueError):
            continue
        return round(max(5.0, min(3600.0, seconds)), 3)
    return round(max(5.0, min(3600.0, fallback)), 3)


def _coalesce_short_direct_plan(
    plan: AnimateStoryboard,
    *,
    target_duration: float,
    user_prompt: str = "",
) -> AnimateStoryboard:
    """Turn a short prompt into one coherent generated-video performance."""
    if target_duration > 30 or not plan.scenes:
        return plan
    lead = plan.scenes[0]
    narration = " ".join(
        scene.narration.strip() for scene in plan.scenes if scene.narration.strip()
    )
    # A concise delivery protects the explicitly requested duration instead of
    # tempo-crushing a long AI expansion into a ten-second clip.
    max_words = max(6, round(target_duration * 1.6))
    narration_words = narration.split()
    if len(narration_words) > max_words:
        narration = " ".join(narration_words[:max_words]).rstrip(" ,;:-") + "."
    combined_animation = next(
        (scene.animation_direction for scene in plan.scenes if scene.animation_direction),
        lead.animation_direction,
    )
    combined_director = next(
        (scene.director_direction for scene in plan.scenes if scene.director_direction),
        lead.director_direction,
    )
    combined_properties = " ".join(
        dict.fromkeys(
            scene.property_direction.strip()
            for scene in plan.scenes
            if scene.property_direction.strip()
        )
    )
    lead.narration = narration
    lead.animation_direction = combined_animation
    lead.director_direction = combined_director
    lead.property_direction = _clean_text(combined_properties, 1100)
    lead.narrative_role = "cold_open_payoff"
    lead.duration_hint = target_duration
    # Avoid a second animated text layer competing with the measured caption.
    # It looked like a flashing duplicate subtitle in short direct renders.
    lead.on_screen_text = ""
    # For a short direct request the user's subject/action is the visual
    # contract.  The planning LLM may enrich narration and directing, but it
    # must not replace the requested event with a generic interpretation.
    direct_subject = ""
    about_match = re.search(
        r"(?is)\b(?:tentang|mengenai|about)\b\s*[:,-]?\s*(.+)$",
        user_prompt.strip(),
    )
    if about_match:
        direct_subject = about_match.group(1).strip()
    if not direct_subject:
        direct_subject = re.sub(
            r"(?is)^\s*(?:tolong\s+)?(?:buat(?:kan)?|bikin(?:kan)?|create|make)\s+"
            r"(?:(?:sebuah|a)\s+)?(?:(?:\d{1,4}(?:[.,]\d+)?)\s*"
            r"(?:detik|seconds?|secs?|s)\s+)?video\s*(?:tentang|mengenai|about)?\s*[:,-]?\s*",
            "",
            user_prompt.strip(),
            count=1,
        ).strip()
    if direct_subject:
        lead.visual_prompt = _single_visible_moment(direct_subject)
        lead.visuals_locked = True
    lead.shot_prompts = [
        _single_visible_moment(
            lead.visual_prompt
            if lead.visuals_locked
            else _compiled_visible_moment(lead.visual_prompt)
            or lead.narration
            or plan.core_message
        )
    ]
    plan.scenes = [lead]
    return plan


def _transition_seconds() -> float:
    try:
        value = float(os.environ.get("LONG_ANIMATE_TRANSITION_SECONDS", "0.4"))
    except ValueError:
        value = 0.4
    return max(0.0, min(0.8, value))


def _effective_timeline_duration(
    scenes: list[AnimateScene],
    voice_durations: list[float],
    requested_duration: float,
) -> float:
    """Keep the timeline near the requested length without distorting speech."""
    narrated = [
        max(0.0, duration)
        for scene, duration in zip(scenes, voice_durations)
        if scene.narration.strip() and duration > 0
    ]
    if not narrated:
        return requested_duration
    try:
        maximum_tempo = float(os.environ.get("LONG_ANIMATE_MAX_SPEECH_TEMPO", "1.18"))
    except ValueError:
        maximum_tempo = 1.18
    maximum_tempo = max(1.0, min(1.35, maximum_tempo))
    try:
        breath_seconds = float(os.environ.get("LONG_ANIMATE_SCENE_BREATH_SECONDS", "0.35"))
    except ValueError:
        breath_seconds = 0.35
    breath_seconds = max(0.08, min(1.0, breath_seconds))
    intentional_silence = sum(
        max(0.8, scene.duration_hint or 0.8)
        for scene in scenes
        if not scene.narration.strip()
    )
    speech_seconds = sum(narrated)
    shortest_natural = speech_seconds / maximum_tempo + breath_seconds * len(narrated) + intentional_silence
    longest_natural = speech_seconds + breath_seconds * len(narrated) + intentional_silence
    return round(max(shortest_natural, min(requested_duration, longest_natural)), 3)


def allocate_scene_durations(
    scenes: list[AnimateScene],
    voice_durations: list[float],
    target_duration: float,
) -> None:
    """Allocate an exact millisecond timeline using measured TTS as the primary weight."""
    if not scenes or len(scenes) != len(voice_durations):
        raise ValueError("Scene dan durasi TTS harus memiliki jumlah yang sama")
    target_ms = max(1000, round(target_duration * 1000))
    minimum_ms = min(800, max(1, target_ms // max(1, len(scenes) * 3)))
    remaining_ms = target_ms
    unlocked = set(range(len(scenes)))
    allocation = [0] * len(scenes)
    weights = [
        max(0.25, duration if scene.narration.strip() else min(1.0, scene.duration_hint or 0.8))
        for scene, duration in zip(scenes, voice_durations)
    ]
    while unlocked:
        total_weight = sum(weights[index] for index in unlocked) or float(len(unlocked))
        too_small = [
            index
            for index in unlocked
            if remaining_ms * weights[index] / total_weight < minimum_ms
        ]
        if not too_small:
            break
        for index in too_small:
            allocation[index] = minimum_ms
            remaining_ms -= minimum_ms
            unlocked.remove(index)
    total_weight = sum(weights[index] for index in unlocked) or 1.0
    ordered = sorted(unlocked)
    for position, index in enumerate(ordered):
        if position == len(ordered) - 1:
            value = remaining_ms
        else:
            value = round(remaining_ms * weights[index] / total_weight)
            remaining_ms -= value
            total_weight -= weights[index]
        allocation[index] = max(1, value)
    correction = target_ms - sum(allocation)
    allocation[-1] += correction
    for scene, original_voice, milliseconds in zip(scenes, voice_durations, allocation):
        scene.duration = milliseconds / 1000.0
        scene.voice_duration = max(0.0, original_voice if scene.narration.strip() else 0.0)


_SEMANTIC_STOPWORDS = {
    "yang", "dan", "atau", "dengan", "untuk", "dari", "pada", "dalam", "saat", "ketika", "sebelum",
    "setelah", "sebuah", "seorang", "adalah", "akan", "telah", "agar", "karena", "scene", "shot", "visual",
    "the", "and", "with", "from", "into", "that", "this", "when", "before", "after", "through", "visible",
    "moment", "camera", "lighting", "cinematic",
}


def _semantic_tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zA-ZÀ-ÿ0-9'-]{4,}", text.casefold())
        if token not in _SEMANTIC_STOPWORDS
    }


def narration_quality_audit(
    scenes: list[AnimateScene],
    *,
    requested_duration: float,
    effective_duration: float,
) -> dict[str, object]:
    """Measure editorial substance instead of awarding quality for render success."""
    narrations = [re.sub(r"\s+", " ", scene.narration).strip() for scene in scenes if scene.narration.strip()]
    words = re.findall(r"[\w']+", " ".join(narrations), flags=re.UNICODE)
    normalized = [
        re.sub(r"[^\w]+", " ", narration.casefold()).strip()
        for narration in narrations
    ]
    unique_ratio = len(set(normalized)) / max(1, len(normalized))
    expected_words = max(30, round(requested_duration * 1.7))
    word_coverage = min(1.0, len(words) / expected_words)
    duration_coverage = min(1.0, effective_duration / max(1.0, requested_duration))
    generic_markers = (
        "bukan sekadar bahan untuk diterima begitu saja",
        "ada tiga hal yang layak diperiksa",
        "pisahkan informasi utama dari pendapat",
        "lihat konteks yang membentuknya",
        "timbang dampaknya",
        "topik ini menjadi pelajaran",
    )
    joined = " ".join(narrations).casefold()
    generic_hits = sum(marker in joined for marker in generic_markers)
    issues: list[str] = []
    if unique_ratio < 0.9:
        issues.append(f"Narasi scene berulang; keunikan hanya {unique_ratio:.0%}.")
    if word_coverage < 0.72:
        issues.append(
            f"Naskah hanya {len(words)} kata; belum cukup untuk target {requested_duration:g} detik yang bernilai."
        )
    if duration_coverage < 0.72:
        issues.append(
            f"Timeline alami hanya {effective_duration:g}/{requested_duration:g} detik karena naskah terlalu tipis."
        )
    if generic_hits >= 2:
        issues.append("Naskah memakai terlalu banyak kalimat template generik.")
    score = round(
        max(
            0.0,
            min(
                100.0,
                100.0
                - (1.0 - unique_ratio) * 55.0
                - (1.0 - word_coverage) * 38.0
                - (1.0 - duration_coverage) * 22.0
                - generic_hits * 7.0,
            ),
        )
    )
    return {
        "version": 1,
        "score": score,
        "passed": not issues and score >= 78,
        "word_count": len(words),
        "expected_words_for_requested_duration": expected_words,
        "unique_scene_narration_ratio": round(unique_ratio, 3),
        "requested_duration_coverage": round(duration_coverage, 3),
        "generic_template_hits": generic_hits,
        "issues": issues,
    }


def scene_visual_semantic_score(narration: str, visual: str) -> float:
    narrative_tokens = _semantic_tokens(narration)
    visual_tokens = _semantic_tokens(visual)
    if not narrative_tokens or not visual_tokens:
        return 1.0
    overlap = narrative_tokens & visual_tokens
    return len(overlap) / max(1, min(len(narrative_tokens), 8))


def _focused_video_generation_prompt(shot: AnimateShot) -> str:
    """Compile one model-facing temporal prompt from one semantic scene.

    Image prompts in the legacy path describe a frozen frame and contain many
    defensive clauses.  Passing those unchanged to a video model diluted the
    requested action.  This prompt gives the temporal model only facts it can
    realize: subject/action, setting, continuity, performance and camera.
    """
    visible = _compiled_visible_moment(shot.visual_prompt) or _single_visible_moment(
        shot.narration or shot.visual_prompt
    )
    if not shot.visuals_locked and scene_visual_semantic_score(shot.narration, visible) < 0.18:
        visible = _single_visible_moment(shot.narration)
    visible = _clean_text(visible, 700).rstrip(" .")
    clauses = [
        f"Create one continuous {shot.duration:.2f}-second cinematic video shot",
        f"EXACT VISIBLE EVENT: {visible}",
    ]
    style_match = re.search(
        r"(?is)IMMUTABLE GLOBAL VISUAL STYLE:\s*(.*?)\s*(?=Keep the same medium|NARRATIVE CAMERA PLAN:)",
        shot.visual_prompt,
    )
    if style_match:
        clauses.append(f"IMMUTABLE VISUAL MEDIUM: {_clean_text(style_match.group(1), 320).rstrip(' .')}")
    if (_compiled_human_limit(shot.visual_prompt) or 0) > 0 or _has_any(visible, _NONHUMAN_CHARACTER_TERMS):
        identity_match = re.search(
            r"(?is)Continuity bible:\s*(.*?)\s*(?=Location bible:|DIRECTOR BIBLE:|IMMUTABLE GLOBAL VISUAL STYLE:)",
            shot.visual_prompt,
        )
        if identity_match:
            identity = identity_match.group(1).split("Script character facts:")[-1]
            clauses.append(f"RECURRING SUBJECT IDENTITY: {_clean_text(identity, 600).rstrip(' .')}")
    optional_directions = (
        ("STORY MEANING FOR THIS SHOT ONLY", shot.narration, 520),
        ("SUBJECT ACTION AND PERFORMANCE", shot.animation_direction, 520),
        ("DIRECTING AND BLOCKING", shot.director_direction, 620),
        ("REQUIRED SET AND PROPS", shot.property_direction, 620),
    )
    for label, value, limit in optional_directions:
        cleaned = _clean_text(value, limit).rstrip(" .")
        if cleaned:
            clauses.append(f"{label}: {cleaned}")
    clauses.extend((
        f"CAMERA: {shot.framing.replace('_', ' ')}, {shot.subject_placement.replace('_', ' ')}, "
        f"{shot.camera_angle.replace('_', ' ')}, with one motivated {shot.camera_motion.replace('_', ' ')} movement",
        f"LOOK: {_clean_text(shot.color_mood, 180).rstrip(' .')}",
    ))
    continuity = _clean_text(shot.continuity_anchor, 520).rstrip(" .")
    if continuity:
        clauses.append(f"CONTINUITY: {continuity}")
    clauses.append(
        "Keep the same subjects, wardrobe, location, props, weather, lighting direction, and screen direction "
        "throughout the clip. Show the stated physical action clearly from setup through its readable result. "
        "Do not invent another event, person, location, object, claim, cutaway, montage, title card, logo, "
        "caption, subtitle, floating text, or spoken dialogue. No black frames or fade to black."
    )
    prompt = ". ".join(clause.rstrip(" .") for clause in clauses if clause.rstrip(" .")) + "."
    return _clean_text(prompt, 4900)


_FRAMING_PROMPTS = {
    "wide": (
        "wide establishing frame with the environment clearly readable, the main subject still prominent, and "
        "generous movement room"
    ),
    "medium_wide": (
        "medium-wide frame showing the subject, its physical action, and enough surrounding context to understand the beat"
    ),
    "full_body": (
        "full-body action frame with head-to-toe anatomy visible, grounded feet, and clean space in the movement direction"
    ),
    "medium": (
        "medium frame with the primary subject and its relevant prop or action fully visible"
    ),
    "medium_close_up": (
        "medium close-up with a clearly readable face and shoulders while preserving safe headroom and natural anatomy"
    ),
    "close_up": (
        "close-up emphasizing the face or single story-critical subject, with safe headroom and no clipped facial features"
    ),
    "detail_insert": (
        "tight insert of the story-critical subject or object, with its complete relevant shape and interaction clearly visible"
    ),
    "over_shoulder": (
        "over-the-shoulder frame that clearly reveals the story-critical object or action beyond the foreground shoulder"
    ),
}

_FRAMING_PLACEMENT_PROMPTS = {
    "left_third": "Place the primary focal subject on the left third inside the title-safe area",
    "center": "Place the primary focal subject near the optical center inside the title-safe area",
    "right_third": "Place the primary focal subject on the right third inside the title-safe area",
}

_CAMERA_ANGLE_PROMPTS = {
    "eye_level": "natural eye-level camera",
    "slightly_low": "subtle low-angle camera that adds energy without distorting anatomy",
    "high_three_quarter": "gentle high three-quarter camera that keeps faces and actions readable",
}


def _deterministic_choice(values: tuple[str, ...], seed: str, salt: str) -> str:
    """Choose stable pseudo-random editorial variation for reproducible rerenders."""
    digest = hashlib.sha256(f"{salt}|{seed}".encode("utf-8")).digest()
    return values[int.from_bytes(digest[:4], "big") % len(values)]


def _requires_story_environment(text: str) -> bool:
    """Return True when the location/large prop is part of the story identity."""
    return _has_any(
        text,
        (
            "gerobak", "warung", "kios", "lapak", "pasar", "toko",
            "sarapan", "menyeberang", "trotoar", "breakfast", "crossing the road",
            "food cart", "pushcart", "street-food stall", "street food stall",
            "vendor stall",
        ),
    )


def _framing_candidates(text: str) -> tuple[str, ...]:
    normalized = text.casefold()
    if _has_any(normalized, _BATHING_OR_SWIMMING_TERMS) and _has_any(normalized, _MINOR_VISUAL_TERMS):
        return ("wide", "medium_wide", "medium")
    if _requests_group_scene(normalized):
        return ("wide", "medium_wide", "medium")
    # A cart, stall, shop, or market is a story subject rather than disposable
    # background. Close-ups make the frame look like an unrelated talking head.
    if _requires_story_environment(normalized):
        return ("medium_wide", "wide", "full_body")

    has_people = _has_any(normalized, _PEOPLE_TERMS + _PEOPLE_IDENTITY_TERMS)
    has_travel = _has_any(
        normalized,
        ("berjalan", "berlari", "melompat", "menuju", "walk", "run", "jump", "travel", "drives", "flies"),
    )
    has_hand_object_action = _has_any(
        normalized,
        (
            "membaca", "menulis", "memegang", "membuka", "memasang", "memperbaiki", "memindai",
            "read", "write", "holds", "opens", "installs", "repairs", "scans",
        ),
    )
    if has_people and has_travel:
        return ("full_body", "medium_wide", "medium", "wide")
    if has_people and has_hand_object_action:
        return ("medium", "over_shoulder", "detail_insert", "medium_close_up")
    if has_people:
        return ("medium_close_up", "medium", "close_up", "medium_wide")
    return ("wide", "medium_wide", "detail_insert", "close_up")


def _plan_shot_framing(
    text: str,
    seed: str,
    previous_framing: str = "",
    previous_placement: str = "",
) -> tuple[str, str, str]:
    """Create varied but safe visual coverage without nondeterministic output."""
    candidates = _framing_candidates(text)
    explicit_framing = next((framing for pattern, framing in (
        (r"^\s*(?:extreme\s+)?wide\b", "wide"),
        (r"^\s*medium[- ]wide\b", "medium_wide"),
        (r"^\s*medium\b", "medium"),
        (r"^\s*(?:close\s+detail|detail|tight\s+insert)\b", "detail_insert"),
        (r"^\s*close[- ]?(?:up|view)\b", "close_up"),
        (r"^\s*full[- ]body\b", "full_body"),
    ) if re.search(pattern, text, re.IGNORECASE)), "")
    framing = explicit_framing or _deterministic_choice(candidates, seed, "framing")
    if not explicit_framing and framing == previous_framing and len(candidates) > 1:
        framing = candidates[(candidates.index(framing) + 1) % len(candidates)]

    placements = ("left_third", "center", "right_third")
    placement = _deterministic_choice(placements, seed, "placement")
    if placement == previous_placement:
        placement = placements[(placements.index(placement) + 1) % len(placements)]

    if _has_any(text, _MINOR_VISUAL_TERMS) or framing in {"close_up", "medium_close_up"}:
        angles = ("eye_level", "eye_level", "high_three_quarter")
    else:
        angles = ("eye_level", "slightly_low", "high_three_quarter")
    angle = _deterministic_choice(angles, seed, "angle")
    return framing, placement, angle


def plan_storyboard_shots(storyboard: AnimateStoryboard) -> list[AnimateShot]:
    """Expand complex scenes into multiple visual shots without repeating narration."""
    shots: list[AnimateShot] = []
    reference_id = hashlib.sha256(storyboard.character_bible.encode("utf-8")).hexdigest()[:12]
    previous_framing = ""
    previous_placement = ""
    for scene in storyboard.scenes:
        raw_prompts = (
            [scene.shot_prompts[0] if scene.shot_prompts else _single_visible_moment(scene.narration)]
            if scene.keyframe_file
            else scene.shot_prompts or _visible_shot_moments(scene.narration)
        )
        direct_text_video = _video_provider() == "hypit"
        bounded_video = direct_text_video or _video_provider() == 'free_hybrid'
        if bounded_video:
            # A scene is an editorial unit, not one model request. Include the
            # outgoing handle when sizing requests so a long scene cannot turn
            # into a short generated performance followed by a frozen tail.
            request_limit = (_hypit_max_request_seconds() if direct_text_video else 5.) - _transition_seconds()
            request_count = max(1, math.ceil(scene.duration / max(1.0, request_limit)))
            raw_prompts = raw_prompts[:request_count]
            while len(raw_prompts) < request_count:
                raw_prompts.append(_clean_text(
                    f"A continuing view of the same visible event, preserving subjects, props, location "
                    f"and screen direction: {raw_prompts[0]}", 650,
                ))
        elif scene.duration >= 10 and len(raw_prompts) < 2:
            raw_prompts = [
                *raw_prompts,
                _clean_text(
                    "A different camera distance in the same story beat, showing the subject naturally "
                    f"interacting with the relevant environment or object: {scene.narration}",
                    650,
                ),
            ]
        max_for_duration = request_count if bounded_video else max(1, min(3, int(scene.duration / 0.75)))
        selected = raw_prompts[:max_for_duration] or [_single_visible_moment(scene.narration)]
        shot_ms_total = round(scene.duration * 1000)
        base_ms, remainder = divmod(shot_ms_total, len(selected))
        for local_index, raw_visual in enumerate(selected, start=1):
            if (
                not scene.visuals_locked
                and scene_visual_semantic_score(scene.narration, raw_visual) < 0.12
            ):
                raw_visual = _single_visible_moment(scene.narration)
            shot_duration = (base_ms + (1 if local_index <= remainder else 0)) / 1000.0
            prompt = _compose_visual_prompt(
                raw_visual,
                scene.narration,
                storyboard.art_bible,
                storyboard.character_bible,
                storyboard.location_bible,
                visual_locked=scene.visuals_locked,
                animation_direction=scene.animation_direction,
                continuity_anchor=scene.continuity_anchor,
                director_bible=storyboard.director_bible,
                property_bible=storyboard.property_bible,
                director_direction=scene.director_direction,
                property_direction=scene.property_direction,
            )
            if "No recurring character is defined" not in storyboard.character_bible:
                prompt = _clean_text(
                    f"CHARACTER REFERENCE LOCK {reference_id}: every recurring identity must match the approved "
                    f"reference design exactly. {prompt}",
                    6500,
                )
            framing_seed = (
                f"{storyboard.title}|{scene.index}|{local_index}|{raw_visual}|{scene.narration}"
            )
            framing, subject_placement, camera_angle = _plan_shot_framing(
                f"{raw_visual} {scene.narration}",
                framing_seed,
                previous_framing,
                previous_placement,
            )
            shots.append(
                AnimateShot(
                    index=len(shots) + 1,
                    scene_index=scene.index,
                    shot_index=local_index,
                    shot_count=len(selected),
                    title=scene.title,
                    narration=scene.narration,
                    visual_prompt=prompt,
                    on_screen_text=scene.on_screen_text if local_index == 1 else "",
                    camera_motion=_alternate_camera_motion(
                        _narrative_camera_plan(
                            f"{raw_visual} {scene.narration}",
                            scene.camera_motion,
                        )[0],
                        local_index,
                    ),
                    color_mood=scene.color_mood,
                    framing=framing,
                    subject_placement=subject_placement,
                    camera_angle=camera_angle,
                    animation_direction=scene.animation_direction,
                    director_direction=scene.director_direction,
                    property_direction=scene.property_direction,
                    transition=(scene.transition if local_index == 1 else "match_action"),
                    continuity_anchor=scene.continuity_anchor,
                    visuals_locked=scene.visuals_locked,
                    duration=shot_duration,
                    keyframe_file=scene.keyframe_file,
                )
            )
            previous_framing = framing
            previous_placement = subject_placement
    transition = _transition_seconds()
    if transition > 0:
        for shot in shots[:-1]:
            shot.duration += transition
    if horror_cinema.active():
        cursor=0.;previous_frame=0
        for index,shot in enumerate(shots):
            handle=transition if index<len(shots)-1 else 0
            cursor+=shot.duration-handle
            end=round(cursor*30)
            shot.duration=(end-previous_frame)/30+handle
            previous_frame=end
    return shots


def _ffmpeg_path() -> str:
    return os.environ.get("FFMPEG_BINARY", "").strip() or shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def _run(command: list[str], cwd: Path | None = None) -> None:
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-1800:]
        raise RuntimeError(f"FFmpeg Long Animate gagal: {detail}")


def _media_duration(path: Path) -> float:
    result = subprocess.run(
        [_ffmpeg_path(), "-hide_banner", "-i", str(path.resolve())],
        text=True,
        capture_output=True,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr or "")
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _supports_filter(name: str) -> bool:
    result = subprocess.run(
        [_ffmpeg_path(), "-hide_banner", "-filters"],
        text=True,
        capture_output=True,
    )
    return result.returncode == 0 and re.search(
        rf"(?m)^\s*[TSC.]+\s+{re.escape(name)}\s",
        f"{result.stdout}\n{result.stderr}",
    ) is not None


def _image_endpoint() -> tuple[str, str, str]:
    base = os.environ.get("LONG_ANIMATE_IMAGE_BASE_URL", "").strip()
    model = os.environ.get("LONG_ANIMATE_IMAGE_MODEL", "gemini-3.1-flash-image").strip()
    key = os.environ.get("LONG_ANIMATE_IMAGE_API_KEY", "").strip()
    host = (urlparse(base).hostname or "").casefold()
    if not key:
        key = (
            os.environ.get("GEMINI_API_KEY", "").strip()
            if host == "generativelanguage.googleapis.com"
            else ""
        )
    if base.casefold() in {
        "local",
        "builtin",
        "builtin://story-art",
        "fendy://story-art",
    }:
        # An explicit local provider must never be treated as a remote URL.
        # Returning an empty base selects the deterministic Story Art renderer.
        base = ""
    return base, model, key


def _remote_provider_label(base: str, model: str) -> str:
    if _is_sd_cpp_endpoint(base, model):
        return "local_z_image_turbo"
    host = (urlparse(base).hostname or "").casefold()
    if host == "generativelanguage.googleapis.com" and model.casefold().startswith("gemini-"):
        return "google_gemini_image_api"
    return "remote_image_api"


def _is_gemini_image_endpoint(base: str) -> bool:
    return (urlparse(base).hostname or "").casefold() == "generativelanguage.googleapis.com"


def _is_sd_cpp_endpoint(base: str, model: str = "") -> bool:
    provider = os.environ.get("LONG_ANIMATE_IMAGE_PROVIDER", "").strip().casefold()
    host = (urlparse(base).hostname or "").casefold()
    if provider in {"stable-diffusion-cpp", "stable_diffusion_cpp", "sdcpp"} and host in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        return True
    return host in {"127.0.0.1", "localhost", "::1"} and (
        "z-image" in model.casefold() or "sd-cpp" in model.casefold()
    )


def require_real_image_provider() -> None:
    """Fail before TTS/rendering when only procedural placeholder art is available."""
    if horror_cinema.active():
        from facebook_film import require_provider
        require_provider()
        return
    base, model, key = _image_endpoint()
    if not base:
        if _env_bool("LONG_ANIMATE_ALLOW_PROCEDURAL_IMAGES", False):
            return
        raise LongAnimateImageError(
            "Provider gambar realistis belum masuk ke container. Periksa LONG_ANIMATE_IMAGE_BASE_URL; "
            "fallback kotak dinonaktifkan."
        )
    if _is_gemini_image_endpoint(base) and not key:
        raise LongAnimateImageError(
            "GEMINI_API_KEY/LONG_ANIMATE_IMAGE_API_KEY belum diisi untuk generator gambar Gemini."
        )
    if not _is_sd_cpp_endpoint(base, model):
        return

    models_url = f"{base.rstrip('/')}/models"
    try:
        ready_timeout = max(
            0.0,
            min(
                600.0,
                float(os.environ.get("LONG_ANIMATE_IMAGE_READY_TIMEOUT_SECONDS", "120")),
            ),
        )
    except ValueError:
        ready_timeout = 120.0
    deadline = time.monotonic() + ready_timeout
    last_error: Exception | None = None
    while True:
        try:
            with urllib.request.urlopen(models_url, timeout=8) as response:
                payload = response.read()
            if not payload:
                raise RuntimeError("respons /models kosong")
            return
        except Exception as exc:
            last_error = exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(3.0, remaining))

    assert last_error is not None
    detail, _status = _image_error_detail(last_error)
    raise LongAnimateImageError(
        "Generator gambar realistis lokal belum siap di "
        f"{models_url} setelah menunggu {ready_timeout:g} detik. "
        f"Jalankan scripts/start-local-image-model.sh. Detail: {detail}"
    ) from last_error


def _release_ollama_gpu_models() -> None:
    """Free shared VRAM after storyboard generation before Z-Image starts."""
    if not _env_bool("LONG_ANIMATE_RELEASE_OLLAMA_BEFORE_IMAGE", True):
        return
    root = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3]
    host = (urlparse(root).hostname or "").casefold()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        return
    try:
        with urllib.request.urlopen(f"{root}/api/ps", timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = payload.get("models") if isinstance(payload, dict) else None
        for item in models if isinstance(models, list) else []:
            name = _clean_text(item.get("name") if isinstance(item, dict) else "", 160)
            if not name:
                continue
            body = json.dumps({"model": name, "keep_alive": 0}).encode("utf-8")
            request = urllib.request.Request(
                f"{root}/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
        # Ollama acknowledges keep_alive=0 before CUDA/Vulkan memory has always
        # disappeared. Do not race the image server: wait until /api/ps is empty.
        deadline = time.monotonic() + 30.0
        while models and time.monotonic() < deadline:
            time.sleep(0.5)
            with urllib.request.urlopen(f"{root}/api/ps", timeout=5) as response:
                current = json.loads(response.read().decode("utf-8"))
            models = current.get("models") if isinstance(current, dict) else None
    except Exception:
        # The image request still runs; strict mode will surface a real provider
        # error if VRAM remains insufficient.
        return


def _gemini_interactions_endpoint(base: str) -> str:
    endpoint = base.rstrip("/")
    if endpoint.endswith("/openai"):
        endpoint = endpoint[: -len("/openai")]
    if not endpoint.endswith("/interactions"):
        endpoint += "/interactions"
    return endpoint


def _image_bytes_from_result(result: object, gemini: bool) -> bytes:
    if not isinstance(result, dict):
        raise ValueError("API tidak mengembalikan objek JSON")
    if gemini:
        output_image = result.get("output_image")
        if isinstance(output_image, dict) and isinstance(output_image.get("data"), str):
            return base64.b64decode(output_image["data"], validate=True)
        steps = result.get("steps")
        if isinstance(steps, list):
            for step in reversed(steps):
                if not isinstance(step, dict) or step.get("type") != "model_output":
                    continue
                content = step.get("content")
                if not isinstance(content, list):
                    continue
                for block in reversed(content):
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "image"
                        and isinstance(block.get("data"), str)
                    ):
                        return base64.b64decode(block["data"], validate=True)
        raise ValueError("Gemini tidak mengembalikan image data pada model_output")
    data = result.get("data")
    first = data[0] if isinstance(data, list) and data else None
    if not isinstance(first, dict):
        raise ValueError("API tidak mengembalikan data gambar")
    if isinstance(first.get("b64_json"), str):
        return base64.b64decode(first["b64_json"], validate=True)
    if isinstance(first.get("url"), str):
        with urllib.request.urlopen(first["url"], timeout=90) as response:
            return response.read()
    raise ValueError("API tidak mengembalikan b64_json atau URL gambar")


def _image_error_detail(exc: BaseException) -> tuple[str, int | None]:
    if isinstance(exc, urllib.error.HTTPError):
        request_id = exc.headers.get("x-request-id", "") if exc.headers else ""
        try:
            raw = exc.read().decode("utf-8", errors="replace")[:2000]
            parsed = json.loads(raw)
            error = parsed.get("error") if isinstance(parsed, dict) else None
            message = error.get("message") if isinstance(error, dict) else raw
        except Exception:
            message = str(exc)
        suffix = f" (request_id={request_id})" if request_id else ""
        return f"HTTP {exc.code}: {_clean_text(message, 700)}{suffix}", exc.code
    return _clean_text(exc, 700) or exc.__class__.__name__, None


def _image_connection_error(exc: BaseException) -> bool:
    """Return True when a local/remote image service disappeared mid-request."""
    if isinstance(exc, (ConnectionError, RemoteDisconnected, urllib.error.URLError)):
        return True
    detail = str(exc).casefold()
    return any(
        marker in detail
        for marker in (
            "connection refused",
            "connection reset",
            "remote end closed connection",
            "remote disconnected",
            "no route to host",
            "network is unreachable",
        )
    )


def _compiled_visible_moment(prompt: str) -> str:
    """Return only the positive shot action from a compiled visual prompt."""
    match = re.search(
        r"(?is)\bVisible moment:\s*(.*?)\s*(?=Narrative grounding:|STRICT STORY GROUNDING:|$)",
        prompt,
    )
    return _clean_text(match.group(1), 500) if match else ""


def _compiled_human_limit(prompt: str) -> int | None:
    """Return the human-count contract already resolved for a compiled shot.

    The compiler can use trusted narration and character metadata that are no
    longer present in the shortened visible-moment string. Re-inferring the
    count from that shortened string made QA contradict its own prompt (for
    example, ``VISIBLE HUMAN LIMIT: 1`` was later treated as zero people when
    a character name appeared mid-sentence).
    """
    match = re.search(r"(?i)\bVISIBLE HUMAN LIMIT:\s*([0-9]+)\b", prompt)
    if not match:
        return 0 if "VISIBLE OBJECT SCOPE:" in prompt or "VISIBLE LIVING SUBJECT SCOPE:" in prompt else None
    return max(0, min(20, int(match.group(1))))


def _matching_narration_context(narration: str, visible_moment: str) -> str:
    """Pick nearby source sentences that establish the action without prompt pollution."""
    sentences = [
        re.sub(r"\s+", " ", item).strip()
        for item in re.split(r"(?<=[.!?])\s+", narration)
        if item.strip()
    ]
    if not sentences:
        return ""
    visible_tokens = _semantic_tokens(visible_moment)
    scored: list[tuple[int, int]] = []
    for index, sentence in enumerate(sentences):
        overlap = len(visible_tokens & _semantic_tokens(sentence))
        scored.append((overlap, index))
    _overlap, best_index = max(scored, key=lambda item: (item[0], -item[1]))
    best_sentence = sentences[best_index]
    clauses = [
        item.strip(" ,;:-")
        for item in re.split(r"\s*[,;]\s*|\s+(?:lalu|kemudian|setelah itu)\s+", best_sentence, flags=re.I)
        if item.strip(" ,;:-")
    ]
    best_clause = max(
        clauses or [best_sentence],
        key=lambda item: len(visible_tokens & _semantic_tokens(item)),
    )
    chosen: list[str] = []
    # Identity facts help continuity without importing unrelated actions or a
    # later crowd. Prefer a sentence naming the visible subject and age/type.
    proper_names = {
        token.casefold()
        for token in re.findall(r"\b[A-Z][a-zÀ-ÿ]{2,}\b", visible_moment)
    }
    identity_candidates: list[tuple[int, str]] = []
    for sentence in sentences:
        lowered = sentence.casefold()
        if re.search(r"\b(?:berusia|seorang anak|anak laki-laki|anak perempuan)\b", lowered) and (
            not proper_names or any(name in lowered for name in proper_names)
        ):
            identity_score = 4 * int("berusia" in lowered)
            identity_score += 2 * sum(name in lowered for name in proper_names)
            identity_score += 3 * int(any(lowered.startswith(name) for name in proper_names))
            identity_score -= 2 * int(_has_any(lowered, ("sekolah", "lapangan", "upacara")))
            identity_candidates.append((identity_score, sentence))
    if identity_candidates:
        identity = max(identity_candidates, key=lambda item: item[0])[1]
        age_fact = re.match(r"(?is)^(.*?\bberusia\s+[\w-]+\s+tahun)\b", identity)
        chosen.append(age_fact.group(1) if age_fact else identity.split(",", 1)[0])
    chosen.append(best_clause)
    return _clean_text(". ".join(item.rstrip(" .;:") for item in chosen), 520)


def _action_object_after(text: str, verbs: str) -> str:
    match = re.search(
        rf"(?is)\b(?:{verbs})\b\s+(?:semangkuk|seporsi|sebuah|sepotong|satu\s+porsi)?\s*"
        r"([^,.;]{2,80})",
        text,
    )
    if not match:
        return ""
    value = re.split(
        r"(?i)\s+(?:di|ke|dari|sambil|ketika|dengan|yang|pada)\s+",
        match.group(1),
        maxsplit=1,
    )[0]
    return _clean_text(value, 80).strip(" ,;:-")


def _physical_action_contract(visible: str, context: str = "") -> str:
    """Translate common verbs into positive, physically renderable body geometry."""
    text = f"{visible} {context}"
    lowered = text.casefold()
    setting_match = re.search(
        r"\b(warung\s+bakso|warung\s+makan|restoran|kantin|dapur|ruang\s+makan|"
        r"meja\s+makan|kamar\s+tidur|kamar|ruang\s+kelas|kelas|lapangan\s+sekolah)\b",
        text,
        flags=re.IGNORECASE,
    )
    setting = setting_match.group(1) if setting_match else "the named setting"

    if _has_any(visible, ("sarapan", "breakfast")) and _has_any(
        visible, ("membeli", "pulang", "bought", "returning"),
    ):
        return (
            "PHYSICAL ACTION LAYOUT: the buyer walks along the stated market street carrying a visible "
            "takeaway breakfast food packet in one naturally lowered hand. Show the buyer, the food packet, "
            "the pavement, and the direction of the buyer's gaze in the same medium-wide frame. "
            "The food has already been purchased. The other hand remains free for the next stated action."
        )
    if _has_any(visible, ("menyeberang", "crossing the road", "cross the street")):
        return (
            "PHYSICAL ACTION LAYOUT: the named walkers move from one curb toward the opposite pavement "
            "on the same market road. Show their grounded feet, direction of travel, road surface, and "
            "traffic yielding behind them in one medium-wide view. Any stated helper supports the elderly "
            "person at the arm; carried bags hang from the helper's free hand and a stated cane touches the ground."
        )

    if _has_any(lowered, ("gerobak bakso", "penjual bakso", "jualan bakso")):
        cart_color = "dark-blue " if _has_any(lowered, ("biru tua", "dark blue")) else ""
        seller_action = (
            "One hand holds a metal spoon visibly touching a ceramic bowl to make the vendor's calling sound"
            if _has_any(lowered, ("memukul mangkuk", "mangkuk dengan sendok", "teng"))
            else "The seller's hands naturally serve one prepared bowl"
        )
        return _clean_text(
            f"STORY-IDENTITY ENVIRONMENT: show an Indonesian mobile bakso seller working at one complete "
            f"{cart_color}bakso pushcart. The seller is visible from at least the knees up behind or beside the cart. "
            "The cart body, handle or wheel, glass food display, steaming stockpot, bowl stack, ladle, and one "
            "prepared bowl of bakso with several round meatballs in broth are all clearly readable in the same frame. "
            f"{seller_action}. Preserve enough surrounding kampung street context to read immediately as a working "
            "mobile bakso business.",
            900,
        )

    if re.search(r"\b(?:makan|memakan|menyantap|melahap|menyuap)\b", lowered):
        food = _action_object_after(
            visible,
            r"makan|memakan|menyantap|melahap|menyuap",
        ) or _action_object_after(
            context,
            r"makan|memakan|menyantap|melahap|menyuap",
        ) or "the named food"
        if _has_any(food, ("bakso", "soto", "sup", "bubur", "mi", "mie", "kuah")):
            utensil = (
                f"A bowl of {food} is fully visible on the table, including broth and several round meatballs when "
                f"the named food is bakso. One hand grips a spoon carrying {food} just in front of a naturally open mouth"
            )
        else:
            utensil = (
                f"A serving of {food} is fully visible on the table. One hand brings a natural bite of {food} "
                "just in front of a naturally open mouth"
            )
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject is seated at a table in {setting}. {utensil}; the other hand "
            "rests beside the bowl or plate on the tabletop. Eyes and head face the food. Shoulders and elbows "
            "stay relaxed close to the torso and table. The food, eating utensil, mouth, hands, and table are all "
            "clearly readable in the same frame.",
            700,
        )
    if re.search(r"\b(?:minum|meminum|menyeruput)\b", lowered):
        drink = (
            _action_object_after(visible, r"minum|meminum|menyeruput")
            or _action_object_after(context, r"minum|meminum|menyeruput")
            or "the named drink"
        )
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject is seated or standing naturally in {setting}. One hand holds "
            f"a clearly visible glass or cup of {drink} at the lips; the other hand stays close to the table or torso. "
            "The face turns toward the cup and the elbows remain low in a natural drinking posture.",
            700,
        )
    if _has_any(lowered, ("memasang dasi", "mengikat dasi", "merapikan dasi")):
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject stands in {setting} facing a mirror or dressing area. Both hands "
            "are at the shirt collar, visibly gripping and adjusting the necktie knot. Elbows stay close to the torso; "
            "the collar, tie, fingers, and unfinished knot are clearly visible in a medium shot.",
            700,
        )
    if re.search(r"\b(?:membaca|membuka buku|mengaji)\b", lowered):
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject sits naturally in {setting} with the named book open and fully "
            "visible. Both hands touch the lower page edges and the eyes look down at the page; elbows remain close "
            "to the body and supporting surface.",
            700,
        )
    if re.search(r"\b(?:menulis|mencatat|menggambar)\b", lowered):
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject sits at a work surface in {setting}. The writing hand holds a pen "
            "or pencil against visible paper while the other hand steadies the page. Eyes follow the pen tip and both "
            "forearms remain supported near the tabletop.",
            700,
        )
    if re.search(r"\b(?:memasak|menggoreng|merebus|mengaduk)\b", lowered):
        return _clean_text(
            f"PHYSICAL ACTION LAYOUT: the subject works at the stove or counter in {setting}. One hand controls the "
            "named cooking utensil at the food vessel while the other stabilizes the vessel or rests near the work "
            "surface. The food, utensil, cookware, hands, and stove are all clearly visible.",
            700,
        )
    return ""


def _visible_people_count(visible: str, context: str = "") -> int:
    """Infer people from the exact shot, never from unrelated scene sentences."""
    if re.search(r"(?i)\b(?:no\s+(?:people|persons?|humans?)|without\s+(?:people|persons?|humans?)|tanpa\s+(?:orang|manusia))\b", visible):
        return 0
    # A helping encounter needs both participants. Do not collapse the named
    # helper and the elderly person into the old default of one isolated face.
    named_people = [name for pair in re.findall(
        r"\b(?:bernama|named)\s+([A-Z][a-zÀ-ÿ]{2,})|\b([A-Z][a-zÀ-ÿ]{2,})\s+(?:is|was|adalah|berusia)\b",
        context,
    ) for name in pair if name]
    has_named_actor = any(re.search(rf"(?i)\b{re.escape(name)}\b", visible) for name in named_people)
    helper_encounter = _has_any(visible, ("menghampiri", "menggandeng", "menolong", "membantu", "melihat nenek"))
    has_elderly_person = _has_any(visible, ("nenek", "kakek", "elderly woman", "elderly man"))
    if (_explicit_people_count(visible) or 0) < 2 and helper_encounter and has_elderly_person and (
        has_named_actor or _has_any(visible, ("pemuda", "young man", "lelaki", "pria"))
    ):
        return 2
    if _has_any(visible, ("keduanya", "kedua orang", "both people")):
        return 2
    if _has_any(visible, ("mereka", "they")) and _has_any(visible, ("menyeberang", "crossing")) and named_people and _has_any(context, ("nenek", "kakek")):
        return 2
    count = _expected_people_limit(visible)
    if count or _requests_group_scene(visible):
        return count
    if _physical_action_contract(visible):
        return 1
    # Named identities can occur mid-sentence ("medium view of Laras...").
    # Only names explicitly connected to an identity are eligible, so a camera
    # word such as "Wide" cannot become a person through capitalization alone.
    names = re.findall(
        r"\b(?:bernama|named)\s+([A-Z][a-zÀ-ÿ]{2,})|"
        r"\b([A-Z][a-zÀ-ÿ]{2,})\s+(?:is|was|adalah|berusia)\b",
        context,
    )
    if any(re.search(rf"(?i)(?<!\w){re.escape(name)}(?!\w)", visible)
           for pair in names for name in pair if name):
        return 1
    if re.match(r"(?i)^\s*(?:punya|miliknya)\b", visible) and _has_any(context, _PEOPLE_IDENTITY_TERMS):
        return 1
    first_word = re.match(r"^([A-Z][a-zÀ-ÿ]{2,})\b", visible)
    if (
        first_word
        and _has_any(context, _PEOPLE_IDENTITY_TERMS)
        and re.search(rf"(?<!\w){re.escape(first_word.group(1))}(?!\w)", context, re.IGNORECASE)
    ):
        return 1
    return 0


def _focused_image_generation_prompt(scene: AnimateScene | AnimateShot) -> str:
    """Build a short positive-only prompt for image models.

    The full editorial contract contains many sentences such as "no raised
    hands" and the entire scene narration. Local diffusion models can treat
    those words as positive concepts or let a later school/crowd beat override
    the first action. Generation therefore receives only the exact visible
    moment plus its closest source context. Prohibitions stay in the provider's
    negative prompt.
    """
    visible = _compiled_visible_moment(scene.visual_prompt) or _single_visible_moment(
        scene.visual_prompt
    )
    visible = visible.rstrip(" .;:")
    context = _matching_narration_context(scene.narration, visible)
    action_contract = _physical_action_contract(visible, context)
    style_match = re.search(
        r"(?is)IMMUTABLE GLOBAL VISUAL STYLE:\s*(.*?)\s*(?=Keep the same medium|NARRATIVE CAMERA PLAN:)",
        scene.visual_prompt,
    )
    style = (
        _clean_text(style_match.group(1), 260).rstrip(" .;:")
        if style_match
        else "cinematic realistic"
    )
    use_case = (
        "stylized-concept"
        if _has_any(style, ("illustration", "3d", "animation", "clay", "paper-cut", "storybook"))
        else "photorealistic-natural"
    )
    # The exact visible moment owns the subject count. A broad narration can
    # mention workers or a later crowd without authorizing tiny background
    # people in an architecture-only shot.
    compiled_human_limit = _compiled_human_limit(scene.visual_prompt)
    count = (
        compiled_human_limit
        if compiled_human_limit is not None
        else _visible_people_count(visible, context)
    )
    has_people = count > 0 or _requests_group_scene(visible)
    identity_match = re.search(
        r"(?is)Continuity bible:\s*(.*?)\s*(?=Location bible:|DIRECTOR BIBLE:|IMMUTABLE GLOBAL VISUAL STYLE:)",
        scene.visual_prompt,
    )
    identity = ""
    if identity_match and (has_people or _has_any(visible, _NONHUMAN_CHARACTER_TERMS)):
        identity = identity_match.group(1).split("Script character facts:")[-1]
        # Keep negative constraints out of diffusion's positive identity text.
        identity = re.split(r"(?i)\b(?:No other|Never |Do not )", identity)[0]
        identity = _clean_text(identity, 620).strip(" .")
    location_match = re.search(
        r"(?is)Location bible:\s*(.*?)\s*(?=DIRECTOR BIBLE:|PROPERTY BIBLE:|IMMUTABLE GLOBAL VISUAL STYLE:)",
        scene.visual_prompt,
    )
    location = ""
    if location_match:
        location = location_match.group(1).split("Script location facts:")[-1]
        location = re.split(r"(?i)\b(?:All scenes|Semua adegan)\b", location)[0]
        location = _clean_text(location, 360).strip(" .")
    director_match = re.search(
        r"(?is)DIRECTOR BIBLE:\s*(.*?)\s*(?=PROPERTY BIBLE:|IMMUTABLE GLOBAL VISUAL STYLE:)",
        scene.visual_prompt,
    )
    camera_continuity = ""
    if director_match:
        source_direction = director_match.group(1).split("Script direction:")[-1]
        raw_identity = identity_match.group(1) if identity_match else ""
        camera_sentences = [part for part in re.split(r"(?<=[.!?])\s+", source_direction)
                            if not re.search(r"(?i)\b(?:narrator|narator)\b", part)
                            and (has_people or (
                                not _visible_people_count(part, raw_identity)
                                and not re.search(
                                    r"\b[A-Z][a-zÀ-ÿ]{2,}\s+(?:travels?|walks?|moves?|looks?|carries?|"
                                    r"stands?|sits?|stays?|remains?|enters?|exits?|appears?|crosses|"
                                    r"berjalan|bergerak|berada|berdiri)\b", part,
                                )
                            ))]
        camera_continuity = _clean_text(" ".join(camera_sentences), 360).strip(" .")
    if not has_people:
        # The exact visible object already supplies its action. Narration may
        # discuss its owner; passing that owner to diffusion can paint them.
        context = ""
    subject_count = (
        f"Visible subject count: exactly {count} person. "
        if 0 < count < 5 and not _requests_group_scene(visible)
        else ""
    )
    qa_reasons = set(getattr(scene, "qa_reasons", []))
    qa_repair_direction = ""
    if "too_many_visible_faces" in qa_reasons:
        requested_count = count if count > 0 else 1
        qa_repair_direction += (
            f"QA repair requirement: isolate exactly {requested_count} visible person, appearing once, against a clean "
            "environmental background with no secondary portraits, reflected faces, or distant bystanders. "
        )
    if "unrequested_human_face" in qa_reasons:
        qa_repair_direction += (
            "QA repair requirement: make the requested non-human subject fill the composition and keep the environment purely object-based. "
        )
    if qa_reasons & {"missing_clear_face", "face_too_small", "soft_face_detail"}:
        qa_repair_direction += (
            "QA repair requirement: make the principal person's complete unobstructed face prominent, tack-sharp, naturally lit, and clearly readable. "
        )
    if "character_reference_drift" in qa_reasons:
        qa_repair_direction += (
            "QA repair requirement: match the approved recurring character identity, facial structure, hair, clothing, and proportions exactly. "
        )
    if "story_environment_cropped" in qa_reasons:
        qa_repair_direction += (
            "QA repair requirement: pull the camera back to a medium-wide establishing view. Keep the complete "
            "story-defining cart, stall, shop, or market and its working objects fully visible around the person. "
        )
    planned_framing = getattr(scene, "framing", "medium")
    planned_placement = getattr(scene, "subject_placement", "center")
    planned_angle = getattr(scene, "camera_angle", "eye_level")
    framing_direction = _FRAMING_PROMPTS.get(planned_framing, _FRAMING_PROMPTS["medium"])
    placement_direction = _FRAMING_PLACEMENT_PROMPTS.get(
        planned_placement,
        _FRAMING_PLACEMENT_PROMPTS["center"],
    )
    angle_direction = _CAMERA_ANGLE_PROMPTS.get(
        planned_angle,
        _CAMERA_ANGLE_PROMPTS["eye_level"],
    )
    environment_is_story_subject = _requires_story_environment(f"{visible} {context}")
    composition_rule = (
        f"Use this planned coverage exactly: {framing_direction}. {placement_direction}. Use a {angle_direction}. "
        "The complete story-defining environment and its large anchor object must occupy at least half of the frame; "
        "keep the principal person at a medium-wide scale so the location, tools, food, and physical action remain readable. "
        "Keep the face clear without turning this into a portrait or talking-head composition. "
        "Use crisp edge definition, realistic skin texture, strong local contrast, controlled depth of field, natural "
        "lighting, and only the people and objects required by this immediate moment."
        if has_people and environment_is_story_subject
        else f"Use this planned coverage exactly: {framing_direction}. {placement_direction}. Use a {angle_direction}. "
        "Keep one principal person large and unobstructed enough for "
        "a clearly readable face, eyes, nose, mouth, hair strands, clothing seams, and natural limb connections. "
        "Use crisp edge definition, realistic skin texture, strong local contrast, controlled depth of field, natural "
        "lighting, and only the people and objects required by this immediate moment."
        if has_people
        else f"Use this planned coverage exactly: {framing_direction}. {placement_direction}. Use a {angle_direction}. "
        "Preserve accurate architecture or machinery geometry, correct "
        "scale, coherent materials, crisp edge definition, fine surface texture, strong local contrast, controlled "
        "depth of field, natural lighting, and only the objects required by this immediate moment."
    )
    director_direction = _clean_text(
        getattr(scene, "director_direction", ""),
        420,
    ).rstrip(" .;:")
    property_direction = _clean_text(
        getattr(scene, "property_direction", ""),
        560,
    ).rstrip(" .;:")
    production_contract = (
        (f"Director blocking and lighting contract: {director_direction}. " if director_direction else "")
        + (
            f"Required property and set-dressing contract: {property_direction}. Every named working prop must be "
            "visible at readable scale, correctly placed for the action, and consistent in material and condition. "
            if property_direction
            else ""
        )
    )
    photographic_capture = (
        "Capture: premium live-action documentary frame, natural perspective, motivated practical light, tactile "
        "imperfect materials, gentle highlight roll-off, and restrained film grain; no glossy CGI or plastic skin. "
        if use_case == "photorealistic-natural"
        else "Capture language: preserve the requested authored medium while using cinematic depth, motivated light, tactile surfaces, and restrained color. "
    )
    return _clean_text(
        f"A single cinematic frame depicting {visible}. "
        + (f"{action_contract} " if action_contract else "")
        + f"SHOT-SPECIFIC CONTRACT — Visible moment: {visible}. "
        + (f"Recurring character identity: {identity}. " if identity else "")
        + f"Immutable style/medium: {style}. "
        + (f"Camera continuity: {camera_continuity}. " if camera_continuity else "")
        + f"Composition/framing: {framing_direction}. "
        + (f"Recurring place geometry: {location}. " if location else "")
        + (f"Setting, condition, and immediate context: {context}. " if context else "")
        + f"Atmosphere, lighting, weather, time, and color mood: {scene.color_mood}. "
        + production_contract
        + photographic_capture
        + "The exact action, setting, conditions, and atmosphere above must be unmistakable. "
        + "Do not import an action, location, weather, time, character, prop, or mood from another shot. "
        + f"{subject_count}{qa_repair_direction}"
        + f"Composition/framing: {composition_rule}",
        3200,
    )


def _multipart_image_edit_body(
    fields: dict[str, object], reference_image: Path
) -> tuple[bytes, str]:
    """Encode a stable-diffusion.cpp OpenAI-compatible edit request."""
    boundary = f"clipforge-{hashlib.sha256(os.urandom(24)).hexdigest()[:24]}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend(
            (
                f"--{boundary}\r\n".encode("ascii"),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            )
        )
    suffix = reference_image.suffix.casefold()
    mime = (
        "image/jpeg"
        if suffix in {".jpg", ".jpeg"}
        else "image/webp"
        if suffix == ".webp"
        else "image/png"
    )
    filename = reference_image.name.replace('"', "") or "character-reference.png"
    chunks.extend(
        (
            f"--{boundary}\r\n".encode("ascii"),
            f'Content-Disposition: form-data; name="image[]"; filename="{filename}"\r\n'.encode("utf-8"),
            f"Content-Type: {mime}\r\n\r\n".encode("ascii"),
            reference_image.read_bytes(),
            b"\r\n",
            f"--{boundary}--\r\n".encode("ascii"),
        )
    )
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _remote_scene_image(
    scene: AnimateScene | AnimateShot,
    path: Path,
    reference_image: Path | None = None,
) -> bool:
    base, model, key = _image_endpoint()
    if not base:
        return False
    strict = _env_bool("LONG_ANIMATE_IMAGE_STRICT", False)
    host = (urlparse(base).hostname or "").casefold()
    is_gemini = _is_gemini_image_endpoint(base)
    is_sd_cpp = _is_sd_cpp_endpoint(base, model)
    sd_reference_edit = bool(
        is_sd_cpp
        and reference_image
        and reference_image.is_file()
        and _env_bool("LONG_ANIMATE_LOCAL_REFERENCE_IMAGES", False)
    )
    if is_sd_cpp:
        _release_ollama_gpu_models()
    if is_gemini and not key:
        detail = (
            "LONG_ANIMATE_IMAGE_API_KEY belum diisi. Tempel API key Gemini di .env "
            "sebelum menjalankan Long Animate."
        )
        if strict:
            raise LongAnimateImageError(detail)
        return False
    endpoint = _gemini_interactions_endpoint(base) if is_gemini else base.rstrip("/")
    if not is_gemini:
        endpoint = re.sub(r"/images/(?:generations|edits)/?$", "", endpoint)
        endpoint += "/images/edits" if sd_reference_edit else "/images/generations"
    quality = os.environ.get("LONG_ANIMATE_IMAGE_QUALITY", "high").strip().casefold()
    if quality not in {"low", "medium", "high", "auto"}:
        quality = "medium"
    output_format = os.environ.get(
        "LONG_ANIMATE_IMAGE_OUTPUT_FORMAT", "jpeg" if is_gemini else "png"
    ).strip().casefold()
    if output_format not in {"png", "jpeg", "webp"}:
        output_format = "jpeg"
    final_prompt = _focused_image_generation_prompt(scene)
    if is_gemini:
        image_size = os.environ.get("LONG_ANIMATE_IMAGE_SIZE", "2K").strip().upper()
        if image_size not in {"512", "1K", "2K", "4K"}:
            image_size = "2K"
        aspect_ratio = _output_geometry()[0]
        if aspect_ratio not in {"1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"}:
            aspect_ratio = "16:9"
        thinking_level = os.environ.get("LONG_ANIMATE_IMAGE_THINKING_LEVEL", "high").strip().casefold()
        if thinking_level not in {"minimal", "low", "medium", "high"}:
            thinking_level = "high"
        gemini_input: object = final_prompt
        if reference_image and reference_image.is_file():
            reference_mime = "image/jpeg" if reference_image.suffix.casefold() in {".jpg", ".jpeg"} else "image/png"
            gemini_input = [
                {
                    "type": "text",
                    "text": (
                        "Use the supplied image only as the immutable recurring-character and visual-style reference. "
                        "Preserve the same identity, face or defining shape, proportions, clothing/equipment, materials, "
                        "and rendering style, while creating the new action, pose, camera, and setting requested here. "
                        + final_prompt
                    ),
                },
                {
                    "type": "image",
                    "mime_type": reference_mime,
                    "data": base64.b64encode(reference_image.read_bytes()).decode("ascii"),
                },
            ]
        payload_object = {
            "model": model,
            "input": gemini_input,
            "response_format": {
                "type": "image",
                "mime_type": f"image/{output_format}",
                "aspect_ratio": aspect_ratio,
                "image_size": image_size,
            },
            "generation_config": {"thinking_level": thinking_level},
        }
    elif is_sd_cpp:
        # stable-diffusion.cpp exposes an images/generations endpoint, but
        # intentionally supports a smaller field set. The actual Z-Image model
        # is loaded once by sd-server, so no remote model name or API key is sent.
        negative_parts = [
            "collage, montage, storyboard, contact sheet, comic panels, split screen, grid, border, "
            "duplicate subject, repeated subject, text, caption, subtitle, letters, numbers, writing, "
            "watermark, logo, UI, compression artifacts",
            "deformed hands, fused fingers, missing fingers, extra fingers, duplicated fingers, broken joints, malformed grip, "
            "disembodied hands, floating hands, detached hands, bodyless limbs, cropped arms, hands entering from frame edge, anonymous foreground hands",
            "nudity, naked person, nude child, exposed torso or hips, transparent wet clothing, underwear framing, "
            "intimate washing, sensualized child, suggestive pose, voyeuristic angle, body-part close-up",
        ]
        visible_for_negative = _compiled_visible_moment(scene.visual_prompt) or scene.visual_prompt
        focused_context = _matching_narration_context(scene.narration, visible_for_negative)
        compiled_human_limit = _compiled_human_limit(scene.visual_prompt)
        scene_requests_people = (
            compiled_human_limit > 0
            if compiled_human_limit is not None
            else _visible_people_count(visible_for_negative, focused_context) > 0
        )
        if not scene_requests_people:
            negative_parts.append(
                "person, people, human figure, face, portrait, worker, crowd, hand, hands, arm, arms, body part, "
                "foreground limb, reaching limb"
            )
        else:
            negative_parts.append(
                "melted face, smeared face, low-detail face, tiny face, distorted face, asymmetrical eyes, crossed eyes, "
                "duplicated facial features, warped mouth, waxy skin, plastic skin, muddy skin texture"
            )
        if not _requests_group_scene(visible_for_negative):
            negative_parts.append(
                "unrequested crowd, extra background people, partial person, unrelated stock character, unrequested cultural clothing"
            )
        qa_reasons = set(getattr(scene, "qa_reasons", []))
        if "too_many_visible_faces" in qa_reasons:
            negative_parts.append(
                "second person, duplicate person, duplicate face, face in reflection, portrait on wall, face on screen, distant bystander"
            )
        if "unrequested_human_face" in qa_reasons:
            negative_parts.append("human, person, face, portrait, reflection of a person")
        if not _has_any(visible_for_negative, _STOCK_HAND_GESTURE_TERMS):
            negative_parts.append(
                "palms facing camera, wall of hands, raised-hand crowd, cheering hands, hands reaching toward lens, "
                "oversized foreground hands, hands dominating composition"
            )
        if not _has_any(scene.visual_prompt, ("soft focus", "dreamy", "dreamlike", "watercolor", "impressionist")):
            negative_parts.append("blurry, soft focus")
        if not _has_any(scene.visual_prompt, ("motion blur",)):
            negative_parts.append("motion blur")
        if not _has_any(scene.visual_prompt, ("pixel art", "8-bit", "16-bit")):
            negative_parts.append("low resolution, pixelated")
        negative_prompt = ", ".join(negative_parts)
        # Inspect only user/story-grounded copy. The compiled prompt itself
        # contains words such as "mosque" inside prohibition clauses, which
        # must not be mistaken for a requested Islamic visual.
        requested_visual_context = (
            f"{scene.narration} "
            f"{scene.visual_prompt.split('STRICT STORY GROUNDING:', 1)[0]}"
        )
        if _has_any(requested_visual_context, _ISLAMIC_VISUAL_TERMS):
            negative_prompt += (
                ", woman wearing peci, woman wearing kopiah, woman wearing songkok, hijab with hat, double headwear"
            )
        # Generate one step above 720p so the final 1080p canvas needs only a
        # mild upscale. Providers can still fall back to smaller safe sizes.
        configured_size = os.environ.get("LONG_ANIMATE_IMAGE_SIZE", "576x1024")
        size_match = re.fullmatch(r"(\d{3,5})x(\d{3,5})", configured_size)
        if size_match:
            size_width, size_height = map(int, size_match.groups())
            portrait = _output_geometry()[0] == "9:16"
            if (portrait and size_width > size_height) or (not portrait and size_height > size_width):
                configured_size = f"{size_height}x{size_width}"
        sd_text_only_prompt = final_prompt
        if sd_reference_edit:
            # The upload supplies identity/style conditioning only. The prompt
            # still owns the new action, pose, camera and setting.
            final_prompt = (
                "REFERENCE IDENTITY LOCK: use the uploaded image only for the recurring character's face, "
                "body proportions, hair, clothing and defining visual traits. Create a new composition for the "
                "requested action and setting; do not copy the reference pose or background. "
                f"{final_prompt} "
                "<sd_cpp_extra_args>"
                + json.dumps(
                    {
                        "negative_prompt": negative_prompt,
                        "image_preprocess": "target=ref,mode=none",
                        "ref_image_args": "resize_before_vae=false",
                    },
                    separators=(",", ":"),
                )
                + "</sd_cpp_extra_args>"
            )
        payload_object = {
            "prompt": final_prompt,
            "negative_prompt": negative_prompt,
            "size": configured_size,
            "output_format": output_format,
            "output_compression": 100,
            "n": 1,
        }
    else:
        default_api_size = "1024x1536" if _output_geometry()[0] == "9:16" else "1536x1024"
        payload_object = {
            "model": model,
            "prompt": final_prompt,
            "size": os.environ.get("LONG_ANIMATE_IMAGE_SIZE", default_api_size),
            "quality": quality,
            "output_format": output_format,
            "output_compression": 100,
            "background": "opaque",
            "moderation": "auto",
            "n": 1,
        }
    headers = {
        "Accept": "application/json",
        "User-Agent": "FendyClip-LongAnimate/1.0",
    }
    if key and is_gemini:
        headers["x-goog-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"

    retries = max(1, min(4, int(os.environ.get("LONG_ANIMATE_IMAGE_RETRIES", "4"))))

    # Local diffusion can legitimately need many minutes on a small GPU. Honor
    # the configured timeout on every attempt instead of failing early while a
    # valid render is still running.
    max_timeout = 1800.0 if is_sd_cpp else 300.0
    configured_timeout = max(
        30.0,
        min(max_timeout, float(os.environ.get("LONG_ANIMATE_IMAGE_TIMEOUT_SECONDS", "180"))),
    )
    timeout_list = [configured_timeout] * retries

    last_detail = "respons API gambar tidak valid"
    sd_attempt_sizes: list[str] = []
    if is_sd_cpp:
        configured_size = str(payload_object["size"])
        safe_sizes = (
            ["1080x1920", "864x1536", "720x1280", "576x1024", "432x768"]
            if _output_geometry()[0] == "9:16"
            else ["1920x1080", "1536x864", "1280x720", "1024x576", "768x432"]
        )
        if configured_size in safe_sizes:
            sd_attempt_sizes = safe_sizes[safe_sizes.index(configured_size) :]
        else:
            sd_attempt_sizes = [configured_size, *safe_sizes[-2:]]
        sd_attempt_sizes = list(dict.fromkeys(sd_attempt_sizes))

    # IMPROVEMENT: Universal size downgrade (not just SD-cpp)
    provider_attempt_sizes = []
    if not is_sd_cpp:
        base_size = payload_object.get("size", "1024x768")
        provider_attempt_sizes = [base_size, "1280x720", "1024x576", "768x432"]
        provider_attempt_sizes = list(dict.fromkeys(provider_attempt_sizes))

    sd_size_index = 0
    provider_size_index = 0

    for attempt in range(1, retries + 1):
        try:
            timeout = timeout_list[attempt - 1]  # Progressive timeout
            attempt_payload = dict(payload_object)

            # Try downgrade size if provider fails
            if sd_attempt_sizes and sd_size_index < len(sd_attempt_sizes):
                attempt_payload["size"] = sd_attempt_sizes[sd_size_index]
            elif provider_attempt_sizes and provider_size_index < len(provider_attempt_sizes):
                attempt_payload["size"] = provider_attempt_sizes[provider_size_index]

            request_headers = dict(headers)
            if sd_reference_edit and reference_image is not None:
                edit_fields = {
                    "prompt": attempt_payload["prompt"],
                    "n": attempt_payload["n"],
                    "size": attempt_payload["size"],
                    "output_format": attempt_payload["output_format"],
                    "output_compression": attempt_payload["output_compression"],
                }
                payload, content_type = _multipart_image_edit_body(edit_fields, reference_image)
                request_headers["Content-Type"] = content_type
            else:
                payload = json.dumps(attempt_payload).encode("utf-8")
                request_headers["Content-Type"] = "application/json"
            with urllib.request.urlopen(
                urllib.request.Request(endpoint, data=payload, headers=request_headers, method="POST"),
                timeout=timeout,  # PROGRESSIVE TIMEOUT
            ) as response:
                result = json.loads(response.read().decode("utf-8"))

            raw = _image_bytes_from_result(result, is_gemini)
            if len(raw) < 1024:
                raise ValueError("data gambar dari API terlalu kecil")
            path.write_bytes(raw)
            if not _normalize_scene_image(path):
                raise ValueError("gambar dari API tidak dapat dibaca atau dinormalisasi")
            return True

        except urllib.error.HTTPError as e:
            path.unlink(missing_ok=True)
            status = e.code
            last_detail = f"HTTP {status}: {e.reason}"

            if sd_reference_edit and status in {500, 502, 503, 504}:
                # Reference conditioning needs a vision-capable companion
                # encoder and more memory than the common 4 GB local profile.
                # Some sd.cpp builds terminate rather than returning a clean
                # capability error. Retry as text-to-image so the entire story
                # job survives; prompt/QA continuity remains active.
                sd_reference_edit = False
                endpoint = re.sub(r"/images/(?:generations|edits)/?$", "", endpoint)
                endpoint += "/images/generations"
                payload_object["prompt"] = sd_text_only_prompt
                if attempt < retries:
                    time.sleep(min(15.0, 6.0 * attempt))
                    continue

            # IMPROVEMENT: Exponential backoff for rate limiting (429)
            if status == 429:
                backoff_seconds = min(60, 2 ** (attempt - 1))
                _logger.warning(f"Rate limited (429), backoff {backoff_seconds}s before retry")
                time.sleep(backoff_seconds)
                continue

            # Size downgrade untuk provider errors
            if status in {500, 502, 503, 504}:
                if sd_attempt_sizes:
                    if sd_size_index < len(sd_attempt_sizes) - 1:
                        sd_size_index += 1
                    # A 502 from the Python gateway usually means sd-server is
                    # restarting. Keep retrying the safest size instead of
                    # exhausting the resolution list and abandoning the job.
                    retryable = True
                elif provider_attempt_sizes and provider_size_index < len(provider_attempt_sizes) - 1:
                    provider_size_index += 1
                    retryable = True
                else:
                    retryable = False  # No more sizes to try
            else:
                retryable = status in {408, 409}

            if attempt < retries and retryable:
                if is_sd_cpp and status in {502, 503, 504}:
                    time.sleep(min(15.0, 6.0 * attempt))
                continue
            break

        except Exception as exc:
            path.unlink(missing_ok=True)
            last_detail, status = _image_error_detail(exc)
            retryable = status in {408, 409, 429, 500, 502, 503, 504} or status is None
            connection_error = _image_connection_error(exc)
            if sd_reference_edit and connection_error:
                sd_reference_edit = False
                endpoint = re.sub(r"/images/(?:generations|edits)/?$", "", endpoint)
                endpoint += "/images/generations"
                payload_object["prompt"] = sd_text_only_prompt
            # A local sd-server can be restarted by systemd after an OOM. Move
            # to a safer resolution and give the service enough time to bind
            # its port again instead of exhausting all retries immediately.
            if is_sd_cpp and connection_error and sd_size_index < len(sd_attempt_sizes) - 1:
                sd_size_index += 1
            if attempt < retries and retryable:
                retry_delay = (
                    min(15.0, 6.0 * attempt)
                    if connection_error
                    else min(4.0, 1.25 * attempt)
                )
                time.sleep(retry_delay)
                continue
            break

    # IMPROVEMENT: Log timeout detail
    if "timeout" in last_detail.lower():
        _logger.warning(f"Image gen timeout for scene {scene.index} after max retries")

    if strict:
        raise LongAnimateImageError(
            f"Generate gambar AI scene {scene.index} gagal setelah {retries} percobaan: {last_detail}"
        )
    return False


def _normalize_scene_image(path: Path) -> bool:
    try:
        encoded = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    except OSError:
        return False
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR) if encoded.size else None
    if image is None:
        image = cv2.imread(str(path.resolve()))
    if image is None or image.size == 0:
        return False
    height, width = image.shape[:2]
    _aspect, target_width, target_height = _output_geometry()
    target_ratio = target_width / target_height
    source_ratio = width / max(1, height)
    if source_ratio > target_ratio:
        crop_width = max(1, round(height * target_ratio))
        left = max(0, (width - crop_width) // 2)
        image = image[:, left : left + crop_width]
    elif source_ratio < target_ratio:
        crop_height = max(1, round(width / target_ratio))
        top = max(0, (height - crop_height) // 2)
        image = image[top : top + crop_height, :]
    interpolation = cv2.INTER_LANCZOS4 if image.shape[1] < 1920 else cv2.INTER_AREA
    canvas = cv2.resize(image, (target_width, target_height), interpolation=interpolation)
    # Restore edge definition without rejecting a valid, intentionally soft image.
    blurred = cv2.GaussianBlur(canvas, (0, 0), 0.85)
    canvas = cv2.addWeighted(canvas, 1.18, blurred, -0.18, 0)
    try:
        min_sharpness = float(os.environ.get("LONG_ANIMATE_MIN_SHARPNESS", "30"))
    except ValueError:
        min_sharpness = 30.0
    gray = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if sharpness < max(0.0, min(200.0, min_sharpness)):
        # A second restrained pass improves local edges. Low sharpness is not a
        # decode failure and must never abort an otherwise valid Long Animate job.
        soft = cv2.GaussianBlur(canvas, (0, 0), 1.15)
        canvas = cv2.addWeighted(canvas, 1.32, soft, -0.32, 0)
    suffix = path.suffix.casefold()
    write_options = (
        [cv2.IMWRITE_PNG_COMPRESSION, 2]
        if suffix == ".png"
        else [cv2.IMWRITE_JPEG_QUALITY, 98]
    )
    return bool(cv2.imwrite(str(path.resolve()), canvas, write_options))


def _hex_bgr(seed: str, offset: int) -> tuple[int, int, int]:
    digest = hashlib.sha256(f"{seed}:{offset}".encode("utf-8")).digest()
    return tuple(int(40 + value * 0.72) for value in digest[:3])


def _local_scene_image(scene: AnimateScene | AnimateShot, path: Path, art_bible: str) -> None:
    seed = f"{art_bible}|{scene.visual_prompt}|{scene.color_mood}"
    top = np.array(_hex_bgr(seed, 1), dtype=np.float32)
    bottom = np.array(_hex_bgr(seed, 2), dtype=np.float32) * 0.42
    canvas = np.zeros((1080, 1920, 3), dtype=np.uint8)
    for y in range(1080):
        ratio = y / 1079
        canvas[y, :] = (top * (1 - ratio) + bottom * ratio).astype(np.uint8)
    rng = np.random.default_rng(int(hashlib.sha256(seed.encode()).hexdigest()[:16], 16))
    for layer in range(18):
        center = (int(rng.integers(80, 1840)), int(rng.integers(70, 940)))
        radius = int(rng.integers(40, 240))
        color = _hex_bgr(seed, layer + 10)
        overlay = canvas.copy()
        cv2.circle(overlay, center, radius, color, -1, cv2.LINE_AA)
        alpha = 0.035 + (layer % 4) * 0.018
        canvas = cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0)
    lowered = f"{scene.narration} {scene.visual_prompt}".casefold()
    horizon = 790
    if any(token in lowered for token in ("islam", "masjid", "doa", "iman", "hikmah")):
        for x, width, height in ((190, 260, 330), (720, 420, 420), (1390, 280, 350)):
            color = _hex_bgr(seed, x)
            cv2.rectangle(canvas, (x, horizon - height), (x + width, horizon), color, -1)
            cv2.ellipse(canvas, (x + width // 2, horizon - height), (width // 2, 105), 0, 180, 360, color, -1)
        cv2.circle(canvas, (1580, 205), 82, (215, 235, 248), -1, cv2.LINE_AA)
        cv2.circle(canvas, (1615, 178), 82, tuple(int(value) for value in top), -1, cv2.LINE_AA)
    elif any(token in lowered for token in ("kota", "jalan", "kerja", "bisnis", "rumah")):
        x = 0
        while x < 1920:
            width = int(rng.integers(90, 230))
            height = int(rng.integers(170, 520))
            color = _hex_bgr(seed, x + 90)
            cv2.rectangle(canvas, (x, horizon - height), (x + width, horizon), color, -1)
            x += width + int(rng.integers(12, 45))
    else:
        points = np.array(
            [[0, 780], [330, 490], [620, 760], [990, 410], [1320, 720], [1640, 460], [1920, 740], [1920, 1080], [0, 1080]],
            dtype=np.int32,
        )
        cv2.fillPoly(canvas, [points], _hex_bgr(seed, 77))
    # Foreground framing creates depth for the later camera move.
    cv2.ellipse(canvas, (-120, 1060), (650, 310), 0, 180, 360, _hex_bgr(seed, 101), -1)
    cv2.ellipse(canvas, (2050, 1030), (720, 340), 0, 180, 360, _hex_bgr(seed, 102), -1)
    noise = rng.normal(0, 3.2, canvas.shape).astype(np.int16)
    canvas = np.clip(canvas.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    if not cv2.imwrite(str(path.resolve()), canvas, [cv2.IMWRITE_JPEG_QUALITY, 94]):
        raise RuntimeError(f"Gagal membuat visual lokal scene {scene.index}")


def generate_scene_image(
    scene: AnimateScene | AnimateShot,
    path: Path,
    art_bible: str,
    reference_image: Path | None = None,
) -> str:
    primary = _image_endpoint()
    allow_procedural = _env_bool("LONG_ANIMATE_ALLOW_PROCEDURAL_IMAGES", False)
    if not primary[0] and not allow_procedural:
        raise LongAnimateImageError(
            "Provider gambar realistis belum dikonfigurasi. Isi LONG_ANIMATE_IMAGE_BASE_URL "
            "dan jalankan scripts/start-local-image-model.sh; fallback kotak dinonaktifkan."
        )
    if _remote_scene_image(scene, path, reference_image=reference_image):
        return _remote_provider_label(primary[0], primary[1])
    if not allow_procedural:
        raise LongAnimateImageError(
            f"Provider gambar realistis tidak menghasilkan gambar untuk shot {scene.index}; "
            "fallback kotak dinonaktifkan."
        )
    _local_scene_image(scene, path, art_bible)
    return "fendy_local_story_art"


_FACE_DETECTOR: object | None = None


def _face_boxes(image: np.ndarray) -> list[tuple[int, int, int, int]]:
    global _FACE_DETECTOR
    model_path = Path(__file__).resolve().parent / "models" / "face_detection_yunet_2023mar.onnx"
    if not model_path.is_file() or not hasattr(cv2, "FaceDetectorYN_create"):
        return []
    try:
        height, width = image.shape[:2]
        if _FACE_DETECTOR is None:
            _FACE_DETECTOR = cv2.FaceDetectorYN_create(
                str(model_path), "", (width, height), score_threshold=0.82, nms_threshold=0.3, top_k=20
            )
        else:
            _FACE_DETECTOR.setInputSize((width, height))
        _status, detections = _FACE_DETECTOR.detect(image)
    except Exception:
        return []
    if detections is None:
        return []
    return [
        (max(0, int(item[0])), max(0, int(item[1])), max(1, int(item[2])), max(1, int(item[3])))
        for item in detections
    ]


def _visual_signature(image: np.ndarray) -> np.ndarray:
    resized = cv2.resize(image, (256, 144), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    tone = cv2.calcHist([gray], [0], None, [32], [0, 256]).flatten()
    grad_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    magnitude = cv2.magnitude(grad_x, grad_y)
    texture, _edges = np.histogram(np.clip(magnitude, 0, 255), bins=16, range=(0, 256))
    signature = np.concatenate((tone.astype(np.float32), texture.astype(np.float32)))
    norm = float(np.linalg.norm(signature)) or 1.0
    return signature / norm


def inspect_generated_image(
    shot: AnimateShot,
    path: Path,
    style_reference: Path | None = None,
    character_reference: Path | None = None,
) -> tuple[float, list[str]]:
    image = cv2.imread(str(path.resolve()))
    if image is None or image.size == 0:
        return 0.0, ["image_decode_failed"]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    black_ratio = float(np.mean(gray < 8))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    faces = _face_boxes(image)
    # Judge subject count from this shot, not from the whole 30-60 second
    # narration. A later mention of a school assembly previously made a
    # one-child bedroom shot look like a valid crowd scene to QA.
    visible_moment = _compiled_visible_moment(shot.visual_prompt)
    story_people_context = visible_moment or shot.narration
    story_environment_context = _requires_story_environment(
        f"{visible_moment} {_matching_narration_context(shot.narration, visible_moment)}"
    )
    compiled_human_limit = _compiled_human_limit(shot.visual_prompt)
    expected_people = (
        compiled_human_limit
        if compiled_human_limit is not None
        else _visible_people_count(story_people_context, shot.narration)
    )
    explicit_people = _explicit_people_count(story_people_context)
    group_scene = _requests_group_scene(story_people_context)
    reasons: list[str] = []
    score = 1.0
    if black_ratio > 0.55:
        reasons.append("black_or_empty_frame")
        score -= 0.6
    if sharpness < max(8.0, float(os.environ.get("LONG_ANIMATE_QA_MIN_SHARPNESS", "18"))):
        reasons.append("soft_or_blurry_subject")
        score -= 0.25
    if faces and expected_people == 0:
        reasons.append("unrequested_human_face")
        score -= 0.45
    elif explicit_people and not group_scene and len(faces) > explicit_people:
        reasons.append("too_many_visible_faces")
        score -= 0.35
    if expected_people > 0 and not group_scene:
        if not faces:
            reasons.append("missing_clear_face")
            score -= 0.45
        else:
            x, y, w, h = max(faces, key=lambda item: item[2] * item[3])
            face_area_ratio = (w * h) / max(1, image.shape[0] * image.shape[1])
            if story_environment_context:
                max_environment_face_area = max(
                    0.03,
                    min(
                        0.20,
                        float(
                            os.environ.get(
                                "LONG_ANIMATE_QA_MAX_ENVIRONMENT_FACE_AREA",
                                "0.07",
                            )
                        ),
                    ),
                )
                if face_area_ratio > max_environment_face_area:
                    reasons.append("story_environment_cropped")
                    score -= 0.4
            min_face_area = max(
                0.002,
                min(
                    0.08,
                    float(
                        os.environ.get(
                            "LONG_ANIMATE_QA_MIN_FACE_AREA",
                            "0.003" if story_environment_context else "0.008",
                        )
                    ),
                ),
            )
            if face_area_ratio < min_face_area:
                reasons.append("face_too_small")
                score -= 0.35
            face_gray = gray[y : y + h, x : x + w]
            face_sharpness = (
                float(cv2.Laplacian(face_gray, cv2.CV_64F).var()) if face_gray.size else 0.0
            )
            min_face_sharpness = max(
                8.0,
                min(250.0, float(os.environ.get("LONG_ANIMATE_QA_MIN_FACE_SHARPNESS", "32"))),
            )
            if face_sharpness < min_face_sharpness:
                reasons.append("soft_face_detail")
                score -= 0.35
    if style_reference and style_reference.is_file():
        reference = cv2.imread(str(style_reference.resolve()))
        if reference is not None and reference.size:
            similarity = float(
                cv2.compareHist(
                    _visual_signature(reference).astype(np.float32),
                    _visual_signature(image).astype(np.float32),
                    cv2.HISTCMP_CORREL,
                )
            )
            if similarity < float(os.environ.get("LONG_ANIMATE_QA_STYLE_MIN", "0.05")):
                reasons.append("global_style_drift")
                score -= 0.25
    if character_reference and character_reference.is_file() and faces:
        reference = cv2.imread(str(character_reference.resolve()))
        reference_faces = _face_boxes(reference) if reference is not None else []
        if reference is not None and reference_faces:
            rx, ry, rw, rh = max(reference_faces, key=lambda item: item[2] * item[3])
            x, y, w, h = max(faces, key=lambda item: item[2] * item[3])
            ref_crop = reference[ry : ry + rh, rx : rx + rw]
            crop = image[y : y + h, x : x + w]
            if ref_crop.size and crop.size:
                similarity = float(
                    cv2.compareHist(
                        _visual_signature(ref_crop).astype(np.float32),
                        _visual_signature(crop).astype(np.float32),
                        cv2.HISTCMP_CORREL,
                    )
                )
                if similarity < float(os.environ.get("LONG_ANIMATE_QA_CHARACTER_MIN", "-0.05")):
                    reasons.append("character_reference_drift")
                    score -= 0.3
    return max(0.0, min(1.0, score)), reasons


def generate_shot_image_with_qa(
    shot: AnimateShot,
    path: Path,
    art_bible: str,
    *,
    style_reference: Path | None = None,
    character_reference: Path | None = None,
) -> str:
    attempts = max(1, min(4, int(os.environ.get("LONG_ANIMATE_VISION_QA_ATTEMPTS", "1"))))
    original_prompt = shot.visual_prompt
    visible_moment = _compiled_visible_moment(shot.visual_prompt) or _single_visible_moment(
        shot.visual_prompt
    )
    compiled_human_limit = _compiled_human_limit(shot.visual_prompt)
    visible_people = (
        compiled_human_limit
        if compiled_human_limit is not None
        else _visible_people_count(visible_moment, shot.narration)
    )
    uses_recurring_character = visible_people == 1 or _has_any(
        visible_moment, _NONHUMAN_CHARACTER_TERMS
    )
    # Reference conditioning is strong enough to invent a person. Never feed a
    # human reference into an object-only, architecture, machine or crowd shot.
    active_character_reference = character_reference if uses_recurring_character else None
    provider = "unknown"
    last_reasons: list[str] = []
    best_score = -1.0
    best_reasons: list[str] = []
    best_provider = "unknown"
    best_path = path.with_name(f".{path.stem}.qa-best{path.suffix}")
    best_path.unlink(missing_ok=True)
    shot.qa_reasons = []
    for attempt in range(1, attempts + 1):
        shot.qa_attempts = attempt
        _logger.info(
            "ImageGen shot %s: generasi %s/%s dimulai",
            shot.index,
            attempt,
            attempts,
        )
        if attempt > 1:
            shot.qa_reasons = list(last_reasons)
            shot.visual_prompt = _clean_text(
                f"QA REPAIR {attempt}: correct these failures: {', '.join(last_reasons)}. Strictly preserve the "
                f"character reference lock, global style, requested subject count, action, and setting. {original_prompt}",
                7000,
            )
        provider = generate_scene_image(
            shot, path, art_bible, reference_image=active_character_reference
        )
        shot.qa_score, last_reasons = inspect_generated_image(
            shot,
            path,
            style_reference=style_reference,
            character_reference=active_character_reference,
        )
        shot.qa_reasons = list(last_reasons)
        _logger.info(
            "Vision QA shot %s: skor %.2f%s",
            shot.index,
            shot.qa_score,
            f" ({', '.join(last_reasons)})" if last_reasons else " (lolos)",
        )
        if shot.qa_score > best_score and path.is_file():
            best_score = shot.qa_score
            best_reasons = list(last_reasons)
            best_provider = provider
            shutil.copy2(path, best_path)
        if not last_reasons:
            shot.visual_prompt = original_prompt
            best_path.unlink(missing_ok=True)
            return provider
    shot.visual_prompt = original_prompt
    if best_path.is_file():
        shutil.copy2(best_path, path)
        best_path.unlink(missing_ok=True)
        shot.qa_score = best_score
        shot.qa_reasons = best_reasons
        last_reasons = best_reasons
        provider = best_provider
    # In strict mode a technically valid but semantically impossible frame is
    # still a failed frame. Previously a one-person action could keep a crowd
    # after both retries and receive QA 1.0, which is worse than stopping the
    # render and explaining what must be regenerated.
    technical_reasons = {
        "image_decode_failed",
        "black_or_empty_frame",
    }
    semantic_reasons = {
        "unrequested_human_face",
        "too_many_visible_faces",
        "character_reference_drift",
        "missing_clear_face",
        "face_too_small",
        "soft_face_detail",
        "story_environment_cropped",
    }
    technical_failures = [reason for reason in last_reasons if reason in technical_reasons]
    semantic_failures = [reason for reason in last_reasons if reason in semantic_reasons]
    if technical_failures:
        raise LongAnimateImageError(
            f"Vision QA shot {shot.index} gagal setelah {attempts} percobaan: {', '.join(technical_failures)}"
        )
    if _env_bool("LONG_ANIMATE_VISION_QA_STRICT", False) and semantic_failures:
        raise LongAnimateImageError(
            f"Vision QA shot {shot.index} gagal setelah {attempts} percobaan: {', '.join(semantic_failures)}"
        )
    if last_reasons:
        _logger.warning(
            "Vision QA shot %s menyisakan catatan nonfatal setelah %s percobaan (%s); gambar valid tetap dipakai.",
            shot.index,
            attempts,
            ", ".join(last_reasons),
        )
    return provider


def _tts_pronunciation_text(text: str) -> str:
    """Prepare Indonesian Islamic narration for speech without changing subtitles."""
    spoken = re.sub(r"\s+", " ", text).strip()
    profile = os.environ.get(
        "LONG_ANIMATE_TTS_PROFILE", "islamic_indonesian"
    ).strip().casefold()
    if profile not in {"islamic_indonesian", "islamic-id", "id-islamic"}:
        return spoken

    return islamic_indonesian_tts_text(spoken)


_FEMALE_VOICE_TERMS = (
    "wanita", "perempuan", "gadis", "siswi", "ibu", "bunda", "nenek",
    "istri", "putri", "muslimah", "ustazah", "ratu", "female", "woman",
    "girl", "mother", "wife", "daughter", "queen",
)
_MALE_VOICE_TERMS = (
    "pria", "laki-laki", "lelaki", "pemuda", "siswa", "ayah", "bapak",
    "kakek", "suami", "putra", "ustaz", "ustadz", "raja", "male", "man",
    "boy", "father", "husband", "son", "king",
)


def infer_scene_voice_gender(scene: AnimateScene) -> str:
    """Infer a narrator voice from explicit scene/character facts only."""
    visible = _compiled_visible_moment(scene.visual_prompt) or _single_visible_moment(
        scene.visual_prompt
    )
    immediate_context = _matching_narration_context(scene.narration, visible)
    weighted_contexts = (
        (visible.casefold(), 4),
        (immediate_context.casefold(), 3),
        (scene.title.casefold(), 2),
        (scene.continuity_anchor.casefold(), 2),
        (scene.narration.casefold(), 1),
    )
    context = " ".join(value for value, _weight in weighted_contexts if value)
    explicit_female = re.search(
        r"\b(?:narator|narrator|suara|voice)\s+(?:seorang\s+)?(?:wanita|perempuan|female|woman)\b",
        context,
    )
    explicit_male = re.search(
        r"\b(?:narator|narrator|suara|voice)\s+(?:seorang\s+)?(?:pria|laki-laki|lelaki|male|man)\b",
        context,
    )
    if explicit_female and not explicit_male:
        return "female"
    if explicit_male and not explicit_female:
        return "male"

    def term_score(terms: tuple[str, ...]) -> int:
        return sum(
            weight * len(re.findall(rf"(?<!\w){re.escape(term)}(?!\w)", value))
            for value, weight in weighted_contexts
            for term in terms
        )

    female_score = term_score(_FEMALE_VOICE_TERMS)
    male_score = term_score(_MALE_VOICE_TERMS)
    if female_score > male_score:
        return "female"
    if male_score > female_score:
        return "male"
    default_gender = os.environ.get(
        "LONG_ANIMATE_DEFAULT_VOICE_GENDER", "male"
    ).strip().casefold()
    return default_gender if default_gender in {"female", "male"} else "male"


def scene_voice(scene: AnimateScene) -> tuple[str, str]:
    """Select a validated Indonesian neural voice for one scene."""
    mode = os.environ.get("LONG_ANIMATE_VOICE_MODE", "auto").strip().casefold()
    gender = infer_scene_voice_gender(scene)
    if scene.voice_name and re.fullmatch(r"[A-Za-z0-9:-]{2,96}", scene.voice_name):
        voice = scene.voice_name
        gender = scene.voice_gender if scene.voice_gender in {"female", "male", "neutral"} else gender
    elif mode in {"manual", "fixed", "single"}:
        voice = os.environ.get("LONG_ANIMATE_VOICE", "id-ID-ArdiNeural").strip()
        gender = "manual"
    elif gender == "female":
        voice = os.environ.get(
            "LONG_ANIMATE_VOICE_FEMALE", "id-ID-GadisNeural"
        ).strip()
    else:
        voice = os.environ.get(
            "LONG_ANIMATE_VOICE_MALE", "id-ID-ArdiNeural"
        ).strip()
    if not re.fullmatch(r"[A-Za-z0-9:-]{2,96}", voice):
        voice = "id-ID-GadisNeural" if gender == "female" else "id-ID-ArdiNeural"
    scene.voice_gender = gender
    scene.voice_name = voice
    return voice, gender


def _speaker_voice_profile(turn: DialogueTurn) -> tuple[str, str, str, str]:
    speaker = _clean_text(turn.get("speaker"), 48) or "NARATOR"
    text = _clean_text(turn.get("text"), 900)
    gender = str(turn.get("gender") or "neutral").casefold()
    if gender not in {"male", "female"}:
        probe = AnimateScene(
            index=0,
            title=speaker,
            narration=text,
            visual_prompt=speaker,
            on_screen_text="",
            camera_motion="static",
            color_mood="",
            narrative_role="dialogue",
        )
        gender = infer_scene_voice_gender(probe)
    narrator = speaker.casefold() in {"narator", "narrator", "voice over", "voice-over", "vo"}
    voice = os.environ.get(
        "LONG_ANIMATE_VOICE_FEMALE" if gender == "female" else "LONG_ANIMATE_VOICE_MALE",
        "id-ID-GadisNeural" if gender == "female" else "id-ID-ArdiNeural",
    ).strip()
    if narrator:
        return (
            voice,
            gender,
            os.environ.get("LONG_ANIMATE_VOICE_RATE", "-3%").strip(),
            os.environ.get("LONG_ANIMATE_VOICE_PITCH", "+0Hz").strip(),
        )
    digest = hashlib.sha256(speaker.casefold().encode("utf-8")).digest()
    rates = ("-7%", "-3%", "+1%", "+4%")
    pitches = ("-8Hz", "-3Hz", "+3Hz", "+8Hz")
    return voice, gender, rates[digest[0] % len(rates)], pitches[digest[1] % len(pitches)]


def _synthesize_dialogue_scene(scene: AnimateScene, scene_dir: Path) -> tuple[Path, str]:
    turns = _clean_dialogue_turns(scene.dialogue_turns)
    if not turns:
        raise RuntimeError("Dialog karakter kosong setelah normalisasi.")
    paths: list[Path] = []
    providers: list[str] = []
    combined_words: list[dict[str, object]] = []
    cursor = 0.0
    cast_labels: list[str] = []
    for turn_index, turn in enumerate(turns, start=1):
        voice, gender, rate, pitch = _speaker_voice_profile(turn)
        cast_labels.append(f"{turn['speaker']}={voice}@{rate}/{pitch}")
        turn_scene = replace(
            scene,
            index=scene.index * 100 + turn_index,
            narration=turn["text"],
            dialogue_turns=[],
            speech_words=[],
            voice_name=voice,
            voice_gender=gender,
            voice_rate=rate,
            voice_pitch=pitch,
        )
        voice_path, provider = synthesize_narration(turn_scene, scene_dir)
        turn_scene.voice_provider = provider
        trimmed = trim_voice_silence(turn_scene, voice_path, scene_dir)
        duration = _media_duration(trimmed)
        paths.append(trimmed)
        providers.append(provider)
        for item in turn_scene.speech_words:
            combined_words.append(
                {
                    "text": str(item.get("text", "")),
                    "start": round(cursor + float(item.get("start", 0.0) or 0.0), 6),
                    "end": round(cursor + float(item.get("end", 0.0) or 0.0), 6),
                }
            )
        cursor += duration
    concat_manifest = scene_dir / f"scene_{scene.index:02}.dialogue.concat.txt"
    concat_manifest.write_text(
        "\n".join(f"file '{path.name}'" for path in paths) + "\n",
        encoding="utf-8",
    )
    output = scene_dir / f"scene_{scene.index:02}.voice.dialogue.wav"
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_manifest.name,
            "-af", "aresample=48000", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", output.name,
        ],
        cwd=scene_dir,
    )
    scene.speech_words = combined_words
    scene.voice_gender = "multi_character" if len({turn["speaker"].casefold() for turn in turns}) > 1 else turns[0]["gender"]
    scene.voice_name = "; ".join(dict.fromkeys(cast_labels))[:900]
    provider = "edge_neural_multispeaker" if all(item == "edge_neural" for item in providers) else "multispeaker_fallback"
    return output, provider


def _srt_seconds(value: str) -> float:
    match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", value.strip())
    if not match:
        raise ValueError(f"Timestamp subtitle tidak valid: {value!r}")
    hours, minutes, seconds, millis = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000.0


def _read_edge_speech_words(path: Path, display_text: str) -> list[dict[str, object]]:
    """Project Edge timing evidence onto the exact display narration.

    Edge may return sentence or word boundaries depending on its service
    response.  The outer measured speech window is authoritative; distributing
    the original display words inside it keeps pronunciation substitutions out
    of captions while retaining the accepted performance's real timing.
    """
    if not path.is_file():
        return []
    ranges: list[tuple[float, float]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "-->" not in line:
            continue
        left, right = (part.strip() for part in line.split("-->", 1))
        try:
            start = _srt_seconds(left)
            end = _srt_seconds(right.split()[0])
        except (ValueError, IndexError):
            continue
        if end > start:
            ranges.append((start, end))
    words = re.findall(r"\S+", display_text.strip())
    if not ranges or not words:
        return []
    start = min(item[0] for item in ranges)
    end = max(item[1] for item in ranges)
    weights = [max(1, len(re.sub(r"\W+", "", word, flags=re.UNICODE))) for word in words]
    total_weight = max(1, sum(weights))
    cursor = start
    result: list[dict[str, object]] = []
    for index, (word, weight) in enumerate(zip(words, weights, strict=True)):
        word_end = end if index == len(words) - 1 else cursor + (end - start) * weight / total_weight
        result.append(
            {
                "text": word,
                "start": round(cursor, 6),
                "end": round(max(cursor + 0.001, word_end), 6),
            }
        )
        cursor = word_end
    return result


def synthesize_narration(scene: AnimateScene, scene_dir: Path) -> tuple[Path, str]:
    if scene.dialogue_turns:
        return _synthesize_dialogue_scene(scene, scene_dir)
    voice, voice_gender = scene_voice(scene)
    rate = scene.voice_rate or os.environ.get("LONG_ANIMATE_VOICE_RATE", "-3%").strip()
    pitch = scene.voice_pitch or os.environ.get("LONG_ANIMATE_VOICE_PITCH", "+0Hz").strip()
    volume = os.environ.get("LONG_ANIMATE_VOICE_VOLUME", "+0%").strip()
    if not re.fullmatch(r"[+-]\d{1,2}%", rate):
        rate = "-3%"
    if not re.fullmatch(r"[+-]\d{1,3}Hz", pitch):
        pitch = "+0Hz"
    if not re.fullmatch(r"[+-]\d{1,2}%", volume):
        volume = "+0%"
    if not scene.narration.strip():
        silent_path = scene_dir / f"scene_{scene.index:02}.voice.wav"
        _run(
            [
                _ffmpeg_path(),
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                f"{max(0.8, scene.duration_hint):.3f}",
                "-c:a",
                "pcm_s16le",
                str(silent_path.resolve()),
            ]
        )
        return silent_path, "intentional_silence"
    edge_path = scene_dir / f"scene_{scene.index:02}.voice.mp3"
    edge_subtitle_path = scene_dir / f"scene_{scene.index:02}.voice.srt"
    spoken_narration = _tts_pronunciation_text(scene.narration)
    try:
        attempts = max(1, min(5, int(os.environ.get("LONG_ANIMATE_TTS_ATTEMPTS", "3"))))
    except ValueError:
        attempts = 3
    edge_failure = "unknown error"
    for attempt in range(1, attempts + 1):
        edge_path.unlink(missing_ok=True)
        edge_subtitle_path.unlink(missing_ok=True)
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "edge_tts",
                    "--voice",
                    voice,
                    f"--rate={rate}",
                    f"--pitch={pitch}",
                    f"--volume={volume}",
                    "--text",
                    spoken_narration,
                    "--write-media",
                    str(edge_path.resolve()),
                    "--write-subtitles",
                    str(edge_subtitle_path.resolve()),
                ],
                text=True,
                capture_output=True,
                timeout=150,
            )
            edge_failure = f"exit code {result.returncode}"
            if result.returncode == 0 and edge_path.is_file() and edge_path.stat().st_size > 512:
                scene.speech_words = _read_edge_speech_words(
                    edge_subtitle_path,
                    scene.narration,
                )
                return edge_path, "edge_neural"
        except subprocess.TimeoutExpired:
            edge_failure = "timeout"
        except OSError as exc:
            edge_failure = type(exc).__name__
        if attempt < attempts:
            time.sleep(min(2.0, 0.5 * attempt))
    _logger.warning(
        "Edge neural TTS scene %s gagal setelah %s percobaan (%s)",
        scene.index,
        attempts,
        edge_failure,
    )
    edge_path.unlink(missing_ok=True)
    local_path = scene_dir / f"scene_{scene.index:02}.voice.wav"
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    if espeak:
        result = subprocess.run(
            [
                espeak,
                "-v",
                os.environ.get(
                    "LONG_ANIMATE_ESPEAK_VOICE_FEMALE"
                    if voice_gender == "female"
                    else "LONG_ANIMATE_ESPEAK_VOICE_MALE",
                    "id+f3" if voice_gender == "female" else "id+m3",
                ),
                "-s",
                os.environ.get("LONG_ANIMATE_ESPEAK_SPEED", "175"),
                "-p",
                "48",
                "-a",
                "170",
                "-w",
                str(local_path.resolve()),
                spoken_narration,
            ],
            text=True,
            capture_output=True,
            timeout=90,
        )
        if result.returncode == 0 and local_path.is_file() and local_path.stat().st_size > 512:
            return local_path, "espeak_local"
    duration = scene.duration_hint or max(6.0, len(scene.narration.split()) / 2.3)
    _run(
        [
            _ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            f"{duration:.3f}",
            "-c:a",
            "pcm_s16le",
            str(local_path.resolve()),
        ]
    )
    return local_path, "silent_fallback_review_required"


def _motion_expression(scene: AnimateScene | AnimateShot, frames: int) -> tuple[str, str, str]:
    progress = f"min(1,on/{max(1, frames)})"
    # Keep the fallback visibly alive even on 15-25 second shots. This remains
    # camera movement over a still keyframe (not subject animation), so the
    # sidecar reports that limitation explicitly below.
    framing = getattr(scene, "framing", "medium")
    placement = getattr(scene, "subject_placement", "center")
    start_zoom, base_travel = {
        "wide": (1.008, 0.100),
        "medium_wide": (1.015, 0.085),
        "full_body": (1.012, 0.075),
        "medium": (1.025, 0.070),
        "medium_close_up": (1.035, 0.052),
        "close_up": (1.045, 0.038),
        "detail_insert": (1.045, 0.042),
        "over_shoulder": (1.030, 0.055),
    }.get(framing, (1.025, 0.070))
    motion_strength = _image_motion_strength()
    travel = base_travel * motion_strength
    micro_amplitude = 0.004 if framing in {"close_up", "medium_close_up", "detail_insert"} else 0.007
    micro_motion = f"{micro_amplitude:.3f}*sin(2*PI*on/{max(45, round(frames / 2))})"
    x_center = {"left_third": 0.34, "center": 0.50, "right_third": 0.66}.get(placement, 0.50)
    y_center = 0.30 if framing in {"close_up", "medium_close_up"} else 0.50
    x_static = f"(iw-iw/zoom)*{x_center:.2f}"
    y_static = f"(ih-ih/zoom)*{y_center:.2f}"
    base_pan_radius = 0.17 if framing in {"close_up", "medium_close_up", "detail_insert"} else 0.24
    pan_radius = min(0.32, base_pan_radius * motion_strength)
    pan_start = max(0.08, x_center - pan_radius)
    pan_end = min(0.92, x_center + pan_radius)
    vertical_start = max(0.08, y_center - pan_radius)
    vertical_end = min(0.92, y_center + pan_radius)
    if scene.camera_motion == "pull_out":
        zoom = f"{start_zoom + travel:.3f}-{travel:.3f}*{progress}+{micro_motion}"
        return zoom, x_static, y_static
    zoom = f"{start_zoom:.3f}+{travel:.3f}*{progress}+{micro_motion}"
    if scene.camera_motion == "pan_left":
        return zoom, f"(iw-iw/zoom)*({pan_end:.2f}-{pan_end - pan_start:.2f}*{progress})", y_static
    if scene.camera_motion == "pan_right":
        return zoom, f"(iw-iw/zoom)*({pan_start:.2f}+{pan_end - pan_start:.2f}*{progress})", y_static
    if scene.camera_motion == "drift_up":
        return zoom, x_static, f"(ih-ih/zoom)*({vertical_end:.2f}-{vertical_end - vertical_start:.2f}*{progress})"
    if scene.camera_motion == "tilt_down":
        return zoom, x_static, f"(ih-ih/zoom)*({vertical_start:.2f}+{vertical_end - vertical_start:.2f}*{progress})"
    return zoom, x_static, y_static


def _atempo_chain(ratio: float) -> str:
    values: list[float] = []
    remaining = max(0.05, ratio)
    while remaining > 2.0:
        values.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        values.append(0.5)
        remaining /= 0.5
    values.append(max(0.5, min(2.0, remaining)))
    return ",".join(f"atempo={value:.6f}" for value in values)


def trim_voice_silence(scene: AnimateScene, voice_path: Path, scene_dir: Path) -> Path:
    if not scene.narration.strip() or scene.voice_provider.startswith("intentional_silence"):
        return voice_path
    output = scene_dir / f"scene_{scene.index:02}.voice.trim.wav"
    cleanup_filters = [
        "silenceremove=start_periods=1:start_duration=0.03:start_threshold=-48dB",
        "areverse",
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-48dB",
        "areverse",
    ]
    if not scene.voice_provider.startswith("edge_neural"):
        cleanup_filters.append("afftdn=nr=8:nf=-45:tn=1")
    cleanup_filters.extend(
        [
            "highpass=f=65",
            "lowpass=f=15500",
            "deesser=i=0.10:m=0.40:f=0.52",
            "acompressor=threshold=0.14:ratio=1.55:attack=18:release=180:makeup=1.08",
            "alimiter=limit=0.96:attack=5:release=80",
            "aresample=48000",
        ]
    )
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(voice_path.resolve()),
            "-af",
            ",".join(cleanup_filters),
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(output.resolve()),
        ]
    )
    return output if _media_duration(output) > 0.1 else voice_path


def fit_voice_to_scene(scene: AnimateScene, voice_path: Path, scene_dir: Path) -> Path:
    output = scene_dir / f"scene_{scene.index:02}.voice.fit.wav"
    target = max(0.05, scene.duration)
    source_duration = _media_duration(voice_path)
    if not scene.narration.strip() or source_duration <= 0.05:
        _run(
            [
                _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{target:.3f}",
                "-c:a", "pcm_s16le", str(output.resolve()),
            ]
        )
        scene.voice_duration = 0.0
        return output
    content_target = max(0.05, target - min(0.06, target * 0.03))
    # Never stretch speech to fill spare visual time. A 27-second narration was
    # previously rendered at 0.15x to fill three minutes, causing severe slurring.
    tempo = max(1.0, source_duration / content_target)
    scene.speech_tempo = tempo
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(voice_path.resolve()),
            "-af", f"{_atempo_chain(tempo)},aresample=48000,apad=whole_dur={target:.3f},atrim=0:{target:.3f}",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(output.resolve()),
        ]
    )
    scene.voice_duration = min(target, source_duration / tempo)
    if scene.speech_words:
        first_start = float(scene.speech_words[0].get("start", 0.0) or 0.0)
        fitted_words: list[dict[str, object]] = []
        for item in scene.speech_words:
            start = max(0.0, (float(item.get("start", 0.0) or 0.0) - first_start) / tempo)
            end = max(start + 0.001, (float(item.get("end", 0.0) or 0.0) - first_start) / tempo)
            if start >= scene.voice_duration:
                break
            fitted_words.append(
                {
                    "text": str(item.get("text", "")),
                    "start": round(start, 6),
                    "end": round(min(scene.voice_duration, end), 6),
                }
            )
        scene.speech_words = fitted_words
    return output


def concatenate_voice_track(paths: list[Path], scene_dir: Path, target_duration: float) -> Path:
    concat_path = scene_dir / "voice_concat.txt"
    concat_path.write_text("\n".join(f"file '{path.name}'" for path in paths) + "\n", encoding="utf-8")
    output = scene_dir / "narration.wav"
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
            "-i", concat_path.name, "-af", f"apad,atrim=0:{target_duration:.3f}",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", output.name,
        ],
        cwd=scene_dir,
    )
    return output


def _video_provider() -> str:
    # Horror cinema is a 2D canvas product; no neural 3D motion provider.
    if horror_cinema.active():return 'off'
    provider = os.environ.get("LONG_ANIMATE_VIDEO_PROVIDER", "local_free").strip().casefold()
    aliases = {
        "": "local_free",
        "free": "local_free",
        "local": "local_free",
        "self_hosted": "local_free",
        "wikimedia": "local_free",
        "seedance": "hypit",
        "hypit_seedance": "hypit",
        "text_to_video": "hypit",
        "text-to-video": "hypit",
        "none": "off",
        "disabled": "off",
        "static": "off",
        "ken_burns": "off",
    }
    return aliases.get(provider, provider)


def require_motion_video_provider() -> None:
    """Validate the explicitly selected motion path."""
    provider = _video_provider()
    if provider not in {"off", "local_free", "hypit", "free_hybrid"}:
        raise LongAnimateVideoError(
            f"LONG_ANIMATE_VIDEO_PROVIDER={provider!r} tidak diizinkan. "
            "Gunakan 'hypit' untuk text-to-video langsung yang dikonfigurasi pengguna, 'local_free' untuk "
            "mode kompatibilitas, 'free_hybrid' untuk SDXL + Wan + OpenCV lokal, atau 'off'; "
            "tidak ada API berbayar tak dikenal yang dipilih otomatis."
        )
    if provider == 'free_hybrid':
        base, model, _ = _image_endpoint()
        if (urlparse(base).hostname not in {'127.0.0.1', 'localhost', '::1', 'host.docker.internal'}
                or not _is_sd_cpp_endpoint(base, model)):
            raise LongAnimateVideoError('free_hybrid requires the local image generator; remote image APIs are not allowed')
        from free_animation import capabilities
        ready = capabilities()
        if not ready['neural_ready']:
            raise LongAnimateVideoError(ready.get('reason', 'Local free neural animation is not ready'))
    if provider == "hypit":
        _require_hypit_runtime_profile()


def _hypit_cli() -> Path:
    cli = Path(__file__).resolve().parent / "remotion" / "node_modules" / ".bin" / "hypit"
    if not cli.is_file():
        raise LongAnimateVideoError(
            "CLI Hypit belum tersedia. Jalankan npm ci di backend/remotion lalu rebuild backend."
        )
    return cli


def _require_hypit_runtime_profile() -> None:
    """Fail before planning/TTS when no Hypit execution Runtime is selected."""
    configured_runtime = os.environ.get("HYPIT_RUNTIME_PROFILE", "").strip()
    if configured_runtime:
        _hypit_cli()
        runtime_path = Path(configured_runtime).expanduser()
        if not runtime_path.is_file():
            raise LongAnimateVideoError(
                "Runtime Profile Hypit dikonfigurasi tetapi file belum tersedia: "
                f"{runtime_path}. Jalankan `hypit runtime init` dan sambungkan provider video "
                "reference-driven sebelum mengaktifkan animasi wajah/lip-sync."
            )
        try:
            payload = json.loads(runtime_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LongAnimateVideoError(
                f"Runtime Profile Hypit tidak dapat dibaca sebagai JSON valid: {runtime_path}."
            ) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("endpoints"), dict):
            raise LongAnimateVideoError(
                f"Runtime Profile Hypit belum memiliki konfigurasi endpoints yang valid: {runtime_path}."
            )
        return
    cli = _hypit_cli()
    project_dir = Path(__file__).resolve().parent / "remotion"
    checked = subprocess.run(
        [
            str(cli),
            "doctor",
            "--json",
            "--color",
            "never",
            "--project",
            str(project_dir),
        ],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    try:
        payload = json.loads(checked.stdout)
    except json.JSONDecodeError:
        payload = {}
    profile_source = str(payload.get("profileSource") or "none").strip().casefold()
    if checked.returncode != 0 or profile_source == "none":
        raise LongAnimateVideoError(
            "Text-to-video Hypit sudah aktif, tetapi belum ada Runtime Profile. "
            "Jalankan `hypit runtime init`, lalu isi HYPIT_RUNTIME_PROFILE dengan profile yang memiliki akses "
            "ke @hypit/seedance. Render dihentikan sebelum memakai AI/TTS agar tidak membuang waktu atau biaya."
        )


def _hypit_max_request_seconds() -> int:
    return 30 if os.environ.get("HYPIT_VIDEO_MODEL", "2.5").strip().casefold() == "2.5" else 15


def _write_hypit_text_video_request(shot: AnimateShot, project_dir: Path) -> tuple[Path, Path]:
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "package.json").write_text(
        json.dumps({"name": f"clipforge-shot-{shot.index}", "private": True, "type": "module", "hypit": {"project": True}}),
        encoding="utf-8",
    )
    model = os.environ.get("HYPIT_VIDEO_MODEL", "2.5").strip().casefold()
    if model not in {"standard", "fast", "mini", "2.5"}:
        model = "2.5"
    maximum_duration = _hypit_max_request_seconds()
    request_duration = max(4, min(maximum_duration, math.ceil(shot.duration)))
    resolution = os.environ.get("HYPIT_VIDEO_RESOLUTION", "720p").strip().casefold()
    if resolution not in {"480p", "720p", "1080p"}:
        resolution = "720p"
    aspect, _width, _height = _output_geometry()
    prompt = html.escape(_focused_video_generation_prompt(shot), quote=False).replace("@", r"\@")
    author_path = project_dir / "shot.svml"
    author_path.write_text(
        '<?svml using="@hypit/markup@1"?>\n'
        '<svml>\n'
        '  <import as="text" from="@hypit/text@1"/>\n'
        '  <import as="seedance" from="@hypit/seedance@1"/>\n'
        f'  <text:Value id="direction">{prompt}</text:Value>\n'
        f'  <seedance:TextVideo id="take" model="{model}" prompt={{direction}} duration="{request_duration}" '
        f'resolution="{resolution}" aspect-ratio="{aspect}" generate-audio="false"/>\n'
        '</svml>\n',
        encoding="utf-8",
    )
    run_path = project_dir / "build.svrun"
    run_path.write_text(
        '<?svml using="@hypit/markup/run@1"?>\n'
        '<svrun version="1">\n'
        '  <author source="./shot.svml"/>\n'
        '  <target output="take.video"/>\n'
        '</svrun>\n',
        encoding="utf-8",
    )
    return author_path, run_path


def _hypit_direct_text_video(shot: AnimateShot, scene_dir: Path) -> Path:
    """Generate one prompt-aligned clip through Hypit's selected Runtime."""
    cli = _hypit_cli()
    project_dir = scene_dir / f"shot_{shot.index:02}.hypit"
    author_path, run_path = _write_hypit_text_video_request(shot, project_dir)
    check = subprocess.run(
        [str(cli), "check", str(run_path), "--project", str(project_dir), "--color", "never"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if check.returncode != 0:
        detail = (check.stderr or check.stdout or "validasi request gagal").strip()
        raise LongAnimateVideoError(f"Request text-to-video Hypit tidak valid: {detail[-1800:]}")

    timeout_seconds = max(300, int(os.environ.get("HYPIT_VIDEO_TIMEOUT_SECONDS", "2400")))
    command = [
        str(cli), "build", str(run_path), "--follow", "--json", "--color", "never",
        "--project", str(project_dir), "--max-wait-ms", str(timeout_seconds * 1000),
    ]
    runtime = os.environ.get("HYPIT_RUNTIME_PROFILE", "").strip()
    if runtime:
        command.extend(["--runtime", runtime])
    built = subprocess.run(
        command,
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        timeout=timeout_seconds + 120,
        check=False,
    )
    try:
        payload = json.loads(built.stdout)
    except json.JSONDecodeError:
        payload = {}
    build_view = payload.get("build") if isinstance(payload, dict) else None
    build_view = build_view if isinstance(build_view, dict) else {}
    build_id = str(build_view.get("id") or "")
    work = build_view.get("work") if isinstance(build_view.get("work"), dict) else {}
    if built.returncode != 0 or not build_id or work.get("outcome") != "complete":
        detail = (built.stderr or built.stdout or "Build Hypit gagal").strip()
        raise LongAnimateVideoError(
            "Text-to-video Hypit belum menghasilkan clip. Pastikan Runtime/Profile dan akun model sudah siap. "
            f"Detail: {detail[-1800:]}"
        )

    output = scene_dir / f"shot_{shot.index:02}.hypit.mp4"
    exported = subprocess.run(
        [
            str(cli), "get", build_id, "--output", "take.video", "--to", str(output),
            "--project", str(project_dir), "--json", "--color", "never",
        ],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if exported.returncode != 0 or not output.is_file() or _media_duration(output) <= 0.4:
        detail = (exported.stderr or exported.stdout or "ekspor clip gagal").strip()
        raise LongAnimateVideoError(f"Clip Hypit gagal diekspor: {detail[-1600:]}")
    shot.motion_provider = f"hypit:seedance-{os.environ.get('HYPIT_VIDEO_MODEL', '2.5').strip() or '2.5'}"
    return output


_FREE_STOCK_STOPWORDS = {
    "adalah", "agar", "anak", "and", "atau", "camera", "cinematic", "close", "dalam",
    "dengan", "dari", "dramatic", "frame", "high", "lighting", "medium", "natural",
    "orang", "realistic", "scene", "sebuah", "shot", "slow", "style", "the", "untuk",
    "yang", "wide", "without", "same", "exact", "film", "photo", "photorealistic",
}


def _free_stock_query(shot: AnimateShot) -> str:
    """Extract a short concrete Commons query instead of sending a full AI prompt."""
    source = f"{shot.title} {shot.visual_prompt} {shot.narration}"
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]{2,}", source.casefold())
    selected: list[str] = []
    for word in words:
        clean = word.strip("'-")
        if clean in _FREE_STOCK_STOPWORDS or clean in selected or len(clean) < 4:
            continue
        selected.append(clean)
        if len(selected) >= 6:
            break
    return " ".join(selected)


def _clean_metadata_html(value: object, fallback: str = "") -> str:
    clean = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    return re.sub(r"\s+", " ", clean).strip() or fallback


def _free_stock_license_allowed(license_name: str) -> bool:
    allowed = [
        token.strip().casefold()
        for token in os.environ.get(
            "LONG_ANIMATE_FREE_STOCK_LICENSES",
            "cc0,public domain,pdm,cc by,cc by-sa",
        ).split(",")
        if token.strip()
    ]
    normalized = license_name.casefold()
    return bool(normalized and any(token in normalized for token in allowed))


def _wikimedia_video_results(shot: AnimateShot) -> list[dict[str, object]]:
    query = _free_stock_query(shot)
    if not query:
        return []
    count = max(1, min(12, int(os.environ.get("LONG_ANIMATE_FREE_STOCK_SEARCH_COUNT", "8"))))
    params = urlencode(
        {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"filetype:video {query}",
            "gsrnamespace": 6,
            "gsrlimit": count,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata|metadata",
            "formatversion": 2,
        }
    )
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "ClipForge/1.0 (self-hosted free video editor)",
        },
    )
    timeout = max(5.0, float(os.environ.get("LONG_ANIMATE_FREE_STOCK_TIMEOUT_SECONDS", "30")))
    last_error: Exception | None = None
    payload: dict[str, object] = {}
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(4 * 1024 * 1024)
            decoded = json.loads(raw.decode("utf-8"))
            if isinstance(decoded, dict):
                payload = decoded
                break
            raise LongAnimateVideoError("Wikimedia mengembalikan format JSON yang tidak dikenal.")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
            if isinstance(exc, urllib.error.HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                break
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
    if not payload:
        raise LongAnimateVideoError(f"Pencarian video gratis Wikimedia gagal: {last_error}")

    query_data = payload.get("query")
    pages_value = query_data.get("pages") if isinstance(query_data, dict) else []
    pages = list(pages_value.values()) if isinstance(pages_value, dict) else pages_value
    if not isinstance(pages, list):
        return []

    _aspect, output_width, output_height = _output_geometry()
    target_landscape = output_width >= output_height
    maximum_bytes = max(
        1, int(os.environ.get("LONG_ANIMATE_FREE_STOCK_MAX_DOWNLOAD_MB", "250"))
    ) * 1024 * 1024
    results: list[dict[str, object]] = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        image_info = page.get("imageinfo")
        info = image_info[0] if isinstance(image_info, list) and image_info else None
        if not isinstance(info, dict):
            continue
        media_url = info.get("url")
        mime = str(info.get("mime") or "")
        parsed = urlparse(str(media_url or ""))
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.casefold().endswith("wikimedia.org")
            or not mime.startswith("video/")
        ):
            continue
        file_size = int(info.get("size") or 0)
        if not file_size or file_size > maximum_bytes:
            continue
        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        if width and height and (width >= height) != target_landscape:
            continue
        metadata = info.get("extmetadata")
        metadata = metadata if isinstance(metadata, dict) else {}

        def meta(name: str) -> object:
            field = metadata.get(name)
            return field.get("value") if isinstance(field, dict) else ""

        license_name = _clean_metadata_html(meta("LicenseShortName"), "Unknown")
        if not _free_stock_license_allowed(license_name):
            continue
        title = _clean_metadata_html(page.get("title"), "Wikimedia video")
        results.append(
            {
                "download_url": str(media_url),
                "source_page": str(
                    info.get("descriptionurl")
                    or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}"
                ),
                "creator": _clean_metadata_html(
                    meta("Artist") or meta("Credit"), "Wikimedia contributor"
                ),
                "license": license_name,
                "license_url": str(meta("LicenseUrl") or ""),
                "width": width,
                "height": height,
                "size": file_size,
            }
        )
    results.sort(
        key=lambda item: (
            int(item["height"]) < 720,
            -int(item["width"]) * int(item["height"]),
            int(item["size"]),
        )
    )
    return results


def _download_free_stock_video(url: str, output_path: Path) -> None:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.casefold().endswith("wikimedia.org")
    ):
        raise LongAnimateVideoError("URL unduhan stock video bukan host Wikimedia yang diizinkan.")
    timeout = max(
        10.0, float(os.environ.get("LONG_ANIMATE_FREE_STOCK_DOWNLOAD_TIMEOUT_SECONDS", "180"))
    )
    max_bytes = max(
        1, int(os.environ.get("LONG_ANIMATE_FREE_STOCK_MAX_DOWNLOAD_MB", "250"))
    ) * 1024 * 1024
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "video/*",
            "User-Agent": "ClipForge/1.0 (self-hosted free video editor)",
        },
    )
    temporary = output_path.with_suffix(output_path.suffix + ".part")
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, temporary.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise LongAnimateVideoError(
                        f"Stock video melebihi batas {max_bytes // (1024 * 1024)} MB."
                    )
                handle.write(chunk)
        if total < 1024:
            raise LongAnimateVideoError("Stock video yang diunduh kosong atau terlalu kecil.")
        temporary.replace(output_path)
    except urllib.error.HTTPError as exc:
        raise LongAnimateVideoError(f"Unduh stock video gagal (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, RemoteDisconnected, OSError) as exc:
        raise LongAnimateVideoError(f"Unduh stock video gagal: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)


def _wikimedia_motion_video(
    shot: AnimateShot, scene_dir: Path
) -> Path | None:
    for index, asset in enumerate(_wikimedia_video_results(shot), start=1):
        source_url = str(asset["download_url"])
        suffix = Path(urlparse(source_url).path).suffix.casefold()
        if suffix not in {".mp4", ".webm", ".ogv", ".ogg"}:
            suffix = ".mp4"
        output = scene_dir / f"shot_{shot.index:02}.free-source-{index}{suffix}"
        try:
            _download_free_stock_video(source_url, output)
            if _media_duration(output) <= 0.4:
                output.unlink(missing_ok=True)
                continue
        except LongAnimateVideoError:
            output.unlink(missing_ok=True)
            continue
        shot.motion_provider = "free_stock:wikimedia_commons"
        shot.motion_source_url = source_url
        shot.motion_source_page = str(asset["source_page"])
        shot.motion_creator = str(asset["creator"])
        shot.motion_license = str(asset["license"])
        shot.motion_license_url = str(asset["license_url"])
        return output
    return None


def generate_motion_video(shot: AnimateShot, image_path: Path | None, scene_dir: Path, *, progress=None) -> Path | None:
    """Generate direct video or use the explicitly selected compatibility path."""
    provider = _video_provider()
    if provider == 'free_hybrid':
        from free_animation import run
        if image_path is None or not image_path.is_file():
            raise LongAnimateVideoError('free_hybrid requires a source image; no paid fallback')
        try:
            receipt = run(image_path, scene_dir / f'free-hybrid-{shot.index:03d}',
                          prompt=_focused_video_generation_prompt(shot), seconds=shot.duration)
        except (ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            raise LongAnimateVideoError(f'Local free animation failed: {exc}') from exc
        shot.motion_provider = 'local_free_sdxl_controlnet_wan_vace_opencv'
        return Path(receipt['output'])
    if provider == "hypit":
        return _hypit_direct_text_video(shot, scene_dir)
    if provider == "off":
        shot.motion_provider = "local_z_image_cinematic"
        return None
    if provider != "local_free":
        raise LongAnimateVideoError(
            f"Provider video {provider!r} tidak didukung dalam mode gratis."
        )
    if _env_bool("LONG_ANIMATE_MOTION_DIRECTOR_VIDEO", False) and image_path is not None and image_path.is_file():
        try:
            import scene_motion_executor as motion_executor
            receipt = motion_executor.direct_scene(
                image_path,
                scene_dir / f"motion-{shot.index:03d}",
                narration=shot.narration,
                duration=max(1.0, shot.duration),
                fps=30,
                use_ai=_env_bool("LONG_ANIMATE_MOTION_DIRECTOR_AI", False),
            )
            shot.motion_provider = "local_motion_director"
            return Path(receipt["video"])
        except Exception as exc:  # deformasi opsional tidak boleh menggagalkan render
            _logger.warning("Motion director video shot %s gagal; fallback kamera: %s", shot.index, exc)
    if not _env_bool("LONG_ANIMATE_FREE_STOCK_ENABLED", True):
        shot.motion_provider = "local_z_image_cinematic"
        return None
    maximum_shots = max(0, int(os.environ.get("LONG_ANIMATE_FREE_STOCK_MAX_SHOTS", "4")))
    if maximum_shots and shot.index > maximum_shots:
        shot.motion_provider = "local_z_image_cinematic"
        return None
    try:
        source = _wikimedia_motion_video(shot, scene_dir)
    except LongAnimateVideoError as exc:
        _logger.warning(
            "Stock gratis untuk shot %s tidak tersedia; memakai frame Z-Image lokal: %s",
            shot.index,
            exc,
        )
        source = None
    if source is None:
        shot.motion_provider = "local_z_image_cinematic"
    return source


def render_motion_shot_video(shot: AnimateShot, video_path: Path, scene_dir: Path) -> Path:
    """Normalize provider video to the exact timeline while discarding paid native audio."""
    _aspect, output_width, output_height = _output_geometry()
    title_path = scene_dir / f"shot_{shot.index:02}.title.txt"
    display_text = _viewer_on_screen_text(shot.on_screen_text)
    if display_text:
        title_path.write_text(display_text + "\n", encoding="utf-8")
    output_path = scene_dir / f"shot_{shot.index:02}.mp4"
    title_end = min(3.8, max(0.45, shot.duration - 0.08))
    vf_parts = [
        f"scale={output_width}:{output_height}:force_original_aspect_ratio=increase",
        f"crop={output_width}:{output_height}",
        "fps=30",
        f"tpad=stop_mode=clone:stop_duration={shot.duration:.3f}",
        f"trim=duration={shot.duration:.3f}",
        "setpts=PTS-STARTPTS",
        "eq=contrast=1.02:saturation=1.035",
        "unsharp=5:5:0.20:5:5:0.0",
    ]
    if horror_cinema.active():
        from facebook_graphics import probe
        info=probe(video_path)
        if (int(info['nb_read_frames'])!=round(shot.duration*30)
                or (info['width'],info['height'])!=(output_width,output_height)):
            raise LongAnimateVideoError('Gerak horor tidak menutup timeline; tidak ditambal dengan freeze frame.')
        vf_parts=[item for item in vf_parts if not item.startswith('tpad=')]
    if display_text:
        vf_parts.extend(
            [
                f"drawbox=x=86:y=76:w=720:h=142:color=black@0.58:t=fill:enable='between(t,0.08,{title_end:.3f})'",
                f"drawbox=x=86:y=76:w=10:h=142:color=#34D399@0.95:t=fill:enable='between(t,0.08,{title_end:.3f})'",
                "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
                f"textfile='{title_path.name}':reload=0:expansion=none:fontcolor=white:fontsize=42:"
                f"line_spacing=8:borderw=2:bordercolor=black@0.75:x=120:y=112:enable='between(t,0.08,{title_end:.3f})'",
            ]
        )
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-i", video_path.name, "-vf", ",".join(vf_parts), "-map", "0:v:0", "-an",
            "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", output_path.name,
        ],
        cwd=scene_dir,
    )
    title_path.unlink(missing_ok=True)
    return output_path


def extract_video_keyframe(video_path: Path, output_path: Path) -> Path:
    """Create a deterministic review/thumbnail frame from a generated clip."""
    duration = max(0.1, _media_duration(video_path))
    timestamp = min(max(0.1, duration * 0.35), max(0.1, duration - 0.1))
    _run(
        [
            _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{timestamp:.3f}", "-i", str(video_path.resolve()),
            "-frames:v", "1", "-q:v", "2", str(output_path.resolve()),
        ]
    )
    if not output_path.is_file():
        raise LongAnimateVideoError("Gagal mengambil keyframe dari hasil text-to-video.")
    return output_path


def render_shot_video(shot: AnimateShot, image_path: Path, scene_dir: Path) -> Path:
    _aspect, output_width, output_height = _output_geometry()
    overscan_width = round(output_width * 1.14)
    overscan_height = round(output_height * 1.14)
    frames = max(1, round(shot.duration * 30))
    zoom, x, y = _motion_expression(shot, frames)
    title_path = scene_dir / f"shot_{shot.index:02}.title.txt"
    display_text = _viewer_on_screen_text(shot.on_screen_text)
    if display_text:
        title_path.write_text(display_text + "\n", encoding="utf-8")
    output_path = scene_dir / f"shot_{shot.index:02}.mp4"
    title_end = min(3.8, max(0.45, shot.duration - 0.08))
    vf_parts = [
        f"scale={overscan_width}:{overscan_height}:force_original_aspect_ratio=increase,crop={overscan_width}:{overscan_height}",
        f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s={output_width}x{output_height}:fps=30",
        "eq=brightness='0.006*sin(2*PI*t/7)':eval=frame:contrast=1.025:saturation=1.04:gamma=1.005",
        "unsharp=5:5:0.28:5:5:0.0",
    ]
    if display_text:
        vf_parts.extend(
            [
                f"drawbox=x=86:y=76:w=720:h=142:color=black@0.58:t=fill:enable='between(t,0.08,{title_end:.3f})'",
                f"drawbox=x=86:y=76:w=10:h=142:color=#34D399@0.95:t=fill:enable='between(t,0.08,{title_end:.3f})'",
                "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
                f"textfile='{title_path.name}':reload=0:expansion=none:fontcolor=white:fontsize=42:"
                f"line_spacing=8:borderw=2:bordercolor=black@0.75:x=120:y=112:enable='between(t,0.08,{title_end:.3f})'",
            ]
        )
    vf = ",".join(vf_parts)
    _run(
        [
            _ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-framerate",
            "30",
            "-i",
            image_path.name,
            "-t",
            f"{shot.duration:.3f}",
            "-vf",
            vf,
            "-map",
            "0:v:0",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            output_path.name,
        ],
        cwd=scene_dir,
    )
    title_path.unlink(missing_ok=True)
    return output_path


def assemble_shot_videos(paths: list[Path], shots: list[AnimateShot], scene_dir: Path) -> Path:
    if not paths or len(paths) != len(shots):
        raise ValueError("Shot video tidak lengkap")
    output = scene_dir / "assembled.mp4"
    transition = _transition_seconds()
    if len(paths) == 1 or transition <= 0:
        concat_path = scene_dir / "concat.txt"
        concat_path.write_text("\n".join(f"file '{path.name}'" for path in paths) + "\n", encoding="utf-8")
        _run(
            [
                _ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                "-i", concat_path.name, "-c", "copy", output.name,
            ],
            cwd=scene_dir,
        )
        return output
    command = [_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y"]
    for path in paths:
        command.extend(["-i", path.name])
    filters: list[str] = []
    accumulated = shots[0].duration
    previous = "[0:v]"
    for index in range(1, len(paths)):
        output_label = f"[xf{index}]"
        offset = max(0.001, accumulated - transition)
        transition_name = _xfade_transition_name(shots[index].transition)
        filters.append(
            f"{previous}[{index}:v]xfade=transition={transition_name}:duration={transition:.3f}:offset={offset:.3f}{output_label}"
        )
        previous = output_label
        accumulated += shots[index].duration - transition
    command.extend(
        [
            "-filter_complex", ";".join(filters), "-map", previous, "-an", "-c:v", "libx264", "-preset", "slow",
            "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", output.name,
        ]
    )
    _run(command, cwd=scene_dir)
    return output


def _srt_time(seconds: float) -> str:
    millis = max(0, round(seconds * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def _subtitle_chunks(text: str, max_words: int = 5, max_chars: int = 34) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    for word in text.split():
        proposal = " ".join([*current, word])
        if current and (len(current) >= max_words or len(proposal) > max_chars):
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
        if current and re.search(r"[.!?;:]$", current[-1]) and len(current) >= 3:
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))
    if len(chunks) >= 2 and len(chunks[-1].split()) == 1:
        orphan = chunks.pop()
        if len(f"{chunks[-1]} {orphan}") <= max_chars + 8:
            chunks[-1] = f"{chunks[-1]} {orphan}"
        else:
            previous_words = chunks[-1].split()
            chunks[-1] = " ".join(previous_words[:-1])
            chunks.append(f"{previous_words[-1]} {orphan}")
    return chunks


def _subtitle_force_style(output_aspect: str) -> str:
    """Return a compact safe-area style in libass' 288-unit SRT canvas."""
    # SRT has no PlayRes metadata, so libass interprets FontSize in a virtual
    # 288p canvas and scales it to the output. Values such as 36 become roughly
    # 240 px on a 1920px-tall portrait render and can cover the whole face.
    font_size = 8 if output_aspect == "9:16" else 7
    horizontal_margin = 36
    vertical_margin = 50 if output_aspect == "9:16" else 24
    return (
        f"FontName=DejaVu Sans,FontSize={font_size},Bold=-1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,"
        f"Outline=0.5,Shadow=0.35,Alignment=2,MarginL={horizontal_margin},"
        f"MarginR={horizontal_margin},MarginV={vertical_margin}"
    )


def write_story_subtitles(path: Path, scenes: list[AnimateScene]) -> None:
    cues: list[str] = []
    cursor = 0.0
    cue_index = 1
    for scene in scenes:
        if not scene.narration.strip():
            cursor += scene.duration
            continue
        chunks = _subtitle_chunks(scene.narration)
        total_words = max(1, sum(len(chunk.split()) for chunk in chunks))
        voice_duration = scene.voice_duration or max(0.35, scene.duration - 0.7)
        voice_duration = min(scene.duration, voice_duration)
        local_cursor = cursor + min(0.08, voice_duration / 5)
        narration_end = cursor + max(0.35, voice_duration)
        usable_duration = max(0.35, narration_end - local_cursor)
        for chunk_index, chunk in enumerate(chunks):
            if chunk_index == len(chunks) - 1:
                end = narration_end
            else:
                share = len(chunk.split()) / total_words
                end = min(narration_end, local_cursor + usable_duration * share)
            cue_end = min(narration_end, max(local_cursor + 0.25, end))
            cues.append(
                f"{cue_index}\n{_srt_time(local_cursor)} --> {_srt_time(cue_end)}\n{chunk}\n"
            )
            local_cursor = end
            cue_index += 1
        cursor += scene.duration
    path.write_text("\n".join(cues), encoding="utf-8")


def _thumbnail(
    image_path: Path,
    output_path: Path,
    headline: str,
    *,
    eyebrow: str = "CERITA BARU",
    variation: int = 0,
) -> None:
    """Render one of three materially different YouTube packaging variants."""
    image = cv2.imread(str(image_path.resolve()))
    if image is None:
        return
    source_h, source_w = image.shape[:2]
    scale = max(1280 / max(1, source_w), 720 / max(1, source_h))
    resized = cv2.resize(
        image,
        (max(1280, round(source_w * scale)), max(720, round(source_h * scale))),
        interpolation=cv2.INTER_AREA,
    )
    x0 = max(0, (resized.shape[1] - 1280) // 2)
    y0 = max(0, (resized.shape[0] - 720) // 2)
    image = resized[y0:y0 + 720, x0:x0 + 1280].copy()
    image = cv2.convertScaleAbs(image, alpha=1.08, beta=-7)

    variant = variation % 3
    overlay = image.copy()
    if variant == 0:
        cv2.rectangle(overlay, (0, 0), (770, 720), (3, 9, 10), -1)
        image = cv2.addWeighted(overlay, 0.68, image, 0.32, 0)
        panel = (54, 76, 742, 644)
        accent = (24, 201, 238)
        text_origin = (78, 244)
        max_chars = 18
    elif variant == 1:
        cv2.rectangle(overlay, (0, 372), (1280, 720), (3, 9, 10), -1)
        image = cv2.addWeighted(overlay, 0.73, image, 0.27, 0)
        panel = (52, 402, 1228, 684)
        accent = (82, 225, 126)
        text_origin = (78, 510)
        max_chars = 25
    else:
        cv2.rectangle(overlay, (354, 70), (926, 650), (3, 9, 10), -1)
        image = cv2.addWeighted(overlay, 0.67, image, 0.33, 0)
        panel = (354, 70, 926, 650)
        accent = (238, 190, 37)
        text_origin = (402, 248)
        max_chars = 15

    x1, y1, x2, y2 = panel
    cv2.rectangle(image, (x1, y1), (x2, y2), (232, 245, 242), 3)
    cv2.rectangle(image, (x1, y1), (x2, y1 + 10), accent, -1)
    badge = re.sub(r"[^A-Z0-9 /&-]", "", eyebrow.upper()).strip()[:24] or "CERITA BARU"
    badge_width = min(390, max(220, len(badge) * 15 + 54))
    cv2.rectangle(image, (x1 + 24, y1 + 30), (x1 + 24 + badge_width, y1 + 78), (18, 25, 26), -1)
    cv2.rectangle(image, (x1 + 24, y1 + 30), (x1 + 24 + badge_width, y1 + 78), accent, 2)
    cv2.putText(image, badge, (x1 + 43, y1 + 63), cv2.FONT_HERSHEY_DUPLEX, 0.68, (250, 252, 251), 2, cv2.LINE_AA)

    words = headline.upper().split()
    lines: list[str] = []
    current = ""
    for word in words:
        proposal = f"{current} {word}".strip()
        if len(proposal) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = proposal
    if current:
        lines.append(current)
    font_scale = 1.38 if variant != 2 else 1.18
    line_gap = 72 if variant != 2 else 66
    for index, line in enumerate(lines[:3]):
        origin = (text_origin[0], text_origin[1] + index * line_gap)
        cv2.putText(
            image,
            line,
            (origin[0] + 4, origin[1] + 5),
            cv2.FONT_HERSHEY_DUPLEX,
            font_scale,
            (0, 0, 0),
            7,
            cv2.LINE_AA,
        )
        cv2.putText(
            image,
            line,
            origin,
            cv2.FONT_HERSHEY_DUPLEX,
            font_scale,
            (247, 251, 249),
            3,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(output_path.resolve()), image, [cv2.IMWRITE_JPEG_QUALITY, 92])


def final_video_qc(
    path: Path,
    *,
    target_duration: float,
    width: int,
    height: int,
    cut_points: list[float],
) -> dict[str, object]:
    actual_duration = _media_duration(path)
    failures: list[str] = []
    if abs(actual_duration - target_duration) > 0.09:
        failures.append(f"duration_mismatch:{actual_duration:.3f}")
    probe = subprocess.run(
        [_ffmpeg_path(), "-hide_banner", "-i", str(path.resolve())],
        text=True,
        capture_output=True,
    )
    detail = f"{probe.stdout}\n{probe.stderr}"
    if f"{width}x{height}" not in detail:
        failures.append("wrong_resolution")
    if "48000 Hz" not in detail:
        failures.append("audio_not_48khz")
    black_samples: list[float] = []
    blank_samples: list[bool] = []
    capture = cv2.VideoCapture(str(path.resolve()))
    measured_fps = 0.0
    if capture.isOpened():
        measured_fps = capture.get(cv2.CAP_PROP_FPS)
        sample_times = [0.0, max(0.0, target_duration - 0.05)]
        for point in cut_points:
            sample_times.extend((max(0.0, point - 0.04), point, min(target_duration - 0.01, point + 0.04)))
        for timestamp in sample_times:
            capture.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)
            ok, frame = capture.read()
            if not ok or frame is None or not frame.size:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            black_ratio = float(np.mean(gray < 6))
            black_samples.append(black_ratio)
            blank_samples.append(float(np.mean(gray)) < 2.5 and float(np.std(gray)) < 2.5)
        capture.release()
    if any(blank_samples):
        failures.append("black_frame_near_cut")
    result = {
        "passed": not failures,
        "target_duration": round(target_duration, 3),
        "actual_duration": round(actual_duration, 3),
        "resolution": f"{width}x{height}",
        "fps": measured_fps,
        "audio_sample_rate": 48000,
        "max_black_pixel_ratio_near_cuts": round(max(black_samples, default=0.0), 4),
        "failures": failures,
    }
    if failures:
        raise RuntimeError(f"Final QC Long Animate gagal: {', '.join(failures)}")
    return result


def _slug(value: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return clean[:52] or "cerita-animasi"


@contextmanager
def animate_work_directory(output_root: Path, script: str) -> Generator[tuple[Path, Path, Path], None, None]:
    """Keep partial render assets by default so a failed long job remains diagnosable."""
    work_dir = output_root / _slug(script.splitlines()[0] if script.splitlines() else "long-animate")
    if horror_cinema.selected(script):
        work_dir=work_dir.with_name(work_dir.name+'-'+hashlib.sha256(script.encode()).hexdigest()[:12])
    clips_dir = work_dir / "clips"
    scene_dir = work_dir / "animate_scenes"
    clips_dir.mkdir(parents=True, exist_ok=True)
    scene_dir.mkdir(parents=True, exist_ok=True)

    cleanup_on_error = _env_bool("LONG_ANIMATE_CLEANUP_ON_ERROR", False) and not horror_cinema.selected(script)

    try:
        yield work_dir, clips_dir, scene_dir
    except Exception:
        if cleanup_on_error:
            _logger.warning(f"Cleanup work directory on error: {work_dir}")
            shutil.rmtree(work_dir, ignore_errors=True)
        else:
            _logger.warning(f"Preserving partial render assets after error: {work_dir}")
        global _FACE_DETECTOR
        _FACE_DETECTOR = None
        raise


def _synthesize_and_trim_scene(
    scene: AnimateScene,
    scene_dir: Path,
    cache_horror: bool = False,
) -> tuple[AnimateScene, Path, float]:
    """Worker function untuk parallel TTS synthesis dan trimming."""
    if cache_horror:
        cached=horror_cinema.cached_voice(scene,scene_dir)
        if cached:return cached
    voice_path, scene.voice_provider = synthesize_narration(scene, scene_dir)
    if (
        scene.narration.strip()
        and not scene.voice_provider.startswith("edge_neural")
        and _env_bool("LONG_ANIMATE_TTS_STRICT", True)
        and not _env_bool("LONG_ANIMATE_ALLOW_ROBOTIC_TTS_FALLBACK", False)
    ):
        raise RuntimeError(
            f"TTS neural scene {scene.index} gagal; fallback suara robotik "
            "ditolak agar hasil tidak diteruskan sebagai video siap review."
        )
    trimmed = trim_voice_silence(scene, voice_path, scene_dir)
    voice_duration = _media_duration(trimmed) if scene.narration.strip() else 0.0
    if cache_horror:horror_cinema.save_voice(scene,scene_dir,trimmed,voice_duration)
    _logger.debug(f"✓ TTS scene {scene.index}: {voice_duration:.2f}s")
    return scene, trimmed, voice_duration


def _write_motion_director_plans(storyboard: AnimateStoryboard, scene_dir: Path, logger) -> None:
    """Tulis rencana gerak Intelligent Scene & Motion Director (opt-in, tidak mengubah render)."""
    import scene_motion_director as motion_director
    folder = scene_dir / "motion_director"
    folder.mkdir(parents=True, exist_ok=True)
    written = 0
    for scene in storyboard.scenes:
        try:
            analysis = motion_director.analyze_scene(
                narration=scene.narration, scene_id=f"scene_{scene.index:02}")
            duration = max(1.0, float(scene.duration or scene.duration_hint or 5.0))
            plan = motion_director.plan_motion(analysis, duration=duration)
            errors = motion_director.validate_plan(plan)
            if errors:
                logger.warning("Motion plan scene %s dilewati: %s", scene.index, "; ".join(errors[:3]))
                continue
            (folder / f"scene_{scene.index:02}.motion.json").write_text(plan.to_json(), encoding="utf-8")
            written += 1
        except Exception as exc:  # planning tidak boleh menggagalkan render
            logger.warning("Motion director scene %s gagal: %s", scene.index, exc)
    logger.info("Motion director: %s rencana gerak ditulis ke %s", written, folder)


def render_long_animate(
    script: str, output_root: Path, ai_config: AIConfig, *, video_quality: str = 'high',
    required_hashtags: list[str] | None = None, burn_subtitles: bool = True,
    subtitle_style: str | None = None, progress: ProgressCallback | None = None,
) -> tuple[Path, dict[str, object]]:
    selected=horror_cinema.selected(script)
    with horror_cinema.context(selected), output_aspect_ratio('16:9' if selected else _output_geometry()[0]):
        if selected:horror_cinema.local_planner(ai_config)
        return _render_long_animate(script,output_root,ai_config,video_quality=video_quality,
            required_hashtags=required_hashtags,burn_subtitles=burn_subtitles,
            subtitle_style=subtitle_style,progress=progress)


def _render_long_animate(
    script: str,
    output_root: Path,
    ai_config: AIConfig,
    *,
    video_quality: str = "high",
    required_hashtags: list[str] | None = None,
    burn_subtitles: bool = True,
    subtitle_style: str | None = None,
    progress: ProgressCallback | None = None,
) -> tuple[Path, dict[str, object]]:
    progress = progress or (lambda *_args: None)
    logger = _logger
    metrics = RenderMetrics()
    start_time = time.time()
    requested_target_duration = 600.0 if horror_cinema.active() else prompt_requested_duration_seconds(
        script,
        _target_duration_seconds(),
    )

    logger.info(f"Starting Long Animate render for: {script[:100]}")
    render_engine = os.environ.get('LONG_ANIMATE_RENDER_ENGINE', 'motlab').strip().casefold()
    if render_engine not in {'motlab', 'remotion', 'ffmpeg'}:
        raise LongAnimateVideoError('LONG_ANIMATE_RENDER_ENGINE harus motlab, remotion atau ffmpeg.')
    if render_engine == 'motlab':
        try:
            require_motlab_runtime()
        except MotlabRenderError as exc:
            raise LongAnimateVideoError(str(exc)) from exc
    require_motion_video_provider()
    if _video_provider() == 'free_hybrid' and ai_config.enabled:
        if urlparse(ai_config.base_url).hostname not in {'127.0.0.1', 'localhost', '::1', 'host.docker.internal'}:
            raise LongAnimateVideoError('free_hybrid requires a local LLM or disabled AI; paid remote planning is not allowed')
    direct_text_video = _video_provider() == "hypit"
    if not direct_text_video:
        require_real_image_provider()

    with animate_work_directory(output_root, script) as (work_dir, clips_dir, scene_dir):
        progress(8, "selection", "Mengembangkan jalan cerita menjadi beat drama dan naskah dubbing")
        if horror_cinema.active():
            production_script,outline_expansion=horror_cinema.prepared_script(script,work_dir,ai_config,expand_story_outline)
        else:
            production_script, outline_expansion = expand_story_outline(
                script,ai_config,target_duration=requested_target_duration)
        (work_dir / "story_outline.txt").write_text(script.strip() + "\n", encoding="utf-8")
        (work_dir / "production_script.txt").write_text(
            production_script.strip() + "\n",
            encoding="utf-8",
        )

        # Internal semantic scene direction. This is not a user-facing
        # storyboard gate; it compiles the prompt directly into model requests.
        logger.info("Compiling direct semantic video plan")
        progress(18, "selection", "Menyusun prompt text-to-video yang selaras dengan setiap scene")
        sb_start = time.time()
        storyboard = build_storyboard(production_script, ai_config)
        if horror_cinema.active():storyboard=horror_cinema.direct(storyboard)
        if direct_text_video:
            storyboard = _coalesce_short_direct_plan(
                storyboard,
                target_duration=requested_target_duration,
                user_prompt=script,
            )
        hypit_script_path = write_hypit_script(
            storyboard,
            work_dir / "story.hypit.svml",
        )
        write_story_article(storyboard, work_dir / "story.article.md")
        if _env_bool("LONG_ANIMATE_MOTION_DIRECTOR", False):
            _write_motion_director_plans(storyboard, scene_dir, logger)
        metrics.storyboard_time = time.time() - sb_start
        logger.info(f"✓ Direct video plan ready: {len(storyboard.scenes)} scenes in {metrics.storyboard_time:.1f}s")

        if not storyboard.scenes:
            raise RuntimeError("Prompt belum menghasilkan scene video yang bermakna.")

        # TTS Synthesis (PARALLEL)
        logger.info("Synthesizing narration with parallel workers")
        progress(24, "transcript", "Membuat seluruh TTS dan mengukur timing narasi asli")
        tts_start = time.time()

        trimmed_voice_paths: list[Path | None] = [None] * len(storyboard.scenes)
        measured_voice_durations: list[float] = [0.0] * len(storyboard.scenes)
        try:
            requested_tts_workers = int(os.environ.get("LONG_ANIMATE_TTS_WORKERS", "2"))
        except ValueError:
            requested_tts_workers = 2
        max_workers = min(
            len(storyboard.scenes),
            max(1, min(4, requested_tts_workers, os.cpu_count() or 1)),
        )
        metrics.tts_parallel_workers = max_workers

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_synthesize_and_trim_scene, scene, scene_dir,
                    **(dict(cache_horror=True) if horror_cinema.active() else {})): idx
                for idx, scene in enumerate(storyboard.scenes)
            }
            for future in as_completed(futures):
                result_index = futures[future]
                _scene, trimmed_path, voice_duration = future.result()
                trimmed_voice_paths[result_index] = trimmed_path
                measured_voice_durations[result_index] = voice_duration

        metrics.tts_time = time.time() - tts_start
        logger.info(f"✓ TTS complete: {len(storyboard.scenes)} scenes in {metrics.tts_time:.1f}s ({max_workers} workers)")

        target_duration = horror_cinema.measured_timing(measured_voice_durations) if horror_cinema.active() else (
            requested_target_duration
            if direct_text_video and requested_target_duration <= 30
            else _effective_timeline_duration(
                storyboard.scenes,
                measured_voice_durations,
                requested_target_duration,
            )
        )
        if target_duration != requested_target_duration:
            logger.warning(
                "Timeline disesuaikan dari %.3fs menjadi %.3fs agar tempo narasi tetap natural dan tegas",
                requested_target_duration,
                target_duration,
            )
        allocate_scene_durations(storyboard.scenes, measured_voice_durations, target_duration)
        fitted_voice_paths = [
            fit_voice_to_scene(scene, voice_path, scene_dir)
            for scene, voice_path in zip(storyboard.scenes, trimmed_voice_paths)
            if voice_path is not None
        ]
        if len(fitted_voice_paths) != len(storyboard.scenes):
            raise RuntimeError("Hasil TTS tidak lengkap; render dihentikan agar urutan narasi tidak rusak.")
        narration_track = concatenate_voice_track(fitted_voice_paths, scene_dir, target_duration)
        shots = plan_storyboard_shots(storyboard)
        (work_dir / "video_plan.json").write_text(
            json.dumps(
                {
                    **asdict(storyboard),
                    "target_duration": target_duration,
                    "shots": [asdict(shot) for shot in shots],
                    "source_script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
                    "production_script_sha256": hashlib.sha256(
                        production_script.encode("utf-8")
                    ).hexdigest(),
                    "outline_expansion": outline_expansion,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        progress(
            32,
            "selection",
            f"Timeline {target_duration:.3f} detik dan {len(shots)} shot siap; memulai produksi visual",
        )

        # Direct video generation (or the legacy compatibility path).
        logger.info("Generating prompt-aligned visual clips")
        visual_start = time.time()
        shot_paths: list[Path] = []
        shot_image_paths: list[Path] = []
        remotion_assets: list[Path] = []
        style_reference: Path | None = None
        character_reference: Path | None = None
        chapter_audits: list[dict[str, object]] = []

        for shot_index, shot in enumerate(shots, start=1):
            progress(
                32 + round(((shot_index - 1) / len(shots)) * 48),
                "render",
                (
                    f"Menghasilkan text-to-video shot {shot_index}/{len(shots)} melalui Hypit"
                    if direct_text_video
                    else f"Membuat dan memeriksa visual shot {shot_index}/{len(shots)}"
                ),
            )
            reference_moment = _compiled_visible_moment(shot.visual_prompt) or _single_visible_moment(shot.visual_prompt)
            image_path = scene_dir / f"shot_{shot.index:02}.png"
            motion_start = time.time()
            if direct_text_video:
                shot.image_provider = "not_used_direct_text_to_video"
                shot.qa_attempts = 1
                shot.qa_score = scene_visual_semantic_score(
                    shot.narration,
                    _focused_video_generation_prompt(shot),
                )
                motion_source = generate_motion_video(shot, None, scene_dir)
                if motion_source is None:
                    raise LongAnimateVideoError("Provider Hypit tidak mengembalikan clip text-to-video.")
                extract_video_keyframe(motion_source, image_path)
                elapsed = time.time() - motion_start
                logger.info(
                    "✓ Direct T2V shot %s/%s: %.1fs (%s)",
                    shot_index,
                    len(shots),
                    elapsed,
                    shot.motion_provider,
                )
            else:
                approved_keyframe = _resolve_storyboard_keyframe(shot.keyframe_file)
                img_attempt_start = time.time()
                if approved_keyframe is not None:
                    if not horror_cinema.active():shutil.copy2(approved_keyframe, image_path)
                    shot.image_provider = "approved_storyboard_keyframe"
                    shot.qa_attempts = 1
                    shot.qa_score = 1.0
                elif not horror_cinema.active():
                    shot.image_provider = generate_shot_image_with_qa(
                        shot,
                        image_path,
                        storyboard.art_bible,
                        style_reference=style_reference,
                        character_reference=character_reference,
                    )
                if horror_cinema.active():
                    shot.image_provider=horror_cinema.checked_image(shot,image_path,storyboard.art_bible,
                        reference=character_reference or style_reference,approved_source=approved_keyframe,
                        progress=lambda message:progress(32+round((shot_index-1)/len(shots)*48),'visual_qc',message))
                if style_reference is None:
                    style_reference = image_path
                if character_reference is None and (
                    _visible_people_count(reference_moment, shot.narration) == 1
                    or _has_any(reference_moment, _NONHUMAN_CHARACTER_TERMS)
                ):
                    character_reference = image_path
                elapsed = time.time() - img_attempt_start
                metrics.image_gen_time += elapsed
                retries_used = shot.qa_attempts - 1
                metrics.image_retry_count += retries_used
                logger.info(f"✓ Shot {shot_index}/{len(shots)}: {elapsed:.1f}s ({retries_used} retries, {shot.image_provider})")
                if approved_keyframe is not None and not horror_cinema.active():
                    shot.motion_provider = "approved_keyframe_scene_cinema"
                    motion_source = _render_storyboard_character_motion(shot, image_path, scene_dir)
                else:
                    motion_source = generate_motion_video(shot, image_path, scene_dir,
                        **(dict(progress=lambda message:progress(32+round((shot_index-1)/len(shots)*48),'visual_qc',message))
                           if horror_cinema.active() else {}))
            metrics.motion_gen_time += time.time() - motion_start
            remotion_assets.append(motion_source or image_path)
            if render_engine == "ffmpeg":
                shot_path = (
                    render_motion_shot_video(shot, motion_source, scene_dir)
                    if motion_source is not None
                    else render_shot_video(shot, image_path, scene_dir)
                )
                shot_paths.append(shot_path)
            shot_image_paths.append(image_path)
            source_scene = storyboard.scenes[shot.scene_index - 1]
            if not source_scene.image_provider:
                source_scene.image_provider = shot.image_provider
            source_scene.qa_attempts = max(source_scene.qa_attempts, shot.qa_attempts)
            source_scene.qa_score = min(source_scene.qa_score or 1.0, shot.qa_score)
            chapter_audits.append(
                {
                    "part": shot.index,
                    "scene": shot.scene_index,
                    "shot": shot.shot_index,
                    "hook": shot.title,
                    "pov": shot.on_screen_text,
                    "core_message": shot.narration[:180],
                    "content_timed_editing": True,
                    "camera_motion": shot.camera_motion,
                    "framing": shot.framing,
                    "subject_placement": shot.subject_placement,
                    "camera_angle": shot.camera_angle,
                    "color_mood": shot.color_mood,
                    "visible_moment": reference_moment,
                    "generation_prompt_sha256": hashlib.sha256(
                        (
                            _focused_video_generation_prompt(shot)
                            if direct_text_video
                            else _focused_image_generation_prompt(shot)
                        ).encode("utf-8")
                    ).hexdigest(),
                    "image_provider": shot.image_provider,
                    "motion_provider": shot.motion_provider,
                    "voice_gender": source_scene.voice_gender,
                    "voice_name": source_scene.voice_name,
                    "vision_qa_attempts": shot.qa_attempts,
                    "vision_qa_score": round(shot.qa_score, 3),
                    "vision_qa_notes": shot.qa_reasons,
                }
            )

        logger.info(
            "✓ Visual generation complete: %.1fs total (image %.1fs, motion %.1fs, %s retries)",
            time.time() - visual_start,
            metrics.image_gen_time,
            metrics.motion_gen_time,
            metrics.image_retry_count,
        )

        progress(82, "render", "Menggabungkan shot tanpa fade hitam atau padding audio antar-scene")
        remotion_manifest_path: Path | None = None
        motlab_project_path: Path | None = None
        if render_engine in {"motlab", "remotion"}:
            try:
                renderer = render_story_with_motlab if render_engine == "motlab" else render_story_with_remotion
                assembled, renderer_manifest_path = renderer(
                    storyboard=storyboard,
                    shots=shots,
                    assets=remotion_assets,
                    work_dir=work_dir,
                    scene_dir=scene_dir,
                    output_path=scene_dir / f"assembled-{render_engine}.mp4",
                    width=_output_geometry()[1],
                    height=_output_geometry()[2],
                    duration=target_duration,
                    transition_seconds=_transition_seconds(),
                    video_quality=video_quality,
                    burn_subtitles=burn_subtitles,
                    progress=progress,
                )
                if render_engine == "motlab":
                    motlab_project_path = renderer_manifest_path
                else:
                    remotion_manifest_path = renderer_manifest_path
            except (RemotionRenderError, MotlabRenderError) as exc:
                raise LongAnimateVideoError(str(exc)) from exc
        else:
            assembled = assemble_shot_videos(shot_paths, shots, scene_dir)

        base_name = f"long_animate_{_slug(storyboard.title)}"
        write_story_article(storyboard, clips_dir / f"{base_name}_article.md")
        output_path = clips_dir / f"{base_name}.mp4"
        srt_path = clips_dir / f"{base_name}.srt"
        write_story_subtitles(srt_path, storyboard.scenes)
        output_aspect, output_width, output_height = _output_geometry()
        subtitles = burn_subtitles
        ffmpeg_subtitles = (
            burn_subtitles
            and render_engine == "ffmpeg"
            and _supports_filter("subtitles")
        )
        drawtext = render_engine == "ffmpeg" and _supports_filter("drawtext")
        vf_parts = [
            "eq=contrast=1.02:saturation=1.04",
            f"tpad=stop_mode=clone:stop_duration=2,trim=duration={target_duration:.3f},setpts=PTS-STARTPTS",
        ]
        if horror_cinema.active():
            vf_parts=["eq=contrast=1.02:saturation=1.00",f'trim=duration={target_duration:.3f},setpts=PTS-STARTPTS']
        if ffmpeg_subtitles and any(scene.narration.strip() for scene in storyboard.scenes):
            vf_parts.append(
                f"subtitles='{srt_path.name}':original_size={output_width}x{output_height}:"
                f"force_style='{subtitle_style or _subtitle_force_style(output_aspect)}'"
            )
        if drawtext:
            vf_parts.append(
                watermark_filter("vertical_short" if output_height > output_width else "landscape_compilation")
            )
        duration = target_duration
        cut_points: list[float] = []
        cut_cursor = 0.0
        transition_seconds = _transition_seconds()
        for shot in shots[:-1]:
            cut_cursor += shot.duration - transition_seconds
            cut_points.append(cut_cursor)
        story_music = _select_story_music(storyboard)
        story_sound_cues = _plan_story_sound_cues(
            storyboard,
            shots,
            transition_seconds=transition_seconds,
        )
        if horror_cinema.active():
            story_music,story_sound_cues=horror_cinema.soundscape(storyboard,shots,scene_dir,duration,transition_seconds)
        audio_inputs: list[str] = []
        next_audio_input = 2
        music_input_index: int | None = None
        if story_music is not None:
            music_input_index = next_audio_input
            audio_inputs.extend(["-stream_loop", "-1", "-i", str(story_music.path.resolve())])
            next_audio_input += 1
        cue_input_indices: list[int] = []
        for cue in story_sound_cues:
            cue_input_indices.append(next_audio_input)
            audio_inputs.extend(["-i", str(cue.asset.path.resolve())])
            next_audio_input += 1
        audio_filter = _story_audio_filter(
            duration=duration,
            music_input_index=music_input_index,
            cues=story_sound_cues,
            cue_input_indices=cue_input_indices,
        )
        quality_crf = {"standard": "19", "high": "16", "max": "14"}.get(video_quality, "16")

        # Timing: Final composite
        composite_start = time.time()
        _run(
            [
            _ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(assembled.resolve()),
            "-i",
            str(narration_track.resolve()),
            *audio_inputs,
            "-filter_complex",
            audio_filter,
            "-vf",
            ",".join(vf_parts),
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            quality_crf,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-t",
            f"{duration:.3f}",
            str(output_path.resolve()),
            ],
            cwd=clips_dir,
        )

        metrics.composite_time = time.time() - composite_start
        logger.info(f"✓ Composite complete: {metrics.composite_time:.1f}s")

        # Timing: Final QC
        qc_start = time.time()
        final_qc = final_video_qc(
            output_path,
            target_duration=target_duration,
            width=output_width,
            height=output_height,
            cut_points=cut_points,
        )
        metrics.qc_time = time.time() - qc_start
        logger.info(f"✓ QC complete: {metrics.qc_time:.1f}s")
        progress(92, "finalize", "Membuat thumbnail, chapter, dan audit YouTube Long Animate")
        thumb_path = clips_dir / f"{base_name}_thumb.jpg"
        thumb_b_path = clips_dir / f"{base_name}_thumb_b.jpg"
        thumb_c_path = clips_dir / f"{base_name}_thumb_c.jpg"
        _thumbnail(shot_image_paths[0], thumb_path, storyboard.hook or storyboard.title, eyebrow="CERITA BARU", variation=0)
        _thumbnail(shot_image_paths[0], thumb_b_path, storyboard.core_message or storyboard.title, eyebrow="INTI CERITA", variation=1)
        _thumbnail(shot_image_paths[0], thumb_c_path, storyboard.title, eyebrow="WAJIB TAHU", variation=2)
        prompt_path = clips_dir / f"{base_name}_thumb.txt"
        prompt_path.write_text(
            "STRATEGI: custom_long_form_upload\n"
            f"HOOK: {storyboard.hook}\n"
            f"ART BIBLE: {storyboard.art_bible}\n"
            "Gunakan visual scene pertama; pertahankan janji cerita, kontras tinggi, maksimal 4 kata utama, tanpa clickbait menyesatkan.\n",
            encoding="utf-8",
        )
        tags = [tag.strip().lstrip("#") for tag in (required_hashtags or []) if tag.strip()]
        stock_attributions = [
            {
                "shot": shot.index,
                "provider": "Wikimedia Commons",
                "creator": shot.motion_creator,
                "license": shot.motion_license,
                "license_url": shot.motion_license_url,
                "source_page": shot.motion_source_page,
            }
            for shot in shots
            if shot.motion_provider == "free_stock:wikimedia_commons"
        ]
        credit_lines = [
            f"Shot {item['shot']}: {item['creator']} — {item['license']} — {item['source_page']}"
            for item in stock_attributions
        ]
        caption_path = clips_dir / f"{base_name}_caption.txt"
        caption_path.write_text(
            f"{storyboard.hook}\n\n{storyboard.core_message}\n\n"
            + " ".join(f"#{tag}" for tag in tags[:6] if tag.casefold() != "shorts")
            + ("\n\nKredit visual gratis:\n" + "\n".join(credit_lines) if credit_lines else "")
            + "\n",
            encoding="utf-8",
        )
        credits_path = clips_dir / f"{base_name}_credits.txt"
        credits_path.write_text(
            ("\n".join(credit_lines) + "\n") if credit_lines else "Tidak ada stock pihak ketiga.\n",
            encoding="utf-8",
        )
        parts = [
            {
                "index": scene.index,
                "title": scene.title,
                "duration": round(scene.duration, 3),
                "narrative_role": scene.narrative_role,
            }
            for scene in storyboard.scenes
        ]
        base_render_score = min(
            96,
            82
            + min(6, len(shots))
            + (3 if all(scene.voice_provider != "silent_fallback_review_required" for scene in storyboard.scenes) else 0)
            + (3 if final_qc["passed"] else 0),
        )
        narration_audit = narration_quality_audit(
            storyboard.scenes,
            requested_duration=requested_target_duration,
            effective_duration=target_duration,
        )
        score = min(base_render_score, int(narration_audit["score"]))
        max_speech_tempo = max((scene.speech_tempo for scene in storyboard.scenes), default=1.0)
        timing_weaknesses = list(narration_audit["issues"])
        timing_weaknesses.extend(
            [f"Narasi padat membutuhkan percepatan TTS hingga {max_speech_tempo:.2f}x; ringkas NARASI bila ingin tempo lebih santai."]
            if max_speech_tempo > 1.35
            else []
        )
        real_image_provider_passed = bool(
            direct_text_video
            or (
                shots
                and all(
                    shot.image_provider not in {"", "unknown", "fendy_local_story_art"}
                    for shot in shots
                )
            )
        )
        if not real_image_provider_passed:
            timing_weaknesses.append(
                "Visual memakai placeholder prosedural; hasil wajib dirender ulang dengan provider gambar realistis."
            )
        free_stock_shot_count = sum(
            shot.motion_provider == "free_stock:wikimedia_commons" for shot in shots
        )
        camera_only_shot_count = sum(
            shot.motion_provider in {
                "local_z_image_cinematic",
                "approved_keyframe_scene_cinema",
            }
            for shot in shots
        )
        direct_video_shot_count = sum(
            shot.motion_provider.startswith("hypit:") for shot in shots
        )
        local_neural_shot_count = sum(
            shot.motion_provider == 'local_free_sdxl_controlnet_wan_vace_opencv' for shot in shots)
        local_motion_director_count = sum(
            shot.motion_provider == 'local_motion_director' for shot in shots)
        has_subject_motion = (free_stock_shot_count > 0 or direct_video_shot_count > 0
                              or local_motion_director_count > 0
                              or bool(shots and local_neural_shot_count==len(shots)))
        if camera_only_shot_count:
            timing_weaknesses.append(
                f"{camera_only_shot_count}/{len(shots)} shot memakai gambar diam dengan gerak kamera pan/zoom; "
                "orang dan objek di dalam gambar tidak dianimasikan."
            )
        narrative_roles = [scene.narrative_role for scene in storyboard.scenes]
        # Owner-approved cron recipe deliberately uses illustrated scenes and
        # camera movement. Keep this separate from the manual cinema product's
        # subject-motion requirement, and never claim that people are animated.
        from cron_life_story import illustrated_recipe_allowed
        cron_illustrated_story = illustrated_recipe_allowed(
            os.environ.get('CLIPFORGE_CRON_LIFE_STORY') == 'true',
            output_aspect, duration, storyboard.scenes, camera_only_shot_count)
        animate_quality_gate_passed = bool(
            len(storyboard.scenes) >= (1 if direct_text_video else 3)
            and score >= 84
            and final_qc.get("passed")
            and real_image_provider_passed
            and (has_subject_motion or cron_illustrated_story)
            and narrative_roles
            and (
                narrative_roles == ["cold_open_payoff"]
                if direct_text_video and len(storyboard.scenes) == 1
                else narrative_roles[0] == "cold_open" and narrative_roles[-1] == "payoff_conclusion"
            )
            and bool(narration_audit["passed"])
            and all(
                scene.voice_provider != "silent_fallback_review_required"
                for scene in storyboard.scenes
            )
        )
        animate_growth_readiness = {
            "version": 2,
            "experiment_name": "5k_long_form_growth",
            "target_views": 5000,
            "target_subscribers": 20,
            "target_subscribers_per_1000_views": 4.0,
            "stretch_target_views": 10000,
            "review_checkpoints": [100, 500, 1000, 5000],
            "quality_gate_passed": animate_quality_gate_passed,
            "status": (
                "ready_to_test"
                if animate_quality_gate_passed
                else "revise_story_before_publishing"
            ),
            "next_action": (
                "Review Private, cocokkan promise judul-thumbnail dengan cold-open, lalu uji packaging native YouTube."
                if animate_quality_gate_passed
                else "Perbaiki cold-open, payoff, voice, atau final QC sebelum publikasi."
            ),
            "measure_after_publish": [
                "home_and_suggested_ctr",
                "first_30_second_retention",
                "average_view_duration",
                "audience_retention_dips_and_spikes",
                "end_screen_click_rate",
                "subscribers_gained",
                "returning_viewers",
            ],
            "stability_definition": {
                "window": "last_5_comparable_publications",
                "success_rule": "at_least_3_reach_5000_views_and_20_subscribers",
                "comparison_baseline": "rolling_median_last_10_same_format_and_series",
            },
            "guarantee": False,
        }
        sidecar: dict[str, object] = {
        "index": 1,
        "start": 0.0,
        "end": round(duration, 3),
        "duration": round(duration, 3),
        "score": score,
        "title": storyboard.title,
        "reason": f"Generator Cerita {target_duration:g} detik dengan {len(storyboard.scenes)} scene dan {len(shots)} shot dari jalan cerita pengguna.",
        "text": production_script,
        "story_outline": script,
        "outline_expansion": outline_expansion,
        "hook": storyboard.hook,
        "pov": "Narasi orisinal pengguna divisualkan menjadi scene yang saling melanjutkan.",
        "core_message": storyboard.core_message,
        "fyp_label": (
            "Sangat kuat"
            if score >= 88
            else "Kuat"
            if score >= 78
            else "Perlu revisi"
        ),
        "strengths": [
            (
                "Prompt dikompilasi langsung menjadi clip bergerak, bukan slideshow keyframe."
                if direct_text_video
                else "Naskah menjadi alur scene utuh, bukan slideshow acak."
            ),
            "Art bible menjaga kesinambungan visual antar-scene.",
            (
                "Narasi, footage bergerak, subtitle, dan musik tersinkron."
                if has_subject_motion
                else "Narasi, gerak kamera, subtitle, dan musik tersinkron."
            ),
            "Vision QA memeriksa style, karakter, wajah tambahan, ketajaman, dan frame kosong.",
        ],
        "weaknesses": timing_weaknesses,
        "improvement_ideas": [
            "Uji tiga variasi title-thumbnail melalui fitur A/B YouTube setelah upload Private.",
        ],
        "applied_edits": [
            "Prompt dikompilasi menjadi Script Surface dan request TextVideo Hypit berbasis scene semantik.",
            "Setiap unit narasi memiliki prompt temporal, animation direction, continuity anchor, kamera, dan transisi sendiri.",
            (
                "Prompt pendek sampai 30 detik dipertahankan sebagai satu clip utuh agar aksi tidak terpecah."
                if direct_text_video and target_duration <= 30
                else "Scene kompleks dipecah menjadi shot yang tetap mewarisi karakter, pakaian, lokasi, dan waktu."
            ),
            f"Voice-over pria/wanita dipilih otomatis dari karakter utama scene; durasi TTS menentukan timeline tepat {target_duration:g} detik.",
            "Voice-over dibersihkan dua sisi, di-de-ess, dikompresi ringan, lalu musik memakai sidechain ducking.",
            (
                "Motlab merakit footage/keyframe dengan kamera terarah, reveal visual, dan caption stabil pada timeline narasi."
                if render_engine == "motlab"
                else
                "Clip text-to-video dirakit Remotion dengan overlay dan caption frasa stabil tanpa active-word flicker."
                if direct_text_video
                else "Setiap keyframe/footage dirakit Remotion dengan gerak kamera scene-aware, overlay, dan caption stabil."
                if render_engine == "remotion"
                else "Setiap keyframe lokal diberi gerak kamera 2.5D scene-aware sesuai framing dan arah kamera."
            ),
            f"Subtitle bertimestamp dan audio AAC 48 kHz digabungkan ke master {output_aspect}.",
            "Thumbnail long-form dan chapter YouTube dibuat otomatis.",
        ],
        "key_point_score": int(narration_audit["score"]),
        "loop_score": 70,
        "boundary_quality": (
            "payoff_tuntas"
            if narration_audit["passed"]
            else "isi_belum_layak"
        ),
        "mode": "long_animate",
        "production_model": "codex_story_drama_director_v1",
        "horror_cinema": horror_cinema.capabilities() if horror_cinema.active() else None,
        "output_format": "portrait_short" if output_aspect == "9:16" else "landscape_compilation",
        "aspect_ratio": output_aspect,
        "output_resolution": f"{output_width}x{output_height}",
        "enhanced_edit": True,
        "thumbnail_strategy": "custom_long_form_upload",
        "thumbnail_variants": [
            {
                "id": "A",
                "angle": "cold_open_emotion",
                "filename": thumb_path.name,
                "headline": storyboard.hook or storyboard.title,
            },
            {
                "id": "B",
                "angle": "core_message_proof",
                "filename": thumb_b_path.name,
                "headline": storyboard.core_message or storyboard.title,
            },
            {
                "id": "C",
                "angle": "title_curiosity",
                "filename": thumb_c_path.name,
                "headline": storyboard.title,
            },
        ],
        "video_plan_path": "video_plan.json",
        "hypit_script_path": hypit_script_path.name,
        "story_article_path": f"{base_name}_article.md",
        "remotion_manifest_path": (
            remotion_manifest_path.name if remotion_manifest_path else None
        ),
        "motlab_project_path": str(motlab_project_path.relative_to(work_dir)) if motlab_project_path else None,
        "channel_watermark": {
            "enabled": render_engine in {"motlab", "remotion"} or drawtext,
            "text": "RYUUNDY",
            **watermark_metadata("vertical_short" if output_height > output_width else "landscape_compilation"),
        },
        "narrative_authoring": {
            "engine": "hypit_script_surface",
            "schema": "@hypit/script@1",
            "timing": "semantic_scene_anchors_projected_to_measured_tts",
            "source": hypit_script_path.name,
            "validated_by_hypit_cli": True,
        },
        "motion_design": {
            "renderer": render_engine,
            "policy_version": 1,
            "timeline_source": "measured_tts",
            "deterministic_per_frame": True,
            "transition_grammar": "motivated_cut_and_overlapping_cross_dissolve",
            "kinetic_typography": "settled_spring_titles_and_stable_phrase_captions" if render_engine == "motlab"
                else "word_stagger_titles_and_stable_phrase_captions",
            "reference_policy": "motion_grammar_only_no_third_party_assets_or_branding",
        },
        "render_experiment": story_render_experiment(render_engine, output_width, output_height, burn_subtitles),
        "scene_assets_directory": "animate_scenes",
        "art_bible": storyboard.art_bible,
        "character_bible": storyboard.character_bible,
        "location_bible": storyboard.location_bible,
        "director_bible": storyboard.director_bible,
        "property_bible": storyboard.property_bible,
        "character_reference": {
            "reference_shot": character_reference.name if character_reference else None,
            "method": "identity_direction_optional_reference_conditioning_and_histogram_screening",
            "requires_visual_review": True,
        },
        "image_generation": {
            "used": not direct_text_video,
            "provider": storyboard.scenes[0].image_provider if storyboard.scenes else "unknown",
            "model": _image_endpoint()[1],
            "size": os.environ.get("LONG_ANIMATE_IMAGE_SIZE", "2K"),
            "aspect_ratio": output_aspect,
            "thinking_level": os.environ.get("LONG_ANIMATE_IMAGE_THINKING_LEVEL", "high"),
            "strict_no_silent_fallback": _env_bool("LONG_ANIMATE_IMAGE_STRICT", False),
            "procedural_fallback_allowed": _env_bool(
                "LONG_ANIMATE_ALLOW_PROCEDURAL_IMAGES", False
            ),
            "api_key_recorded": False,
            "per_shot_contract": "action_setting_condition_atmosphere_camera_continuity",
            "prompt_hashes_recorded": True,
        },
        "voice_casting": {
            "mode": os.environ.get("LONG_ANIMATE_VOICE_MODE", "auto"),
            "male_voice": os.environ.get("LONG_ANIMATE_VOICE_MALE", "id-ID-ArdiNeural"),
            "female_voice": os.environ.get("LONG_ANIMATE_VOICE_FEMALE", "id-ID-GadisNeural"),
            "default_gender": os.environ.get("LONG_ANIMATE_DEFAULT_VOICE_GENDER", "male"),
            "voice_cloning_used": False,
            "scene_assignments": [
                {
                    "scene": scene.index,
                    "gender": scene.voice_gender,
                    "voice": scene.voice_name,
                    "provider": scene.voice_provider,
                }
                for scene in storyboard.scenes
            ],
        },
        "video_generation": {
            "provider": _video_provider(),
            "engine": (
                "motlab_0_3_webcodecs_canvas"
                if render_engine == "motlab"
                else
                "remotion_4_scene_compositor"
                if render_engine == "remotion"
                else "ffmpeg_scene_compositor"
            ),
            "enabled": _video_provider() != "off",
            "subject_motion_enabled": has_subject_motion,
            "camera_motion_enabled": camera_only_shot_count > 0,
            "fallback_motion_kind": (
                "none_direct_text_to_video"
                if direct_text_video
                else "scene_aware_2_5d_pan_zoom_over_generated_keyframe"
            ),
            "image_motion_strength": _image_motion_strength(),
            "paid_api_used": None if direct_text_video else False,
            "api_key_required": direct_text_video,
            "billing_authority": "user_configured_hypit_runtime" if direct_text_video else "not_applicable",
            "maximum_free_stock_shots": max(
                0, int(os.environ.get("LONG_ANIMATE_FREE_STOCK_MAX_SHOTS", "4"))
            ),
            "free_stock_shots": free_stock_shot_count,
            "local_cinematic_shots": camera_only_shot_count,
            "native_audio_used": False,
            "license_attribution_written": True,
        },
        "free_stock_attributions": stock_attributions,
        "parts": parts,
        "shots": [asdict(shot) for shot in shots],
        "story_arc": [asdict(scene) for scene in storyboard.scenes],
        "scene_prompt_contract": {
            "version": 5,
            "one_visual_prompt_per_scene": True,
            "one_animation_direction_per_scene": True,
            "camera_and_transition_are_scene_specific": True,
            "deterministic_varied_framing_per_shot": True,
            "adjacent_framing_repetition_allowed": False,
            "close_up_motion_uses_safe_crop": True,
            "character_style_location_time_continuity_locked": True,
            "action_setting_condition_atmosphere_camera_are_shot_specific": True,
            "cross_shot_prompt_leakage_allowed": False,
            "render_execution_mode": (
                "motlab_canvas_over_approved_scene_assets"
                if render_engine == "motlab"
                else
                "remotion_hypit_direct_text_to_video"
                if direct_text_video and render_engine == "remotion"
                else "remotion_real_footage_plus_generated_keyframes"
                if render_engine == "remotion" and stock_attributions
                else "remotion_generated_keyframes_plus_scene_specific_camera_motion"
                if render_engine == "remotion"
                else "free_real_footage_plus_local_realistic_keyframes"
                if stock_attributions
                else "local_realistic_keyframe_plus_scene_specific_camera_motion"
            ),
            "subject_motion_video_model_claimed": direct_text_video,
            "scene_count": len(storyboard.scenes),
            "unique_visual_prompt_count": len(
                {hashlib.sha256(scene.visual_prompt.encode("utf-8")).hexdigest() for scene in storyboard.scenes}
            ),
            "generic_repeated_pose_allowed": False,
        },
        "chapter_edit_evidence": chapter_audits,
        "virtual_camera_angles": [
            {
                "shot": shot.index,
                "scene": shot.scene_index,
                "motion": shot.camera_motion,
                "framing": shot.framing,
                "placement": shot.subject_placement,
                "angle": shot.camera_angle,
            }
            for shot in shots
        ],
        "dynamic_captions": {
            "enabled": subtitles,
            "transcript_grounded": True,
            "scene_timed": True,
            "presentation": "stable_phrase_no_active_word_flicker",
            "frame_native_timing": render_engine in {"motlab", "remotion"},
            "renderer": render_engine if render_engine in {"motlab", "remotion"} else "ffmpeg_ass",
        },
        "audio_design": {
            "version": 2,
            "speech_priority": True,
            "music_ducking": "sidechain_under_narration" if story_music else "not_available",
            "music_mood": _story_music_mood(storyboard),
            "music": (
                {
                    "title": story_music.title,
                    "artist": story_music.artist,
                    "license": story_music.license,
                    "license_url": story_music.license_url,
                    "source_url": story_music.source_url,
                }
                if story_music
                else None
            ),
            "sound_effect_policy": "semantic_story_beats_only_max_3",
            "sound_effects": [
                {
                    "time": round(cue.time, 3),
                    "kind": cue.kind,
                    "title": cue.asset.title,
                    "artist": cue.asset.artist,
                    "license": cue.asset.license,
                    "source_url": cue.asset.source_url,
                }
                for cue in story_sound_cues
            ],
        },
        "timing_engine": {
            "version": 3,
            "requested_target_duration": requested_target_duration,
            "target_duration": target_duration,
            "tts_measured_before_allocation": True,
            "dead_air_trimmed": True,
            "speech_slowdown_allowed": False,
            "gapless_hard_cuts": _transition_seconds() <= 0,
            "transition_seconds": _transition_seconds(),
            "maximum_speech_tempo": round(max_speech_tempo, 3),
            "scene_duration_total": round(sum(scene.duration for scene in storyboard.scenes), 3),
            "shot_render_duration_total": round(sum(shot.duration for shot in shots), 3),
            "shot_effective_duration_total": round(
                sum(shot.duration for shot in shots) - _transition_seconds() * max(0, len(shots) - 1), 3
            ),
        },
        "narration_quality": narration_audit,
        "vision_qa": {
            "enabled": True,
            "automatic_regeneration": True,
            "attempts": max((shot.qa_attempts for shot in shots), default=0),
            "minimum_score": round(min((shot.qa_score for shot in shots), default=0.0), 3),
        },
        "final_qc": final_qc,
        "cold_open_contract": {
            "first_scene_role": narrative_roles[0] if narrative_roles else None,
            "last_scene_role": narrative_roles[-1] if narrative_roles else None,
            "title_promise_must_be_visible_immediately": True,
            "logo_or_greeting_before_value_allowed": False,
            "quality_gate_passed": animate_quality_gate_passed,
        },
        "content_edit_signature": {
            "version": 1,
            "derived_from_story": True,
            "source_script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
            "production_script_sha256": hashlib.sha256(
                production_script.encode("utf-8")
            ).hexdigest(),
        },
        "auto_fyp_visual_system": {
            "version": 2,
            "base": "scene_cinema",
            "chapter_accents_are_content_derived": True,
            "mass_template_repetition_risk_reduced": True,
        },
        "original_creator_commentary": True,
        "altered_content_disclosure_required": True,
        "synthetic_content": {
            "ai_or_procedural_images": True,
            "ai_generated_video": False,
            "synthetic_or_neural_voice": True,
            "procedural_music": False,
            "procedural_transition_sfx": False,
            "youtube_ai_use_disclosure": "required_conservative_default",
            "real_person_impersonation_allowed": False,
            "public_figure_likeness_allowed": False,
        },
        "rights": {
            "script_rights_confirmation_required": True,
            "image_provider_commercial_terms_confirmation_required": any(
                scene.image_provider in {
                    "google_gemini_image_api",
                    "remote_image_api",
                }
                for scene in storyboard.scenes
            ),
            "third_party_music_used": story_music is not None,
            "third_party_music_license": story_music.license if story_music else None,
            "third_party_music_attribution_required": False,
            "third_party_video_used": bool(stock_attributions),
            "third_party_video_attribution_recorded": bool(stock_attributions),
        },
        "one_k_long_form_readiness": animate_growth_readiness,
        "growth_readiness": animate_growth_readiness,
        "packaging_experiment": {
            "version": 1,
            "platform": "youtube_native_title_thumbnail_ab_test",
            "variants_to_prepare": 3,
            "angles": [
                {"name": "konflik", "source_copy": storyboard.hook[:120]},
                {
                    "name": "perjalanan",
                    "source_copy": storyboard.scenes[len(storyboard.scenes) // 2].title,
                },
                {
                    "name": "payoff",
                    "source_copy": storyboard.scenes[-1].title,
                },
            ],
            "title_thumbnail_promise_must_match_video": True,
            "misleading_clickbait_allowed": False,
            "primary_selection_signal": "watch_time_share",
            "guarantee": False,
        },
        "youtube_policy_guardrails": {
            "private_upload_review_before_publish": True,
            "ai_use_disclosure_required": True,
            "generic_mass_produced_template_allowed": False,
            "misleading_title_thumbnail_allowed": False,
            "script_and_image_rights_confirmation_required": True,
            "minor_sexualization_or_nudity_allowed": False,
            "minor_dangerous_activity_allowed": False,
            "child_scene_requires_age_appropriate_attire_and_framing": True,
            "animation_is_not_automatically_marked_made_for_kids": True,
            "audience_setting_requires_human_review": True,
            "view_target_is_experiment_not_guarantee": True,
        },
        }
        sidecar_path = output_path.with_suffix(".json")
        sidecar_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8")
        candidate_path = work_dir / "candidates.json"
        candidate_path.write_text(
            json.dumps(
                [
                    {
                        key: value
                        for key, value in sidecar.items()
                        if key
                        in {
                            "index",
                            "start",
                            "end",
                            "duration",
                            "score",
                            "title",
                            "reason",
                            "text",
                            "hook",
                            "pov",
                            "fyp_label",
                            "strengths",
                            "weaknesses",
                            "improvement_ideas",
                            "applied_edits",
                            "key_point_score",
                            "loop_score",
                            "boundary_quality",
                        }
                    }
                ],
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assembled.unlink(missing_ok=True)
        (scene_dir / "concat.txt").unlink(missing_ok=True)
        narration_track.unlink(missing_ok=True)
        for shot_path in shot_paths:
            shot_path.unlink(missing_ok=True)
        for voice_path in scene_dir.glob("scene_*.voice.*"):
            voice_path.unlink(missing_ok=True)

        # IMPROVEMENT: Metrics collection and reporting
        metrics.total_time_seconds = time.time() - start_time

        # Collect disk usage
        try:
            disk_usage_bytes = sum(
                f.stat().st_size
                for f in scene_dir.rglob("*")
                if f.is_file()
            )
            metrics.disk_space_mb = disk_usage_bytes / (1024 * 1024)
        except Exception as e:
            _logger.warning(f"Could not measure disk usage: {e}")
            metrics.disk_space_mb = 0.0

        # Save metrics report
        metrics_report_path = work_dir / "render_report.json"
        metrics_report_path.write_text(
            json.dumps(metrics.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        _logger.info(f"✅ Long Animate complete: {metrics.total_time_seconds:.1f}s total time")
        _logger.info(f"  Breakdown: storyboard={metrics.storyboard_time:.1f}s, "
                     f"tts={metrics.tts_time:.1f}s ({metrics.tts_parallel_workers} workers), "
                     f"image={metrics.image_gen_time:.1f}s ({metrics.image_retry_count} retries), "
                     f"motion={metrics.motion_gen_time:.1f}s, "
                     f"composite={metrics.composite_time:.1f}s, qc={metrics.qc_time:.1f}s")

        progress(95, "finalize", "Long Animate selesai dirakit; menjalankan audit akhir")
        return output_path, sidecar
