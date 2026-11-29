"""Build an original hours-long Ambient/Loop video by repeating one local render.

Only the short source render is authored and reviewed. The long file is made
with stream copy (no re-encode, no new claims, no duplicated talking points).
Views, watch time and monetisation are never promised by this module.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

VERSION = 1
MIN_HOURS = 1
MAX_HOURS = 12
HOUR_SECONDS = 3600
MIN_SEGMENT_SECONDS = 5
MAX_SEGMENT_SECONDS = 900


def validate_request(hours: float, segment_seconds: float) -> str | None:
    if not isinstance(hours, (int, float)) or isinstance(hours, bool) or not MIN_HOURS <= hours <= MAX_HOURS:
        return f"Durasi loop harus {MIN_HOURS}–{MAX_HOURS} jam."
    if not isinstance(segment_seconds, (int, float)) or isinstance(segment_seconds, bool):
        return "Durasi segmen tidak valid."
    if not MIN_SEGMENT_SECONDS <= segment_seconds <= MAX_SEGMENT_SECONDS:
        return f"Segmen sumber harus {MIN_SEGMENT_SECONDS}–{MAX_SEGMENT_SECONDS} detik."
    return None


def duration_seconds(path: Path, ffprobe: str = "ffprobe") -> float:
    result = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                            capture_output=True, text=True, check=True, timeout=60)
    return float(result.stdout.strip())


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stream_loop(base: Path, out: Path, repeats: int, target_seconds: float, ffmpeg: str) -> None:
    subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-fflags", "+genpts", "-stream_loop", str(repeats), "-i", str(base),
                    "-t", f"{target_seconds:.3f}", "-c", "copy", "-avoid_negative_ts", "make_zero",
                    str(out)], check=True, timeout=7200)


def build_loop_video(base: Path, out: Path, *, hours: float, segment_seconds: float,
                     hour_block_seconds: float = HOUR_SECONDS,
                     ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe",
                     max_upload_bytes: int | None = None) -> dict:
    """Repeat one reviewed render into an hours-long, single-platform loop file."""
    issue = validate_request(hours, segment_seconds)
    if issue:
        raise ValueError(issue)
    if not base.is_file():
        raise FileNotFoundError(base)
    source_duration = duration_seconds(base, ffprobe)
    if source_duration <= 0:
        raise ValueError("Segmen sumber tidak memiliki durasi yang dapat dibaca.")
    hour_block = max(segment_seconds, min(HOUR_SECONDS, hour_block_seconds))
    target_seconds = round(hours * HOUR_SECONDS, 3)
    hour_repeats = max(0, int(hour_block / source_duration) - 1)
    block_file = out.with_name(out.stem + ".hour.mp4")
    _stream_loop(base, block_file, hour_repeats, hour_block, ffmpeg)
    block_duration = duration_seconds(block_file, ffprobe)
    final_repeats = max(0, int(target_seconds / max(1.0, block_duration)) - 1)
    _stream_loop(block_file, out, final_repeats, target_seconds, ffmpeg)
    actual = duration_seconds(out, ffprobe)
    if abs(actual - target_seconds) > max(2.0, target_seconds * 0.01):
        raise RuntimeError(f"Durasi loop tidak sesuai: {actual:.1f}s vs {target_seconds:.1f}s.")
    size = out.stat().st_size
    upload_block = None
    if max_upload_bytes and size > max_upload_bytes:
        upload_block = ("File loop melebihi batas upload browser "
                        f"({size / 1048576:.0f} MB > {max_upload_bytes / 1048576:.0f} MB). "
                        "Unggah manual atau tunggu jalur upload resumable.")
    return {
        "version": VERSION,
        "long_format": "loop",
        "source_sha256": sha256(base),
        "output_sha256": sha256(out),
        "loop_hours": hours,
        "segment_seconds": round(segment_seconds, 3),
        "hour_block_seconds": hour_block,
        "source_duration_seconds": round(source_duration, 3),
        "actual_duration_seconds": round(actual, 3),
        "size_bytes": size,
        "upload_platforms": ["youtube"],
        "upload_block_reason": upload_block,
        "rights_gate_required": True,
        "independent_render_review_required": True,
        "views_guaranteed": False,
        "watch_time_guaranteed": False,
        "monetization_guaranteed": False,
    }


def write_sidecar(out: Path, record: dict) -> Path:
    path = out.with_suffix(".json")
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
