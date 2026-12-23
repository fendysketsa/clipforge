"""HTTP surface for Studio Inspirasi: projects, stage status, and retries."""
from __future__ import annotations

from pathlib import Path
import threading
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field, field_validator

import inspiration_studio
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
    source_url: str = Field(min_length=1, max_length=2000)
    niche: str = Field(default="islami", max_length=80)
    duration_seconds: int = Field(default=60, ge=15)
    style: str = Field(default="2D monokrom", max_length=120)
    language: str = Field(default="id", max_length=20)
    mode: Literal["full_auto", "review", "manual"] = "review"
    islamic: bool = True

    @field_validator("source_url")
    @classmethod
    def valid_url(cls, value: str) -> str:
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
    states = [stages.get(stage, {}).get("status", "pending") for stage in STAGES]
    completed = sum(1 for status in states if status == "completed")
    running = next((stage for stage in STAGES if stages.get(stage, {}).get("status") == "running"), "")
    failed = next((stage for stage in STAGES if stages.get(stage, {}).get("status") == "failed"), "")
    current = running or failed or next(
        (stage for stage in STAGES if stages.get(stage, {}).get("status") != "completed"), "",
    )
    return {
        "completed": completed,
        "total": len(STAGES),
        "percent": round(100 * completed / len(STAGES)) if STAGES else 0,
        "current_stage": current,
    }


def _project_summary(project: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": project["id"],
        "source_url": project["source_url"],
        "status": project["status"],
        "options": project.get("options", {}),
        "created_at": project.get("created_at"),
        "updated_at": project.get("updated_at"),
        "progress": _project_progress(project),
        "stages": {
            stage: {
                "status": state.get("status"),
                "attempts": state.get("attempts", 0),
                "updated_at": state.get("updated_at"),
                "error": state.get("error", ""),
                "label": STAGE_LABELS[stage],
            }
            for stage, state in (project.get("stages") or {}).items()
            if stage in STAGES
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
        project_or_404(project_id)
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
            "publication_allowed": False,
        }

    @router.get("/projects")
    def list_projects() -> dict[str, Any]:
        _require_enabled(settings())
        return {"projects": [_project_summary(row) for row in store.list()]}

    @router.post("/projects", status_code=201)
    def create_project(request: StartProjectRequest) -> dict[str, Any]:
        config = settings()
        _require_enabled(config)
        options = {
            "niche": request.niche.strip(),
            "duration_seconds": min(request.duration_seconds, config["max_seconds"]),
            "style": request.style.strip(),
            "language": request.language.strip() or "id",
            "mode": request.mode,
            "islamic": request.islamic,
        }
        project = store.create(request.source_url, options, status="queued" if request.mode == "full_auto" else "draft")
        return _project_summary(project)

    @router.get("/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        return _project_summary(project_or_404(project_id))

    @router.get("/projects/{project_id}/stages/{stage}")
    def get_stage(project_id: str, stage: str) -> dict[str, Any]:
        _require_enabled(settings())
        if stage not in STAGES:
            raise HTTPException(404, "Tahap tidak dikenal.")
        project_or_404(project_id)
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
        if request.stage and request.stage not in STAGES:
            raise HTTPException(400, "Tahap tidak dikenal.")
        mode = request.mode or (project.get("options") or {}).get("mode") or "review"
        stages = stages_for_mode(mode)
        return enqueue(project_id, background, from_stage=request.stage, stages=stages)

    @router.post("/projects/{project_id}/stages/{stage}/retry", status_code=202)
    def retry_stage(project_id: str, stage: str, background: BackgroundTasks) -> dict[str, Any]:
        _require_enabled(settings())
        if stage not in STAGES:
            raise HTTPException(404, "Tahap tidak dikenal.")
        project_or_404(project_id)
        return enqueue(project_id, background, from_stage=stage)

    @router.post("/projects/{project_id}/queue")
    def queue_project(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        project_or_404(project_id)
        return {"project": _project_summary(store.queue(project_id))}

    @router.get("/projects/{project_id}/upload-queue")
    def get_upload_queue(project_id: str) -> dict[str, Any]:
        _require_enabled(settings())
        project_or_404(project_id)
        try:
            items = UploadQueue(store.project_dir(project_id)).items()
        except PublicationError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"project_id": project_id, "publication_allowed": False, "items": items}

    @router.post("/projects/{project_id}/upload-queue/{item_id}/approve")
    def approve_upload(project_id: str, item_id: str, request: QueueApprovalRequest) -> dict[str, Any]:
        _require_enabled(settings())
        project_or_404(project_id)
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
