"""Channel-agnostic source policy for hours-long ambient loops.

Any channel is eligible when the material is genuinely public, loop-friendly
and backed by documented rights. No specific creator or channel is required or
hardcoded. This module never grants rights and never promises reach.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

VERSION = 1

AMBIENT_SIGNALS = (
    "rain", "hujan", "lofi", "ambient", "relax", "relaxing", "sleep", "tidur",
    "tenang", "fireplace", "perapian", "ocean", "laut", "waves", "ombak",
    "forest", "hutan", "nature", "alam", "white noise", "suara putih", "meditasi",
)

RIGHTS_WORDS = (
    "owned", "milik saya", "izin", "permission", "tertulis", "written",
    "creative commons", "cc by", "lisensi", "license",
)


def ambient_score(info: dict) -> int:
    text = " ".join(str(info.get(key) or "") for key in
                    ("title", "description", "tags", "keywords", "category")).casefold()
    return sum(1 for word in AMBIENT_SIGNALS if word in text)


def has_rights_basis(info: dict) -> bool:
    evidence = " ".join(str(info.get(key) or "") for key in
                        ("rights_evidence", "license", "rights_basis", "permission")).casefold()
    if info.get("source_rights_confirmed") is True and len(evidence.split()) >= 6:
        return True
    return any(word in evidence for word in RIGHTS_WORDS)


def source_rejection_reason(info: dict) -> str | None:
    url = str(info.get("url") or "")
    parsed = urlparse(url)
    if parsed.scheme not in {"https", "http"} or parsed.hostname not in {
            "www.youtube.com", "youtube.com", "youtu.be", "www.facebook.com", "facebook.com"}:
        return "Sumber harus permalink publik dari platform yang didukung."
    availability = str(info.get("availability") or "public").casefold()
    if availability not in {"", "public"}:
        return "Sumber tidak tersedia untuk publik."
    live = str(info.get("live_status") or info.get("liveBroadcastContent") or "").casefold()
    if info.get("is_live") or live in {"is_live", "live", "is_upcoming", "upcoming"}:
        return "Sumber live/upcoming tidak dipakai untuk loop."
    if not has_rights_basis(info):
        return "Bukti hak/izin Tertulis belum ada untuk sumber ini."
    if ambient_score(info) < 1:
        return "Topik sumber tidak memiliki sinyal ambient/relaksasi yang jelas."
    return None


def source_summary(info: dict) -> dict:
    return {
        "url": str(info.get("url") or "")[:500],
        "channel": str(info.get("channel") or info.get("uploader") or "")[:120],
        "title": str(info.get("title") or "")[:180],
        "ambient_score": ambient_score(info),
        "rights_basis": "documented" if has_rights_basis(info) else "unverified",
        "observed_at": str(info.get("observed_at") or "")[:60],
        "channel_is_requirement": False,
    }
