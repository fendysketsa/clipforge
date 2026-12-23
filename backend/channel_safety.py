"""Operator-set copyright strike guard for the channel under enforcement.

One active strike is a hard publishing constraint, not an editorial preference:
reuse of third-party media is paused, every upload stays Private-first, and
sources without recorded chain-of-title are refused before download. The guard
is read-only here; it never edits renders, uploads, or operator settings.

Activation is explicit through the environment (``CHANNEL_STRIKE_GUARD``), which
is persisted in the host ``.env`` and therefore survives container rebuilds.
The recorded expiry date triggers a Studio verification reminder. Protection
stays in effect until the operator confirms the channel status and clears it.
"""
from __future__ import annotations

import os
import json
from pathlib import Path
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

# Defaults reflect the claimant list observed on the RYUUNDY strike. Callers can
# override with CHANNEL_STRIKE_GUARD_BLOCK_TERMS; matching is conservative and
# substring-based on the source title/uploader, never a legal determination.
DEFAULT_BLOCK_TERMS = ("roblox", "dunia farash")


YOUTUBE_UPLOAD_CONTROL_PATH = Path(__file__).resolve().parent / 'data/youtube_upload_control.json'


def youtube_upload_pause_reason() -> str | None:
    """Read the persisted operator hold at each upload boundary."""
    try:
        saved = json.loads(YOUTUBE_UPLOAD_CONTROL_PATH.read_text())
        if not isinstance(saved, dict) or type(saved.get('paused')) is not bool:
            raise ValueError('Invalid upload control')
        if saved['paused']:
            return 'Upload YouTube dijeda oleh operator untuk fokus produksi Facebook.'
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return 'Pengaturan jeda upload YouTube belum dapat diverifikasi.'
    return None


def _read_upload_control() -> dict[str, Any] | None:
    """Parse the persisted operator hold; ``None`` when absent or unreadable."""
    try:
        saved = json.loads(YOUTUBE_UPLOAD_CONTROL_PATH.read_text())
    except (OSError, ValueError):
        return None
    return saved if isinstance(saved, dict) else None


def upload_hold() -> dict[str, Any]:
    """Operator hold details, always a dict so status output stays stable."""
    saved = _read_upload_control()
    if saved is None:
        return {}
    return {
        "paused": saved.get("paused") is True,
        "reason": str(saved.get("reason") or ""),
        "review_on": str(saved.get("review_on") or ""),
        "automatic_resume": saved.get("automatic_resume") is True,
    }


def youtube_upload_paused() -> bool:
    """True only for a well-formed hold that explicitly pauses uploads."""
    return bool(upload_hold().get("paused"))


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _now() -> datetime:
    return datetime.now(timezone.utc)


def strike_guard_configured() -> bool:
    """True when the operator deliberately turned the guard on."""
    return _env_bool("CHANNEL_STRIKE_GUARD", False)


def strike_guard_private_first() -> bool:
    """Private-first is part of the guard unless the operator opts out."""
    return _env_bool("CHANNEL_STRIKE_GUARD_PRIVATE_FIRST", True)


def strike_count() -> int:
    return max(0, _env_int("CHANNEL_STRIKE_COUNT", 0))


def strike_claimant() -> str:
    return os.environ.get("CHANNEL_STRIKE_CLAIMANT", "").strip()


def strike_date() -> str:
    return os.environ.get("CHANNEL_STRIKE_DATE", "").strip()


def strike_expires_at() -> datetime | None:
    """Parse the recorded strike expiry as an aware UTC instant.

    Accepts ``YYYY-MM-DD`` (treated as 23:59:59 UTC of that day, the moment the
    90-day window closes) or a full ISO timestamp. Malformed input returns
    ``None``: a broken date must not silently disable the guard.
    """
    raw = os.environ.get("CHANNEL_STRIKE_EXPIRES_AT", "").strip()
    if not raw:
        return None
    try:
        if len(raw) == 10:
            parsed_date = date.fromisoformat(raw)
            return datetime.combine(parsed_date, time(23, 59, 59), tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def guard_expired(now: datetime | None = None) -> bool:
    expires = strike_expires_at()
    if expires is None:
        return False
    return (now or _now()) >= expires


def public_pause_until() -> datetime | None:
    raw = os.environ.get("YOUTUBE_PUBLIC_PAUSE_UNTIL", "").strip()
    try:
        deadline = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return deadline if deadline.tzinfo is not None else None


def strike_guard_active(now: datetime | None = None) -> bool:
    """The date is an estimate. Only the verified operator decision clears the guard."""
    return strike_guard_configured()


def strike_recorded(now: datetime | None = None) -> bool:
    """A strike is on record and its 90-day window has not closed yet.

    Unlike :func:`strike_guard_active`, this ignores the operator flag: it
    describes the channel's actual enforcement state, which is what a resume
    decision must be based on.
    """
    return strike_count() > 0 and not guard_expired(now)


def upload_resume_block_reason(now: datetime | None = None) -> str | None:
    """Refuse to resume YouTube uploads while a live strike is on record unguarded.

    Pausing uploads for a production pivot is a legitimate operator choice, but
    it is not a reason to drop the guard: the moment uploads resume the channel
    is exposed again. This interlock makes "guard off" safe only while uploads
    stay held, so a later resume cannot silently bypass the strike protection.
    """
    moment = now or _now()
    if strike_guard_configured() or not strike_recorded(moment):
        return None
    remaining = days_remaining(moment)
    window = f" (sisa {remaining} hari)" if remaining else ""
    return (
        f"Upload belum boleh dilanjutkan: strike hak cipta masih tercatat{window} "
        "dan CHANNEL_STRIKE_GUARD=false. Set CHANNEL_STRIKE_GUARD=true di .env, "
        "recreate service, lalu pastikan Private-first aktif sebelum upload lagi."
    )


def emergency_stop_active() -> bool:
    """Two recorded strikes on RYUUNDY are an emergency during this recovery."""
    return _env_bool("CHANNEL_RECOVERY_EMERGENCY_STOP") or (
        strike_guard_configured() and strike_count() >= 2
    )


EMERGENCY_STOP_REASON = "Darurat pemulihan RYUUNDY aktif. Pengiriman ke YouTube ditahan sampai status Studio diperiksa."


def guard_block_terms() -> tuple[str, ...]:
    raw = os.environ.get("CHANNEL_STRIKE_GUARD_BLOCK_TERMS", "")
    values = [
        term.strip().casefold()
        for term in (raw.split(",") if raw.strip() else DEFAULT_BLOCK_TERMS)
        if term.strip()
    ]
    return tuple(dict.fromkeys(values))


def blocked_term_matches(info: dict[str, Any]) -> list[str]:
    """Return guard block terms found in a source's title or uploader name."""
    combined = " ".join(
        str(info.get(key) or "") for key in ("title", "uploader", "channel")
    ).casefold()
    return [term for term in guard_block_terms() if term and term in combined]


def guard_source_reason() -> str:
    return (
        "Guard strike hak cipta aktif: gunakan produksi orisinal atau rekaman "
        "milik sendiri yang bukti kepemilikannya tercatat untuk ID video sumber."
    )


def guard_forced_visibility(visibility: str, now: datetime | None = None) -> str:
    """Demote a requested public/unlisted upload to Private while guarded."""
    if strike_guard_active(now) and strike_guard_private_first():
        return "private"
    return visibility


def days_remaining(now: datetime | None = None) -> int | None:
    expires = strike_expires_at()
    if expires is None:
        return None
    delta = expires - (now or _now())
    if delta <= timedelta(0):
        return 0
    return max(1, delta.days)


def guard_status(now: datetime | None = None) -> dict[str, Any]:
    """Read-only status for operators, dashboards and readiness checks."""
    moment = now or _now()
    active = strike_guard_active(moment)
    expires = strike_expires_at()
    if not strike_guard_configured():
        state = "off"
    elif guard_expired(moment):
        state = "awaiting_studio_verification"
    else:
        state = "active"
    hold = upload_hold()
    paused = bool(hold.get("paused"))
    public_deadline = public_pause_until()
    if active:
        risk = "guarded"
    elif paused:
        risk = "contained_by_upload_hold"
    elif strike_recorded(moment):
        risk = "exposed"
    else:
        risk = "clear"
    return {
        "state": state,
        "active": active,
        "risk": risk,
        "configured": strike_guard_configured(),
        "upload_paused": paused,
        "upload_hold": hold,
        "resume_blocked_reason": upload_resume_block_reason(moment),
        "private_first": strike_guard_private_first(),
        "strike_count": strike_count(),
        "emergency_stop": emergency_stop_active(),
        "studio_verification_required_to_clear": active,
        "strike_date": strike_date(),
        "claimant": strike_claimant(),
        "expires_at": expires.isoformat() if expires else None,
        "public_pause_until": public_deadline.isoformat() if public_deadline else None,
        "days_remaining": days_remaining(moment),
        "block_terms": list(guard_block_terms()),
        "enforced_visibility": "private" if active and strike_guard_private_first() else "configured",
        "source_policy": (
            "original_only" if active else "default_rights_gate"
        ),
    }
