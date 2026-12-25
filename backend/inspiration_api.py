"""HTTP surface for Studio Inspirasi: projects, stage status, and retries."""
from __future__ import annotations

from pathlib import Path
import threading
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator
from fastapi.responses import FileResponse

import inspiration_studio
from cinematic import comic_script, local_studio, video_2d
from cinematic.local_director import Direction, IDEA, Settings, TITLE
from inspiration_publication import PublicationError, UploadQueue
from inspiration_studio import (
    ProjectNotFound,
    ProjectStore,
    STAGES,
    STAGE_LABELS,
    StudioError,
    cron_loop,
    cron_status,
    cron_tick,
    run_project,
    settings,
    stages_for_mode,
)

VERSION = 1


class StartProjectRequest(BaseModel):
    source_url: str = Field(default="", max_length=2000)
    local_idea: str = Field(default="", max_length=1600)
    niche: str = Field(default="islami", max_length=80)
    duration_seconds: int = Field(default=60, ge=15)
    style: str = Field(default="2D monokrom", max_length=120)
    language: str = Field(default="id", max_length=20)
    mode: Literal["full_auto", "review", "manual"] = "review"
    islamic: bool = True
    cinematic: Settings | None = None
    comic: comic_script.Settings | None = None

    @model_validator(mode="after")
    def one_source(self):
        self.local_idea = self.local_idea.strip()
        if self.comic is not None:
            if self.source_url or self.local_idea or self.cinematic is not None:
                raise ValueError("Project Motion Comic memakai satu naskah lokal.")
            return self
        if self.cinematic is not None:
            if self.source_url or self.local_idea:
                raise ValueError("Project Cinematic memakai ide pada pengaturan Cinematic.")
            return self
        if bool(self.source_url) == bool(self.local_idea):
            raise ValueError("Pilih satu link sumber atau satu ide lokal.")
        if self.local_idea and self.language != "id":
            raise ValueError("Produksi lokal memakai bahasa Indonesia.")
        return self

    @field_validator("source_url")
    @classmethod
    def valid_url(cls, value: str) -> str:
        if not value.strip():
            return ""
        parsed = urlparse(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Link sumber harus URL http(s) lengkap.")
        return value.strip()


class RunRequest(BaseModel):
    stage: str | None = None
    mode: Literal["full_auto", "review", "manual"] | None = None


class QueueApprovalRequest(BaseModel):
    operator: str = Field(min_length=1, max_length=120)
    evidence: str = Field(min_length=1, max_length=1000)


def _require_enabled(config: dict[str, Any]) -> None:
    if not config["enabled"]:
        raise HTTPException(503, "Studio Inspirasi nonaktif. Set INSPIRATION_ENABLED=true untuk memakai fitur ini.")


def _project_progress(project: dict[str, Any]) -> dict[str, Any]:
    stages = project.get("stages") or {}
    keys = local_studio.stage_keys(project, STAGES)
    states = [stages.get(stage, {}).get("status", "pending") for stage in keys]
    completed = sum(1 for status in states if status == "completed")
    running = next((stage for stage in keys if stages.get(stage, {}).get("status") == "running"), "")
    failed = next((stage for stage in keys if stages.get(stage, {}).get("status") == "failed"), "")
    current = running or failed or next(
        (stage for stage in keys if stages.get(stage, {}).get("status") != "completed"), "",
    )
    job = project.get("job") or {}
    fraction = job.get("shots_done", 0) / max(1, job.get("shots_total", 0)) if running == "render" else 0
    return {
        "completed": completed,
        "total": len(keys),
        "percent": min(99, round(100 * (completed + fraction) / len(keys))) if completed < len(keys) else 100,
        "current_stage": current,
    }


def _project_summary(project: dict[str, Any]) -> dict[str, Any]:
    keys = local_studio.stage_keys(project, STAGES)
    local_labels = local_studio.stage_labels(project)
    labels = local_labels or STAGE_LABELS
    return {
        "id": project["id"],
        "source_url": project["source_url"],
        "status": project["status"],
        "options": project.get("options", {}),
        "created_at": project.get("created_at"),
        "updated_at": project.get("updated_at"),
        "progress": _project_progress(project),
        **({"job": project.get("job", {})} if local_labels else {}),
        "stages": {
            stage: {
                "status": state.get("status"),
                "attempts": state.get("attempts", 0),
                "updated_at": state.get("updated_at"),
                "error": state.get("error", ""),
                "label": labels[stage],
            }
            for stage in keys
            if (state := (project.get("stages") or {}).get(stage)) is not None
        },
    }


def _llm_state() -> dict[str, Any]:
    from source_insight import ai_config
    try:
        config = ai_config()
    except Exception as exc:
        return {"configured": False, "message": str(exc)}
    return {"configured": True, "model": config.model, "base_url": config.base_url}


def create_router(root: Path, *, start_cron: bool = True) -> APIRouter:
    router = APIRouter(prefix="/api/inspiration", tags=["inspiration"])
    store = ProjectStore(root)

    if start_cron:
        config = settings()
        if config["enabled"] and config["cron_enabled"]:
            stop_event = threading.Event()
            thread = threading.Thread(
                target=cron_loop, args=(store, stop_event), name="inspiration-cron", daemon=True,
            )
            thread.start()

    def project_or_404(project_id: str) -> dict[str, Any]:
        try:
            return store.load(project_id)
        except ProjectNotFound as exc:
            raise HTTPException(404, "Project inspirasi tidak ditemukan.") from exc

    def enqueue(project_id: str, background: BackgroundTasks, *, from_stage: str | None = None,
                stages: tuple[str, ...] | None = None) -> dict[str, Any]:
        project = project_or_404(project_id)
        if local_studio.stage_labels(project):
            try:
                reservation = local_studio.start(store, project_id, from_stage)
            except local_studio.Busy as exc:
                raise HTTPException(409, str(exc)) from exc
            background.add_task(local_studio.execute, store, project_id, reservation)
            return {"accepted": True, "project_id": project_id, "status": "queued", "from_stage": from_stage}
        if from_stage:
            store.reset_from(project_id, from_stage)
        queued = store.queue(project_id)

        def execute() -> None:
            run_project(project_id, store, from_stage=from_stage, stages=stages)

        background.add_task(execute)
        return {"accepted": True, "project_id": project_id, "status": queued["status"],
                "from_stage": from_stage}

    @router.get("")
    def capabilities() -> dict[str, Any]:
        config = settings()
        return {
            "version": VERSION,
            "enabled": config["enabled"],
            "cron_enabled": config["cron_enabled"],
            "max_seconds": config["max_seconds"],
            "similarity_max": config["similarity_max"],
            "require_human_review": config["require_human_review"],
            "stages": [{"key": stage, "label": STAGE_LABELS[stage]} for stage in STAGES],
            "llm": _llm_state(),
            "video2d": {"max_bytes": video_2d.MAX_BYTES, "version": video_2d.VERSION},
            "cinematic": {"version": local_studio.VERSION, "max_seconds": min(60, config["max_seconds"]),
                          "demo": {"title": TITLE, "idea": IDEA},
                          "stages": [{"key": key, "label": label} for key, label in local_studio.STAGE_LABELS.items()]},
            "comic": {"max_seconds": min(comic_script.MAX_SECONDS, config["max_seconds"]),
                      "views": comic_script.VIEWS,
                      "demo": {"title": comic_script.TITLE, "idea": comic_script.IDEA, "script": comic_script.DEMO}},
            "publication_allowed": False,
        }

    @router.get("/projects")
    def list_projects() -> dict[str, Any]:
        _require_enabled(settings())
        return {"projects": [summarize(row) for row in store.list()]}

    @router.get("/cinematic/readiness")
    def cinematic_readiness(check_director: bool = False):
        from cinematic.local_capture import GSAP, HYPERFRAMES, installation
        from cinematic.local_director import select_model

        enabled = settings()["enabled"]
        render = {"installed": False, "hyperframes": HYPERFRAMES, "gsap": GSAP}
        director = {"checked": False}
        try:
            installation()
            render["installed"] = True
        except (OSError, RuntimeError, ValueError) as error:
            render["error"] = str(error)
        if enabled and check_director:
            director["checked"] = True
            try:
                model = select_model()
                director.update(available=True, model=model["name"], license=model["license"])
            except (OSError, ValueError) as error:
                director.update(available=False, error=str(error))
        return {"version": local_studio.VERSION, "enabled": enabled, "render": render,
                "director": director, "publication_allowed": False}

    def summarize(project):
        if (local_studio.stage_labels(project) and project["status"] in ("queued", "running")
                and not local_studio.is_active(store, project["id"])):
            project = dict(project, status="interrupted")
        return _project_summary(project)

    @router.post("/projects", status_code=201)
    def create_project(request: StartProjectRequest) -> dict[str, Any]:
        config = settings()
        _require_enabled(config)
        if request.comic is not None:
            options = request.comic
            if options.seconds > config["max_seconds"]:
                raise HTTPException(422, "Durasi melebihi batas Studio.")
            return _project_summary(store.create("", {
                "comic": options.model_dump(mode="json"), "local_idea": options.title, "niche": "Motion Comic",
                "duration_seconds": options.seconds, "panel_count": len(comic_script.parse(options.script)),
            }))
        if request.cinematic is not None:
            options = request.cinematic
            if options.seconds > config["max_seconds"]:
                raise HTTPException(422, "Durasi melebihi batas Studio.")
            return _project_summary(store.create("", {
                "cinematic": options.model_dump(mode="json"), "local_idea": IDEA if options.demo else options.idea,
                "duration_seconds": options.seconds, "niche": options.genre,
            }))
        options = {
            "niche": request.niche.strip(),
            "duration_seconds": min(request.duration_seconds, config["max_seconds"]),
            "style": request.style.strip(),
            "language": request.language.strip() or "id",
            "mode": request.mode,
            "islamic": request.islamic,
        }
        if request.local_idea:
            options["local_idea"] = request.local_idea
            options["style"] = "2D kartun"
        project = store.create(request.source_url, options, status="queued" if request.mode == "full_auto" else "draft")
        return _project_summary(project)

    @router.post("/video2d", status_code=201)
    def upload_video(video: UploadFile = File(...)):
        config = settings()
        _require_enabled(config)
        try:
            return _project_summary(video_2d.create(store, video, config["max_seconds"]))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @router.get("/projects/{project_id}/frame/{view}")
    def frame(project_id: str, view: Literal["original", "cel"]):
        _require_enabled(settings())
        project = project_or_404(project_id)
        path = store.project_dir(project_id) / "video2d" / f"{view}.jpg"
        if not project["options"].get("video2d") or not path.is_file():
            raise HTTPException(404, "Pratinjau frame belum tersedia.")
        return FileResponse(path, media_type="image/jpeg")

    @router.get("/projects/{project_id}/video")
    def preview(project_id: str, download: bool = False):
        _require_enabled(settings())
        project = project_or_404(project_id)
        cinematic = project.get("options", {}).get("cinematic")
        local = local_studio.stage_labels(project)
        if (project["stages"]["qc"]["status"] != "completed"
                or (local and project["status"] != "completed")):
            raise HTTPException(404, "Video belum lolos QC.")
        qc = store.stage_checkpoint(project_id, "qc") or {}
        root = store.project_dir(project_id).resolve()
        path = (root / qc.get("video_path", "")).resolve()
        if not qc.get("passed") or not path.is_relative_to(root) or not path.is_file() or path.suffix != ".mp4":
            raise HTTPException(404, "Video belum tersedia.")
        filename = None
        if download and local:
            name = f"ClipForge-{project_id}"
            if cinematic and cinematic["demo"]:
                name = "Pertemuan-di-Jalan-Desa"
            filename = name + ".mp4"
        return FileResponse(path, media_type="video/mp4", filename=filename)

    @router.get("/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        return summarize(project_or_404(project_id))

    @router.get("/projects/{project_id}/stages/{stage}")
    def get_stage(project_id: str, stage: str) -> dict[str, Any]:
        _require_enabled(settings())
        project = project_or_404(project_id)
        keys = local_studio.stage_keys(project, STAGES)
        if stage not in keys:
            raise HTTPException(404, "Tahap tidak dikenal.")
        if local_studio.stage_labels(project) and project["stages"][stage]["status"] != "completed":
            raise HTTPException(404, "Checkpoint tahap belum tersedia.")
        try:
            payload = store.stage_checkpoint(project_id, stage)
        except StudioError as exc:
            raise HTTPException(400, str(exc)) from exc
        if payload is None:
            raise HTTPException(404, "Checkpoint tahap belum tersedia.")
        return {"project_id": project_id, "stage": stage, "checkpoint": payload}

    @router.post("/projects/{project_id}/run", status_code=202)
    def run(project_id: str, request: RunRequest, background: BackgroundTasks) -> dict[str, Any]:
        _require_enabled(settings())
        project = project_or_404(project_id)
        if request.stage and request.stage not in local_studio.stage_keys(project, STAGES):
            raise HTTPException(400, "Tahap tidak dikenal.")
        mode = request.mode or (project.get("options") or {}).get("mode") or "review"
        stages = stages_for_mode(mode)
        return enqueue(project_id, background, from_stage=request.stage, stages=stages)

    @router.post("/projects/{project_id}/stages/{stage}/retry", status_code=202)
    def retry_stage(project_id: str, stage: str, background: BackgroundTasks) -> dict[str, Any]:
        _require_enabled(settings())
        project = project_or_404(project_id)
        if stage not in local_studio.stage_keys(project, STAGES):
            raise HTTPException(404, "Tahap tidak dikenal.")
        return enqueue(project_id, background, from_stage=stage)

    def require_cinematic(project_id):
        _require_enabled(settings())
        project = project_or_404(project_id)
        if not project.get("options", {}).get("cinematic"):
            raise HTTPException(404, "Project Cinematic tidak ditemukan.")
        return project

    @router.post("/projects/{project_id}/cancel")
    def cancel_local(project_id: str):
        _require_enabled(settings())
        if not local_studio.stage_labels(project_or_404(project_id)):
            raise HTTPException(404, "Project render lokal tidak ditemukan.")
        return {"project": summarize(local_studio.cancel(store, project_id))}

    @router.put("/projects/{project_id}/comic/artwork/{panel_index}")
    def put_comic_artwork(project_id: str, panel_index: int, image: UploadFile = File(...)):
        from cinematic.comic_studio import save_artwork

        _require_enabled(settings())
        if not project_or_404(project_id).get("options", {}).get("comic"):
            raise HTTPException(404, "Project Motion Comic tidak ditemukan.")
        try:
            save_artwork(store, project_id, panel_index, image.file)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except local_studio.Busy as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"project": summarize(project_or_404(project_id)), "panel": panel_index}

    @router.get("/projects/{project_id}/cinematic/direction")
    def get_direction(project_id: str):
        require_cinematic(project_id)
        try:
            return local_studio.manual_direction(store, project_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.put("/projects/{project_id}/cinematic/direction")
    def put_direction(project_id: str, direction: Direction):
        require_cinematic(project_id)
        try:
            return local_studio.manual_direction(store, project_id, direction)
        except (ValueError, local_studio.Busy) as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/projects/{project_id}/queue")
    def queue_project(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        if local_studio.stage_labels(project_or_404(project_id)):
            raise HTTPException(409, "Jalankan render lokal langsung dari Studio.")
        return {"project": _project_summary(store.queue(project_id))}

    @router.get("/projects/{project_id}/upload-queue")
    def get_upload_queue(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        if local_studio.stage_labels(project_or_404(project_id)):
            return {"project_id": project_id, "publication_allowed": False, "items": []}
        try:
            items = UploadQueue(store.project_dir(project_id)).items()
        except PublicationError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"project_id": project_id, "publication_allowed": False, "items": items}

    @router.post("/projects/{project_id}/upload-queue/{item_id}/approve")
    def approve_upload(project_id: str, item_id: str, request: QueueApprovalRequest) -> dict[str, Any]:
        _require_enabled(settings())
        if local_studio.stage_labels(project_or_404(project_id)):
            raise HTTPException(409, "Project render lokal tidak masuk antrean publikasi.")
        try:
            item = UploadQueue(store.project_dir(project_id)).approve(
                item_id, operator=request.operator, evidence=request.evidence,
            )
        except PublicationError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"project_id": project_id, "item": item, "publication_allowed": False}

    @router.get("/cron/status")
    def get_cron_status() -> dict[str, Any]:
        return {"enabled": settings()["enabled"], "cron": cron_status(store)}

    @router.post("/cron/tick")
    def trigger_cron(background: BackgroundTasks, execute: bool = False) -> dict[str, Any]:
        _require_enabled(settings())
        if not execute:
            return {"accepted": False, "executed": False, "cron": cron_status(store)}
        background.add_task(cron_tick, store)
        return {"accepted": True, "executed": True}

    return router
