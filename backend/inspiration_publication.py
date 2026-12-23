"""Durable Private upload queue for Studio Inspirasi.

The queue is deliberately conservative: an entry is always ``private`` and can
never ask for public publication. Islamic (or otherwise religiously flagged)
content is parked in ``awaiting_human_review`` and only becomes uploadable
after an operator records explicit approval with evidence. The queue lives in
the project folder so it survives restarts and can be inspected before any
upload worker touches it.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import threading
import uuid
from typing import Any

VERSION = 1
QUEUE_FILE = "upload_queue.json"
PRIVATE_VISIBILITY = "private"
REVIEW_STATE = "awaiting_human_review"
QUEUED_STATE = "queued"
BLOCKED_STATE = "blocked"


class PublicationError(RuntimeError):
    """An upload-queue entry is unsafe or incomplete."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, limit: int = 2000) -> str:
    return " ".join(str(value or "").split())[:limit]


class UploadQueue:
    """Atomic, locked JSON queue stored inside one project directory."""

    def __init__(self, project_dir: Path | str) -> None:
        self.project_dir = Path(project_dir)
        self.path = self.project_dir / QUEUE_FILE
        self._thread_lock = threading.RLock()

    @contextmanager
    def _locked(self):
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self._thread_lock.acquire()
        try:
            with self.path.with_suffix(".lock").open("a") as handle:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._thread_lock.release()

    def read(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"version": VERSION, "items": {}}
        except (OSError, ValueError) as exc:
            raise PublicationError(f"Antrean upload tidak terbaca: {self.path.name}") from exc
        if not isinstance(payload, dict) or payload.get("version") != VERSION \
                or not isinstance(payload.get("items"), dict):
            raise PublicationError("Antrean upload tidak dikenal atau rusak.")
        return payload

    def _write(self, payload: dict[str, Any]) -> None:
        self.project_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def items(self) -> list[dict[str, Any]]:
        return list(self.read()["items"].values())

    def enqueue(self, item: dict[str, Any]) -> dict[str, Any]:
        row = validate_item(item)
        with self._locked():
            payload = self.read()
            existing = next(
                (
                    candidate for candidate in payload["items"].values()
                    if candidate.get("video_sha256") == row["video_sha256"]
                    and candidate.get("project_id") == row["project_id"]
                ),
                None,
            )
            if existing is not None:
                # Never downgrade an operator-approved entry on a retry.
                if existing.get("state") == QUEUED_STATE and row["state"] != QUEUED_STATE:
                    return existing
                row["id"] = existing["id"]
                row["created_at"] = existing.get("created_at") or row["created_at"]
            payload["items"][row["id"]] = row
            self._write(payload)
            return row

    def approve(self, item_id: str, *, operator: str, evidence: str) -> dict[str, Any]:
        operator = _text(operator, 120)
        evidence = _text(evidence, 1000)
        if not operator:
            raise PublicationError("Nama operator wajib diisi untuk menyetujui upload.")
        if len(evidence.split()) < 6:
            raise PublicationError("Bukti review manusia terlalu pendek; tulis rujukan pemeriksaan yang jelas.")
        with self._locked():
            payload = self.read()
            item = payload["items"].get(item_id)
            if not isinstance(item, dict):
                raise PublicationError("Item antrean upload tidak ditemukan.")
            if item.get("state") == BLOCKED_STATE:
                raise PublicationError("Item yang diblokir gate akurasi tidak boleh disetujui untuk upload.")
            item.update(
                state=QUEUED_STATE,
                upload_allowed=True,
                approved_at=_now(),
                approved_by=operator,
                approval_evidence=evidence,
                review=dict(item.get("review") or {}, approved=True, approved_by=operator,
                            evidence=evidence, approved_at=_now()),
                updated_at=_now(),
            )
            payload["items"][item_id] = validate_item(item)
            self._write(payload)
            return payload["items"][item_id]


def validate_item(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one queue entry and refuse anything that could go public."""
    if not isinstance(item, dict):
        raise PublicationError("Item antrean upload bukan struktur data yang valid.")
    visibility = str(item.get("visibility") or "").strip().casefold()
    if visibility != PRIVATE_VISIBILITY:
        raise PublicationError("Antrean Studio Inspirasi hanya boleh berisi upload Private.")
    if item.get("publication_allowed") is not False:
        raise PublicationError("Upload Studio Inspirasi tidak boleh diizinkan tayang publik otomatis.")
    state = str(item.get("state") or "").strip()
    if state not in {REVIEW_STATE, QUEUED_STATE, BLOCKED_STATE}:
        raise PublicationError(f"Status antrean upload tidak dikenal: {state or '-'}.")
    title = _text(item.get("title"), 100)
    if not title:
        raise PublicationError("Item antrean upload wajib punya judul.")
    video_path = _text(item.get("video_path"), 1000)
    if not video_path:
        raise PublicationError("Item antrean upload wajib menunjuk file video.")
    review = item.get("review") if isinstance(item.get("review"), dict) else {}
    if state == QUEUED_STATE and not item.get("upload_allowed"):
        raise PublicationError("Item antrean berstatus queued harus diizinkan upload.")
    if state in {REVIEW_STATE, BLOCKED_STATE} and item.get("upload_allowed"):
        raise PublicationError("Item yang menunggu review atau diblokir tidak boleh diizinkan upload.")
    now = _now()
    return {
        "version": VERSION,
        "id": _text(item.get("id"), 64) or uuid.uuid4().hex,
        "project_id": _text(item.get("project_id"), 64),
        "platform": _text(item.get("platform"), 40) or "youtube",
        "visibility": PRIVATE_VISIBILITY,
        "publication_allowed": False,
        "state": state,
        "upload_allowed": bool(item.get("upload_allowed")),
        "title": title,
        "description": _text(item.get("description"), 5000),
        "tags": [_text(tag, 80) for tag in item.get("tags") or [] if _text(tag, 80)],
        "video_path": video_path,
        "video_sha256": _text(item.get("video_sha256"), 64),
        "subtitle_path": _text(item.get("subtitle_path"), 1000),
        "duration_seconds": item.get("duration_seconds"),
        "review": {
            "required": bool(review.get("required")),
            "reasons": [_text(reason, 500) for reason in review.get("reasons") or [] if _text(reason, 500)],
            "approved": bool(review.get("approved")),
            "approved_by": _text(review.get("approved_by"), 120),
            "evidence": _text(review.get("evidence"), 1000),
            "approved_at": review.get("approved_at"),
        },
        "created_at": item.get("created_at") or now,
        "updated_at": now,
    }
