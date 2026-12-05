"""Operator consent for the slow local 3D motion queue.

3D motion renders take many minutes on a small GPU, so they get their own
queue: the dashboard asks "Ingin membuat 3D?" and the answer is honoured for a
bounded window (default three hours) before asking again. A missing or expired
answer means no 3D, so the cheaper camera-over-still render still runs.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = 1
ANSWERS = ("yes", "no")
QUESTION = "Ingin membuat 3D?"
DEFAULT_INTERVAL_HOURS = 3.0


def state_path() -> Path:
    configured = os.environ.get("THREE_D_CONSENT_PATH", "").strip()
    if configured:
        candidate = Path(configured)
        return candidate / "3d_consent.json" if candidate.is_dir() else candidate
    return Path(__file__).resolve().parent / "data" / "3d_consent.json"


def interval_hours() -> float:
    try:
        value = float(os.environ.get("THREE_D_PROMPT_INTERVAL_HOURS", DEFAULT_INTERVAL_HOURS))
    except (TypeError, ValueError):
        value = DEFAULT_INTERVAL_HOURS
    return max(0.5, min(24.0, value))


def _now(now: datetime | None) -> datetime:
    value = now or datetime.now(timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _parse(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or ""))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def empty_state() -> dict:
    return {"version": VERSION, "answer": "", "answered_at": "", "prompted_at": ""}


def load(path: Path | None = None) -> dict:
    try:
        payload = json.loads(Path(path or state_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return empty_state()
    if not isinstance(payload, dict):
        return empty_state()
    state = empty_state()
    state.update(
        answer=str(payload.get("answer") or ""),
        answered_at=str(payload.get("answered_at") or ""),
        prompted_at=str(payload.get("prompted_at") or ""),
    )
    return state


def save(state: dict, path: Path | None = None) -> None:
    target = Path(path or state_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    state = {**empty_state(), **state, "version": VERSION}
    text = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=".3d-consent-", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def status(now: datetime | None = None, path: Path | None = None) -> dict:
    """Report whether the popup is due and whether 3D is allowed right now."""
    state = load(path)
    current = _now(now)
    answered = _parse(state["answered_at"])
    reference = answered or _parse(state["prompted_at"])
    window = timedelta(hours=interval_hours())
    due = reference is None or current - reference >= window
    allowed = bool(
        state["answer"] == "yes" and answered is not None and not due
    )
    return {
        "version": VERSION,
        "question": QUESTION,
        "due": due,
        "allowed": allowed,
        "answer": state["answer"] if state["answer"] in ANSWERS else "",
        "answered_at": state["answered_at"] or None,
        "interval_hours": interval_hours(),
        "next_prompt_at": (reference + window).isoformat(timespec="seconds") if reference and not due else None,
    }


def allowed(now: datetime | None = None) -> bool:
    return bool(status(now)["allowed"])


def answer(value: str, now: datetime | None = None, path: Path | None = None) -> dict:
    if value not in ANSWERS:
        raise ValueError("Jawaban harus 'yes' atau 'no'.")
    current = _now(now)
    stamp = current.isoformat(timespec="seconds")
    save({"answer": value, "answered_at": stamp, "prompted_at": stamp}, path)
    return status(now, path)
