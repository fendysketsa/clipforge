from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from api import (
    AutoViralRequest,
    ClipFile,
    ClipCandidate,
    ClipJob,
    ClipJobRequest,
    assess_viral_candidate,
    MAX_AUTO_ANALYSIS_SECONDS,
    MAX_REQUESTED_CLIPS,
    ViralVideoSearchRequest,
    _models_from_payload,
    auto_viral_candidate_score,
    best_matching_niche,
    build_clipper_command,
    choose_auto_analyze_seconds,
    compact_source_payload,
    default_viral_video_search_queries,
    ensure_source_rights_attestation,
    ensure_python_subprocess_integrity,
    fresh_conversation_source_profile,
    fetch_video_probe,
    indonesian_language_score,
    islamic_information_score,
    is_creative_commons_info,
    is_fresh_viral_upload,
    list_source_usage_log,
    max_clips_for_duration,
    niche_relevance_score,
    niche_candidate_rejection_reason,
    normalize_job_request,
    normalize_youtube_video_url,
    parse_clipper_progress,
    processed_job_source_urls,
    search_viral_video_sources,
    search_youtube_data_api_viral_sources,
    safe_youtube_visibility,
    salvageable_completed_clipper_result,
    source_quick_check,
    source_rights_risk_reasons,
    source_history_for_url,
    unresolved_codex_ideas,
    youtube_cdp_start_needed,
    youtube_data_api_search_queries,
    youtube_upload_staging_filter,
    user_error_from_logs,
    viral_source_discovery_rejection_reason,
    viral_source_rejection_reason,
    viral_search_filter_rejection_reason,
    viral_source_momentum_rejection_reason,
    youtube_upload_clean_metadata_args,
    youtube_max_upload_bytes,
    youtube_published_after,
)


def test_generator_story_has_an_independent_worker_lane(monkeypatch):
    import api

    clip_slots = threading.BoundedSemaphore(1)
    story_slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(api, "clip_job_slots", clip_slots)
    monkeypatch.setattr(api, "story_job_slots", story_slots)
    monkeypatch.setattr(api, "MAX_CONCURRENT_CLIP_JOBS", 1)
    monkeypatch.setattr(api, "MAX_CONCURRENT_STORY_JOBS", 1)

    short_lane = api.worker_lane_for_request(ClipJobRequest(clip_mode="short"))
    highlight_lane = api.worker_lane_for_request(ClipJobRequest(clip_mode="highlight_5m"))
    story_lane = api.worker_lane_for_request(
        ClipJobRequest(clip_mode="long_animate", script_text="Cerita untuk dirender.")
    )

    assert short_lane == (clip_slots, 1, "Short")
    assert highlight_lane == story_lane == (story_slots, 1, "Long Generator")

    assert clip_slots.acquire(blocking=False)
    # A busy Short lane no longer blocks a Long render, and vice versa.
    assert highlight_lane[0].acquire(blocking=False)
    highlight_lane[0].release()
    assert story_slots.acquire(blocking=False)
    assert not story_lane[0].acquire(blocking=False)

    clip_slots.release()
    story_slots.release()


def test_editable_storyboard_worker_does_not_inherit_hypit_runtime(monkeypatch):
    import api

    monkeypatch.setenv("LONG_ANIMATE_VIDEO_PROVIDER", "hypit")
    monkeypatch.delenv("LONG_ANIMATE_STORYBOARD_VIDEO_PROVIDER", raising=False)
    storyboard_request = ClipJobRequest(
        clip_mode="long_animate",
        script_text=(
            "### ADEGAN 1 — Pembuka\n"
            "VISUAL: Seorang penjaga berdiri di lobi.\n"
            "NARASI: Malam itu alarm berbunyi tanpa peringatan."
        ),
    )

    environment = api.clipper_worker_environment(storyboard_request)

    assert environment["LONG_ANIMATE_VIDEO_PROVIDER"] == "local_free"


def test_fetch_video_probe_reports_source_rights_risk_before_download(monkeypatch):
    import api

    class FakeYoutubeDL:
        def __init__(self, _options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download=False):
            assert download is False
            return {
                "title": "Full Episode Program TV",
                "uploader": "Contoh Media Studio",
                "channel_id": "UC-risky-media",
                "duration": 601,
                "license": "Creative Commons Attribution license",
            }

    monkeypatch.setattr(api, "YoutubeDL", FakeYoutubeDL)

    probe = fetch_video_probe("https://youtu.be/example")

    assert probe.duration == 601
    assert probe.source_rights_risk is True
    assert probe.source_rights_risk_reasons
    assert probe.channel_id == "UC-risky-media"
    assert probe.license == "Creative Commons Attribution license"


def test_fetch_video_probe_allows_low_risk_source_metadata(monkeypatch):
    import api

    class FakeYoutubeDL:
        def __init__(self, _options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download=False):
            assert download is False
            return {
                "title": "Catatan kebun milik saya",
                "uploader": "Kanal Pribadi Fendy",
                "duration": 92,
                "license": "Creative Commons Attribution license",
            }

    monkeypatch.setattr(api, "YoutubeDL", FakeYoutubeDL)

    probe = fetch_video_probe("https://youtu.be/example")

    assert probe.duration == 92
    assert probe.source_rights_risk is False
    assert probe.source_rights_risk_reasons == []


def test_fetch_video_probe_marks_broadcaster_name_for_review_not_block(monkeypatch):
    import api

    class FakeYoutubeDL:
        def __init__(self, _options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download=False):
            assert download is False
            return {
                "title": "Diskusi Ekonomi Kreatif",
                "uploader": "Contoh Media Studio",
                "channel_id": "UC-media-example",
                "duration": 900,
                "license": "Creative Commons Attribution license",
            }

    monkeypatch.setattr(api, "YoutubeDL", FakeYoutubeDL)

    probe = fetch_video_probe("https://youtu.be/example")

    assert probe.source_rights_risk is False
    assert probe.source_rights_review_reasons


def test_parse_clipper_progress_maps_machine_milestone_to_job_state():
    assert parse_clipper_progress(
        "FENDY_CLIPPER_PROGRESS:73|render|Merender klip pendek 1 dari 3"
    ) == {
        "progress_percent": 73,
        "progress_stage": "render",
        "progress_detail": "Merender klip pendek 1 dari 3",
        "progress_step": 4,
        "progress_total_steps": 5,
        "progress_clip_index": 1,
        "progress_clip_total": 3,
    }


def test_parse_clipper_progress_clears_clip_scope_outside_clip_render():
    assert parse_clipper_progress(
        "FENDY_CLIPPER_PROGRESS:95|finalize|Menyimpan audit dan metadata"
    ) == {
        "progress_percent": 95,
        "progress_stage": "finalize",
        "progress_detail": "Menyimpan audit dan metadata",
        "progress_step": 5,
        "progress_total_steps": 5,
        "progress_clip_index": None,
        "progress_clip_total": None,
    }


def test_parse_clipper_progress_rejects_regular_human_log():
    assert parse_clipper_progress("Exporting vertical short clips...") is None


def test_max_clips_basic():
    # 600s video, 80% budget = 480s, min 35s -> 13 clips.
    assert max_clips_for_duration(600, 35) == 13


def test_max_clips_short_video():
    # 120s * 0.8 = 96s, min 35s -> 2 clips.
    assert max_clips_for_duration(120, 35) == 2


def test_max_clips_none_duration():
    assert max_clips_for_duration(None, 35) is None


def test_legacy_codex_ideas_are_hidden_when_saved_plan_already_resolved_them():
    sidecar = {
        "enhanced_edit": True,
        "output_format": "vertical_short",
        "codex_edit_plan": {
            "hook_boost": True,
            "tempo_boost": True,
            "ending_boost": True,
            "loop_boost": False,
        },
    }
    ideas = [
        "Alur — ringkas konteks awal.",
        "Ending — sisakan jawaban paling tegas.",
        "Loop — buat callback ke hook.",
    ]

    assert unresolved_codex_ideas(sidecar, ideas) == []


def test_corrupted_subprocess_module_is_restored_from_valid_backup(tmp_path):
    current = tmp_path / "subprocess.py"
    backup = tmp_path / "subprocess.backup.py"
    current.write_bytes(b"\xa0corrupt")
    backup.write_text("BYTES_WARNING = 0\n", encoding="utf-8")

    assert ensure_python_subprocess_integrity(current, backup) is True
    assert current.read_bytes() == backup.read_bytes()
    compile(current.read_text(encoding="utf-8"), str(current), "exec")


def test_valid_subprocess_module_without_container_backup_is_accepted(tmp_path):
    current = tmp_path / "subprocess.py"
    current.write_text("BYTES_WARNING = 0\n", encoding="utf-8")

    assert ensure_python_subprocess_integrity(
        current, tmp_path / "missing-backup.py"
    ) is False


def test_upload_staging_keeps_compilation_landscape():
    value = youtube_upload_staging_filter(Path("highlight_5menit_pilihan.mp4"))

    assert "scale=1280:720" in value
    assert "pad=1280:720" in value


def test_upload_staging_keeps_story_resume_landscape():
    value = youtube_upload_staging_filter(Path("resume_cerita_10menit_inti-cerita.mp4"))

    assert "scale=1280:720" in value
    assert "pad=1280:720" in value


def test_upload_staging_keeps_long_animate_landscape():
    value = youtube_upload_staging_filter(Path("long_animate_langkah-kecil.mp4"))

    assert "scale=1280:720" in value
    assert "pad=1280:720" in value


def test_upload_staging_keeps_short_vertical():
    value = youtube_upload_staging_filter(Path("clip_01_pilihan.mp4"))

    assert "scale=720:1280" in value
    assert "pad=720:1280" in value


def test_youtube_upload_size_defaults_to_quality_safe_256_mb(monkeypatch):
    monkeypatch.delenv("YOUTUBE_MAX_UPLOAD_MB", raising=False)
    monkeypatch.delenv("YOUTUBE_CDP_MAX_UPLOAD_MB", raising=False)

    assert youtube_max_upload_bytes() == 256 * 1024 * 1024


def test_youtube_cdp_upload_size_defaults_below_playwright_50_mb_limit(monkeypatch):
    monkeypatch.delenv("YOUTUBE_CDP_MAX_UPLOAD_MB", raising=False)

    assert youtube_max_upload_bytes(use_cdp=True) == 49 * 1024 * 1024


def test_youtube_cdp_upload_size_clamps_unsafe_configuration(monkeypatch):
    monkeypatch.setenv("YOUTUBE_CDP_MAX_UPLOAD_MB", "256")

    assert youtube_max_upload_bytes(use_cdp=True) == 49 * 1024 * 1024


def test_failed_job_cleanup_can_preserve_expensive_partial_render(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    partial = outputs / "job-long" / "story" / "animate_scenes" / "shot_01.png"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"generated-image")
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    removed, message = api.cleanup_failed_job_artifacts(
        outputs / "job-long",
        preserve=True,
    )

    assert removed == 0
    assert partial.read_bytes() == b"generated-image"
    assert "dipertahankan" in message


def test_failed_job_cleanup_still_removes_normal_partial_workspace(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    partial = outputs / "job-short" / "clip.tmp"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"temporary")
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    removed, message = api.cleanup_failed_job_artifacts(outputs / "job-short")

    assert removed == 1
    assert not partial.parent.exists()
    assert "telah dihapus" in message


def test_max_clips_at_least_one():
    assert max_clips_for_duration(40, 35) == 1


def test_normalize_clamps_target_to_budget(monkeypatch):
    import api

    monkeypatch.setattr(api, "probe_media_duration", lambda path: 120.0)
    req = ClipJobRequest(source_file="fake.mp4", top=20, min_duration=35, max_duration=180)
    out = normalize_job_request(req)
    assert out.top == 2  # clamped from 20 to budget cap
    assert out.max_duration == 180


def test_story_generator_normalizes_without_source_probe(monkeypatch):
    import api

    monkeypatch.setattr(
        api,
        "fetch_video_duration",
        lambda _url: (_ for _ in ()).throw(AssertionError("story mode has no source URL")),
    )
    request = ClipJobRequest(
        clip_mode="long_animate",
        script_text="Seorang satpam diremehkan, lalu memakai keahlian lamanya untuk menyelamatkan gedung dari sabotase dan membuktikan integritasnya.",
        compilation_target_seconds=480,
        ai_enabled=False,
    )

    normalized = normalize_job_request(request)

    assert normalized.url == ""
    assert normalized.source_file == ""
    assert normalized.top == 1
    assert normalized.burn_subtitles is True
    assert normalized.require_creative_commons is False


def test_story_generator_command_uses_script_and_requested_duration(tmp_path):
    script_path = tmp_path / "story_input.txt"
    script_path.write_text("jalan cerita orisinal", encoding="utf-8")
    request = ClipJobRequest(
        clip_mode="long_animate",
        script_text="Seorang satpam diremehkan, lalu memakai keahlian lamanya untuk menyelamatkan gedung dari sabotase dan membuktikan integritasnya.",
        compilation_target_seconds=480,
        confirm_long_animate_rights=True,
        provider_rights_evidence="ketentuan provider sudah ditinjau",
        ai_enabled=True,
        ai_base_url="http://localhost:11434/v1",
        ai_model="local",
    )

    command = build_clipper_command(request, tmp_path / "output", script_path)

    assert command[command.index("--script-file") + 1] == str(script_path)
    assert command[command.index("--long-animate-target-duration") + 1] == "480.0"
    assert "--confirm-provider-rights" in command


@pytest.mark.parametrize("aspect", ["9:16", "16:9"])
def test_storyboard_preview_returns_locked_scenes_and_imagegen_preflight(monkeypatch, tmp_path, aspect):
    import api
    import long_animate

    production_script = """
    JUDUL: Satpam yang Diremehkan
    GAYA VISUAL: cinematic realistic night thriller
    KARAKTER KONSISTEN: Raka, satpam dewasa dengan seragam biru tua.
    LOKASI KONSISTEN: Gedung kantor modern pada malam hujan.

    ### ADEGAN 1 — Alarm
    VISUAL: Raka berlari menuju panel alarm di lobi gelap.
    NARASI: Alarm berbunyi sebelum semua orang memahami bahayanya.
    ### ADEGAN 2 — Kabel
    VISUAL: Raka membuka panel dan menemukan kabel utama terputus.
    NARASI: Ia menemukan bukti sabotase di balik panel keamanan.
    ### ADEGAN 3 — Sistem Pulih
    VISUAL: Raka mengunci kabel baru saat lampu gedung kembali menyala.
    NARASI: Keahliannya menyelamatkan gedung dan membuktikan integritasnya.
    """
    monkeypatch.setattr(
        long_animate,
        "expand_story_outline",
        lambda *_args, **_kwargs: (production_script, {"expanded": True, "scene_count": 3}),
    )
    monkeypatch.setattr(long_animate, "require_real_image_provider", lambda: None)
    monkeypatch.setattr(
        long_animate,
        "_image_endpoint",
        lambda: ("http://127.0.0.1:7860/v1", "z-image-turbo-q4-k", ""),
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)

    def fake_generate(_shot, output, _art_bible, **_kwargs):
        assert long_animate._output_geometry()[0] == aspect
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"png-keyframe")
        return "local_z_image_turbo"

    monkeypatch.setattr(long_animate, "generate_shot_image_with_qa", fake_generate)

    updates = []
    preview = api.build_storyboard_preview(
        api.StoryboardPreviewRequest(
            story_text="Satpam Hebat",
            procedural_story=False,
            story_aspect_ratio=aspect,
            ai_base_url="http://localhost:11434/v1",
            ai_model="local",
        ),
        progress=updates.append,
    )

    assert preview.production_script.strip() == production_script.strip()
    assert preview.title == "Satpam yang Diremehkan"
    assert [scene.title for scene in preview.scenes] == ["Alarm", "Kabel", "Sistem Pulih"]
    assert preview.scenes[0].visual_prompt.startswith("Raka berlari")
    assert preview.scenes[0].on_screen_text == ""
    assert preview.scenes[0].image_prompt.startswith("A single cinematic frame depicting Raka")
    assert "FULL-BLEED" not in preview.scenes[0].image_prompt
    assert preview.story_aspect_ratio == aspect
    preview_shots = [shot for scene in preview.scenes for shot in scene.shot_plan]
    assert preview_shots
    assert all(shot.framing for shot in preview_shots)
    assert all(shot.subject_placement for shot in preview_shots)
    assert all(
        current.framing != following.framing
        for current, following in zip(preview_shots, preview_shots[1:])
    )
    assert preview.scenes[0].shot_plan[0].framing.replace("_", "-") in preview.scenes[0].image_prompt
    assert preview.image_provider.ready is True
    assert preview.image_provider.provider == "local_z_image_turbo"
    assert preview.storyboard_id
    assert all(scene.image_status == "ready" for scene in preview.scenes)
    assert all(scene.keyframe_file.startswith("storyboards/") for scene in preview.scenes)
    assert all(scene.image_url.startswith("/outputs/storyboards/") for scene in preview.scenes)
    assert preview.scenes[0].dialogue_turns[0].speaker == "NARATOR"
    assert updates[0]["stage"] == "script"
    planned = next(update for update in updates if update["stage"] == "planned")
    assert planned["completed"] == 0
    assert all(scene["image_status"] == "pending" for scene in planned["preview"]["scenes"])
    completed = [update for update in updates if update.get("preview") and update["stage"] == "images"]
    assert [update["completed"] for update in completed] == [1, 2, 3]
    assert completed[0]["preview"]["scenes"][1]["image_status"] == "pending"


def test_storyboard_stream_delivers_progress_before_generation_finishes(monkeypatch):
    import asyncio
    import api

    release = threading.Event()

    def generate(_request, progress):
        progress({"type": "progress", "stage": "images", "detail": "Gambar pertama selesai", "completed": 1, "total": 3})
        assert release.wait(timeout=5)
        return SimpleNamespace(model_dump=lambda **_kwargs: {"title": "Storyboard selesai"})

    monkeypatch.setattr(api, "build_storyboard_preview", generate)
    response = api.stream_storyboard_preview(api.StoryboardPreviewRequest(story_text="Cerita saya"))

    async def consume():
        iterator = response.body_iterator
        try:
            first = json.loads(await anext(iterator))
            assert first["type"] == "progress"
            assert first["completed"] == 1
            release.set()
            last = json.loads(await anext(iterator))
            assert last["type"] == "result"
            assert last["preview"]["title"] == "Storyboard selesai"
        finally:
            release.set()
            await iterator.aclose()

    asyncio.run(consume())
    assert response.headers["x-accel-buffering"] == "no"


def test_storyboard_stream_exposes_provider_errors(monkeypatch):
    import asyncio
    import api

    def fail(_request, progress):
        raise api.HTTPException(status_code=502, detail="Generator gambar tidak siap")

    monkeypatch.setattr(api, "build_storyboard_preview", fail)
    response = api.stream_storyboard_preview(api.StoryboardPreviewRequest(story_text="Cerita saya"))

    async def consume():
        return [json.loads(chunk) async for chunk in response.body_iterator]

    assert asyncio.run(consume()) == [{"type": "error", "detail": "Generator gambar tidak siap"}]


def test_short_defaults_are_retention_dense_but_manual_three_minutes_remains_valid():
    request = ClipJobRequest(source_file="fake.mp4")

    assert request.min_duration == 25
    assert request.max_duration == 45
    assert ClipJobRequest(source_file="fake.mp4", max_duration=180).max_duration == 180
    assert request.model == "Systran/faster-whisper-medium"
    assert request.crop_mode == "person"
    assert request.caption_position == "bottom"
    assert request.ai_base_url.endswith(":11434/v1")
    assert request.ai_model == "llama3.2-id:latest"
    assert request.required_hashtags == [
        "viralindonesia",
        "trendingindonesia",
        "kontenpilihan",
    ]


def test_story_resume_accepts_ten_minute_target():
    request = ClipJobRequest(
        source_file="fake.mp4",
        clip_mode="highlight_5m",
        compilation_target_seconds=600,
    )

    assert request.compilation_target_seconds == 600


@pytest.mark.parametrize("aspect", ["9:16", "16:9"])
def test_long_animate_normalization_and_command_use_script_file(tmp_path, aspect):
    script = (
        "Perubahan yang bertahan lama dimulai dari kebiasaan kecil. "
        "Kita menyusun satu tindakan sederhana, mengulanginya, lalu mengevaluasi hasilnya "
        "agar kemajuan tetap terasa nyata setiap hari."
    )
    request = normalize_job_request(
        ClipJobRequest(
            clip_mode="long_animate",
            story_aspect_ratio=aspect,
            script_text=script,
            confirm_long_animate_rights=True,
        )
    )
    script_path = tmp_path / "input_script.txt"
    script_path.write_text(script, encoding="utf-8")

    command = build_clipper_command(request, tmp_path, script_path)

    assert request.top == 1
    assert request.analyze_seconds is None
    assert request.burn_subtitles is True
    assert request.require_creative_commons is False
    assert command[command.index("--clip-mode") + 1] == "long_animate"
    assert command[command.index("--script-file") + 1] == str(script_path)
    assert command[command.index("--long-animate-output-aspect") + 1] == aspect


def test_original_rebuild_normalization_keeps_source_and_enforces_safe_flags(monkeypatch, tmp_path):
    import api

    monkeypatch.setattr(api, "fetch_video_duration", lambda _url: 600.0)
    request = normalize_job_request(
        ClipJobRequest(
            url="https://www.youtube.com/watch?v=safe-source",
            clip_mode="original_rebuild",
            confirm_source_rights=True,
            confirm_long_animate_rights=True,
            creator_perspective="Saya menilai perubahan kecil harus dibuktikan dengan evaluasi yang konsisten setiap minggu.",
            source_rights_evidence="CC source URL checked 2026-08-30",
            provider_rights_evidence="Provider commercial terms checked 2026-08-30",
            ai_enabled=True,
            ai_base_url="http://localhost:11434/v1",
            ai_model="test-model",
        )
    )

    command = build_clipper_command(request, tmp_path)

    assert request.top == 1
    assert request.burn_subtitles is True
    assert request.enhanced_edit is True
    assert command[command.index("--clip-mode") + 1] == "original_rebuild"
    assert command[1] == "clipper.py"
    assert request.url in command
    assert "--script-file" not in command
    assert "--require-creative-commons" in command
    assert "--confirm-source-rights" in command
    assert "--confirm-provider-rights" in command
    assert command[command.index("--creator-perspective") + 1] == request.creator_perspective
    assert command[command.index("--source-rights-evidence") + 1] == request.source_rights_evidence
    assert command[command.index("--provider-rights-evidence") + 1] == request.provider_rights_evidence


def test_clipper_command_passes_user_creator_recording_without_voice_clone(tmp_path):
    voice_path = tmp_path / "my-voice.m4a"
    request = ClipJobRequest(
        source_file="owned.mp4",
        creator_perspective="Menurut saya konteks utama ini perlu dijelaskan sebelum mengambil kesimpulan.",
        creator_commentary_file=str(voice_path),
    )

    command = build_clipper_command(request, tmp_path)

    assert command[command.index("--creator-commentary-file") + 1] == str(voice_path)


def test_automatic_topic_rebuild_needs_no_manual_compliance_form(monkeypatch, tmp_path):
    import api

    monkeypatch.setattr(api, "fetch_video_duration", lambda _url: 600.0)
    request = normalize_job_request(
        ClipJobRequest(
            url="https://www.youtube.com/watch?v=research-source",
            clip_mode="original_rebuild",
            automatic_topic_rebuild=True,
            auto_upload_youtube=True,
            ai_enabled=True,
            ai_base_url="http://localhost:11434/v1",
            ai_model="test-model",
        )
    )

    command = build_clipper_command(request, tmp_path)

    assert request.creator_perspective == ""
    assert request.confirm_source_rights is False
    assert request.confirm_long_animate_rights is False
    assert request.auto_upload_youtube is False
    assert "--automatic-topic-rebuild" in command
    assert command[command.index("--rebuild-output-aspect") + 1] == "9:16"
    assert float(command[command.index("--rebuild-target-duration") + 1]) == request.max_duration
    assert "--confirm-source-rights" not in command
    assert "--confirm-provider-rights" not in command


def test_create_automatic_topic_rebuild_is_retired(monkeypatch):
    import api
    import pytest
    from fastapi import HTTPException

    class FakeThread:
        def __init__(self, *args, **kwargs):
            self.started = False

        def start(self):
            self.started = True

    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(api, "processed_source_history", set())
    monkeypatch.setattr(api, "source_usage_history", {})
    monkeypatch.setattr(api, "fetch_video_duration", lambda _url: 600.0)
    monkeypatch.setattr(api.threading, "Thread", FakeThread)

    with pytest.raises(HTTPException) as error:
        api.create_job(
            ClipJobRequest(
                url="https://www.youtube.com/watch?v=research-source",
                clip_mode="original_rebuild",
                automatic_topic_rebuild=True,
                allow_reprocess_source=True,
                auto_upload_youtube=True,
                ai_enabled=True,
                ai_base_url="http://localhost:11434/v1",
                ai_model="test-model",
            )
        )
    assert error.value.status_code == 410


def test_create_original_rebuild_is_retired_before_source_access():
    import api
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        api.create_job(
            ClipJobRequest(
                source_file="not-opened.mp4",
                clip_mode="original_rebuild",
                confirm_source_rights=True,
                confirm_long_animate_rights=True,
                source_rights_evidence="Written permission checked today",
                provider_rights_evidence="Commercial provider terms checked today",
            )
        )
    assert error.value.status_code == 410


def test_rights_checkbox_creates_automatic_audit_note():
    request = ensure_source_rights_attestation(
        ClipJobRequest(
            url="https://youtu.be/rights-source",
            confirm_source_rights=True,
            auto_upload_youtube=True,
        )
    )

    assert len(request.source_rights_evidence.split()) >= 6
    assert "dicatat otomatis" in request.source_rights_evidence


def test_normalize_keeps_under_budget_target(monkeypatch):
    import api

    monkeypatch.setattr(api, "probe_media_duration", lambda path: 600.0)
    req = ClipJobRequest(source_file="fake.mp4", top=3, min_duration=35, max_duration=180)
    out = normalize_job_request(req)
    assert out.top == 3


def test_normalize_clamps_manual_target_to_request_cap(monkeypatch):
    import api

    monkeypatch.setattr(api, "fetch_video_duration", lambda url: 7200.0)
    req = ClipJobRequest(url="https://youtu.be/x", top=30, min_duration=35, max_duration=180)
    out = normalize_job_request(req)
    assert out.top == MAX_REQUESTED_CLIPS


def test_auto_analyze_seconds_for_long_video_is_capped():
    assert choose_auto_analyze_seconds(7200) == MAX_AUTO_ANALYSIS_SECONDS


def test_viral_search_only_accepts_uploads_from_last_30_days():
    today = datetime.now(timezone.utc)
    fresh = {"upload_date": (today - timedelta(days=30)).strftime("%Y%m%d")}
    stale = {"upload_date": (today - timedelta(days=31)).strftime("%Y%m%d")}

    assert is_fresh_viral_upload(fresh, 30) is True
    assert is_fresh_viral_upload(stale, 30) is False
    assert is_fresh_viral_upload({"upload_date": ""}, 30) is False


def test_youtube_published_after_uses_requested_search_window():
    threshold = datetime.fromisoformat(youtube_published_after(30).replace("Z", "+00:00"))
    age = datetime.now(timezone.utc) - threshold

    assert timedelta(days=29, hours=23) < age < timedelta(days=30, minutes=1)
    fallback_threshold = datetime.fromisoformat(youtube_published_after(180).replace("Z", "+00:00"))
    fallback_age = datetime.now(timezone.utc) - fallback_threshold
    assert timedelta(days=179, hours=23) < fallback_age < timedelta(days=180, minutes=1)


def test_viral_search_is_broad_but_keeps_an_islamic_information_lens():
    import pytest
    from pydantic import ValidationError

    queries = default_viral_video_search_queries()
    assert len(queries) >= 50
    assert "misteri dalam islam" in queries
    assert "podcast horor indonesia" not in queries
    assert "podcast cerita seram indonesia" not in queries
    assert "cerita horor pendakian gunung" not in queries
    assert "mitos dan fakta menurut islam" in queries
    assert ViralVideoSearchRequest().search_limit_per_query == 25
    assert ViralVideoSearchRequest().max_metadata_checks == 24
    assert ViralVideoSearchRequest().min_views == 0
    assert AutoViralRequest().min_views == 0
    assert ViralVideoSearchRequest(max_age_days=180).max_age_days == 180
    with pytest.raises(ValidationError):
        ViralVideoSearchRequest(max_age_days=366)


def test_new_jobs_default_to_clean_detail_auto_fyp_visuals():
    request = ClipJobRequest(source_file="/tmp/source.mp4")

    assert request.visual_mode == "auto_fyp"
    assert request.background_mode == "keep"
    assert AutoViralRequest().visual_mode == "auto_fyp"
    assert AutoViralRequest().background_mode == "keep"
    assert AutoViralRequest().auto_upload_youtube is False
    assert AutoViralRequest().niche == "auto"
    assert ViralVideoSearchRequest().niche == "auto"


def test_practical_life_niche_owns_default_search_positions():
    request = ViralVideoSearchRequest(niche="islamic_practical_life")

    assert request.queries[0] == "tanya jawab islam masalah orang tua"
    assert request.queries[1].startswith("kajian rumah tangga islami")
    assert "podcast horor indonesia" not in request.queries


def test_legacy_visual_modes_are_migrated_to_auto_fyp():
    request = ClipJobRequest(source_file="/tmp/source.mp4", visual_mode="retro_tv")
    auto_request = AutoViralRequest(visual_mode="retro_tv")

    assert request.visual_mode == "auto_fyp"
    assert auto_request.visual_mode == "auto_fyp"
    command = build_clipper_command(request)
    assert command[command.index("--visual-mode") + 1] == "auto_fyp"


def test_configured_viral_queries_are_extended_not_replaced(monkeypatch):
    monkeypatch.setenv("VIRAL_CC_SEARCH_QUERIES", "topik khusus|podcast indonesia terbaru")

    queries = default_viral_video_search_queries()

    assert queries[0] == "topik khusus"
    assert queries.count("podcast indonesia terbaru") == 1
    assert len(queries) >= 50
    assert queries.index("misteri dalam islam") < 10
    assert "podcast horor indonesia" not in queries


def test_selected_evergreen_niche_owns_the_first_search_positions():
    mental = ViralVideoSearchRequest(niche="islamic_mental_health")
    finance = ViralVideoSearchRequest(niche="halal_wealth")

    assert mental.video_count == 3
    assert mental.queries[0] == "kesehatan mental islam overthinking"
    assert "podcast horor indonesia" not in mental.queries
    assert finance.queries[0] == "cara mencari rezeki halal berkah"
    assert "podcast horor indonesia" not in finance.queries


def test_broad_islamic_and_religious_niches_have_focused_search_profiles():
    expected_first_queries = {
        "islamic_politics_society": "politik islam indonesia podcast",
        "islamic_podcast_dialogue": "podcast islam indonesia terbaru",
        "quran_hadith_spirituality": "tadabbur al quran indonesia",
        "muslim_family_lifestyle": "podcast keluarga muslim indonesia",
        "religion_culture_interfaith": "podcast agama dan budaya indonesia",
    }

    for niche, first_query in expected_first_queries.items():
        request = ViralVideoSearchRequest(niche=niche)
        assert request.queries[0] == first_query
        assert len(request.queries) >= 12

    politics = {
        "title": "Podcast Politik Islam dan Kebijakan Publik",
        "description": "Dialog masyarakat Muslim tentang demokrasi dan keadilan.",
    }
    assert niche_relevance_score(politics, "islamic_politics_society") >= 50

    automatic_query = youtube_data_api_search_queries(ViralVideoSearchRequest(niche="auto"))[0]
    assert "politik islam indonesia" in automatic_query
    assert "podcast islam indonesia" in automatic_query
    assert "agama budaya indonesia" in automatic_query
    assert "fiqih harian" in automatic_query
    assert "sejarah islam" in automatic_query


def test_faith_prophets_and_converts_niche_has_focused_google_api_terms():
    request = ViralVideoSearchRequest(niche="faith_prophets_converts")

    assert request.queries[0] == "kisah mualaf menemukan islam indonesia"
    assert "kisah nabi lengkap penuh hikmah" in request.queries
    assert youtube_data_api_search_queries(request) == [
        "iman islam|cerita nabi|kisah nabi|kisah mualaf|perjalanan mualaf|kisah hidayah"
    ]
    assert niche_relevance_score(
        {
            "title": "Kisah Mualaf Menemukan Hidayah dan Mengucap Syahadat",
            "description": "Perjalanan iman setelah membaca Al Quran.",
        },
        "faith_prophets_converts",
    ) >= 50


def test_current_viral_niche_uses_indonesian_freshness_queries():
    request = ViralVideoSearchRequest(niche="islamic_current_viral")

    assert request.queries[0] == "isu muslim indonesia viral hari ini"
    year_variant = next(
        query for query in request.queries
        if query.startswith("isu muslim indonesia viral hari ini terbaru")
    )
    assert str(datetime.now(timezone.utc).year) in year_variant


def test_search_filter_defaults_match_long_form_cc_growth_layout():
    request = ViralVideoSearchRequest(niche="islamic_current_viral")

    assert request.duration_filter == "over_20"
    assert request.upload_date_filter == "this_week"
    assert request.definition_filter == "hd"
    assert request.sort_order == "relevance"
    assert request.max_age_days == 7


def test_search_filter_revalidates_duration_date_and_hd_metadata():
    request = ViralVideoSearchRequest(
        niche="islamic_history",
        duration_filter="over_20",
        upload_date_filter="this_year",
        definition_filter="hd",
    )
    valid = {
        "duration": 1800,
        "upload_date": datetime.now(timezone.utc).strftime("%Y%m%d"),
        "definition": "hd",
        "view_count": 5_000,
    }

    assert viral_search_filter_rejection_reason(valid, request) == ""
    assert viral_search_filter_rejection_reason(
        {**valid, "view_count": 1}, request
    ) == ""
    assert "20 menit" in viral_search_filter_rejection_reason(
        {**valid, "duration": 900}, request
    )
    assert "HD" in viral_search_filter_rejection_reason(
        {**valid, "definition": "sd"}, request
    )


def test_niche_relevance_rewards_master_context_terms_not_generic_islam_label():
    aligned = {
        "title": "Cara Mengatasi Overthinking dan Cemas dengan Tawakal",
        "description": "Psikologi Islam untuk ketenangan hati dan emosi.",
    }
    generic = {
        "title": "Kajian Islam Terbaru",
        "description": "Ceramah umum untuk umat.",
    }

    assert niche_relevance_score(aligned, "islamic_mental_health") >= 50
    assert niche_relevance_score(generic, "islamic_mental_health") == 0


def test_kindness_niche_expands_channel_without_losing_islamic_identity():
    request = ViralVideoSearchRequest(niche="kindness_social_good")
    aligned = {
        "title": "Menolong Tetangga dengan Empati dan Akhlak Mulia",
        "description": (
            "Nasihat Islam tentang sedekah, menjaga lisan, dan saling mengingatkan "
            "dengan lembut dalam kehidupan sehari-hari."
        ),
        "default_audio_language": "id",
    }

    assert request.queries[0] == "kisah kebaikan sederhana menurut islam"
    assert niche_relevance_score(aligned, "kindness_social_good") >= 50
    assert islamic_information_score(aligned) >= 24
    assert niche_candidate_rejection_reason(aligned, "kindness_social_good") == ""


def test_islamic_information_gate_ignores_views_but_rejects_unrelated_entertainment():
    informative = {
        "title": "Podcast Politik Islam dan Keadilan Publik",
        "description": "Dialog ulama membahas konteks kebijakan untuk umat Indonesia.",
        "default_audio_language": "id",
        "view_count": 37,
    }
    high_view_horror = {
        "title": "Podcast Horor Rumah Angker Viral",
        "description": "Cerita hantu dan penampakan paling menyeramkan.",
        "default_audio_language": "id",
        "view_count": 8_000_000,
    }

    assert islamic_information_score(informative) >= 24
    assert islamic_information_score({**informative, "view_count": 8_000_000}) == (
        islamic_information_score(informative)
    )
    assert niche_candidate_rejection_reason(
        informative, "islamic_politics_society"
    ) == ""
    assert "nilai informasi Islam" in niche_candidate_rejection_reason(
        high_view_horror, "auto"
    )


def test_view_count_never_blocks_an_otherwise_valid_source():
    request = ViralVideoSearchRequest(
        niche="islamic_politics_society",
        min_views=5_000,
        duration_filter="over_20",
        definition_filter="hd",
    )
    low_view = {
        "duration": 1800,
        "definition": "hd",
        "height": 1080,
        "view_count": 3,
        "upload_date": datetime.now(timezone.utc).strftime("%Y%m%d"),
    }

    assert viral_search_filter_rejection_reason(low_view, request) == ""


def test_content_first_rank_can_put_a_small_informative_source_above_a_large_shallow_one():
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    low_view_informative = {
        "id": "small-source",
        "title": "Podcast Politik Islam: Amanah, Keadilan, dan Kebijakan Publik",
        "description": "Dialog ulama menjelaskan demokrasi, kepemimpinan, hak umat Muslim, dan konteks hukum Indonesia.",
        "default_audio_language": "id",
        "view_count": 37,
        "like_count": 2,
        "duration": 1800,
        "upload_date": today,
    }
    high_view_shallow = {
        "id": "large-source",
        "title": "Podcast Islam Indonesia",
        "description": "Kajian Islam terbaru untuk umat.",
        "default_audio_language": "id",
        "view_count": 8_000_000,
        "like_count": 300_000,
        "duration": 1800,
        "upload_date": today,
    }

    small = compact_source_payload(low_view_informative, "auto")
    large = compact_source_payload(high_view_shallow, "auto")

    assert small["information_score"] > large["information_score"]
    assert small["score"] > large["score"]
    assert small["views"] < large["views"]


def test_auto_niche_selects_the_strongest_supported_theme():
    source = {
        "title": "Cara Mengatasi Overthinking dan Cemas dengan Tawakal",
        "description": "Psikologi Islam untuk ketenangan hati dan emosi.",
    }

    niche, score = best_matching_niche(source)

    assert niche == "islamic_mental_health"
    assert score >= 50
    assert niche_relevance_score(source, "auto") == score


def test_indonesian_niche_gate_rejects_english_zero_match_even_with_high_views():
    english = {
        "title": "Muslims Confront University Students You Need To See This",
        "description": "A popular discussion with millions of views.",
        "view_count": 10_000_000,
    }
    indonesian = {
        "title": "Kisah Nabi yang Jarang Diketahui",
        "description": "Kajian sejarah Islam untuk memahami hikmah para sahabat.",
        "default_audio_language": "id",
        "view_count": 5_000,
    }

    assert indonesian_language_score(english) == 0
    assert niche_candidate_rejection_reason(english, "islamic_history")
    assert indonesian_language_score(indonesian) == 100
    assert niche_candidate_rejection_reason(indonesian, "islamic_history") == ""


def test_selected_sources_limit_campaign_target_and_disable_auto_upload_when_requested():
    request = AutoViralRequest(
        niche="fiqih_harian",
        video_count=5,
        source_urls=[
            "https://youtu.be/abcDEF12345",
            "https://youtube.com/watch?v=xyzDEF12345",
        ],
        auto_upload_youtube=False,
    )

    assert request.video_count == 2
    assert request.auto_upload_youtube is False
    assert request.queries[0] == "kesalahan shalat yang sering tidak disadari"


def test_search_returns_ranked_top_three_from_larger_candidate_pool(monkeypatch):
    import api

    candidates = [
        {
            "url": f"https://youtube.com/watch?v=demoRank{i:02}",
            "title": f"Kandidat {i}",
            "score": float(i),
        }
        for i in range(1, 10)
    ]
    monkeypatch.delenv("YOUTUBE_DATA_API_KEY", raising=False)
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "false")
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(
        api,
        "search_auto_viral_sources",
        lambda *_args, **_kwargs: list(candidates),
    )

    selected = search_viral_video_sources(
        ViralVideoSearchRequest(niche="islamic_history", video_count=3)
    )

    assert [item["score"] for item in selected] == [9.0, 8.0, 7.0]
    assert [item["rank"] for item in selected] == [1, 2, 3]


def test_fast_google_api_search_does_not_enter_slow_ytdlp_fallback(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(
        api,
        "search_youtube_data_api_viral_sources",
        lambda *_args, **_kwargs: [
            {
                "url": "https://youtube.com/watch?v=fastApi12345",
                "title": "Kajian Indonesia Terbaru",
                "score": 90.0,
                "viral_score": 80.0,
                "search_provider": "youtube_data_api",
            }
        ],
    )

    def fail_slow_fallback(*_args, **_kwargs):
        raise AssertionError("yt-dlp fallback must not run in fast API mode")

    monkeypatch.setattr(api, "search_auto_viral_sources", fail_slow_fallback)

    selected = search_viral_video_sources(
        ViralVideoSearchRequest(niche="islamic_current_viral", video_count=3)
    )

    assert len(selected) == 1
    assert selected[0]["search_provider"] == "youtube_data_api"
    assert selected[0]["search_elapsed_ms"] >= 0


def test_fast_google_api_combines_niche_terms_into_one_quota_call(monkeypatch):
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setenv("VIRAL_CC_MAX_API_QUERIES", "4")
    request = AutoViralRequest(niche="islamic_current_viral")

    queries = youtube_data_api_search_queries(request)

    assert len(queries) == 1
    assert "|" in queries[0]
    assert "kajian islam terbaru" in queries[0]
    assert len(queries[0]) < 180


def test_fast_google_api_query_can_be_overridden_without_exposing_key(monkeypatch):
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setenv(
        "VIRAL_CC_FAST_API_QUERY",
        "kajian islam indonesia|nasihat penuh hikmah",
    )

    assert youtube_data_api_search_queries(AutoViralRequest()) == [
        "kajian islam indonesia|nasihat penuh hikmah"
    ]


def test_youtube_trend_chart_seeds_cc_search_and_adds_ranking_signal(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_USE_TREND_CHART", "true")
    monkeypatch.setenv("VIRAL_CC_TREND_SEED_LIMIT", "2")
    observed_search_query = ""
    call_count = {"videos": 0}

    def fake_api(path, params):
        nonlocal observed_search_query
        if path == "videos" and params.get("chart") == "mostPopular":
            return {
                "items": [{
                    "id": "trend-1",
                    "snippet": {
                        "title": "Fenomena Sedekah Viral di Indonesia",
                        "description": "Berita muslim Indonesia dan hikmah sedekah.",
                        "defaultAudioLanguage": "id",
                    },
                }]
            }
        if path == "search":
            observed_search_query = str(params["q"])
            return {"items": [{"id": {"videoId": "cc-1"}}]}
        call_count["videos"] += 1
        return {
            "items": [{
                "id": "cc-1",
                "snippet": {
                    "title": "Hikmah di Balik Fenomena Sedekah",
                    "description": "Kajian Islam Indonesia tentang sedekah.",
                    "publishedAt": datetime.now(timezone.utc).isoformat(),
                    "defaultAudioLanguage": "id",
                    "liveBroadcastContent": "none",
                },
                "statistics": {"viewCount": "10000", "likeCount": "800"},
                "contentDetails": {"duration": "PT30M", "definition": "hd"},
                "status": {"license": "creativeCommon"},
            }]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    selected = search_youtube_data_api_viral_sources(
        AutoViralRequest(niche="islamic_current_viral", video_count=1),
        "missing-run",
        stop_after=1,
    )

    assert "Fenomena Sedekah Viral" in observed_search_query
    assert call_count["videos"] == 1
    assert selected[0]["trend_signal_score"] > 0
    assert "sedekah" in selected[0]["trend_matches"]


def test_scheduled_discovery_prefers_youtube_api_over_ytdlp(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_REQUIRE_YOUTUBE_DATA_API", "true")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setattr(
        api,
        "search_youtube_data_api_viral_sources",
        lambda *_args, **_kwargs: [
            {
                "url": "https://youtube.com/watch?v=api-first",
                "title": "Podcast Indonesia dengan tiga cerita kuat",
                "score": 90,
                "momentum_score": 90,
                "language_score": 100,
                "engagement_rate": 0.02,
                "views_per_day": 20_000,
                "age_days": 2,
                "duration": 1_800,
            }
        ],
    )
    monkeypatch.setattr(
        api,
        "search_auto_viral_sources",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("unexpected yt-dlp fallback")),
    )
    run = api.AutoViralRun(
        id="scheduled-test",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(video_count=1),
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run

    selected = api.discover_auto_viral_campaign_sources(
        run.request,
        run.id,
        set(),
        3,
    )

    assert selected[0]["url"].endswith("api-first")
    assert api.auto_viral_runs[run.id].search_provider == "youtube_data_api"


def test_auto_viral_schedule_reads_interval_and_safe_review_defaults(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_INTERVAL_HOURS", "4")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "4")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_SECONDS", "360")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "false")
    monkeypatch.setattr(
        api, "scheduled_ryuundy_theme_profile",
        lambda: ("life_comeback", api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]),
    )
    monkeypatch.setattr(api, "auto_viral_scheduler_running", True)
    monkeypatch.setattr(
        api,
        "auto_viral_scheduler_next_run_at",
        datetime.now(timezone.utc) + timedelta(hours=4),
    )

    request = api.scheduled_auto_viral_request()
    status = api.auto_viral_schedule_status()

    assert request.niche == "auto"
    assert request.video_count == 2
    assert request.auto_upload_youtube is False
    assert request.create_paired_long_video is True
    assert request.paired_long_duration == 360
    assert status.enabled is True
    assert status.scheduler_running is True
    assert status.interval_hours == 4
    assert status.paired_long_video_enabled is True
    assert status.paired_long_duration == 360
    assert status.next_run_at


def test_auto_viral_schedule_frontend_override_is_durable(monkeypatch, tmp_path):
    import api

    control_path = tmp_path / "schedule-control.json"
    monkeypatch.setattr(api, "AUTO_VIRAL_SCHEDULE_CONTROL_PATH", control_path)
    monkeypatch.setattr(api, "auto_viral_schedule_enabled_override", None)
    monkeypatch.setattr(api, "auto_viral_scheduler_thread", None)
    monkeypatch.setattr(api, "auto_viral_scheduler_running", False)
    monkeypatch.setattr(api, "start_auto_viral_scheduler_if_enabled", lambda: None)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ENABLED", "true")

    disabled = api.set_auto_viral_schedule(
        api.AutoViralScheduleControlRequest(enabled=False)
    )

    assert disabled.enabled is False
    assert json.loads(control_path.read_text(encoding="utf-8"))["enabled"] is False

    enabled = api.set_auto_viral_schedule(
        api.AutoViralScheduleControlRequest(enabled=True)
    )

    assert enabled.enabled is True
    assert api.load_auto_viral_schedule_override() is True


def test_scheduled_auto_viral_request_targets_five_shorts_and_two_longs(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "5")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_COUNT", "2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setattr(
        api, "scheduled_ryuundy_theme_profile",
        lambda: ("life_comeback", api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]),
    )
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 5
    assert request.create_paired_long_video is True
    assert request.paired_long_video_count == 2
    assert api.auto_viral_paired_long_limit(request) == 2


def test_scheduled_auto_viral_request_supports_nineteen_shorts_and_one_long(
    monkeypatch,
):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "19")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setattr(
        api, "scheduled_ryuundy_theme_profile",
        lambda: ("life_comeback", api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]),
    )
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "19")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "1")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 19
    assert request.create_paired_long_video is True
    assert request.paired_long_video_count == 1
    assert api.auto_viral_paired_long_limit(request) == 1


def test_scheduled_monetization_profile_uses_three_distinct_short_sources(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "3")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PODCAST_CLIPS_PER_VIDEO", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "3")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "3")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "0")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 3
    assert request.clips_per_video == 1
    assert request.create_paired_long_video is False
    assert api.auto_viral_daily_upload_limit() == 3
    assert api.auto_viral_daily_short_upload_target() == 3
    assert api.auto_viral_daily_long_upload_target() == 0


@pytest.mark.parametrize(
    "error",
    [
        "YOUTUBE_DAILY_UPLOAD_LIMIT: rolling 24 jam tercapai",
        "Daily upload limit reached. You can upload more videos in 24 hours.",
        "Batas upload harian tercapai",
    ],
)
def test_youtube_platform_daily_upload_limit_error_is_recognized(error):
    import api

    assert api.youtube_platform_daily_upload_limit_error(error) is True


def test_scheduled_auto_viral_request_only_fills_remaining_daily_mix(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "5")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 3, "long": 2},
    )
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("gaming_story", api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"]),
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 2
    assert request.paired_long_video_count == 0
    assert request.create_paired_long_video is False
    assert request.auto_publish_paired_long_video is False


def test_scheduled_auto_viral_request_fills_missing_long_without_sixth_short(
    monkeypatch,
):
    import api

    monkeypatch.setattr(api, "scheduled_ryuundy_theme_profile", lambda:
        ("gaming_story", dict(api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"])))

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "5")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED", "true")
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_EVIDENCE",
        "Izin komersial audio visual terdokumentasi dari pemilik sumber",
    )
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_CREATOR_PERSPECTIVE",
        "Perspektif kreator memberi konteks dan pelajaran yang utuh untuk penonton",
    )
    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "false")
    monkeypatch.setenv("YOUTUBE_HEADLESS", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "false")
    monkeypatch.setenv("YOUTUBE_UPLOAD_FORCE_CDP", "false")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 5, "long": 1},
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 1
    assert request.auto_upload_youtube is False
    assert request.create_paired_long_video is True
    assert request.paired_long_video_count == 1
    assert request.auto_publish_paired_long_video is True


def test_scheduled_upload_accepts_ready_live_chrome(monkeypatch):
    import api

    monkeypatch.setattr(api, "scheduled_ryuundy_theme_profile", lambda:
        ("gaming_story", dict(api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"])))

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED", "true")
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_EVIDENCE",
        "Izin komersial audio visual terdokumentasi dari pemilik sumber",
    )
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_CREATOR_PERSPECTIVE",
        "Perspektif kreator memberi konteks dan pelajaran yang utuh untuk penonton",
    )
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_FORCE_CDP", "true")
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda *_args: True)
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )

    request = api.scheduled_auto_viral_request()

    assert request.auto_upload_youtube is True


def test_backend_startup_promotes_ready_cdp_for_automatic_uploads(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "false")
    monkeypatch.setenv("YOUTUBE_UPLOAD_FORCE_CDP", "false")
    monkeypatch.setenv("YOUTUBE_UPLOAD_STORAGE_STATE_FIRST", "true")
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda *_args: True)

    assert api.enable_ready_youtube_cdp_for_automation() is True
    assert api.youtube_upload_uses_cdp() is True
    assert api.youtube_upload_force_cdp() is True
    assert api.youtube_upload_storage_state_first() is False


def test_manual_auto_viral_request_keeps_pair_every_source_compatibility():
    import api

    manual = AutoViralRequest(video_count=3, create_paired_long_video=True)
    capped = AutoViralRequest(
        video_count=5,
        create_paired_long_video=True,
        paired_long_video_count=2,
    )

    assert api.auto_viral_paired_long_limit(manual) == 3
    assert api.auto_viral_paired_long_limit(capped) == 2


def test_auto_viral_schedule_waits_for_machine_uptime_and_previous_completion(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "3")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 10 * 60)
    latest = api.AutoViralRun(
        id="finished-cycle",
        status="completed",
        trigger="schedule",
        created_at=(now - timedelta(hours=4)).isoformat(),
        updated_at=(now - timedelta(hours=1)).isoformat(),
        finished_at=(now - timedelta(hours=1)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )

    next_run = api.auto_viral_next_run_at(now, latest, None)

    assert next_run == now + timedelta(hours=2)
    assert api.auto_viral_next_run_at(now, latest, "active-run") is None


def test_auto_viral_first_cycle_obeys_remaining_boot_grace(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP", "true")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 12 * 60)

    assert api.auto_viral_next_run_at(now, None, None) == now + timedelta(minutes=18)


def test_claimed_scheduled_clip_immediately_searches_for_replacement(monkeypatch):
    import api

    now = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
    latest = api.AutoViralRun(
        id="claimed-needs-replacement",
        status="failed",
        trigger="schedule",
        created_at=(now - timedelta(minutes=20)).isoformat(),
        updated_at=(now - timedelta(seconds=10)).isoformat(),
        finished_at=(now - timedelta(seconds=10)).isoformat(),
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[{"status": "copyright_claimed", "job_id": "deleted-job"}],
    )
    monkeypatch.setenv("AUTO_VIRAL_REPLACE_CLAIMED_SOURCE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now


def test_failed_tiktok_cron_slot_is_replaced_when_youtube_target_is_full(monkeypatch):
    import api
    from types import SimpleNamespace

    now = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
    youtube_ok = SimpleNamespace(
        status="completed",
        upload_confirmed=True,
        video_url="https://youtu.be/already-published",
        dry_run=False,
    )
    tiktok_failed = SimpleNamespace(
        status="failed",
        upload_confirmed=False,
        profile_url=None,
        dry_run=False,
    )
    latest = api.AutoViralRun(
        id="tiktok-needs-replacement",
        status="completed",
        trigger="schedule",
        created_at=(now - timedelta(minutes=20)).isoformat(),
        updated_at=(now - timedelta(seconds=10)).isoformat(),
        finished_at=(now - timedelta(seconds=10)).isoformat(),
        request=AutoViralRequest(
            video_count=1,
            auto_upload_youtube=True,
            auto_upload_tiktok=True,
        ),
        processed=[
            {
                "status": "upload_failed",
                "failed_platforms": ["tiktok"],
                "youtube_uploads": [{"id": "youtube-ok"}],
                "tiktok_uploads": [{"id": "tiktok-failed"}],
            }
        ],
    )
    monkeypatch.setenv("AUTO_VIRAL_REPLACE_FAILED_SOURCE", "true")
    monkeypatch.setattr(api, "youtube_uploads", {"youtube-ok": youtube_ok})
    monkeypatch.setattr(api, "tiktok_uploads", {"tiktok-failed": tiktok_failed})
    monkeypatch.setattr(api, "auto_viral_daily_mix_incomplete", lambda _now: False)
    monkeypatch.setattr(
        api,
        "auto_viral_daily_upload_slots",
        lambda platform, _now=None: 1 if platform == "tiktok" else 0,
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now

    latest.processed = [{"status": "upload_failed", "job_id": "deleted-job"}]
    monkeypatch.setenv("AUTO_VIRAL_REPLACE_FAILED_SOURCE", "true")

    assert api.auto_viral_next_run_at(now, latest, None) == now


def test_auto_viral_recurring_run_on_startup_does_not_wait_for_old_completion(monkeypatch):
    import api

    now = datetime(2026, 10, 18, 13, 30, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP", "true")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "24")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 45 * 60)
    latest = api.AutoViralRun(
        id="previous-boot-cycle",
        status="completed",
        trigger="schedule",
        created_at=(now - timedelta(hours=6)).isoformat(),
        updated_at=(now - timedelta(hours=5)).isoformat(),
        finished_at=(now - timedelta(hours=5)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now


def test_auto_viral_once_per_boot_does_not_repeat_after_attempt(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_KEY", "kindness-once-v1")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 45 * 60)
    latest = api.AutoViralRun(
        id="this-boot-attempt",
        status="failed",
        trigger="schedule",
        schedule_key="kindness-once-v1",
        created_at=(now - timedelta(minutes=10)).isoformat(),
        updated_at=(now - timedelta(minutes=5)).isoformat(),
        finished_at=(now - timedelta(minutes=5)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )

    assert api.auto_viral_next_run_at(now, latest, None) is None


def test_auto_viral_once_per_boot_retries_failed_attempt(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES", "5")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_KEY", "kindness-once-v1")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 45 * 60)
    latest = api.AutoViralRun(
        id="failed-attempt",
        status="failed",
        trigger="schedule",
        schedule_key="kindness-once-v1",
        created_at=(now - timedelta(minutes=10)).isoformat(),
        updated_at=(now - timedelta(minutes=2)).isoformat(),
        finished_at=(now - timedelta(minutes=2)).isoformat(),
        request=AutoViralRequest(video_count=3),
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now + timedelta(minutes=3)


def test_auto_viral_recurring_schedule_retries_failed_discovery(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES", "5")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "24")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 60 * 60)
    latest = api.AutoViralRun(
        id="failed-discovery",
        status="failed",
        trigger="schedule",
        created_at=(now - timedelta(minutes=20)).isoformat(),
        updated_at=(now - timedelta(minutes=2)).isoformat(),
        finished_at=(now - timedelta(minutes=2)).isoformat(),
        request=AutoViralRequest(video_count=3, auto_upload_youtube=True),
        processed=[],
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now + timedelta(minutes=3)


def test_failed_schedule_starts_fresh_discovery_when_daily_short_target_is_incomplete(
    monkeypatch,
):
    import api

    now = datetime(2026, 10, 24, 1, 40, tzinfo=timezone.utc)
    latest = api.AutoViralRun(
        id="interrupted-after-restart",
        status="failed",
        trigger="schedule",
        created_at=(now - timedelta(minutes=20)).isoformat(),
        updated_at=(now - timedelta(minutes=2)).isoformat(),
        finished_at=(now - timedelta(minutes=2)).isoformat(),
        request=AutoViralRequest(video_count=14, auto_upload_youtube=True),
        progress_stage="interrupted",
    )
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "15")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "14")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES", "5")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "24")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "0")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 60 * 60)
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 1, "long": 0},
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now + timedelta(
        minutes=3
    )


def test_auto_viral_upload_backlog_uses_oldest_resumable_run(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 12, 0, tzinfo=timezone.utc)

    def make_run(run_id, created_at, processed):
        return api.AutoViralRun(
            id=run_id,
            status="failed",
            trigger="schedule",
            created_at=created_at.isoformat(),
            updated_at=created_at.isoformat(),
            finished_at=created_at.isoformat(),
            request=AutoViralRequest(
                video_count=3,
                clips_per_video=1,
                auto_upload_youtube=True,
            ),
            processed=processed,
        )

    oldest = make_run(
        "oldest-upload",
        now - timedelta(hours=3),
        [{"job_id": "job-old", "job_status": "completed", "status": "awaiting_upload"}],
    )
    newer = make_run(
        "newer-upload",
        now - timedelta(hours=2),
        [{"job_id": "job-new", "job_status": "completed", "status": "awaiting_upload"}],
    )
    newest_without_clip = make_run(
        "newest-discovery-failure",
        now - timedelta(hours=1),
        [],
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {
            newest_without_clip.id: newest_without_clip,
            newer.id: newer,
            oldest.id: oldest,
        },
    )
    monkeypatch.setattr(
        api,
        "jobs",
        {
            "job-old": SimpleNamespace(
                status="completed",
                clips=[SimpleNamespace(url="/outputs/job-old.mp4")],
            ),
            "job-new": SimpleNamespace(
                status="completed",
                clips=[SimpleNamespace(url="/outputs/job-new.mp4")],
            ),
        },
    )

    assert api.latest_scheduled_auto_viral_run().id == newest_without_clip.id
    assert api.pending_scheduled_auto_viral_upload_run().id == oldest.id


def test_upload_backlog_resume_can_run_while_newer_campaign_is_clipping(monkeypatch):
    import api

    started = []

    class FakeThread:
        def __init__(self, *, target, args, name, daemon):
            started.append(
                {
                    "target": target,
                    "args": args,
                    "name": name,
                    "daemon": daemon,
                }
            )

        def start(self):
            return None

    monkeypatch.setattr(api.threading, "Thread", FakeThread)
    monkeypatch.setattr(api, "auto_viral_active_run_id", "new-clipping-run")
    monkeypatch.setattr(api, "auto_viral_upload_resume_run_ids", set())

    assert api.start_scheduled_auto_viral_upload_resume(
        "old-upload-backlog",
        claim_campaign_slot=False,
    )
    assert api.auto_viral_active_run_id == "new-clipping-run"
    assert api.auto_viral_upload_resume_run_ids == {"old-upload-backlog"}
    assert started[0]["args"] == ("old-upload-backlog",)
    assert started[0]["daemon"] is True

    assert not api.start_scheduled_auto_viral_upload_resume(
        "old-upload-backlog",
        claim_campaign_slot=False,
    )
    assert len(started) == 1


def test_interrupted_schedule_reclaims_completed_clip_job_for_upload(monkeypatch):
    import api

    source_url = "https://www.youtube.com/watch?v=abcdefghijk"
    started = datetime(2026, 10, 17, 11, 28, tzinfo=timezone.utc)
    interrupted = started + timedelta(minutes=27)
    run = api.AutoViralRun(
        id="interrupted-parent",
        status="failed",
        trigger="schedule",
        created_at=started.isoformat(),
        updated_at=interrupted.isoformat(),
        finished_at=interrupted.isoformat(),
        progress_stage="interrupted",
        progress_percent=19,
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
            auto_upload_tiktok=True,
        ),
        selected_sources=[{"url": source_url, "title": "Sumber recovery"}],
    )
    job = ClipJob(
        id="recovered-job",
        status="completed",
        request=ClipJobRequest(url=source_url),
        created_at=(started + timedelta(minutes=11)).isoformat(),
        updated_at=(interrupted + timedelta(hours=20)).isoformat(),
        finished_at=(interrupted + timedelta(hours=20)).isoformat(),
        source_url=source_url,
        source_title="Sumber recovery",
        clips=[ClipFile(name="clip.mp4", url="/outputs/clip.mp4", size_bytes=123)],
    )
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "jobs", {job.id: job})

    assert api.reconcile_interrupted_scheduled_clip_runs() == 1

    recovered = api.auto_viral_runs[run.id]
    assert recovered.status == "queued"
    assert recovered.progress_stage == "resume_pending_upload"
    assert recovered.finished_at is None
    assert recovered.processed[0]["job_id"] == job.id
    assert recovered.processed[0]["job_status"] == "completed"


def test_interrupted_schedule_refreshes_claimed_running_checkpoint(monkeypatch):
    import api

    source_url = "https://www.youtube.com/watch?v=claimedjob1"
    started = datetime(2026, 10, 20, 15, 30, tzinfo=timezone.utc)
    interrupted = started + timedelta(minutes=25)
    run = api.AutoViralRun(
        id="interrupted-claimed-parent",
        status="failed",
        trigger="schedule",
        created_at=started.isoformat(),
        updated_at=interrupted.isoformat(),
        finished_at=interrupted.isoformat(),
        progress_stage="interrupted",
        progress_percent=46,
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
            auto_upload_tiktok=True,
            create_paired_long_video=True,
            paired_long_video_count=2,
        ),
        selected_sources=[{"url": source_url, "title": "Sumber claimed"}],
        processed=[
            {
                "source": {"url": source_url, "title": "Sumber claimed"},
                "title": "Sumber claimed",
                "url": source_url,
                "status": "running",
                "job_id": "claimed-short-job",
                "job_status": "queued",
            }
        ],
    )
    job = ClipJob(
        id="claimed-short-job",
        status="completed",
        request=ClipJobRequest(url=source_url),
        created_at=(started + timedelta(minutes=10)).isoformat(),
        updated_at=(interrupted + timedelta(hours=2)).isoformat(),
        finished_at=(interrupted + timedelta(hours=2)).isoformat(),
        source_url=source_url,
        source_title="Sumber claimed",
        clips=[
            ClipFile(
                name="claimed-short.mp4",
                url="/outputs/claimed-short.mp4",
                size_bytes=321,
            )
        ],
    )
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "jobs", {job.id: job})

    assert api.reconcile_interrupted_scheduled_clip_runs() == 1

    recovered = api.auto_viral_runs[run.id]
    assert recovered.status == "queued"
    assert recovered.progress_stage == "resume_pending_upload"
    assert recovered.finished_at is None
    assert len(recovered.processed) == 1
    assert recovered.processed[0]["job_id"] == job.id
    assert recovered.processed[0]["job_status"] == "completed"
    assert recovered.processed[0]["status"] == "awaiting_upload"
    assert recovered.processed[0]["clip_count"] == 1
    assert "long_job_id" not in recovered.processed[0]


def test_interrupted_schedule_refreshes_claimed_awaiting_upload_checkpoint(monkeypatch):
    import api

    source_url = "https://www.youtube.com/watch?v=awaiting001"
    started = datetime(2026, 10, 22, 0, 30, tzinfo=timezone.utc)
    interrupted = started + timedelta(minutes=45)
    run = api.AutoViralRun(
        id="interrupted-awaiting-parent",
        status="failed",
        trigger="schedule",
        created_at=started.isoformat(),
        updated_at=interrupted.isoformat(),
        finished_at=interrupted.isoformat(),
        progress_stage="interrupted",
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
        ),
        selected_sources=[{"url": source_url, "title": "Sumber menunggu upload"}],
        processed=[
            {
                "source": {"url": source_url, "title": "Sumber menunggu upload"},
                "title": "Sumber menunggu upload",
                "url": source_url,
                "status": "awaiting_upload",
                "job_id": "awaiting-short-job",
                "job_status": "completed",
                "clip_count": 1,
            }
        ],
    )
    job = ClipJob(
        id="awaiting-short-job",
        status="completed",
        request=ClipJobRequest(url=source_url),
        created_at=(started + timedelta(minutes=10)).isoformat(),
        updated_at=(started + timedelta(minutes=20)).isoformat(),
        finished_at=(started + timedelta(minutes=20)).isoformat(),
        source_url=source_url,
        source_title="Sumber menunggu upload",
        clips=[
            ClipFile(
                name="awaiting-short.mp4",
                url="/outputs/awaiting-short.mp4",
                size_bytes=321,
            )
        ],
    )
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "jobs", {job.id: job})

    assert api.reconcile_interrupted_scheduled_clip_runs() == 1

    recovered = api.auto_viral_runs[run.id]
    assert recovered.status == "queued"
    assert recovered.progress_stage == "resume_pending_upload"
    assert recovered.processed[0]["job_id"] == job.id
    assert recovered.processed[0]["status"] == "awaiting_upload"


def test_interrupted_paired_campaign_recovers_only_with_relevant_long(monkeypatch):
    import api

    source_url = "https://www.youtube.com/watch?v=abcdefghijk"
    started = datetime(2026, 10, 17, 11, 28, tzinfo=timezone.utc)
    interrupted = started + timedelta(minutes=27)
    run = api.AutoViralRun(
        id="interrupted-paired-parent",
        status="failed",
        trigger="schedule",
        created_at=started.isoformat(),
        updated_at=interrupted.isoformat(),
        finished_at=interrupted.isoformat(),
        progress_stage="interrupted",
        request=AutoViralRequest(
            video_count=1,
            clips_per_video=1,
            auto_upload_youtube=True,
            create_paired_long_video=True,
            auto_publish_paired_long_video=True,
        ),
        selected_sources=[{"url": source_url, "title": "Sumber recovery pair"}],
    )
    candidate_fields = {
        "index": 1,
        "start": 100.0,
        "end": 135.0,
        "duration": 35.0,
        "score": 90,
        "title": "Pesan utama",
        "reason": "relevan",
        "text": "pesan kebaikan yang utuh",
    }
    short_job = ClipJob(
        id="recovered-short",
        status="completed",
        request=ClipJobRequest(url=source_url),
        created_at=(started + timedelta(minutes=8)).isoformat(),
        updated_at=interrupted.isoformat(),
        source_url=source_url,
        candidates=[ClipCandidate(**candidate_fields)],
        clips=[ClipFile(name="short.mp4", url="/outputs/short.mp4", size_bytes=123)],
    )
    long_job = ClipJob(
        id="recovered-long",
        status="completed",
        request=ClipJobRequest(url=source_url, clip_mode="highlight_5m"),
        created_at=(started + timedelta(minutes=20)).isoformat(),
        updated_at=(interrupted + timedelta(minutes=1)).isoformat(),
        source_url=source_url,
        candidates=[ClipCandidate(**candidate_fields)],
        clips=[ClipFile(name="long.mp4", url="/outputs/long.mp4", size_bytes=456)],
    )
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "jobs", {short_job.id: short_job})

    assert api.reconcile_interrupted_scheduled_clip_runs() == 0
    assert api.auto_viral_runs[run.id].status == "failed"

    monkeypatch.setattr(api, "jobs", {short_job.id: short_job, long_job.id: long_job})

    assert api.reconcile_interrupted_scheduled_clip_runs() == 1
    recovered = api.auto_viral_runs[run.id].processed[0]
    assert recovered["job_id"] == short_job.id
    assert recovered["long_job_id"] == long_job.id
    assert recovered["short_long_relevance"]["passed"] is True
    assert recovered["short_long_pairs"][0]["long_url"] == "/outputs/long.mp4"


def test_auto_viral_upload_retry_reuses_same_checkpoint(monkeypatch):
    import api

    run = api.AutoViralRun(
        id="retry-same-batch",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
            auto_upload_tiktok=True,
        ),
    )
    processed = [
        {"job_id": f"job-{index}", "job_status": "completed", "status": "awaiting_upload"}
        for index in range(3)
    ]
    calls: list[list[dict]] = []

    def fake_upload(_run_id, _request, checkpoint):
        calls.append(checkpoint)
        if len(calls) == 1:
            checkpoint[0]["youtube_uploads"] = [{"id": "yt-1", "status": "completed"}]
            raise RuntimeError("TikTok sementara gagal")
        return checkpoint

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "true")
    monkeypatch.setattr(api, "auto_viral_retry_delay_minutes", lambda: 0)
    monkeypatch.setattr(api, "upload_auto_viral_processed_jobs", fake_upload)
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})

    result = api.upload_auto_viral_until_success(run.id, run.request, processed)

    assert len(calls) == 2
    assert calls[0] is calls[1] is processed
    assert result[0]["youtube_uploads"][0]["id"] == "yt-1"
    assert api.auto_viral_runs[run.id].retry_count == 1


def test_auto_viral_upload_retry_limit_releases_scheduler(monkeypatch):
    import api

    run = api.AutoViralRun(
        id="retry-limit",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
    )
    processed = [
        {
            "job_id": "transient-job",
            "job_status": "completed",
            "status": "awaiting_upload",
        }
    ]
    calls = []

    def always_fail(*_args):
        calls.append(True)
        raise RuntimeError("platform tetap gagal")

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "true")
    monkeypatch.setattr(api, "auto_viral_max_upload_retries", lambda: 1)
    monkeypatch.setattr(api, "auto_viral_retry_delay_minutes", lambda: 0)
    monkeypatch.setattr(api, "upload_auto_viral_processed_jobs", always_fail)
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})

    result = api.upload_auto_viral_until_success(run.id, run.request, processed)

    assert len(calls) == 2
    assert result[0]["status"] == "retry_exhausted"
    assert "setelah 1 retry" in result[0]["error"]
    assert api.auto_viral_runs[run.id].progress_stage == "upload_retry_exhausted"


def test_missing_upload_job_is_held_instead_of_retried_forever(monkeypatch):
    import api

    request = AutoViralRequest(video_count=1, auto_upload_youtube=True)
    run = api.AutoViralRun(
        id="missing-upload-job",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    processed = [
        {
            "job_id": "already-deleted",
            "job_status": "completed",
            "status": "awaiting_upload",
        }
    ]
    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})

    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)

    assert result[0]["status"] == "checkpoint_missing"
    assert "tidak tersedia" in result[0]["error"]
    assert "dipertahankan" in result[0]["cleanup"]


def test_auto_viral_single_completed_job_is_resumable_for_three_source_target(
    monkeypatch,
):
    import api

    run = api.AutoViralRun(
        id="single-result-resume",
        status="failed",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
        ),
        processed=[
            {
                "job_id": "only-good-job",
                "job_status": "completed",
                "status": "awaiting_upload",
                "clip_count": 1,
            }
        ],
    )
    monkeypatch.setattr(
        api,
        "jobs",
        {
            "only-good-job": SimpleNamespace(
                status="completed",
                clips=[SimpleNamespace(url="/outputs/only-good.mp4")],
            )
        },
    )

    assert api.auto_viral_run_can_resume_upload(run) is True


def test_auto_viral_missing_checkpoint_is_not_resumable(monkeypatch):
    import api

    run = api.AutoViralRun(
        id="missing-resume-job",
        status="failed",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[
            {
                "job_id": "deleted-job",
                "job_status": "completed",
                "status": "awaiting_upload",
            }
        ],
    )
    monkeypatch.setattr(api, "jobs", {})

    assert api.auto_viral_run_can_resume_upload(run) is False


def test_scheduled_upload_daily_limit_is_hard_capped_at_thirty_five_wib(monkeypatch):
    import api
    from types import SimpleNamespace

    now = datetime(2026, 10, 17, 16, 30, tzinfo=timezone.utc)  # 23:30 WIB
    run = api.AutoViralRun(
        id="daily-cap",
        status="running",
        trigger="schedule",
        created_at=now.isoformat(),
        updated_at=now.isoformat(),
        request=AutoViralRequest(video_count=20, auto_upload_youtube=True),
        processed=[
            {"job_id": f"cron-job-{index}", "job_status": "completed"}
            for index in range(1, 36)
        ],
    )
    uploads = {
        f"upload-{index}": SimpleNamespace(
            source_job_id=f"cron-job-{index}",
            clip_url=f"/outputs/clip-{index}.mp4",
            status="completed",
            upload_confirmed=True,
            video_url=f"https://youtu.be/video-{index}",
            dry_run=False,
            finished_at=now.isoformat(),
            updated_at=now.isoformat(),
            created_at=now.isoformat(),
        )
        for index in range(1, 36)
    }
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "99")
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "youtube_uploads", uploads)

    assert api.auto_viral_daily_upload_limit() == 35
    assert api.auto_viral_daily_upload_slots("youtube", now) == 0
    with pytest.raises(api.AutoViralDailyUploadLimitReached) as caught:
        api.require_auto_viral_daily_upload_slot("youtube", now)

    assert caught.value.retry_at == datetime(
        2026, 10, 17, 17, 1, tzinfo=timezone.utc
    )  # 18 Oct 00:01 WIB


def test_daily_upload_quota_counts_unique_clip_and_reserves_inflight(monkeypatch):
    import api
    from types import SimpleNamespace

    now = datetime(2026, 10, 17, 8, 0, tzinfo=timezone.utc)
    run = api.AutoViralRun(
        id="unique-cap",
        status="running",
        trigger="schedule",
        created_at=now.isoformat(),
        updated_at=now.isoformat(),
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[{"job_id": "same-job", "job_status": "completed"}],
    )
    common = {
        "source_job_id": "same-job",
        "clip_url": "/outputs/same.mp4",
        "dry_run": False,
        "created_at": (now - timedelta(days=1)).isoformat(),
        "updated_at": now.isoformat(),
        "finished_at": None,
        "upload_confirmed": False,
        "video_url": None,
    }
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {
            "queued-copy": SimpleNamespace(status="queued", **common),
            "running-copy": SimpleNamespace(status="running", **common),
        },
    )

    assert len(api.auto_viral_daily_platform_upload_keys("youtube", now)) == 1
    assert api.auto_viral_daily_upload_slots("youtube", now) == 6


def test_daily_youtube_content_counts_distinguish_short_and_long(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 8, 0, tzinfo=timezone.utc)
    run = api.AutoViralRun(
        id="daily-mix",
        status="running",
        trigger="schedule",
        created_at=now.isoformat(),
        updated_at=now.isoformat(),
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[
            {
                "job_id": "short-job",
                "long_job_id": "long-job",
                "job_status": "completed",
            }
        ],
    )

    def upload(job_id, clip_url):
        return SimpleNamespace(
            source_job_id=job_id,
            clip_url=clip_url,
            status="completed",
            upload_confirmed=True,
            video_url=f"https://youtu.be/{job_id}",
            dry_run=False,
            finished_at=now.isoformat(),
            updated_at=now.isoformat(),
            created_at=now.isoformat(),
        )

    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {
            "short-upload": upload("short-job", "/outputs/short.mp4"),
            "long-upload": upload("long-job", "/outputs/long.mp4"),
        },
    )

    assert api.auto_viral_daily_youtube_content_counts(now) == {
        "short": 1,
        "long": 1,
    }


def test_daily_mix_pauses_new_discovery_after_five_shorts(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 8, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 5, "long": 2},
    )

    assert api.auto_viral_daily_mix_not_before(now) == datetime(
        2026, 10, 17, 17, 1, tzinfo=timezone.utc
    )


def test_daily_mix_keeps_running_when_one_long_is_still_missing(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 8, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC", "true")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 5, "long": 1},
    )

    assert api.auto_viral_daily_mix_not_before(now) is None


def test_incomplete_daily_mix_retries_after_short_delay_not_full_cycle(monkeypatch):
    import api

    now = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)
    latest = api.AutoViralRun(
        id="missing-final-long",
        status="completed",
        trigger="schedule",
        created_at=(now - timedelta(hours=3)).isoformat(),
        updated_at=(now - timedelta(minutes=2)).isoformat(),
        finished_at=(now - timedelta(minutes=2)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "7")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "5")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES", "5")
    monkeypatch.setenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", "24")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "0")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 60 * 60)
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 5, "long": 1},
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now + timedelta(
        minutes=3
    )


def test_mixed_batch_short_only_checkpoint_does_not_require_long_job(monkeypatch):
    import api

    request = AutoViralRequest(
        video_count=2,
        create_paired_long_video=True,
        paired_long_video_count=1,
        auto_publish_paired_long_video=True,
    )
    short_job = SimpleNamespace(
        status="completed",
        clips=[SimpleNamespace(url="/outputs/short.mp4")],
    )
    monkeypatch.setattr(api, "jobs", {"short-job": short_job})

    assert api.auto_viral_upload_item_has_live_checkpoint(
        request,
        {
            "job_id": "short-job",
            "job_status": "completed",
            "status": "awaiting_upload",
        },
    ) is True
    assert api.auto_viral_upload_item_has_live_checkpoint(
        request,
        {
            "job_id": "short-job",
            "long_job_id": "missing-long-job",
            "job_status": "completed",
            "status": "awaiting_upload",
        },
    ) is False


def test_failed_partial_upload_is_due_after_restart_even_from_previous_boot(monkeypatch):
    import api

    now = datetime(2026, 10, 17, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES", "5")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 10 * 60)
    run = api.AutoViralRun(
        id="previous-boot-partial",
        status="failed",
        trigger="schedule",
        created_at=(now - timedelta(days=1)).isoformat(),
        updated_at=(now - timedelta(hours=12)).isoformat(),
        finished_at=(now - timedelta(hours=12)).isoformat(),
        request=AutoViralRequest(
            video_count=3,
            clips_per_video=1,
            auto_upload_youtube=True,
        ),
        processed=[
            {
                "job_id": "one-good-job",
                "job_status": "completed",
                "status": "awaiting_upload",
                "clip_count": 1,
            }
        ],
    )

    assert api.auto_viral_next_run_at(now, run, None) == now + timedelta(minutes=20)


def test_scheduled_campaign_uploads_one_quality_batch_when_target_was_three(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=3,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    run = api.AutoViralRun(
        id="partial-quality-campaign",
        status="queued",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    finished_job = api.ClipJob(
        id="only-quality-job", status="completed",
        created_at=api.now_iso(), updated_at=api.now_iso(),
        request=ClipJobRequest(url="https://youtube.com/watch?v=onegood", scheduled_director_effects=True),
        clips=[api.ClipFile(name="clip_01.mp4", url="/outputs/only-quality.mp4", size_bytes=1)],
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs[finished_job.id] = finished_job

    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(api, "recently_processed_job_source_urls", lambda *_args: set())
    monkeypatch.setattr(
        api,
        "discover_auto_viral_campaign_sources",
        lambda *_args, **_kwargs: [
            {
                "url": "https://youtube.com/watch?v=onegood",
                "title": "Satu sumber berkualitas",
            }
        ],
    )
    monkeypatch.setattr(api, "create_auto_viral_clip_job", lambda *_args: finished_job)
    monkeypatch.setattr(api, "run_clip_job_with_campaign_progress", lambda *_args: None)
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: ["/outputs/only-quality.mp4"],
    )
    monkeypatch.setattr(api, "wait_for_auto_viral_upload_window", lambda _run_id: None)

    def finish_upload(_run_id, _request, processed):
        processed[0]["status"] = "completed"
        processed[0]["youtube_uploads"] = [
            {
                "id": "verified-upload",
                "status": "completed",
                "upload_confirmed": True,
                "video_url": "https://youtu.be/verified",
            }
        ]
        return processed

    monkeypatch.setattr(api, "upload_auto_viral_until_success", finish_upload)
    monkeypatch.setattr(api, "send_telegram_alert", lambda _message: None)

    api.run_auto_viral_campaign(run.id)

    completed = api.auto_viral_runs[run.id]
    assert completed.status == "completed"
    assert completed.progress_current == 1
    assert completed.progress_total == 3
    assert "1 batch terverifikasi terupload" in completed.message
    assert any("tetap melanjutkan upload" in line for line in completed.logs)

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop(finished_job.id, None)


def test_scheduled_campaign_uploads_each_completed_batch_before_rendering_next(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=2,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    run = api.AutoViralRun(
        id="incremental-upload-campaign",
        status="queued",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    sources = [
        {"url": "https://youtube.com/watch?v=increment01", "title": "Sumber satu"},
        {"url": "https://youtube.com/watch?v=increment02", "title": "Sumber dua"},
    ]
    jobs = {
        source["url"]: api.ClipJob(
            id=f"job-{index}", status="completed",
            created_at=api.now_iso(), updated_at=api.now_iso(),
            request=ClipJobRequest(url=source["url"], scheduled_director_effects=True),
            clips=[api.ClipFile(name="clip_01.mp4", url=f"/outputs/job-{index}.mp4", size_bytes=1)],
        )
        for index, source in enumerate(sources, start=1)
    }
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        for job in jobs.values():
            api.jobs[job.id] = job

    events: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(api, "recently_processed_job_source_urls", lambda *_args: set())
    monkeypatch.setattr(
        api,
        "discover_auto_viral_campaign_sources",
        lambda *_args, **_kwargs: sources,
    )
    monkeypatch.setattr(
        api,
        "create_auto_viral_clip_job",
        lambda source, *_args: jobs[source["url"]],
    )
    monkeypatch.setattr(
        api,
        "run_clip_job_with_campaign_progress",
        lambda job_id, *_args: events.append(f"render:{job_id}"),
    )
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda job, *_args, **_kwargs: [job.clips[0].url],
    )
    monkeypatch.setattr(api, "wait_for_auto_viral_upload_window", lambda _run_id: None)

    def finish_upload(_run_id, _request, processed):
        pending = [
            item
            for item in processed
            if item.get("status") == "awaiting_upload"
        ]
        for item in pending:
            events.append(f"upload:{item['job_id']}")
            item["status"] = "completed"
            item["youtube_uploads"] = [
                {
                    "id": f"upload-{item['job_id']}",
                    "status": "completed",
                    "upload_confirmed": True,
                    "video_url": f"https://youtu.be/{item['job_id']}",
                }
            ]
        return processed

    monkeypatch.setattr(api, "upload_auto_viral_until_success", finish_upload)
    monkeypatch.setattr(api, "send_telegram_alert", lambda _message: None)

    api.run_auto_viral_campaign(run.id)

    assert events == [
        "render:job-1",
        "upload:job-1",
        "render:job-2",
        "upload:job-2",
    ]
    assert api.auto_viral_runs[run.id].status == "completed"

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        for job in jobs.values():
            api.jobs.pop(job.id, None)


def test_scheduled_clip_job_persists_public_source_credit_marker(monkeypatch):
    import api

    captured: list[ClipJobRequest] = []
    monkeypatch.setattr(api, "viral_source_rejection_reason", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(api, "wait_for_no_active_clipping_job", lambda: None)

    def capture_request(request: ClipJobRequest):
        captured.append(request)
        return request

    monkeypatch.setattr(api, "queue_auto_viral_clip_job", capture_request)

    result = api.create_auto_viral_clip_job(
        {"url": "https://www.youtube.com/watch?v=source12345"},
        AutoViralRequest(video_count=1, clips_per_video=1),
        True,
    )

    assert result.scheduled_director_effects is True
    assert result.scheduled_public_source_credit is True
    assert captured[0].scheduled_public_source_credit is True
    assert result.scheduled_social_card_layout is True
    assert captured[0].scheduled_social_card_layout is True
    assert result.scheduled_reaction_avatar_layout is True
    assert captured[0].scheduled_reaction_avatar_layout is True
    assert result.scheduled_subscribe_pulse is True
    assert captured[0].scheduled_subscribe_pulse is True


def test_auto_viral_once_per_boot_ignores_previous_boot_attempt(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_KEY", "kindness-once-v1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP", "true")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 10 * 60)
    latest = api.AutoViralRun(
        id="previous-boot-attempt",
        status="completed",
        trigger="schedule",
        schedule_key="kindness-once-v1",
        created_at=(now - timedelta(hours=3)).isoformat(),
        updated_at=(now - timedelta(hours=2)).isoformat(),
        finished_at=(now - timedelta(hours=2)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now + timedelta(minutes=20)


def test_auto_viral_once_per_boot_ignores_old_run_key(monkeypatch):
    import api

    now = datetime(2026, 10, 8, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_KEY", "kindness-once-v2")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP", "true")
    monkeypatch.setenv("AUTO_VIRAL_BOOT_DELAY_MINUTES", "30")
    monkeypatch.setattr(api, "system_uptime_seconds", lambda: 45 * 60)
    latest = api.AutoViralRun(
        id="old-config-attempt",
        status="failed",
        trigger="schedule",
        schedule_key="kindness-once-v1",
        created_at=(now - timedelta(minutes=10)).isoformat(),
        updated_at=(now - timedelta(minutes=5)).isoformat(),
        finished_at=(now - timedelta(minutes=5)).isoformat(),
        request=AutoViralRequest(video_count=1),
    )

    assert api.auto_viral_next_run_at(now, latest, None) == now


def test_scheduled_upload_requires_complete_rights_profile(monkeypatch):
    import api

    monkeypatch.setattr(api, "scheduled_ryuundy_theme_profile", lambda:
        ("gaming_story", dict(api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"])))

    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_TIKTOK", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC", "true")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "4")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "3")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "1")
    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_EVIDENCE", "")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CREATOR_PERSPECTIVE", "")

    blocked = api.scheduled_auto_viral_request()
    assert blocked.auto_upload_youtube is False
    assert blocked.auto_publish_paired_long_video is False

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED", "true")
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_EVIDENCE",
        "Izin komersial audio visual nomor kontrak dari pemilik sumber",
    )
    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_CREATOR_PERSPECTIVE",
        "Menurut saya konteks ini membantu penonton memahami pesan secara utuh",
    )

    request = api.scheduled_auto_viral_request()
    assert request.auto_upload_youtube is True
    assert request.auto_upload_tiktok is True
    assert request.auto_publish_paired_long_video is True
    assert request.source_rights_confirmed is True


def test_kindness_profile_accepts_nonreligious_educational_story():
    import api

    source = {
        "title": "Guru yang Mengubah Hidup Murid: Pelajaran Moral dan Empati",
        "description": (
            "Kisah nyata pendidikan karakter, tanggung jawab, dan kepedulian "
            "yang dijelaskan melalui wawancara guru dan murid."
        ),
        "tags": ["pendidikan", "karakter", "kebaikan", "kisah inspiratif"],
        "language": "id",
    }

    assert api.constructive_information_score(source) >= 24
    assert api.source_information_score(source, "kindness_social_good") >= 24
    assert api.niche_candidate_rejection_reason(source, "kindness_social_good") == ""


def test_kindness_low_value_reason_is_a_hard_content_search_rejection(monkeypatch):
    import api

    monkeypatch.setenv("VIRAL_CC_MIN_NICHE_SCORE", "1")
    monkeypatch.setenv("VIRAL_CC_MIN_INFORMATION_SCORE", "24")
    source = {
        "title": "Orang Berjalan di Kota",
        "description": "rekaman suasana biasa tanpa penjelasan atau pelajaran",
        "language": "id",
    }

    reasons = api.niche_candidate_relaxation_reasons(
        source,
        "kindness_social_good",
    )

    assert any(reason.startswith("nilai pendidikan/kebaikan") for reason in reasons)
    assert api.niche_content_relaxation_reasons(reasons) == [
        reason
        for reason in reasons
        if reason.startswith(("kecocokan tema", "nilai pendidikan/kebaikan"))
    ]


def test_completed_job_upload_failure_is_terminal_for_automatic_sweeper(monkeypatch):
    import api

    now = datetime(2026, 10, 18, 14, 0, tzinfo=timezone.utc)
    active = SimpleNamespace(
        source_job_id="job-1",
        clip_url="/outputs/clip.mp4",
        status="queued",
        upload_confirmed=False,
        dry_run=False,
        updated_at=now.isoformat(),
    )
    assert not api.completed_job_upload_retry_ready(
        [active], "job-1", "/outputs/clip.mp4", now=now
    )

    failed = SimpleNamespace(
        source_job_id="job-1",
        clip_url="/outputs/clip.mp4",
        status="failed",
        upload_confirmed=False,
        dry_run=False,
        updated_at=(now - timedelta(minutes=5)).isoformat(),
    )
    assert not api.completed_job_upload_retry_ready(
        [failed], "job-1", "/outputs/clip.mp4", now=now
    )
    assert not api.completed_job_upload_retry_ready(
        [failed],
        "job-1",
        "/outputs/clip.mp4",
        now=now + timedelta(days=30),
    )


def test_completed_job_sweeper_retries_only_verified_absent_youtube_upload(monkeypatch):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/released/clip.mp4",
        size_bytes=1024,
    )
    job = ClipJob(
        id="released-youtube-job",
        status="completed",
        request=ClipJobRequest(auto_upload_youtube=True),
        created_at="2026-10-24T01:00:00+00:00",
        updated_at="2026-10-24T01:00:00+00:00",
        clips=[clip],
    )
    released = api.YouTubeUploadJob(
        id="released-upload",
        source_job_id=job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        status="failed",
        created_at="2026-10-24T01:01:00+00:00",
        updated_at="2026-10-24T01:02:00+00:00",
        title="Interrupted upload",
        logs=[
            api.YOUTUBE_RESTART_VERIFY_MARKER,
            api.YOUTUBE_RESTART_VERIFY_ABSENT_MARKER,
        ],
        error=(
            "Video pasca-restart belum terverifikasi; "
            "video belum ditemukan sebagai baris tersimpan di halaman Content."
        ),
    )
    monkeypatch.setattr(api, "youtube_uploads", {released.id: released})

    assert api.youtube_fresh_retry_released(job.id, clip.url) is True
    assert api.pending_completed_job_upload_urls(
        job,
        [clip.url],
        platform="youtube",
    ) == [clip.url]


def test_auto_upload_request_is_requeued_after_verified_absence(monkeypatch):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/released/clip.mp4",
        size_bytes=1024,
        fyp_score=95,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="auto-retry-job",
        status="completed",
        request=ClipJobRequest(auto_upload_youtube=True),
        created_at="2026-10-24T01:00:00+00:00",
        updated_at="2026-10-24T01:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_TIKTOK", "false")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [clip.url],
    )
    monkeypatch.setattr(
        api,
        "pending_completed_job_upload_urls",
        lambda _job, urls, *, platform: urls,
    )
    monkeypatch.setattr(api, "youtube_fresh_retry_released", lambda *_args: True)
    monkeypatch.setattr(api, "youtube_default_visibility", lambda: "private")
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda _job_id, request: [
            SimpleNamespace(status="queued", visibility=request.visibility)
        ],
    )
    queued: list[str] = []
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda items: queued.append(items[0].visibility),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 1,
        "tiktok": 0,
        "repair": 0,
    }
    assert queued == ["private"]


def test_completed_job_sweeper_queues_both_public_platforms_without_ui(monkeypatch):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/clip.mp4",
        size_bytes=1024,
        fyp_score=95,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="completed-job",
        status="completed",
        request=ClipJobRequest(),
        created_at="2026-10-18T13:00:00+00:00",
        updated_at="2026-10-18T13:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_TIKTOK", "true")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [clip.url],
    )
    monkeypatch.setattr(
        api,
        "pending_completed_job_upload_urls",
        lambda _job, urls, *, platform: urls,
    )
    monkeypatch.setattr(api, "youtube_default_visibility", lambda: "public")
    monkeypatch.setattr(api, "safe_tiktok_visibility", lambda *_args: "public")
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    monkeypatch.setattr(api, "require_tiktok_ready", lambda: None)

    queued: list[tuple[str, str]] = []
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda _job_id, request: [
            SimpleNamespace(status="queued", visibility=request.visibility)
        ],
    )
    monkeypatch.setattr(
        api,
        "create_tiktok_upload_batch_records",
        lambda _job_id, request, **_kwargs: [
            SimpleNamespace(status="queued", visibility=request.visibility)
        ],
    )
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda items: queued.append(("youtube", items[0].visibility)),
    )
    monkeypatch.setattr(
        api,
        "queue_tiktok_upload_jobs",
        lambda items: queued.append(("tiktok", items[0].visibility)),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 1,
        "tiktok": 1,
        "repair": 0,
    }
    assert queued == [("youtube", "public"), ("tiktok", "public")]

    # The per-request YouTube path is queued directly by run_job(); the
    # background operator must add only TikTok and avoid a duplicate YouTube
    # upload when it is woken immediately at render completion.
    direct_youtube_job = job.model_copy(
        update={
            "request": job.request.model_copy(
                update={"auto_upload_youtube": True},
            )
        }
    )
    monkeypatch.setattr(api, "jobs", {direct_youtube_job.id: direct_youtube_job})
    queued.clear()

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 0,
        "tiktok": 1,
        "repair": 0,
    }
    assert queued == [("tiktok", "public")]


def test_completed_job_sweeper_leaves_auto_viral_jobs_to_campaign_uploader(monkeypatch):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/managed/clip.mp4",
        size_bytes=1024,
        fyp_score=95,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="managed-job",
        status="completed",
        request=ClipJobRequest(),
        created_at="2026-10-18T13:00:00+00:00",
        updated_at="2026-10-18T13:00:00+00:00",
        clips=[clip],
    )
    run = api.AutoViralRun(
        id="managed-run",
        status="running",
        trigger="schedule",
        created_at="2026-10-18T12:00:00+00:00",
        updated_at="2026-10-18T12:00:00+00:00",
        request=AutoViralRequest(auto_upload_youtube=True),
        processed=[{"job_id": job.id, "job_status": "completed"}],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("campaign job must not enter generic uploader")
        ),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 0,
        "tiktok": 0,
        "repair": 0,
    }


@pytest.mark.parametrize("terminal_status", ["cancelled", "completed", "failed"])
def test_completed_job_sweeper_recovers_children_from_terminal_campaigns(
    monkeypatch,
    terminal_status,
):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/released/clip.mp4",
        size_bytes=1024,
        fyp_score=95,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="released-job",
        status="completed",
        request=ClipJobRequest(),
        created_at="2026-10-18T13:00:00+00:00",
        updated_at="2026-10-18T13:00:00+00:00",
        clips=[clip],
    )
    run = api.AutoViralRun(
        id="terminal-run",
        status=terminal_status,
        trigger="schedule",
        created_at="2026-10-18T12:00:00+00:00",
        updated_at="2026-10-18T12:00:00+00:00",
        request=AutoViralRequest(auto_upload_youtube=True),
        # A failed checkpoint with terminal hold cannot be resumed by the
        # campaign and must be released to the generic automatic operator.
        processed=[
            {
                "job_id": job.id,
                "job_status": "completed",
                "status": "retry_exhausted" if terminal_status == "failed" else "awaiting_upload",
            }
        ],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_TIKTOK", "false")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [clip.url],
    )
    monkeypatch.setattr(
        api,
        "pending_completed_job_upload_urls",
        lambda _job, urls, *, platform: urls,
    )
    monkeypatch.setattr(api, "youtube_default_visibility", lambda: "public")
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda _job_id, request: [
            SimpleNamespace(status="queued", visibility=request.visibility)
        ],
    )
    queued: list[str] = []
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda items: queued.append(items[0].visibility),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 1,
        "tiktok": 0,
        "repair": 0,
    }
    assert queued == ["public"]


def test_completed_job_sweeper_repairs_quality_failure_instead_of_publishing(monkeypatch):
    import api

    clip = ClipFile(
        name="clip.mp4",
        url="/outputs/clip.mp4",
        size_bytes=1024,
    )
    job = ClipJob(
        id="needs-repair",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-18T13:00:00+00:00",
        updated_at="2026-10-18T13:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_TIKTOK", "true")
    monkeypatch.setenv("AUTO_REPAIR_COMPLETED_JOBS", "true")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "best_automatic_upload_clip_urls", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        api,
        "youtube_monetization_preflight_issue",
        lambda *_args: "Upload diblokir: alur Short belum lengkap.",
    )
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda *_args: [])
    monkeypatch.setattr(api, "active_tiktok_uploads_for_job", lambda *_args: [])
    repaired: list[tuple[str, str]] = []
    monkeypatch.setattr(
        api,
        "repair_job_clip_context",
        lambda job_id, request: repaired.append((job_id, request.url)),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 0,
        "tiktok": 0,
        "repair": 1,
    }
    assert repaired == [(job.id, clip.url)]

    # Deleting/failing the repair child must not make the sweeper recreate it.
    assert api.queue_completed_job_uploads_once() == {
        "youtube": 0,
        "tiktok": 0,
        "repair": 0,
    }
    assert repaired == [(job.id, clip.url)]
    assert any(
        line.startswith(api.AUTO_REPAIR_ATTEMPT_PREFIX)
        for line in api.jobs[job.id].logs
    )


def test_completed_job_sweeper_never_repairs_a_repair_result(monkeypatch):
    import api

    clip = ClipFile(name="repair.mp4", url="/outputs/repair.mp4", size_bytes=1024)
    repair_job = ClipJob(
        id="repair-result",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-23T01:00:00+00:00",
        updated_at="2026-10-23T01:00:00+00:00",
        clips=[clip],
        repair_source_job_id="original-job",
        repair_source_clip_url="/outputs/original.mp4",
    )
    monkeypatch.setenv("AUTO_REPAIR_COMPLETED_JOBS", "true")
    monkeypatch.setattr(
        api,
        "repair_job_clip_context",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("repair output must never be repaired recursively")
        ),
    )

    assert api.queue_completed_job_repair_once(repair_job) is False


def test_completed_job_sweeper_uploads_winner_and_repairs_weaker_clip_once(monkeypatch):
    import api

    weak = ClipFile(
        name="score_77.mp4",
        url="/outputs/mixed/score_77.mp4",
        size_bytes=1024,
        fyp_score=77,
    )
    winner = ClipFile(
        name="score_93.mp4",
        url="/outputs/mixed/score_93.mp4",
        size_bytes=1024,
        fyp_score=93,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="mixed-quality-job",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-30T01:00:00+00:00",
        updated_at="2026-10-30T01:00:00+00:00",
        clips=[weak, winner],
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS_TIKTOK", "false")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(api, "cleanup_terminal_repair_outcomes", lambda _job: 0)
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [winner.url],
    )
    repaired: list[str] = []
    monkeypatch.setattr(
        api,
        "queue_completed_job_repair_once",
        lambda _job: repaired.append(weak.url) or True,
    )
    monkeypatch.setattr(
        api,
        "pending_completed_job_upload_urls",
        lambda _job, urls, *, platform: urls,
    )
    monkeypatch.setattr(api, "youtube_default_visibility", lambda: "private")
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    queued_urls: list[str] = []
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda _job_id, request: [
            SimpleNamespace(status="queued", clip_url=url)
            for url in request.clip_urls
        ],
    )
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda uploads: queued_urls.extend(upload.clip_url for upload in uploads),
    )

    assert api.queue_completed_job_uploads_once() == {
        "youtube": 1,
        "tiktok": 0,
        "repair": 1,
    }
    assert queued_urls == [winner.url]
    assert repaired == [weak.url]


def test_cron_cleanup_deletes_only_clip_verified_on_every_enabled_platform(monkeypatch):
    import api

    uploaded = ClipFile(
        name="score_81.mp4",
        url="/outputs/source/score_81.mp4",
        size_bytes=1024,
        fyp_score=81,
    )
    waiting = ClipFile(
        name="score_93.mp4",
        url="/outputs/source/score_93.mp4",
        size_bytes=1024,
        fyp_score=93,
    )
    repairable = ClipFile(
        name="score_77.mp4",
        url="/outputs/source/score_77.mp4",
        size_bytes=1024,
        fyp_score=77,
    )
    job = ClipJob(
        id="cross-platform-cleanup",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-30T01:00:00+00:00",
        updated_at="2026-10-30T01:00:00+00:00",
        clips=[uploaded, waiting, repairable],
    )
    youtube_records = {
        "yt-81": SimpleNamespace(
            source_job_id=job.id,
            clip_url=uploaded.url,
            status="completed",
            upload_confirmed=True,
            video_url="https://youtu.be/score81",
            dry_run=False,
        ),
        "yt-93": SimpleNamespace(
            source_job_id=job.id,
            clip_url=waiting.url,
            status="completed",
            upload_confirmed=True,
            video_url="https://youtu.be/score93",
            dry_run=False,
        ),
    }
    tiktok_records = {
        "tt-81": SimpleNamespace(
            source_job_id=job.id,
            clip_url=uploaded.url,
            status="completed",
            upload_confirmed=True,
            profile_url="https://tiktok.com/@target/video/81",
            dry_run=False,
        )
    }
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", youtube_records)
    monkeypatch.setattr(api, "tiktok_uploads", tiktok_records)
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "cleanup_clip_files", lambda _clip: None)
    monkeypatch.setattr(api, "cleanup_output_work_dirs", lambda *_args: None)
    repair_checks: list[list[str]] = []
    monkeypatch.setattr(
        api,
        "queue_completed_job_repair_once",
        lambda remaining_job: repair_checks.append(
            [clip.url for clip in remaining_job.clips]
        )
        or False,
    )
    item = {
        "job_id": job.id,
        "youtube_uploads": [{"id": "yt-81"}, {"id": "yt-93"}],
        "tiktok_uploads": [{"id": "tt-81"}],
    }

    api.cleanup_verified_auto_viral_item(
        "missing-run-is-fine",
        AutoViralRequest(auto_upload_youtube=True, auto_upload_tiktok=True),
        item,
    )

    assert item["cleanup_removed_short"] == 1
    assert item["cleanup_remaining_short"] == 2
    assert [clip.url for clip in api.jobs[job.id].clips] == [waiting.url, repairable.url]
    assert repair_checks == [[waiting.url, repairable.url]]


@pytest.mark.parametrize("repair_uploadable", [True, False])
def test_terminal_repair_retires_original_and_discards_failed_replacement(
    monkeypatch,
    repair_uploadable,
):
    import api

    original = ClipFile(
        name="score_77.mp4",
        url="/outputs/repair-life/score_77.mp4",
        size_bytes=1024,
        fyp_score=77,
    )
    sibling = ClipFile(
        name="score_93.mp4",
        url="/outputs/repair-life/score_93.mp4",
        size_bytes=1024,
        fyp_score=93,
    )
    replacement = ClipFile(
        name="score_77_repaired.mp4",
        url="/outputs/repair-life/score_77_repaired.mp4",
        size_bytes=1024,
        fyp_score=86 if repair_uploadable else 76,
    )
    parent = ClipJob(
        id="repair-parent",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-30T01:00:00+00:00",
        updated_at="2026-10-30T01:00:00+00:00",
        clips=[original, sibling],
    )
    child = ClipJob(
        id="repair-child",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at="2026-10-30T01:01:00+00:00",
        updated_at="2026-10-30T01:01:00+00:00",
        clips=[replacement],
        repair_source_job_id=parent.id,
        repair_source_clip_url=original.url,
    )
    monkeypatch.setattr(api, "jobs", {parent.id: parent, child.id: child})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "cleanup_clip_files", lambda _clip: None)
    monkeypatch.setattr(api, "cleanup_job_files", lambda _job: None)
    monkeypatch.setattr(api, "cleanup_output_work_dirs", lambda *_args: None)
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda *_args: [])
    monkeypatch.setattr(api, "active_tiktok_uploads_for_job", lambda *_args: [])
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [replacement.url] if repair_uploadable else [],
    )

    assert api.cleanup_terminal_repair_outcomes(parent) >= 1
    assert [clip.url for clip in api.jobs[parent.id].clips] == [sibling.url]
    assert (child.id in api.jobs) is repair_uploadable


def test_scheduled_ryuundy_theme_is_randomized_and_cc_label_is_optional(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_REQUIRE_CREATIVE_COMMONS", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "1")
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("love_betrayal", api.RYUUNDY_CRON_THEME_PROFILES["love_betrayal"]),
    )

    request = api.scheduled_auto_viral_request()

    assert request.cron_theme_key == "love_betrayal"
    assert request.theme_focus in api.RYUUNDY_CRON_THEME_PROFILES["love_betrayal"]["queries"]
    assert request.queries[0] == request.theme_focus
    assert request.require_creative_commons is False
    assert request.top == 1
    assert request.cron_editorial_tone == api.RYUUNDY_CRON_THEME_PROFILES["love_betrayal"]["tone"]
    assert request.cron_short_role == api.RYUUNDY_CRON_THEME_PROFILES["love_betrayal"]["short_role"]
    assert request.cron_long_role == api.RYUUNDY_CRON_THEME_PROFILES["love_betrayal"]["long_role"]
    assert request.min_views == 1_000

    short_direction = api.auto_viral_format_perspective(request, long_form=False)
    long_direction = api.auto_viral_format_perspective(request, long_form=True)
    assert request.cron_short_role in short_direction
    assert request.cron_long_role in long_direction
    assert "saling melengkapi" in short_direction
    assert "saling melengkapi" in long_direction
    assert "keputusan editor manusia" in short_direction


def test_scheduled_podcast_theme_reuses_one_episode_for_three_distinct_clips(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "19")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PODCAST_SOURCE_COUNT", "7")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PODCAST_CLIPS_PER_VIDEO", "3")
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: (
            "podcast_conversation",
            api.RYUUNDY_CRON_THEME_PROFILES["podcast_conversation"],
        ),
    )

    request = api.scheduled_auto_viral_request()

    assert request.cron_theme_key == "podcast_conversation"
    assert request.video_count == 7
    assert request.clips_per_video == 3
    assert request.top == 3
    assert request.duration_filter == "over_20"
    assert request.min_views >= 1_000
    assert "maksimal 2 detik" in request.cron_short_role
    assert "intro/sponsor/filler" in request.cron_short_role


def test_scheduled_cron_targets_nineteen_shorts_from_seven_three_clip_sources(
    monkeypatch,
):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "19")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "3")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "19")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 0, "long": 0},
    )
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("gaming_story", api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"]),
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 7
    assert request.clips_per_video == 3
    assert request.top == 3
    assert request.paired_long_video_count == 1


def test_scheduled_cron_recalculates_sources_from_actual_remaining_short_count(
    monkeypatch,
):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_VIDEO_COUNT", "19")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO", "3")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET", "19")
    monkeypatch.setenv("AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setattr(
        api,
        "auto_viral_daily_youtube_content_counts",
        lambda *_args: {"short": 13, "long": 1},
    )
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("gaming_story", api.RYUUNDY_CRON_THEME_PROFILES["gaming_story"]),
    )

    request = api.scheduled_auto_viral_request()

    assert request.video_count == 2
    assert request.clips_per_video == 3
    assert request.paired_long_video_count == 0


def test_scheduled_source_preflight_skips_weak_metadata_before_download(monkeypatch):
    import api

    strong = {
        "title": "Roblox Indonesia Plot Twist dan Comeback",
        "score": 82,
        "momentum_score": 92,
        "language_score": 100,
        "engagement_rate": 0.02,
        "views_per_day": 18_000,
        "age_days": 2,
        "duration": 1_800,
    }
    weak = {
        "title": "Gameplay datar tanpa cerita",
        "score": 12,
        "momentum_score": 4,
        "language_score": 20,
        "engagement_rate": 0.0,
        "views_per_day": 1,
        "age_days": 90,
        "duration": 100,
    }
    request = AutoViralRequest(clips_per_video=3)
    logs = []
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SOURCE_PREFLIGHT_MIN_SCORE", "60")
    monkeypatch.setattr(
        api, "scheduled_auto_viral_discovery_active", lambda _run_id: True
    )
    monkeypatch.setattr(api, "append_auto_viral_log", lambda _run_id, text: logs.append(text))

    selected = api.preflight_scheduled_sources([weak, strong], request, "cron-run")

    assert [item["title"] for item in selected] == [strong["title"]]
    assert selected[0]["source_preflight_score"] >= 60
    assert selected[0]["source_preflight_decision"] == "scan_transcript"
    assert selected[0]["source_preflight_breakdown"]["multi_clip_opportunity"] == 100
    assert any("SKIP pra-rating" in line for line in logs)


def test_cron_podcast_theme_accepts_interview_and_rejects_gameplay():
    import api

    podcast = {
        "title": "Podcast Indonesia: Pengakuan Narasumber Setelah Gagal Usaha",
        "description": "Obrolan jujur tentang cerita hidup, kegagalan, dan comeback.",
        "default_language": "id",
    }
    gameplay = {
        "title": "Roblox Obby Mabar Indonesia",
        "description": "Gameplay lucu bersama teman.",
        "default_language": "id",
    }

    assert api.cron_trend_candidate_rejection_reason(
        podcast, theme_key="podcast_conversation"
    ) == ""
    assert "tema tidak cocok" in api.cron_trend_candidate_rejection_reason(
        gameplay, theme_key="podcast_conversation"
    )


def test_non_faith_cron_does_not_inherit_legacy_islamic_perspective():
    import api

    request = AutoViralRequest(
        cron_theme_key="podcast_conversation",
        creator_perspective=(
            "Kebaikan perlu disampaikan dengan lembut agar kita saling "
            "mengingatkan tanpa menghakimi"
        ),
        cron_editorial_tone="natural seperti editor podcast manusia",
        cron_short_role="ambil jawaban yang tuntas",
    )

    direction = api.auto_viral_format_perspective(request, long_form=False)

    assert "saling mengingatkan" not in direction
    assert "editor podcast manusia" in direction
    assert "jawaban yang tuntas" in direction


def test_non_faith_cron_never_uses_legacy_islam_playlist(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DEFAULT_PLAYLIST", "Islam")

    assert api.auto_viral_youtube_playlist(
        AutoViralRequest(cron_theme_key="podcast_conversation")
    ) == ""
    assert api.auto_viral_youtube_playlist(
        AutoViralRequest(cron_theme_key="gaming_story")
    ) == ""
    assert api.auto_viral_youtube_playlist(
        AutoViralRequest(cron_theme_key="faith_life")
    ) == "Islam"


def test_islamic_animation_lanes_have_correct_audience_and_playlist(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DEFAULT_PLAYLIST", "Islam")
    kids = AutoViralRequest(cron_theme_key="islamic_animation_kids")
    general = AutoViralRequest(cron_theme_key="islamic_animation_general")

    assert api.auto_viral_youtube_made_for_kids(kids) is True
    assert api.auto_viral_youtube_made_for_kids(general) is False
    assert api.auto_viral_youtube_playlist(kids) == "Islam"
    assert api.auto_viral_youtube_playlist(general) == "Islam"


def test_cron_islamic_animation_requires_both_visual_and_faith_signals():
    import api

    valid = {
        "title": "Animasi Kisah Nabi untuk Anak Muslim Indonesia",
        "description": "Kartun Islami tentang adab dan akhlak dengan cerita yang utuh.",
        "default_language": "id",
    }
    non_faith_cartoon = {
        "title": "Animasi Petualangan Anak Indonesia",
        "description": "Kartun lucu tentang sekolah dan permainan.",
        "default_language": "id",
    }
    non_animated_lecture = {
        "title": "Kajian Islam tentang Adab dan Akhlak",
        "description": "Ceramah ustadz untuk keluarga Muslim.",
        "default_language": "id",
    }

    assert api.cron_trend_candidate_rejection_reason(
        valid, theme_key="islamic_animation_kids"
    ) == ""
    assert "konteks Islam" in api.cron_trend_candidate_rejection_reason(
        non_faith_cartoon, theme_key="islamic_animation_kids"
    )
    assert "sumber animasi" in api.cron_trend_candidate_rejection_reason(
        non_animated_lecture, theme_key="islamic_animation_general"
    )


def test_islamic_animation_trial_runs_kids_then_general(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_ISLAMIC_ANIMATION_TRIAL", "true")
    monkeypatch.setattr(api, "auto_viral_runs", {})

    first_key, first_profile = api.scheduled_islamic_animation_trial_profile() or ("", {})
    assert first_key == "islamic_animation_kids"
    assert first_profile["new_lane_trial"] is True

    kids_run = api.AutoViralRun(
        id="kids-animation-trial",
        status="completed",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=AutoViralRequest(cron_theme_key="islamic_animation_kids"),
    )
    monkeypatch.setattr(api, "auto_viral_runs", {kids_run.id: kids_run})

    second_key, _ = api.scheduled_islamic_animation_trial_profile() or ("", {})
    assert second_key == "islamic_animation_general"


def test_scheduled_islamic_animation_uses_short_source_filter_and_safe_effects(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "false")
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: (
            "islamic_animation_kids",
            api.RYUUNDY_CRON_THEME_PROFILES["islamic_animation_kids"],
        ),
    )

    request = api.scheduled_auto_viral_request()

    assert request.cron_theme_key == "islamic_animation_kids"
    assert request.duration_filter == "any"
    assert request.min_views >= 1_000
    assert "tidak mengarang dalil" in request.cron_editorial_tone

    monkeypatch.setattr(api, "viral_source_rejection_reason", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(api, "wait_for_no_active_clipping_job", lambda: None)
    monkeypatch.setattr(api, "normalize_job_request", lambda value: value)
    monkeypatch.setattr(api, "queue_auto_viral_clip_job", lambda value: value)
    clip_request = api.create_auto_viral_clip_job(
        {
            "url": "https://www.youtube.com/watch?v=animasiIslam1",
            "title": "Animasi Kisah Nabi untuk Anak Muslim",
            "description": "Kartun Islami tentang adab.",
        },
        request,
        scheduled=True,
    )

    assert clip_request.scheduled_contextual_audio is False
    assert clip_request.scheduled_reaction_avatar_layout is False
    assert "AnimasiIslami" in clip_request.required_hashtags


def test_cron_gaming_theme_accepts_story_gameplay_and_rejects_unrelated_source():
    import api

    gaming = {
        "title": "Roblox Indonesia: mabar obby gagal lalu comeback",
        "description": "Gameplay bersama teman dengan keputusan, reaksi, dan plot twist lucu.",
        "default_language": "id",
    }
    unrelated = {
        "title": "Podcast konflik rumah tangga Indonesia",
        "description": "Cerita keluarga dan pasangan penuh pelajaran.",
        "default_language": "id",
    }

    assert api.cron_trend_candidate_rejection_reason(
        gaming, theme_key="gaming_story"
    ) == ""
    assert "tema tidak cocok" in api.cron_trend_candidate_rejection_reason(
        unrelated, theme_key="gaming_story"
    )


def test_cron_gaming_search_is_open_to_all_channels_by_default(monkeypatch):
    import api

    request = AutoViralRequest(
        cron_theme_key="gaming_story",
        cron_trend_lane=True,
        queries=["gaming indonesia"],
    )
    run = api.AutoViralRun(
        id="gaming-all-channel-source",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_MAX_API_QUERIES", "1")
    monkeypatch.setenv("VIRAL_CC_USE_TREND_CHART", "false")
    monkeypatch.delenv(
        "AUTO_VIRAL_SCHEDULE_GAMING_SOURCE_CHANNEL_IDS",
        raising=False,
    )
    observed: list[tuple[str, dict[str, object]]] = []

    def fake_api(path, params):
        observed.append((path, dict(params)))
        return {"items": []}

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    try:
        assert search_youtube_data_api_viral_sources(request, run.id) == []
    finally:
        with api.auto_viral_lock:
            api.auto_viral_runs.pop(run.id, None)

    assert observed
    assert observed[0][0] == "search"
    assert "channelId" not in observed[0][1]


def test_cron_gaming_channel_ids_remain_optional_operator_hints(monkeypatch):
    import api

    monkeypatch.setenv(
        "AUTO_VIRAL_SCHEDULE_GAMING_SOURCE_CHANNEL_IDS",
        f"{api.BANGJBLOX_CHANNEL_ID},invalid,{api.BANGJBLOX_CHANNEL_ID}",
    )

    assert api.cron_gaming_source_channel_ids() == [api.BANGJBLOX_CHANNEL_ID]


def test_cron_gaming_source_handle_resolves_to_exact_channel(monkeypatch):
    import api

    request = AutoViralRequest(
        cron_theme_key="gaming_story",
        cron_trend_lane=True,
    )
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_GAMING_SOURCE_CHANNEL_IDS", "")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_GAMING_SOURCE_HANDLES", "@sapipurba")
    monkeypatch.setattr(api, "scheduled_auto_viral_discovery_active", lambda _run_id: True)
    monkeypatch.setattr(
        api,
        "youtube_channel_id_for_handle",
        lambda handle: "UCsapipurbaExactChannel01" if handle == "sapipurba" else "",
    )

    specs = api.cron_gaming_channel_query_specs(request, "run-sapi-purba")

    assert specs == [("", "UCsapipurbaExactChannel01")]


def test_new_ryuundy_source_lanes_accept_matching_metadata_and_reject_cross_theme():
    import api

    cases = {
        "lecture_wisdom": {
            "title": "Kajian tanya jawab ustadz tentang ujian kehidupan",
            "description": "Ceramah Indonesia dengan jawaban jamaah yang utuh.",
            "default_language": "id",
        },
        "famous_game_reaction": {
            "title": "Reaction game horror Indonesia: gagal lalu comeback lucu",
            "description": "Streamer mabar dengan reaksi dan payoff yang jelas.",
            "default_language": "id",
        },
        "quirky_animation": {
            "title": "Kartun absurd Indonesia dengan plot twist nyeleneh",
            "description": "Animasi cerita lucu yang punya penutup.",
            "default_language": "id",
        },
        "reaction_clip_story": {
            "title": "Reaction clip lucu Indonesia dengan momen spontan",
            "description": "Cerita singkat, reaksi natural, dan punchline tuntas.",
            "default_language": "id",
        },
    }

    for theme_key, metadata in cases.items():
        assert api.cron_trend_candidate_rejection_reason(
            metadata, theme_key=theme_key
        ) == ""

    assert "tema tidak cocok" in api.cron_trend_candidate_rejection_reason(
        cases["quirky_animation"], theme_key="lecture_wisdom"
    )


def test_new_ryuundy_source_lanes_are_part_of_theme_rotation():
    import api

    expected = {
        "lecture_wisdom",
        "famous_game_reaction",
        "quirky_animation",
        "reaction_clip_story",
    }

    assert expected.issubset(api.RYUUNDY_CRON_THEME_PROFILES)
    assert expected.issubset(api.RYUUNDY_CRON_THEME_SIGNALS)
    assert "lecture_wisdom" in api.CRON_ISLAMIC_THEME_KEYS


def test_cron_worker_features_are_isolated_from_manual_jobs(monkeypatch):
    import api

    monkeypatch.delenv("SHORTS_SCHEDULED_HUMAN_EDITOR_ENABLED", raising=False)
    monkeypatch.delenv("SHORTS_SCHEDULED_CONTEXTUAL_AUDIO_ENABLED", raising=False)
    # Even a stale process-level scheduler switch must be stripped from a
    # manual child process and rebuilt only for the cron-owned request.
    monkeypatch.setenv("SHORTS_SCHEDULED_SOCIAL_CARD_ENABLED", "true")
    monkeypatch.setenv("SHORTS_SCHEDULED_SOCIAL_CARD_PERCENT", "99")
    monkeypatch.setenv("SHORTS_SCHEDULED_REACTION_AVATAR_ENABLED", "true")
    monkeypatch.setenv("SHORTS_SCHEDULED_REACTION_AVATAR_PERCENT", "99")
    monkeypatch.setenv("SHORTS_SCHEDULED_SUBSCRIBE_PULSE_ENABLED", "true")
    monkeypatch.delenv("SHORTS_BACKGROUND_MUSIC_ENABLED", raising=False)
    monkeypatch.delenv("SHORTS_ALLOW_THIRD_PARTY_MUSIC", raising=False)

    manual_environment = api.clipper_worker_environment(ClipJobRequest())
    cron_environment = api.clipper_worker_environment(
        ClipJobRequest(
            scheduled_human_editor=True,
            scheduled_contextual_audio=True,
            scheduled_social_card_layout=True,
            scheduled_reaction_avatar_layout=True,
            scheduled_subscribe_pulse=True,
        )
    )

    assert "SHORTS_SCHEDULED_HUMAN_EDITOR_ENABLED" not in manual_environment
    assert "SHORTS_SCHEDULED_CONTEXTUAL_AUDIO_ENABLED" not in manual_environment
    assert "SHORTS_SCHEDULED_SOCIAL_CARD_ENABLED" not in manual_environment
    assert "SHORTS_SCHEDULED_REACTION_AVATAR_ENABLED" not in manual_environment
    assert "SHORTS_SCHEDULED_SUBSCRIBE_PULSE_ENABLED" not in manual_environment
    assert "SHORTS_BACKGROUND_MUSIC_ENABLED" not in manual_environment
    assert cron_environment["SHORTS_SCHEDULED_HUMAN_EDITOR_ENABLED"] == "true"
    assert cron_environment["SHORTS_SCHEDULED_CONTEXTUAL_AUDIO_ENABLED"] == "true"
    assert cron_environment["SHORTS_BACKGROUND_MUSIC_ENABLED"] == "true"
    assert cron_environment["SHORTS_ALLOW_THIRD_PARTY_MUSIC"] == "true"
    assert cron_environment["SHORTS_SCHEDULED_SOCIAL_CARD_ENABLED"] == "true"
    assert cron_environment["SHORTS_SCHEDULED_SOCIAL_CARD_PERCENT"] == "30"
    assert cron_environment["SHORTS_SCHEDULED_REACTION_AVATAR_ENABLED"] == "true"
    assert cron_environment["SHORTS_SCHEDULED_REACTION_AVATAR_PERCENT"] == "15"
    assert cron_environment["SHORTS_SCHEDULED_SUBSCRIBE_PULSE_ENABLED"] == "true"


def test_liveliness_accents_are_opt_in_cron_only(monkeypatch):
    import api

    monkeypatch.delenv("SHORTS_SCHEDULED_LIVELINESS_ACCENTS_ENABLED", raising=False)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULED_LIVELINESS_ACCENTS_ENABLED", "true")
    assert "SHORTS_SCHEDULED_LIVELINESS_ACCENTS_ENABLED" not in api.clipper_worker_environment(ClipJobRequest())
    cron_environment = api.clipper_worker_environment(ClipJobRequest(scheduled_director_effects=True))
    assert cron_environment["SHORTS_SCHEDULED_LIVELINESS_ACCENTS_ENABLED"] == "true"

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULED_LIVELINESS_ACCENTS_ENABLED", "false")
    cron_environment = api.clipper_worker_environment(ClipJobRequest(scheduled_director_effects=True))
    assert "SHORTS_SCHEDULED_LIVELINESS_ACCENTS_ENABLED" not in cron_environment


def test_source_view_floor_is_strict_for_every_cron_theme_but_not_manual(monkeypatch):
    import api

    request = AutoViralRequest(min_views=0)
    scheduled = api.AutoViralRun(
        id="cron-source-floor",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    manual = scheduled.model_copy(
        update={"id": "manual-source-floor", "trigger": "manual"}
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {scheduled.id: scheduled, manual.id: manual},
    )

    assert "di bawah minimum cron 1,000" in api.scheduled_source_view_rejection_reason(
        scheduled.id,
        request,
        {"view_count": 999},
    )
    assert api.scheduled_source_view_rejection_reason(
        scheduled.id,
        request,
        {"view_count": 1_000},
    ) == ""
    assert api.scheduled_source_view_rejection_reason(
        manual.id,
        request,
        {"view_count": 0},
    ) == ""


def test_news_hot_source_floor_requires_more_than_k_three_thousand_views(monkeypatch):
    import api

    request = api.AutoViralRequest(min_views=0, cron_theme_key=api.NEWS_HOT_THEME)
    scheduled = api.AutoViralRun(
        id="news-source-floor",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {scheduled.id: scheduled},
    )

    assert "di bawah minimum cron 3,000" in api.scheduled_source_view_rejection_reason(
        scheduled.id,
        request,
        {"view_count": 2_999},
    )
    assert api.scheduled_source_view_rejection_reason(
        scheduled.id,
        request,
        {"view_count": 3_000},
    ) == ""


def test_scheduled_pinned_cron_source_must_clear_view_floor(monkeypatch):
    import api

    request = api.AutoViralRequest(
        source_urls=["https://www.youtube.com/watch?v=cGxP13qK0mA"],
        cron_theme_key="minecraft_story",
        min_views=0,
    )
    scheduled = api.AutoViralRun(
        id="cron-pinned-source-floor",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    monkeypatch.setattr(api, "auto_viral_runs", {scheduled.id: scheduled})
    monkeypatch.setattr(api, "append_auto_viral_log", lambda *args, **kwargs: None)
    metadata = {
        "title": "Sumber Tanpa Momentum Publik",
        "duration": 1800,
        "definition": "hd",
        "height": 1080,
        "upload_date": datetime.now(timezone.utc).strftime("%Y%m%d"),
        "view_count": 42,
        "availability": "public",
    }
    monkeypatch.setattr(api, "fetch_youtube_metadata", lambda url: dict(metadata))
    monkeypatch.setattr(
        api, "viral_source_discovery_rejection_reason", lambda info, require_creative_commons=True: None,
    )
    monkeypatch.setattr(
        api, "viral_search_hard_filter_rejection_reason", lambda info, request: "",
    )
    monkeypatch.setattr(
        api, "viral_search_filter_rejection_reason", lambda info, request: "",
    )
    monkeypatch.setattr(
        api, "niche_candidate_relaxation_reasons", lambda info, niche: [],
    )
    monkeypatch.setattr(
        api, "compact_source_payload", lambda info, niche: dict(info),
    )

    with pytest.raises(RuntimeError, match="gate sumber cron"):
        api.resolve_selected_auto_viral_sources(request, scheduled.id)


def test_cron_humor_includes_conversational_comedy_podcasts():
    import api

    queries = " ".join(api.CRON_HUMOR_SEARCH_QUERIES).casefold()
    assert "deny sumargo" in queries and "prasteguh" in queries
    assert "deny sumargo" in api.CRON_HUMOR_SIGNALS
    assert "prasteguh" in api.CRON_HUMOR_SIGNALS
    assert "podcast" in api.CRON_HUMOR_DIALOGUE_SIGNALS
    assert "podcast Deny Sumargo obrolan candaan spontan" in api.CRON_HUMOR_SEARCH_QUERIES
    assert "podcast Prasteguh kelakar obrolan sehari hari" in api.CRON_HUMOR_SEARCH_QUERIES


def test_scheduled_humor_rotates_only_on_configured_cron_run(monkeypatch):
    import api

    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("humor_interlude", api.RYUUNDY_CRON_THEME_PROFILES["humor_interlude"]),
    )
    prior_runs = {
        f"prior-{index}": api.AutoViralRun(
            id=f"prior-{index}",
            status="completed",
            trigger="schedule",
            created_at=api.now_iso(),
            updated_at=api.now_iso(),
            request=AutoViralRequest(),
        )
        for index in range(3)
    }
    monkeypatch.setattr(api, "auto_viral_runs", prior_runs)

    request = api.scheduled_auto_viral_request()

    assert request.cron_humor_lane is True
    assert request.theme_focus in api.CRON_HUMOR_SEARCH_QUERIES
    assert request.queries[0] == request.theme_focus
    assert request.theme_focus not in api.default_viral_video_search_queries()

    prior_runs["first-humor"] = api.AutoViralRun(
        id="first-humor",
        status="completed",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("life_comeback", api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]),
    )
    following_request = api.scheduled_auto_viral_request()
    assert following_request.cron_humor_lane is False


def test_scheduled_humor_gate_rejects_manual_and_unsafe_candidates(monkeypatch):
    import api

    request = AutoViralRequest(
        theme_focus="komedi indonesia salah dengar permainan kata",
        cron_humor_lane=True,
    )
    scheduled_run = api.AutoViralRun(
        id="cron-humor",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    manual_run = scheduled_run.model_copy(
        update={"id": "manual-humor", "trigger": "manual"}
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {scheduled_run.id: scheduled_run, manual_run.id: manual_run},
    )
    reference_style = {
        "title": "Dicari Sule, Pak RT Malah Dengar Bule?! 🤣",
        "description": "Sketsa komedi Indonesia dengan permainan kata.",
        "default_language": "id",
    }
    unsafe = {
        **reference_style,
        "title": "Prank mempermalukan orang sampai berantem 😂",
    }

    assert api.cron_humor_discovery_active(scheduled_run.id, request) is True
    assert api.cron_humor_discovery_active(manual_run.id, request) is False
    assert api.cron_humor_candidate_rejection_reason(reference_style) == ""
    assert "tidak aman" in api.cron_humor_candidate_rejection_reason(unsafe)


def test_cron_humor_accepts_safe_roblox_commentary_but_rejects_bullying():
    import api

    safe = {
        "title": "Roblox Indonesia: komentator lucu saat mabar obby",
        "description": "Gameplay cerita dengan reaksi kocak, kerja sama, dan komentar teman.",
        "default_language": "id",
    }
    unsafe = {
        **safe,
        "title": "Roblox prank bully teman sampai dipermalukan",
    }

    assert api.cron_humor_candidate_rejection_reason(safe) == ""
    assert "tidak aman" in api.cron_humor_candidate_rejection_reason(unsafe)

    hashtags = api.source_theme_hashtags(safe)
    assert "RobloxIndonesia" in hashtags
    assert "Islam" not in hashtags


def test_trend_expansion_is_owned_only_by_cron_schedule(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_TREND_EXPANSION_ENABLED", "true")
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(
        api,
        "scheduled_ryuundy_theme_profile",
        lambda: ("life_comeback", api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]),
    )
    request = api.scheduled_auto_viral_request()
    scheduled_run = api.AutoViralRun(
        id="cron-trend",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    manual_run = scheduled_run.model_copy(
        update={"id": "manual-trend", "trigger": "manual"}
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {scheduled_run.id: scheduled_run, manual_run.id: manual_run},
    )

    assert request.cron_trend_lane is True
    assert request.queries[0] in api.RYUUNDY_CRON_THEME_PROFILES["life_comeback"]["queries"]
    assert api.cron_trend_discovery_active(scheduled_run.id, request) is True
    assert api.cron_trend_discovery_active(manual_run.id, request) is False
    assert api.CRON_TREND_SEARCH_QUERIES[0] not in api.default_viral_video_search_queries()
    assert api.scheduled_auto_viral_trend_queries()[0] == api.CRON_TREND_SEARCH_QUERIES[1]


def test_cron_prefers_recent_gaming_winner_without_ending_exploration(monkeypatch):
    import api
    from datetime import datetime, timedelta, timezone

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PERFORMANCE_WINNER_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PERFORMANCE_WINNER_SHARE_PERCENT", "75")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_SAMPLES", "3")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_MEDIAN_VIEWS", "1000")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_LIFT", "1.5")

    def upload(upload_id: str, title: str, views: int):
        published = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        return api.YouTubeUploadJob(
            id=upload_id,
            source_job_id=f"job-{upload_id}",
            clip_url=f"/outputs/{upload_id}/{title.casefold().replace(' ', '-')}.mp4",
            clip_name=f"clip_{upload_id}.mp4",
            status="completed",
            created_at=published,
            finished_at=published,
            updated_at=api.now_iso(),
            title=title,
            visibility="public", target_channel="ryuundyofficial",
            video_url=f"https://www.youtube.com/watch?v={upload_id:0<11}",
            upload_confirmed=True,
            performance_snapshots=[
                api.YouTubePerformanceSnapshot(
                    captured_at=api.now_iso(),
                    source="youtube_public",
                    views=views,
                )
            ],
        )

    uploads = [
        upload("game1", "Kak Yuta Bebasin Mio di Roblox", 5000),
        upload("game2", "Godzilla Muncul Saat Mabar Roblox", 1900),
        upload("game3", "Mio dan Baby Celine Jadi Admin", 1600),
        upload("story1", "Kisah Kehidupan di Kantor", 180),
        upload("story2", "Malam yang Terasa Berbeda", 20),
        upload("story3", "Percakapan di Tempat Kerja", 30),
    ]
    monkeypatch.setattr(api, "youtube_uploads", {item.id: item for item in uploads})
    monkeypatch.setattr(api, "auto_viral_runs", {})

    key, profile = api.scheduled_performance_winner_profile() or ("", {})

    assert key == "gaming_story"
    assert profile["performance_winner"] is True
    evidence = profile["performance_evidence"]
    assert evidence["samples"] == 3
    assert evidence["median_views"] == 1900
    assert evidence["lift_ratio"] > 10


def test_cron_trend_rejects_a_different_ryuundy_theme_for_the_day():
    import api

    off_theme = {
        "title": "Podcast horor misteri kisah nyata Indonesia",
        "description": "Cerita seram terbaru dalam Bahasa Indonesia.",
        "default_language": "id",
    }
    on_theme = {
        "title": "Dikhianati pasangan lalu bangkit dari sakit hati",
        "description": "Kisah cinta nyata dalam Bahasa Indonesia.",
        "default_language": "id",
    }

    assert "tema tidak cocok" in api.cron_trend_candidate_rejection_reason(
        off_theme, theme_key="love_betrayal"
    )
    assert api.cron_trend_candidate_rejection_reason(
        on_theme, theme_key="love_betrayal"
    ) == ""


def test_cron_trend_reads_cross_category_youtube_chart(monkeypatch):
    import api

    monkeypatch.setenv("VIRAL_CC_USE_TREND_CHART", "true")
    monkeypatch.setenv("VIRAL_CC_TREND_VIDEO_CATEGORY_ID", "25")
    monkeypatch.delenv("AUTO_VIRAL_SCHEDULE_TREND_VIDEO_CATEGORY_ID", raising=False)
    monkeypatch.setattr(api, "google_trends_rss_signals", lambda _run_id: ([], set()))
    observed_params: dict = {}

    def fake_api(path, params):
        assert path == "videos"
        observed_params.update(params)
        return {
            "items": [
                {
                    "snippet": {
                        "title": "Sinopsis Drama Korea dan Pelajaran Hidup Terbaru",
                        "description": "Pembahasan cerita dalam Bahasa Indonesia.",
                        "defaultAudioLanguage": "id",
                    }
                }
            ]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    seeds, tokens = api.youtube_trend_signals(
        AutoViralRequest(niche="kindness_social_good"),
        "missing-run",
        cron_trend=True,
    )

    assert "videoCategoryId" not in observed_params
    assert seeds == ["Sinopsis Drama Korea dan Pelajaran Hidup Terbaru"]
    assert "drama" in tokens


def test_cron_google_trends_rss_adds_live_safe_indonesia_signals(monkeypatch):
    import api

    rss = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss><channel>
      <item><title>Sumpah Pemuda 2026</title></item>
      <item><title>Timnas Indonesia vs Jepang</title></item>
      <item><title>Gore darah nyata 18+</title></item>
    </channel></rss>"""

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return rss

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_CACHE_TTL_SECONDS", "0")
    monkeypatch.setattr(api.urllib.request, "urlopen", lambda request, timeout: FakeResponse())

    titles, tokens = api.google_trends_rss_signals("rss-run")

    assert titles == ["Sumpah Pemuda 2026", "Timnas Indonesia vs Jepang"]
    assert {"sumpah", "pemuda", "timnas", "jepang"}.issubset(tokens)


def test_cron_parses_real_youtube_studio_search_terms():
    import api

    body = """
    Istilah penelusuran YouTube
    Penayangan · Sejak dipublikasikan
    Proporsi dari total traffic Anda:
    3,0%
    dunia budi roblox
    7,5%
    kak yuta
    2,7%
    barcelona vs real madrid 2-5
    1,7%
    Lihat lainnya
    """

    records = api.parse_youtube_studio_search_terms(body, video_views=5000)

    assert [record["term"] for record in records] == [
        "dunia budi roblox",
        "kak yuta",
        "barcelona vs real madrid 2-5",
    ]
    assert records[0]["source"] == "youtube_studio"
    assert records[0]["score"] > records[1]["score"]


def test_cron_parses_studio_people_searching_card_and_ignores_ui():
    import api

    body = """
    Ringkasan
    Konten
    Audiens
    Tren
    Yang dicari orang-orang
    indonesian horror podcast
    penampakan hantu terjelas dan seram
    ngaji cerdas
    drama kisah nyata
    film komedi indonesia
    Kesenjangan konten untuk Shorts
    video lain yang tidak boleh ikut
    """

    assert api.parse_youtube_studio_trend_terms(body) == [
        "indonesian horror podcast",
        "penampakan hantu terjelas dan seram",
        "ngaji cerdas",
        "drama kisah nyata",
        "film komedi indonesia",
    ]


def test_owner_studio_trend_snapshot_is_temporary_and_theme_guarded(monkeypatch):
    import api

    current = datetime.fromisoformat("2026-10-30T12:00:00+07:00")
    expired = datetime.fromisoformat("2027-01-01T12:00:00+07:00")

    assert api.youtube_studio_bootstrap_trend_records(now=current)
    assert api.youtube_studio_bootstrap_trend_records(now=expired) == []
    assert (
        api.ryuundy_studio_trend_query(
            "indonesian horror movie based on true story",
            "mystery_story",
        )
        == "kisah horor indonesia terinspirasi kisah nyata pembahasan"
    )
    assert api.ryuundy_studio_trend_query("ngaji cerdas", "faith_life") == "ngaji cerdas"
    assert api.ryuundy_studio_trend_query("ngaji cerdas", "gaming_story") == ""
    assert api.ryuundy_studio_trend_query("kesaksian kristen", "faith_life") == ""


def test_studio_trends_are_query_only_low_weight_references(monkeypatch):
    import api

    monkeypatch.setattr(
        api,
        "youtube_studio_live_trend_records",
        lambda: [
            {"term": "cerita hantu", "source": "youtube_studio_trends"},
            {"term": "film komedi indonesia", "source": "youtube_studio_trends"},
        ],
    )

    queries = api.youtube_studio_trend_reference_signals(
        "missing-run",
        "mystery_story",
    )

    assert queries == ["cerita hantu indonesia pembahasan"]


def test_cron_channel_search_terms_match_theme_and_share_query_budget(monkeypatch):
    import api

    monkeypatch.setattr(
        api,
        "youtube_channel_search_term_records",
        lambda _run_id: [
            {"term": "barcelona vs real madrid 2-5", "score": 20},
            {"term": "kak yuta roblox", "score": 18},
            {"term": "timnas indonesia", "score": 10},
            {"term": "baby shark", "score": 4},
        ],
    )
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SEARCH_TERMS_QUERY_LIMIT", "3")

    queries, tokens = api.youtube_channel_search_term_signals(
        "cron-demand",
        "football_story",
    )
    distributed = api.interleave_query_lanes(
        queries,
        ["Timnas Indonesia vs Jepang pembahasan indonesia"],
        ["cerita pertandingan sepak bola terbaru komentar indonesia"],
        limit=4,
    )

    assert queries[0] == "barcelona vs real madrid 2-5"
    assert {"barcelona", "madrid", "timnas"}.issubset(tokens)
    assert "roblox" not in tokens
    assert api.cron_theme_signal_score("mukjizat nabi muhammad", "faith_life") > 0
    assert distributed == [
        "barcelona vs real madrid 2-5",
        "Timnas Indonesia vs Jepang pembahasan indonesia",
        "cerita pertandingan sepak bola terbaru komentar indonesia",
        "timnas indonesia",
    ]


def test_cron_cached_search_demand_can_choose_next_theme(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_CHANNEL_SEARCH_TERMS_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_SEARCH_TERM_THEME_SHARE_PERCENT", "80")
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(
        api,
        "load_youtube_search_term_cache",
        lambda **_kwargs: [
            {"term": "dunia budi roblox", "score": 40, "views": 12},
            {"term": "kak yuta", "score": 25, "views": 8},
            {"term": "barcelona real madrid", "score": 5, "views": 2},
        ],
    )

    key, profile = api.scheduled_search_term_winner_profile() or ("", {})

    assert key == "gaming_story"
    assert profile["search_term_winner"] is True
    assert "dunia budi roblox" in profile["search_term_evidence"]["matched_terms"]


def test_cron_football_theme_accepts_relevant_commentary():
    import api

    source = {
        "title": "Barcelona vs Real Madrid, gol comeback bikin komentator kaget",
        "description": "Analisis pertandingan sepak bola dalam Bahasa Indonesia.",
        "default_language": "id",
    }

    assert api.cron_trend_candidate_rejection_reason(
        source,
        theme_key="football_story",
    ) == ""


def test_cron_google_trends_survives_youtube_chart_failure(monkeypatch):
    import api

    monkeypatch.setenv("VIRAL_CC_USE_TREND_CHART", "true")
    monkeypatch.setattr(
        api,
        "google_trends_rss_signals",
        lambda _run_id: (["Sumpah Pemuda 2026"], {"sumpah", "pemuda"}),
    )
    monkeypatch.setattr(
        api,
        "youtube_data_api_get",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("quota habis")),
    )

    seeds, tokens = api.youtube_trend_signals(
        AutoViralRequest(niche="kindness_social_good"),
        "fallback-run",
        cron_trend=True,
    )

    assert seeds == ["Sumpah Pemuda 2026"]
    assert {"sumpah", "pemuda"}.issubset(tokens)


def test_cron_prioritizes_live_chart_queries_before_static_fallback():
    import api

    queries = api.add_trend_seeds_to_queries(
        ["podcast horor indonesia kisah nyata terbaru"],
        [
            "Aruna Wirjoulkito Terbaru Official Video",
            "Sinopsis Drama Korea Penuh Pelajaran Hidup",
        ],
        prefer_live=True,
    )

    assert queries[:2] == [
        "Aruna Wirjoulkito pembahasan indonesia",
        "Sinopsis Drama Korea Penuh Pelajaran Hidup pembahasan indonesia",
    ]
    assert queries[-1] == "podcast horor indonesia kisah nyata terbaru"


def test_cron_trend_gate_keeps_safe_indonesian_topics(monkeypatch):
    import api

    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_TREND_MIN_SCORE", "18")
    safe = {
        "title": "Podcast Horor Indonesia: Kisah Nyata Penuh Misteri",
        "description": "Cerita seram berbahasa Indonesia untuk pembahasan budaya.",
        "default_language": "id",
    }
    unsafe = {
        **safe,
        "title": "Podcast Horor 18+ dengan Gore dan Darah Nyata",
    }

    assert api.cron_trend_candidate_rejection_reason(safe) == ""
    assert "tidak aman" in api.cron_trend_candidate_rejection_reason(unsafe)


def test_non_cc_source_still_passes_only_when_cc_filter_is_disabled():
    import api

    source = {
        "license": "YouTube Standard License",
        "availability": "public",
        "title": "Saling mengingatkan dalam kebaikan",
        "uploader": "Pemilik Konten",
    }

    assert "Creative Commons" in str(api.viral_source_discovery_rejection_reason(source))
    assert api.viral_source_discovery_rejection_reason(
        source,
        require_creative_commons=False,
    ) is None


def test_youtube_api_omits_license_filter_for_non_cc_schedule(monkeypatch):
    import api

    calls: list[tuple[str, dict]] = []
    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "test-key")
    monkeypatch.setattr(api, "youtube_trend_signals", lambda *_args: ([], set()))
    monkeypatch.setattr(
        api,
        "youtube_data_api_get",
        lambda resource, params: calls.append((resource, dict(params))) or {"items": []},
    )
    request = AutoViralRequest(
        niche="kindness_social_good",
        theme_focus="saling mengingatkan dalam kebaikan dengan lembut",
        require_creative_commons=False,
    )

    assert api.search_youtube_data_api_viral_sources(request, "test-run") == []
    assert calls[0][0] == "search"
    assert "videoLicense" not in calls[0][1]


def test_waiting_upload_run_is_resumable_after_backend_restart(tmp_path, monkeypatch):
    import api

    path = tmp_path / "auto-runs.json"
    run = api.AutoViralRun(
        id="resume-me",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clipping_finished_at=api.now_iso(),
        upload_not_before=api.now_iso(),
        progress_stage="waiting_upload",
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[
            {
                "job_id": "job-1",
                "job_status": "completed",
                "status": "awaiting_upload",
            }
        ],
    )
    path.write_text(json.dumps([run.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "AUTO_VIRAL_RUNS_PATH", path)

    loaded = api.load_auto_viral_runs()[run.id]

    assert loaded.status == "queued"
    assert loaded.progress_stage == "resume_pending_upload"
    assert loaded.finished_at is None


def test_youtube_platform_limit_wait_survives_backend_restart(tmp_path, monkeypatch):
    import api

    path = tmp_path / "auto-runs.json"
    retry_at = (datetime.now(timezone.utc) + timedelta(hours=23)).isoformat()
    run = api.AutoViralRun(
        id="resume-platform-limit",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        upload_not_before=retry_at,
        progress_stage="youtube_platform_daily_limit",
        request=AutoViralRequest(video_count=1, auto_upload_youtube=True),
        processed=[
            {
                "job_id": "job-platform-limit",
                "job_status": "completed",
                "status": "awaiting_upload",
            }
        ],
    )
    path.write_text(json.dumps([run.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "AUTO_VIRAL_RUNS_PATH", path)

    loaded = api.load_auto_viral_runs()[run.id]

    assert loaded.status == "queued"
    assert loaded.progress_stage == "resume_pending_upload"
    assert loaded.upload_not_before == retry_at


def test_deferred_upload_persists_queue_and_completion_checkpoints(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(video_count=1, clips_per_video=1, auto_upload_youtube=True)
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    run = api.AutoViralRun(
        id="deferred-upload",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    fake_job = SimpleNamespace(status="completed")
    fake_upload = SimpleNamespace(
        id="upload-1",
        status="queued",
        title="Judul",
        video_url=None,
        error=None,
    )
    finished_upload = SimpleNamespace(
        id="upload-1",
        status="completed",
        title="Judul",
        video_url="https://youtu.be/result",
        upload_confirmed=True,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-1"] = fake_job
    queued: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: [fake_upload],
    )
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda uploads: queued.extend(upload.id for upload in uploads),
    )
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [finished_upload])
    monkeypatch.setattr(
        api,
        "delete_all_job_clips",
        lambda _job_id: SimpleNamespace(removed_clips=1),
    )

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [
            {
                "job_id": "job-1",
                "job_status": "completed",
                "status": "awaiting_upload",
                "uploads": [],
            }
        ],
    )

    assert queued == ["upload-1"]
    assert processed[0]["status"] == "completed"
    assert processed[0]["uploads"][0]["video_url"] == "https://youtu.be/result"
    assert api.auto_viral_runs[run.id].progress_stage == "social_upload"
    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-1", None)


def test_failed_auto_viral_target_is_held_without_automatic_retry(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    run = api.AutoViralRun(
        id="failed-upload-is-terminal",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    failed_upload = SimpleNamespace(
        id="youtube-failed-once",
        status="failed",
        title="Target gagal",
        video_url=None,
        upload_confirmed=False,
        dry_run=False,
        logs=[],
        error="YouTube Studio tidak dapat dibuka",
    )
    processed = [
        {
            "job_id": "job-failed-once",
            "job_status": "completed",
            "status": "awaiting_upload",
        }
    ]
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-failed-once"] = SimpleNamespace(status="completed")

    created = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda *_args: 1)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: created.append(failed_upload.id) or [failed_upload],
    )
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda _uploads: None)
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [failed_upload])
    monkeypatch.setattr(
        api,
        "discard_failed_scheduled_auto_viral_item",
        lambda *_args, **_kwargs: pytest.fail(
            "cron must preserve local files after an unverified upload"
        ),
    )

    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)
    assert result[0]["status"] == "upload_failed"
    assert "tidak akan dicoba ulang" in result[0]["error"]
    assert "file yang masih tersedia dipertahankan" in result[0]["cleanup"]
    assert created == [failed_upload.id]

    # A later scheduler/sweeper pass must leave the terminal target untouched.
    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)
    assert result[0]["status"] == "upload_failed"
    assert created == [failed_upload.id]

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-failed-once", None)


def test_partial_cron_upload_cleans_only_verified_clip_and_keeps_failed_sibling(
    monkeypatch,
):
    import api
    from types import SimpleNamespace

    uploaded = ClipFile(
        name="winner.mp4",
        url="/outputs/partial/winner.mp4",
        size_bytes=1024,
        fyp_score=92,
        growth_quality_gate_passed=True,
    )
    failed = ClipFile(
        name="failed.mp4",
        url="/outputs/partial/failed.mp4",
        size_bytes=1024,
        fyp_score=88,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="partial-cron-job",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[uploaded, failed],
    )
    request = AutoViralRequest(
        video_count=1,
        clips_per_video=2,
        auto_upload_youtube=True,
    )
    run = api.AutoViralRun(
        id="partial-upload-run",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    verified_upload = SimpleNamespace(
        id="youtube-verified-sibling",
        source_job_id=job.id,
        clip_url=uploaded.url,
        status="completed",
        title="Winner",
        video_url="https://youtu.be/winner",
        upload_confirmed=True,
        dry_run=False,
        logs=[],
        error=None,
    )
    failed_upload = SimpleNamespace(
        id="youtube-failed-sibling",
        source_job_id=job.id,
        clip_url=failed.url,
        status="failed",
        title="Failed sibling",
        video_url=None,
        upload_confirmed=False,
        dry_run=False,
        logs=[],
        error="browser upload interrupted",
    )
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {
            verified_upload.id: verified_upload,
            failed_upload.id: failed_upload,
        },
    )
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "cleanup_clip_files", lambda _clip: None)
    monkeypatch.setattr(api, "cleanup_output_work_dirs", lambda *_args: None)
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda *_args: 2)
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [uploaded.url, failed.url],
    )
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: [verified_upload, failed_upload],
    )
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda _uploads: None)
    monkeypatch.setattr(
        api,
        "wait_for_uploads",
        lambda _ids: [verified_upload, failed_upload],
    )
    monkeypatch.setattr(
        api,
        "discard_failed_scheduled_auto_viral_item",
        lambda *_args, **_kwargs: pytest.fail(
            "one failed sibling must not discard the source batch"
        ),
    )
    repair_requests: list[set[str]] = []
    monkeypatch.setattr(
        api,
        "queue_failed_upload_clip_repairs_once",
        lambda _job, urls: repair_requests.append(set(urls)) or ["repair-once"],
    )

    result = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [
            {
                "job_id": job.id,
                "job_status": "completed",
                "status": "awaiting_upload",
            }
        ],
    )

    assert result[0]["status"] == "completed"
    assert result[0]["partial_upload"] is True
    assert result[0]["cleanup_removed_short"] == 1
    assert result[0]["cleanup_remaining_short"] == 1
    assert result[0]["repair_job_ids"] == ["repair-once"]
    assert result[0]["repair_pending_count"] == 1
    assert repair_requests == [{failed.url}]
    assert [clip.url for clip in api.jobs[job.id].clips] == [failed.url]
    assert "tetap disimpan" in result[0]["cleanup"]


def test_repaired_clip_failed_upload_is_discarded_after_single_chance(monkeypatch):
    import api
    from types import SimpleNamespace

    repaired_clip = ClipFile(
        name="repair-final.mp4",
        url="/outputs/repair-final/clip.mp4",
        size_bytes=1024,
        fyp_score=91,
        growth_quality_gate_passed=True,
    )
    repair_job = ClipJob(
        id="repair-final-job",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[repaired_clip],
        repair_source_job_id="original-job",
        repair_source_clip_url="/outputs/original/failed.mp4",
    )
    failed_upload = SimpleNamespace(
        id="repair-upload-failed",
        source_job_id=repair_job.id,
        clip_url=repaired_clip.url,
        status="failed",
        upload_confirmed=False,
        video_url=None,
        dry_run=False,
    )
    monkeypatch.setenv("AUTO_UPLOAD_COMPLETED_JOBS", "true")
    monkeypatch.setattr(api, "jobs", {repair_job.id: repair_job})
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(api, "youtube_uploads", {failed_upload.id: failed_upload})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    discarded: list[tuple[str, str]] = []
    monkeypatch.setattr(
        api,
        "discard_failed_targeted_repair_job",
        lambda job_id, reason: discarded.append((job_id, reason)) or True,
    )

    counts = api.queue_completed_job_uploads_once()

    assert counts == {"youtube": 0, "tiktok": 0, "repair": 0}
    assert discarded == [
        (repair_job.id, "hasil repair satu-kali tetap gagal upload di YouTube")
    ]


def test_cross_platform_partial_success_does_not_create_duplicate_repair(monkeypatch):
    import api
    from types import SimpleNamespace

    clip = ClipFile(
        name="same-clip.mp4",
        url="/outputs/cross-platform/same-clip.mp4",
        size_bytes=1024,
        fyp_score=90,
    )
    job = ClipJob(
        id="cross-platform-partial",
        status="completed",
        request=ClipJobRequest(clip_mode="short"),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[clip],
    )
    youtube_upload = SimpleNamespace(
        source_job_id=job.id,
        clip_url=clip.url,
        status="completed",
        upload_confirmed=True,
        video_url="https://youtu.be/already-live",
        dry_run=False,
    )
    tiktok_upload = SimpleNamespace(
        source_job_id=job.id,
        clip_url=clip.url,
        status="failed",
        upload_confirmed=False,
        profile_url=None,
        dry_run=False,
    )
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {"yt-live": youtube_upload})
    monkeypatch.setattr(api, "tiktok_uploads", {"tt-failed": tiktok_upload})
    repairs: list[set[str]] = []
    monkeypatch.setattr(
        api,
        "queue_failed_upload_clip_repairs_once",
        lambda _job, urls: repairs.append(set(urls)) or ["must-not-happen"],
    )
    item = {
        "job_id": job.id,
        "youtube_uploads": [{"id": "yt-live"}],
        "tiktok_uploads": [{"id": "tt-failed"}],
    }

    api.cleanup_partially_verified_auto_viral_item(
        "missing-run-is-fine",
        AutoViralRequest(auto_upload_youtube=True, auto_upload_tiktok=True),
        item,
    )

    assert repairs == []
    assert item["repair_pending_count"] == 0
    assert [value.url for value in api.jobs[job.id].clips] == [clip.url]


def test_failed_cron_upload_discards_local_batch_but_manual_keeps_it(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(video_count=1, auto_upload_youtube=True)
    scheduled = api.AutoViralRun(
        id="discard-failed-cron",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    manual = scheduled.model_copy(
        update={"id": "keep-failed-manual", "trigger": "manual"}
    )
    failed_youtube = SimpleNamespace(
        id="failed-youtube-record",
        status="failed",
        upload_confirmed=False,
        video_url=None,
        dry_run=False,
    )
    verified_tiktok = SimpleNamespace(
        id="verified-tiktok-record",
        status="completed",
        upload_confirmed=True,
        profile_url="https://www.tiktok.com/@channel",
        dry_run=False,
    )
    failed_manual = SimpleNamespace(
        id="failed-manual-record",
        status="failed",
        upload_confirmed=False,
        video_url=None,
        dry_run=False,
    )
    monkeypatch.setattr(
        api,
        "auto_viral_runs",
        {scheduled.id: scheduled, manual.id: manual},
    )
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {
            failed_youtube.id: failed_youtube,
            failed_manual.id: failed_manual,
        },
    )
    monkeypatch.setattr(
        api,
        "tiktok_uploads",
        {verified_tiktok.id: verified_tiktok},
    )
    monkeypatch.setattr(api, "save_youtube_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    removed_jobs: list[str] = []
    monkeypatch.setattr(
        api,
        "delete_all_job_clips",
        lambda job_id: removed_jobs.append(job_id)
        or SimpleNamespace(removed_job=True, removed_clips=1),
    )

    scheduled_item = {
        "job_id": "cron-short-job",
        "long_job_id": "cron-long-job",
        "youtube_uploads": [{"id": failed_youtube.id}],
        "tiktok_uploads": [{"id": verified_tiktok.id}],
    }
    summary = api.discard_failed_scheduled_auto_viral_item(
        scheduled.id,
        scheduled_item,
    )

    assert summary is not None
    assert failed_youtube.id not in api.youtube_uploads
    assert verified_tiktok.id in api.tiktok_uploads
    assert removed_jobs == ["cron-short-job", "cron-long-job"]
    assert scheduled_item["cleanup_completed"] is True

    manual_item = {
        "job_id": "manual-job",
        "youtube_uploads": [{"id": failed_manual.id}],
    }
    assert api.discard_failed_scheduled_auto_viral_item(
        manual.id,
        manual_item,
    ) is None
    assert failed_manual.id in api.youtube_uploads
    assert "manual-job" not in removed_jobs


def test_paired_long_queues_short_platforms_before_long_render(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
        auto_upload_tiktok=True,
        create_paired_long_video=True,
        auto_publish_paired_long_video=True,
    )
    run = api.AutoViralRun(
        id="early-short-upload-run",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    item = {
        "job_id": "early-short-job",
        "job_status": "completed",
        "long_job_id": "slow-long-job",
        "long_job_status": "queued",
        "status": "running",
    }
    processed = [item]
    youtube_job = SimpleNamespace(
        id="early-youtube",
        status="queued",
        title="Short siap",
        video_url=None,
        upload_confirmed=False,
        dry_run=False,
        error=None,
    )
    tiktok_job = SimpleNamespace(
        id="early-tiktok",
        status="queued",
        clip_name="short.mp4",
        profile_url=None,
        upload_confirmed=False,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda *_args: 1)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: [youtube_job],
    )
    monkeypatch.setattr(
        api,
        "create_tiktok_upload_batch_records",
        lambda *_args, **_kwargs: [tiktok_job],
    )
    queued: list[str] = []
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda jobs: queued.extend(job.id for job in jobs),
    )
    monkeypatch.setattr(
        api,
        "queue_tiktok_upload_jobs",
        lambda jobs: queued.extend(job.id for job in jobs),
    )

    api.queue_auto_viral_short_uploads_while_long_renders(
        run.id,
        request,
        processed,
        item,
    )

    assert queued == ["early-youtube", "early-tiktok"]
    assert item["youtube_uploads"][0]["id"] == "early-youtube"
    assert item["tiktok_uploads"][0]["id"] == "early-tiktok"
    assert item["status"] == "running"
    assert api.auto_viral_runs[run.id].processed[0]["long_job_id"] == "slow-long-job"
    assert any("tanpa menunggu platform lain" in line for line in api.auto_viral_runs[run.id].logs)

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)


def test_ineligible_paired_long_does_not_block_short_upload(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
        create_paired_long_video=True,
        auto_publish_paired_long_video=True,
    )
    run = api.AutoViralRun(
        id="short-survives-long-hold",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    queued_upload = SimpleNamespace(
        id="short-upload",
        status="queued",
        title="Short aman",
        video_url=None,
        visibility="private",
        upload_confirmed=False,
        dry_run=False,
        error=None,
    )
    finished_upload = SimpleNamespace(
        id="short-upload",
        status="completed",
        title="Short aman",
        video_url="https://youtu.be/short-result",
        visibility="private",
        upload_confirmed=True,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["short-job"] = SimpleNamespace(status="completed")
        api.jobs["long-job"] = SimpleNamespace(status="completed")

    created: list[str] = []
    queued: list[str] = []
    deleted: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda *_args: 1)

    def create_upload(job_id, _request):
        created.append(job_id)
        return [queued_upload]

    monkeypatch.setattr(api, "create_youtube_upload_batch_records", create_upload)
    monkeypatch.setattr(
        api,
        "queue_youtube_upload_jobs",
        lambda uploads: queued.extend(upload.id for upload in uploads),
    )
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [finished_upload])
    monkeypatch.setattr(
        api,
        "cleanup_uploaded_auto_viral_job",
        lambda job_id, _clip_urls=None: deleted.append(job_id) or 1,
    )

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [
            {
                "job_id": "short-job",
                "job_status": "completed",
                "long_job_id": "long-job",
                "long_job_status": "completed",
                "error": "Long Story pasangan tidak lolos audit AI, hak, transformasi, atau QC untuk auto-public",
                "status": "failed",
            }
        ],
    )

    assert created == ["short-job"]
    assert queued == ["short-upload"]
    assert deleted == ["short-job"]
    assert processed[0]["status"] == "completed"
    assert processed[0]["error"].startswith("Long Story pasangan tidak lolos")
    assert "paired_long_youtube_uploads" not in processed[0]

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("short-job", None)
        api.jobs.pop("long-job", None)


def test_cancel_auto_viral_campaign_stops_owned_clip_jobs(monkeypatch):
    import api

    request = AutoViralRequest(video_count=1)
    run = api.AutoViralRun(
        id="cancel-campaign",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
        processed=[{"job_id": "short-job", "long_job_id": "long-job"}],
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    stopped: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "cancel_process",
        lambda job_id: stopped.append(job_id) or True,
    )

    result = api.cancel_auto_viral_campaign(run.id)

    assert result["cancelled"] is True
    assert stopped == ["long-job", "short-job"]
    assert api.auto_viral_runs[run.id].status == "cancelled"
    assert api.auto_viral_runs[run.id].progress_stage == "cancelled"

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    api.cancelled_auto_viral_run_ids.discard(run.id)


def test_deferred_upload_holds_unconfirmed_platform_result_without_retry(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=3,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    run = api.AutoViralRun(
        id="unverified-single-upload",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    queued_upload = SimpleNamespace(
        id="upload-unverified",
        status="queued",
        title="Judul",
        video_url=None,
        error=None,
    )
    unverified_upload = SimpleNamespace(
        id="upload-unverified",
        status="completed",
        title="Judul",
        video_url="https://youtu.be/unverified",
        upload_confirmed=False,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-unverified"] = SimpleNamespace(status="completed")
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: [queued_upload],
    )
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda _uploads: None)
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [unverified_upload])

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [
            {
                "job_id": "job-unverified",
                "job_status": "completed",
                "status": "awaiting_upload",
            }
        ],
    )

    assert processed[0]["status"] == "upload_failed"
    assert "belum terverifikasi di Studio" in processed[0]["error"]

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-unverified", None)


def test_deferred_upload_auto_publishes_verified_paired_long(monkeypatch):
    import api

    source_url = "https://www.youtube.com/watch?v=abcDEF12345"
    short_clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/short.mp4",
        size_bytes=123,
    )
    long_clip = ClipFile(
        name="resume_cerita_5menit.mp4",
        url="/outputs/long.mp4",
        size_bytes=456,
    )
    short_job = ClipJob(
        id="paired-short-job",
        status="completed",
        request=ClipJobRequest(url=source_url),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[short_clip],
    )
    long_job = ClipJob(
        id="paired-long-job",
        status="completed",
        request=ClipJobRequest(url=source_url, clip_mode="highlight_5m"),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[long_clip],
    )
    request = AutoViralRequest(
        video_count=1,
        create_paired_long_video=True,
        auto_publish_paired_long_video=True,
    )
    run = api.AutoViralRun(
        id="paired-long-public-run",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    queued_upload = SimpleNamespace(
        id="long-upload",
        status="queued",
        title="Kisah Bermakna",
        video_url=None,
        visibility="public",
        upload_confirmed=False,
        dry_run=False,
        error=None,
    )
    finished_upload = SimpleNamespace(
        id="long-upload",
        status="completed",
        title="Kisah Bermakna",
        video_url="https://youtu.be/published-long",
        visibility="public",
        upload_confirmed=True,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs[short_job.id] = short_job
        api.jobs[long_job.id] = long_job
    created: list[tuple[str, str]] = []
    deleted: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda job, *_args, **_kwargs: [job.clips[0].url],
    )
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda *_args: 1)

    def create_upload(job_id, upload_request):
        created.append((job_id, upload_request.visibility))
        return [queued_upload]

    monkeypatch.setattr(api, "create_youtube_upload_batch_records", create_upload)
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda _uploads: None)
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [finished_upload])
    monkeypatch.setattr(
        api,
        "cleanup_uploaded_auto_viral_job",
        lambda job_id, _clip_urls=None: deleted.append(job_id) or 1,
    )

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [
            {
                "job_id": short_job.id,
                "job_status": "completed",
                "long_job_id": long_job.id,
                "long_job_status": "completed",
                "status": "awaiting_upload",
                "short_long_pairs": [
                    {
                        "short_url": short_clip.url,
                        "long_url": long_clip.url,
                    }
                ],
            }
        ],
    )

    assert created == [(long_job.id, "public")]
    assert processed[0]["published_long_url"] == "https://youtu.be/published-long"
    assert processed[0]["short_long_pairs"][0]["long_public_url"] == (
        "https://youtu.be/published-long"
    )
    assert processed[0]["paired_long_youtube_uploads"][0]["visibility"] == "public"
    assert deleted == [short_job.id, long_job.id]

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop(short_job.id, None)
        api.jobs.pop(long_job.id, None)


def test_deferred_upload_holds_legacy_clip_that_now_requires_manual_review(monkeypatch):
    import api

    clip = ClipFile(
        name="legacy-review.mp4",
        url="/outputs/legacy-review.mp4",
        size_bytes=123,
        fyp_score=96,
        growth_quality_gate_passed=True,
    )
    job = ClipJob(
        id="legacy-review-job",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", confirm_source_rights=True),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        clips=[clip],
    )
    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
        auto_upload_tiktok=True,
    )
    run = api.AutoViralRun(
        id="legacy-review-run",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    processed = [
        {
            "job_id": job.id,
            "job_status": "completed",
            "status": "awaiting_upload",
            "cleanup": "menunggu upload headless terjadwal",
        }
    ]
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs[job.id] = job
    created = []
    deleted = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "best_automatic_upload_clip_urls", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        api,
        "youtube_monetization_preflight_issue",
        lambda *_args: "review klaim agama wajib diselesaikan manusia",
    )
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: created.append("youtube") or [],
    )
    monkeypatch.setattr(
        api,
        "create_tiktok_upload_batch_records",
        lambda *_args, **_kwargs: created.append("tiktok") or [],
    )
    monkeypatch.setattr(
        api,
        "delete_all_job_clips",
        lambda job_id: deleted.append(job_id),
    )

    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)

    assert result[0]["status"] == "manual_review_required"
    assert "review klaim agama" in result[0]["error"]
    assert "file dipertahankan" in result[0]["cleanup"]
    assert created == []
    assert deleted == []

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop(job.id, None)


def test_deferred_upload_queues_youtube_and_tiktok_before_cleanup(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
        auto_upload_tiktok=True,
    )
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    run = api.AutoViralRun(
        id="deferred-cross-platform",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    youtube_queued = SimpleNamespace(
        id="youtube-1", status="queued", title="YouTube", video_url=None,
        upload_confirmed=False, dry_run=False, error=None,
    )
    youtube_done = SimpleNamespace(
        id="youtube-1",
        status="completed",
        clip_url="/outputs/job-cross/short.mp4",
        title="YouTube",
        video_url="https://youtu.be/result",
        upload_confirmed=True,
        dry_run=False,
        error=None,
    )
    tiktok_queued = SimpleNamespace(
        id="tiktok-1", status="queued", clip_name="TikTok", profile_url=None,
        upload_confirmed=False, dry_run=False, error=None,
    )
    tiktok_done = SimpleNamespace(
        id="tiktok-1",
        status="completed",
        clip_url="/outputs/job-cross/short.mp4",
        clip_name="TikTok",
        profile_url="https://tiktok.com/@target",
        upload_confirmed=True,
        dry_run=False,
        error=None,
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-cross"] = SimpleNamespace(status="completed")
    queued: list[str] = []
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "create_youtube_upload_batch_records", lambda *_args, **_kwargs: [youtube_queued])
    monkeypatch.setattr(api, "create_tiktok_upload_batch_records", lambda *_args, **_kwargs: [tiktok_queued])
    def queue_youtube(rows):
        queued.extend(row.id for row in rows)
        api.youtube_uploads[youtube_done.id] = youtube_done
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", queue_youtube)
    monkeypatch.setattr(api, "queue_tiktok_upload_jobs", lambda jobs: queued.extend(job.id for job in jobs))
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: pytest.fail("Crowd-out of the TikTok worker"))
    def wait_tiktok(_ids):
        api.tiktok_uploads[tiktok_done.id] = tiktok_done
        return [tiktok_done]
    monkeypatch.setattr(api, "wait_for_tiktok_uploads", wait_tiktok)
    monkeypatch.setattr(
        api,
        "cleanup_uploaded_auto_viral_job",
        lambda _job_id, _clip_urls=None: 1,
    )

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [{"job_id": "job-cross", "job_status": "completed", "status": "awaiting_upload"}],
    )

    assert queued == ["tiktok-1", "youtube-1"]
    assert processed[0]["youtube_uploads"][0]["status"] == "completed"
    assert processed[0]["tiktok_uploads"][0]["status"] == "completed"
    assert processed[0]["cleanup"] == "1 clip dihapus setelah upload terverifikasi"
    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-cross", None)


def test_cron_holds_claimed_youtube_clip_without_deleting_local_file(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    monkeypatch.setenv("AUTO_VIRAL_DAILY_UPLOAD_LIMIT", "20")
    run = api.AutoViralRun(
        id="claimed-cron-upload",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    queued = SimpleNamespace(
        id="youtube-claim",
        status="queued",
        title="Claimed",
        video_url=None,
        upload_confirmed=False,
        dry_run=False,
        error=None,
        logs=[],
    )
    claimed = SimpleNamespace(
        id="youtube-claim",
        status="failed",
        title="Claimed",
        video_url="https://youtu.be/claimed",
        upload_confirmed=False,
        dry_run=False,
        error="Content ID",
        logs=["CLAIMED_UPLOAD_ABORTED: zero_active_claim_policy"],
    )
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-claimed"] = SimpleNamespace(status="completed")
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: [queued],
    )
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda _jobs: None)
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: [claimed])
    monkeypatch.setattr(
        api,
        "cleanup_verified_auto_viral_item",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("claimed clip must not enter verified cleanup")
        ),
    )
    monkeypatch.setattr(
        api,
        "discard_failed_scheduled_auto_viral_item",
        lambda *_args, **_kwargs: pytest.fail(
            "an unverified Content ID result must not delete the local source batch"
        ),
    )

    processed = api.upload_auto_viral_processed_jobs(
        run.id,
        request,
        [{"job_id": "job-claimed", "job_status": "completed", "status": "awaiting_upload"}],
    )

    assert processed[0]["status"] == "copyright_claimed"
    assert "file yang masih tersedia dipertahankan" in processed[0]["cleanup"]
    assert processed[0]["status"] in api.AUTO_VIRAL_UPLOAD_HOLD_STATUSES
    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-claimed", None)


def test_verified_cron_upload_retries_cleanup_without_reupload(monkeypatch):
    import api

    request = AutoViralRequest(
        video_count=1,
        clips_per_video=1,
        auto_upload_youtube=True,
    )
    run = api.AutoViralRun(
        id="cleanup-retry",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    processed = [
        {
            "job_id": "job-cleanup-retry",
            "job_status": "completed",
            "status": "cleanup_pending",
            "youtube_uploads": [
                {
                    "id": "youtube-finished",
                    "status": "completed",
                    "video_url": "https://youtu.be/verified",
                    "upload_confirmed": True,
                }
            ],
        }
    ]
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        api.jobs["job-cleanup-retry"] = SimpleNamespace(status="completed")

    attempts = 0

    def flaky_cleanup(job_id, _clip_urls=None):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("disk sedang sibuk")
        with api.jobs_lock:
            api.jobs.pop(job_id, None)
        return 1

    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "persisted_upload_group_is_verified", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(api, "cleanup_uploaded_auto_viral_job", flaky_cleanup)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_batch_records",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("upload terverifikasi tidak boleh dibuat ulang")
        ),
    )

    with pytest.raises(RuntimeError, match="disk sedang sibuk"):
        api.upload_auto_viral_processed_jobs(run.id, request, processed)
    assert processed[0]["status"] == "cleanup_pending"

    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)

    assert attempts == 2
    assert result[0]["status"] == "completed"
    assert result[0]["cleanup_completed"] is True
    assert "setelah upload terverifikasi" in result[0]["cleanup"]
    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        api.jobs.pop("job-cleanup-retry", None)


def test_deferred_upload_queues_every_clipper_result_without_manual_click(monkeypatch):
    import api
    from types import SimpleNamespace

    request = AutoViralRequest(
        video_count=3,
        clips_per_video=1,
        auto_upload_youtube=True,
        auto_upload_tiktok=True,
    )
    run = api.AutoViralRun(
        id="automatic-every-result",
        status="running",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=request,
    )
    processed = [
        {
            "job_id": f"clipper-job-{index}",
            "job_status": "completed",
            "status": "awaiting_upload",
            "clip_count": 1,
        }
        for index in range(1, 4)
    ]
    with api.auto_viral_lock:
        api.auto_viral_runs[run.id] = run
    with api.jobs_lock:
        for item in processed:
            api.jobs[item["job_id"]] = SimpleNamespace(status="completed")

    queued: list[str] = []
    deleted: list[str] = []
    youtube_records: dict[str, SimpleNamespace] = {}
    tiktok_records: dict[str, SimpleNamespace] = {}

    def make_youtube(job_id, _request):
        upload = SimpleNamespace(
            id=f"youtube-{job_id}",
            status="queued",
            clip_url=f"/outputs/{job_id}/short.mp4",
            title=f"YouTube {job_id}",
            video_url=None,
            upload_confirmed=False,
            dry_run=False,
            error=None,
        )
        youtube_records[upload.id] = upload
        return [upload]

    def make_tiktok(job_id, _request, **_kwargs):
        upload = SimpleNamespace(
            id=f"tiktok-{job_id}",
            status="queued",
            clip_url=f"/outputs/{job_id}/short.mp4",
            clip_name=f"TikTok {job_id}",
            profile_url=None,
            upload_confirmed=False,
            dry_run=False,
            error=None,
        )
        tiktok_records[upload.id] = upload
        return [upload]

    def finish_youtube(upload_ids):
        finished = []
        for upload_id in upload_ids:
            upload = youtube_records[upload_id]
            upload.status = "completed"
            upload.video_url = f"https://youtu.be/{upload_id}"
            upload.upload_confirmed = True
            finished.append(upload)
        return finished

    def finish_tiktok(upload_ids):
        finished = []
        for upload_id in upload_ids:
            upload = tiktok_records[upload_id]
            upload.status = "completed"
            upload.profile_url = "https://www.tiktok.com/@target"
            upload.upload_confirmed = True
            api.tiktok_uploads[upload_id] = upload
            finished.append(upload)
        return finished

    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", lambda _platform: 7)
    monkeypatch.setattr(api, "create_youtube_upload_batch_records", make_youtube)
    monkeypatch.setattr(api, "create_tiktok_upload_batch_records", make_tiktok)
    def queue_youtube(rows):
        ids = [row.id for row in rows]
        queued.extend(ids)
        api.youtube_uploads.update({row.id: row for row in finish_youtube(ids)})
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", queue_youtube)
    monkeypatch.setattr(
        api,
        "queue_tiktok_upload_jobs",
        lambda jobs: queued.extend(job.id for job in jobs),
    )
    monkeypatch.setattr(api, "wait_for_uploads", lambda _ids: pytest.fail("Cron must not wait for YouTube"))
    monkeypatch.setattr(api, "wait_for_tiktok_uploads", finish_tiktok)
    monkeypatch.setattr(
        api,
        "cleanup_uploaded_auto_viral_job",
        lambda job_id, _clip_urls=None: deleted.append(job_id) or 1,
    )

    result = api.upload_auto_viral_processed_jobs(run.id, request, processed)

    assert queued == [
        "tiktok-clipper-job-1",
        "youtube-clipper-job-1",
        "tiktok-clipper-job-2",
        "youtube-clipper-job-2",
        "tiktok-clipper-job-3",
        "youtube-clipper-job-3",
    ]
    assert deleted == ["clipper-job-1", "clipper-job-2", "clipper-job-3"]
    assert all(item["status"] == "completed" for item in result)
    assert all(len(item["youtube_uploads"]) == 1 for item in result)
    assert all(len(item["tiktok_uploads"]) == 1 for item in result)

    with api.auto_viral_lock:
        api.auto_viral_runs.pop(run.id, None)
    with api.jobs_lock:
        for item in processed:
            api.jobs.pop(item["job_id"], None)


def test_quota_exceeded_uses_small_cc_verified_fallback(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setenv("VIRAL_CC_QUOTA_FALLBACK_ENABLED", "true")
    monkeypatch.setenv("VIRAL_CC_QUOTA_FALLBACK_METADATA_CHECKS", "8")
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(
        api,
        "search_youtube_data_api_viral_sources",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("HTTP 429 quotaExceeded rate_limit")
        ),
    )
    observed: dict[str, object] = {}

    def fallback(request, *_args, **kwargs):
        observed["query_count"] = len(request.queries)
        observed["metadata_checks"] = kwargs["max_metadata_checks"]
        return []

    monkeypatch.setattr(api, "search_auto_viral_sources", fallback)

    selected = search_viral_video_sources(
        ViralVideoSearchRequest(niche="islamic_current_viral", video_count=3)
    )

    assert selected == []
    assert observed == {"query_count": 2, "metadata_checks": 8}


def test_api_search_adapts_soft_filters_but_keeps_cc_language_and_niche(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setenv("VIRAL_CC_ADAPTIVE_FILTERS", "true")

    search_params = {}

    def fake_api(path, params):
        if path == "search":
            search_params.update(params)
            return {"items": [{"id": {"videoId": "adaptive123"}}]}
        return {
            "items": [
                {
                    "id": "adaptive123",
                    "snippet": {
                        "title": "Kajian Islam Viral Indonesia Terbaru",
                        "description": "Nasihat untuk umat Indonesia yang sedang ramai.",
                        "publishedAt": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(),
                        "defaultAudioLanguage": "id",
                        "liveBroadcastContent": "none",
                    },
                    "statistics": {"viewCount": "5000", "likeCount": "250"},
                    "contentDetails": {"duration": "PT30M", "definition": "hd"},
                    "status": {"license": "creativeCommon"},
                }
            ]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    request = AutoViralRequest(
        niche="islamic_current_viral",
        video_count=3,
        duration_filter="over_20",
        definition_filter="hd",
        min_views=1000,
    )

    selected = search_youtube_data_api_viral_sources(request, "missing-run", stop_after=3)

    assert len(selected) == 1
    assert selected[0]["rights_verified"] is False
    assert selected[0]["license_metadata_verified"] is True
    assert selected[0]["source_preflight"] == "passed"
    assert selected[0]["filter_match"] == "adaptive"
    assert len(selected[0]["relaxed_filters"]) == 1
    assert search_params["videoLicense"] == "creativeCommon"
    assert search_params["videoDuration"] == "long"
    assert search_params["videoDefinition"] == "high"
    assert "publishedAfter" not in search_params


def test_api_search_never_relaxes_explicit_hd_requirement(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_ADAPTIVE_FILTERS", "true")

    def fake_api(path, _params):
        if path == "search":
            return {"items": [{"id": {"videoId": "sd-only"}}]}
        return {
            "items": [
                {
                    "id": "sd-only",
                    "snippet": {
                        "title": "Kajian Islam Indonesia",
                        "description": "Nasihat dan hikmah untuk umat Indonesia.",
                        "publishedAt": datetime.now(timezone.utc).isoformat(),
                        "defaultAudioLanguage": "id",
                        "liveBroadcastContent": "none",
                    },
                    "statistics": {"viewCount": "5000", "likeCount": "100"},
                    "contentDetails": {"duration": "PT30M", "definition": "sd"},
                    "status": {"license": "creativeCommon"},
                }
            ]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    request = AutoViralRequest(definition_filter="hd")

    assert search_youtube_data_api_viral_sources(request, "missing-run", stop_after=3) == []


def test_adaptive_search_relaxes_week_filter_only_to_bounded_freshness(monkeypatch):
    from api import viral_search_filter_relaxation_reasons, viral_search_hard_filter_rejection_reason

    monkeypatch.setenv("VIRAL_CC_ADAPTIVE_FILTERS", "true")
    monkeypatch.setenv("VIRAL_CC_FALLBACK_MAX_AGE_DAYS", "90")
    request = AutoViralRequest(
        upload_date_filter="this_week",
        max_age_days=7,
        duration_filter="over_20",
        definition_filter="hd",
    )
    recent_enough = {
        "upload_date": (datetime.now(timezone.utc) - timedelta(days=60)).strftime("%Y%m%d"),
        "duration": 1800,
        "definition": "hd",
    }
    far_too_old = {
        "upload_date": (datetime.now(timezone.utc) - timedelta(days=500)).strftime("%Y%m%d"),
        "duration": 1800,
        "definition": "hd",
    }

    assert viral_search_hard_filter_rejection_reason(recent_enough, request) == ""
    assert viral_search_filter_relaxation_reasons(recent_enough, request) == [
        "tanggal unggah di luar 7 hari terakhir"
    ]
    assert "melewati batas adaptif 180 hari" in viral_search_hard_filter_rejection_reason(
        far_too_old, request
    )


def test_diverse_source_selection_rotates_niche_and_channel_before_filling():
    from api import diverse_viral_source_payloads

    sources = [
        {
            "url": "https://www.youtube.com/watch?v=practical-one",
            "title": "Cara Mengatasi Hutang Menurut Islam",
            "channel_id": "channel-a",
            "niche": "islamic_practical_life",
            "score": 95,
        },
        {
            "url": "https://www.youtube.com/watch?v=practical-two",
            "title": "Solusi Hutang dan Rezeki Menurut Islam",
            "channel_id": "channel-a",
            "niche": "islamic_practical_life",
            "score": 94,
        },
        {
            "url": "https://www.youtube.com/watch?v=history-one",
            "title": "Pelajaran dari Sejarah Andalusia",
            "channel_id": "channel-b",
            "niche": "islamic_history",
            "score": 88,
        },
        {
            "url": "https://www.youtube.com/watch?v=family-one",
            "title": "Komunikasi Orang Tua dan Anak",
            "channel_id": "channel-c",
            "niche": "muslim_family_lifestyle",
            "score": 84,
        },
    ]

    selected = diverse_viral_source_payloads(sources, 3, diversify_niches=True)

    assert [item["url"] for item in selected] == [
        "https://www.youtube.com/watch?v=practical-one",
        "https://www.youtube.com/watch?v=history-one",
        "https://www.youtube.com/watch?v=family-one",
    ]


def test_diverse_source_selection_never_duplicates_url_and_relaxes_when_pool_is_small():
    from api import diverse_viral_source_payloads

    sources = [
        {
            "url": "https://youtu.be/abcDEF12345",
            "title": "Nasihat Sabar Bagian Pertama",
            "uploader": "Kanal Tunggal",
            "niche": "islamic_practical_life",
        },
        {
            "url": "https://www.youtube.com/watch?v=abcDEF12345",
            "title": "Nasihat Sabar Duplikat",
            "uploader": "Kanal Tunggal",
            "niche": "islamic_practical_life",
        },
        {
            "url": "https://www.youtube.com/watch?v=xyzUVW67890",
            "title": "Nasihat Syukur Bagian Kedua",
            "uploader": "Kanal Tunggal",
            "niche": "islamic_practical_life",
        },
    ]

    selected = diverse_viral_source_payloads(sources, 3, diversify_niches=True)

    assert [item["url"] for item in selected] == [
        "https://youtu.be/abcDEF12345",
        "https://www.youtube.com/watch?v=xyzUVW67890",
    ]


def test_empty_fast_api_result_enters_bounded_metadata_fallback(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "true")
    monkeypatch.setattr(api, "processed_job_source_urls", lambda: set())
    monkeypatch.setattr(api, "search_youtube_data_api_viral_sources", lambda *_args, **_kwargs: [])
    observed = {}

    def fallback(_request, *_args, **kwargs):
        observed["max_metadata_checks"] = kwargs["max_metadata_checks"]
        return [{"url": "https://youtube.com/watch?v=fallback123", "score": 81.0}]

    monkeypatch.setattr(api, "search_auto_viral_sources", fallback)

    selected = search_viral_video_sources(ViralVideoSearchRequest(video_count=3))

    assert [item["url"] for item in selected] == [
        "https://youtube.com/watch?v=fallback123"
    ]
    assert observed["max_metadata_checks"] <= 24


def test_api_search_skips_rights_risk_and_continues_to_safe_replacement(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("VIRAL_CC_ADAPTIVE_FILTERS", "true")
    published_at = datetime.now(timezone.utc).isoformat()

    def video_item(video_id, title, channel_title):
        return {
            "id": video_id,
            "snippet": {
                "title": title,
                "channelTitle": channel_title,
                "description": "Kajian Islam Indonesia viral terbaru untuk umat dan kehidupan.",
                "publishedAt": published_at,
                "defaultAudioLanguage": "id",
                "liveBroadcastContent": "none",
            },
            "statistics": {"viewCount": "5000", "likeCount": "250"},
            "contentDetails": {"duration": "PT30M", "definition": "hd"},
            "status": {"license": "creativeCommon", "privacyStatus": "public"},
        }

    def fake_api(path, _params):
        if path == "search":
            return {
                "items": [
                    {"id": {"videoId": "risky-source"}},
                    {"id": {"videoId": "safe-source"}},
                ]
            }
        return {
            "items": [
                video_item(
                    "risky-source",
                    "Full Episode Kajian Islam Viral Indonesia",
                    "Contoh TV Reupload",
                ),
                video_item(
                    "safe-source",
                    "Kajian Islam Viral Indonesia Terbaru",
                    "Kajian Mandiri",
                ),
            ]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)
    request = AutoViralRequest(
        niche="islamic_current_viral",
        video_count=1,
        min_views=1000,
    )

    selected = search_youtube_data_api_viral_sources(request, "missing-run", stop_after=1)

    assert [item["url"] for item in selected] == [
        "https://www.youtube.com/watch?v=safe-source"
    ]
    assert selected[0]["source_preflight"] == "passed"
    assert selected[0]["content_id_risk"] == "review"
    assert selected[0]["content_id_risk_reasons"] == []


def test_processed_job_sources_are_always_excluded(monkeypatch):
    import api

    job = ClipJob(
        id="processed-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/abcDEF12345"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        source_url="https://www.youtube.com/watch?v=secondID6789",
    )
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "processed_source_history", {"https://youtu.be/permanent77"})

    assert processed_job_source_urls() == {
        "https://www.youtube.com/watch?v=abcDEF12345",
        "https://www.youtube.com/watch?v=secondID6789",
        "https://www.youtube.com/watch?v=permanent77",
    }


def test_scheduler_hashtags_follow_source_theme_without_forcing_islam():
    import api

    relationship = api.source_theme_hashtags(
        {"title": "Dikhianati pasangan, dia bangkit setelah sakit hati"}
    )
    comedy = api.source_theme_hashtags(
        {"title": "Salah paham paling lucu di obrolan keluarga"}
    )
    islamic = api.source_theme_hashtags(
        {"title": "Kisah hijrah setelah ujian hidup dan iman"}
    )

    assert "Pengkhianatan" in relationship
    assert "KisahIslami" not in relationship
    assert "HumorIndonesia" in comedy
    assert "KisahIslami" not in comedy
    assert "KisahIslami" in islamic


def test_default_cron_cycle_is_daily(monkeypatch):
    import api

    monkeypatch.delenv("AUTO_VIRAL_CYCLE_DELAY_HOURS", raising=False)
    monkeypatch.delenv("AUTO_VIRAL_SCHEDULE_INTERVAL_HOURS", raising=False)

    assert api.auto_viral_cycle_delay_hours() == 24.0


def test_scheduler_source_cooldown_allows_weekly_reuse(monkeypatch):
    import api

    recent_url = "https://www.youtube.com/watch?v=recentABC123"
    old_url = "https://www.youtube.com/watch?v=olderABC1234"
    now = datetime.now(timezone.utc)
    recent = ClipJob(
        id="recent-source",
        status="completed",
        request=ClipJobRequest(url=recent_url),
        created_at=(now - timedelta(days=2)).isoformat(),
        updated_at=now.isoformat(),
        source_url=recent_url,
    )
    old = ClipJob(
        id="old-source",
        status="completed",
        request=ClipJobRequest(url=old_url),
        created_at=(now - timedelta(days=8)).isoformat(),
        updated_at=now.isoformat(),
        source_url=old_url,
    )
    monkeypatch.setattr(api, "jobs", {recent.id: recent, old.id: old})
    monkeypatch.setattr(api, "source_usage_history", {})

    excluded = api.recently_processed_job_source_urls(7)

    assert recent_url in excluded
    assert old_url not in excluded


def test_daily_plan_does_not_permanently_exclude_old_short_sources(monkeypatch, tmp_path):
    import api

    url = "https://www.youtube.com/watch?v=oldShortABC12"
    old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    monkeypatch.setenv("AUTO_VIRAL_DAILY_PLAN_ENABLED", "true")
    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(api, "auto_viral_runs", {})
    monkeypatch.setattr(api, "processed_source_history", set())
    monkeypatch.setattr(api, "source_usage_history", {
        url: {
            "events": [
                {
                    "job_id": "old-short-job",
                    "clip_mode": "short",
                    "processed_at": old,
                    "clip_count": 1,
                }
            ]
        }
    })
    monkeypatch.setattr(api, "source_processing_ledger_path", lambda: tmp_path / "ledger.json")

    assert url not in api.recently_processed_job_source_urls(7)


def test_ytdlp_search_honours_configured_date_mode(monkeypatch):
    import api

    calls: list[str] = []

    class FakeYDL:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, query, download=False):
            calls.append(query)
            return {"entries": []}

    monkeypatch.setenv("VIRAL_CC_YTDLP_SEARCH_MODE", "ytsearchdate")
    monkeypatch.setattr(api, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(api, "cron_humor_discovery_active", lambda *_args: False)
    monkeypatch.setattr(api, "cron_trend_discovery_active", lambda *_args: False)

    request = AutoViralRequest(
        queries=["ceramah indonesia nasihat kehidupan"],
        sort_order="relevance",
        search_limit_per_query=7,
    )

    assert api.search_auto_viral_sources(request, "missing-run") == []
    assert calls
    assert all(call.startswith("ytsearchdate7:") for call in calls)
    assert any("ceramah indonesia nasihat kehidupan" in call for call in calls)


def test_ytdlp_date_search_falls_back_when_build_does_not_support_it(monkeypatch):
    import api

    calls: list[str] = []

    class FakeYDL:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, query, download=False):
            calls.append(query)
            if query.startswith("ytsearchdate"):
                raise RuntimeError('Unsupported url scheme: "ytsearchdate5"')
            return {"entries": []}

    monkeypatch.setenv("VIRAL_CC_YTDLP_SEARCH_MODE", "ytsearchdate")
    monkeypatch.setattr(api, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(api, "cron_humor_discovery_active", lambda *_args: False)
    monkeypatch.setattr(api, "cron_trend_discovery_active", lambda *_args: False)

    request = AutoViralRequest(
        queries=["ceramah singkat indonesia"],
        sort_order="relevance",
        search_limit_per_query=5,
    )

    assert api.search_auto_viral_sources(request, "missing-run") == []
    assert calls[0].startswith("ytsearchdate5:")
    assert any(call.startswith("ytsearch5:") for call in calls)
    assert sum(call.startswith("ytsearchdate5:") for call in calls) == 1


def test_scheduled_quota_fallback_broadens_theme_queries_and_metadata_budget(monkeypatch):
    import api

    captured: dict[str, object] = {}
    theme_queries = api.RYUUNDY_CRON_THEME_PROFILES["lecture_wisdom"]["queries"]

    def fail_api(*_args, **_kwargs):
        raise RuntimeError("quotaExceeded")

    def capture_fallback(request, _run_id, **kwargs):
        # The last-resort retry also calls this function; keep the original
        # fallback request so this assertion still checks the theme broadening.
        if "request" not in captured:
            captured["request"] = request
            captured["max_metadata_checks"] = kwargs.get("max_metadata_checks")
        return []

    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "test-key")
    monkeypatch.setenv("VIRAL_CC_REQUIRE_YOUTUBE_DATA_API", "true")
    monkeypatch.setenv("VIRAL_CC_FAST_API_ONLY", "false")
    monkeypatch.setenv("VIRAL_CC_QUOTA_FALLBACK_ENABLED", "true")
    monkeypatch.setenv("VIRAL_CC_QUOTA_FALLBACK_METADATA_CHECKS", "8")
    monkeypatch.setattr(api, "search_youtube_data_api_viral_sources", fail_api)
    monkeypatch.setattr(api, "search_auto_viral_sources", capture_fallback)
    monkeypatch.setattr(api, "scheduled_auto_viral_discovery_active", lambda _run_id: True)
    monkeypatch.setattr(api, "cron_trend_discovery_active", lambda *_args: True)
    monkeypatch.setattr(api, "director_source_discovery_active", lambda *_args: False)
    monkeypatch.setattr(api, "update_auto_viral_run", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(api, "append_auto_viral_log", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(api, "append_auto_viral_error", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(api, "preflight_scheduled_sources", lambda sources, *_args: sources)

    request = AutoViralRequest(
        queries=["Buya Yahya sedekah kajian lengkap"],
        cron_theme_key="lecture_wisdom",
        video_count=17,
    )

    api.discover_auto_viral_campaign_sources(request, "missing-run", set(), 51)

    fallback_request = captured["request"]
    assert fallback_request.queries[0] == theme_queries[0]
    assert "Buya Yahya sedekah kajian lengkap" in fallback_request.queries
    assert len(fallback_request.queries) > 1
    assert captured["max_metadata_checks"] >= 24


def test_failed_job_card_is_purged_with_its_artifacts(monkeypatch):
    import api

    failed = ClipJob(
        id="failed-card",
        status="failed",
        request=ClipJobRequest(),
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        error="render failed",
    )
    monkeypatch.setattr(api, "jobs", {failed.id: failed})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "cleanup_job_files", lambda _job: 4)
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)

    purged, removed = api.purge_failed_job_card(failed.id)

    assert purged is True
    assert removed == 4
    assert failed.id not in api.jobs



def test_review_only_scan_does_not_mark_source_processed_or_block_render(monkeypatch, tmp_path):
    import api

    source = "https://www.youtube.com/watch?v=abcDEF12345"
    scan_job = ClipJob(
        id="review-only-scan",
        status="completed",
        request=ClipJobRequest(url=source, clip_mode="short", review_only=True),
        created_at="2026-09-23T10:00:00+00:00",
        updated_at="2026-09-23T10:05:00+00:00",
        finished_at="2026-09-23T10:05:00+00:00",
        source_url=source,
    )
    polluted_review_event = {
        "job_id": scan_job.id,
        "source_url": source,
        "clip_mode": "short",
        "processed_at": scan_job.finished_at,
        "clip_count": 0,
        "output_names": [],
    }
    monkeypatch.setattr(api, "jobs", {scan_job.id: scan_job})
    monkeypatch.setattr(api, "processed_source_history", set())
    monkeypatch.setattr(
        api,
        "source_usage_history",
        {
            source: {
                "modes": ["short"],
                "job_ids": [scan_job.id],
                "last_processed_at": scan_job.finished_at,
                "events": [polluted_review_event],
            }
        },
    )
    monkeypatch.setattr(api, "SOURCE_USAGE_HISTORY_PATH", tmp_path / "source_usage_history.json")

    history = source_history_for_url(source)
    assert not history.found
    assert not history.archived
    assert history.usage_count == 0
    assert history.attempted_modes == []
    assert history.matches == []
    assert processed_job_source_urls() == set()
    assert list_source_usage_log().total == 0

    started_threads = []

    class FakeThread:
        def __init__(self, *, target, args, daemon):
            started_threads.append((target, args, daemon))

        def start(self):
            return None

    monkeypatch.setattr(api.threading, "Thread", FakeThread)

    render_job = api.create_job(
        ClipJobRequest(url=source, clip_mode="short", confirm_source_rights=True)
    )

    assert render_job.status == "queued"
    assert render_job.id in api.jobs
    assert started_threads == [(api.run_job, (render_job.id,), True)]


def test_youtube_source_normalizer_accepts_mobile_live_and_query_variants():
    expected = "https://www.youtube.com/watch?v=abcDEF12345"

    assert normalize_youtube_video_url(
        "https://m.youtube.com/watch?si=share123&v=abcDEF12345&t=30"
    ) == expected
    assert normalize_youtube_video_url("https://www.youtube.com/live/abcDEF12345") == expected
    assert normalize_youtube_video_url("https://youtu.be/abcDEF12345?si=share123") == expected


def test_api_import_loads_persisted_auto_viral_source_urls(tmp_path):
    runs_path = tmp_path / "auto_viral_runs.json"
    runs_path.write_text(
        json.dumps(
            [
                {
                    "id": "startup-regression",
                    "status": "completed",
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "updated_at": "2026-01-01T00:00:00+00:00",
                    "request": {"source_urls": ["https://youtu.be/abcDEF12345"]},
                }
            ]
        ),
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "AUTO_VIRAL_RUNS_PATH": str(runs_path),
        "JOBS_PATH": str(tmp_path / "jobs.json"),
        "YOUTUBE_UPLOADS_PATH": str(tmp_path / "youtube_uploads.json"),
        "TIKTOK_UPLOADS_PATH": str(tmp_path / "tiktok_uploads.json"),
        "PROCESSED_SOURCE_HISTORY_PATH": str(tmp_path / "processed_source_urls.json"),
        "SOURCE_USAGE_HISTORY_PATH": str(tmp_path / "source_usage_history.json"),
    }

    result = subprocess.run(
        [sys.executable, "-c", "import api; assert len(api.auto_viral_runs) == 1"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_source_history_reports_short_and_highlight_usage(monkeypatch):
    import api

    source = "https://www.youtube.com/watch?v=abcDEF12345"
    short_job = ClipJob(
        id="short-job",
        status="completed",
        request=ClipJobRequest(url=source, clip_mode="short"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[ClipFile(name="clip_01.mp4", url="/outputs/demo/clip_01.mp4", size_bytes=10)],
    )
    highlight_job = ClipJob(
        id="highlight-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/abcDEF12345", clip_mode="highlight_5m"),
        created_at="2026-01-02T00:00:00+00:00",
        updated_at="2026-01-02T00:00:00+00:00",
        clips=[
            ClipFile(
                name="resume_cerita_5menit_inti.mp4",
                url="/outputs/demo/resume_cerita_5menit_inti.mp4",
                size_bytes=10,
            )
        ],
    )
    monkeypatch.setattr(api, "jobs", {short_job.id: short_job, highlight_job.id: highlight_job})
    monkeypatch.setattr(api, "processed_source_history", {source})
    monkeypatch.setattr(api, "source_usage_history", {})

    result = source_history_for_url("https://m.youtube.com/watch?v=abcDEF12345&t=20")

    assert result.found
    assert result.archived
    assert result.has_short_clips
    assert result.has_highlight_5m
    assert result.attempted_modes == ["highlight_5m", "short"]
    assert [match.job_id for match in result.matches] == ["highlight-job", "short-job"]


def test_create_job_requires_explicit_approval_for_processed_source(monkeypatch):
    import api
    import pytest
    from fastapi import HTTPException

    source = "https://www.youtube.com/watch?v=abcDEF12345"
    completed = ClipJob(
        id="completed-source",
        status="completed",
        request=ClipJobRequest(url=source),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(api, "jobs", {completed.id: completed})
    monkeypatch.setattr(api, "processed_source_history", {source})
    monkeypatch.setattr(api, "source_usage_history", {})

    with pytest.raises(HTTPException) as error:
        api.create_job(ClipJobRequest(url="https://youtu.be/abcDEF12345"))

    assert error.value.status_code == 409
    assert "pernah diproses" in str(error.value.detail)


def test_source_usage_log_only_lists_success_records(monkeypatch):
    import api

    source = "https://www.youtube.com/watch?v=abcDEF12345"
    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(
        api,
        "source_usage_history",
        {
            source: {
                "modes": ["short", "highlight_5m"],
                "events": [
                    {
                        "job_id": "job-success-short",
                        "source_url": source,
                        "source_title": "Ceramah contoh",
                        "source_uploader": "Channel Contoh",
                        "clip_mode": "short",
                        "processed_at": "2026-08-02T10:00:00+00:00",
                        "clip_count": 3,
                        "output_names": ["clip_01.mp4", "clip_02.mp4", "clip_03.mp4"],
                        "processing_duration_seconds": 125.5,
                        "compilation_target_seconds": None,
                        "auto_upload_youtube": True,
                    },
                    {
                        "job_id": "job-success-highlight",
                        "source_url": source,
                        "source_title": "Ceramah contoh",
                        "source_uploader": "Channel Contoh",
                        "clip_mode": "highlight_5m",
                        "processed_at": "2026-08-03T10:00:00+00:00",
                        "clip_count": 1,
                        "output_names": ["resume_cerita_5menit_inti.mp4"],
                        "processing_duration_seconds": 245.0,
                        "compilation_target_seconds": 300,
                        "auto_upload_youtube": False,
                    },
                ],
            }
        },
    )

    result = list_source_usage_log()

    assert result.total == 2
    assert result.unique_sources == 1
    assert [item.job_id for item in result.items] == [
        "job-success-highlight",
        "job-success-short",
    ]
    assert result.items[0].output_names == ["resume_cerita_5menit_inti.mp4"]
    assert result.folders[0].key == "2026-08"
    assert result.folders[0].total == 2
    assert result.folders[0].short_count == 1
    assert result.folders[0].long_count == 1


def test_source_usage_log_backfills_completed_jobs_but_not_failed_jobs(monkeypatch, tmp_path):
    import api

    completed = ClipJob(
        id="completed-log-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/abcDEF12345", clip_mode="short"),
        created_at="2026-08-01T10:00:00+00:00",
        updated_at="2026-08-01T10:05:00+00:00",
        finished_at="2026-08-01T10:05:00+00:00",
        duration_seconds=300,
        source_title="Sumber berhasil",
        clips=[ClipFile(name="clip_01.mp4", url="/outputs/demo/clip_01.mp4", size_bytes=10)],
    )
    failed = ClipJob(
        id="failed-log-job",
        status="failed",
        request=ClipJobRequest(url="https://youtu.be/failed12345", clip_mode="highlight_5m"),
        created_at="2026-08-02T10:00:00+00:00",
        updated_at="2026-08-02T10:01:00+00:00",
        finished_at="2026-08-02T10:01:00+00:00",
        error="render failed",
    )
    monkeypatch.setattr(api, "jobs", {completed.id: completed, failed.id: failed})
    monkeypatch.setattr(api, "source_usage_history", {})
    monkeypatch.setattr(api, "SOURCE_USAGE_HISTORY_PATH", tmp_path / "source_usage_history.json")

    result = list_source_usage_log()

    assert result.total == 1
    assert result.items[0].job_id == completed.id
    assert result.items[0].processed_at == completed.finished_at
    assert all(item.job_id != failed.id for item in result.items)
    archive_path = tmp_path / "source_usage" / "2026" / "08" / "source_usage.json"
    assert archive_path.exists()
    archive_payload = json.loads(archive_path.read_text(encoding="utf-8"))
    assert archive_payload["total"] == 1
    assert archive_payload["items"][0]["job_id"] == completed.id


def test_source_usage_archive_backfill_prunes_deleted_duplicate_jobs(monkeypatch, tmp_path):
    import api

    monkeypatch.setattr(api, "SOURCE_USAGE_HISTORY_PATH", tmp_path / "source_usage_history.json")
    archive_path = tmp_path / "source_usage" / "2026" / "08" / "source_usage.json"
    archive_path.parent.mkdir(parents=True)
    original = {
        "job_id": "original-job",
        "source_url": "https://www.youtube.com/watch?v=abcDEF12345",
        "clip_mode": "short",
        "processed_at": "2026-08-01T10:00:00+00:00",
    }
    duplicate = {
        **original,
        "job_id": "deleted-repair-job",
        "processed_at": "2026-08-01T10:05:00+00:00",
    }
    archive_path.write_text(
        json.dumps({"schema_version": 1, "year": 2026, "month": 8, "total": 2, "items": [duplicate, original]}),
        encoding="utf-8",
    )

    api.backfill_source_usage_archives(
        {original["source_url"]: {"events": [original]}}
    )

    archive_payload = json.loads(archive_path.read_text(encoding="utf-8"))
    assert archive_payload["total"] == 1
    assert [item["job_id"] for item in archive_payload["items"]] == ["original-job"]


def test_viral_score_prefers_faster_recent_growth():
    today = datetime.now(timezone.utc)
    recent = {
        "upload_date": (today - timedelta(days=2)).strftime("%Y%m%d"),
        "view_count": 100_000,
        "like_count": 5_000,
        "duration": 600,
    }
    older = {
        **recent,
        "upload_date": (today - timedelta(days=25)).strftime("%Y%m%d"),
    }

    assert auto_viral_candidate_score(recent) > auto_viral_candidate_score(older)



def test_source_quick_check_scans_sources_at_every_momentum_level():
    today = datetime.now(timezone.utc)
    strong = source_quick_check(
        {
            "upload_date": (today - timedelta(days=2)).strftime("%Y%m%d"),
            "view_count": 100_000,
            "like_count": 6_000,
            "duration": 900,
        }
    )
    weak = source_quick_check(
        {
            "upload_date": (today - timedelta(days=120)).strftime("%Y%m%d"),
            "view_count": 120,
            "like_count": 2,
            "duration": 90,
        }
    )

    assert 0 <= strong["momentum_score"] <= 100
    assert strong["quick_check_recommendation"] == "scan"
    assert weak["quick_check_recommendation"] == "scan"



def test_source_quick_check_labels_momentum_without_blocking_scan(monkeypatch):
    today = datetime.now(timezone.utc)
    info = {
        "upload_date": (today - timedelta(days=2)).strftime("%Y%m%d"),
        "view_count": 100_000,
        "like_count": 6_000,
        "duration": 900,
    }

    monkeypatch.setattr("api.auto_viral_candidate_score", lambda _info: 237)
    below_floor = source_quick_check(info)
    assert below_floor["momentum_score"] == 79
    assert below_floor["momentum_label"] == "Momentum rendah — tetap layak di-scan"
    assert below_floor["quick_check_recommendation"] == "scan"

    monkeypatch.setattr("api.auto_viral_candidate_score", lambda _info: 240)
    at_floor = source_quick_check(info)
    assert at_floor["momentum_score"] == 80
    assert at_floor["momentum_label"] == "Layak di-scan"
    assert at_floor["quick_check_recommendation"] == "scan"



def test_source_quick_check_accepts_88_even_below_old_velocity_gate(monkeypatch):
    today = datetime.now(timezone.utc)
    monkeypatch.setattr("api.auto_viral_candidate_score", lambda _info: 264)

    result = source_quick_check(
        {
            "upload_date": (today - timedelta(days=2_388)).strftime("%Y%m%d"),
            "view_count": 1_800_000,
            "like_count": 10_000,
            "duration": 5_062,
        }
    )

    assert result["momentum_score"] == 88
    assert result["views_per_day"] < 1_000
    assert result["momentum_label"] == "Layak di-scan"
    assert result["quick_check_recommendation"] == "scan"


def test_candidate_viral_rubric_never_inflates_native_score():
    assessed = assess_viral_candidate(
        ClipCandidate(
            index=1,
            start=12,
            end=44,
            duration=32,
            score=88,
            title="Jawaban yang mengubah cara pandang",
            reason="Hook cepat dan payoff lengkap",
            text="Masalahnya jelas, lalu pembicara memberi jawaban yang tuntas.",
            hook="Ternyata masalah utamanya bukan itu.",
            key_point_score=92,
            loop_score=88,
            retention_score=91,
            narrative_arc_score=90,
            narrative_arc_complete=True,
            boundary_quality="utuh",
        )
    )

    assert assessed.viral_score <= assessed.score
    assert sum(assessed.viral_score_breakdown.model_dump().values()) == assessed.viral_score
    assert assessed.viral_quality_gate_passed



def test_candidate_viral_quality_gate_rejects_79_and_accepts_80():
    base = {
        "index": 1,
        "start": 12,
        "end": 44,
        "duration": 32,
        "title": "Jawaban utuh",
        "reason": "Hook cepat dan payoff lengkap",
        "text": "Masalah dijelaskan lalu dijawab tuntas.",
        "hook": "Ternyata jawabannya bukan itu.",
        "key_point_score": 100,
        "loop_score": 100,
        "retention_score": 100,
        "narrative_arc_score": 100,
        "narrative_arc_complete": True,
        "boundary_quality": "utuh",
    }

    below_floor = assess_viral_candidate(ClipCandidate(score=79, **base))
    at_floor = assess_viral_candidate(ClipCandidate(score=80, **base))

    assert below_floor.viral_score == 79
    assert not below_floor.viral_quality_gate_passed
    assert at_floor.viral_score == 80
    assert at_floor.viral_quality_gate_passed


def test_viral_momentum_gate_rejects_old_or_slow_sources(monkeypatch):
    today = datetime.now(timezone.utc)
    request = ViralVideoSearchRequest(min_views=1_000, max_age_days=30)
    monkeypatch.setenv("VIRAL_CC_MIN_VIEWS_PER_DAY", "500")

    old = {
        "upload_date": (today - timedelta(days=365)).strftime("%Y%m%d"),
        "view_count": 500_000,
    }
    slow = {
        "upload_date": (today - timedelta(days=20)).strftime("%Y%m%d"),
        "view_count": 2_000,
    }
    moving = {
        "upload_date": (today - timedelta(days=5)).strftime("%Y%m%d"),
        "view_count": 10_000,
    }

    assert "melewati maksimum" in viral_source_momentum_rejection_reason(old, request)
    assert "views/hari" in viral_source_momentum_rejection_reason(slow, request)
    assert viral_source_momentum_rejection_reason(moving, request) == ""


def test_viral_score_rewards_real_engagement_not_views_alone():
    today = datetime.now(timezone.utc)
    base = {
        "upload_date": (today - timedelta(days=3)).strftime("%Y%m%d"),
        "view_count": 100_000,
        "duration": 600,
    }

    assert auto_viral_candidate_score({**base, "like_count": 8_000}) > auto_viral_candidate_score(
        {**base, "like_count": 100}
    )


def test_fresh_conversation_profile_rewards_recent_multi_angle_source():
    today = datetime.now(timezone.utc)
    conversation = {
        "upload_date": (today - timedelta(days=2)).strftime("%Y%m%d"),
        "title": "Podcast: Pengalaman dan Jawaban untuk Masalah Keluarga",
        "description": "Obrolan panjang membahas beberapa pengalaman nyata.",
        "duration": 3200,
        "view_count": 120_000,
    }
    generic = {
        **conversation,
        "title": "Renungan Harian",
        "description": "Satu materi singkat.",
    }

    profile = fresh_conversation_source_profile(conversation)

    assert profile["qualified"] is True
    assert profile["requires_distinct_clip_angles"] is True
    assert profile["rights_or_monetization_guarantee"] is False
    assert "podcast" in profile["matched_markers"]
    assert profile["score"] > fresh_conversation_source_profile(generic)["score"]


def test_current_viral_defaults_to_seven_day_window_but_respects_explicit_filter():
    automatic = AutoViralRequest(niche="islamic_current_viral")
    explicit_year = AutoViralRequest(
        niche="islamic_current_viral",
        upload_date_filter="this_year",
    )
    evergreen = AutoViralRequest(niche="islamic_practical_life")

    assert automatic.upload_date_filter == "this_week"
    assert automatic.max_age_days == 7
    assert explicit_year.upload_date_filter == "this_year"
    assert explicit_year.max_age_days == 365
    assert evergreen.max_age_days == 365


def test_viral_license_must_be_explicit_creative_commons():
    assert is_creative_commons_info({"license": "Creative Commons Attribution license"})
    assert is_creative_commons_info({"license": "CC-BY-4.0"})
    assert not is_creative_commons_info({"license": "reuse allowed"})
    assert not is_creative_commons_info({"license": ""})


def test_viral_source_rejects_live_restricted_or_non_public_video():
    base = {"license": "Creative Commons", "availability": "public"}

    assert viral_source_rejection_reason(base) is None
    assert "live" in (viral_source_rejection_reason({**base, "is_live": True}) or "")
    assert "berusia" in (viral_source_rejection_reason({**base, "age_limit": 18}) or "")
    assert "publik" in (
        viral_source_rejection_reason({**base, "availability": "subscriber_only"}) or ""
    )


def test_source_rights_guard_rejects_claimed_tv_show_reupload_even_when_cc():
    source = {
        "license": "Creative Commons Attribution license",
        "availability": "public",
        "title": "Sintya Marisca - Islam Itu Indah 7 Feb 2k20",
        "uploader": "Sintya Marisca Support",
    }

    reasons = source_rights_risk_reasons(source)

    assert any("fan/support/reupload" in reason for reason in reasons)
    assert any("Content ID" in reason for reason in reasons)
    assert "uploader" in (viral_source_rejection_reason(source) or "")


def test_source_rights_guard_allows_exact_operator_trusted_channel(monkeypatch):
    source = {
        "channel_id": "UC-owned-media-channel",
        "license": "Creative Commons Attribution license",
        "availability": "public",
        "title": "Full Episode Program TV",
        "uploader": "Contoh Media Studio",
    }
    monkeypatch.setenv(
        "YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS",
        "UC-another-channel,UC-owned-media-channel",
    )

    assert source_rights_risk_reasons(source) == []
    assert viral_source_rejection_reason(source) is None


def test_source_rights_allowlist_requires_exact_channel_id(monkeypatch):
    source = {
        "channel_id": "UC-owned-media-channel-copy",
        "license": "Creative Commons Attribution license",
        "title": "Full Episode Program TV",
        "uploader": "Contoh Media Studio",
    }
    monkeypatch.setenv("YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS", "UC-owned-media-channel")

    assert source_rights_risk_reasons(source)


def test_discovery_rejects_rights_risk_before_source_can_be_selected():
    source = {
        "license": "Creative Commons Attribution license",
        "availability": "public",
        "title": "Full Episode Islam Itu Indah",
        "uploader": "Contoh TV Reupload",
    }

    discovery_reason = viral_source_discovery_rejection_reason(source)

    assert discovery_reason
    assert "uploader" in discovery_reason
    assert viral_source_rejection_reason(source) == discovery_reason


def test_upload_staging_drops_source_metadata():
    args = youtube_upload_clean_metadata_args()

    assert args[:2] == ["-map_metadata", "-1"]
    assert "-map_metadata:s:v" in args
    assert "-map_metadata:s:a" in args
    assert "handler_name=" in args
    assert "license=" in args


def test_youtube_auto_upload_is_private_unless_public_is_explicitly_allowed(monkeypatch):
    monkeypatch.setenv("YOUTUBE_DEFAULT_VISIBILITY", "public")
    monkeypatch.delenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", raising=False)

    assert safe_youtube_visibility() == "private"
    assert safe_youtube_visibility("public") == "private"

    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    assert safe_youtube_visibility("public") == "public"

    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "true")
    assert safe_youtube_visibility("public") == "private"


def test_models_from_openai_compatible_payload():
    payload = {"data": [{"id": "qwen2.5"}, {"id": "llama3.1"}]}
    assert _models_from_payload(payload) == ["llama3.1", "qwen2.5"]


def test_models_from_ollama_native_payload():
    payload = {"models": [{"name": "llama3.1:8b"}, {"name": "qwen2.5:7b"}]}
    assert _models_from_payload(payload) == ["llama3.1:8b", "qwen2.5:7b"]


def test_caption_color_validation():
    req = ClipJobRequest(url="https://youtu.be/x", caption_color="#abc")
    assert req.caption_color == "#ABC"


def test_caption_color_rejects_injection():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ClipJobRequest(url="https://youtu.be/x", caption_color="white' rm -rf")


def test_user_error_from_logs_prefers_cli_message():
    logs = [
        "Fetching metadata...",
        "USER_ERROR: Koneksi server ke YouTube gagal saat membaca metadata.",
    ]

    assert user_error_from_logs(logs) == "Koneksi server ke YouTube gagal saat membaca metadata."


def test_user_error_from_logs_reassembles_rich_wrapped_actionable_message():
    logs = [
        "Fetching metadata...",
        "USER_ERROR: Sumber ditolak sebelum download karena berisiko tinggi terkena",
        "Content ID: sumber terindikasi milik broadcaster/media/studio.",
        "Sumber tidak akan diproses ulang sebagai rebuild seluruh job.",
    ]

    message = user_error_from_logs(logs) or ""

    assert "Content ID" in message
    assert "tidak akan diproses ulang" in message


def test_user_error_from_logs_detects_network_error():
    logs = ["ERROR: [download] Got error: [Errno 101] Network is unreachable"]

    assert "Upload Video" in (user_error_from_logs(logs) or "")


def test_user_error_from_logs_does_not_mislabel_image_connection_as_youtube():
    logs = [
        "[long_animate] INFO: Generating images and running vision QA",
        "Error: Generate gambar AI scene 1 gagal setelah 3 percobaan: <urlopen error [Errno 111] Connection refused>",
    ]

    message = user_error_from_logs(logs) or ""
    assert "Generator gambar lokal" in message
    assert "YouTube" not in message


def test_user_error_from_logs_explains_vision_qa_failure():
    logs = [
        "[long_animate] INFO: Generating images and running vision QA",
        "Error: Vision QA shot 1 gagal setelah 3 percobaan: missing_clear_face",
    ]

    message = user_error_from_logs(logs) or ""
    assert "Generator gambar lokal" in message
    assert "YouTube" not in message


def test_user_error_from_logs_explains_remotion_scene_timeline_bug():
    message = user_error_from_logs(
        [
            "[long_animate] INFO: Visual generation complete",
            "Error: 'AnimateScene' object has no attribute 'start'",
        ]
    ) or ""

    assert "bug sinkronisasi timeline scene" in message
    assert "bukan karena naskah atau gambar" in message


def test_user_error_from_logs_detects_missing_ffmpeg_text_filter():
    logs = [
        "[AVFilterGraph] No such filter: 'drawtext'",
        "Error initializing a simple filtergraph",
    ]

    assert "FFmpeg backend" in (user_error_from_logs(logs) or "")


def test_user_error_from_logs_explains_structural_candidate_failure():
    message = user_error_from_logs(
        [
            "Tidak ada kandidat yang lolos pemeriksaan alur, batas kalimat, retensi, dan keamanan konteks.",
            "Workspace dan seluruh file sementara proses gagal telah dihapus.",
        ]
    ) or ""

    assert "kalimat tuntas" in message
    assert "clipper.py exited" not in message


def test_user_error_says_duration_was_already_expanded_automatically():
    message = user_error_from_logs(
        [
            "Tidak ada kandidat dengan alur utuh dan konteks editorial yang layak.",
            "Perluasan durasi otomatis sudah dicoba; gunakan sumber lain.",
        ]
    ) or ""

    assert "otomatis mencoba window hingga 105 detik" in message
    assert "Perluas durasi analisis" not in message


def test_user_error_from_logs_explains_incomplete_audio_download():
    logs = [
        "[out#0/wav] Output file does not contain any stream",
        "Error opening output files: Invalid argument",
    ]

    message = user_error_from_logs(logs) or ""
    assert "Track audio sumber belum terunduh lengkap" in message
    assert "ulangi job" in message


def test_user_error_from_logs_identifies_corrupt_video_before_generic_stream_error():
    message = user_error_from_logs(
        [
            "Invalid NAL unit size (16891 > 13321)",
            "Error splitting the input into NAL units",
            "Stream map '' matches no streams.",
        ]
    ) or ""

    assert "video sumber rusak" in message
    assert "otomatis mencoba jalur download lain" in message
    assert "Track audio" not in message


def test_signal_11_after_final_marker_preserves_verified_outputs(tmp_path):
    clips_dir = tmp_path / "source" / "clips"
    clips_dir.mkdir(parents=True)
    clip_path = clips_dir / "clip_01.mp4"
    clip_path.write_bytes(b"v" * 2048)
    clip_path.with_suffix(".json").write_text(
        json.dumps({"auditor_identity": {"audit_id": "FND-test"}}),
        encoding="utf-8",
    )
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/source/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    candidate = ClipCandidate(
        index=1,
        start=0,
        end=30,
        duration=30,
        score=88,
        title="Kandidat",
        reason="lengkap",
        text="Kalimat lengkap dengan payoff.",
    )

    assert salvageable_completed_clipper_result(
        -11,
        ["Cleaned up 2 intermediate file(s).", "Done. Exported:"],
        [clip],
        [candidate],
        tmp_path,
    ) is True


def test_failed_worker_is_not_salvaged_without_every_completion_proof(tmp_path):
    clips_dir = tmp_path / "source" / "clips"
    clips_dir.mkdir(parents=True)
    clip_path = clips_dir / "clip_01.mp4"
    clip_path.write_bytes(b"v" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/source/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    candidate = ClipCandidate(
        index=1,
        start=0,
        end=30,
        duration=30,
        score=88,
        title="Kandidat",
        reason="lengkap",
        text="Kalimat lengkap dengan payoff.",
    )

    assert salvageable_completed_clipper_result(
        -11,
        ["Done. Exported:"],
        [clip],
        [candidate],
        tmp_path,
    ) is False
    assert salvageable_completed_clipper_result(
        1,
        ["Done. Exported:"],
        [clip],
        [candidate],
        tmp_path,
    ) is False


def test_create_job_accepts_another_job_while_one_is_active(monkeypatch):
    import api

    active = ClipJob(
        id="active-job",
        status="running",
        request=ClipJobRequest(url="https://youtu.be/active"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(api, "jobs", {active.id: active})
    monkeypatch.setattr(api, "processed_source_history", set())

    monkeypatch.setattr(api, "source_usage_history", {})

    started_threads = []

    class FakeThread:
        def __init__(self, *, target, args, daemon):
            started_threads.append((target, args, daemon))

        def start(self):
            return None

    monkeypatch.setattr(api.threading, "Thread", FakeThread)

    created = api.create_job(ClipJobRequest(url="https://youtu.be/new"))

    assert created.status == "queued"
    assert created.id in api.jobs
    assert active.id in api.jobs
    assert started_threads == [(api.run_job, (created.id,), True)]


def test_build_clipper_command_supports_analysis_without_render_or_cc_gate():
    request = ClipJobRequest(
        url="https://youtu.be/source",
        review_only=True,
        require_creative_commons=False,
        confirm_source_rights=False,
    )

    command = build_clipper_command(request)

    assert "--review-only" in command
    assert "--require-creative-commons" not in command
    assert "--confirm-source-rights" not in command


def test_build_clipper_command_can_isolate_parallel_job_output(tmp_path):
    request = ClipJobRequest(url="https://youtu.be/source")
    output_root = tmp_path / "job-123"

    command = build_clipper_command(request, output_root)

    output_index = command.index("--output")
    assert command[output_index + 1] == str(output_root)


def test_build_clipper_command_respects_optional_creative_commons_for_url_jobs():
    request = ClipJobRequest(
        url="https://youtu.be/source",
        require_creative_commons=False,
        confirm_source_rights=True,
    )

    command = build_clipper_command(request)

    assert "--require-creative-commons" not in command
    assert "--confirm-source-rights" in command


def test_build_clipper_command_does_not_require_creative_commons_for_uploaded_files():
    request = ClipJobRequest(source_file="/tmp/source.mp4", require_creative_commons=False)

    command = build_clipper_command(request)

    assert "--require-creative-commons" not in command


def test_build_clipper_command_uses_available_series_key_without_missing_field():
    request = ClipJobRequest(
        source_file="/tmp/source.mp4",
        clip_mode="highlight_5m",
        compilation_target_seconds=300,
        cron_long_strategy=True,
        scheduled_theme_key="gaming_story",
    )
    command = build_clipper_command(request)
    assert "--retention-series" in command
    assert command[command.index("--retention-series") + 1] == "gaming_story"

    plain = ClipJobRequest(source_file="/tmp/source.mp4", clip_mode="highlight_5m")
    assert "--retention-series" not in build_clipper_command(plain)


def test_build_clipper_command_includes_five_minute_highlight_mode():
    request = ClipJobRequest(
        source_file="/tmp/source.mp4",
        clip_mode="highlight_5m",
        compilation_target_seconds=300,
    )

    command = build_clipper_command(request)

    assert command[command.index("--clip-mode") + 1] == "highlight_5m"
    assert command[command.index("--compilation-target") + 1] == "300.0"
    assert command[command.index("--visual-mode") + 1] == "auto_fyp"
    assert command[command.index("--background-mode") + 1] == "keep"


def test_build_clipper_command_enables_slow_motion_without_voice():
    request = ClipJobRequest(
        source_file="/tmp/source.mp4",
        slow_motion_no_voice=True,
    )

    command = build_clipper_command(request)

    assert "--slow-motion-no-voice" in command


def test_build_clipper_command_passes_companion_short_anchor_ranges():
    request = ClipJobRequest(
        source_file="/tmp/source.mp4",
        clip_mode="highlight_5m",
        compilation_anchor_ranges=[(12.25, 48.75)],
    )

    command = build_clipper_command(request)

    payload = command[command.index("--compilation-anchor-ranges") + 1]
    assert json.loads(payload) == [[12.25, 48.75]]


def test_short_long_relevance_audit_requires_same_source_and_timestamp_overlap():
    import api

    source_url = "https://www.youtube.com/watch?v=abcDEF12345"
    short_candidate = ClipCandidate(
        index=1,
        start=120,
        end=160,
        duration=40,
        score=90,
        title="Pesan baik",
        reason="Utuh",
        text="Saling mengingatkan dengan lembut.",
    )
    long_candidate = short_candidate.model_copy(
        update={"index": 3, "start": 110, "end": 170, "duration": 60}
    )
    short_job = ClipJob(
        id="short-job",
        status="completed",
        request=ClipJobRequest(url=source_url),
        source_url=source_url,
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        candidates=[short_candidate],
    )
    long_job = ClipJob(
        id="long-job",
        status="completed",
        request=ClipJobRequest(url=source_url, clip_mode="highlight_5m"),
        source_url=source_url,
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        candidates=[long_candidate],
    )

    audit = api.auto_viral_short_long_relevance_audit(short_job, long_job)

    assert audit["passed"] is True
    assert audit["same_source"] is True
    assert audit["matched_short_count"] == 1


def test_build_clipper_command_enables_enhanced_edit_by_default():
    command = build_clipper_command(
        ClipJobRequest(source_file="/tmp/source.mp4", require_creative_commons=False)
    )

    assert "--no-enhanced-edit" not in command
    assert "--keep-running-text" not in command
    assert "--remove-running-text" not in command


def test_build_clipper_command_caps_short_render_at_growth_window():
    command = build_clipper_command(
        ClipJobRequest(
            source_file="/tmp/source.mp4",
            min_duration=35,
            max_duration=180,
        )
    )

    assert command[command.index("--max") + 1] == "180.0"


def test_build_clipper_command_can_disable_enhanced_edit():
    command = build_clipper_command(
        ClipJobRequest(
            source_file="/tmp/source.mp4",
            require_creative_commons=False,
            enhanced_edit=False,
        )
    )

    assert "--no-enhanced-edit" in command


def test_build_clipper_command_preserves_source_running_text_by_default():
    command = build_clipper_command(
        ClipJobRequest(
            source_file="/tmp/source.mp4",
            require_creative_commons=False,
            remove_running_text=False,
        )
    )

    assert "--keep-running-text" not in command
    assert "--remove-running-text" not in command


def test_build_clipper_command_enables_local_watermark_detection_by_default():
    command = build_clipper_command(
        ClipJobRequest(source_file="/tmp/source.mp4", require_creative_commons=False)
    )

    assert "--auto-blur-watermarks" in command


def test_build_clipper_command_can_disable_local_watermark_detection():
    command = build_clipper_command(
        ClipJobRequest(
            source_file="/tmp/source.mp4",
            require_creative_commons=False,
            auto_blur_watermarks=False,
        )
    )

    assert "--auto-blur-watermarks" not in command


def test_build_clipper_command_can_explicitly_remove_source_running_text():
    command = build_clipper_command(
        ClipJobRequest(
            source_file="/tmp/source.mp4",
            require_creative_commons=False,
            remove_running_text=True,
        )
    )

    assert "--remove-running-text" in command


def test_delete_all_jobs_removes_only_process_jobs_and_preserves_clips(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "finished" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"done")

    queued = ClipJob(
        id="queued-job",
        status="queued",
        request=ClipJobRequest(url="https://youtu.be/queued"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    failed = ClipJob(
        id="failed-job",
        status="failed",
        request=ClipJobRequest(url="https://youtu.be/failed"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name="clip_01.mp4",
                url="/outputs/finished/clips/clip_01.mp4",
                size_bytes=4,
            )
        ],
    )
    completed = ClipJob(
        id="completed-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/completed"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name="clip_01.mp4",
                url="/outputs/finished/clips/clip_01.mp4",
                size_bytes=4,
            )
        ],
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {queued.id: queued, failed.id: failed, completed.id: completed})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "job_secrets", {queued.id: "secret"})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "preserve_job_files_on_cancel", set())

    result = api.delete_all_jobs()

    assert result["status"] == "ok"
    assert result["removed_jobs"] == 2
    assert result["removed_outputs"] == 0
    assert api.jobs == {completed.id: completed}
    assert api.job_secrets == {}
    assert clip_path.exists()

    api.run_job(queued.id)
    assert queued.id not in api.cancelled_job_ids


def test_delete_job_allows_queued_job_that_is_not_running(monkeypatch, tmp_path):
    import api

    queued = ClipJob(
        id="queued-job",
        status="queued",
        request=ClipJobRequest(url="https://youtu.be/queued"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {queued.id: queued})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "job_secrets", {queued.id: "secret"})
    monkeypatch.setattr(api, "cancelled_job_ids", set())

    result = api.delete_job(queued.id)

    assert result["status"] == "ok"
    assert result["removed_jobs"] == 1
    assert queued.id not in api.jobs
    assert queued.id not in api.job_secrets


def test_delete_completed_job_rejects_live_upload_process(monkeypatch, tmp_path):
    import api

    completed = ClipJob(
        id="completed-uploading-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/uploading"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name="clip.mp4",
                url="/outputs/completed-uploading-job/clip.mp4",
                size_bytes=4,
            )
        ],
    )

    upload = SimpleNamespace(
        id="live-upload",
        status="running",
        updated_at="2026-01-01T00:00:00+00:00",
        upload_confirmed=False,
        profile_url=None,
        logs=[],
    )
    process = SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {completed.id: completed})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "youtube_upload_processes", {upload.id: process})
    monkeypatch.setattr(api, "tiktok_upload_processes", {})
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda _job_id: [upload])
    monkeypatch.setattr(api, "active_tiktok_uploads_for_job", lambda _job_id: [])

    with pytest.raises(api.HTTPException, match="upload nyata sedang aktif"):
        api.delete_job(completed.id)

    assert api.jobs[completed.id] == completed


def test_delete_completed_job_discards_empty_stale_upload(monkeypatch, tmp_path):
    import api

    completed = ClipJob(
        id="completed-stale-upload-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/stale"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    upload = SimpleNamespace(
        id="stale-empty-upload",
        status="running",
        updated_at="2026-01-01T00:00:00+00:00",
        upload_confirmed=False,
        profile_url=None,
        logs=[],
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube.json")
    monkeypatch.setattr(api, "jobs", {completed.id: completed})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "youtube_upload_processes", {})
    monkeypatch.setattr(api, "tiktok_upload_processes", {})
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda _job_id: [upload])
    monkeypatch.setattr(api, "active_tiktok_uploads_for_job", lambda _job_id: [])

    result = api.delete_job(completed.id)

    assert result["status"] == "ok"
    assert completed.id not in api.jobs
    assert upload.id not in api.youtube_uploads


def test_upload_media_duration_gate_uses_actual_mp4_duration(monkeypatch, tmp_path):
    import api

    clip_path = tmp_path / "broken-two-second-clip.mp4"
    clip_path.write_bytes(b"broken-render")
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 2.87)

    issue = api.upload_media_duration_issue(clip_path)

    assert issue is not None
    assert "aktual hanya 2.9 detik" in issue
    assert "minimum 25 detik" in issue


def test_upload_media_duration_gate_accepts_valid_short(monkeypatch, tmp_path):
    import api

    clip_path = tmp_path / "valid-short.mp4"
    clip_path.write_bytes(b"valid-render")
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 31.4)

    assert api.upload_media_duration_issue(clip_path) is None


def test_completed_job_gate_rejects_truncated_mp4_before_completed(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "job" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"x" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 2.866667)
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: {"duration": 30.0})

    issue = api.completed_clip_integrity_issue(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=58),
        [clip],
    )

    assert issue is not None
    assert "durasi aktual 2.867 detik" in issue
    assert "minimum produk 25.000 detik" in issue


def test_completed_job_gate_accepts_actual_duration_matching_sidecar(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "job" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"x" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 30.04)
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: {"duration": 30.0})

    issue = api.completed_clip_integrity_issue(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=58),
        [clip],
    )

    assert issue is None


def test_completed_job_gate_uses_authored_output_duration_instead_of_source_window(
    monkeypatch, tmp_path
):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "job" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"x" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 31.27)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "duration": 28.49,
            "source_duration_seconds": 28.49,
            "output_duration_seconds": 31.27,
            "quran_outro": {"enabled": True, "duration_seconds": 2.78},
        },
    )

    issue = api.completed_clip_integrity_issue(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=58),
        [clip],
    )

    assert issue is None


def test_completed_job_gate_allows_authored_outro_after_source_duration_limit(
    monkeypatch, tmp_path
):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "job" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"x" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 47.77)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "duration": 44.97,
            "source_duration_seconds": 44.97,
            "output_duration_seconds": 47.77,
            "quran_outro": {"enabled": True, "duration_seconds": 2.8},
        },
    )

    issue = api.completed_clip_integrity_issue(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=45),
        [clip],
    )

    assert issue is None


def test_completed_job_gate_allows_automatic_source_window_expansion(
    monkeypatch, tmp_path
):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "job" / "clips" / "clip_02.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"x" * 2048)
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/job/clips/clip_02.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 49.936)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "duration": 47.136,
            "source_duration_seconds": 47.136,
            "output_duration_seconds": 49.936,
            "quran_outro": {"enabled": True, "duration_seconds": 2.8},
        },
    )

    issue = api.completed_clip_integrity_issue(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=45),
        [clip],
    )

    assert issue is None


def test_completed_job_gate_salvages_valid_sibling_when_one_render_is_bad(
    monkeypatch, tmp_path
):
    import api

    outputs = tmp_path / "outputs"
    good_path = outputs / "job" / "clips" / "clip_01.mp4"
    bad_path = outputs / "job" / "clips" / "clip_02.mp4"
    good_path.parent.mkdir(parents=True)
    good_path.write_bytes(b"g" * 2048)
    bad_path.write_bytes(b"b" * 2048)
    good = ClipFile(
        name=good_path.name,
        url="/outputs/job/clips/clip_01.mp4",
        size_bytes=good_path.stat().st_size,
    )
    bad = ClipFile(
        name=bad_path.name,
        url="/outputs/job/clips/clip_02.mp4",
        size_bytes=bad_path.stat().st_size,
    )
    durations = {good_path.name: 31.27, bad_path.name: 2.0}
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(
        api,
        "media_duration_seconds",
        lambda path: durations[path.name],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "duration": 28.49,
            "source_duration_seconds": 28.49,
            "output_duration_seconds": 31.27,
        },
    )

    valid, rejected = api.partition_completed_clips_by_integrity(
        ClipJobRequest(url="https://youtu.be/test", min_duration=25, max_duration=45),
        [good, bad],
    )

    assert valid == [good]
    assert len(rejected) == 1
    assert rejected[0][0] == bad
    assert "durasi aktual 2.000 detik" in rejected[0][1]


def test_youtube_cdp_start_needed_detects_remote_debugging_error():
    assert youtube_cdp_start_needed(
        "Chrome remote debugging belum aktif. Jalur utama upload memakai Playwright storage-state"
    )
    assert youtube_cdp_start_needed("connect_over_cdp failed: ECONNREFUSED")
