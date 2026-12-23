"""Ingest source metadata/subtitles and dissect narrative insight.

This module only reads metadata and captions. It never downloads audiovisual
media, so a source flagged as reference-only can still be used for research
while nothing from it can reach a rendered video.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import html
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import source_rights
from llm import AIConfig, chat_completion, extract_json

VERSION = 1
MAX_CAPTION_BYTES = 5 * 1024 * 1024
MAX_DISSECTION_CHARS = 16_000
PREFERRED_CAPTION_LANGUAGES = ("id", "id-ID", "en", "en-US")
CAPTION_EXTENSIONS = ("vtt", "srt", "json3", "ttml", "xml")


class InsightError(RuntimeError):
    """A source could not be ingested or dissected for a real reason."""


class SourceIngestError(InsightError):
    pass


class DissectionError(InsightError):
    pass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().casefold()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def inspiration_enabled() -> bool:
    return _env_bool("INSPIRATION_ENABLED")


def ai_config() -> AIConfig:
    """Resolve the same local/remote chat provider the rest of the app uses."""
    base_url = (
        os.environ.get("INSPIRATION_AI_BASE_URL", "").strip()
        or os.environ.get("DEFAULT_AI_BASE_URL", "").strip()
    )
    model = (
        os.environ.get("INSPIRATION_AI_MODEL", "").strip()
        or os.environ.get("DEFAULT_AI_MODEL", "").strip()
    )
    api_key = (
        os.environ.get("INSPIRATION_AI_API_KEY", "").strip()
        or os.environ.get("OPENAI_API_KEY", "").strip()
    )
    if not base_url or not model:
        raise InsightError(
            "Model AI belum dikonfigurasi. Set INSPIRATION_AI_BASE_URL/INSPIRATION_AI_MODEL "
            "atau DEFAULT_AI_BASE_URL/DEFAULT_AI_MODEL."
        )
    try:
        timeout = max(10.0, float(os.environ.get("INSPIRATION_AI_TIMEOUT_SECONDS", "180")))
    except ValueError:
        timeout = 180.0
    return AIConfig(
        enabled=True,
        base_url=base_url,
        model=model,
        api_key=api_key,
        timeout=timeout,
    )


def _valid_source_url(value: str) -> str:
    url = str(value or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise SourceIngestError("Link sumber harus berupa URL http(s) yang lengkap.")
    return url


def _canonical_source_url(metadata: dict[str, Any], fallback: str) -> str:
    for key in ("webpage_url", "original_url", "url"):
        value = str(metadata.get(key) or "").strip()
        if value:
            return value
    return fallback


def load_source_metadata(url: str) -> dict[str, Any]:
    """Read metadata through the existing clipper transport, without media."""
    try:
        from clipper import fetch_metadata
    except Exception as exc:  # pragma: no cover - import failure depends on env
        raise SourceIngestError(f"Pembaca metadata sumber tidak tersedia: {exc}") from exc
    try:
        metadata = fetch_metadata(url)
    except Exception as exc:
        raise SourceIngestError(f"Metadata sumber gagal dibaca: {exc}") from exc
    if not isinstance(metadata, dict) or not metadata:
        raise SourceIngestError("Metadata sumber kosong atau tidak valid.")
    return metadata


def _caption_tracks(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    tracks: list[dict[str, Any]] = []
    for kind in ("subtitles", "automatic_captions"):
        catalogue = metadata.get(kind)
        if not isinstance(catalogue, dict):
            continue
        for language, entries in catalogue.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict) or not str(entry.get("url") or "").strip():
                    continue
                extension = str(entry.get("ext") or "").strip().lower()
                if extension and extension not in CAPTION_EXTENSIONS:
                    continue
                tracks.append({
                    "language": str(language),
                    "kind": "manual" if kind == "subtitles" else "automatic",
                    "ext": extension or "vtt",
                    "url": str(entry["url"]),
                    "name": str(entry.get("name") or ""),
                })
    return tracks


def choose_caption_track(
    metadata: dict[str, Any], preferred: tuple[str, ...] = PREFERRED_CAPTION_LANGUAGES,
) -> dict[str, Any] | None:
    tracks = _caption_tracks(metadata)
    if not tracks:
        return None

    def rank(track: dict[str, Any]) -> tuple[int, int, int]:
        language = track["language"].casefold()
        preference = next(
            (index for index, item in enumerate(preferred) if language == item.casefold()),
            len(preferred),
        )
        if preference == len(preferred):
            preference = next(
                (index for index, item in enumerate(preferred) if language.startswith(item.casefold())),
                len(preferred) + 1,
            )
        return (0 if track["kind"] == "manual" else 1, preference, 0 if track["ext"] == "vtt" else 1)

    return sorted(tracks, key=rank)[0]


def load_caption_text(track: dict[str, Any]) -> str:
    url = str(track.get("url") or "")
    request = urllib.request.Request(url, headers={"User-Agent": "ClipForge-Insight/1"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read(MAX_CAPTION_BYTES + 1)
    except Exception as exc:
        raise SourceIngestError(f"Subtitle sumber gagal diambil: {exc}") from exc
    if len(raw) > MAX_CAPTION_BYTES:
        raise SourceIngestError("Subtitle sumber melebihi batas ukuran yang aman.")
    return raw.decode("utf-8", errors="replace")


def _clean_caption_line(line: str) -> str:
    line = html.unescape(line)
    line = re.sub(r"<[^>]+>", "", line)
    line = re.sub(r"\{\\[^}]*\}", "", line)
    return re.sub(r"\s+", " ", line).strip()


def parse_caption(text: str, extension: str = "") -> str:
    """Return plain transcript text from VTT, SRT, json3, or TTML captions."""
    extension = extension.strip().lower()
    raw = text or ""
    if extension in {"json3", "json"} or raw.lstrip().startswith("{"):
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise SourceIngestError("Format subtitle json3 tidak valid.") from exc
        rows: list[str] = []
        for event in payload.get("events", []) if isinstance(payload, dict) else []:
            if not isinstance(event, dict):
                continue
            segments = event.get("segs")
            if isinstance(segments, list):
                rows.append("".join(str(segment.get("utf8") or "") for segment in segments if isinstance(segment, dict)))
            elif event.get("aAppend") is None and isinstance(event.get("utf8"), str):
                rows.append(event["utf8"])
        return _dedupe_rows(rows)

    rows = []
    for line in raw.splitlines():
        clean = _clean_caption_line(line)
        if not clean or clean.isdigit() or clean.upper() == "WEBVTT":
            continue
        if clean.startswith(("NOTE ", "STYLE", "REGION")):
            continue
        if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->", clean):
            continue
        if re.match(r"^[\w-]+:\s*\S+", clean) and "-->" not in clean and ":" not in clean.split()[0]:
            # TTML/XML attributes such as begin="..." are not spoken text.
            if re.match(r"^[a-zA-Z-]+=", clean):
                continue
        rows.append(clean)
    return _dedupe_rows(rows)


def _dedupe_rows(rows: list[str]) -> str:
    kept: list[str] = []
    for row in rows:
        row = re.sub(r"\s+", " ", row).strip()
        if not row or (kept and row == kept[-1]):
            continue
        kept.append(row)
    return "\n".join(kept).strip()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def rights_assessment(metadata: dict[str, Any]) -> dict[str, Any]:
    """Record whether the source may ever be reused as media, or research only."""
    source_url = _canonical_source_url(metadata, "")
    reasons = source_rights.source_rights_risk_reasons(metadata)
    refusal = source_rights.source_media_reuse_rejection_reason(metadata)
    try:
        risk_level = source_rights.copyright_risk_level(metadata)
    except Exception:
        risk_level = "UNKNOWN"
    try:
        record = source_rights.youtube_source_rights_record(source_url) if source_url else None
    except Exception:
        record = None
    media_reuse_allowed = bool(record) and risk_level == "LOW" and not reasons and not refusal
    decision = "cleared_for_media" if media_reuse_allowed else "reference_only"
    return {
        "decision": decision,
        "risk_level": risk_level,
        "reasons": list(dict.fromkeys([*([refusal] if refusal else []), *reasons])),
        "media_reuse_allowed": media_reuse_allowed,
        "insight_use_allowed": True,
        "evidence_recorded": bool(record),
        "note": (
            "Sumber hanya untuk riset ide; tidak ada aset sumber yang boleh masuk ke video hasil."
            if decision == "reference_only"
            else "Bukti hak operasional tercatat; Studio Inspirasi tetap tidak menyalin aset sumber."
        ),
    }


def _metadata_summary(metadata: dict[str, Any]) -> dict[str, Any]:
    try:
        duration = int(float(metadata.get("duration") or 0))
    except (TypeError, ValueError):
        duration = 0
    return {
        "title": re.sub(r"\s+", " ", str(metadata.get("title") or "")).strip(),
        "uploader": re.sub(r"\s+", " ", str(metadata.get("uploader") or metadata.get("channel") or "")).strip(),
        "channel_id": str(metadata.get("channel_id") or metadata.get("uploader_id") or "").strip(),
        "duration_seconds": max(0, duration),
        "description": re.sub(r"\s+", " ", str(metadata.get("description") or "")).strip(),
        "language": str(metadata.get("language") or "").strip(),
    }


def build_insight_record(
    metadata: dict[str, Any],
    transcript: str,
    *,
    source_url: str = "",
    caption: dict[str, Any] | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """Build a durable insight record from already-read metadata and captions."""
    url = _canonical_source_url(metadata, _valid_source_url(source_url) if source_url else "")
    if not url:
        raise SourceIngestError("URL sumber tidak dikenali.")
    summary = _metadata_summary(metadata)
    clean_transcript = _dedupe_rows(transcript.splitlines())
    fingerprint_basis = clean_transcript or "\n".join(
        [summary["title"], summary["uploader"], summary["description"]]
    )
    return {
        "version": VERSION,
        "source_url": url,
        "source_id": _source_identity(url),
        "title": summary["title"],
        "uploader": summary["uploader"],
        "channel_id": summary["channel_id"],
        "duration_seconds": summary["duration_seconds"],
        "description": summary["description"],
        "language": (caption or {}).get("language") or summary["language"],
        "caption": {
            "kind": (caption or {}).get("kind", ""),
            "language": (caption or {}).get("language", ""),
            "ext": (caption or {}).get("ext", ""),
        },
        "transcript": clean_transcript,
        "transcript_available": bool(clean_transcript),
        "transcript_chars": len(clean_transcript),
        "sha256": _sha256_text(f"{url}\n{fingerprint_basis}"),
        "rights": rights_assessment(metadata),
        "media_downloaded": False,
        "captured_at": captured_at or datetime.now(timezone.utc).isoformat(),
    }


def _source_identity(url: str) -> str:
    try:
        from source_download import source_id
        identity = source_id(url)
    except Exception:
        identity = ""
    if identity:
        return identity
    parsed = urlparse(url)
    return _sha256_text(f"{parsed.netloc}{parsed.path}")[:16]


def ingest_source(
    url: str,
    *,
    metadata_loader: Callable[[str], dict[str, Any]] | None = None,
    caption_loader: Callable[[dict[str, Any]], str] | None = None,
    preferred_languages: tuple[str, ...] = PREFERRED_CAPTION_LANGUAGES,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """Read metadata and the best available caption track; never fetch media."""
    source_url = _valid_source_url(url)
    metadata = (metadata_loader or load_source_metadata)(source_url)
    if not isinstance(metadata, dict) or not metadata:
        raise SourceIngestError("Metadata sumber tidak terbaca.")
    track = choose_caption_track(metadata, preferred_languages)
    transcript = ""
    if track is not None:
        raw_caption = (caption_loader or load_caption_text)(track)
        transcript = parse_caption(raw_caption, track.get("ext", ""))
    return build_insight_record(
        metadata,
        transcript,
        source_url=source_url,
        caption=track,
        captured_at=captured_at,
    )


DISSECTION_SCHEMA = {
    "tema": ["string"],
    "premis": "string",
    "beats": [{"label": "string", "summary": "string"}],
    "arketipe_tokoh": [{"peran": "string", "arketipe": "string", "fungsi": "string"}],
    "pesan": ["string"],
    "niche_guess": "string",
}


def _dissection_prompt(record: dict[str, Any]) -> list[dict[str, str]]:
    transcript = str(record.get("transcript") or "")[:MAX_DISSECTION_CHARS]
    basis = transcript or f"Judul: {record.get('title', '')}\nDeskripsi: {record.get('description', '')}"
    return [
        {
            "role": "system",
            "content": (
                "Anda analis struktur cerita. Ambil hanya ide abstrak: tema, premis, urutan beat, "
                "arketipe tokoh, dan pesan. Jangan menyalin kalimat, nama tokoh, atau detail ekspresif "
                "sumber. Balas JSON ketat: tema (array string), premis (string), beats (array objek "
                "label+summary), arketipe_tokoh (array objek peran+arketipe+fungsi), pesan (array string), "
                "niche_guess (string)."
            ),
        },
        {"role": "user", "content": f"Bahan analisis (maks {MAX_DISSECTION_CHARS} karakter):\n{basis}"},
    ]


def _string_list(value: Any, field: str, *, minimum: int = 1) -> list[str]:
    if not isinstance(value, list):
        raise DissectionError(f"Hasil analisis tidak memuat '{field}' berupa daftar.")
    rows = [re.sub(r"\s+", " ", str(item)).strip() for item in value if str(item).strip()]
    if len(rows) < minimum:
        raise DissectionError(f"Hasil analisis tidak memuat '{field}' yang cukup.")
    return rows


def normalize_dissection(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise DissectionError("Model tidak mengembalikan objek analisis yang valid.")
    beats = payload.get("beats")
    if not isinstance(beats, list) or not beats:
        raise DissectionError("Hasil analisis tidak memuat beats cerita.")
    normalized_beats = []
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        summary = re.sub(r"\s+", " ", str(beat.get("summary") or beat.get("ringkasan") or "")).strip()
        label = re.sub(r"\s+", " ", str(beat.get("label") or beat.get("nama") or "Beat")).strip()
        if summary:
            normalized_beats.append({"label": label or "Beat", "summary": summary})
    if not normalized_beats:
        raise DissectionError("Beats cerita tidak berisi ringkasan yang dapat dipakai.")
    archetypes = payload.get("arketipe_tokoh")
    if not isinstance(archetypes, list) or not archetypes:
        raise DissectionError("Hasil analisis tidak memuat arketipe tokoh.")
    normalized_archetypes = []
    for row in archetypes:
        if not isinstance(row, dict):
            continue
        role = re.sub(r"\s+", " ", str(row.get("peran") or row.get("role") or "")).strip()
        archetype = re.sub(r"\s+", " ", str(row.get("arketipe") or row.get("archetype") or "")).strip()
        function = re.sub(r"\s+", " ", str(row.get("fungsi") or row.get("function") or "")).strip()
        if role or archetype:
            normalized_archetypes.append({"peran": role or "Tokoh", "arketipe": archetype or "Belum jelas", "fungsi": function})
    if not normalized_archetypes:
        raise DissectionError("Arketipe tokoh tidak berisi data yang dapat dipakai.")
    premise = re.sub(r"\s+", " ", str(payload.get("premis") or payload.get("premise") or "")).strip()
    if not premise:
        raise DissectionError("Hasil analisis tidak memuat premis.")
    return {
        "tema": _string_list(payload.get("tema") or payload.get("themes"), "tema"),
        "premis": premise,
        "beats": normalized_beats,
        "arketipe_tokoh": normalized_archetypes,
        "pesan": _string_list(payload.get("pesan") or payload.get("messages"), "pesan"),
        "niche_guess": re.sub(r"\s+", " ", str(payload.get("niche_guess") or "")).strip(),
    }


def dissect_insight(
    record: dict[str, Any],
    *,
    config: AIConfig | None = None,
    completion: Callable[..., str] | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Ask the configured app model for an abstract story dissection."""
    if not isinstance(record, dict) or not str(record.get("source_url") or "").strip():
        raise DissectionError("Record insight tidak valid.")
    active = config or ai_config()
    if not active.enabled or not active.base_url or not active.model:
        raise DissectionError("Model AI belum dikonfigurasi untuk analisis insight.")
    call = completion or chat_completion
    try:
        raw = call(active, _dissection_prompt(record), json_mode=True, temperature=0.2)
        payload = extract_json(raw)
    except DissectionError:
        raise
    except Exception as exc:
        raise DissectionError(f"Analisis insight gagal: {exc}") from exc
    dissection = normalize_dissection(payload)
    return {
        "version": VERSION,
        "source_url": record.get("source_url"),
        "source_sha256": record.get("sha256"),
        "basis": "transcript" if record.get("transcript") else "metadata_only",
        "model": active.model,
        "dissection": dissection,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
    }


def save_record(path: Path, payload: dict[str, Any]) -> Path:
    """Atomically persist one insight record."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path
