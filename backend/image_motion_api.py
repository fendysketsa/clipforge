"""Image to Video projects and a bounded, cancellable local render queue."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import BoundedSemaphore, Lock
from typing import Literal
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import BaseModel, Field

from deployment_runtime import write_json
from image_motion_render import RenderCancelled, read_voice, render
from image_motion_scene import (MAX_IMAGE_BYTES, Scene, analyze, direct_detected_actors, infer_environment,
                                open_image, storyboard_rig_path)
from image_motion_scene import local_vision_model
from image_motion_timeline import FPS, MAX_SECONDS, Timeline, compile_timeline, inferred_camera
from scene_understanding import FACE_MODEL

log = logging.getLogger(__name__)
VERSION = 1
MAX_AUDIO_BYTES = 24 * 1024 * 1024
HEX_ID = re.compile(r"[a-f0-9]{32}")
STORYBOARD_FRAME = re.compile(r"storyboards/[a-f0-9]{16,64}/scene_\d{2}\.png")


class Draft(BaseModel):
    scene: Scene
    timeline: Timeline = Field(default_factory=Timeline)
    direction: str = Field(default="", max_length=2000)
    aspect: Literal["9:16", "16:9"] = "9:16"
    seconds: float = Field(default=6, ge=1, le=MAX_SECONDS, allow_inf_nan=False)
    intensity: float = Field(default=1, ge=0, le=1, allow_inf_nan=False)
    effects: bool = True
    music: bool = False
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


class SaveDraft(Draft):
    revision: int = Field(ge=1)


class RenderRequest(BaseModel):
    mode: Literal["preview", "final"] = "preview"
    revision: int = Field(ge=1)
    preview_id: str | None = None


def create_router(root: Path, outputs: Path) -> APIRouter:
    router = APIRouter(prefix="/api/image-motion", tags=["image-motion"])
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="image-motion")
    slots = BoundedSemaphore(3)
    analysis_slot = BoundedSemaphore(1)
    state_lock = Lock()
    instance = uuid.uuid4().hex

    def get_project(project_id):
        if not HEX_ID.fullmatch(project_id):
            raise HTTPException(404, "Proyek animasi tidak ditemukan.")
        path = root / "projects" / project_id
        if not (path / "project.json").is_file():
            raise HTTPException(404, "Proyek animasi tidak ditemukan.")
        return path

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    def output_project(path):
        state = read(path / "project.json")
        return {**state, "image_url": f"/api/image-motion/projects/{path.name}/image",
                "publication_allowed": False}

    def find_job(project, job_id):
        if not HEX_ID.fullmatch(job_id):
            raise HTTPException(404, "Render tidak ditemukan.")
        folder = project / "renders" / job_id
        path = folder / "job.json"
        if not path.is_file():
            raise HTTPException(404, "Render tidak ditemukan.")
        job = read(path)
        if job["status"] in {"running", "queued"} and job["instance"] != instance:
            job.update(status="interrupted", error="Render terputus saat layanan dimulai ulang. Buat preview ulang.")
            for leftover in folder.glob(".render-*"):
                if leftover.is_dir() and not leftover.is_symlink():
                    shutil.rmtree(leftover, ignore_errors=True)
        job.pop("instance")
        return folder, job

    def execute(project, folder, record, draft, audio):
        def status(**values):
            record.update(values)
            write_json(folder / "job.json", record)

        def cancelled():
            return (folder / "cancel").exists()

        try:
            if cancelled():
                raise RenderCancelled()
            status(status="running")
            duration = max(draft.seconds, audio["seconds"] if audio else 0)
            duration = math.ceil(duration * FPS - 1e-7) / FPS
            timeline = compile_timeline(draft.scene, duration, draft.timeline, draft.seed)
            write_json(folder / "timeline.json", timeline.model_dump(mode="json"))
            long_edge, short_edge = (960, 540) if record["mode"] == "preview" else (1920, 1080)
            size = (short_edge, long_edge) if draft.aspect == "9:16" else (long_edge, short_edge)
            with Image.open(project / "source.png") as image:
                qc = render(image.convert("RGB"), draft.scene, timeline, folder / "video.mp4",
                            duration=duration, size=size, intensity=draft.intensity, effects=draft.effects,
                            music=draft.music, seed=draft.seed, audio_path=(project / audio["file"]) if audio else None,
                            progress=lambda number: status(progress=number), cancelled=cancelled,
                            mask_cache=project / "masks.npz")
            with state_lock:
                if cancelled():
                    (folder / "video.mp4").unlink(missing_ok=True)
                    raise RenderCancelled()
                write_json(folder / "qc.json", qc)
                status(status="completed", progress=100, qc=qc,
                       video_url=f"/api/image-motion/projects/{project.name}/renders/{folder.name}/video")
                if record["mode"] == "preview":
                    project_state = read(project / "project.json")
                    project_state["latest_preview"] = folder.name
                    write_json(project / "project.json", project_state)
        except RenderCancelled:
            status(status="cancelled")
        except Exception as exc:
            log.exception("Image motion render %s failed", folder.name)
            (folder / "video.mp4").unlink(missing_ok=True)
            status(status="failed", error=str(exc)[:600])
        finally:
            slots.release()

    @router.get("/capabilities")
    def capabilities():
        return {"version": VERSION, "engine": "local_cutout_2d", "fps": FPS, "face_model": FACE_MODEL.is_file(),
                "local_vision_configured": bool(local_vision_model()), "publication_allowed": False}

    @router.post("/projects", status_code=201)
    def create_project(file: UploadFile | None = File(None), storyboard_keyframe: str = Form(""),
                       direction: str = Form("", max_length=2000), aspect: Literal["9:16", "16:9"] = Form("9:16")):
        if bool(file) == bool(storyboard_keyframe):
            raise HTTPException(400, "Pilih satu gambar atau satu keyframe storyboard.")
        if file:
            raw = file.file.read(MAX_IMAGE_BYTES + 1)
        else:
            if not STORYBOARD_FRAME.fullmatch(storyboard_keyframe):
                raise HTTPException(400, "Keyframe storyboard tidak valid.")
            candidate = (outputs / storyboard_keyframe).resolve()
            if not candidate.is_relative_to((outputs / "storyboards").resolve()) or not candidate.is_file():
                raise HTTPException(404, "Keyframe storyboard tidak ditemukan.")
            with candidate.open("rb") as stream:
                raw = stream.read(MAX_IMAGE_BYTES + 1)
        try:
            image = open_image(raw)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not analysis_slot.acquire(blocking=False):
            raise HTTPException(409, "Analisis gambar lain sedang berjalan. Coba kembali sebentar lagi.")
        digest = hashlib.sha256(raw).hexdigest()
        analysis_path = root / "analysis" / f"v{VERSION}-{digest}.json"
        try:
            if analysis_path.is_file():
                scene = Scene.model_validate(read(analysis_path))
            else:
                scene = analyze(image, use_model=False)
                write_json(analysis_path, scene.model_dump(mode="json"))
            if local_vision_model():
                suggested = analyze(image, direction)
                scene = suggested if suggested.source == "local_vision" else scene.model_copy(
                    update={"notes": list(dict.fromkeys([*scene.notes, *suggested.notes]))})
        finally:
            analysis_slot.release()
        direct_detected_actors(scene, direction)
        infer_environment(scene, image, direction)
        scene.camera = inferred_camera(scene, direction)
        draft = Draft(scene=scene, direction=direction, aspect=aspect)
        project_id = uuid.uuid4().hex
        parent = root / "projects"
        parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".project-", dir=parent))
        try:
            image.save(staging / "source.png", optimize=False)
            state = {"id": project_id, "revision": 1, "size": list(image.size), "source_sha256": digest,
                     "storyboard_keyframe": storyboard_keyframe or None,
                     "draft": draft.model_dump(mode="json"), "audio": None, "latest_job": None, "latest_preview": None}
            write_json(staging / "project.json", state)
            staging.rename(parent / project_id)
        finally:
            if staging.is_dir():
                shutil.rmtree(staging)
        return output_project(parent / project_id)

    @router.get("/projects/{project_id}")
    def project_status(project_id: str):
        return output_project(get_project(project_id))

    @router.get("/projects/{project_id}/image")
    def project_image(project_id: str):
        return FileResponse(get_project(project_id) / "source.png", media_type="image/png")

    def check_revision(state, revision):
        if state["revision"] != revision:
            raise HTTPException(409, "Versi proyek berubah. Buka ulang proyek untuk memuat revisi terbaru.")

    @router.patch("/projects/{project_id}")
    def save_draft(project_id: str, request: SaveDraft):
        project = get_project(project_id)
        with state_lock:
            state = read(project / "project.json")
            check_revision(state, request.revision)
            draft = request.model_dump(mode="json", exclude={"revision"})
            seconds = max(request.seconds, state["audio"]["seconds"] if state["audio"] else 0)
            try:
                request.timeline.check(request.scene, math.ceil(seconds * FPS - 1e-7) / FPS)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            if draft != state["draft"]:
                state.update(draft=draft, revision=state["revision"] + 1)
                write_json(project / "project.json", state)
            return output_project(project)

    @router.post("/projects/{project_id}/audio")
    def set_audio(project_id: str, revision: int = Form(...), file: UploadFile = File(...)):
        project = get_project(project_id)
        raw = file.file.read(MAX_AUDIO_BYTES + 1)
        if not raw or len(raw) > MAX_AUDIO_BYTES:
            raise HTTPException(422, "Ukuran narasi maksimal 24 MB.")
        # Decode once into a known, bounded WAV. Render jobs only consume this
        # local snapshot and can continue if a newer recording is uploaded.
        import numpy as np
        import wave
        with tempfile.TemporaryDirectory(prefix=".audio-", dir=project) as temporary:
            source = Path(temporary) / "input"
            source.write_bytes(raw)
            try:
                samples = read_voice(source, MAX_SECONDS + 1)
            except (OSError, subprocess.SubprocessError) as exc:
                raise HTTPException(422, "Audio gagal dibaca. Gunakan MP3, WAV, M4A atau OGG.") from exc
            rate = 24000
            duration = len(samples) / rate
            if not .1 <= duration <= MAX_SECONDS:
                raise HTTPException(422, f"Durasi audio harus antara 0,1 dan {MAX_SECONDS} detik.")
            normalized = Path(temporary) / "audio.wav"
            with wave.open(str(normalized), "wb") as stream:
                stream.setparams((1, 2, rate, len(samples), "NONE", "not compressed"))
                stream.writeframes((np.nan_to_num(samples).clip(-1, 1) * 32767).astype("<i2").tobytes())
            filename = "audio-" + hashlib.sha256(raw).hexdigest() + ".wav"
            with state_lock:
                state = read(project / "project.json")
                check_revision(state, revision)
                os.replace(normalized, project / filename)
                if not state["audio"] or filename != state["audio"]["file"]:
                    state.update(audio={"file": filename, "seconds": duration}, revision=state["revision"] + 1)
                    write_json(project / "project.json", state)
        return output_project(project)

    @router.delete("/projects/{project_id}/audio")
    def clear_audio(project_id: str, revision: int):
        project = get_project(project_id)
        with state_lock:
            state = read(project / "project.json")
            check_revision(state, revision)
            if state["audio"]:
                state.update(audio=None, revision=state["revision"] + 1)
                write_json(project / "project.json", state)
        return output_project(project)

    @router.post("/projects/{project_id}/renders", status_code=202)
    def submit(project_id: str, request: RenderRequest):
        project = get_project(project_id)
        with state_lock:
            state = read(project / "project.json")
            check_revision(state, request.revision)
            if (latest := state["latest_job"]):
                latest_folder, existing = find_job(project, latest)
                same_render = existing["mode"] == request.mode and existing["revision"] == request.revision
                if existing["status"] in {"queued", "running"}:
                    if same_render:
                        return existing
                    raise HTTPException(409, "Proyek ini sudah punya render aktif.")
                if same_render and existing["status"] == "completed" and (latest_folder / "video.mp4").is_file():
                    return existing
            if request.mode == "final":
                if not request.preview_id:
                    raise HTTPException(409, "Buat dan tinjau preview terlebih dahulu.")
                _folder, preview = find_job(project, request.preview_id)
                if (preview["mode"], preview["revision"], preview["status"]) != ("preview", request.revision, "completed"):
                    raise HTTPException(409, "Preview harus selesai dan cocok dengan revisi proyek.")
                if not preview["qc"]["passed"]:
                    raise HTTPException(409, "Perbaiki temuan teknis pada preview sebelum ekspor.")
            if not slots.acquire(blocking=False):
                raise HTTPException(429, "Antrean animasi penuh. Coba kembali setelah satu render selesai.")
            try:
                draft = Draft.model_validate(state["draft"])
                job_id = uuid.uuid4().hex
                folder = project / "renders" / job_id
                record = {"id": job_id, "instance": instance, "mode": request.mode, "revision": state["revision"],
                          "status": "queued", "progress": 0, "publication_allowed": False}
                write_json(folder / "rig.json", {"image_size": state["size"], "image_sha256": state["source_sha256"],
                                                "version": VERSION, "scene": draft.scene.model_dump(mode="json")})
                write_json(folder / "job.json", record)
                state["latest_job"] = job_id
                write_json(project / "project.json", state)
                pool.submit(execute, project, folder, record.copy(), draft, state["audio"])
            except Exception:
                slots.release()
                raise
            return {key: value for key, value in record.items() if key != "instance"}

    @router.get("/projects/{project_id}/renders/{job_id}")
    def job_status(project_id: str, job_id: str):
        return find_job(get_project(project_id), job_id)[1]

    @router.delete("/projects/{project_id}/renders/{job_id}")
    def cancel(project_id: str, job_id: str):
        with state_lock:
            folder, job = find_job(get_project(project_id), job_id)
            if job["status"] in {"running", "queued"}:
                (folder / "cancel").touch()
            return job

    @router.get("/projects/{project_id}/renders/{job_id}/{asset}")
    def job_asset(project_id: str, job_id: str, asset: Literal["video", "timeline", "qc", "rig"], download: bool = False):
        folder, job = find_job(get_project(project_id), job_id)
        if job["status"] != "completed":
            raise HTTPException(404, "Render belum selesai.")
        name = "video.mp4" if asset == "video" else f"{asset}.json"
        return FileResponse(folder / name, media_type="video/mp4" if asset == "video" else "application/json",
                            filename=f"clipforge-{job['mode']}-{job_id[:8]}-{name}" if download else None)

    @router.post("/projects/{project_id}/storyboard/{job_id}")
    def use_in_storyboard(project_id: str, job_id: str):
        project = get_project(project_id)
        with state_lock:
            state = read(project / "project.json")
            relative = state["storyboard_keyframe"]
            if not relative:
                raise HTTPException(409, "Proyek ini tidak berasal dari keyframe storyboard.")
            _folder, preview = find_job(project, job_id)
            if (preview["mode"], preview["revision"], preview["status"]) != ("preview", state["revision"], "completed"):
                raise HTTPException(409, "Tinjau preview untuk revisi proyek ini dahulu.")
            if not preview["qc"]["passed"] or not preview["qc"]["rendered_layers"]:
                raise HTTPException(409, "Keyframe membutuhkan preview yang lulus pemeriksaan teknis dan memiliki lapisan gerak.")
            candidate = (outputs / relative).resolve()
            if (not candidate.is_relative_to((outputs / "storyboards").resolve()) or not candidate.is_file()
                    or candidate.stat().st_size > MAX_IMAGE_BYTES
                    or hashlib.sha256(candidate.read_bytes()).hexdigest() != state["source_sha256"]):
                raise HTTPException(409, "Gambar storyboard sudah berubah. Buka kembali keyframe terbaru.")
            draft = Draft.model_validate(state["draft"])
            write_json(storyboard_rig_path(root, relative), {
                "version": VERSION, "image_sha256": state["source_sha256"], "source_seconds": preview["qc"]["duration_seconds"],
                "scene": draft.scene.model_dump(mode="json"), "timeline": draft.timeline.model_dump(mode="json"),
                "seed": draft.seed, "intensity": draft.intensity,
            })
        return {"applied": True, "storyboard_keyframe": relative}

    return router
