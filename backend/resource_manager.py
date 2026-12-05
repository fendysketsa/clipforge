"""Operator-configurable resource governor for ClipForge heavy renders.

The governor never stops a running job. It only delays the *start* of the next
heavy render while the laptop is already busy, low on free RAM, or under memory
/ CPU pressure. Thresholds come from environment defaults and can be changed
from the Settings page; the override is persisted in ``data`` so it survives a
rebuild.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Callable

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SETTINGS_PATH = BASE_DIR / "data" / "resource-manager.json"

_LOCK = threading.RLock()
_ACTIVE: dict[str, float] = {}
_CPU_SAMPLE_LOCK = threading.Lock()
_CPU_SAMPLE: tuple[float, float] | None = None
_CPU_SAMPLE_AT = 0.0

_PRESSURE_FIELDS = ("avg10", "avg60", "avg300")


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(float(os.environ.get(name, str(default))))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def settings_path() -> Path:
    """Location of the durable operator override."""
    override = os.environ.get("FENDY_CLIPPER_RM_SETTINGS_PATH", "").strip()
    return Path(override) if override else DEFAULT_SETTINGS_PATH


@dataclass(frozen=True)
class Settings:
    enabled: bool = False
    cpu_soft_percent: float = 70.0
    pressure_percent: float = 85.0
    min_available_mb: int = 3072
    max_heavy_jobs: int = 1
    poll_seconds: float = 5.0
    max_wait_seconds: int = 1800

    def clamped(self) -> "Settings":
        return replace(
            self,
            cpu_soft_percent=max(5.0, min(99.0, float(self.cpu_soft_percent))),
            pressure_percent=max(5.0, min(99.0, float(self.pressure_percent))),
            min_available_mb=max(256, min(262144, int(self.min_available_mb))),
            max_heavy_jobs=max(1, min(8, int(self.max_heavy_jobs))),
            poll_seconds=max(1.0, min(60.0, float(self.poll_seconds))),
            max_wait_seconds=max(0, min(86400, int(self.max_wait_seconds))),
        )

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def env_settings() -> Settings:
    return Settings(
        enabled=_env_bool("FENDY_CLIPPER_RM_ENABLED", False),
        cpu_soft_percent=_env_float("FENDY_CLIPPER_RM_CPU_SOFT_PERCENT", 70.0),
        pressure_percent=_env_float("FENDY_CLIPPER_RM_PRESSURE_PERCENT", 85.0),
        min_available_mb=_env_int("FENDY_CLIPPER_RM_MIN_AVAILABLE_MB", 3072),
        max_heavy_jobs=_env_int("FENDY_CLIPPER_RM_MAX_HEAVY_JOBS", 1),
        poll_seconds=_env_float("FENDY_CLIPPER_RM_POLL_SECONDS", 5.0),
        max_wait_seconds=_env_int("FENDY_CLIPPER_RM_MAX_WAIT_SECONDS", 1800),
    ).clamped()


def load_settings() -> Settings:
    """Environment defaults overlaid with the persisted operator override."""
    base = env_settings()
    path = settings_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return base
    if not isinstance(payload, dict):
        return base
    values = base.as_dict()
    for key in values:
        if key in payload:
            values[key] = payload[key]
    try:
        return Settings(**values).clamped()  # type: ignore[arg-type]
    except TypeError:
        return base


def save_settings(updates: dict[str, object]) -> Settings:
    """Persist a validated override atomically and return the new settings."""
    current = load_settings().as_dict()
    for key in current:
        if key in updates and updates[key] is not None:
            current[key] = updates[key]
    settings = Settings(**current).clamped()  # type: ignore[arg-type]
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {**settings.as_dict(), "updated_at": iso_now()},
        ensure_ascii=False,
        indent=2,
    )
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(payload + "\n", encoding="utf-8")
    temp_path.replace(path)
    return settings


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def _read_pressure(name: str) -> float:
    """Largest ``some`` stall percentage for CPU/memory PSI, or 0."""
    try:
        lines = Path(f"/proc/pressure/{name}").read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0.0
    for line in lines:
        if not line.startswith("some "):
            continue
        values: dict[str, float] = {}
        for field in line.split()[1:]:
            key, _, raw = field.partition("=")
            if key in _PRESSURE_FIELDS:
                try:
                    values[key] = float(raw)
                except ValueError:
                    values[key] = 0.0
        return round(values.get("avg10", 0.0), 2)
    return 0.0


def _read_mem_available_mb() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    return 0.0


def _read_load1() -> float:
    try:
        return round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        return 0.0


_last_cpu_percent: float | None = None


def _read_cpu_percent() -> float | None:
    """CPU busy percentage since the previous sample (None on the first call)."""
    global _CPU_SAMPLE, _CPU_SAMPLE_AT, _last_cpu_percent
    try:
        fields = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()
        numbers = [int(value) for value in fields[1:]]
    except (OSError, ValueError, IndexError):
        return None
    total = sum(numbers)
    idle = numbers[3] + (numbers[4] if len(numbers) > 4 else 0)
    now = time.monotonic()
    with _CPU_SAMPLE_LOCK:
        previous = _CPU_SAMPLE
        elapsed = now - _CPU_SAMPLE_AT
        if previous is None or elapsed < 0.4:
            busy = _last_cpu_percent
        else:
            total_delta = total - previous[0]
            idle_delta = idle - previous[1]
            busy = None if total_delta <= 0 else round(
                max(0.0, min(100.0, (total_delta - idle_delta) * 100.0 / total_delta)),
                2,
            )
            _last_cpu_percent = busy
        _CPU_SAMPLE = (total, idle)
        _CPU_SAMPLE_AT = now
        return busy


def active_heavy_jobs() -> int:
    with _LOCK:
        return len(_ACTIVE)


@dataclass(frozen=True)
class Snapshot:
    at: str
    cpu_percent: float | None
    cpu_pressure: float
    memory_pressure: float
    available_mb: float
    load1: float
    active_heavy_jobs: int

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def sample() -> Snapshot:
    return Snapshot(
        at=iso_now(),
        cpu_percent=_read_cpu_percent(),
        cpu_pressure=_read_pressure("cpu"),
        memory_pressure=_read_pressure("memory"),
        available_mb=_read_mem_available_mb(),
        load1=_read_load1(),
        active_heavy_jobs=active_heavy_jobs(),
    )


def admission_reasons(snapshot: Snapshot, settings: Settings) -> list[str]:
    """Human-readable blockers; empty means a heavy job may start now."""
    reasons: list[str] = []
    if snapshot.active_heavy_jobs >= settings.max_heavy_jobs:
        reasons.append(
            f"heavy limit {settings.max_heavy_jobs} job already active"
        )
    if snapshot.cpu_percent is not None and snapshot.cpu_percent > settings.cpu_soft_percent:
        reasons.append(
            f"CPU {snapshot.cpu_percent:.0f}% > soft {settings.cpu_soft_percent:.0f}%"
        )
    pressure = max(snapshot.cpu_pressure, snapshot.memory_pressure)
    if pressure >= settings.pressure_percent:
        reasons.append(
            f"pressure {pressure:.0f}% >= {settings.pressure_percent:.0f}%"
        )
    if snapshot.available_mb < settings.min_available_mb:
        reasons.append(
            f"RAM available {snapshot.available_mb:.0f} MB < {settings.min_available_mb} MB"
        )
    return reasons


def can_start_heavy(
    settings: Settings | None = None,
    snapshot: Snapshot | None = None,
) -> tuple[bool, list[str], Snapshot, Settings]:
    settings = settings or load_settings()
    snapshot = snapshot or sample()
    if not settings.enabled:
        return True, [], snapshot, settings
    reasons = admission_reasons(snapshot, settings)
    return not reasons, reasons, snapshot, settings


def wait_for_capacity(
    job_id: str,
    is_cancelled: Callable[[], bool] | None = None,
    on_wait: Callable[[Snapshot, list[str], float], None] | None = None,
) -> bool:
    """Block until a heavy slot is safe, or return False if cancelled.

    The limit is deliberately soft: after ``max_wait_seconds`` the job is
    admitted with the current pressure recorded by the caller. Active renders
    are never terminated. When the governor is disabled this is a no-op that
    still records the job in the active counter for status reporting.
    """
    settings = load_settings()
    started = time.monotonic()
    announced: set[str] = set()
    while True:
        snapshot = sample()
        reasons = admission_reasons(snapshot, settings) if settings.enabled else []
        if not reasons:
            break
        if is_cancelled is not None and is_cancelled():
            return False
        waited = time.monotonic() - started
        if settings.max_wait_seconds and waited >= settings.max_wait_seconds:
            if on_wait is not None:
                on_wait(
                    snapshot,
                    reasons + ["soft wait limit reached; starting with current pressure"],
                    waited,
                )
            break
        signature = "|".join(reasons)
        if on_wait is not None and signature not in announced:
            announced.add(signature)
            on_wait(snapshot, reasons, waited)
        time.sleep(settings.poll_seconds)
    with _LOCK:
        _ACTIVE[job_id] = time.monotonic()
    return True


def release_capacity(job_id: str) -> None:
    with _LOCK:
        _ACTIVE.pop(job_id, None)


def status() -> dict[str, object]:
    settings = load_settings()
    snapshot = sample()
    reasons = admission_reasons(snapshot, settings) if settings.enabled else []
    return {
        "version": 1,
        "enabled": settings.enabled,
        "limits": settings.as_dict(),
        "snapshot": snapshot.as_dict(),
        "admission": {
            "allowed": not reasons,
            "reasons": reasons,
            "soft": True,
            "never_terminates_active_jobs": True,
        },
        "active_job_ids": sorted(_ACTIVE),
    }
