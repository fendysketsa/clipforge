from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import channel_safety

from source_download import source_id


YOUTUBE_RIGHTS_RECORDS = Path(__file__).resolve().parent / "data" / "youtube_source_rights.json"
YOUTUBE_RIGHTS_HOLD = (
    "Upload YouTube ditahan: perlu bukti hak komersial audio dan visual "
    "yang dicatat operator untuk ID video sumber ini."
)


def youtube_source_rights_issue(
    url: str, *, records_path: Path | None = None, now: datetime | None = None,
) -> str | None:
    """Check operator-recorded evidence for one exact reused source.

    The version-1 ledger maps YouTube video IDs under "sources". An entry
    records channel_id, basis (ownership, written_permission, or verified_license),
    evidence_reference, audio_visual_commercial=true, platforms containing
    youtube, optional UTC/offset expires_at, and optional revoked=true.
    A public CC label, a checkbox, and an editorial score are not evidence here.
    """
    return None if youtube_source_rights_record(url, records_path=records_path, now=now) else YOUTUBE_RIGHTS_HOLD


def youtube_source_rights_record(
    url: str, *, records_path: Path | None = None, now: datetime | None = None,
) -> dict[str, Any] | None:
    identity = source_id(url)
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", identity) or identity in NO_MEDIA_REUSE_VIDEO_IDS:
        return None
    try:
        data = json.loads((records_path or YOUTUBE_RIGHTS_RECORDS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sources = data.get("sources") if isinstance(data, dict) and data.get("version") == 1 else None
    entry = sources.get(identity) if isinstance(sources, dict) else None
    if not isinstance(entry, dict) or entry.get("revoked"):
        return None
    reference = entry.get("evidence_reference")
    platforms = entry.get("platforms")
    channel_id = entry.get("channel_id")
    if (
        entry.get("basis") not in ("ownership", "written_permission", "verified_license")
        or not isinstance(reference, str) or not reference.strip()
        or entry.get("audio_visual_commercial") is not True
        or not isinstance(platforms, list) or "youtube" not in platforms
        or not isinstance(channel_id, str) or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel_id)
        or channel_id in reference_only_source_channel_ids() | NO_MEDIA_REUSE_CHANNEL_IDS
    ):
        return None
    expires = entry.get("expires_at")
    if expires is not None:
        try:
            expires_at = datetime.fromisoformat(expires)
        except (TypeError, ValueError):
            return None
        if expires_at.utcoffset() is None or expires_at <= (now or datetime.now(timezone.utc)):
            return None
    return entry


def recovery_source_issue(url: str) -> str | None:
    if not url.strip() or not channel_safety.strike_guard_active():
        return None
    record = youtube_source_rights_record(url)
    if record is None or record["basis"] != "ownership":
        return channel_safety.guard_source_reason()
    return None


def copyright_risk_level(info: dict[str, Any]) -> str:
    """Assess available source evidence without treating a CC label as clearance."""
    reasons = source_rights_risk_reasons(info)
    if (is_reference_only_source_channel(info)
            or (channel_safety.strike_guard_active() and channel_safety.blocked_term_matches(info))
            or any(reason != channel_safety.guard_source_reason() for reason in reasons)):
        return "HIGH"
    record = youtube_source_rights_record(str(info.get("webpage_url") or info.get("url") or ""))
    if not record:
        return "UNKNOWN"
    if record["channel_id"] not in source_channel_ids(info):
        return "HIGH"
    if source_rights_review_reasons(info):
        return "MEDIUM"
    return "LOW"


SOURCE_RIGHTS_REUPLOAD_PATTERNS = (
    r"\bfans?\b",
    r"\bfanbase\b",
    r"\bsupport(?:er)?\b",
    r"\bre[ -]?upload\b",
    r"\b(?:video )?clips?\b",
    r"\bkompilasi\b",
    r"\bcompilation\b",
    r"\barsip\b",
    r"\barchive\b",
)
SOURCE_RIGHTS_PROTECTED_FORMAT_PATTERNS = (
    r"\bfull episode\b",
    r"\bepisode\s*\d*\b",
    r"\b(?:eps|ep)\.?\s*\d+\b",
    r"\btalk[ -]?show\b",
    r"\b(?:program|acara|tayangan)\s+(?:tv|televisi)\b",
    r"\b(?:tv|televisi)\s+(?:show|program|series|serial)\b",
    r"\bsinetron\b",
    r"\b(?:film|movie)\s+(?:penuh|full|scene|clip)\b",
    r"\bofficial trailer\b",
    r"\b(?:official )?(?:music video|video musik)\b",
)
SOURCE_RIGHTS_BROADCASTER_PATTERNS = (
    r"\b(?:tv|televisi)\b",
    r"\bbroadcast(?:ing)?\b",
    r"\bmedia\b",
    r"\bnetwork\b",
    r"\bstudios?\b",
)
SOURCE_RIGHTS_REPUBLISH_PATTERNS = (
    r"\bre[ -]?post(?:ing|ed)?\b",
    r"\bre[ -]?upload(?:ing|ed)?\b",
    r"\bupload ulang\b",
    r"\bunggah ulang\b",
    r"\bmengunggah ulang\b",
    r"\bmemublikasikan ulang\b",
)
SOURCE_RIGHTS_PROHIBITION_PATTERNS = (
    r"\bnot (?:allowed|permitted|authorized)\b",
    r"\bprohibited\b",
    r"\bforbidden\b",
    r"\bdilarang\b",
    r"\btidak (?:diizinkan|diperbolehkan|diperkenankan)\b",
)
SOURCE_RIGHTS_COMMERCIAL_PATTERNS = (
    r"\bcommercial(?:ly)?\b",
    r"\bkomersial\b",
    r"\bmoneti[sz](?:e|ed|ation|asi)\b",
)

# Channels in this registry are useful for editorial research, but are not
# accepted as production sources. Keep the exact public handle/name narrowly
# scoped; immutable Channel IDs supplied by the operator remain the preferred
# identifier once they are known.
BUILTIN_REFERENCE_ONLY_CHANNEL_IDS = {"UCb_er1PINGlJ_H6d9nfSjKA"}
BUILTIN_REFERENCE_ONLY_HANDLES = {"@podcastploudrest", "@sensasitrends9553"}
BUILTIN_REFERENCE_ONLY_NAMES = {"podcast ploudrest", "sensasi trends"}

# Operator instruction, 25 November 2026: the partially blocked DW Short must
# not seed more clips. This explicit refusal overrides older rights attestations
# and trusted-channel settings; it is not a claim about every broadcaster.
NO_MEDIA_REUSE_CHANNEL_IDS = {"UCY5eSpSrHUKeEAh7t4N81cQ"}
NO_MEDIA_REUSE_CHANNEL_NAMES = {"dw dokumenter"}
NO_MEDIA_REUSE_HANDLES = {"@dwdokumenter"}
NO_MEDIA_REUSE_VIDEO_IDS = {"SSU8Ko6wKm4"}


def source_media_reuse_rejection_reason(info: dict[str, Any]) -> str:
    """Enforce an explicit operator refusal even without CC enforcement."""
    ids = {str(info.get(key) or "").strip() for key in ("id", "video_id")}
    for key in ("url", "webpage_url", "original_url"):
        parsed = urlparse(str(info.get(key) or ""))
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if host in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}:
            ids.update(parse_qs(parsed.query).get("v", []))
            parts = parsed.path.strip("/").split("/")
            if host == "youtu.be" or (len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}):
                ids.add(parts[-1])
    names = {re.sub(r"\s+", " ", str(info.get(key) or "")).strip().casefold()
             for key in ("uploader", "channel")}
    handles = {str(info.get(key) or "").strip().casefold() for key in ("uploader_id", "channel_handle")}
    if (ids & NO_MEDIA_REUSE_VIDEO_IDS
            or source_channel_ids(info) & NO_MEDIA_REUSE_CHANNEL_IDS
            or names & NO_MEDIA_REUSE_CHANNEL_NAMES
            or handles & NO_MEDIA_REUSE_HANDLES):
        return ("operator melarang pemakaian rekaman DW Dokumenter untuk clip; "
                "gunakan topik sebagai riset saja dengan naskah, visual, dan audio orisinal")
    return ""


def trusted_source_channel_ids() -> set[str]:
    """Return operator-approved channels with documented reuse rights."""
    return {
        value.strip()
        for value in os.environ.get("YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS", "").split(",")
        if value.strip()
    }


def reference_only_source_channel_ids() -> set[str]:
    """Return channels explicitly approved for research, never media reuse."""
    configured = {
        value.strip()
        for value in os.environ.get(
            "YOUTUBE_REFERENCE_ONLY_SOURCE_CHANNEL_IDS", ""
        ).split(",")
        if value.strip()
    }
    return BUILTIN_REFERENCE_ONLY_CHANNEL_IDS | configured


def reference_only_source_handles() -> set[str]:
    configured = {
        value.strip().casefold()
        for value in os.environ.get(
            "YOUTUBE_REFERENCE_ONLY_SOURCE_HANDLES", ""
        ).split(",")
        if value.strip()
    }
    return BUILTIN_REFERENCE_ONLY_HANDLES | configured


def source_channel_ids(info: dict[str, Any]) -> set[str]:
    return {
        str(info.get(key) or "").strip()
        for key in ("channel_id", "uploader_id")
        if str(info.get(key) or "").strip()
    }


def is_trusted_source_channel(info: dict[str, Any]) -> bool:
    """Match immutable Channel IDs exactly; mutable display names are unsafe."""
    configured = trusted_source_channel_ids()
    return bool(configured and source_channel_ids(info) & configured)


def is_reference_only_source_channel(info: dict[str, Any]) -> bool:
    """Identify editorial-reference channels without treating them as owners."""
    configured_ids = reference_only_source_channel_ids()
    if configured_ids and source_channel_ids(info) & configured_ids:
        return True
    uploader_id = str(info.get("uploader_id") or "").strip().casefold()
    uploader_name = re.sub(
        r"\s+",
        " ",
        str(info.get("uploader") or info.get("channel") or ""),
    ).strip().casefold()
    return bool(
        uploader_id in reference_only_source_handles()
        or uploader_name in BUILTIN_REFERENCE_ONLY_NAMES
    )


def source_rights_review_reasons(info: dict[str, Any]) -> list[str]:
    """Return soft signals that need review but are not proof of infringement."""
    if is_trusted_source_channel(info):
        return []
    uploader = re.sub(
        r"\s+",
        " ",
        str(info.get("uploader") or info.get("channel") or ""),
    ).strip().casefold()
    if any(
        re.search(pattern, uploader, re.I)
        for pattern in SOURCE_RIGHTS_BROADCASTER_PATTERNS
    ):
        return [
            "nama kanal terindikasi broadcaster/media/studio; lisensi dan kepemilikan seluruh elemen tetap perlu direview"
        ]
    return []


def source_rights_risk_reasons(info: dict[str, Any]) -> list[str]:
    """Flag URL sources whose CC label is not a reliable chain-of-title signal.

    A YouTube uploader can select a CC license even when the audiovisual work
    contains a broadcaster, film, music, or another creator's recording. These
    signals are conservative workflow gates, not a legal determination.
    """
    refusal = source_media_reuse_rejection_reason(info)
    if refusal:
        return [refusal]
    if is_trusted_source_channel(info):
        return []

    title = re.sub(r"\s+", " ", str(info.get("title") or "")).strip().casefold()
    uploader = re.sub(
        r"\s+",
        " ",
        str(info.get("uploader") or info.get("channel") or ""),
    ).strip().casefold()
    description = re.sub(
        r"\s+",
        " ",
        str(info.get("description") or ""),
    ).strip().casefold()
    reasons: list[str] = []
    if is_reference_only_source_channel(info):
        reasons.append(
            "kanal ditetapkan hanya sebagai referensi editorial; cari episode dan pemegang hak asli sebelum produksi"
        )
    explicitly_blocks_commercial_republishing = bool(
        description
        and any(re.search(pattern, description, re.I) for pattern in SOURCE_RIGHTS_REPUBLISH_PATTERNS)
        and any(re.search(pattern, description, re.I) for pattern in SOURCE_RIGHTS_PROHIBITION_PATTERNS)
        and any(re.search(pattern, description, re.I) for pattern in SOURCE_RIGHTS_COMMERCIAL_PATTERNS)
    )
    if explicitly_blocks_commercial_republishing:
        reasons.append(
            "deskripsi sumber secara eksplisit melarang upload ulang untuk tujuan komersial/monetisasi"
        )
    if any(re.search(pattern, uploader, re.I) for pattern in SOURCE_RIGHTS_REUPLOAD_PATTERNS):
        reasons.append("uploader terindikasi akun fan/support/reupload/arsip, bukan pemegang hak utama")
    if any(
        re.search(pattern, title, re.I)
        for pattern in SOURCE_RIGHTS_PROTECTED_FORMAT_PATTERNS
    ):
        reasons.append("judul terindikasi program TV/film/musik atau cuplikan karya audiovisual")
    configured_terms = [
        value.strip().casefold()
        for value in os.environ.get(
            "YOUTUBE_COPYRIGHT_HIGH_RISK_TERMS",
            "islam itu indah,transcorp,trans tv,trans7",
        ).split(",")
        if value.strip()
    ]
    combined = f"{title} {uploader}".strip()
    matched_terms = [term for term in configured_terms if term in combined]
    if matched_terms:
        reasons.append(
            "sumber cocok dengan daftar program/pemegang hak berisiko Content ID: "
            + ", ".join(matched_terms[:3])
        )
    if channel_safety.strike_guard_active():
        reasons.insert(0, channel_safety.guard_source_reason())
        guard_terms = channel_safety.blocked_term_matches(info)
        if guard_terms:
            reasons.insert(
                1,
                "guard strike aktif: sumber cocok daftar klaim berisiko ("
                + ", ".join(guard_terms[:3])
                + ")",
            )
    return list(dict.fromkeys(reasons))
