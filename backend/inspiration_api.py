"""HTTP surface for Studio Inspirasi: projects, stage status, and retries."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import threading
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator
from fastapi.responses import FileResponse, Response

import inspiration_studio
from cinematic import comic_script, local_studio, v6_cinematic, v6_local, v6_preview, v6_schema, v6_studio, v6_voice_track, video_2d
from cinematic.local_director import Direction, IDEA, Settings, TITLE
from cinematic.v6_rig import CharacterRig, Kit, prepare_cast
from cinematic.v6_schema import EntityId
from cinematic.v6_world import compile_story
from deployment_runtime import write_json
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
    animation_v6: v6_schema.Settings | None = None
    auto_cast: bool = False

    @model_validator(mode="after")
    def one_source(self):
        self.local_idea = self.local_idea.strip()
        if self.animation_v6 is not None:
            if self.source_url or self.local_idea or self.comic is not None or self.cinematic is not None:
                raise ValueError("Animasi V6 menerima satu naskah lokal.")
            return self
        if self.auto_cast:
            raise ValueError("Pemeran otomatis hanya berlaku untuk Animasi V6.")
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
    plan_only: bool = False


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
    options = project.get("options", {})
    if options.get("animation_v6") is not None:
        # Full screenplay and authored plan stay in project storage; the list
        # and status polling only need small settings.
        options = {**options, "animation_v6": {
            key: value for key, value in options["animation_v6"].items()
            if key not in {"script", "story", "visual_direction"}
        }}
    return {
        "id": project["id"],
        "source_url": project["source_url"],
        "status": project["status"],
        "options": options,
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
                stages: tuple[str, ...] | None = None, plan_only: bool = False) -> dict[str, Any]:
        project = project_or_404(project_id)
        if plan_only and (project["options"].get("animation_v6") is None or from_stage not in {None, "story", "blocking"}):
            raise HTTPException(422, "Planning tanpa render hanya berlaku untuk storyboard Animasi V6.")
        if local_studio.stage_labels(project):
            try:
                reservation = local_studio.start(store, project_id, from_stage)
            except local_studio.Busy as exc:
                raise HTTPException(409, str(exc)) from exc
            background.add_task(local_studio.execute, store, project_id, reservation,
                                **({"plan_only": True} if plan_only else {}))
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
            "animation_v6": {"version": v6_schema.VERSION, "max_seconds": min(1800, config["max_seconds"]),
                              "deliverable": "animatic", "image_view": True,
                             "stages": [{"key": key, "label": label} for key, label in v6_studio.STAGE_LABELS.items()]},
            "publication_allowed": False,
        }

    @router.get("/projects")
    def list_projects() -> dict[str, Any]:
        _require_enabled(settings())
        return {"projects": [summarize(row) for row in store.list()]}

    @router.get("/animation-v6/readiness")
    def v6_readiness(check_model: bool = False):
        _require_enabled(settings())
        ready = {"installed": False}
        try:
            v6_preview.verify_installation()
            ready["installed"] = True
        except (OSError, RuntimeError) as error:
            ready["error"] = str(error)
        return {"version": v6_schema.VERSION, "hardware": v6_local.hardware(store.root), "preview": ready,
                "model": v6_local.model_status() if check_model else None, "publication_allowed": False}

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
    def create_project(request: StartProjectRequest, background: BackgroundTasks,
                       run_now: bool = False, plan_only: bool = False) -> dict[str, Any]:
        config = settings()
        _require_enabled(config)
        if request.animation_v6 is not None:
            options = request.animation_v6
            if options.max_seconds > config["max_seconds"]:
                raise HTTPException(422, "Durasi melebihi batas Studio.")
            title = options.story.title if options.story is not None else options.script.splitlines()[0][:120]
            project = store.create("", {
                "animation_v6": options.model_dump(mode="json"), "local_idea": title,
                "duration_seconds": options.max_seconds, "niche": "Animasi V6",
                **({"auto_cast": True, "rig_preview": True} if request.auto_cast else {}),
            })
            if run_now or plan_only:
                try:
                    enqueue(project["id"], background, plan_only=plan_only)
                except HTTPException as error:
                    if error.status_code != 409:
                        raise
                    store.edit(project["id"], job={"message": "Project tersimpan. Studio masih merender pekerjaan lain."})
                project = store.load(project["id"])
            return _project_summary(project)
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

    @router.get("/projects/{project_id}/animation-v6/animatic")
    def animatic(project_id: str):
        _require_enabled(settings())
        project = project_or_404(project_id)
        if (project["options"].get("animation_v6") is None or project["stages"]["qc"]["status"] != "completed"
                or project["status"] not in {"completed", "needs_review"}):
            raise HTTPException(404, "Animatik belum lolos QC.")
        qc = store.stage_checkpoint(project_id, "qc") or {}
        path = store.project_dir(project_id) / "animation-v6" / v6_preview.PREVIEW
        if qc.get("kind") not in {"blocking_animatic", "rig_animatic"} or not qc.get("passed") or not path.is_file():
            raise HTTPException(404, "Animatik belum tersedia.")
        return FileResponse(path, media_type="video/mp4")

    def require_v6(project_id):
        _require_enabled(settings())
        project = project_or_404(project_id)
        if project["options"].get("animation_v6") is None:
            raise HTTPException(404, "Project Animasi V6 tidak ditemukan.")
        return project

    def v6_story(project_id, project):
        if project["stages"]["story"]["status"] == "completed":
            receipt = store.stage_checkpoint(project_id, "story") or {}
            if "story" in receipt:
                return receipt["story"]
        authored = project["options"]["animation_v6"].get("story")
        if authored is None:
            raise HTTPException(404, "Jalankan planning lokal atau simpan storyboard manual terlebih dahulu.")
        return authored

    def v6_picture_context(project_id):
        project = require_v6(project_id)
        folder = store.project_dir(project_id) / "animation-v6"
        options = v6_schema.Settings.model_validate(project["options"]["animation_v6"])
        story = v6_schema.Story.model_validate(v6_story(project_id, project))
        return project, folder, options, story

    @router.get("/projects/{project_id}/animation-v6/image-view")
    def v6_image_view(project_id: str):
        project, folder, options, story = v6_picture_context(project_id)
        try:
            plan = compile_story(story, options)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        names = {item.id: item.name for item in (*story.characters, *story.props)}
        scenes = []
        for scene, timed in zip(story.scenes, plan["scenes"], strict=True):
            cues = {row["id"]: row for row in timed["cues"]}
            recorded = v6_voice_track.takes(folder, timed, options.fps)
            scenes.append({
                "id": scene.id, "title": scene.title, "location": scene.location, "purpose": scene.purpose,
                "time_of_day": timed["time_of_day"], "atmosphere": timed["atmosphere"],
                "direction": scene.direction, "actors": [names[actor] for actor in scene.actors],
                "start": timed["start"], "frames": timed["frames"],
                "actions": [{**cues[action.id], "actor": names[action.actor], "emotion": action.emotion,
                             "target": names.get(action.target), "recipient": names.get(action.recipient)}
                            for action in scene.actions],
                "dialogue": [{**line, "actor": names[line["actor"]], "number": number, "recorded": number in recorded}
                             for number, line in enumerate(timed["dialogue"], 1)],
                "plates": [name for name in v6_cinematic.PLANES
                           if v6_cinematic.plate_path(folder, scene.id, name).is_file()],
            })
        return {
            "rigged": bool(project["options"].get("rig_preview")), "fps": plan["fps"], "scenes": scenes,
            "shots": [{key: shot[key] for key in ("number", "scene", "id", "framing", "purpose", "subject", "start")}
                      for shot in plan["shots"]],
        }

    @router.get("/projects/{project_id}/animation-v6/image-view/{number}/{sample}")
    def v6_shot_image(project_id: str, number: int, sample: Literal["first", "middle", "last"]):
        project, folder, options, story = v6_picture_context(project_id)
        try:
            plan = compile_story(story, options)
            if not 1 <= number <= len(plan["shots"]):
                raise HTTPException(404, "Shot tidak tersedia.")
            shot = plan["shots"][number-1]
            scene = next(item for item in plan["scenes"] if item["id"] == shot["scene"])
            cast = {actor.id: actor for actor in story.characters}
            objects = {prop.id: prop.name for prop in story.props}
            rigging, art = None, {}
            if project["options"].get("rig_preview"):
                scene_plan = {"scenes": [scene]}
                seed = options.seed if project["options"].get("auto_cast") else None
                rigs, cues, _ = prepare_cast(story, scene_plan, v6_studio.read_kits(folder, scene_plan, story, seed))
                rigging = (rigs, cues, options.fps)
                art = v6_preview.scene_art(folder, scene["id"])
                scene = v6_voice_track.for_picture(scene, v6_voice_track.takes(folder, scene, options.fps), options.fps)
            draw = v6_preview.frame_renderer(folder, options, shot, scene, cast, objects, rigging, art)
            image = draw(v6_preview.image_frames(shot)[sample])
        except (ValueError, OSError) as error:
            raise HTTPException(422, str(error)) from error
        output = BytesIO()
        image.save(output, format="PNG")
        return Response(output.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    def v6_dialogue_slot(project_id, scene_id, number):
        _, folder, options, story = v6_picture_context(project_id)
        plan = compile_story(story, options)
        scene = next((row for row in plan["scenes"] if row["id"] == scene_id), None)
        if scene is None or not 1 <= number <= len(scene["dialogue"]):
            raise HTTPException(404, "Baris dialog tidak tersedia.")
        line = scene["dialogue"][number-1]
        return v6_voice_track.take_path(folder, scene_id, number, line, options.fps), line["end"]-line["start"], options.fps

    @router.get("/projects/{project_id}/animation-v6/dialogue-audio/{scene}/{number}")
    def v6_listen(project_id: str, scene: EntityId, number: int):
        try:
            path, frames, fps = v6_dialogue_slot(project_id, scene, number)
            sample = v6_voice_track.wav_bytes(path, frames, fps)
        except FileNotFoundError as error:
            raise HTTPException(404, "Rekaman dialog belum tersedia.") from error
        except (ValueError, OSError) as error:
            raise HTTPException(422, str(error)) from error
        return Response(sample, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @router.put("/projects/{project_id}/animation-v6/dialogue-audio/{scene}/{number}")
    def put_v6_dialogue_audio(project_id: str, scene: EntityId, number: int, audio: UploadFile = File(...)):
        import numpy as np

        require_v6(project_id)
        try:
            with local_studio.reserve(store, project_id, render=False):
                path, frames, fps = v6_dialogue_slot(project_id, scene, number)
                wave = v6_voice_track.decode_wav(audio.file, frames, fps)
                path.parent.mkdir(parents=True, exist_ok=True)
                pending = path.with_suffix(".pending")
                try:
                    with pending.open("wb") as handle:
                        np.save(handle, wave, allow_pickle=False)
                    store.reset_from(project_id, "render", apply=lambda row: row.pop("job", None))
                    pending.replace(path)
                finally:
                    pending.unlink(missing_ok=True)
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except (ValueError, OSError) as error:
            raise HTTPException(422, str(error)) from error
        return {"scene": scene, "line": number, "recorded": True}

    @router.delete("/projects/{project_id}/animation-v6/dialogue-audio/{scene}/{number}")
    def delete_v6_dialogue_audio(project_id: str, scene: EntityId, number: int):
        require_v6(project_id)
        try:
            with local_studio.reserve(store, project_id, render=False):
                path, _, _ = v6_dialogue_slot(project_id, scene, number)
                if path.is_file():
                    store.reset_from(project_id, "render", apply=lambda row: row.pop("job", None))
                    path.unlink()
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except (ValueError, OSError) as error:
            raise HTTPException(422, str(error)) from error
        return {"scene": scene, "line": number, "recorded": False}

    @router.put("/projects/{project_id}/animation-v6/scene-art/{scene}/{plane}")
    def v6_scene_art(project_id: str, scene: EntityId, plane: Literal["background", "foreground"],
                     image: UploadFile = File(...)):
        require_v6(project_id)
        try:
            art = v6_cinematic.decode_plate(image.file)
            with local_studio.reserve(store, project_id, render=False):
                _, folder, _, story = v6_picture_context(project_id)
                if not any(row.id == scene for row in story.scenes):
                    raise HTTPException(404, "Adegan tidak tersedia.")
                destination = v6_cinematic.plate_path(folder, scene, plane)
                destination.parent.mkdir(parents=True, exist_ok=True)
                pending = destination.with_suffix(".pending")
                try:
                    art.save(pending, format="PNG")
                    store.reset_from(project_id, "render", apply=lambda row: row.pop("job", None))
                    pending.replace(destination)
                finally:
                    pending.unlink(missing_ok=True)
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {"scene": scene, "plane": plane, "size": art.size}

    @router.get("/projects/{project_id}/animation-v6/rigs")
    def v6_rigs(project_id: str):
        project, folder, options, story = v6_picture_context(project_id)
        seed = options.seed if project["options"].get("auto_cast") else None
        active = {actor for scene in story.scenes for actor in scene.actors}
        actors = []
        for actor in story.characters:
            if actor.id in active:
                _, source = v6_studio.resolve_kit(folder, actor, seed)
                actors.append({"id": actor.id, "name": actor.name, "anatomy": actor.anatomy,
                               "has_kit": source is not None, "source": source})
        return {"enabled": bool(project["options"].get("rig_preview")),
                "actors": actors}

    @router.get("/projects/{project_id}/animation-v6/rigs/{actor}")
    def get_v6_rig(project_id: str, actor: EntityId):
        project, folder, options, story = v6_picture_context(project_id)
        character = next((item for item in story.characters if item.id == actor), None)
        seed = options.seed if project["options"].get("auto_cast") else None
        if character is None or (kit := v6_studio.resolve_kit(folder, character, seed)[0]) is None:
            raise HTTPException(404, "Kit karakter belum diunggah.")
        return kit

    @router.put("/projects/{project_id}/animation-v6/rigs/{actor}")
    def put_v6_rig(project_id: str, actor: EntityId, kit: Kit):
        require_v6(project_id)
        try:
            CharacterRig(kit).validate_overlaps()
            with local_studio.reserve(store, project_id, render=False):
                project = store.load(project_id)
                story = v6_story(project_id, project)
                entry = next((row for row in story["characters"] if row["id"] == actor), None)
                if entry is None or entry["anatomy"].casefold() != kit.anatomy.casefold():
                    raise ValueError("ID dan anatomi kit harus sesuai Character Bible.")
                if project["options"].get("rig_preview"):
                    store.reset_from(project_id, "render", apply=lambda row: row.pop("job", None))
                write_json(v6_studio.kit_path(store.project_dir(project_id)/"animation-v6", actor),
                           kit.model_dump(mode="json"))
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {"actor": actor, "views": list(kit.views), "motions": list(kit.motions)}

    @router.put("/projects/{project_id}/animation-v6/rig-preview")
    def set_v6_rig_preview(project_id: str, enabled: bool):
        require_v6(project_id)
        try:
            with local_studio.reserve(store, project_id, render=False):
                project = store.load(project_id)
                if enabled:
                    _, folder, options, story = v6_picture_context(project_id)
                    seed = options.seed if project["options"].get("auto_cast") else None
                    active = {identity for scene in story.scenes for identity in scene.actors}
                    missing = [actor.id for actor in story.characters if actor.id in active
                               and v6_studio.resolve_kit(folder, actor, seed)[0] is None]
                    if missing:
                        raise ValueError("Kit karakter belum lengkap: " + ", ".join(missing))
                if bool(project["options"].get("rig_preview")) != enabled:
                    def apply(row):
                        row["options"]["rig_preview"] = enabled
                        row.pop("job", None)
                    project = store.reset_from(project_id, "render", apply=apply)
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return _project_summary(project)

    @router.get("/projects/{project_id}/animation-v6/shots/{number}")
    def v6_shot(project_id: str, number: int):
        project = require_v6(project_id)
        if project["stages"]["render"]["status"] == "completed":
            render = store.stage_checkpoint(project_id, "render") or {}
            row = next((shot for shot in render.get("shots", []) if shot["number"] == number), None)
            if row is not None:
                path = v6_preview.shot_file(store.project_dir(project_id)/"animation-v6", number)
                if v6_preview.cached(path, row):
                    return FileResponse(path, media_type="video/mp4")
        raise HTTPException(404, "Shot belum tersedia atau belum lolos QC.")

    @router.get("/projects/{project_id}/animation-v6/storyboard")
    def get_v6_storyboard(project_id: str):
        project = require_v6(project_id)
        return v6_story(project_id, project)

    @router.put("/projects/{project_id}/animation-v6/storyboard")
    def put_v6_storyboard(project_id: str, story: v6_schema.Story):
        require_v6(project_id)
        try:
            with local_studio.reserve(store, project_id, render=False):
                options = store.load(project_id)["options"]["animation_v6"]
                edited = v6_schema.Settings.model_validate({**options, "planner": "authored", "story": story})
                compile_story(story, edited)

                def apply(project):
                    project["options"].update(animation_v6=edited.model_dump(mode="json"), local_idea=story.title,
                                              duration_seconds=edited.max_seconds)
                    project.pop("job", None)

                project = store.reset_from(project_id, "story", apply=apply)
        except local_studio.Busy as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return _project_summary(project)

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
        return enqueue(project_id, background, from_stage=request.stage, stages=stages, plan_only=request.plan_only)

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
