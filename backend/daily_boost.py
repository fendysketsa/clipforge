"""Daily Boost: exactly one remix and one repair per WIB day.

This module only plans work and owns the durable daily quota. It never talks to
YouTube, starts a render, or shells out to ffmpeg, so it can be unit tested
without network access or media tooling. Runtime execution lives in ``api.py``.

The hard product rule is simple: at most two actions per Asia/Jakarta day, and
the preferred pair is one ``remix`` plus one ``repair``. A failed action may be
retried the same day, but it does not silently unlock a third slot.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any, Iterable
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")
STATE_VERSION = 1
HARD_MAX_PER_DAY = 2
KINDS = ("remix", "repair")

# ``failed``/``cancelled`` actions stay in the log for diagnosis but no longer
# occupy a slot, so a transient YouTube error cannot waste the whole day.
FAILED_STATUSES = {"failed", "cancelled", "deferred"}

_TITLE_NOISE = re.compile(
    r"(?i)\b(?:official|video|full|hd|4k|terbaru|subscribe|youtube|shorts?)\b"
)
_HASHTAG = re.compile(r"#\S+")
_BRACKETS = re.compile(r"[\[\(\{][^\]\)\}]*[\]\)\}]")


def now_wib(now: datetime | None = None) -> datetime:
    value = now or datetime.now(WIB)
    if value.tzinfo is None:
        return value.replace(tzinfo=WIB)
    return value.astimezone(WIB)


def day_key(now: datetime | None = None) -> str:
    return now_wib(now).date().isoformat()


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "updated_at": "", "days": {}}


def load_state(path: Path) -> dict[str, Any]:
    """Read state defensively; a corrupt file must not break the scheduler."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return empty_state()
    if not isinstance(payload, dict):
        return empty_state()
    days = payload.get("days")
    if not isinstance(days, dict):
        payload["days"] = {}
    payload.setdefault("version", STATE_VERSION)
    payload.setdefault("updated_at", "")
    return payload


def save_state(path: Path, state: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    state["version"] = STATE_VERSION
    state["updated_at"] = now_wib().isoformat(timespec="seconds")
    text = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True)
    fd, temporary = tempfile.mkstemp(prefix=".daily-boost-", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def prune_state(state: dict[str, Any], *, keep_days: int = 60, today: datetime | None = None) -> bool:
    """Drop old day buckets so the state file cannot grow without bound."""
    days = state.get("days")
    if not isinstance(days, dict):
        state["days"] = {}
        return True
    cutoff = now_wib(today).date() - timedelta(days=max(1, keep_days))
    removed = False
    for key in list(days):
        try:
            value = datetime.fromisoformat(str(key)).date()
        except ValueError:
            del days[key]
            removed = True
            continue
        if value < cutoff:
            del days[key]
            removed = True
    return removed


def actions_for_day(state: dict[str, Any], day: str) -> list[dict[str, Any]]:
    bucket = (state.get("days") or {}).get(day) or {}
    actions = bucket.get("actions") if isinstance(bucket, dict) else None
    if not isinstance(actions, list):
        return []
    return [action for action in actions if isinstance(action, dict)]


def active_actions(state: dict[str, Any], day: str) -> list[dict[str, Any]]:
    return [
        action
        for action in actions_for_day(state, day)
        if str(action.get("status") or "") not in FAILED_STATUSES
    ]


def remaining_slots(state: dict[str, Any], day: str, per_day: int = HARD_MAX_PER_DAY) -> int:
    limit = max(1, min(HARD_MAX_PER_DAY, int(per_day)))
    return max(0, limit - len(active_actions(state, day)))


def _recent_video_ids(
    state: dict[str, Any],
    *,
    kind: str,
    day: str,
    cooldown_days: int,
) -> set[str]:
    horizon = datetime.fromisoformat(day).date() - timedelta(days=max(0, cooldown_days))
    used: set[str] = set()
    for key, bucket in (state.get("days") or {}).items():
        try:
            when = datetime.fromisoformat(str(key)).date()
        except ValueError:
            continue
        if when < horizon or when > datetime.fromisoformat(day).date():
            continue
        actions = bucket.get("actions") if isinstance(bucket, dict) else []
        for action in actions or []:
            if not isinstance(action, dict) or action.get("kind") != kind:
                continue
            if str(action.get("status") or "") in FAILED_STATUSES:
                continue
            video_id = str(action.get("video_id") or "")
            if video_id:
                used.add(video_id)
    return used


def _parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=WIB)
    return parsed.astimezone(WIB)


def _views_per_day(view_count: int, published_at: datetime, now: datetime) -> float:
    age_days = max(1.0, (now - published_at).total_seconds() / 86400.0)
    return max(0.0, float(view_count)) / age_days


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_candidate(
    raw: dict[str, Any],
    *,
    now: datetime | None = None,
    min_age_days: int = 3,
    min_duration_seconds: int = 180,
) -> dict[str, Any] | None:
    """Turn a YouTube payload into a comparable long-form candidate."""
    if not isinstance(raw, dict):
        return None
    video_id = str(raw.get("id") or raw.get("video_id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id):
        return None
    try:
        duration = float(raw.get("duration") or raw.get("duration_seconds") or 0)
        views = int(raw.get("view_count") or raw.get("views") or 0)
    except (TypeError, ValueError):
        return None
    if duration < min_duration_seconds:
        return None
    published = _parse_datetime(raw.get("published_at") or raw.get("upload_date"))
    if published is None:
        return None
    current = now_wib(now)
    if (current - published).days < max(0, min_age_days):
        return None
    privacy = str(raw.get("privacy_status") or raw.get("availability") or "public").casefold()
    if privacy not in {"public", "any"}:
        return None
    ctr_value = _optional_float(raw.get("ctr"))
    retention_value = _optional_float(raw.get("average_view_percentage"))
    return {
        "id": video_id,
        "url": str(raw.get("url") or f"https://www.youtube.com/watch?v={video_id}"),
        "title": str(raw.get("title") or "Video tanpa judul").strip(),
        "description": str(raw.get("description") or "").strip(),
        "published_at": published.isoformat(timespec="seconds"),
        "duration_seconds": round(duration, 3),
        "view_count": views,
        "like_count": int(raw.get("like_count") or 0),
        "comment_count": int(raw.get("comment_count") or 0),
        "views_per_day": round(_views_per_day(views, published, current), 2),
        "ctr": ctr_value,
        "average_view_percentage": retention_value,
        "privacy_status": privacy,
    }


def build_candidates(
    videos: Iterable[dict[str, Any]],
    *,
    now: datetime | None = None,
    min_age_days: int = 3,
    min_duration_seconds: int = 180,
) -> list[dict[str, Any]]:
    current = now_wib(now)
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []
    for raw in videos:
        candidate = normalize_candidate(
            raw,
            now=current,
            min_age_days=min_age_days,
            min_duration_seconds=min_duration_seconds,
        )
        if candidate is None or candidate["id"] in seen:
            continue
        seen.add(candidate["id"])
        candidates.append(candidate)
    return candidates


def _repair_rank(candidate: dict[str, Any], channel_median: float) -> tuple[float, float, str]:
    """Weakest distribution first; CTR/retention sharpen the order when known."""
    views = float(candidate.get("views_per_day") or 0)
    relative = views / channel_median if channel_median > 0 else 1.0
    penalty = 0.0
    ctr = candidate.get("ctr")
    if ctr is not None:
        # CTR is a percentage (YouTube Analytics) in this codebase.
        penalty -= max(0.0, 6.0 - float(ctr)) * 0.05
    retention = candidate.get("average_view_percentage")
    if retention is not None:
        penalty -= max(0.0, 45.0 - float(retention)) * 0.01
    return (relative + penalty, views, candidate["id"])


def _remix_rank(candidate: dict[str, Any]) -> tuple[float, int, str]:
    """Proven interest first: a video that already earns views deserves remix."""
    score = float(candidate.get("views_per_day") or 0)
    ctr = candidate.get("ctr")
    if ctr is not None:
        score *= max(0.5, min(2.0, float(ctr) / 4.0))
    return (-score, -int(candidate.get("view_count") or 0), candidate["id"])


def _reason(kind: str, candidate: dict[str, Any], channel_median: float) -> str:
    views = float(candidate.get("views_per_day") or 0)
    if kind == "repair":
        comparison = "di bawah" if views < channel_median else "mendekati"
        return (
            f"{views:g} tayangan/hari {comparison} median channel "
            f"({channel_median:g}/hari); uji ulang thumbnail dan hook."
        )
    return (
        f"Momentum {views:g} tayangan/hari; potong momen paling membuat penasaran "
        "lalu arahkan penonton ke video lengkap."
    )


def _action(kind: str, candidate: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "video_id": candidate["id"],
        "url": candidate["url"],
        "title": candidate["title"],
        "reason": reason,
        "signals": {
            "view_count": candidate.get("view_count"),
            "views_per_day": candidate.get("views_per_day"),
            "duration_seconds": candidate.get("duration_seconds"),
            "published_at": candidate.get("published_at"),
            "ctr": candidate.get("ctr"),
            "average_view_percentage": candidate.get("average_view_percentage"),
        },
    }


def plan_day(
    state: dict[str, Any],
    videos: Iterable[dict[str, Any]],
    *,
    day: str | None = None,
    now: datetime | None = None,
    per_day: int = HARD_MAX_PER_DAY,
    repair_cooldown_days: int = 14,
    remix_cooldown_days: int = 7,
    min_age_days: int = 3,
    min_duration_seconds: int = 180,
) -> dict[str, Any]:
    """Return at most two actions: one repair (weakest) and one remix (strongest)."""
    current = now_wib(now)
    key = day or day_key(current)
    limit = max(1, min(HARD_MAX_PER_DAY, int(per_day)))
    candidates = build_candidates(
        videos,
        now=current,
        min_age_days=min_age_days,
        min_duration_seconds=min_duration_seconds,
    )
    views = [float(item.get("views_per_day") or 0) for item in candidates]
    channel_median = round(float(median(views)), 2) if views else 0.0
    remaining = remaining_slots(state, key, limit)
    recorded_kinds = {
        str(action.get("kind"))
        for action in active_actions(state, key)
        if str(action.get("kind")) in KINDS
    }

    planned: list[dict[str, Any]] = []
    if remaining > 0 and candidates:
        repair_used = _recent_video_ids(
            state, kind="repair", day=key, cooldown_days=repair_cooldown_days
        )
        remix_used = _recent_video_ids(
            state, kind="remix", day=key, cooldown_days=remix_cooldown_days
        )
        repair_pool = [item for item in candidates if item["id"] not in repair_used]
        remix_pool = [item for item in candidates if item["id"] not in remix_used]

        repair_pick: dict[str, Any] | None = None
        if limit >= 2 and "repair" not in recorded_kinds and repair_pool:
            repair_pick = min(repair_pool, key=lambda item: _repair_rank(item, channel_median))
            planned.append(
                _action("repair", repair_pick, _reason("repair", repair_pick, channel_median))
            )

        if "remix" not in recorded_kinds:
            # Never plan both slots for one source: with a single candidate the
            # repair wins and the remix waits for another day.
            pool = [
                item
                for item in remix_pool
                if repair_pick is None or item["id"] != repair_pick["id"]
            ]
            if pool:
                remix_pick = min(pool, key=_remix_rank)
                planned.append(
                    _action("remix", remix_pick, _reason("remix", remix_pick, channel_median))
                )

    planned = planned[:remaining]
    return {
        "day": key,
        "timezone": "Asia/Jakarta",
        "per_day": limit,
        "remaining": remaining,
        "candidate_count": len(candidates),
        "channel_median_views_per_day": channel_median,
        "actions": planned,
        "note": (
            "Maksimal dua aksi per hari: satu remix dan satu perbaikan."
            if planned
            else "Tidak ada kandidat baru yang aman untuk diproses hari ini."
        ),
    }


def claim_action(
    state: dict[str, Any],
    day: str,
    action: dict[str, Any],
    *,
    per_day: int = HARD_MAX_PER_DAY,
    status: str = "running",
) -> bool:
    """Claim one slot; the caller serializes executions (see api.daily_boost_execute)."""
    limit = max(1, min(HARD_MAX_PER_DAY, int(per_day)))
    if remaining_slots(state, day, limit) <= 0:
        return False
    kind = str(action.get("kind") or "")
    video_id = str(action.get("video_id") or "")
    if kind not in KINDS or not video_id:
        return False
    for existing in actions_for_day(state, day):
        if str(existing.get("status")) in FAILED_STATUSES:
            continue
        # One action per kind per day, and never reuse one source for both the
        # remix and the repair slot on the same day.
        if str(existing.get("kind")) == kind or str(existing.get("video_id")) == video_id:
            return False
    bucket = state.setdefault("days", {}).setdefault(day, {"actions": []})
    actions = bucket.setdefault("actions", [])
    record = dict(action)
    record.update(
        {
            "status": status,
            "created_at": now_wib().isoformat(timespec="seconds"),
            "attempts": sum(
                1
                for item in actions
                if item.get("kind") == kind and item.get("video_id") == video_id
            )
            + 1,
        }
    )
    actions.append(record)
    return True


def update_action(
    state: dict[str, Any],
    day: str,
    *,
    kind: str,
    video_id: str,
    **updates: Any,
) -> dict[str, Any] | None:
    """Update the newest matching action; returns the updated record."""
    actions = actions_for_day(state, day)
    for action in reversed(actions):
        if str(action.get("kind")) == kind and str(action.get("video_id")) == video_id:
            action.update(updates)
            action["updated_at"] = now_wib().isoformat(timespec="seconds")
            return action
    return None


def clean_title(value: str) -> str:
    text = _BRACKETS.sub(" ", str(value or ""))
    text = _HASHTAG.sub(" ", text)
    text = _TITLE_NOISE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" -_|:.")
    return text


def _first_sentence(value: str, limit: int = 68) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0].strip()
    if len(sentence) > limit:
        sentence = sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
    return sentence


def repair_copy(video: dict[str, Any]) -> dict[str, str]:
    """Deterministic, source-grounded thumbnail and hook copy for one video."""
    title = clean_title(str(video.get("title") or ""))
    compact = _first_sentence(title, 52) or "Video ini perlu dilihat lagi"
    lowered = f"{title} {video.get('description') or ''}".casefold()
    if any(word in lowered for word in ("kisah", "cerita", "nyata", "pengalaman")):
        eyebrow = "KISAH NYATA"
    elif any(word in lowered for word in ("pelajaran", "hikmah", "nasihat", "renungan")):
        eyebrow = "PELAJARAN"
    elif any(word in lowered for word in ("tutorial", "cara", "tips", "panduan")):
        eyebrow = "CARA PRAKTIS"
    else:
        eyebrow = "WAJIB TAHU"
    support = _first_sentence(str(video.get("description") or ""), 58) or "Tonton sampai akhir"
    hook = (
        _first_sentence(str(video.get("description") or ""), 90)
        or f"Kenapa {compact.rstrip('.')}? Ini yang jarang dibahas."
    )
    return {
        "eyebrow": eyebrow,
        "headline": compact,
        "support": support,
        "hook": hook,
    }


def repair_manifest(
    video: dict[str, Any],
    *,
    copy: dict[str, str],
    variants: list[dict[str, Any]],
    day: str,
    generated_at: str,
) -> dict[str, Any]:
    notes = {
        "A": "Ketegangan manusia: paling dekat dengan momen asli.",
        "B": "Bukti/objek: menonjolkan detail yang benar-benar tampak.",
        "C": "Cerita sinematik: payoff dan rasa penasaran.",
    }
    # Plan actions keep the YouTube numbers under ``signals``; read both shapes
    # so the manifest is complete whether it gets an action or a raw video.
    signals = video.get("signals") if isinstance(video.get("signals"), dict) else {}

    def value(name: str) -> Any:
        direct = video.get(name)
        return signals.get(name) if direct is None else direct

    return {
        "version": 1,
        "day": day,
        "generated_at": generated_at,
        "video": {
            "id": video.get("id") or video.get("video_id"),
            "url": video.get("url"),
            "title": video.get("title"),
            "view_count": value("view_count"),
            "views_per_day": value("views_per_day"),
            "published_at": value("published_at"),
        },
        "diagnosis": {
            "ctr": value("ctr"),
            "average_view_percentage": value("average_view_percentage"),
            "note": (
                "CTR/retensi hanya terisi bila OAuth YouTube Analytics aktif; "
                "tanpa itu urutan memakai tayangan per hari."
            ),
        },
        "copy": copy,
        "variants": [
            {
                "label": variant.get("label"),
                "path": variant.get("path"),
                "url": variant.get("url"),
                "angle": notes.get(str(variant.get("label")), ""),
            }
            for variant in variants
        ],
        "operator_steps": [
            "Bandingkan tiga varian di YouTube Studio Test & Compare.",
            "Ganti thumbnail hanya setelah memeriksa subjek dan wajah tetap autentik.",
            "Untuk hook, ucapkan ulang kalimat pembuka dari copy.hook sebelum materi lama.",
            "Jangan mengubah klaim, angka, atau peristiwa yang tidak ada di video asli.",
        ],
    }
