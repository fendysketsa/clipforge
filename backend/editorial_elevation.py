"""Operator-tunable editorial intensity for clip presentation.

The renderer already has a conservative vocabulary: sparse camera reframes,
two or three edge pulses, one reaction sticker. This module only decides *how
much* of that vocabulary a clip may use. It never invents content, never
changes the source clock, and always returns bounded values so a bad setting
degrades to "standard" instead of breaking a render.

Resolution order: durable operator file -> environment -> built-in default.
The file lives under ``backend/data`` so it survives container rebuilds.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

POLICY_VERSION = 1
INTENSITIES = ("calm", "standard", "expressive")
DEFAULT_INTENSITY = "standard"
PROFILE_PATH = Path(__file__).resolve().parent / "data" / "editorial_profile.json"

# Bounds are deliberately narrow: the point is to elevate an already restrained
# edit, not to unlock a montage. Values outside these ranges are clamped.
BOUNDS: dict[str, tuple[float, float]] = {
    "camera_cut_scale": (0.7, 1.35),
    "camera_zoom_scale": (0.8, 1.2),
    "camera_gap_scale": (0.8, 1.3),
    "emphasis_beats": (1, 4),
}

INTENSITY_PROFILES: dict[str, dict[str, Any]] = {
    "calm": {
        "camera_cut_scale": 0.8,
        "camera_zoom_scale": 0.9,
        "camera_gap_scale": 1.15,
        "camera_payoff_anchor": False,
        "emphasis_beats": 2,
    },
    "standard": {
        "camera_cut_scale": 1.0,
        "camera_zoom_scale": 1.0,
        "camera_gap_scale": 1.0,
        "camera_payoff_anchor": True,
        "emphasis_beats": 2,
    },
    "expressive": {
        "camera_cut_scale": 1.25,
        "camera_zoom_scale": 1.12,
        "camera_gap_scale": 0.9,
        "camera_payoff_anchor": True,
        "emphasis_beats": 3,
    },
}

_ALIASES = {"low": "calm", "medium": "standard", "high": "expressive", "max": "expressive"}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _coerce_intensity(value: Any) -> str | None:
    text = str(value or "").strip().casefold()
    text = _ALIASES.get(text, text)
    return text if text in INTENSITY_PROFILES else None


def _coerce_number(name: str, value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    low, high = BOUNDS[name]
    return _clamp(number, low, high)


def _coerce_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().casefold()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return None


def normalize_profile(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Validate an operator payload; unknown fields are dropped, not trusted."""
    payload = payload if isinstance(payload, dict) else {}
    intensity = _coerce_intensity(payload.get("intensity")) or DEFAULT_INTENSITY
    profile: dict[str, Any] = {
        "version": POLICY_VERSION,
        "intensity": intensity,
        **INTENSITY_PROFILES[intensity],
    }
    if "camera_payoff_anchor" in payload:
        anchor = _coerce_bool(payload.get("camera_payoff_anchor"))
        if anchor is not None:
            profile["camera_payoff_anchor"] = anchor
    for name in BOUNDS:
        if name not in payload:
            continue
        number = _coerce_number(name, payload.get(name))
        if number is None:
            continue
        profile[name] = int(number) if name == "emphasis_beats" else round(number, 3)
    return profile


def _read_operator_file() -> dict[str, Any]:
    try:
        raw = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def resolve_profile() -> dict[str, Any]:
    """Current profile. Never raises: a broken setting falls back to standard."""
    base = normalize_profile({"intensity": os.environ.get("CLIPFORGE_EDITORIAL_INTENSITY")})
    stored = _read_operator_file()
    if stored:
        profile = normalize_profile({**base, **stored})
        profile["source"] = "operator_file"
        return profile
    profile = dict(base)
    profile["source"] = (
        "environment"
        if os.environ.get("CLIPFORGE_EDITORIAL_INTENSITY")
        else "default"
    )
    return profile


def save_profile(payload: dict[str, Any]) -> dict[str, Any]:
    """Persist operator overrides atomically; invalid input raises ValueError."""
    if not isinstance(payload, dict):
        raise ValueError("Profil editorial harus berupa objek.")
    profile = normalize_profile(payload)
    if _coerce_intensity(payload.get("intensity")) is None and payload.get("intensity"):
        raise ValueError(
            "Intensitas tidak dikenal. Pilihan: " + ", ".join(INTENSITIES) + "."
        )
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {key: value for key, value in profile.items() if key != "version"}
    temp = PROFILE_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(PROFILE_PATH)
    return resolve_profile()


def camera_cut_limit(requested: int, profile: dict[str, Any] | None = None) -> int:
    """Scale a caller's cut budget; still bounded to a sparse edit."""
    profile = profile or resolve_profile()
    base = max(1, int(requested))
    scaled = int(round(base * float(profile.get("camera_cut_scale", 1.0))))
    return max(1, min(8, scaled))


def camera_min_gap(requested: float, profile: dict[str, Any] | None = None) -> float:
    profile = profile or resolve_profile()
    scaled = float(requested) * float(profile.get("camera_gap_scale", 1.0))
    return round(max(1.2, min(12.0, scaled)), 3)


def camera_target_cadence(requested: float, profile: dict[str, Any] | None = None) -> float:
    profile = profile or resolve_profile()
    scaled = float(requested) / max(0.5, float(profile.get("camera_cut_scale", 1.0)))
    return round(max(4.0, min(16.0, scaled)), 3)


def camera_zoom_scale(profile: dict[str, Any] | None = None) -> float:
    profile = profile or resolve_profile()
    return float(profile.get("camera_zoom_scale", 1.0))


def payoff_anchor_enabled(profile: dict[str, Any] | None = None) -> bool:
    profile = profile or resolve_profile()
    return bool(profile.get("camera_payoff_anchor", True))


def emphasis_limit(profile: dict[str, Any] | None = None) -> int:
    profile = profile or resolve_profile()
    try:
        value = int(profile.get("emphasis_beats", 2))
    except (TypeError, ValueError):
        return 2
    return max(1, min(4, value))


def select_beats(
    times: list[float] | None,
    duration: float,
    *,
    limit: int | None = None,
    min_gap: float = 1.15,
) -> list[float]:
    """Keep in-range, spaced emphasis beats; deterministic and idempotent."""
    safe_duration = max(0.1, float(duration))
    cap = max(1, min(4, int(limit))) if limit is not None else 2
    beats: list[float] = []
    for value in times or ():
        try:
            timestamp = round(float(value), 3)
        except (TypeError, ValueError):
            continue
        if not 0.0 <= timestamp <= safe_duration - 0.3:
            continue
        if beats and abs(timestamp - beats[-1]) < min_gap:
            continue
        beats.append(timestamp)
        if len(beats) >= cap:
            break
    return beats
