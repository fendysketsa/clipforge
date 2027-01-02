"""Checkpointed orchestration for Studio Inspirasi projects.

Each stage writes an atomic checkpoint. A failed or interrupted run resumes at
the first unfinished stage, and a stage can be reset and retried without losing
earlier work. Cron admission is bounded: one project per tick, a daily target,
and no stacking of missed slots.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import threading
from functools import partial
from typing import Any, Callable
import uuid

from cinematic import local_studio

VERSION = 1
STAGES = (
    "ingest", "dissect", "treatment", "script", "originality", "accuracy",
    "story_bible", "storyboard", "production_2d", "qc", "packaging", "upload_queue",
)
STAGE_LABELS = {
    "ingest": "Baca sumber",
    "dissect": "Bedah cerita",
    "treatment": "Treatment orisinal",
    "script": "Naskah baru",
    "originality": "Pemeriksaan orisinalitas",
    "accuracy": "Gate akurasi keagamaan",
    "story_bible": "Story Bible",
    "storyboard": "Storyboard & shot plan",
    "production_2d": "Produksi video 2D",
    "qc": "Quality control",
    "packaging": "Packaging & subtitle",
    "upload_queue": "Antrean upload Private",
}
# Stages that can only run after the accuracy gate has settled.
PRODUCTION_STAGES = STAGES[STAGES.index("story_bible"):]
PROJECT_ID = re.compile(r"[a-f0-9]{32}")
TERMINAL_STATUSES = {"completed", "blocked", "failed", "cancelled"}


class StudioError(RuntimeError):
    """Base error for the inspiration studio."""


class ProjectNotFound(StudioError):
    pass


class StageError(StudioError):
    pass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().casefold()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, *, minimum: int = 0, maximum: int | None = None) -> int:
    try:
        value = int(os.environ.get(name, "").strip())
    except ValueError:
        return default
    value = max(minimum, value)
    return min(value, maximum) if maximum is not None else value


def _env_float(name: str, default: float, *, minimum: float = 0.0) -> float:
    try:
        value = float(os.environ.get(name, "").strip())
    except ValueError:
        return default
    return max(minimum, value)


def settings() -> dict[str, Any]:
    return {
        "enabled": _env_bool("INSPIRATION_ENABLED"),
        "cron_enabled": _env_bool("INSPIRATION_CRON_ENABLED"),
        "daily_target": _env_int("INSPIRATION_DAILY_TARGET", 1, minimum=0, maximum=24),
        "cron_hour": _env_int("INSPIRATION_CRON_HOUR", 8, minimum=0, maximum=23),
        "max_seconds": _env_int("INSPIRATION_MAX_SECONDS", 300, minimum=15, maximum=3600),
        "similarity_max": _env_float("INSPIRATION_SIMILARITY_MAX", 0.18),
        "require_human_review": _env_bool("INSPIRATION_REQUIRE_HUMAN_REVIEW", True),
        "islamic_review_strict": _env_bool("INSPIRATION_ISLAMIC_REVIEW_STRICT", True),
    }


def data_root() -> Path:
    configured = os.environ.get("INSPIRATION_DATA_DIR", "").strip()
    return Path(configured) if configured else Path(__file__).resolve().parent / "data" / "inspiration"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _with_all_stages(project: dict[str, Any]) -> dict[str, Any]:
    """Backfill stages added after a project was first written.

    Older projects keep their existing checkpoints; only missing stage entries
    are created as pending, so nothing already completed is discarded.
    """
    stages = project.get("stages")
    if not isinstance(stages, dict):
        stages = {}
        project = {**project, "stages": stages}
    for stage in local_studio.stage_keys(project, STAGES):
        if stage not in stages:
            stages[stage] = {
                "status": "pending",
                "attempts": 0,
                "updated_at": project.get("updated_at") or _now(),
                "error": "",
                "checkpoint": f"stages/{stage}.json",
            }
    return project


class ProjectStore:
    """Durable project records and per-stage checkpoints."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._thread_lock = threading.RLock()

    @contextmanager
    def _locked(self):
        with self._thread_lock:
            with (self.root / ".lock").open("a") as handle:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _project_dir(self, project_id: str) -> Path:
        if not PROJECT_ID.fullmatch(str(project_id or "")):
            raise ProjectNotFound("Project inspirasi tidak ditemukan.")
        return self.root / "projects" / project_id

    def _read(self, path: Path, default: Any = None) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (OSError, ValueError) as exc:
            raise StudioError(f"Data project inspirasi tidak terbaca: {path.name}") from exc

    def _write(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)

    def create(self, source_url: str, options: dict[str, Any], *, status: str = "draft") -> dict[str, Any]:
        with self._locked():
            project_id = uuid.uuid4().hex
            now = _now()
            project = {
                "version": VERSION,
                "id": project_id,
                "source_url": source_url,
                "options": options,
                "status": status,
                "created_at": now,
                "updated_at": now,
                "stages": {
                    stage: {
                        "status": "pending",
                        "attempts": 0,
                        "updated_at": now,
                        "error": "",
                        "checkpoint": f"stages/{stage}.json",
                    }
                    for stage in local_studio.stage_keys({"options": options}, STAGES)
                },
            }
            self._write(self._project_dir(project_id) / "project.json", project)
            return project

    def project_dir(self, project_id: str) -> Path:
        """Public location of a project's checkpoints and rendered assets."""
        return self._project_dir(project_id)

    def load(self, project_id: str) -> dict[str, Any]:
        path = self._project_dir(project_id) / "project.json"
        project = self._read(path)
        if not isinstance(project, dict):
            raise ProjectNotFound("Project inspirasi tidak ditemukan.")
        return _with_all_stages(project)

    def save(self, project: dict[str, Any]) -> dict[str, Any]:
        with self._locked():
            return self._save_unlocked(project)

    def edit(self, project_id: str, *, apply=None, **changes) -> dict[str, Any]:
        with self._locked():
            project = self.load(project_id)
            project.update(changes)
            if apply:
                apply(project)
            return self._save_unlocked(project)

    def _save_unlocked(self, project: dict[str, Any]) -> dict[str, Any]:
        project = {**project, "updated_at": _now()}
        self._write(self._project_dir(project["id"]) / "project.json", project)
        return project

    def delete(self, project_id: str) -> None:
        with self._locked():
            path = self._project_dir(project_id)
            if not (path / "project.json").is_file():
                raise ProjectNotFound("Project inspirasi tidak ditemukan.")
            shutil.rmtree(path)

    def list(self) -> list[dict[str, Any]]:
        folder = self.root / "projects"
        if not folder.is_dir():
            return []
        rows = []
        for path in sorted(folder.iterdir(), reverse=True):
            if not path.is_dir() or not PROJECT_ID.fullmatch(path.name):
                continue
            try:
                rows.append(self.load(path.name))
            except (ProjectNotFound, StudioError):
                continue
        return sorted(rows, key=lambda row: row.get("created_at") or "", reverse=True)

    def stage_checkpoint(self, project_id: str, stage: str) -> dict[str, Any] | None:
        project = self.load(project_id)
        if stage not in local_studio.stage_keys(project, STAGES):
            raise StageError(f"Tahap '{stage}' tidak dikenal.")
        payload = self._read(self._project_dir(project_id) / "stages" / f"{stage}.json")
        return payload if isinstance(payload, dict) else None

    def update_stage(
        self,
        project_id: str,
        stage: str,
        *,
        status: str,
        payload: dict[str, Any] | None = None,
        error: str = "",
        increment_attempt: bool = False,
    ) -> dict[str, Any]:
        with self._locked():
            project = self.load(project_id)
            if stage not in local_studio.stage_keys(project, STAGES):
                raise StageError(f"Tahap '{stage}' tidak dikenal.")
            state = project["stages"][stage]
            state["status"] = status
            state["updated_at"] = _now()
            state["error"] = error[:2000]
            if increment_attempt:
                state["attempts"] = int(state.get("attempts") or 0) + 1
            if payload is not None:
                self._write(self._project_dir(project_id) / "stages" / f"{stage}.json", payload)
                state["checkpoint"] = f"stages/{stage}.json"
            return self._save_unlocked(project)

    def reset_from(self, project_id: str, stage: str, *, status="draft", apply=None) -> dict[str, Any]:
        with self._locked():
            project = self.load(project_id)
            stages = local_studio.stage_keys(project, STAGES)
            if stage not in stages:
                raise StageError(f"Tahap '{stage}' tidak dikenal.")
            start = stages.index(stage)
            now = _now()
            for name in stages[start:]:
                project["stages"][name].update(status="pending", error="", updated_at=now)
            project["status"] = status
            if apply:
                apply(project)
            return self._save_unlocked(project)

    def queue(self, project_id: str) -> dict[str, Any]:
        with self._locked():
            project = self.load(project_id)
            project["status"] = "queued"
            return self._save_unlocked(project)

    def cron_state(self) -> dict[str, Any]:
        payload = self._read(self.root / "cron_state.json", {})
        return payload if isinstance(payload, dict) else {}

    def save_cron_state(self, state: dict[str, Any]) -> None:
        with self._locked():
            self._write(self.root / "cron_state.json", state)


def _local_stage(stage: str, project: dict, context: dict) -> dict:
    from inspiration_treatment import local_script

    options = project["options"]
    idea = options["local_idea"]
    if stage == "ingest":
        return {"idea": idea, "transcript": "", "source_type": "original_idea"}
    if stage == "dissect":
        return {"premise": context["ingest"]["idea"], "basis": "original_idea"}
    if stage == "treatment":
        script = local_script(context["dissect"]["premise"], options)
        names = dict.fromkeys(turn["speaker"] for scene in script["scenes"] for turn in scene["dialogue"])
        return {"title": script["title"], "logline": script["logline"],
                "karakter": [{"name": name, "role": "Tokoh utama"} for name in names],
                "struktur": [{"act": "1", "beats": [scene["heading"] for scene in script["scenes"]]}],
                "screenplay": script}
    return context["treatment"]["screenplay"]


def _runner_for(stage: str) -> Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]:
    import accuracy_gate
    import inspiration_treatment
    import originality_guard
    import source_insight

    if stage == "ingest":
        return lambda project, context: source_insight.ingest_source(project["source_url"])
    if stage == "dissect":
        def dissect(project, context):
            if not (context["ingest"].get("transcript") or "").strip():
                raise StageError(
                    "Link hanya memuat metadata tanpa transkrip. Untuk mempertahankan adegan asli, "
                    "unggah file lewat Video ke 2D. Untuk cerita baru, pilih link dengan subtitel."
                )
            return source_insight.dissect_insight(context["ingest"])
        return dissect
    if stage == "treatment":
        def treatment_runner(project: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
            treatment = inspiration_treatment.build_treatment(context["dissect"])
            leak = inspiration_treatment.expressive_leak_check(treatment, context["ingest"])
            if not leak.get("passed"):
                raise inspiration_treatment.TreatmentError(
                    "Treatment membawa ekspresi/identitas sumber: "
                    + " ".join(leak.get("reasons") or ["kemiripan terlalu tinggi"])
                )
            return treatment
        return treatment_runner
    if stage == "script":
        return lambda project, context: inspiration_treatment.build_script(
            context["treatment"], options=project.get("options") or {},
        )
    if stage == "originality":
        return lambda project, context: originality_guard.guard_script(
            inspiration_treatment.script_text(context["script"]),
            str(context["ingest"].get("transcript") or ""),
            max_similarity=settings()["similarity_max"],
        )
    if stage == "accuracy":
        return lambda project, context: accuracy_gate.evaluate_claims(
            inspiration_treatment.script_text(context["script"]),
            strict=settings()["islamic_review_strict"],
        )
    if stage in PRODUCTION_STAGES:
        import inspiration_production

        if stage == "story_bible":
            return lambda project, context: inspiration_production.build_story_bible(
                context["script"], context["treatment"], project.get("options") or {},
            )
        if stage == "storyboard":
            return lambda project, context: inspiration_production.build_storyboard(
                context["script"], context["story_bible"], project.get("options") or {},
            )
        if stage == "production_2d":
            return lambda project, context: inspiration_production.render_2d(
                project, context, project_dir=Path(context["project_dir"]),
            )
        if stage == "qc":
            return lambda project, context: inspiration_production.run_qc(
                project, context, project_dir=Path(context["project_dir"]),
            )
        if stage == "packaging":
            return lambda project, context: inspiration_production.package_project(
                project, context, project_dir=Path(context["project_dir"]),
            )
        if stage == "upload_queue":
            return lambda project, context: inspiration_production.enqueue_upload(
                project, context, project_dir=Path(context["project_dir"]),
            )
    raise StageError(f"Tahap '{stage}' tidak dikenal.")


def run_project(
    project_id: str,
    store: ProjectStore,
    *,
    runners: dict[str, Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]] | None = None,
    from_stage: str | None = None,
    stages: tuple[str, ...] | list[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Run pending stages in order, resuming from saved checkpoints."""
    project = store.load(project_id)
    if local_studio.stage_labels(project):
        reservation = local_studio.start(store, project_id, from_stage)
        return local_studio.execute(store, project_id, reservation)
    if from_stage:
        project = store.reset_from(project_id, from_stage)
    if from_stage:
        selected = STAGES[STAGES.index(from_stage):]
    elif stages:
        selected = tuple(stages)
    else:
        selected = STAGES
    for stage in selected:
        if stage not in STAGES:
            raise StageError(f"Tahap '{stage}' tidak dikenal.")

    context: dict[str, Any] = {}
    for stage in STAGES:
        if project["stages"][stage]["status"] == "completed":
            checkpoint = store.stage_checkpoint(project_id, stage)
            if checkpoint is not None:
                context[stage] = checkpoint
    context["project_dir"] = str(store.project_dir(project_id))

    for stage in selected:
        state = project["stages"][stage]
        if state["status"] == "completed" and not force:
            continue
        project = store.update_stage(project_id, stage, status="running", increment_attempt=True)
        project["status"] = "running"
        project = store.save(project)
        runner = (runners or {}).get(stage)
        if runner is None and project.get("options", {}).get("local_idea") and stage in STAGES[:4]:
            runner = partial(_local_stage, stage)
        if runner is None:
            runner = _runner_for(stage)
        try:
            payload = runner(project, context)
            if not isinstance(payload, dict):
                raise StageError(f"Tahap '{stage}' tidak menghasilkan checkpoint yang valid.")
        except Exception as exc:
            store.update_stage(project_id, stage, status="failed", error=str(exc))
            failed = store.load(project_id)
            failed["status"] = "failed"
            store.save(failed)
            raise
        project = store.update_stage(project_id, stage, status="completed", payload=payload)
        context[stage] = payload

    project = store.load(project_id)
    remaining = [stage for stage in STAGES if project["stages"][stage]["status"] != "completed"]
    project["status"] = "draft" if remaining else _completion_status(_context_from(store, project_id))
    return store.save(project)


def _context_from(store: ProjectStore, project_id: str) -> dict[str, Any]:
    project = store.load(project_id)
    context = {}
    for stage in STAGES:
        if project["stages"][stage]["status"] != "completed":
            continue
        payload = store.stage_checkpoint(project_id, stage)
        if payload is not None:
            context[stage] = payload
    return context


def _completion_status(context: dict[str, Any]) -> str:
    originality = context.get("originality")
    if isinstance(originality, dict) and originality.get("passed") is False:
        return "blocked"
    accuracy = context.get("accuracy")
    if isinstance(accuracy, dict):
        if accuracy.get("blocked"):
            return "blocked"
        if accuracy.get("review_required") and not accuracy.get("human_review_approved"):
            return "review"
    upload = context.get("upload_queue")
    if isinstance(upload, dict) and upload.get("state") == "awaiting_human_review":
        return "review"
    if isinstance(upload, dict) and upload.get("state") == "blocked":
        return "blocked"
    return "completed"


def stages_for_mode(mode: str) -> tuple[str, ...]:
    normalized = (mode or "review").strip().lower()
    if normalized == "manual":
        return (STAGES[0],)
    if normalized == "full_auto":
        return STAGES
    # REVIEW stops after the accuracy gate so a human can inspect the script
    # before any production or upload work starts.
    return STAGES[: STAGES.index("accuracy") + 1]


def cron_status(store: ProjectStore, *, now: datetime | None = None) -> dict[str, Any]:
    config = settings()
    moment = now or datetime.now(timezone.utc)
    local = _local(moment)
    state = store.cron_state()
    runs = int(state.get("runs") or 0) if state.get("date") == local.date().isoformat() else 0
    queued = [row for row in store.list() if row.get("status") == "queued" and not local_studio.stage_labels(row)]
    return {
        **config,
        "date": local.date().isoformat(),
        "runs_today": runs,
        "remaining_today": max(0, config["daily_target"] - runs),
        "queued_projects": len(queued),
        "slot_due": local.hour >= config["cron_hour"],
        "last_run_at": state.get("last_run_at"),
        "last_error": state.get("last_error"),
    }


def _local(moment: datetime) -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return moment.astimezone(ZoneInfo("Asia/Jakarta"))
    except Exception:
        return moment.astimezone(timezone.utc)


def cron_tick(
    store: ProjectStore,
    *,
    now: datetime | None = None,
    runner: Callable[[str, ProjectStore], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Admit at most one queued project per tick, never catching up missed slots."""
    config = settings()
    if not config["enabled"] or not config["cron_enabled"]:
        return {"ran": False, "reason": "Cron Studio Inspirasi nonaktif."}
    moment = now or datetime.now(timezone.utc)
    local = _local(moment)
    today = local.date().isoformat()
    state = store.cron_state()
    if state.get("date") != today:
        state = {"date": today, "runs": 0, "last_run_at": state.get("last_run_at"), "last_error": ""}
    runs = int(state.get("runs") or 0)
    if local.hour < config["cron_hour"]:
        return {"ran": False, "reason": "Jam jadwal belum tiba."}
    if runs >= config["daily_target"]:
        return {"ran": False, "reason": "Target harian sudah terpenuhi; slot terlewat tidak ditumpuk."}
    queued = sorted(
        (row for row in store.list() if row.get("status") == "queued" and not local_studio.stage_labels(row)),
        key=lambda row: row.get("created_at") or "",
    )
    if not queued:
        return {"ran": False, "reason": "Tidak ada project dalam antrean."}
    project = queued[0]
    state.update(runs=runs + 1, last_run_at=moment.isoformat(), last_error="")
    store.save_cron_state(state)
    execute = runner or (lambda project_id, target: run_project(project_id, target))
    try:
        result = execute(project["id"], store)
    except Exception as exc:
        state["last_error"] = str(exc)[:1000]
        store.save_cron_state(state)
        return {"ran": True, "project_id": project["id"], "ok": False, "error": str(exc)}
    return {"ran": True, "project_id": project["id"], "ok": True, "status": result.get("status")}


def cron_loop(store: ProjectStore, stop_event: threading.Event, *, interval_seconds: float = 60.0) -> None:
    while not stop_event.is_set():
        try:
            cron_tick(store)
        except Exception:
            pass
        stop_event.wait(max(5.0, interval_seconds))
