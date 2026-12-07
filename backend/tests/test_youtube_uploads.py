import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

import api
from api import (
    ClipCandidate,
    ClipFile,
    ClipJob,
    ClipJobRequest,
    ClipRepairRequest,
    TikTokUploadJob,
    YouTubeUploadRequest,
    YouTubeUploadJob,
    append_youtube_chapters,
    audited_score_floor_short_for_automatic_upload,
    automatic_editorial_perspective_ready,
    automatic_source_risk_rebuild_request,
    best_youtube_clip_urls,
    build_youtube_restart_verification_command,
    build_youtube_upload_command,
    classify_long_form_playlist,
    clip_success_telegram_text,
    clip_requires_altered_content_disclosure,
    clip_automatic_repair_available,
    complete_youtube_description,
    content_shingle_similarity,
    default_youtube_description,
    default_youtube_tags,
    default_youtube_title,
    discover_clips,
    delete_completed_youtube_upload_clip,
    delete_youtube_upload,
    generate_youtube_description,
    generate_youtube_metadata,
    generated_channel_authenticity_issue,
    original_rebuild_upload_metadata_fallback,
    completed_upload_cleanup_after,
    create_youtube_upload_record,
    create_youtube_upload_batch_records,
    monitor_youtube_upload_process,
    normalized_generated_metadata,
    public_title_quality_issue,
    quarantine_queued_youtube_uploads_from_claimed_source,
    queue_claimed_clip_rebuild,
    repair_job_clip_context,
    reviewed_quality_only_short_for_private_upload,
    scheduled_short_playlist,
    scheduled_short_source_duplicate_issue,
    scheduled_score_floor_short_for_automatic_upload,
    short_has_selectable_cover_frame,
    retire_targeted_repair_source,
    youtube_monetization_preflight_issue,
    reviewed_automatic_rebuild_for_private_upload,
    source_risk_requires_automatic_rebuild,
    skip_targeted_repairs_for_claimed_clip,
    youtube_clip_claim_block,
    youtube_upload_metadata,
    youtube_source_attribution,
    youtube_growth_targets,
    youtube_metadata_provider_configs,
    youtube_auto_upload_count,
    youtube_public_daily_limit,
    youtube_public_min_gap_hours,
    youtube_recovery_short_max_seconds,
    youtube_public_cadence_issue,
    youtube_recent_publication_times,
    youtube_shorts_title,
    youtube_source_claim_block,
    youtube_uploads_with_queue_positions,
    verified_duplicate_for_upload,
    delete_all_job_clips,
    start_youtube_cdp_refresh_process,
    sync_youtube_cdp,
    youtube_final_visibility_from_logs,
    youtube_chapters_from_sidecar,
    youtube_cadence_safe_visibility,
    youtube_video_url_from_logs,
)
from youtube_uploader import (
    normalized_upload_metadata,
    studio_start_url,
    upload_title_quality_issue,
    youtube_shorts_title as uploader_youtube_shorts_title,
)


@pytest.fixture(autouse=True)
def isolate_openrouter_env(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    monkeypatch.delenv("YOUTUBE_CHANNEL_RECOVERY_MODE", raising=False)


@pytest.fixture(autouse=True)
def assume_content_review_is_complete(monkeypatch):
    """Keep transport, cadence, and metadata tests independent of editorial fixtures."""
    monkeypatch.setattr(api, "youtube_job_source_rights_issue", lambda *_: None)
    monkeypatch.setattr(api, "youtube_upload_content_issue", lambda *_: None)


def make_clip(index: int) -> ClipFile:
    return ClipFile(
        name=f"clip_{index:02d}.mp4",
        url=f"/outputs/demo/clips/clip_{index:02d}.mp4",
        size_bytes=1,
    )


def make_candidate(index: int, score: int) -> ClipCandidate:
    return ClipCandidate(
        index=index,
        start=0,
        end=10,
        duration=10,
        score=score,
        title=f"Clip {index}",
        reason="test",
        text="test",
    )


def test_clip_success_message_marks_below_target_short_as_manual_review():
    clip = make_clip(1).model_copy(update={"fyp_score": 79})
    job = ClipJob(
        id="job-review-fallback",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    message = clip_success_telegram_text(job)

    assert "review manual" in message
    assert "auto-upload batch YouTube ditahan" in message


def test_clip_success_message_marks_target_short_as_quality_ready():
    clip = make_clip(1).model_copy(update={"fyp_score": 87})
    job = ClipJob(
        id="job-quality-ready",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    assert "mencapai target skor prediksi" in clip_success_telegram_text(job)


def test_clip_success_message_keeps_unknown_short_score_in_manual_review():
    clip = make_clip(1).model_copy(update={"fyp_score": None})
    job = ClipJob(
        id="job-score-unknown",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    message = clip_success_telegram_text(job)

    assert "review manual" in message
    assert "mencapai target skor prediksi" not in message


def make_monetization_ready_url_request(**updates) -> ClipJobRequest:
    values = {
        "url": "https://youtu.be/source",
        "confirm_source_rights": True,
        "source_rights_evidence": "Izin tertulis audio visual diterima dari pemilik",
        "creator_perspective": (
            "Menurut saya konteks pembahasan ini penting agar penonton memahami dampaknya"
        ),
    }
    values.update(updates)
    return ClipJobRequest(**values)


def test_discover_clips_prefers_final_context_audit_over_stale_candidate_flag(
    tmp_path,
    monkeypatch,
):
    import api

    output_root = tmp_path / "outputs"
    clips_dir = output_root / "job" / "clips"
    clips_dir.mkdir(parents=True)
    video = clips_dir / "clip_01.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        json.dumps(
            {
                "religious_context_safe": True,
                "religious_context_integrity": {"safe_for_automatic_export": False},
                "religious_claim_review": {"recommended_decision": "reject_and_recut"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)

    clips = discover_clips(0, output_root)

    assert len(clips) == 1
    assert clips[0].religious_context_safe is False
    assert clips[0].context_recut_required is True


def test_discover_clips_exposes_virtual_production_team_handoff(tmp_path, monkeypatch):
    import api

    output_root = tmp_path / "outputs"
    clips_dir = output_root / "job" / "clips"
    clips_dir.mkdir(parents=True)
    video = clips_dir / "clip_01.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        json.dumps(
            {
                "production_team_handoff": {
                    "overall_status": "ready_for_private_human_review",
                    "roles": {
                        "content_researcher_curator": {
                            "hook_type": "contrast_or_reveal",
                            "peak_moment_seconds": 8.5,
                        },
                        "clipper_video_editor": {
                            "pacing": "dynamic",
                            "visual_accent": "story_punchline",
                            "surprise_treatment": "reaction_snap",
                        },
                        "distribution_specialist": {
                            "platforms": ["youtube_shorts", "tiktok", "instagram_reels"],
                        },
                        "quality_control_coordinator": {
                            "status": "ready_for_human_review",
                            "rights_basis": "user_supplied_file_requires_commercial_rights_confirmation",
                            "required_human_checks": ["verify_rights", "watch_final_render"],
                        },
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)

    clip = discover_clips(0, output_root)[0]

    assert clip.production_team_status == "ready_for_private_human_review"
    assert clip.production_research_brief == "Hook contrast_or_reveal · peak 8.5s"
    assert "reaction_snap" in (clip.production_editor_brief or "")
    assert "youtube shorts" in (clip.production_distribution_brief or "")
    assert clip.production_qc_checks == ["verify_rights", "watch_final_render"]


def test_repair_job_clip_context_queues_only_selected_clip_without_auto_upload(monkeypatch, tmp_path):
    import api

    output_root = tmp_path / "outputs"
    clip_path = output_root / "demo" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"rendered-clip")
    clip = make_clip(1).model_copy(update={"url": "/outputs/demo/clips/clip_01.mp4"})
    job = ClipJob(
        id="job-needs-recut",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="short",
            auto_upload_youtube=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "probe_media_duration", lambda _path: 35.0)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "score": 72,
            "duration": 35,
        },
    )
    started: list[str] = []

    class ImmediateThread:
        def __init__(self, *, target, args, daemon):
            self.args = args

        def start(self):
            started.append(self.args[0])

    monkeypatch.setattr(api.threading, "Thread", ImmediateThread)

    result = repair_job_clip_context(job.id, ClipRepairRequest(url=clip.url))

    assert result.id != job.id
    assert result.request.source_file == str(clip_path)
    assert result.request.url == job.request.url
    assert result.request.top == 1
    assert result.request.allow_reprocess_source is True
    assert result.request.enhanced_edit is True
    assert result.request.auto_upload_youtube is False
    assert result.repair_source_job_id == job.id
    assert result.repair_source_clip_url == clip.url
    assert any("TARGETED_CLIP_REPAIR_SOURCE_CLIP" in line for line in result.logs)
    assert started == [result.id]


def test_repair_job_clip_context_reuses_existing_repair(monkeypatch, tmp_path):
    import api

    output_root = tmp_path / "outputs"
    clip_path = output_root / "demo" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"rendered-clip")
    clip = make_clip(1).model_copy(update={"url": "/outputs/demo/clips/clip_01.mp4"})
    source_job = ClipJob(
        id="source-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source", clip_mode="short"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    existing = ClipJob(
        id="existing-repair",
        status="running",
        request=source_job.request.model_copy(update={"source_file": str(clip_path)}),
        created_at="2026-01-01T00:01:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        repair_source_job_id=source_job.id,
        repair_source_clip_url=clip.url,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job, existing.id: existing})
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda *_args: [])

    assert repair_job_clip_context(source_job.id, ClipRepairRequest(url=clip.url)).id == existing.id


def test_repair_job_clip_context_rejects_recursive_repair(monkeypatch):
    import api

    clip = make_clip(1)
    repair_result = ClipJob(
        id="repair-result",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source", clip_mode="short"),
        created_at="2026-01-01T00:01:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        clips=[clip],
        repair_source_job_id="original-job",
        repair_source_clip_url="/outputs/original/clips/clip.mp4",
    )
    monkeypatch.setattr(api, "jobs", {repair_result.id: repair_result})

    with pytest.raises(HTTPException) as exc_info:
        repair_job_clip_context(repair_result.id, ClipRepairRequest(url=clip.url))

    assert exc_info.value.status_code == 409
    assert "tidak boleh diproses ulang" in str(exc_info.value.detail)


def test_retire_targeted_repair_source_removes_obsolete_card_after_verified_repair(
    monkeypatch,
    tmp_path,
):
    import api

    output_root = tmp_path / "outputs"
    old_path = output_root / "source" / "clips" / "old.mp4"
    old_path.parent.mkdir(parents=True)
    old_path.write_bytes(b"old")
    old_clip = make_clip(1).model_copy(update={"url": "/outputs/source/clips/old.mp4"})
    new_clip = make_clip(2).model_copy(update={"url": "/outputs/repair/clips/new.mp4"})
    source_job = ClipJob(
        id="source",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[old_clip, make_clip(3)],
    )
    repair_job = ClipJob(
        id="repair",
        status="completed",
        request=source_job.request.model_copy(update={"source_file": str(old_path)}),
        created_at="2026-01-01T00:01:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        clips=[new_clip],
        repair_source_job_id=source_job.id,
        repair_source_clip_url=old_clip.url,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job, repair_job.id: repair_job})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_args: None)
    monkeypatch.setattr(api, "active_youtube_uploads_for_job", lambda *_args: [])

    assert retire_targeted_repair_source(repair_job) is True
    assert [clip.url for clip in api.jobs[source_job.id].clips] == [make_clip(3).url]
    assert not old_path.exists()
    assert "kartu klip lama sudah dipensiunkan" in api.jobs[repair_job.id].logs[-1]


def test_failed_targeted_repair_deletes_repair_and_original_source(monkeypatch, tmp_path):
    import api

    output_root = tmp_path / "outputs"
    original_path = output_root / "original" / "clips" / "original.mp4"
    repaired_path = output_root / "repair" / "clips" / "repair.mp4"
    original_path.parent.mkdir(parents=True)
    repaired_path.parent.mkdir(parents=True)
    original_path.write_bytes(b"original")
    repaired_path.write_bytes(b"redundant repair")
    original_clip = make_clip(1).model_copy(
        update={"url": "/outputs/original/clips/original.mp4"}
    )
    repaired_clip = make_clip(2).model_copy(
        update={"url": "/outputs/repair/clips/repair.mp4"}
    )
    source_job = ClipJob(
        id="original",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[original_clip],
    )
    repair_job = ClipJob(
        id="repair",
        status="completed",
        request=source_job.request.model_copy(update={"source_file": str(original_path)}),
        created_at="2026-01-01T00:01:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        clips=[repaired_clip],
        repair_source_job_id=source_job.id,
        repair_source_clip_url=original_clip.url,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job, repair_job.id: repair_job})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(
        api,
        "youtube_monetization_preflight_issue",
        lambda *_args: "alur Short belum lengkap",
    )

    assert retire_targeted_repair_source(repair_job) is False
    assert source_job.id not in api.jobs
    assert repair_job.id not in api.jobs
    assert not original_path.exists()
    assert not repaired_path.exists()


def test_failed_targeted_repair_worker_deletes_repair_and_original_source(
    monkeypatch,
    tmp_path,
):
    import api

    output_root = tmp_path / "outputs"
    original_path = output_root / "original" / "clips" / "original.mp4"
    repair_path = output_root / "repair" / "partial.tmp"
    original_path.parent.mkdir(parents=True)
    repair_path.parent.mkdir(parents=True)
    original_path.write_bytes(b"original")
    repair_path.write_bytes(b"partial")
    original_clip = make_clip(1).model_copy(
        update={"url": "/outputs/original/clips/original.mp4"}
    )
    source_job = ClipJob(
        id="original",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[original_clip],
    )
    repair_job = ClipJob(
        id="repair",
        status="failed",
        request=source_job.request.model_copy(update={"source_file": str(original_path)}),
        created_at="2026-01-01T00:01:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        clips=[],
        repair_source_job_id=source_job.id,
        repair_source_clip_url=original_clip.url,
        error="render gagal",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job, repair_job.id: repair_job})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)

    assert api.discard_failed_targeted_repair_job(repair_job.id, "render gagal") is True
    assert source_job.id not in api.jobs
    assert repair_job.id not in api.jobs
    assert not original_path.exists()
    assert not repair_path.exists()


def test_content_shingle_similarity_detects_template_copy_not_shared_topic_words():
    template = "Keputusan kecil itu mengubah arah perjalanan dan memaksa tokoh menerima konsekuensinya."

    assert content_shingle_similarity(template, template) == 1.0
    assert content_shingle_similarity(template, "Perjalanan lain membahas sejarah kota dan perubahan ekonomi.") < 0.2


def test_generated_channel_authenticity_rejects_near_duplicate_recent_upload(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_baru.mp4",
        url="/outputs/new/long_animate_baru.mp4",
        size_bytes=1,
    )
    job = ClipJob(
        id="new-job",
        status="completed",
        request=ClipJobRequest(clip_mode="original_rebuild"),
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:00:00+00:00",
        clips=[clip],
    )
    narrative = " ".join(
        [
            "Keputusan kecil mengubah arah perjalanan tokoh dan memaksanya menerima konsekuensi dengan jujur."
        ]
        * 8
    )
    current_text = (
        "Keputusan kecil mengubah arah perjalanan. "
        "Konsekuensi lebih penting daripada sensasi. "
        "Pilihan perlu dipertanggungjawabkan. "
        + narrative
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "production_model": "codex_original_rebuild_v1",
            "channel_authenticity_contract": {
                "human_creator_input_present": True,
                "generic_or_mass_produced_template_allowed": False,
                "editorial_angle": "Menilai konsekuensi keputusan kecil",
            },
            "hook": "Keputusan kecil mengubah arah perjalanan.",
            "pov": "Konsekuensi lebih penting daripada sensasi.",
            "core_message": "Pilihan perlu dipertanggungjawabkan.",
            "text": narrative,
        },
    )
    previous = YouTubeUploadJob(
        id="previous-upload",
        source_job_id="old-job",
        clip_url="/outputs/deleted/old.mp4",
        clip_name="old.mp4",
        status="completed",
        created_at="2026-08-29T00:00:00+00:00",
        updated_at="2026-08-29T00:05:00+00:00",
        title="Keputusan Kecil",
        description=current_text,
        video_url="https://www.youtube.com/watch?v=previous",
    )
    monkeypatch.setattr(api, "youtube_uploads", {previous.id: previous})

    issue = generated_channel_authenticity_issue(job, clip) or ""

    assert "terlalu mirip" in issue
    assert "previous-u" in issue


def test_claim_isolated_to_exact_clip_keeps_sibling_uploads_queued(monkeypatch, tmp_path):
    import api

    common = {
        "clip_name": "clip.mp4",
        "created_at": "2026-08-30T00:00:00+00:00",
        "updated_at": "2026-08-30T00:00:00+00:00",
        "title": "Test",
    }
    trigger = YouTubeUploadJob(
        **common,
        id="claim-trigger",
        source_job_id="claimed-source",
        clip_url="/outputs/claimed/clip_01.mp4",
        status="failed",
        clip_sha256="claimed-bytes",
        logs=["CLAIMED_UPLOAD_ABORTED: zero_active_claim_policy"],
    )
    same_source = YouTubeUploadJob(
        **common,
        id="same-source-queued",
        source_job_id="claimed-source",
        clip_url="/outputs/claimed/clip_02.mp4",
        status="queued",
    )
    other_source = YouTubeUploadJob(
        **common,
        id="other-source-queued",
        source_job_id="safe-source",
        clip_url="/outputs/safe/clip_01.mp4",
        status="queued",
    )
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {item.id: item for item in (trigger, same_source, other_source)},
    )

    quarantined = quarantine_queued_youtube_uploads_from_claimed_source(
        "claimed-source",
        trigger.id,
    )

    assert quarantined == 0
    assert api.youtube_uploads[same_source.id].status == "queued"
    assert api.youtube_uploads[same_source.id].error is None
    assert api.youtube_uploads[other_source.id].status == "queued"
    assert youtube_source_claim_block("claimed-source").id == trigger.id
    assert youtube_clip_claim_block("claimed-source", trigger.clip_url).id == trigger.id
    assert youtube_clip_claim_block(
        "claimed-source", trigger.clip_url, "claimed-bytes"
    ).id == trigger.id
    assert youtube_clip_claim_block(
        "claimed-source", trigger.clip_url, "new-render-bytes"
    ) is None
    assert youtube_clip_claim_block("claimed-source", same_source.clip_url) is None
    assert youtube_source_claim_block("safe-source") is None


def test_claim_stops_only_matching_targeted_repair(monkeypatch):
    import api

    request = ClipJobRequest(url="https://youtu.be/source", clip_mode="short")
    matching = ClipJob(
        id="matching-repair",
        status="queued",
        request=request,
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:00:00+00:00",
        repair_source_job_id="claimed-source",
        repair_source_clip_url="/outputs/claimed/clip_01.mp4",
    )
    sibling = matching.model_copy(
        update={
            "id": "sibling-repair",
            "repair_source_clip_url": "/outputs/claimed/clip_02.mp4",
        }
    )
    monkeypatch.setattr(api, "jobs", {matching.id: matching, sibling.id: sibling})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    stopped: list[str] = []
    monkeypatch.setattr(api, "cancel_process", lambda job_id: stopped.append(job_id) or False)

    skipped = skip_targeted_repairs_for_claimed_clip(
        "claimed-source",
        matching.repair_source_clip_url or "",
        "claim-upload",
    )

    assert skipped == 1
    assert api.jobs[matching.id].status == "cancelled"
    assert api.jobs[matching.id].progress_percent == 100
    assert "CLAIMED_CLIP_REPAIR_SKIPPED:claim-upload" in api.jobs[matching.id].logs
    assert api.jobs[sibling.id].status == "queued"
    assert stopped == [matching.id]


def test_verified_upload_stops_matching_targeted_repair(monkeypatch):
    import api

    request = ClipJobRequest(url="https://youtu.be/source", clip_mode="short")
    repair = ClipJob(
        id="obsolete-repair",
        status="queued",
        request=request,
        created_at="2026-10-20T00:00:00+00:00",
        updated_at="2026-10-20T00:00:00+00:00",
        repair_source_job_id="uploaded-source",
        repair_source_clip_url="/outputs/uploaded/clip_01.mp4",
    )
    monkeypatch.setattr(api, "jobs", {repair.id: repair})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    stopped: list[str] = []
    monkeypatch.setattr(api, "cancel_process", lambda job_id: stopped.append(job_id) or False)

    skipped = api.skip_targeted_repairs_for_verified_upload(
        "uploaded-source",
        repair.repair_source_clip_url or "",
        "verified-upload",
    )

    assert skipped == 1
    assert api.jobs[repair.id].status == "cancelled"
    assert "VERIFIED_UPLOAD_REPAIR_SKIPPED:verified-upload" in api.jobs[repair.id].logs
    assert stopped == [repair.id]


def test_claim_cleanup_deletes_local_clip_and_result_card(monkeypatch, tmp_path):
    import api

    output_root = tmp_path / "outputs"
    clip_path = output_root / "claimed" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"claimed-rendered-clip")
    clip = make_clip(1).model_copy(update={"url": "/outputs/claimed/clips/clip_01.mp4"})
    source_job = ClipJob(
        id="claimed-source",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source", clip_mode="short"),
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:00:00+00:00",
        clips=[clip],
    )
    claim = YouTubeUploadJob(
        id="claim-upload",
        source_job_id=source_job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        status="failed",
        created_at="2026-08-30T00:01:00+00:00",
        updated_at="2026-08-30T00:02:00+00:00",
        title="Claimed",
        logs=["CLAIMED_UPLOAD_ABORTED: zero_active_claim_policy"],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job})
    monkeypatch.setattr(api, "youtube_uploads", {claim.id: claim})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "claimed_clip_cleanup_scheduled", {claim.id})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setattr(api, "save_youtube_uploads_unlocked", lambda: None)

    api.claimed_clip_cleanup_worker(claim.id)

    assert source_job.id not in api.jobs
    assert not clip_path.exists()
    assert claim.id not in api.youtube_uploads
    assert claim.id not in api.claimed_clip_cleanup_scheduled


def test_restart_claim_text_is_terminal_only_for_cron_owned_job(monkeypatch):
    import api

    claim_error = (
        "Video pasca-restart belum terverifikasi; file lokal tetap aman dan tidak diupload ulang. "
        "YouTube Studio mendeteksi klaim Content ID/copyright pada clip ini. "
        "Upload dibatalkan sebelum aksi Simpan/Publikasikan agar channel tetap aman."
    )
    scheduled = api.AutoViralRun(
        id="restart-claim-cron",
        status="failed",
        trigger="schedule",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=api.AutoViralRequest(video_count=1),
        processed=[
            {
                "job_id": "short-job",
                "long_job_id": "cron-long-claimed",
                "status": "checkpoint_missing",
            }
        ],
    )
    cron_claim = YouTubeUploadJob(
        id="restart-cron-claim",
        source_job_id="cron-long-claimed",
        clip_url="/outputs/cron-long-claimed/clip.mp4",
        clip_name="clip.mp4",
        status="failed",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        title="Cron claimed",
        error=claim_error,
        logs=["USER_ERROR: YouTube Studio mendeteksi klaim Content ID/copyright pada clip ini."],
    )
    manual_claim = cron_claim.model_copy(
        update={"id": "restart-manual-claim", "source_job_id": "manual-job"}
    )
    negative_check = cron_claim.model_copy(
        update={
            "id": "restart-negative-check",
            "error": "Video pasca-restart belum terverifikasi.",
            "logs": ["Tidak ada klaim pada verifikasi akhir; Private tercentang."],
        }
    )
    monkeypatch.setattr(api, "auto_viral_runs", {scheduled.id: scheduled})

    assert api.youtube_upload_was_claimed(cron_claim) is True
    assert api.youtube_upload_was_claimed(manual_claim) is False
    assert api.youtube_upload_was_claimed(negative_check) is False


def test_claimed_clip_cannot_start_manual_repair(monkeypatch, tmp_path):
    import api

    output_root = tmp_path / "outputs"
    clip_path = output_root / "claimed" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"claimed-rendered-clip")
    clip = make_clip(1).model_copy(update={"url": "/outputs/claimed/clips/clip_01.mp4"})
    source_job = ClipJob(
        id="claimed-source",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source", clip_mode="short"),
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:00:00+00:00",
        clips=[clip],
    )
    claim = YouTubeUploadJob(
        id="claim-upload",
        source_job_id=source_job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        clip_sha256=hashlib.sha256(clip_path.read_bytes()).hexdigest(),
        status="failed",
        created_at="2026-08-30T00:01:00+00:00",
        updated_at="2026-08-30T00:02:00+00:00",
        title="Claimed",
        logs=["CLAIMED_UPLOAD_ABORTED: zero_active_claim_policy"],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {source_job.id: source_job})
    monkeypatch.setattr(api, "youtube_uploads", {claim.id: claim})
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: {})

    assert not api.completed_job_upload_retry_ready(
        [claim],
        source_job.id,
        clip.url,
        now=datetime(2026, 10, 20, tzinfo=timezone.utc),
    )
    assert api.pending_completed_job_upload_urls(
        source_job,
        [clip.url],
        platform="youtube",
    ) == []

    automatic_repairs: list[str] = []
    monkeypatch.setattr(
        api,
        "youtube_monetization_preflight_issue",
        lambda _job, _clip: "Render ulang dengan Perbaiki Otomatis",
    )
    monkeypatch.setattr(
        api,
        "repair_job_clip_context",
        lambda _job_id, _request: automatic_repairs.append(_job_id),
    )
    assert api.queue_completed_job_repair_once(source_job) is False
    assert automatic_repairs == []

    with pytest.raises(HTTPException) as exc_info:
        repair_job_clip_context(source_job.id, ClipRepairRequest(url=clip.url))

    assert exc_info.value.status_code == 409
    assert "dilewati" in str(exc_info.value.detail).casefold()
    assert "render ulang otomatis" in str(exc_info.value.detail).casefold()


def test_high_risk_cc_short_is_not_converted_to_source_wide_rebuild():
    request = ClipJobRequest(
        url="https://youtu.be/risky-source",
        clip_mode="short",
        top=4,
        auto_upload_youtube=True,
        ai_enabled=True,
        ai_base_url="http://localhost:11434/v1",
        ai_model="llama3.2-id:latest",
    )
    logs = [
        "Sumber ditolak sebelum download karena berisiko tinggi terkena Content ID: "
        "sumber terindikasi milik broadcaster/media/studio. Mode Clip Pendek dan Long Story "
        "tidak boleh memakai sumber ini. Sumber tidak akan diproses ulang sebagai rebuild seluruh job."
    ]

    assert not source_risk_requires_automatic_rebuild(logs)
    assert automatic_source_risk_rebuild_request(request) is None


def test_unrelated_clip_failure_is_not_automatically_rebuilt():
    request = ClipJobRequest(
        url="https://youtu.be/source",
        clip_mode="short",
        ai_enabled=True,
    )

    assert not source_risk_requires_automatic_rebuild(
        ["Tidak ada kandidat yang lolos target Short FYP 80."]
    )
    assert automatic_source_risk_rebuild_request(
        request.model_copy(update={"ai_enabled": False})
    ) is None


def test_actual_claim_does_not_queue_a_rebuild():
    assert not source_risk_requires_automatic_rebuild(
        ["YouTube Studio mendeteksi klaim Content ID/copyright pada clip ini."]
    )
    upload = YouTubeUploadJob(
        id="claimed-upload",
        source_job_id="source-job",
        clip_url="/outputs/source-job/clips/clip_02.mp4",
        clip_name="clip_02.mp4",
        status="failed",
        created_at="2026-08-30T00:06:00+00:00",
        updated_at="2026-08-30T00:07:00+00:00",
        title="Claimed",
    )
    replacement_id, message = queue_claimed_clip_rebuild(upload)

    assert replacement_id is None
    assert "sudah dihapus" in message


def test_best_youtube_clip_urls_uses_candidate_scores():
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[make_clip(1), make_clip(2), make_clip(3), make_clip(4)],
        candidates=[
            make_candidate(1, 70),
            make_candidate(2, 98),
            make_candidate(3, 85),
            make_candidate(4, 92),
        ],
    )

    assert best_youtube_clip_urls(job, 3) == [
        "/outputs/demo/clips/clip_02.mp4",
        "/outputs/demo/clips/clip_04.mp4",
        "/outputs/demo/clips/clip_03.mp4",
    ]


def test_public_cadence_blocks_second_upload_inside_six_hour_gap(monkeypatch):
    import api

    now = datetime(2026, 8, 29, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setenv("YOUTUBE_PUBLIC_DAILY_LIMIT", "2")
    monkeypatch.setenv("YOUTUBE_PUBLIC_MIN_GAP_HOURS", "6")
    monkeypatch.setattr(
        api,
        "youtube_recent_publication_times",
        lambda **_kwargs: [now - timedelta(hours=2)],
    )

    issue = youtube_public_cadence_issue(now)

    assert issue is not None
    assert "Slot public berikutnya" in issue


def test_public_cadence_blocks_after_two_publications_today(monkeypatch):
    import api

    now = datetime(2026, 8, 29, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setenv("YOUTUBE_PUBLIC_DAILY_LIMIT", "2")
    monkeypatch.setattr(
        api,
        "youtube_recent_publication_times",
        lambda **_kwargs: [now - timedelta(hours=9), now - timedelta(hours=1)],
    )

    issue = youtube_public_cadence_issue(now)

    assert issue is not None
    assert "2/2" in issue


def test_public_cadence_allows_slot_after_six_hours(monkeypatch):
    import api

    now = datetime(2026, 8, 29, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setenv("YOUTUBE_PUBLIC_DAILY_LIMIT", "2")
    monkeypatch.setenv("YOUTUBE_PUBLIC_MIN_GAP_HOURS", "6")
    monkeypatch.setattr(
        api,
        "youtube_recent_publication_times",
        lambda **_kwargs: [now - timedelta(hours=7)],
    )

    assert youtube_public_cadence_issue(now) is None


def test_closed_public_cadence_demotes_upload_to_private(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setattr(
        api,
        "youtube_public_cadence_issue",
        lambda **_kwargs: "Publikasi public hari ini sudah 3/3.",
    )

    visibility, issue = youtube_cadence_safe_visibility("public")

    assert visibility == "private"
    assert issue == "Publikasi public hari ini sudah 3/3."


def test_open_public_cadence_keeps_public_visibility(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setattr(
        api,
        "youtube_public_cadence_issue",
        lambda **_kwargs: None,
    )

    assert youtube_cadence_safe_visibility("public") == ("public", None)


def test_worker_hard_gate_demotes_stale_public_queue_to_private(monkeypatch, tmp_path):
    import api

    clip_path = tmp_path / "clip.mp4"
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="cadence-worker",
        source_job_id="job-cadence-worker",
        clip_url="/outputs/demo/clip.mp4",
        clip_name="clip.mp4",
        status="queued",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Cadence worker",
        visibility="public",
        clip_sha256="fingerprint",
    )
    completed_as_duplicate = []
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "output_path_from_url", lambda _url: clip_path)
    monkeypatch.setattr(
        api,
        "youtube_cadence_safe_visibility",
        lambda *_args, **_kwargs: ("private", "Jarak publikasi belum aman."),
    )
    monkeypatch.setattr(
        api,
        "verified_duplicate_for_upload",
        lambda *_args, **_kwargs: object(),
    )
    monkeypatch.setattr(
        api,
        "complete_youtube_upload_as_duplicate",
        lambda upload_id, *_args, **_kwargs: completed_as_duplicate.append(upload_id),
    )

    api.run_youtube_upload(upload.id)

    assert api.youtube_uploads[upload.id].visibility == "private"
    assert "Hard gate cadence" in " ".join(api.youtube_uploads[upload.id].logs)
    assert completed_as_duplicate == [upload.id]


def test_channel_recovery_profile_clamps_upload_volume_and_cadence(monkeypatch):
    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "true")
    monkeypatch.setenv("YOUTUBE_AUTO_UPLOAD_COUNT", "5")
    monkeypatch.setenv("YOUTUBE_PUBLIC_DAILY_LIMIT", "3")
    monkeypatch.setenv("YOUTUBE_PUBLIC_MIN_GAP_HOURS", "6")
    monkeypatch.setenv("YOUTUBE_RECOVERY_PUBLIC_MIN_GAP_HOURS", "20")
    monkeypatch.setenv("YOUTUBE_RECOVERY_SHORT_MAX_SECONDS", "60")

    assert youtube_auto_upload_count() == 1
    assert youtube_public_daily_limit() == 1
    assert youtube_public_min_gap_hours() == 20
    assert youtube_recovery_short_max_seconds() == 60


def test_public_cadence_honors_explicit_recovery_pause(monkeypatch):
    now = datetime(2026, 10, 6, 8, 45, tzinfo=timezone.utc)
    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setenv(
        "YOUTUBE_PUBLIC_PAUSE_UNTIL",
        "2026-10-08T15:45:00+07:00",
    )
    monkeypatch.setattr(
        "api.youtube_recent_publication_times",
        lambda **_kwargs: pytest.fail("remote activity should not be fetched during pause"),
    )

    issue = youtube_public_cadence_issue(now)

    assert issue is not None
    assert "08-10-2026 15:45" in issue


def test_channel_recovery_profile_locks_auto_campaign_to_one_niche(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "true")
    monkeypatch.setenv("YOUTUBE_RECOVERY_NICHE", "islamic_practical_life")
    request = api.AutoViralRequest(
        niche="auto",
        clips_per_video=4,
        min_duration=25,
        max_duration=180,
    )

    assert request.niche == "islamic_practical_life"
    assert request.clips_per_video == 1
    assert request.max_duration == 60


def test_recent_publications_deduplicates_local_upload_and_youtube_activity(monkeypatch):
    import api

    local = YouTubeUploadJob(
        id="upload-1",
        source_job_id="job-1",
        clip_url="/outputs/job-1/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at="2026-08-29T01:00:00+00:00",
        updated_at="2026-08-29T01:05:00+00:00",
        finished_at="2026-08-29T01:05:00+00:00",
        title="Test",
        visibility="public",
        video_url="https://www.youtube.com/watch?v=abc123",
    )
    monkeypatch.setattr(api, "youtube_uploads", {local.id: local})
    monkeypatch.setenv("YOUTUBE_TARGET_CHANNEL_ID", "channel-1")
    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "test-key")
    monkeypatch.setattr(
        api,
        "youtube_data_api_get",
        lambda *_args, **_kwargs: {
            "items": [
                {
                    "contentDetails": {"upload": {"videoId": "abc123"}},
                    "snippet": {"publishedAt": "2026-08-29T01:04:00Z"},
                }
            ]
        },
    )

    publications = youtube_recent_publication_times()

    assert publications == [datetime(2026, 8, 29, 1, 4, tzinfo=timezone.utc)]


def test_scheduled_short_source_duplicate_guard_blocks_second_job(monkeypatch):
    import api

    source = "https://www.youtube.com/watch?v=abcDEF12345"
    request = make_monetization_ready_url_request(
        url=source,
        clip_mode="short",
        scheduled_public_source_credit=True,
    )
    first = ClipJob(
        id="job-duplicate-first",
        status="completed",
        request=request,
        source_url=source,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    second = ClipJob(
        id="job-duplicate-second",
        status="completed",
        request=request,
        source_url=source,
        created_at="2026-01-02T00:00:00+00:00",
        updated_at="2026-01-02T00:00:00+00:00",
    )
    manual_second = ClipJob(
        id="job-duplicate-manual",
        status="completed",
        request=request.model_copy(
            update={"scheduled_public_source_credit": False}
        ),
        source_url=source,
        created_at="2026-01-03T00:00:00+00:00",
        updated_at="2026-01-03T00:00:00+00:00",
    )
    monkeypatch.setattr(
        api,
        "youtube_publication_inventory",
        lambda **_kwargs: [
            {
                "long": False,
                "source": source,
                "job_id": first.id,
                "status": "completed",
            }
        ],
    )

    assert scheduled_short_source_duplicate_issue(first) is None
    assert (
        "sudah memiliki video publik/terjadwal"
        in (scheduled_short_source_duplicate_issue(second) or "")
    )
    # A deliberate manual second angle on one source is not the same as a
    # scheduled re-upload of an already-published Short.
    assert scheduled_short_source_duplicate_issue(manual_second) is None


def test_automatic_upload_batch_skips_failed_preflight_instead_of_aborting(monkeypatch):
    import api

    job = ClipJob(
        id="job-filtered-batch",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[make_clip(1), make_clip(2), make_clip(3)],
        candidates=[
            make_candidate(1, 99),
            make_candidate(2, 95),
            make_candidate(3, 90),
        ],
    )
    monkeypatch.setitem(api.jobs, job.id, job)
    monkeypatch.setattr(
        api,
        "youtube_monetization_preflight_issue",
        lambda _job, clip: "ending menggantung" if clip.name == "clip_01.mp4" else None,
    )
    monkeypatch.setattr(
        api,
        "create_youtube_upload_record",
        lambda _job_id, request: YouTubeUploadJob(
            id=request.clip_url,
            source_job_id=job.id,
            clip_url=request.clip_url,
            clip_name=request.clip_url.rsplit("/", 1)[-1],
            status="queued",
            title="Test upload",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        ),
    )

    uploads = create_youtube_upload_batch_records(
        job.id,
        api.YouTubeBatchUploadRequest(best_count=2),
    )

    assert [upload.clip_url for upload in uploads] == [
        "/outputs/demo/clips/clip_02.mp4",
        "/outputs/demo/clips/clip_03.mp4",
    ]


def test_automatic_batch_queues_only_shorts_reaching_fyp_80(monkeypatch):
    import api

    weak = make_clip(1).model_copy(update={"fyp_score": 79})
    strong = make_clip(2).model_copy(update={"fyp_score": 86})
    job = ClipJob(
        id="job-fyp-80-batch",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[weak, strong],
        candidates=[make_candidate(1, 95), make_candidate(2, 90)],
    )
    monkeypatch.setitem(api.jobs, job.id, job)
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda _job, _clip: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_record",
        lambda _job_id, request: YouTubeUploadJob(
            id=request.clip_url,
            source_job_id=job.id,
            clip_url=request.clip_url,
            clip_name=request.clip_url.rsplit("/", 1)[-1],
            status="queued",
            title="Test upload",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        ),
    )

    uploads = create_youtube_upload_batch_records(
        job.id,
        api.YouTubeBatchUploadRequest(best_count=2),
    )

    assert [upload.clip_url for upload in uploads] == [strong.url]


def test_automatic_batch_uploads_every_scored_short_at_target_as_private(monkeypatch):
    import api

    weak = make_clip(1).model_copy(update={"fyp_score": 79})
    strong_a = make_clip(2).model_copy(update={"fyp_score": 81})
    strong_b = make_clip(3).model_copy(update={"fyp_score": 93})
    job = ClipJob(
        id="job-upload-all-fyp-80",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[weak, strong_a, strong_b],
        candidates=[
            make_candidate(1, 97),
            make_candidate(2, 95),
            make_candidate(3, 90),
        ],
    )
    created_requests = []
    monkeypatch.setenv("YOUTUBE_UPLOAD_ALL_ABOVE_FYP_TARGET", "true")
    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setitem(api.jobs, job.id, job)
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda _job, _clip: None)

    def create_upload(_job_id, request):
        created_requests.append(request)
        return YouTubeUploadJob(
            id=request.clip_url,
            source_job_id=job.id,
            clip_url=request.clip_url,
            clip_name=request.clip_url.rsplit("/", 1)[-1],
            status="queued",
            title="Test upload",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        )

    monkeypatch.setattr(api, "create_youtube_upload_record", create_upload)

    uploads = create_youtube_upload_batch_records(
        job.id,
        api.YouTubeBatchUploadRequest(best_count=1, visibility="public"),
    )

    assert [upload.clip_url for upload in uploads] == [strong_a.url, strong_b.url]
    assert {request.visibility for request in created_requests} == {"private"}


def test_automatic_batch_excludes_manual_review_quality_fallback(monkeypatch):
    import api

    manual_fallback = make_clip(1).model_copy(
        update={"fyp_score": 91, "growth_quality_gate_passed": False}
    )
    automatic = make_clip(2).model_copy(
        update={"fyp_score": 88, "growth_quality_gate_passed": True}
    )
    job = ClipJob(
        id="job-manual-fallback-batch",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[manual_fallback, automatic],
        candidates=[make_candidate(1, 99), make_candidate(2, 90)],
    )
    monkeypatch.setitem(api.jobs, job.id, job)
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda _job, _clip: None)
    monkeypatch.setattr(
        api,
        "create_youtube_upload_record",
        lambda _job_id, request: YouTubeUploadJob(
            id=request.clip_url,
            source_job_id=job.id,
            clip_url=request.clip_url,
            clip_name=request.clip_url.rsplit("/", 1)[-1],
            status="queued",
            title="Test upload",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        ),
    )

    uploads = create_youtube_upload_batch_records(
        job.id,
        api.YouTubeBatchUploadRequest(best_count=2),
    )

    assert [upload.clip_url for upload in uploads] == [automatic.url]


@pytest.mark.parametrize(
    ("clip_name", "expected_type"),
    [
        ("clip_01.mp4", "shorts"),
        ("highlight_5menit_hikmah.mp4", "long-form"),
        ("resume_cerita_10menit_hikmah.mp4", "long-form"),
    ],
)
def test_upload_command_marks_thumbnail_content_type(
    monkeypatch,
    tmp_path,
    clip_name,
    expected_type,
):
    import api

    video_path = tmp_path / clip_name
    thumbnail_path = tmp_path / f"{video_path.stem}_thumb.jpg"
    video_path.write_bytes(b"video")
    thumbnail_path.write_bytes(b"thumbnail")

    def fake_output_path(url):
        return thumbnail_path if str(url).endswith("_thumb.jpg") else video_path

    monkeypatch.setattr(api, "output_path_from_url", fake_output_path)
    monkeypatch.setattr(api, "prepare_limited_upload_file", lambda path, _limit: path)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 42.125)
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_profile_upload_allowed", lambda: False)

    upload = YouTubeUploadJob(
        id="upload-thumb",
        source_job_id="job-thumb",
        clip_url=f"/outputs/demo/{clip_name}",
        clip_name=clip_name,
        status="queued",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Judul",
        thumbnail_url=f"/outputs/demo/{video_path.stem}_thumb.jpg",
    )

    command = build_youtube_upload_command(upload)
    type_index = command.index("--thumbnail-content-type")

    assert command[type_index + 1] == expected_type
    duration_index = command.index("--media-duration-seconds")
    assert command[duration_index + 1] == "42.125"
    assert command[command.index("--thumbnail") + 1] == str(thumbnail_path)


def test_upload_command_marks_shorts_type_even_without_thumbnail(monkeypatch, tmp_path):
    import api

    video_path = tmp_path / "clip_01.mp4"
    video_path.write_bytes(b"video")
    monkeypatch.setattr(api, "output_path_from_url", lambda _url: video_path)
    monkeypatch.setattr(api, "prepare_limited_upload_file", lambda path, _limit: path)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 59.9)
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_profile_upload_allowed", lambda: False)
    upload = YouTubeUploadJob(
        id="upload-no-thumb",
        source_job_id="job-no-thumb",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Judul",
    )

    command = build_youtube_upload_command(upload)

    assert command[command.index("--thumbnail-content-type") + 1] == "shorts"
    assert command[command.index("--media-duration-seconds") + 1] == "59.900"


def test_upload_and_recovery_commands_keep_native_publish_schedule(monkeypatch, tmp_path):
    import api

    video_path = tmp_path / "clip_01.mp4"
    video_path.write_bytes(b"video")
    monkeypatch.setattr(api, "output_path_from_url", lambda _url: video_path)
    monkeypatch.setattr(api, "prepare_limited_upload_file", lambda path, _limit: path)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 40.0)
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_profile_upload_allowed", lambda: False)
    publish_at = "2026-11-03T00:00:00+00:00"
    upload = YouTubeUploadJob(
        id="upload-scheduled",
        source_job_id="job-scheduled",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-11-02T00:00:00+00:00",
        updated_at="2026-11-02T00:00:00+00:00",
        title="Judul kontekstual",
        visibility="public",
        publish_at=publish_at,
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
    )

    command = build_youtube_upload_command(upload)
    recovery = build_youtube_restart_verification_command(upload)

    assert command[command.index("--publish-at") + 1] == publish_at
    assert recovery[recovery.index("--publish-at") + 1] == publish_at


def test_next_native_schedule_uses_wib_slots_and_skips_reserved(monkeypatch):
    import api

    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setenv("YOUTUBE_SHORT_PUBLISH_SLOTS", "07:00,09:30,12:00")
    monkeypatch.setenv("YOUTUBE_SCHEDULE_MIN_LEAD_MINUTES", "30")
    monkeypatch.setenv("YOUTUBE_PUBLIC_MIN_GAP_HOURS", "2")
    monkeypatch.setenv("YOUTUBE_PUBLIC_DAILY_LIMIT", "7")
    monkeypatch.setattr(api, "youtube_recent_publication_times", lambda **_kwargs: [])
    now = datetime(2026, 11, 1, 22, 30, tzinfo=timezone.utc)  # 02 Nov 05:30 WIB
    reserved = {datetime(2026, 11, 2, 0, 0, tzinfo=timezone.utc)}  # 07:00 WIB

    slot = api.youtube_next_publish_slot(
        long_form=False,
        reserved=reserved,
        now=now,
    )

    assert slot == datetime(2026, 11, 2, 2, 30, tzinfo=timezone.utc)  # 09:30 WIB


def test_worker_rebases_schedule_that_is_too_close_before_recovery(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="rebase-scheduled-upload",
        source_job_id="job-rebase",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-11-02T00:00:00+00:00",
        updated_at="2026-11-02T00:00:00+00:00",
        title="Jadwal yang perlu dipindah",
        visibility="public",
        publish_at="2020-01-01T00:00:00+00:00",
    )
    replacement = datetime(2099, 1, 2, 0, 0, tzinfo=timezone.utc)
    observed = []
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "youtube_next_publish_slot", lambda **_kwargs: replacement)
    monkeypatch.setattr(api, "youtube_upload_needs_restart_verification", lambda _upload: True)
    monkeypatch.setattr(
        api,
        "run_youtube_restart_verification",
        lambda upload_id: observed.append(api.youtube_uploads[upload_id].publish_at),
    )

    api.run_youtube_upload(upload.id)

    assert observed == [replacement.isoformat()]
    assert any("dipindah otomatis" in line for line in api.youtube_uploads[upload.id].logs)


def test_worker_migrates_legacy_scheduled_public_queue_to_native_schedule(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="migrate-legacy-public-upload",
        source_job_id="job-legacy-schedule",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-11-02T00:00:00+00:00",
        updated_at="2026-11-02T00:00:00+00:00",
        title="Antrean otomatis lama",
        visibility="public",
    )
    replacement = datetime(2099, 1, 2, 0, 0, tzinfo=timezone.utc)
    observed = []
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "youtube_upload_belongs_to_scheduled_run", lambda _upload: True)
    monkeypatch.setattr(api, "youtube_next_publish_slot", lambda **_kwargs: replacement)
    monkeypatch.setattr(api, "youtube_upload_needs_restart_verification", lambda _upload: True)
    monkeypatch.setattr(
        api,
        "run_youtube_restart_verification",
        lambda upload_id: observed.append(api.youtube_uploads[upload_id].publish_at),
    )

    api.run_youtube_upload(upload.id)

    assert observed == [replacement.isoformat()]
    assert any("dimigrasikan" in line for line in api.youtube_uploads[upload.id].logs)


def test_restart_verification_command_preserves_assigned_video_url(monkeypatch):
    upload = YouTubeUploadJob(
        id="verify-known-video",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:01:00+00:00",
        title="Video baru #Shorts",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        tags=["Islam", "Shorts"],
        logs=["FINAL_VISIBILITY: private"],
    )
    monkeypatch.setenv("YOUTUBE_HEADLESS", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "false")

    command = build_youtube_restart_verification_command(upload)

    assert command[command.index("--video-url") + 1] == upload.video_url
    assert command[command.index("--content-type") + 1] == "shorts"
    assert command[command.index("--tags") + 1] == "Islam,Shorts"
    assert "--use-cdp" not in command


def test_restart_verification_reuses_active_cdp_browser(monkeypatch):
    import api

    upload = YouTubeUploadJob(
        id="verify-known-video-cdp",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/resume_cerita_5menit_demo.mp4",
        clip_name="resume_cerita_5menit_demo.mp4",
        status="queued",
        created_at="2026-10-26T00:00:00+00:00",
        updated_at="2026-10-26T00:01:00+00:00",
        title="Video long-form",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
    )
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "true")
    monkeypatch.setattr(api, "YOUTUBE_CDP_URL", "http://127.0.0.1:9333")

    command = build_youtube_restart_verification_command(upload)

    assert command[command.index("--use-cdp") + 1 :] == [
        "--cdp-url",
        "http://127.0.0.1:9333",
    ]


def test_load_repairs_completed_record_that_verified_the_wrong_video_row(monkeypatch, tmp_path):
    import api

    assigned_url = "https://www.youtube.com/watch?v=assigned123"
    wrong_url = "https://www.youtube.com/watch?v=public99999"
    upload = YouTubeUploadJob(
        id="false-content-row-match",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-08-30T00:00:00+00:00",
        updated_at="2026-08-30T00:02:00+00:00",
        started_at="2026-08-30T00:00:01+00:00",
        finished_at="2026-08-30T00:02:00+00:00",
        title="Draft yang harus dipulihkan",
        visibility="public",
        video_url=wrong_url,
        upload_confirmed=True,
        logs=[
            f"VIDEO_URL: {assigned_url}",
            "REMOTE_UPLOAD_CHECKPOINT: video-id YouTube sudah dikunci sebelum pengisian metadata lanjutan.",
            f"VIDEO_URL: {wrong_url}",
            "UPLOAD_CONFIRMED: video pasca-restart terverifikasi di YouTube Studio.",
        ],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    repaired = api.load_youtube_uploads()[upload.id]

    assert repaired.status == "queued"
    assert repaired.video_url == assigned_url
    assert repaired.upload_confirmed is False
    assert repaired.started_at is None
    assert repaired.finished_at is None
    assert repaired.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER


def test_upload_command_discloses_realistic_background_replacement(monkeypatch, tmp_path):
    import api

    video_path = tmp_path / "clip_01.mp4"
    video_path.write_bytes(b"video")
    monkeypatch.setattr(api, "output_path_from_url", lambda _url: video_path)
    monkeypatch.setattr(api, "prepare_limited_upload_file", lambda path, _limit: path)
    monkeypatch.setattr(api, "media_duration_seconds", lambda _path: 30.0)
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_profile_upload_allowed", lambda: False)
    upload = YouTubeUploadJob(
        id="upload-altered",
        source_job_id="job-altered",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Judul",
        altered_content=True,
    )

    assert "--altered-content" in build_youtube_upload_command(upload)


def test_story_resume_upload_requires_automatic_thumbnail(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    video_path = outputs / "job-resume" / "clips" / "resume_cerita_5menit_inti.mp4"
    video_path.parent.mkdir(parents=True)
    video_path.write_bytes(b"video")
    clip = ClipFile(
        name=video_path.name,
        url="/outputs/job-resume/clips/resume_cerita_5menit_inti.mp4",
        size_bytes=video_path.stat().st_size,
    )
    job = ClipJob(
        id="job-resume",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo", clip_mode="highlight_5m"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {})
    monkeypatch.setattr(api, "upload_media_duration_issue", lambda _path: None)

    with pytest.raises(HTTPException) as exc_info:
        create_youtube_upload_record(job.id, YouTubeUploadRequest(clip_url=clip.url))
    assert "Thumbnail otomatis" in str(exc_info.value.detail)


def test_best_youtube_clip_urls_falls_back_to_clip_order_without_scores():
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[make_clip(1), make_clip(2), make_clip(3), make_clip(4)],
    )

    assert best_youtube_clip_urls(job, 3) == [
        "/outputs/demo/clips/clip_01.mp4",
        "/outputs/demo/clips/clip_02.mp4",
        "/outputs/demo/clips/clip_03.mp4",
    ]


@pytest.mark.parametrize(
    ("story", "expected"),
    [
        ("Kisah horor sopir melihat penumpang gaib di Jalan Sumatera", "Horor"),
        ("Legenda asal usul Putri dari kerajaan lama", "Legenda"),
        ("Cerita rakyat tentang kancil yang diwariskan turun-temurun", "Cerita Rakyat"),
        ("Perjalanan seorang anak menemukan kampung kelahirannya", "Cerita Rakyat"),
    ],
)
def test_long_form_playlist_is_classified_without_user_ui(story, expected):
    assert classify_long_form_playlist(story) == expected


@pytest.mark.parametrize(
    ("story", "expected"),
    [
        ("Ustadz menjelaskan sedekah dan iman", "Islam"),
        ("Kak Yuta menyelamatkan Mio di Roblox", "Gaming"),
        ("Kisah horor di rumah kosong", "Horor"),
        ("Suami bangkit setelah kehilangan pekerjaan", "Inspiratif"),
    ],
)
def test_scheduled_short_playlist_only_uses_islam_for_islamic_clips(story, expected):
    assert scheduled_short_playlist(story) == expected


def test_youtube_growth_targets_ignore_stale_short_sidecar_target():
    clip = make_clip(1).model_copy(
        update={"growth_target_views": 5000, "growth_target_subscribers": 5}
    )
    job = ClipJob(
        id="job-short-target",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", clip_mode="short"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    assert youtube_growth_targets(job, clip) == (20000, 20)


def test_youtube_growth_targets_keep_long_form_baseline_separate():
    clip = ClipFile(
        name="resume_cerita_5menit_inti.mp4",
        url="/outputs/demo/clips/resume_cerita_5menit_inti.mp4",
        size_bytes=1,
        growth_target_views=20000,
        growth_target_subscribers=99,
    )
    job = ClipJob(
        id="job-long-target",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", clip_mode="highlight_5m"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    assert youtube_growth_targets(job, clip) == (5000, 20)


def test_saved_upload_model_migrates_stale_targets_by_format():
    short = YouTubeUploadJob(
        id="saved-short",
        source_job_id="job-short",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Short",
        growth_target_views=5000,
        growth_target_subscribers=5,
    )
    long_form = short.model_copy(
        update={
            "id": "saved-long",
            "clip_name": "resume_cerita_5menit_inti.mp4",
            "growth_target_views": 20000,
            "growth_target_subscribers": 99,
        }
    )
    # model_copy intentionally skips validation, mirroring a raw persisted payload below.
    long_form = YouTubeUploadJob(**long_form.model_dump())

    assert (short.growth_target_views, short.growth_target_subscribers) == (20000, 20)
    assert (long_form.growth_target_views, long_form.growth_target_subscribers) == (5000, 20)


def test_saved_clip_model_migrates_stale_targets_by_format():
    short = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        growth_target_views=20000,
        growth_target_subscribers=5,
    )
    long_form = ClipFile(
        name="resume_cerita_5menit_inti.mp4",
        url="/outputs/demo/clips/resume_cerita_5menit_inti.mp4",
        size_bytes=1,
        growth_target_views=50000,
        growth_target_subscribers=99,
    )

    assert (short.growth_target_views, short.growth_target_subscribers) == (20000, 20)
    assert (long_form.growth_target_views, long_form.growth_target_subscribers) == (5000, 20)


def test_queue_positions_follow_oldest_queued_first():
    uploads = [
        YouTubeUploadJob(
            id="queued-2",
            source_job_id="job-1",
            clip_url="/outputs/demo/clips/clip_02.mp4",
            clip_name="clip_02.mp4",
            status="queued",
            created_at="2026-01-01T00:00:02+00:00",
            updated_at="2026-01-01T00:00:02+00:00",
            title="Second",
        ),
        YouTubeUploadJob(
            id="running",
            source_job_id="job-1",
            clip_url="/outputs/demo/clips/clip_00.mp4",
            clip_name="clip_00.mp4",
            status="running",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
            title="Running",
        ),
        YouTubeUploadJob(
            id="queued-1",
            source_job_id="job-1",
            clip_url="/outputs/demo/clips/clip_01.mp4",
            clip_name="clip_01.mp4",
            status="queued",
            created_at="2026-01-01T00:00:01+00:00",
            updated_at="2026-01-01T00:00:01+00:00",
            title="First",
        ),
    ]

    positioned = {upload.id: upload for upload in youtube_uploads_with_queue_positions(uploads)}

    assert positioned["queued-1"].queue_position == 1
    assert positioned["queued-1"].queue_total == 2
    assert positioned["queued-2"].queue_position == 2
    assert positioned["queued-2"].queue_total == 2
    assert positioned["running"].queue_position is None


def test_youtube_cleanup_countdown_uses_backend_clock():
    now = datetime.now(timezone.utc)
    upload = YouTubeUploadJob(
        id="cleanup",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at=now.isoformat(),
        updated_at=now.isoformat(),
        finished_at=now.isoformat(),
        title="Cleanup",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        clip_delete_after=(now + timedelta(seconds=30)).isoformat(),
    )

    positioned = youtube_uploads_with_queue_positions([upload])[0]

    assert positioned.backend_now is not None
    assert positioned.clip_delete_remaining_seconds is not None
    assert 29 <= positioned.clip_delete_remaining_seconds <= 30


def test_identical_completed_clip_is_not_uploaded_again(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "new-job" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"same-video-content")
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/new-job/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    job = ClipJob(
        id="new-job",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/new"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    fingerprint = api.file_sha256(clip_path)
    completed = YouTubeUploadJob(
        id="already-uploaded",
        source_job_id="old-job",
        clip_url="/outputs/old-job/clips/clip_09.mp4",
        clip_name="clip_09.mp4",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        finished_at="2026-01-01T00:01:00+00:00",
        title="Already uploaded",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
        clip_sha256=fingerprint,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {completed.id: completed})
    monkeypatch.setattr(api, "upload_media_duration_issue", lambda _path: None)
    monkeypatch.setattr(
        api,
        "generate_youtube_metadata",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("metadata generation must be skipped for a verified duplicate")
        ),
    )

    reused = create_youtube_upload_record(
        job.id,
        YouTubeUploadRequest(clip_url=clip.url),
    )

    assert reused.status == "completed"
    assert reused.video_url == completed.video_url
    assert reused.source_job_id == job.id
    assert reused.clip_url == clip.url
    assert reused.clip_delete_after is None
    assert "Upload dilewati" in reused.logs[0]
    assert "TikTok" in reused.logs[-1]


def test_failed_upload_with_assigned_video_id_is_reused_for_safe_verification(
    monkeypatch,
    tmp_path,
):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "remote-checkpoint" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"same-upload-content")
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/remote-checkpoint/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    job = ClipJob(
        id="remote-checkpoint",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-10-22T00:00:00+00:00",
        updated_at="2026-10-22T00:00:00+00:00",
        clips=[clip],
    )
    failed = YouTubeUploadJob(
        id="first-and-only-local-upload",
        source_job_id=job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        status="failed",
        created_at="2026-10-22T00:01:00+00:00",
        updated_at="2026-10-22T00:02:00+00:00",
        finished_at="2026-10-22T00:02:00+00:00",
        title="Remote draft already exists",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        clip_sha256=api.file_sha256(clip_path),
        logs=[
            "Video dipilih: clip_01.mp4",
            "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
            "USER_ERROR: metadata gagal",
        ],
        error="metadata gagal setelah draft dibuat",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {failed.id: failed})
    monkeypatch.setattr(api, "upload_media_duration_issue", lambda _path: None)
    monkeypatch.setattr(
        api,
        "generate_youtube_metadata",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("remote checkpoint must bypass a second upload record")
        ),
    )

    recovered = create_youtube_upload_record(
        job.id,
        YouTubeUploadRequest(clip_url=clip.url),
    )

    assert recovered.id == failed.id
    assert recovered.status == "queued"
    assert recovered.video_url == failed.video_url
    assert api.YOUTUBE_RESTART_VERIFY_MARKER in recovered.logs
    assert "tanpa upload ulang" in recovered.logs[-1]
    assert api.youtube_upload_needs_restart_verification(recovered) is True


def test_legacy_failed_file_selection_blocks_a_second_remote_draft(monkeypatch):
    import api

    failed = YouTubeUploadJob(
        id="legacy-draft-without-captured-id",
        source_job_id="job-legacy",
        clip_url="/outputs/job-legacy/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="failed",
        created_at="2026-10-22T00:01:00+00:00",
        updated_at="2026-10-22T00:02:00+00:00",
        finished_at="2026-10-22T00:02:00+00:00",
        title="Legacy draft",
        clip_sha256="same-fingerprint",
        logs=["Video dipilih: clip_01.mp4", "USER_ERROR: tag gagal"],
        error="tag gagal setelah file dipilih",
    )
    monkeypatch.setattr(api, "youtube_uploads", {failed.id: failed})

    assert api.recoverable_failed_youtube_upload(
        failed.source_job_id,
        failed.clip_url,
    ) is failed
    assert api.reusable_youtube_upload(
        failed.source_job_id,
        failed.clip_url,
        failed.clip_sha256 or "",
    ) is failed


def test_verified_missing_remote_draft_releases_old_file_selection(monkeypatch):
    import api

    stale = YouTubeUploadJob(
        id="stale-file-selection",
        source_job_id="job-missing-remote",
        clip_url="/outputs/job-missing-remote/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="failed",
        created_at="2026-10-22T00:01:00+00:00",
        updated_at="2026-10-22T00:02:00+00:00",
        finished_at="2026-10-22T00:02:00+00:00",
        title="Stale upload draft",
        clip_sha256="same-fingerprint",
        logs=["Video dipilih: clip_01.mp4", "USER_ERROR: metadata gagal"],
        error="metadata gagal setelah file dipilih",
    )
    verified_missing = stale.model_copy(
        update={
            "id": "content-check-found-nothing",
            "created_at": "2026-10-22T00:03:00+00:00",
            "updated_at": "2026-10-22T00:04:00+00:00",
            "finished_at": "2026-10-22T00:04:00+00:00",
            "logs": [
                *stale.logs,
                api.YOUTUBE_RESTART_VERIFY_MARKER,
                "USER_ERROR: Video yang sudah difinalkan belum dapat diverifikasi di YouTube Studio; file lokal dipertahankan.",
            ],
            "error": (
                "Video pasca-restart belum terverifikasi; file lokal tetap aman dan tidak diupload ulang. "
                "Video yang sudah difinalkan belum dapat diverifikasi di YouTube Studio; file lokal dipertahankan."
            ),
        }
    )
    monkeypatch.setattr(
        api,
        "youtube_uploads",
        {stale.id: stale, verified_missing.id: verified_missing},
    )

    assert api.youtube_restart_verification_released(verified_missing) is True
    assert api.recoverable_failed_youtube_upload(stale.source_job_id, stale.clip_url) is None
    assert api.reusable_youtube_upload(
        stale.source_job_id,
        stale.clip_url,
        stale.clip_sha256 or "",
    ) is None


def test_active_upload_wins_over_older_recoverable_failure(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "single-owner" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"single-owner-content")
    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/single-owner/clips/clip_01.mp4",
        size_bytes=clip_path.stat().st_size,
    )
    job = ClipJob(
        id="single-owner",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-10-22T00:00:00+00:00",
        updated_at="2026-10-22T00:00:00+00:00",
        clips=[clip],
    )
    failed = YouTubeUploadJob(
        id="older-failed-draft",
        source_job_id=job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        status="failed",
        created_at="2026-10-22T00:01:00+00:00",
        updated_at="2026-10-22T00:02:00+00:00",
        finished_at="2026-10-22T00:02:00+00:00",
        title="Older failed draft",
        clip_sha256=api.file_sha256(clip_path),
        logs=["Video dipilih: clip_01.mp4", "USER_ERROR: metadata gagal"],
        error="metadata gagal setelah file dipilih",
    )
    active = failed.model_copy(
        update={
            "id": "current-active-upload",
            "status": "queued",
            "created_at": "2026-10-22T00:03:00+00:00",
            "updated_at": "2026-10-22T00:03:00+00:00",
            "finished_at": None,
            "title": "Current active upload",
            "error": None,
        }
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {failed.id: failed, active.id: active})
    monkeypatch.setattr(api, "upload_media_duration_issue", lambda _path: None)

    selected = create_youtube_upload_record(
        job.id,
        YouTubeUploadRequest(clip_url=clip.url),
    )

    assert selected.id == active.id
    assert api.youtube_uploads[failed.id].status == "failed"


def test_worker_preflight_detects_duplicate_already_in_queue_history(monkeypatch):
    import api

    completed = YouTubeUploadJob(
        id="completed",
        source_job_id="job-old",
        clip_url="/outputs/old/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        title="Uploaded",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
        clip_sha256="abc123",
    )
    queued = YouTubeUploadJob(
        id="queued",
        source_job_id="job-new",
        clip_url="/outputs/new/clip.mp4",
        clip_name="clip.mp4",
        status="queued",
        created_at="2026-01-01T00:02:00+00:00",
        updated_at="2026-01-01T00:02:00+00:00",
        title="Duplicate",
        clip_sha256="abc123",
    )
    monkeypatch.setattr(api, "youtube_uploads", {completed.id: completed, queued.id: queued})

    duplicate = verified_duplicate_for_upload(queued, "abc123")

    assert duplicate is not None
    assert duplicate.id == completed.id
    assert duplicate.video_url == completed.video_url


def test_delete_all_job_clips_waits_for_active_youtube_upload(monkeypatch, tmp_path):
    import api
    import pytest
    from fastapi import HTTPException

    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[make_clip(1)],
    )
    upload = YouTubeUploadJob(
        id="upload-1",
        source_job_id=job.id,
        clip_url=job.clips[0].url,
        clip_name=job.clips[0].name,
        status="queued",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        title="Clip 1",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "job_processes", {})

    with pytest.raises(HTTPException) as error:
        delete_all_job_clips(job.id)

    assert error.value.status_code == 409
    assert "upload YouTube aktif" in str(error.value.detail)


def test_normalized_upload_metadata_recovers_when_title_is_description(tmp_path):
    video = tmp_path / "clip_01_tuh-sekarang-kalau-bapak-ya.mp4"
    video.write_bytes(b"x")
    video.with_suffix(".json").write_text(
        '{"title": "Tuh Sekarang Kalau Bapak Ya"}',
        encoding="utf-8",
    )

    title, description = normalized_upload_metadata(
        video,
        "Sumber: https://www.youtube.com/watch?v=demo\n\nChannel sumber: Titik Ilmu\n\n#islam #shorts #ryuundy",
        "",
    )

    assert title == "Tuh Sekarang Kalau Bapak Ya #Shorts"
    assert description.startswith("Sumber: https://www.youtube.com/watch?v=demo")


def test_normalized_upload_metadata_uses_filename_when_sidecar_missing(tmp_path):
    video = tmp_path / "clip_02_ini-judul-dari-file.mp4"
    video.write_bytes(b"x")

    title, description = normalized_upload_metadata(
        video,
        "Sumber: https://www.youtube.com/watch?v=demo #islam #shorts #ryuundy",
        "Deskripsi benar dari @ryuundyofficial",
    )

    assert title == "Ini Judul Dari File #Shorts"
    assert description == "Deskripsi benar dari @ryuundy.studio"


def test_studio_start_url_uses_channel_dashboard():
    assert studio_start_url(
        "https://studio.youtube.com/channel/UCAOZF9Qzj6DYoXKtLnP4UUQ/videos/short?filter=%5B%5D"
    ) == "https://studio.youtube.com/channel/UCAOZF9Qzj6DYoXKtLnP4UUQ"


def test_youtube_video_url_from_logs_accepts_shorts_links():
    assert youtube_video_url_from_logs(["VIDEO_URL: https://youtube.com/shorts/abcDEF12345?feature=share"]) == (
        "https://www.youtube.com/watch?v=abcDEF12345"
    )


def test_youtube_final_visibility_from_logs_prefers_latest_verified_value():
    assert youtube_final_visibility_from_logs(
        ["FINAL_VISIBILITY: public", "FINAL_VISIBILITY: private"]
    ) == "private"


def test_long_form_description_gets_valid_manual_chapters(monkeypatch):
    import api

    clip = ClipFile(
        name="resume_cerita_5menit_inti.mp4",
        url="/outputs/demo/resume_cerita_5menit_inti.mp4",
        size_bytes=1,
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "landscape_compilation",
            "parts": [
                {"duration": 42, "title": "Jawaban yang Paling Penting"},
                {"duration": 58, "title": "Mengapa Masalah Ini Terjadi"},
                {"duration": 55, "title": "Langkah Praktis Memperbaikinya"},
                {"duration": 50, "title": "Kesimpulan dan Hikmah"},
            ],
        },
    )

    chapters = youtube_chapters_from_sidecar(clip)
    description = append_youtube_chapters("Ringkasan video.", clip)

    assert chapters == [
        "00:00 Jawaban yang Paling Penting",
        "00:42 Mengapa Masalah Ini Terjadi",
        "01:40 Langkah Praktis Memperbaikinya",
        "02:35 Kesimpulan dan Hikmah",
    ]
    assert "BAB VIDEO:\n" in description
    assert description.endswith("02:35 Kesimpulan dan Hikmah")


def test_long_story_quality_gate_blocks_automatic_upload(monkeypatch):
    import api

    clip = ClipFile(
        name="resume_cerita_5menit_inti.mp4",
        url="/outputs/demo/resume_cerita_5menit_inti.mp4",
        size_bytes=1,
    )
    job = ClipJob(
        id="job-long-story-gate",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/source.mp4", clip_mode="highlight_5m"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "production_model": "codex_long_story_director",
            "story_director": {"quality_gate_passed": False},
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "quality gate Long Story" in issue
    assert "tiga beat unik" in issue


def test_long_animate_preflight_requires_rights_and_working_voice(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_langkah-kecil.mp4",
        url="/outputs/demo/long_animate_langkah-kecil.mp4",
        size_bytes=1,
    )
    job = ClipJob(
        id="job-long-animate-gate",
        status="completed",
        request=ClipJobRequest(
            clip_mode="long_animate",
            script_text="Naskah orisinal yang cukup panjang untuk menghasilkan beberapa scene bermakna dan alur cerita yang utuh.",
            confirm_long_animate_rights=False,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "production_model": "codex_scene_cinema_v2",
            "one_k_long_form_readiness": {"quality_gate_passed": True},
            "story_arc": [
                {"voice_provider": "edge_neural"},
                {"voice_provider": "edge_neural"},
                {"voice_provider": "edge_neural"},
            ],
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "izin komersial provider" in issue


def test_original_rebuild_preflight_rejects_source_media_leak(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_bangun-ulang.mp4",
        url="/outputs/demo/long_animate_bangun-ulang.mp4",
        size_bytes=1,
    )
    job = ClipJob(
        id="job-original-rebuild-gate",
        status="completed",
        request=ClipJobRequest(
            source_file="/tmp/source.mp4",
            clip_mode="original_rebuild",
            confirm_source_rights=True,
            confirm_long_animate_rights=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "production_model": "codex_original_rebuild_v1",
            "growth_readiness": {"quality_gate_passed": True},
            "story_arc": [
                {"voice_provider": "edge_neural"},
                {"voice_provider": "edge_neural"},
                {"voice_provider": "edge_neural"},
            ],
            "final_qc": {"passed": True},
            "cold_open_contract": {"quality_gate_passed": True},
            "altered_content_disclosure_required": True,
            "synthetic_content": {"ai_or_procedural_images": True},
            "asset_license_ledger": {
                "complete": True,
                "entries": [
                    {"asset_class": name, "commercial_use_basis": "provider_terms", "proof_reference": "terms checked"}
                    for name in ("source", "script", "visuals", "voice", "music")
                ],
            },
            "original_rebuild": {
                "source_audio_in_output": False,
                "source_video_in_output": True,
                "source_voice_cloned": False,
                "human_factual_review_required": True,
                "longest_verbatim_token_run": 3,
                "maximum_verbatim_token_run": 10,
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "kontrak Original Rebuild" in issue


def test_long_animate_v2_preflight_requires_final_qc_and_cold_open_contract(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_kontrak-hook.mp4",
        url="/outputs/demo/long_animate_kontrak-hook.mp4",
        size_bytes=1,
    )
    job = ClipJob(
        id="job-long-animate-v2-contract",
        status="completed",
        request=ClipJobRequest(
            clip_mode="long_animate",
            script_text="Naskah orisinal dengan cold-open, perkembangan, dan payoff yang lengkap untuk pengujian quality gate.",
            confirm_long_animate_rights=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    base_sidecar = {
        "production_model": "codex_scene_cinema_v2",
        "growth_readiness": {"quality_gate_passed": True},
        "altered_content_disclosure_required": True,
        "synthetic_content": {"ai_or_procedural_images": True},
        "asset_license_ledger": {
            "complete": True,
            "entries": [
                {"asset_class": name, "commercial_use_basis": "provider_terms", "proof_reference": "terms checked"}
                for name in ("script", "visuals", "voice", "music")
            ],
        },
        "story_arc": [
            {"voice_provider": "edge_neural"},
            {"voice_provider": "edge_neural"},
            {"voice_provider": "edge_neural"},
        ],
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: base_sidecar)

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "quality gate scene" in issue

    complete_contract = {
        **base_sidecar,
        "final_qc": {"passed": True},
        "cold_open_contract": {"quality_gate_passed": True},
        "altered_content_disclosure_required": True,
        "synthetic_content": {"ai_or_procedural_images": True},
        "asset_license_ledger": {
            "complete": True,
            "entries": [
                {"asset_class": name, "commercial_use_basis": "provider_terms", "proof_reference": "terms checked"}
                for name in ("script", "visuals", "voice", "music")
            ],
        },
        "channel_authenticity_contract": {
            "human_creator_input_present": True,
            "generic_or_mass_produced_template_allowed": False,
            "editorial_angle": "Sudut cerita yang unik",
        },
        "hook": "Sebuah keputusan kecil mengubah arah perjalanan tokoh utama.",
        "pov": "Kisah ini menilai keberanian melalui konsekuensi pilihan.",
        "core_message": "Perubahan bermakna datang dari keputusan yang dipertanggungjawabkan.",
        "text": " ".join(["Narasi orisinal berkembang melalui konflik pilihan dan konsekuensi yang berbeda."] * 8),
    }
    monkeypatch.setattr(api, "youtube_uploads", {})
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: complete_contract)

    issue_after_contract = youtube_monetization_preflight_issue(job, clip) or ""

    assert "quality gate scene" not in issue_after_contract


def test_completed_upload_cleanup_delay_defaults_to_thirty_seconds(monkeypatch):
    monkeypatch.delenv("YOUTUBE_DELETE_UPLOADED_CLIP_DELAY_SECONDS", raising=False)

    delete_after = completed_upload_cleanup_after("2026-01-01T00:00:00+00:00")

    assert delete_after == "2026-01-01T00:00:30+00:00"


def test_completed_upload_cleanup_deletes_real_file_and_updates_job(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_dir = outputs / "demo" / "clips"
    clip_dir.mkdir(parents=True)
    clip_one = make_clip(1)
    clip_two = make_clip(2)
    clip_one_path = clip_dir / clip_one.name
    clip_two_path = clip_dir / clip_two.name
    clip_one_path.write_bytes(b"video")
    clip_two_path.write_bytes(b"keep")
    clip_one_path.with_name("clip_01_thumb.jpg").write_bytes(b"thumbnail")
    clip_one_path.with_suffix(".json").write_text('{"title": "Uploaded"}', encoding="utf-8")
    clip_one_path.with_name("clip_01_caption.txt").write_text("caption", encoding="utf-8")
    clip_one_path.with_suffix(".srt").write_text("subtitle", encoding="utf-8")
    clip_one_path.with_name("clip_01.dynamic.ass").write_text("dynamic", encoding="utf-8")

    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip_one, clip_two],
    )
    upload = YouTubeUploadJob(
        id="upload-1",
        source_job_id=job.id,
        clip_url=clip_one.url,
        clip_name=clip_one.name,
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        finished_at="2026-01-01T00:01:00+00:00",
        title="Uploaded",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    tiktok_upload = TikTokUploadJob(
        id="tiktok-upload-1",
        source_job_id=job.id,
        clip_url=clip_one.url,
        clip_name=clip_one.name,
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
        upload_confirmed=True,
    )
    monkeypatch.setattr(api, "tiktok_uploads", {tiktok_upload.id: tiktok_upload})
    cleanup_events = []
    original_set_cleanup_step = api.set_youtube_cleanup_step

    def record_cleanup_step(upload_id, step, completed_steps, step_details=None):
        cleanup_events.append((step, tuple(completed_steps)))
        original_set_cleanup_step(upload_id, step, completed_steps, step_details)

    monkeypatch.setattr(api, "set_youtube_cleanup_step", record_cleanup_step)

    removed, removed_job = delete_completed_youtube_upload_clip(
        upload.id,
        steps=("thumbnail",),
    )
    assert not clip_one_path.with_name("clip_01_thumb.jpg").exists()
    assert clip_one_path.exists()
    assert api.youtube_uploads[upload.id].clip_cleanup_completed_steps == ["thumbnail"]

    for step in ("metadata", "video", "workspace", "job_sync"):
        step_removed, removed_job = delete_completed_youtube_upload_clip(
            upload.id,
            steps=(step,),
        )
        removed += step_removed

    assert removed >= 6
    assert removed_job is False
    assert not clip_one_path.exists()
    assert not clip_one_path.with_suffix(".json").exists()
    assert not clip_one_path.with_name("clip_01_caption.txt").exists()
    assert not clip_one_path.with_suffix(".srt").exists()
    assert not clip_one_path.with_name("clip_01.dynamic.ass").exists()
    assert clip_two_path.exists()
    assert [clip.url for clip in api.jobs[job.id].clips] == [clip_two.url]
    assert [event[0] for event in cleanup_events if event[0]] == [
        "thumbnail",
        "metadata",
        "video",
        "workspace",
        "job_sync",
    ]
    assert api.youtube_uploads[upload.id].clip_cleanup_completed_steps == list(
        api.YOUTUBE_CLEANUP_STEPS
    )
    step_details = api.youtube_uploads[upload.id].clip_cleanup_step_details
    assert list(step_details) == list(api.YOUTUBE_CLEANUP_STEPS)
    assert all(item.completed_at for item in step_details.values())
    assert all(item.duration_ms is not None for item in step_details.values())


def test_verified_score_floor_upload_cleans_entire_job_including_low_score_sibling(
    monkeypatch,
    tmp_path,
):
    import api

    outputs = tmp_path / "outputs"
    clip_dir = outputs / "demo" / "clips"
    clip_dir.mkdir(parents=True)
    strong = make_clip(1).model_copy(update={"fyp_score": 86})
    weak = make_clip(2).model_copy(update={"fyp_score": 71})
    for clip in (strong, weak):
        clip_path = clip_dir / clip.name
        clip_path.write_bytes(b"video")
        clip_path.with_suffix(".json").write_text("{}", encoding="utf-8")
        clip_path.with_name(f"{clip_path.stem}_thumb.jpg").write_bytes(b"thumb")

    job = ClipJob(
        id="job-score-floor-cleanup",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[strong, weak],
    )
    upload = YouTubeUploadJob(
        id="upload-score-floor",
        source_job_id=job.id,
        clip_url=strong.url,
        clip_name=strong.name,
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        finished_at="2026-01-01T00:01:00+00:00",
        title="Uploaded",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
    )
    tiktok_upload = TikTokUploadJob(
        id="tiktok-score-floor",
        source_job_id=job.id,
        clip_url=strong.url,
        clip_name=strong.name,
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
        upload_confirmed=True,
    )
    monkeypatch.setenv("YOUTUBE_UPLOAD_ALL_ABOVE_FYP_TARGET", "true")
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "tiktok_uploads", {tiktok_upload.id: tiktok_upload})
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [strong.url],
    )

    delete_completed_youtube_upload_clip(upload.id, steps=("thumbnail",))
    assert api.YOUTUBE_CLEANUP_ENTIRE_JOB_MARKER in api.youtube_uploads[upload.id].logs

    # The cleanup scope must survive after sidecar metadata has been deleted.
    monkeypatch.setattr(
        api,
        "best_automatic_upload_clip_urls",
        lambda *_args, **_kwargs: [],
    )
    removed_job = False
    for step in ("metadata", "video", "workspace", "job_sync"):
        _, removed_job = delete_completed_youtube_upload_clip(upload.id, steps=(step,))

    assert removed_job is True
    assert job.id not in api.jobs
    assert not (clip_dir / strong.name).exists()
    assert not (clip_dir / weak.name).exists()
    assert not clip_dir.parent.exists()


def test_completed_upload_cleanup_refuses_unverified_upload(monkeypatch):
    import api

    upload = YouTubeUploadJob(
        id="upload-1",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:01:00+00:00",
        title="URL assigned before transfer finished",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=False,
    )
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})

    with pytest.raises(RuntimeError, match="belum terkonfirmasi"):
        delete_completed_youtube_upload_clip(upload.id)


def test_delete_youtube_upload_removes_failed_orphan_record(monkeypatch):
    import api

    upload = YouTubeUploadJob(
        id="upload-failed-orphan",
        source_job_id="missing-job",
        clip_url="/outputs/missing-job/clips/missing.mp4",
        clip_name="missing.mp4",
        status="failed",
        created_at="2026-10-22T00:00:00+00:00",
        updated_at="2026-10-22T00:01:00+00:00",
        title="Failed orphan",
        error="File lokal sudah tidak ada",
    )
    saved = []
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_youtube_uploads_unlocked", lambda: saved.append(True))

    result = delete_youtube_upload(upload.id)

    assert result == {"status": "ok", "removed_upload_id": upload.id}
    assert upload.id not in api.youtube_uploads
    assert saved == [True]


@pytest.mark.parametrize("status", ["queued", "running", "completed"])
def test_delete_youtube_upload_protects_non_failed_records(monkeypatch, status):
    import api

    upload = YouTubeUploadJob(
        id=f"upload-{status}",
        source_job_id="job-1",
        clip_url="/outputs/job-1/clips/clip.mp4",
        clip_name="clip.mp4",
        status=status,
        created_at="2026-10-22T00:00:00+00:00",
        updated_at="2026-10-22T00:01:00+00:00",
        title="Protected upload",
    )
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})

    with pytest.raises(HTTPException) as exc_info:
        delete_youtube_upload(upload.id)

    assert exc_info.value.status_code == 409
    assert upload.id in api.youtube_uploads


def test_delete_youtube_upload_returns_not_found(monkeypatch):
    import api

    monkeypatch.setattr(api, "youtube_uploads", {})

    with pytest.raises(HTTPException) as exc_info:
        delete_youtube_upload("missing-upload")

    assert exc_info.value.status_code == 404


def test_completed_upload_cleanup_removes_orphan_workspace_when_job_is_missing(
    monkeypatch,
    tmp_path,
):
    import api

    outputs = tmp_path / "outputs"
    work_dir = outputs / "orphan-job" / "video-title"
    clip_dir = work_dir / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_01.mp4"
    clip_path.write_bytes(b"video")
    clip_path.with_name("clip_01_caption.txt").write_text("caption", encoding="utf-8")
    (work_dir / "source_embedded.mp4").write_bytes(b"source")
    (work_dir / "audio_1200s.wav").write_bytes(b"audio")
    upload = YouTubeUploadJob(
        id="upload-orphan-workspace",
        source_job_id="missing-job",
        clip_url="/outputs/orphan-job/video-title/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:01:00+00:00",
        finished_at="2026-08-22T00:01:00+00:00",
        title="Uploaded",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})

    removed, removed_job = delete_completed_youtube_upload_clip(upload.id)

    assert removed >= 3
    assert removed_job is True
    assert not (outputs / "orphan-job").exists()


def test_upload_watchdog_terminates_silent_process():
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", "import time; print('started'); time.sleep(10)"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    logs = []

    code, stalled = monitor_youtube_upload_process(
        process,
        logs.append,
        stall_timeout_seconds=0.1,
    )

    assert stalled is True
    assert code != 0
    assert logs == ["started"]


def test_upload_watchdog_bounds_repeated_unknown_checks_despite_heartbeat():
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", "import time\nfor _ in range(200):\n print('Checks belum menampilkan hasil final; uploader tetap memantau'); time.sleep(.02)"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    logs = []
    code, stalled = monitor_youtube_upload_process(
        process, logs.append, stall_timeout_seconds=2, unknown_checks_timeout_seconds=.1,
    )
    assert stalled and code != 0
    assert any(line.startswith("CHECKS_STATUS_UNREADABLE:") for line in logs)
    assert process.poll() is not None


@pytest.mark.parametrize("already_recovered", [False, True])
def test_unreadable_checks_recover_same_remote_id_only_once(monkeypatch, tmp_path, already_recovered):
    import api
    clip_path = tmp_path / "outputs" / "demo" / "clip.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="checks-recovery", source_job_id="checks-job", clip_url="/outputs/demo/clip.mp4",
        clip_name="clip.mp4", title="Existing draft", visibility="private", status="queued",
        created_at="2026-11-07T00:00:00+00:00", updated_at="2026-11-07T00:00:00+00:00",
        logs=["CHECKS_DRAFT_RECOVERY_ONCE: prior attempt"] if already_recovered else [],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "youtube_upload_needs_restart_verification", lambda _: False)
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "youtube_chromium_profile_ready", lambda: False)
    commands = []
    monkeypatch.setattr(api, "build_youtube_upload_command", lambda *_a, **_k: [sys.executable, "youtube_uploader.py", "upload", str(clip_path)])
    monkeypatch.setattr(api.subprocess, "Popen", lambda command, **_k: commands.append(command) or object())
    def monitor(_process, on_line, **_kwargs):
        on_line("VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345")
        on_line("CHECKS_STATUS_UNREADABLE: repeated unknown result")
        return 1, True
    monkeypatch.setattr(api, "monitor_youtube_upload_process", monitor)
    monkeypatch.setattr(api, "cleanup_youtube_staging_file", lambda *_: False)
    recovered = []
    def verify(upload_id):
        recovered.append(api.youtube_uploads[upload_id].video_url)
        assert any(s.startswith("CHECKS_DRAFT_RECOVERY_ONCE:") for s in api.youtube_uploads[upload_id].logs)
    monkeypatch.setattr(api, "run_youtube_restart_verification", verify)
    api.run_youtube_upload(upload.id)
    assert len(commands) == 1
    assert recovered == ([] if already_recovered else ["https://www.youtube.com/watch?v=abcDEF12345"])
    assert api.youtube_uploads[upload.id].video_url == "https://www.youtube.com/watch?v=abcDEF12345"


def test_upload_watchdog_preserves_genuinely_pending_checks():
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", "import time\nfor _ in range(12):\n print('Checks masih berjalan; menunggu sampai semua centang aman'); time.sleep(.02)"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    logs = []
    code, stalled = monitor_youtube_upload_process(
        process, logs.append, stall_timeout_seconds=2, unknown_checks_timeout_seconds=.1,
    )
    assert (code, stalled) == (0, False)
    assert not any(line.startswith("CHECKS_STATUS_UNREADABLE:") for line in logs)


def test_upload_watchdog_does_not_treat_early_video_url_as_success():
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-c",
            (
                "import time; "
                "print('VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345'); "
                "time.sleep(10)"
            ),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    logs = []

    code, stalled = monitor_youtube_upload_process(
        process,
        logs.append,
        stall_timeout_seconds=0.1,
        terminal_grace_seconds=0.05,
    )

    assert code != 0
    assert stalled is True
    assert logs == ["VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345"]
    assert process.poll() is not None


def test_upload_watchdog_treats_explicit_upload_confirmation_as_terminal_success():
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-c",
            (
                "import time; "
                "print('UPLOAD_CONFIRMED: transfer selesai'); "
                "print('VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345'); "
                "time.sleep(10)"
            ),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    logs = []

    code, stalled = monitor_youtube_upload_process(
        process,
        logs.append,
        stall_timeout_seconds=5,
        terminal_grace_seconds=0.05,
    )

    assert code == 0
    assert stalled is False
    assert logs == [
        "UPLOAD_CONFIRMED: transfer selesai",
        "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
    ]
    assert process.poll() is not None


def test_running_upload_with_verified_url_recovers_as_completed(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="running",
        created_at="2026-07-31T09:00:00+00:00",
        updated_at="2026-07-31T09:01:00+00:00",
        started_at="2026-07-31T09:00:01+00:00",
        title="Recovered",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=True,
        logs=[
            "UPLOAD_CONFIRMED: transfer selesai",
            "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
        ],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(
        json.dumps([upload.model_dump()]),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "completed"
    assert recovered.video_url == upload.video_url
    assert recovered.clip_delete_after is not None
    assert recovered.error is None
    assert "tanpa upload ulang" in recovered.logs[-1]


def test_load_youtube_uploads_recovers_isolated_ascii_high_bit_flip(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-corrupt-utf8",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-10-08T01:00:00+00:00",
        updated_at="2026-10-08T01:01:00+00:00",
        title="Recovered UTF-8 history",
        performance_snapshots=[
            {
                "captured_at": "2026-10-08T01:01:00+00:00",
                "source": "youtube_public",
                "views": 253,
            }
        ],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    damaged = json.dumps([upload.model_dump()]).encode("utf-8").replace(
        b'youtube_public',
        b'y\xefutube_public',
    )
    uploads_path.write_bytes(damaged)
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.performance_snapshots[0].source == "youtube_public"
    assert recovered.performance_snapshots[0].views == 253


def test_running_upload_with_early_remote_id_recovers_as_verification_only(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-unconfirmed-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="running",
        created_at="2026-07-31T09:00:00+00:00",
        updated_at="2026-07-31T09:01:00+00:00",
        started_at="2026-07-31T09:00:01+00:00",
        title="Still transferring",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        upload_confirmed=False,
        logs=[
            "Video dipilih: clip_01.mp4",
            "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
        ],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.video_url == upload.video_url
    assert recovered.upload_confirmed is False
    assert recovered.clip_delete_after is None
    assert recovered.clip_deleted_at is None
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER
    assert api.youtube_upload_needs_restart_verification(recovered) is True


def test_running_upload_before_file_selection_returns_to_queue(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-safe-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="running",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:01:00+00:00",
        started_at="2026-08-11T01:00:01+00:00",
        title="Safe recovery",
        logs=["Session YouTube belum login; menjalankan repair."],
        error="temporary error",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.started_at is None
    assert recovered.finished_at is None
    assert recovered.error is None
    assert "dikembalikan ke antrean" in recovered.logs[-1]


def test_legacy_restart_failure_before_file_selection_returns_to_queue(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-legacy-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="failed",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:01:00+00:00",
        started_at="2026-08-11T01:00:01+00:00",
        finished_at="2026-08-11T01:01:00+00:00",
        title="Legacy recovery",
        logs=["Session YouTube belum login; menjalankan repair."],
        error="Backend restarted before this YouTube upload finished",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.started_at is None
    assert recovered.finished_at is None
    assert recovered.error is None
    assert "upload lama" in recovered.logs[-1]


def test_file_input_timeout_before_selection_retries_once_on_startup(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "demo" / "clips" / "long.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="recover-large-file-input-timeout",
        source_job_id="job-long",
        clip_url="/outputs/demo/clips/long.mp4",
        clip_name="long.mp4",
        status="failed",
        created_at="2026-10-29T01:00:00+00:00",
        updated_at="2026-10-29T01:02:00+00:00",
        started_at="2026-10-29T01:00:01+00:00",
        finished_at="2026-10-29T01:02:00+00:00",
        title="Long upload",
        logs=["Input file upload ditemukan."],
        error="Upload YouTube gagal: Locator.set_input_files: Timeout 120000ms exceeded.",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setenv("YOUTUBE_RETRY_FILE_INPUT_TIMEOUT_ON_STARTUP", "true")

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.error is None
    assert recovered.logs[-1] == api.YOUTUBE_FILE_INPUT_TIMEOUT_RETRY_MARKER


def test_file_input_timeout_marker_blocks_endless_startup_retry(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "demo" / "clips" / "long.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="do-not-retry-large-file-twice",
        source_job_id="job-long",
        clip_url="/outputs/demo/clips/long.mp4",
        clip_name="long.mp4",
        status="failed",
        created_at="2026-10-29T01:00:00+00:00",
        updated_at="2026-10-29T01:02:00+00:00",
        title="Long upload",
        logs=[api.YOUTUBE_FILE_INPUT_TIMEOUT_RETRY_MARKER],
        error="Upload YouTube gagal: Locator.set_input_files: Timeout 900000ms exceeded.",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setenv("YOUTUBE_RETRY_FILE_INPUT_TIMEOUT_ON_STARTUP", "true")

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "failed"
    assert recovered.error == upload.error


def test_remote_checkpoint_failure_recovers_as_read_only_verification(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-remote-checkpoint",
        source_job_id="job-long",
        clip_url="/outputs/demo/clips/long.mp4",
        clip_name="long.mp4",
        status="failed",
        created_at="2026-10-29T01:00:00+00:00",
        updated_at="2026-10-29T01:30:00+00:00",
        title="Long upload",
        video_url="https://www.youtube.com/watch?v=f03ZC5G-_wU",
        logs=[
            "VIDEO_URL: https://www.youtube.com/watch?v=f03ZC5G-_wU",
            "REMOTE_UPLOAD_CHECKPOINT: f03ZC5G-_wU",
            "REMOTE_UPLOAD_CHECKPOINT_LOCKED: video-id sudah ada; retry file baru diblokir permanen.",
        ],
        error="Draft YouTube sudah memiliki video-id dan tidak akan diupload ulang.",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.video_url == upload.video_url
    assert recovered.error is None
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER
    assert api.youtube_upload_needs_restart_verification(recovered) is True


@pytest.mark.parametrize(
    "schedule_error",
    [
        "Video pasca-restart belum terverifikasi. Opsi visibilitas 'scheduled' tidak berhasil dipilih.",
        "Video pasca-restart belum terverifikasi. Tanggal/waktu Schedule tidak berhasil diisi: "
        "{'ok': False, 'reason': 'date_or_time_field_missing'}",
    ],
)
def test_failed_remote_schedule_draft_retries_once_after_ui_fix(
    monkeypatch,
    tmp_path,
    schedule_error,
):
    import api

    upload = YouTubeUploadJob(
        id="recover-schedule-ui-draft",
        source_job_id="job-schedule",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="failed",
        created_at="2026-11-02T01:00:00+00:00",
        updated_at="2026-11-02T01:30:00+00:00",
        started_at="2026-11-02T01:01:00+00:00",
        finished_at="2026-11-02T01:30:00+00:00",
        title="Schedule recovery",
        visibility="public",
        publish_at="2026-11-03T05:00:00+00:00",
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
        logs=[
            "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
            "REMOTE_UPLOAD_CHECKPOINT: abcDEF12345",
            "REMOTE_UPLOAD_CHECKPOINT_LOCKED: video-id sudah ada; retry file baru diblokir permanen.",
            api.YOUTUBE_RESTART_VERIFY_MARKER,
        ],
        error=schedule_error,
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.started_at is None
    assert recovered.finished_at is None
    assert recovered.error is None
    assert api.YOUTUBE_SCHEDULE_UI_RETRY_MARKER in recovered.logs
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER
    assert api.youtube_upload_needs_restart_verification(recovered) is True

    uploads_path.write_text(json.dumps([recovered.model_dump()]), encoding="utf-8")
    retried_once = api.load_youtube_uploads()[upload.id]
    assert retried_once.status == "queued"
    assert retried_once.logs.count(api.YOUTUBE_SCHEDULE_UI_RETRY_MARKER) == 1


def test_running_upload_after_file_selection_uses_verification_only(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-unsafe-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="running",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:01:00+00:00",
        started_at="2026-08-11T01:00:01+00:00",
        title="Unsafe recovery",
        logs=["Dialog upload siap.", "Video dipilih: clip_01.mp4"],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.started_at is None
    assert recovered.finished_at is None
    assert recovered.error is None
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER
    assert api.youtube_upload_needs_restart_verification(recovered) is True


def test_running_upload_after_final_save_queues_content_verification(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-post-save-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="running",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:01:00+00:00",
        started_at="2026-08-11T01:00:01+00:00",
        title="Post-save recovery",
        logs=[
            "Video dipilih: clip_01.mp4",
            "Tombol final diklik dan diterima: Simpan/Selesai.",
            "FINAL_VISIBILITY: private",
            "Modal upload sudah tertutup, tetapi konfirmasi transfer selesai belum terlihat; tetap menunggu.",
        ],
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.started_at is None
    assert recovered.error is None
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER


def test_legacy_post_save_restart_failure_queues_content_verification(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="recover-legacy-post-save",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="failed",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:01:00+00:00",
        started_at="2026-08-11T01:00:01+00:00",
        finished_at="2026-08-11T01:01:00+00:00",
        title="Legacy post-save recovery",
        logs=[
            "Video dipilih: clip_01.mp4",
            "Tombol final diklik dan diterima: Simpan/Selesai.",
            "FINAL_VISIBILITY: private",
        ],
        error="Backend restart setelah file dipilih; upload tidak diulang otomatis untuk mencegah video duplikat.",
    )
    uploads_path = tmp_path / "youtube_uploads.json"
    uploads_path.write_text(json.dumps([upload.model_dump()]), encoding="utf-8")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", uploads_path)

    recovered = api.load_youtube_uploads()[upload.id]

    assert recovered.status == "queued"
    assert recovered.error is None
    assert recovered.logs[-1] == api.YOUTUBE_RESTART_VERIFY_MARKER


def test_upload_falls_back_to_storage_state_when_cdp_launcher_fails(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_path = outputs / "demo" / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="cdp-fallback-upload",
        source_job_id="job-1",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-08-11T01:00:00+00:00",
        updated_at="2026-08-11T01:00:00+00:00",
        title="CDP fallback",
    )
    command_modes = []

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_FORCE_CDP", "true")
    monkeypatch.setenv("YOUTUBE_UPLOAD_ALLOW_LAST_RESORT_FALLBACK", "true")
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda: False)
    monkeypatch.setattr(api, "youtube_auth_state_exists", lambda: True)
    monkeypatch.setattr(
        api,
        "start_youtube_cdp_refresh_process",
        lambda: (_ for _ in ()).throw(HTTPException(status_code=409, detail="launcher failed")),
    )

    def fake_build_command(_upload, *, use_cdp_override=None, force_chromium_profile=False):
        command_modes.append((use_cdp_override, force_chromium_profile))
        return [sys.executable, "youtube_uploader.py", "upload", str(clip_path)]

    def fake_monitor(_process, on_line, **_kwargs):
        on_line("UPLOAD_CONFIRMED: transfer selesai")
        on_line("VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345")
        return 0, False

    monkeypatch.setattr(api, "build_youtube_upload_command", fake_build_command)
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(api, "monitor_youtube_upload_process", fake_monitor)
    monkeypatch.setattr(api, "cleanup_youtube_staging_file", lambda *_args: False)
    monkeypatch.setattr(api, "schedule_completed_upload_cleanup", lambda _upload_id: None)

    api.run_youtube_upload(upload.id)

    completed = api.youtube_uploads[upload.id]
    assert completed.status == "completed"
    assert command_modes == [(False, False)]
    assert any("dialihkan otomatis" in line for line in completed.logs)


@pytest.mark.parametrize(
    ("uploader_lines", "expected_status", "expected_confirmed"),
    [
        (
            [
                "PLAYLIST_AUTO_SELECTED: Gaming",
                "PLAYLIST_CONFIRMED_BY_REOPEN: Gaming",
                "UPLOAD_CONFIRMED: transfer selesai",
                "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
            ],
            "completed",
            True,
        ),
        (
            [
                "PLAYLIST_CONFIRMED: Islam",
                "UPLOAD_CONFIRMED: transfer selesai",
                "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
            ],
            "completed",
            True,
        ),
        (
            [
                "UPLOAD_CONFIRMED: transfer selesai",
                "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
            ],
            "failed",
            False,
        ),
    ],
)
def test_upload_requires_playlist_confirmation_marker(
    monkeypatch,
    tmp_path,
    uploader_lines,
    expected_status,
    expected_confirmed,
):
    import api

    clip_path = tmp_path / "outputs" / "demo" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="playlist-confirmation-upload",
        source_job_id="job-playlist",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="queued",
        created_at="2026-08-14T01:00:00+00:00",
        updated_at="2026-08-14T01:00:00+00:00",
        title="Playlist confirmation",
        playlist="Islam",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "youtube_chromium_profile_ready", lambda: False)
    monkeypatch.setattr(
        api,
        "build_youtube_upload_command",
        lambda *_args, **_kwargs: [sys.executable, "youtube_uploader.py", "upload", str(clip_path)],
    )
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: object())

    def fake_monitor(_process, on_line, **_kwargs):
        for line in uploader_lines:
            on_line(line)
        return 0, False

    monkeypatch.setattr(api, "monitor_youtube_upload_process", fake_monitor)
    monkeypatch.setattr(api, "cleanup_youtube_staging_file", lambda *_args: False)
    monkeypatch.setattr(api, "schedule_completed_upload_cleanup", lambda _upload_id: None)

    api.run_youtube_upload(upload.id)

    result = api.youtube_uploads[upload.id]
    assert result.status == expected_status
    assert result.playlist_confirmed is expected_confirmed
    if "PLAYLIST_AUTO_SELECTED: Gaming" in uploader_lines:
        assert result.playlist == "Gaming"
    if expected_status == "failed":
        assert "belum mengonfirmasi playlist" in (result.error or "")


@pytest.mark.parametrize(
    ("thumbnail_line", "expected_status"),
    [
        ("THUMBNAIL_SKIPPED_DAILY_LIMIT: batas harian tercapai", "completed"),
        ("THUMBNAIL_SKIPPED: Studio tidak mengonfirmasi thumbnail", "failed"),
    ],
)
def test_long_upload_only_waives_thumbnail_requirement_for_verified_daily_limit(
    monkeypatch,
    tmp_path,
    thumbnail_line,
    expected_status,
):
    import api

    clip_path = tmp_path / "outputs" / "demo" / "resume_cerita_6menit_gaib.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"video")
    upload = YouTubeUploadJob(
        id="long-thumbnail-limit",
        source_job_id="job-long-thumbnail-limit",
        clip_url="/outputs/demo/resume_cerita_6menit_gaib.mp4",
        clip_name=clip_path.name,
        status="queued",
        created_at="2026-08-23T00:00:00+00:00",
        updated_at="2026-08-23T00:00:00+00:00",
        title="Wanita Tidak Ada di Jalan Sumatera",
        thumbnail_url="/outputs/demo/resume_cerita_6menit_gaib_thumb.jpg",
        visibility="private",
        playlist="Horor",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "youtube_upload_prefers_cdp", lambda: False)
    monkeypatch.setattr(api, "youtube_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "youtube_chromium_profile_ready", lambda: False)
    monkeypatch.setattr(
        api,
        "build_youtube_upload_command",
        lambda *_args, **_kwargs: [sys.executable, "youtube_uploader.py", "upload", str(clip_path)],
    )
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: object())

    def fake_monitor(_process, on_line, **_kwargs):
        for line in (
            thumbnail_line,
            "PLAYLIST_CONFIRMED: Horor",
            "FINAL_VISIBILITY: private",
            "UPLOAD_CONFIRMED: transfer selesai",
            "VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345",
        ):
            on_line(line)
        return 0, False

    monkeypatch.setattr(api, "monitor_youtube_upload_process", fake_monitor)
    monkeypatch.setattr(api, "cleanup_youtube_staging_file", lambda *_args: False)
    monkeypatch.setattr(api, "schedule_completed_upload_cleanup", lambda _upload_id: None)

    api.run_youtube_upload(upload.id)

    result = api.youtube_uploads[upload.id]
    assert result.status == expected_status
    assert result.playlist_confirmed is True
    assert result.thumbnail_attached is False
    if expected_status == "completed":
        assert result.visibility == "private"
        assert result.error is None
    else:
        assert "thumbnail" in (result.error or "").casefold()


def test_start_youtube_cdp_refresh_process_uses_configured_command(monkeypatch, tmp_path):
    import api

    calls = []

    class FakePopen:
        def __init__(self, command, **kwargs):
            calls.append((command, kwargs))

        def poll(self):
            return None

    monkeypatch.setenv("YOUTUBE_CDP_REFRESH_COMMAND", "/bin/echo refresh")
    monkeypatch.setattr(api, "YOUTUBE_CDP_REFRESH_LOG", tmp_path / "chrome-refresh.log")
    monkeypatch.setattr(api, "YOUTUBE_CDP_REFRESH_STARTUP_GRACE_SECONDS", 0)
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda: True)
    monkeypatch.setattr(api.subprocess, "Popen", FakePopen)

    status = start_youtube_cdp_refresh_process()

    assert status.started is True
    assert status.cdp_ready is True
    assert status.command == ["/bin/echo", "refresh"]
    assert status.log_path == str(tmp_path / "chrome-refresh.log")
    assert calls[0][0] == ["/bin/echo", "refresh"]
    assert calls[0][1]["start_new_session"] is True


def test_youtube_graphical_process_env_uses_readable_bridge(monkeypatch, tmp_path):
    import api

    bridge_dir = tmp_path / "youtube-gui"
    bridge_dir.mkdir()
    authority_path = bridge_dir / "Xauthority"
    authority_path.write_bytes(b"desktop-cookie")
    (bridge_dir / "display").write_text(":2\n", encoding="utf-8")

    monkeypatch.setenv("YOUTUBE_GUI_BRIDGE_DIR", str(bridge_dir))
    monkeypatch.setenv("YOUTUBE_HOST_RUNTIME_DIR", str(tmp_path / "missing-runtime"))
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setenv("XAUTHORITY", str(tmp_path / "missing-Xauthority"))

    process_env = api.youtube_graphical_process_env()

    assert process_env["DISPLAY"] == ":2"
    assert process_env["XAUTHORITY"] == str(authority_path)


def test_youtube_graphical_process_env_prefers_live_runtime_authority(monkeypatch, tmp_path):
    import api

    bridge_dir = tmp_path / "youtube-gui"
    bridge_dir.mkdir()
    bridge_authority = bridge_dir / "Xauthority"
    bridge_authority.write_bytes(b"stale-desktop-cookie")
    (bridge_dir / "display").write_text(":1\n", encoding="utf-8")
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    live_authority = runtime_dir / ".mutter-Xwaylandauth.current"
    live_authority.write_bytes(b"current-desktop-cookie")

    monkeypatch.setenv("YOUTUBE_GUI_BRIDGE_DIR", str(bridge_dir))
    monkeypatch.setenv("YOUTUBE_HOST_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.setenv("XAUTHORITY", str(bridge_authority))

    process_env = api.youtube_graphical_process_env()

    assert process_env["XAUTHORITY"] == str(live_authority)


def test_sync_youtube_cdp_requires_existing_cdp(monkeypatch):
    import api

    capture_called = False

    def fake_capture():
        nonlocal capture_called
        capture_called = True
        return 0, [], None

    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda: False)
    monkeypatch.setattr(api, "run_youtube_capture_once", fake_capture)

    status = sync_youtube_cdp()

    assert status.ok is False
    assert status.cdp_ready is False
    assert status.session_ready is False
    assert capture_called is False


def test_sync_youtube_cdp_validates_existing_cdp(monkeypatch):
    import api

    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "youtube_cdp_ready", lambda: True)
    monkeypatch.setattr(
        api,
        "run_youtube_capture_once",
        lambda: (0, ["Storage-state YouTube dimasukkan ke Chrome CDP: /tmp/state.json"], None),
    )

    status = sync_youtube_cdp()

    assert status.ok is True
    assert status.cdp_ready is True
    assert status.session_ready is True
    assert status.hydrated is True


def test_profile_sync_opens_login_fallback_and_requests_automatic_reconnect(monkeypatch, tmp_path):
    import api

    reconnect_requests = []
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "youtube_login_source_profile_dir", lambda: str(tmp_path))
    monkeypatch.setattr(api, "youtube_login_source_profile_ready", lambda: True)
    monkeypatch.setattr(
        api,
        "repair_youtube_cdp",
        lambda profile_sync_requested=True: api.YouTubeCdpRepairStatus(
            ok=False,
            cdp_ready=False,
            session_ready=False,
            profile_sync_requested=profile_sync_requested,
            source_profile_ready=True,
            source_profile_path=str(tmp_path),
            started_at="2026-01-01T00:00:00+00:00",
            message="Refresh Chrome CDP gagal dari backend.",
            error="Launcher Chrome CDP exit code 1",
            logs=["launcher failed"],
        ),
    )

    def fake_start_login(*, reconnect_cdp=False):
        reconnect_requests.append(reconnect_cdp)
        return api.YouTubeLoginStatus(active=True, logs=["browser opened"])

    monkeypatch.setattr(api, "start_youtube_login_if_needed", fake_start_login)

    status = api.sync_youtube_cdp_from_profile()

    assert status.ok is False
    assert status.login_required is True
    assert status.error is None
    assert reconnect_requests == [True]
    assert "browser login YouTube dibuka" in status.message
    assert "browser opened" in status.logs


def test_completed_fallback_login_restarts_cdp_and_validates_session(monkeypatch):
    import api

    refresh_calls = []

    class FakeLoginProcess:
        stdout = iter(["Sesi YouTube tersimpan: /tmp/youtube-state.json\n"])

        def wait(self):
            return 0

    monkeypatch.setattr(api.subprocess, "Popen", lambda *args, **kwargs: FakeLoginProcess())
    monkeypatch.setattr(
        api,
        "start_youtube_cdp_refresh_process",
        lambda **kwargs: (
            refresh_calls.append(kwargs)
            or api.YouTubeCdpRefreshStatus(
                started=True,
                cdp_ready=True,
                started_at="2026-01-01T00:00:00+00:00",
                command=["chrome"],
                log_path="/tmp/chrome.log",
                message="CDP ready",
                logs=["launcher ready"],
            )
        ),
    )
    monkeypatch.setattr(api, "run_youtube_capture_once", lambda: (0, ["target valid"], None))
    monkeypatch.setattr(api, "youtube_login_process", None)
    monkeypatch.setattr(api, "youtube_login_reconnect_cdp", True)
    monkeypatch.setattr(api, "youtube_login_status", api.YouTubeLoginStatus(active=True))

    api.run_youtube_login_process()

    assert refresh_calls == [{"force_restart": True}]
    assert api.youtube_login_status.active is False
    assert api.youtube_login_status.error is None
    assert "RECONNECT_CDP_SUCCESS" in api.youtube_login_status.logs[-1]
    assert api.youtube_login_process is None
    assert api.youtube_login_reconnect_cdp is False


def test_default_youtube_description_uses_natural_ai_caption_and_hashtags():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Judul Clip",
        social_caption="Ini caption AI yang siap diposting.\n\n#islam #shorts",
    )
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        source_url="https://youtu.be/source",
        source_uploader="Channel Demo",
        clips=[clip],
    )

    description = default_youtube_description(job, clip)

    assert "Ini caption AI yang siap diposting." in description
    assert "#islam #Shorts" in description
    assert "Untuk direnungkan:" in description
    assert "RINGKASAN" not in description
    assert "POIN PENTING" not in description
    assert "UNTUK DIDISKUSIKAN" not in description
    assert "DUKUNG CHANNEL INI" not in description
    assert not any(
        icon in description
        for icon in ("📌", "🔎", "💬", "🔥", "✅", "👍", "↗️", "🔔")
    )
    assert "📱 CHANNEL" not in description
    assert "⚠️ CATATAN KONTEN" not in description
    assert "Sumber:" not in description
    assert "Channel sumber:" not in description


def test_cron_youtube_description_always_adds_compact_source_credit():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Judul Clip",
        social_caption="Ringkasan singkat untuk penonton.",
    )
    job = ClipJob(
        id="job-cron-source",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source12345",
            scheduled_public_source_credit=True,
        ),
        created_at="2026-10-21T00:00:00+00:00",
        updated_at="2026-10-21T00:00:00+00:00",
        source_title="Ceramah Sumber",
        source_url="https://youtu.be/source12345",
        source_uploader="Kreator Asli",
        clips=[clip],
    )

    description = default_youtube_description(job, clip)

    assert "Ringkasan singkat untuk penonton." in description
    assert "Sumber: Kreator Asli — Ceramah Sumber" in description
    assert "https://youtu.be/source12345" not in description
    assert "URL asli tersimpan pada bukti hak produksi" in description
    assert len(description) <= 5000


def test_complete_short_description_is_concise_contextual_and_has_short_tag():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Hikmah Menjaga Hati",
        core_message="Menjaga hati membutuhkan ilmu dan kebiasaan yang baik.",
    )
    job = ClipJob(
        id="job-short-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )

    description = complete_youtube_description(
        job,
        clip,
        "Pembahasan dari @ryuundyofficial tentang cara menjaga hati dalam kehidupan sehari-hari.",
        ["Islam", "Hikmah"],
    )

    assert description.count("\n- ") == 0
    assert "Untuk direnungkan:" in description
    assert sum(
        phrase in description
        for phrase in ("Simpan jika", "Kirim kepada", "Tulis satu hikmah")
    ) == 1
    assert "YouTube · @ryuundyofficial" not in description
    assert "@ryuundy.studio" in description
    assert "@ryuundyofficial" not in description
    assert "#Islam #Hikmah #Shorts" in description


def test_complete_short_description_uses_relationship_context_not_generic_cta():
    clip = ClipFile(
        name="clip_cemburu.mp4",
        url="/outputs/demo/clips/clip_cemburu.mp4",
        size_bytes=1,
        title="Cemburu Parah di Kampus",
        hook="Teman mengambil nomor HP tanpa izin.",
        core_message="Kisah ini membahas kepercayaan, privasi, dan batas pertemanan.",
    )
    job = ClipJob(
        id="job-contextual-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-11-02T00:00:00+00:00",
        updated_at="2026-11-02T00:00:00+00:00",
        clips=[clip],
    )

    description = complete_youtube_description(
        job,
        clip,
        "Seseorang merasa cemburu setelah nomor HP dibagikan tanpa persetujuan.",
        ["CemburuKampus", "Privasi"],
    )

    assert "Poin mana yang paling membuka sudut pandangmu?" not in description
    assert "Bagikan kepada orang yang mungkin mendapat manfaat" not in description
    assert any(word in description.casefold() for word in ("batas", "privasi", "kepercayaan"))


def test_complete_long_description_is_more_detailed_and_removes_short_tag():
    clip = ClipFile(
        name="resume_cerita_hikmah.mp4",
        url="/outputs/demo/clips/resume_cerita_hikmah.mp4",
        size_bytes=1,
        title="Perjalanan Memahami Hikmah",
    )
    job = ClipJob(
        id="job-long-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", clip_mode="highlight_5m"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )

    description = complete_youtube_description(
        job,
        clip,
        "Video panjang yang membahas konteks, proses, dan hikmah secara bertahap.",
        ["Islam", "Cerita", "Shorts"],
    )

    assert description.count("\n- ") == 3
    assert "Yang dibahas dalam video ini:" in description
    assert "#Islam #Cerita" in description
    assert "#Shorts" not in description
    assert "Jika tombol Viralkan tersedia pada 7 hari pertama" in description


def test_short_description_does_not_claim_hype_eligibility():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Hikmah Menjaga Hati",
    )
    job = ClipJob(
        id="job-short-no-hype",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", clip_mode="short"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )

    description = complete_youtube_description(
        job,
        clip,
        "Hikmah untuk keseharian.",
        ["Hikmah"],
    )

    assert "tombol Viralkan" not in description


def test_youtube_description_keeps_fendy_audit_internal_not_public(monkeypatch):
    import api

    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Hikmah Sabar",
        social_caption="Satu pelajaran tentang sabar.\n\n#Islam #Shorts",
    )
    job = ClipJob(
        id="job-audited",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-14T00:00:00+00:00",
        updated_at="2026-08-14T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "auditor_identity": {"name": "Fendy", "audit_id": "FND-ABC123DEF456"}
        },
    )

    description = default_youtube_description(job, clip)

    assert "Audit & edit editorial otomatis" not in description
    assert "FND-ABC123DEF456" not in description


def test_legacy_crossed_sections_are_removed_when_description_is_rebuilt():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Aturan Harta Warisan",
        core_message="Harta warisan dibagi setelah hak setiap ahli waris ditetapkan.",
    )
    job = ClipJob(
        id="job-clean-legacy-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )
    legacy = (
        "📌 TENTANG VIDEO INI\nRingkasan aturan pembagian harta warisan.\n\n"
        "✨ YANG AKAN KAMU DAPAT\n✅ Poin lama.\n\n"
        "📱 CHANNEL\nYouTube · @ryuundyofficial\n\n"
        "⚠️ CATATAN KONTEN\nCuplikan ini disusun ulang secara editorial.\n\n"
        "Audit & edit editorial otomatis: Fendy Clipper · ID FND-OLD."
    )

    description = complete_youtube_description(job, clip, legacy, ["HartaWaris"])

    assert "Ringkasan aturan pembagian harta warisan." in description
    assert "📱 CHANNEL" not in description
    assert "⚠️ CATATAN KONTEN" not in description
    assert "Audit & edit editorial otomatis" not in description
    assert "Bagian aturan warisan mana" in description


def test_current_plain_description_is_not_duplicated_when_rebuilt():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Hikmah Menjaga Hati",
        core_message="Menjaga hati membutuhkan ilmu dan kebiasaan yang baik.",
    )
    job = ClipJob(
        id="job-clean-current-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )
    current = complete_youtube_description(
        job,
        clip,
        "Pelajaran tentang cara menjaga hati dalam kehidupan sehari-hari.",
        ["Islam", "Hikmah"],
    )

    rebuilt = complete_youtube_description(job, clip, current, ["Islam", "Hikmah"])

    assert "RINGKASAN" not in rebuilt
    assert "POIN PENTING" not in rebuilt
    assert rebuilt.count("Untuk direnungkan:") == 1
    assert rebuilt.count("Pelajaran tentang cara menjaga hati") == 1
    assert "Pelajaran tentang cara menjaga hati" in rebuilt


def test_complete_description_removes_icons_from_ai_summary():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Hikmah Menjaga Hati",
    )
    job = ClipJob(
        id="job-icon-free-description",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[clip],
    )

    description = complete_youtube_description(
        job,
        clip,
        "💡 Pelajaran penting → menjaga hati dengan baik. 🤲",
        ["Islam", "Hikmah"],
    )

    assert "Pelajaran penting menjaga hati dengan baik." in description
    assert not any(icon in description for icon in ("💡", "→", "🤲"))


def test_performance_feedback_marks_50k_and_20_subscriber_target(monkeypatch, tmp_path):
    import api

    upload = YouTubeUploadJob(
        id="upload-growth-target",
        source_job_id="job-growth-target",
        clip_url="/outputs/demo/clips/clip_01.mp4",
        clip_name="clip_01.mp4",
        status="completed",
        created_at="2026-08-20T00:00:00+00:00",
        updated_at="2026-08-20T00:00:00+00:00",
        finished_at="2026-08-20T00:00:00+00:00",
        title="Hikmah Menjaga Hati",
        video_url="https://www.youtube.com/watch?v=demo12345",
        growth_series="Hikmah Praktis",
    )
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})

    updated = api.record_youtube_performance(
        upload.id,
        api.YouTubePerformanceSnapshot(
            captured_at="2026-08-22T00:00:00+00:00",
            source="youtube_analytics",
            views=50000,
            engaged_views=15000,
            average_view_duration=28.4,
            average_view_percentage=84.2,
            subscribers_gained=20,
        ),
    )

    assert updated.performance_status == "target_met"
    assert updated.performance_snapshots[-1].engaged_views == 15000
    assert "Target tercapai" in updated.performance_diagnosis[0]


def test_performance_feedback_diagnoses_conversion_gap():
    import api

    upload = YouTubeUploadJob(
        id="upload-growth-conversion",
        source_job_id="job-growth-conversion",
        clip_url="/outputs/demo/clips/clip_02.mp4",
        clip_name="clip_02.mp4",
        status="completed",
        created_at="2026-08-20T00:00:00+00:00",
        updated_at="2026-08-20T00:00:00+00:00",
        title="Hikmah Sabar",
        video_url="https://www.youtube.com/watch?v=demo67890",
        growth_series="Hikmah Praktis",
    )
    snapshot = api.YouTubePerformanceSnapshot(
        captured_at="2026-08-22T00:00:00+00:00",
        source="manual",
        views=24000,
        subscribers_gained=7,
    )

    diagnosis = api.youtube_performance_diagnosis(upload, snapshot, [upload])

    assert "konversi subscriber belum" in diagnosis[0]


def test_performance_baseline_uses_engaged_views_for_subscriber_conversion():
    import api

    current = YouTubeUploadJob(
        id="upload-current",
        source_job_id="job-current",
        clip_url="/outputs/demo/clips/current.mp4",
        clip_name="current.mp4",
        status="completed",
        created_at="2026-09-01T00:00:00+00:00",
        updated_at="2026-09-01T00:00:00+00:00",
        title="Current",
        video_url="https://www.youtube.com/watch?v=current123",
        growth_series="Hikmah Praktis",
    )
    peers = []
    for index in range(3):
        peers.append(
            current.model_copy(
                update={
                    "id": f"upload-peer-{index}",
                    "video_url": f"https://www.youtube.com/watch?v=peer{index}",
                    "performance_snapshots": [
                        api.YouTubePerformanceSnapshot(
                            captured_at="2026-09-03T00:00:00+00:00",
                            source="youtube_analytics",
                            views=10000,
                            engaged_views=1000,
                            subscribers_gained=10,
                        )
                    ],
                }
            )
        )

    medians = api.comparable_performance_medians(current, [current, *peers])

    assert medians["subscribers_per_1000_views"] == 10.0
    assert medians["subscribers_per_1000_engaged_views"] == 10.0
    assert medians["engaged_view_rate"] == 10.0


def test_performance_baseline_keeps_cinematic_experiment_cohorts_separate():
    import api

    current = YouTubeUploadJob(
        id="upload-cohort-current",
        source_job_id="job-cohort",
        clip_url="/outputs/demo/clips/current.mp4",
        clip_name="current.mp4",
        status="completed",
        created_at="2026-09-01T00:00:00+00:00",
        updated_at="2026-09-01T00:00:00+00:00",
        title="Current",
        video_url="https://www.youtube.com/watch?v=currentcohort",
        growth_series="Hikmah Praktis",
        render_experiment_id="cinematic_adaptive_v2",
        render_experiment_variant="adaptive_a_restrained",
    )
    matching = [
        current.model_copy(
            update={
                "id": f"matching-{index}",
                "performance_snapshots": [
                    api.YouTubePerformanceSnapshot(
                        captured_at="2026-09-03T00:00:00+00:00",
                        source="youtube_analytics",
                        views=1000,
                    )
                ],
            }
        )
        for index in range(3)
    ]
    other_variant = [
        current.model_copy(
            update={
                "id": f"other-{index}",
                "render_experiment_variant": "adaptive_b_balanced",
                "performance_snapshots": [
                    api.YouTubePerformanceSnapshot(
                        captured_at="2026-09-03T00:00:00+00:00",
                        source="youtube_analytics",
                        views=9000,
                    )
                ],
            }
        )
        for index in range(3)
    ]

    medians = api.comparable_performance_medians(
        current,
        [current, *matching, *other_variant],
    )

    assert medians["views"] == 1000.0


def test_performance_diagnosis_flags_failed_render_qc_before_hook_changes():
    import api

    upload = YouTubeUploadJob(
        id="upload-qc-review",
        source_job_id="job-qc-review",
        clip_url="/outputs/demo/clips/qc.mp4",
        clip_name="qc.mp4",
        status="completed",
        created_at="2026-09-20T00:00:00+00:00",
        updated_at="2026-09-20T00:00:00+00:00",
        title="QC review",
        video_url="https://www.youtube.com/watch?v=qcreview",
        growth_series="Audit Shorts",
        render_qc_passed=False,
        render_qc_warnings=["Ketajaman median rendah."],
    )
    snapshot = api.YouTubePerformanceSnapshot(
        captured_at="2026-09-23T00:00:00+00:00",
        source="manual",
        views=100,
    )

    diagnosis = api.youtube_performance_diagnosis(upload, snapshot, [upload])

    assert "QC render meminta review" in diagnosis[0]
    assert "Ketajaman median rendah" in diagnosis[0]


def test_performance_feedback_does_not_treat_one_k_public_views_as_quality():
    import api

    upload = YouTubeUploadJob(
        id="upload-public-views-only",
        source_job_id="job-public-views-only",
        clip_url="/outputs/demo/clips/public.mp4",
        clip_name="public.mp4",
        status="completed",
        created_at="2026-09-20T00:00:00+00:00",
        updated_at="2026-09-20T00:00:00+00:00",
        finished_at="2026-09-20T00:00:00+00:00",
        title="Public views bukan retention",
        video_url="https://www.youtube.com/watch?v=publicviews",
        growth_series="Audit Shorts",
    )
    snapshot = api.YouTubePerformanceSnapshot(
        captured_at="2026-09-23T00:00:00+00:00",
        source="youtube_public",
        views=1200,
    )

    diagnosis = api.youtube_performance_diagnosis(upload, snapshot, [upload])

    assert any("engaged views belum tersedia" in item for item in diagnosis)
    assert any("start/replay" in item for item in diagnosis)


def test_monetization_preflight_routes_high_ad_suitability_risk_to_review(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-high-ad-risk",
        status="completed",
        request=ClipJobRequest(),
        created_at="2026-09-23T00:00:00+00:00",
        updated_at="2026-09-23T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "editorial_safety": {"safe_for_selection": True},
            "advertiser_suitability": {"high_risk_for_full_ads": True},
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "Upload ditahan" in issue
    assert "advertiser-suitability" in issue
    assert "iklan terbatas" in issue

    reviewed_clip = clip.model_copy(update={"is_correct": True})
    reviewed_issue = youtube_monetization_preflight_issue(job, reviewed_clip) or ""

    assert "advertiser-suitability" not in reviewed_issue


def test_monetization_preflight_requires_human_review_for_political_claim(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-political-review",
        status="completed",
        request=ClipJobRequest(),
        created_at="2026-09-23T00:00:00+00:00",
        updated_at="2026-09-23T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "editorial_safety": {"safe_for_selection": True},
            "advertiser_suitability": {
                "high_risk_for_full_ads": False,
                "manual_self_certification_review_required": True,
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "Upload ditahan" in issue
    assert "self-certification" in issue


def test_performance_feedback_separates_zero_feed_distribution_from_hook():
    import api

    upload = YouTubeUploadJob(
        id="upload-zero-feed",
        source_job_id="job-zero-feed",
        clip_url="/outputs/demo/clips/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at=datetime.now(timezone.utc).isoformat(),
        updated_at=datetime.now(timezone.utc).isoformat(),
        finished_at=datetime.now(timezone.utc).isoformat(),
        title="Short Baru",
        video_url="https://www.youtube.com/watch?v=zerofeed",
    )
    snapshot = api.YouTubePerformanceSnapshot(
        captured_at=datetime.now(timezone.utc).isoformat(),
        source="manual",
        views=0,
        shown_in_feed=0,
    )

    diagnosis = api.youtube_performance_diagnosis(upload, snapshot, [upload])

    assert diagnosis[0].startswith("Shown in feed masih 0")
    assert "jangan menilai hook" in diagnosis[0]


def test_performance_feedback_flags_persistent_zero_feed_after_72_hours():
    import api

    old = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
    upload = YouTubeUploadJob(
        id="upload-persistent-zero-feed",
        source_job_id="job-persistent-zero-feed",
        clip_url="/outputs/demo/clips/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at=old,
        updated_at=old,
        finished_at=old,
        title="Short Lama",
        video_url="https://www.youtube.com/watch?v=oldzerofeed",
    )
    snapshot = api.YouTubePerformanceSnapshot(
        captured_at=datetime.now(timezone.utc).isoformat(),
        source="manual",
        views=0,
        shown_in_feed=0,
    )

    diagnosis = api.youtube_performance_diagnosis(upload, snapshot, [upload])

    assert "setelah 72 jam" in diagnosis[0]
    assert "feedback Studio" in diagnosis[0]


def test_analytics_refresh_preserves_manually_entered_feed_metrics(monkeypatch, tmp_path):
    import api

    now = datetime.now(timezone.utc).isoformat()
    upload = YouTubeUploadJob(
        id="upload-preserve-feed",
        source_job_id="job-preserve-feed",
        clip_url="/outputs/demo/clips/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at=now,
        updated_at=now,
        finished_at=now,
        title="Short dengan Data Studio",
        video_url="https://www.youtube.com/watch?v=preservefeed",
        performance_snapshots=[
            api.YouTubePerformanceSnapshot(
                captured_at=now,
                source="manual",
                views=0,
                shown_in_feed=125,
                stayed_to_watch_percentage=47.5,
            )
        ],
    )
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    monkeypatch.setattr(
        api,
        "youtube_analytics_snapshot",
        lambda _upload: api.YouTubePerformanceSnapshot(
            captured_at=now,
            source="youtube_analytics",
            views=42,
            engaged_views=30,
        ),
    )

    updated = api.refresh_youtube_performance(upload.id)
    latest = updated.performance_snapshots[-1]

    assert latest.views == 42
    assert latest.shown_in_feed == 125
    assert latest.stayed_to_watch_percentage == 47.5


def test_public_performance_collector_batches_and_preserves_studio_fields(monkeypatch, tmp_path):
    import api

    old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    upload = YouTubeUploadJob(
        id="upload-auto-feedback",
        source_job_id="job-auto-feedback",
        clip_url="/outputs/demo/clips/clip.mp4",
        clip_name="clip.mp4",
        status="completed",
        created_at=old,
        updated_at=old,
        finished_at=old,
        title="Short dengan feedback otomatis",
        video_url="https://www.youtube.com/watch?v=autofeed123",
        upload_confirmed=True,
        performance_snapshots=[
            api.YouTubePerformanceSnapshot(
                captured_at=old,
                source="manual",
                views=10,
                shown_in_feed=500,
                stayed_to_watch_percentage=55.0,
                average_view_percentage=82.0,
                subscribers_gained=2,
            )
        ],
    )
    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "configured-test-key")
    monkeypatch.setenv("YOUTUBE_PERFORMANCE_AUTO_REFRESH_INTERVAL_SECONDS", "900")
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    monkeypatch.setattr(api, "youtube_uploads", {upload.id: upload})
    requests = []

    def fake_api(path, params):
        requests.append((path, params))
        return {
            "items": [
                {
                    "id": "autofeed123",
                    "statistics": {
                        "viewCount": "1250",
                        "likeCount": "75",
                        "commentCount": "12",
                    },
                }
            ]
        }

    monkeypatch.setattr(api, "youtube_data_api_get", fake_api)

    assert api.refresh_due_youtube_public_performance() == 1
    assert len(requests) == 1
    updated = api.youtube_uploads[upload.id]
    latest = updated.performance_snapshots[-1]
    assert latest.source == "youtube_public"
    assert latest.views == 1250
    assert latest.likes == 75
    assert latest.shown_in_feed == 500
    assert latest.stayed_to_watch_percentage == 55.0
    assert latest.average_view_percentage == 82.0
    assert latest.subscribers_gained == 2


def test_monetization_preflight_v6_requires_fendy_identity_and_growth_blueprint(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-audit-v6",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4"),
        created_at="2026-08-14T00:00:00+00:00",
        updated_at="2026-08-14T00:00:00+00:00",
        clips=[clip],
    )
    base_sidecar = {
        "monetization_readiness": {
            "audit_version": 6,
            "eligible_for_private_upload_review": True,
        },
    }

    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: base_sidecar)
    assert "auditor Fendy" in (youtube_monetization_preflight_issue(job, clip) or "")

    with_auditor = {
        **base_sidecar,
        "auditor_identity": {
            "name": "Fendy",
            "display_signature": "FENDY AUDIT",
            "audit_id": "FND-ABC123DEF456",
            "visible_video_signature": True,
        },
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: with_auditor)
    assert "blueprint pertumbuhan Codex" in (youtube_monetization_preflight_issue(job, clip) or "")

    complete = {**with_auditor, "codex_growth_blueprint": {"version": 1}}
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: complete)
    assert youtube_monetization_preflight_issue(job, clip) is None


def test_monetization_preflight_v8_requires_substantive_editorial_contract_for_url_short(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-audit-v7-external-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-08-14T00:00:00+00:00",
        updated_at="2026-08-14T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "output_format": "vertical_short",
        "source_provenance": {"uploaded_source": False},
        "auditor_identity": {
            "name": "Fendy",
            "display_signature": "FENDY AUDIT",
            "audit_id": "FND-ABC123DEF456",
            "visible_video_signature": True,
        },
        "codex_growth_blueprint": {"version": 1},
        "monetization_readiness": {
            "audit_version": 8,
            "eligible_for_private_upload_review": True,
            "signals": {
                "enhanced_edit": True,
                "visible_editorial_interpretation": False,
            },
        },
    }
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "Sudut Editorial" in issue
    assert "setelah perbaikan otomatis" in issue
    assert "Perbaiki Otomatis" not in issue

    sidecar["monetization_readiness"]["signals"][
        "visible_editorial_interpretation"
    ] = True
    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "Crop, blur, subtitle, speed, dan watermark tidak dihitung" in issue

    sidecar["monetization_readiness"]["signals"][
        "substantive_editorial_contract"
    ] = True
    assert youtube_monetization_preflight_issue(job, clip) is None


def test_verified_cc_source_gets_required_attribution(monkeypatch):
    import api

    job = ClipJob(
        id="job-cc",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {
            "title": "Ceramah Sumber",
            "uploader": "Kreator Asli",
            "webpage_url": "https://youtu.be/source",
            "license": "Creative Commons Attribution license",
        },
    )

    value = youtube_source_attribution(job)

    assert "Atribusi sumber (CC BY)" in value
    assert "Kreator: Kreator Asli" in value
    assert "https://youtu.be/source" not in value
    assert "URL asli tersimpan pada bukti hak" in value
    assert "Diolah secara editorial oleh @ryuundy.studio" in value


def test_monetization_preflight_requires_rights_and_substantive_edit(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-ready",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "monetization_readiness": {"eligible_for_private_upload_review": True}
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None

    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: {})
    assert "Render ulang" in (youtube_monetization_preflight_issue(job, clip) or "")


def test_legacy_reaction_rendered_frame_is_a_selectable_shorts_cover():
    sidecar = {
        "thumbnail_strategy": "rendered_video_frame",
        "scheduled_reaction_avatar_layout": {"selected": True},
        "shorts_policy_compliance": {
            "embedded_cover_frame_retained_as_fallback": True,
            "thumbnail_strategy": "custom_upload_with_rendered_frame_fallback",
        },
    }

    assert short_has_selectable_cover_frame(sidecar) is True


def test_unproven_rendered_frame_does_not_bypass_cover_gate():
    sidecar = {
        "thumbnail_strategy": "rendered_video_frame",
        "scheduled_reaction_avatar_layout": {"selected": False},
        "shorts_policy_compliance": {
            "embedded_cover_frame_retained_as_fallback": True,
            "thumbnail_strategy": "custom_upload_with_rendered_frame_fallback",
        },
    }

    assert short_has_selectable_cover_frame(sidecar) is False


def verified_legacy_cover_sidecar():
    return {
        "output_format": "vertical_short",
        "thumbnail_strategy": "rendered_video_frame",
        "scheduled_reaction_avatar_layout": {"selected": False},
        "shorts_policy_compliance": {
            "embedded_cover_frame_retained_as_fallback": True,
            "thumbnail_strategy": "custom_upload_with_rendered_frame_fallback",
        },
        "thumbnail_frame_seconds": 7.81,
        "output_duration_seconds": 43.387,
        "render_quality_qc": {
            "available": True, "status": "passed", "quality_gate_passed": True,
            "blocking": False, "requires_manual_review": False, "sample_count": 7,
        },
    }


def test_verified_legacy_non_reaction_frame_is_selectable():
    assert short_has_selectable_cover_frame(verified_legacy_cover_sidecar()) is True


@pytest.mark.parametrize("key,value", [
    ("thumbnail_frame_seconds", None), ("thumbnail_frame_seconds", True),
    ("thumbnail_frame_seconds", -1), ("thumbnail_frame_seconds", 43.387),
    ("thumbnail_frame_seconds", float("nan")),
    ("output_duration_seconds", float("inf")),
    ("thumbnail_strategy", "unverified_custom_image"),
    ("shorts_policy_compliance", {}),
])
def test_legacy_cover_rejects_missing_or_invalid_frame_evidence(key, value):
    sidecar = verified_legacy_cover_sidecar()
    sidecar[key] = value
    assert short_has_selectable_cover_frame(sidecar) is False


@pytest.mark.parametrize("key,value", [
    ("available", False), ("status", "failed"), ("quality_gate_passed", False),
    ("blocking", True), ("requires_manual_review", True),
    ("sample_count", 0), ("sample_count", True),
])
def test_legacy_cover_requires_successful_frame_qc(key, value):
    sidecar = verified_legacy_cover_sidecar()
    sidecar["render_quality_qc"][key] = value
    assert short_has_selectable_cover_frame(sidecar) is False


def test_verified_legacy_cover_preserves_editorial_hold(monkeypatch):
    import api

    clip = make_clip(1).model_copy(update={"is_correct": True})
    job = ClipJob(
        id="job-legacy-cover", status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00", clips=[clip],
    )
    sidecar = verified_legacy_cover_sidecar()
    sidecar["editorial_safety"] = {"safe_for_selection": False}
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)
    monkeypatch.setattr(api, "metadata_for_job", lambda _job: {})
    assert "audit editorial" in (youtube_monetization_preflight_issue(job, clip) or "")


def test_monetization_preflight_accepts_v8_transformation_after_documented_rights(monkeypatch):
    """A rights-only render status must not be mislabeled as failed editing."""
    import api

    clip = make_clip(1).model_copy(update={"is_correct": True})
    job = ClipJob(
        id="job-v8-documented-rights",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="short",
            confirm_source_rights=True,
            source_rights_evidence=(
                "Izin komersial terdokumentasi mencakup seluruh audio dan visual sumber"
            ),
            creator_perspective=(
                "Kebaikan disampaikan lembut agar kita saling mengingatkan tanpa menghakimi"
            ),
        ),
        created_at="2026-10-17T00:00:00+00:00",
        updated_at="2026-10-17T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(api, "metadata_for_job", lambda _job: {})
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "duration": 35.25,
            "aspect_ratio": "9:16",
            "thumbnail_strategy": "embedded_shorts_cover_frame",
            "narrative_arc_score": 100,
            "narrative_arc_complete": True,
            "religious_context_safe": True,
            "religious_context_integrity": {"safe_for_automatic_export": True},
            "source_provenance": {"uploaded_source": False},
            "editorial_framing": {
                "enabled": True,
                "content_derived": True,
                "generated_for_this_clip": False,
                "human_creator_perspective_present": True,
                "editorial_angle": "Sudut editorial spesifik yang berasal dari masukan kreator",
                "transformation_contract": {
                    "passed": True,
                    "adds_interpretive_value": True,
                },
            },
            "auditor_identity": {
                "name": "Fendy",
                "display_signature": "FENDY AUDIT",
                "audit_id": "FND-V8-RIGHTS",
                "visible_video_signature": True,
            },
            "codex_growth_blueprint": {"version": 4},
            "monetization_readiness": {
                "status": "blocked_unverified_rights",
                "eligible_for_private_upload_review": False,
                "audit_version": 8,
                "originality_score": 13,
                "minimum_originality_score": 7,
                "substantive_transformation": True,
                "signals": {
                    "enhanced_edit": True,
                    "editorial_hook_and_context": True,
                    "original_core_message": True,
                    "cohesive_editorial_arc": True,
                    "content_timed_editing": True,
                    "content_adaptive_visual_direction": True,
                    "substantive_visual_edits": True,
                    "visible_editorial_interpretation": True,
                    "substantive_editorial_contract": True,
                },
            },
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None


def test_monetization_preflight_keeps_v8_failed_transformation_blocked(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-v8-failed-transformation",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-10-17T00:00:00+00:00",
        updated_at="2026-10-17T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "source_provenance": {"uploaded_source": False},
            "auditor_identity": {
                "name": "Fendy",
                "display_signature": "FENDY AUDIT",
                "audit_id": "FND-V8-FAILED",
                "visible_video_signature": True,
            },
            "codex_growth_blueprint": {"version": 4},
            "monetization_readiness": {
                "status": "blocked_unverified_rights",
                "eligible_for_private_upload_review": False,
                "audit_version": 8,
                "originality_score": 12,
                "minimum_originality_score": 7,
                "substantive_transformation": True,
                "signals": {
                    "enhanced_edit": True,
                    "editorial_hook_and_context": True,
                    "original_core_message": True,
                    "cohesive_editorial_arc": True,
                    "content_timed_editing": True,
                    "content_adaptive_visual_direction": False,
                    "visible_editorial_interpretation": True,
                    "substantive_editorial_contract": True,
                },
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "gaya visual belum tercatat mengikuti isi cerita" in issue


def test_monetization_preflight_accepts_confirmed_trusted_owned_channel(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-trusted-owned-channel",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setenv("YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS", "UC-owned-studio")
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {
            "channel_id": "UC-owned-studio",
            "uploader": "Studio Milik Fendy",
            "license": "Standard YouTube License",
        },
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "monetization_readiness": {"eligible_for_private_upload_review": True}
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None


def test_internal_fyp_score_does_not_block_otherwise_eligible_private_upload(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-low-internal-score",
        status="completed",
        request=ClipJobRequest(source_file="/tmp/owned-source.mp4"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 42,
            "duration": 35,
            "aspect_ratio": "9:16",
            "thumbnail_strategy": "embedded_shorts_cover_frame",
            "religious_context_safe": True,
            "monetization_readiness": {
                "audit_version": 1,
                "eligible_for_private_upload_review": True,
            },
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None


def test_automatic_rebuild_private_upload_requires_explicit_review(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_review.mp4",
        url="/outputs/demo/long_animate_review.mp4",
        size_bytes=1,
        is_correct=False,
    )
    job = ClipJob(
        id="job-automatic-review",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="original_rebuild",
            automatic_topic_rebuild=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: {})
    monkeypatch.setattr(api, "metadata_for_job", lambda _job: {})

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "centang review hasil, fakta, dan hak penggunaan" in issue


def test_metadata_for_rebuild_falls_back_to_render_sidecar(monkeypatch, tmp_path):
    import api

    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)
    clip_dir = tmp_path / "demo"
    clip_dir.mkdir()
    clip = ClipFile(
        name="long_animate_review.mp4",
        url="/outputs/demo/long_animate_review.mp4",
        size_bytes=1,
    )
    (clip_dir / "long_animate_review.json").write_text(
        json.dumps(
            {
                "source_provenance": {
                    "title": "Sumber riset",
                    "creator": "Kreator",
                    "url": "https://youtu.be/source",
                    "license": "Creative Commons Attribution license (reuse allowed)",
                }
            }
        ),
        encoding="utf-8",
    )
    job = ClipJob(
        id="job-sidecar-metadata",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="original_rebuild",
            automatic_topic_rebuild=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    metadata = api.metadata_for_job(job)

    assert metadata["license"] == "Creative Commons Attribution license (reuse allowed)"
    assert metadata["uploader"] == "Kreator"


def test_reviewed_source_free_automatic_rebuild_can_enter_private_review(monkeypatch):
    import api

    clip = ClipFile(
        name="long_animate_review.mp4",
        url="/outputs/demo/long_animate_review.mp4",
        size_bytes=1,
        is_correct=True,
    )
    job = ClipJob(
        id="job-reviewed-automatic",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="original_rebuild",
            automatic_topic_rebuild=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "production_model": "codex_original_rebuild_v1",
        "source_provenance": {
            "license": "Creative Commons Attribution license (reuse allowed)",
            "license_metadata_verified": True,
            "research_only_source": True,
            "source_audio_or_video_used_in_output": False,
        },
        "original_rebuild": {
            "source_audio_in_output": False,
            "source_video_in_output": False,
            "source_voice_cloned": False,
            "human_factual_review_required": True,
            "longest_verbatim_token_run": 3,
            "maximum_verbatim_token_run": 10,
        },
        "growth_readiness": {"quality_gate_passed": True},
        "story_arc": [
            {"voice_provider": "edge_neural"},
            {"voice_provider": "edge_neural"},
            {"voice_provider": "edge_neural"},
        ],
        "final_qc": {"passed": True},
        "cold_open_contract": {"quality_gate_passed": True},
        "altered_content_disclosure_required": True,
        "synthetic_content": {"ai_or_procedural_images": True},
        "asset_license_ledger": {
            "complete": False,
            "entries": [
                {"asset_class": name, "commercial_use_basis": "reviewed before private upload", "proof_reference": ""}
                for name in ("research_source", "script", "visuals", "voice", "music")
            ],
        },
        "monetization_readiness": {
            "status": "blocked_unverified_rights",
            "eligible_for_private_upload_review": False,
            "substantive_transformation": True,
            "originality_score": 8,
            "minimum_originality_score": 5,
            "audit_version": 6,
            "signals": {"enhanced_edit": True},
        },
        "auditor_identity": {
            "name": "Fendy",
            "display_signature": "FENDY AUDIT",
            "audit_id": "FND-TEST-REVIEW",
            "visible_video_signature": True,
        },
        "codex_growth_blueprint": {"version": 1},
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license (reuse allowed)"},
    )

    assert reviewed_automatic_rebuild_for_private_upload(
        job, clip, sidecar, metadata={"license": sidecar["source_provenance"]["license"]}
    )
    assert youtube_monetization_preflight_issue(job, clip) is None


def test_monetization_preflight_requires_explicit_url_rights_confirmation(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-unconfirmed-url-rights",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "bukan bukti" in issue
    assert "hak audio dan visual" in issue


def test_monetization_preflight_requires_documented_rights_reference(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-rights-checkbox-only",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            confirm_source_rights=True,
            creator_perspective=(
                "Menurut saya konteks pembahasan ini penting agar maknanya tidak terpotong"
            ),
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "checkbox izin belum cukup" in issue
    assert "minimal enam kata" in issue


def test_monetization_preflight_requires_automatic_editorial_perspective(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-no-human-perspective",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            confirm_source_rights=True,
            source_rights_evidence="Izin tertulis audio visual diterima dari pemilik",
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "perspektif editorial otomatis belum ditemukan" in issue


def test_missing_automatic_editorial_perspective_offers_targeted_repair():
    clip = make_clip(1)
    job = ClipJob(
        id="job-editorial-repair",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/source", clip_mode="short"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    issue = (
        "Upload diblokir: perspektif editorial otomatis belum ditemukan pada hasil "
        "render. Render ulang dengan AI aktif agar analisis spesifik isi video tampil "
        "sebagai kartu editorial."
    )

    assert clip_automatic_repair_available(job, clip, issue) is True


def test_automatic_editorial_perspective_accepts_grounded_ai_card():
    assert automatic_editorial_perspective_ready(
        {
            "editorial_framing": {
                "enabled": True,
                "content_derived": True,
                "generated_for_this_clip": True,
                "editorial_angle": "Konteks ini menunjukkan dampak keputusan pada kehidupan keluarga sehari-hari",
                "transformation_contract": {
                    "passed": True,
                    "adds_interpretive_value": True,
                },
            }
        }
    )


def test_monetization_preflight_blocks_high_risk_tv_reupload_even_when_confirmed(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-claimed-tv-source",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {
            "license": "Creative Commons Attribution license",
            "title": "Sintya Marisca - Islam Itu Indah 7 Feb 2k20",
            "uploader": "Sintya Marisca Support",
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""

    assert "berisiko tinggi terkena Content ID" in issue
    assert "Label CC" in issue


def test_monetization_preflight_blocks_short_outside_official_technical_limits(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-invalid-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 90,
            "aspect_ratio": "9:16",
            "duration": 181,
            "thumbnail_strategy": "embedded_shorts_cover_frame",
            "monetization_readiness": {"eligible_for_private_upload_review": True},
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "181.0 detik" in issue
    assert "180 detik" in issue


def test_monetization_preflight_rechecks_legacy_growth_audit_against_current_limit(
    monkeypatch,
):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-legacy-sixty-second-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    sidecar = {
        "output_format": "vertical_short",
        "score": 90,
        "aspect_ratio": "9:16",
        "duration": 120,
        "thumbnail_strategy": "embedded_shorts_cover_frame",
        "shorts_policy_compliance": {
            "duration_within_official_limit": True,
            "duration_within_growth_window": False,
            "fendy_clipper_max_seconds": 90,
        },
        "monetization_readiness": {"eligible_for_private_upload_review": True},
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    assert youtube_monetization_preflight_issue(job, clip) is None

    sidecar["duration"] = 181
    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "180 detik" in issue


def test_monetization_preflight_does_not_treat_low_fyp_score_as_platform_rule(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-low-fyp-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 58,
            "monetization_readiness": {"eligible_for_private_upload_review": True},
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None


def test_monetization_preflight_blocks_short_with_low_retention_readiness(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-low-retention-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 91,
            "retention_score": 47,
            "monetization_readiness": {"eligible_for_private_upload_review": True},
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "retention 30 detik 47/58" in issue
    assert "perkembangan beat" in issue


def test_monetization_preflight_blocks_short_with_incomplete_narrative_arc(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-incomplete-narrative-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 91,
            "narrative_arc_score": 82,
            "narrative_arc_complete": False,
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "hook, konteks, konflik, jawaban, dan ending kuat" in issue


def test_reviewed_quality_only_short_can_enter_private_upload_review(monkeypatch):
    import api

    clip = make_clip(1).model_copy(update={"is_correct": True})
    job = ClipJob(
        id="job-reviewed-quality-fallback",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "output_format": "vertical_short",
        "score": 82,
        "boundary_quality": "payoff_tuntas",
        "key_point_score": 59,
        "retention_score": 95,
        "narrative_arc_score": 78,
        "narrative_arc_complete": False,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "monetization_readiness": {"eligible_for_private_upload_review": True},
    }
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    assert reviewed_quality_only_short_for_private_upload(clip, sidecar) is True
    assert youtube_monetization_preflight_issue(job, clip) is None


def test_quality_only_short_stays_blocked_without_human_review(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-unreviewed-quality-fallback",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "output_format": "vertical_short",
        "boundary_quality": "payoff_tuntas",
        "key_point_score": 86,
        "retention_score": 86,
        "narrative_arc_score": 82,
        "narrative_arc_complete": False,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "monetization_readiness": {"eligible_for_private_upload_review": True},
    }
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    assert reviewed_quality_only_short_for_private_upload(clip, sidecar) is False
    assert "alur Short belum lengkap" in (
        youtube_monetization_preflight_issue(job, clip) or ""
    )


def test_scheduled_score_80_fallback_can_auto_upload_after_all_safety_gates(monkeypatch):
    import api

    clip = make_clip(1).model_copy(
        update={
            "fyp_score": 80,
            "growth_quality_gate_passed": False,
            "render_qc_passed": True,
        }
    )
    request = make_monetization_ready_url_request(
        scheduled_public_source_credit=True,
        scheduled_human_editor=True,
    )
    job = ClipJob(
        id="job-scheduled-score-floor",
        status="completed",
        request=request,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "output_format": "vertical_short",
        "boundary_quality": "payoff_tuntas",
        "key_point_score": 65,
        "retention_score": 84,
        "narrative_arc_score": 55,
        "narrative_arc_complete": False,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "editorial_safety": {"safe_for_selection": True},
        "advertiser_suitability": {"automatic_selection_allowed": True},
        "duration": 31,
        "aspect_ratio": "9:16",
        "thumbnail_strategy": "embedded_shorts_cover_frame",
        "source_provenance": {"uploaded_source": True},
        "monetization_readiness": {
            "audit_version": 1,
            "eligible_for_private_upload_review": True,
            "signals": {"enhanced_edit": True, "substantive_visual_edits": True},
            "originality_score": 7,
            "minimum_originality_score": 3,
        },
    }
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)
    monkeypatch.setattr(api, "best_youtube_clip_urls", lambda _job, _count: [clip.url])

    assert scheduled_score_floor_short_for_automatic_upload(job, clip, sidecar) is True
    assert youtube_monetization_preflight_issue(job, clip) is None
    assert api.best_automatic_upload_clip_urls(job, 1) == [clip.url]


def test_displayed_fyp_score_86_uploads_while_score_71_is_skipped(monkeypatch):
    import api

    strong = make_clip(1).model_copy(
        update={
            "fyp_score": 86,
            "growth_quality_gate_passed": False,
            "render_qc_passed": False,
        }
    )
    weak = make_clip(2).model_copy(
        update={"fyp_score": 71, "growth_quality_gate_passed": False}
    )
    job = ClipJob(
        id="job-displayed-score-floor",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[strong, weak],
        candidates=[make_candidate(1, 86), make_candidate(2, 71)],
    )
    sidecar = {
        "output_format": "vertical_short",
        "output_duration_seconds": 31.27,
        "aspect_ratio": "9:16",
        "thumbnail_strategy": "embedded_shorts_cover_frame",
        "boundary_quality": "payoff_tuntas",
        "key_point_score": 71,
        "retention_score": 79,
        "narrative_arc_score": 82,
        "narrative_arc_complete": False,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "editorial_safety": {"safe_for_selection": True},
        "advertiser_suitability": {"automatic_selection_allowed": True},
        "render_quality_qc": {"passed": False, "blocking": False},
        "editorial_framing": {
            "enabled": True,
            "content_derived": True,
            "generated_for_this_clip": True,
            "editorial_angle": "Sudut editorial khusus yang berasal dari isi sumber",
            "transformation_contract": {
                "passed": True,
                "adds_interpretive_value": True,
                "takeaway_grounded_in_source": True,
            },
        },
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)
    monkeypatch.setattr(api, "metadata_for_job", lambda _job: {})
    monkeypatch.setattr(
        api,
        "best_youtube_clip_urls",
        lambda _job, _count: [strong.url, weak.url],
    )

    assert audited_score_floor_short_for_automatic_upload(job, strong, sidecar) is True
    assert audited_score_floor_short_for_automatic_upload(job, weak, sidecar) is False
    assert youtube_monetization_preflight_issue(job, strong) is None
    assert api.best_automatic_upload_clip_urls(job, 2) == [strong.url]


def test_scheduled_quality_fallback_does_not_relax_score_or_editorial_safety():
    base_clip = make_clip(1).model_copy(
        update={"growth_quality_gate_passed": False, "render_qc_passed": True}
    )
    job = ClipJob(
        id="job-scheduled-unsafe-floor",
        status="completed",
        request=ClipJobRequest(
            source_file="/tmp/owned.mp4",
            scheduled_public_source_credit=True,
            scheduled_human_editor=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[base_clip],
    )
    sidecar = {
        "output_format": "vertical_short",
        "boundary_quality": "payoff_tuntas",
        "key_point_score": 90,
        "retention_score": 90,
        "narrative_arc_score": 80,
        "narrative_arc_complete": False,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "editorial_safety": {"safe_for_selection": True},
        "advertiser_suitability": {"automatic_selection_allowed": True},
    }

    below_floor = base_clip.model_copy(update={"fyp_score": 79})
    unsafe = base_clip.model_copy(update={"fyp_score": 80})
    unsafe_sidecar = {
        **sidecar,
        "editorial_safety": {"safe_for_selection": False},
    }
    assert scheduled_score_floor_short_for_automatic_upload(job, below_floor, sidecar) is False
    assert scheduled_score_floor_short_for_automatic_upload(job, unsafe, unsafe_sidecar) is False


def test_monetization_preflight_blocks_short_with_dangling_religious_context(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-dangling-kajian-short",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 91,
            "narrative_arc_score": 100,
            "narrative_arc_complete": True,
            "religious_context_safe": False,
            "religious_context_integrity": {
                "safe_for_automatic_export": False,
                "quoted_claim_incomplete": True,
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "konteks kajian tidak utuh" in issue
    assert "atribusi, syarat, dan penjelasannya lengkap" in issue


def test_monetization_preflight_requires_explicit_review_for_religious_claim_packet(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-religious-claim-review",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    sidecar = {
        "output_format": "vertical_short",
        "score": 91,
        "duration": 38,
        "aspect_ratio": "9:16",
        "thumbnail_strategy": "embedded_shorts_cover_frame",
        "narrative_arc_score": 100,
        "narrative_arc_complete": True,
        "religious_context_safe": True,
        "religious_context_integrity": {"safe_for_automatic_export": True},
        "religious_claim_review": {
            "review_required": True,
            "risk_level": "high",
            "recommended_decision": "manual_review_before_private_upload",
        },
        "shorts_policy_compliance": {"duration_within_official_limit": True},
        "monetization_readiness": {"eligible_for_private_upload_review": True},
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "selesaikan checklist review" in issue

    reviewed_clip = clip.model_copy(update={"is_correct": True})
    reviewed_job = job.model_copy(update={"clips": [reviewed_clip]})
    reviewed_issue = youtube_monetization_preflight_issue(reviewed_job, reviewed_clip)
    assert reviewed_issue is None


def test_monetization_preflight_accepts_legacy_compilation_story_arc(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-legacy-compilation",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "landscape_compilation",
            "monetization_readiness": {
                "eligible_for_private_upload_review": False,
                "originality_score": 5,
                "minimum_originality_score": 4,
                "signals": {
                    "enhanced_edit": True,
                    "substantive_visual_edits": False,
                    "structured_story_arc": True,
                    "editorial_hook_and_context": True,
                    "original_core_message": True,
                    "custom_thumbnail_strategy": True,
                },
            },
        },
    )

    assert youtube_monetization_preflight_issue(job, clip) is None


def test_monetization_preflight_v5_requires_chapter_specific_framing(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-template-compilation",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "landscape_compilation",
            "monetization_readiness": {
                "eligible_for_private_upload_review": False,
                "audit_version": 5,
                "signals": {
                    "enhanced_edit": True,
                    "cohesive_editorial_arc": True,
                    "content_timed_editing": True,
                    "content_adaptive_visual_direction": True,
                    "structured_story_arc": True,
                    "chapter_specific_editorial_framing": False,
                },
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "framing editorial" in issue
    assert "setiap bab" in issue


def test_monetization_preflight_explains_when_enhanced_edit_is_actually_missing(monkeypatch):
    import api

    clip = make_clip(1)
    job = ClipJob(
        id="job-no-enhanced-edit",
        status="completed",
        request=make_monetization_ready_url_request(),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(
        api,
        "metadata_for_job",
        lambda _job: {"license": "Creative Commons Attribution license"},
    )
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "output_format": "vertical_short",
            "score": 90,
            "monetization_readiness": {
                "eligible_for_private_upload_review": False,
                "originality_score": 4,
                "minimum_originality_score": 3,
                "signals": {
                    "enhanced_edit": False,
                    "substantive_visual_edits": True,
                },
            },
        },
    )

    issue = youtube_monetization_preflight_issue(job, clip) or ""
    assert "Enhanced Edit tidak aktif" in issue


def test_realistic_background_change_requires_disclosure(monkeypatch):
    import api

    clip = make_clip(1)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {"background_replaced": True},
    )

    assert clip_requires_altered_content_disclosure(clip) is True


def test_caption_layout_change_does_not_require_ai_disclosure(monkeypatch):
    import api

    clip = make_clip(1)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {"adaptive_text_split": {"enabled": True}},
    )

    assert clip_requires_altered_content_disclosure(clip) is False


def test_combined_job_highlight_metadata_is_not_marked_as_short():
    clip = ClipFile(
        name="highlight_5menit_poin-penting.mp4",
        url="/outputs/demo/clips/highlight_5menit_poin-penting.mp4",
        size_bytes=1,
        title="Lima Poin Penting #Shorts",
        social_caption="Ringkasan poin paling penting.\n\n#islam #shorts",
    )
    job = ClipJob(
        id="job-highlight",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/demo",
            clip_mode="short",
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    assert default_youtube_title(job, clip, 1) == "Lima Poin Penting"
    assert "shorts" not in {tag.lower() for tag in default_youtube_tags(job, clip)}


def test_uploader_preserves_long_form_highlight_title(tmp_path):
    video = tmp_path / "highlight_5menit_poin-penting.mp4"
    video.write_bytes(b"x")

    title, _description = normalized_upload_metadata(
        video,
        "Lima Poin Penting #Shorts",
        "Ringkasan video.",
    )

    assert title == "Lima Poin Penting"


def test_generate_youtube_description_uses_llm(monkeypatch):
    import api

    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Judul Clip",
        social_caption="Caption lama.",
    )
    monkeypatch.setenv("TELEGRAM_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("TELEGRAM_AI_MODEL", "deepseek-v4-flash:cloud")
    monkeypatch.delenv("YOUTUBE_DESCRIPTION_AI_BASE_URL", raising=False)
    monkeypatch.delenv("YOUTUBE_DESCRIPTION_AI_MODEL", raising=False)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {"thumbnail_headline": "Salah Langkah, Salah Pandang"},
    )

    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/demo",
            ai_enabled=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
        candidates=[make_candidate(1, 90)],
    )

    def fake_chat_completion(config, messages):
        assert config.base_url == "http://127.0.0.1:11434/v1"
        assert config.model == "deepseek-v4-flash:cloud"
        assert "Judul kerja klip (hanya petunjuk, wajib ditulis ulang): Judul Clip" in messages[-1]["content"]
        assert "Headline frame cover yang sudah tertanam: Salah Langkah, Salah Pandang" in messages[-1]["content"]
        assert "Selaraskan title dengan headline frame cover" in messages[-1]["content"]
        return '{"title": "Nasihat Singkat Tentang Asef", "description": "Klip ini menjelaskan nasihat penting dengan konteks yang mudah dipahami. Simak poin utamanya agar pesan yang disampaikan dapat diterapkan dengan tepat.", "hashtags": ["#islam", "#nasihat", "#hikmah", "#shorts"]}'

    monkeypatch.setattr(api, "chat_completion", fake_chat_completion)

    assert generate_youtube_description(job, clip, ["islam", "shorts"]) == (
        "Nasihat penting dengan konteks yang mudah dipahami.\n\n"
        "Simak poin utamanya agar pesan yang disampaikan dapat diterapkan dengan tepat."
        "\n\n#islam #nasihat #hikmah #shorts"
    )

    assert generate_youtube_metadata(job, clip, ["islam", "shorts"]) == {
        "title": "Nasihat Singkat Tentang Asef #Shorts",
        "description": (
            "Nasihat penting dengan konteks yang mudah dipahami.\n\n"
            "Simak poin utamanya agar pesan yang disampaikan dapat diterapkan dengan tepat."
            "\n\n#islam #nasihat #hikmah #shorts"
        ),
        "hashtags": ["islam", "nasihat", "hikmah", "shorts"],
    }


def test_generate_youtube_metadata_accepts_indonesian_ollama_keys(monkeypatch):
    import api

    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=1,
        title="Judul Clip",
    )
    monkeypatch.setenv("TELEGRAM_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("TELEGRAM_AI_MODEL", "deepseek-v4-flash:cloud")
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo", ai_enabled=True),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    monkeypatch.setattr(
        api,
        "chat_completion",
        lambda config, messages: '{"judul": "Pelajaran Rezeki Hari Ini", "deskripsi": "Renungan ini membahas makna rezeki dan pentingnya rasa syukur dalam kehidupan. Pesannya mengajak kita melihat nikmat dengan hati yang lebih jernih.", "tagar": "#rezeki #syukur #islam #shorts"}',
    )

    assert generate_youtube_metadata(job, clip, ["islam", "shorts"]) == {
        "title": "Pelajaran Rezeki Hari Ini #Shorts",
        "description": (
            "Renungan ini membahas makna rezeki dan pentingnya rasa syukur dalam kehidupan.\n\n"
            "Pesannya mengajak kita melihat nikmat dengan hati yang lebih jernih."
            "\n\n#rezeki #syukur #islam #shorts"
        ),
        "hashtags": ["rezeki", "syukur", "islam", "shorts"],
    }


def test_generate_youtube_metadata_falls_back_when_primary_model_fails(monkeypatch):
    import api

    clip = ClipFile(name="clip_01.mp4", url="/outputs/demo/clips/clip_01.mp4", size_bytes=1, title="Judul Clip")
    monkeypatch.setenv("TELEGRAM_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("TELEGRAM_AI_MODEL", "deepseek-v4-flash:cloud")
    monkeypatch.setenv("TELEGRAM_AI_FALLBACK_MODELS", "llama3:latest")
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo", ai_enabled=True),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )

    def fake_chat_completion(config, messages):
        if config.model == "deepseek-v4-flash:cloud":
            raise ValueError("this model requires a subscription")
        assert config.model == "llama3:latest"
        return '{"title": "Nasihat Baru yang Layak Diperhatikan", "description": "Model fallback menjelaskan inti nasihat secara segar berdasarkan konteks klip. Deskripsi ini tetap ringkas, informatif, dan tidak mengambil metadata lama.", "hashtags": ["#nasihat", "#islam", "#hikmah", "#shorts"]}'

    monkeypatch.setattr(api, "chat_completion", fake_chat_completion)

    assert generate_youtube_metadata(job, clip, ["islam"]) == {
        "title": "Nasihat Baru yang Layak Diperhatikan #Shorts",
        "description": (
            "Model fallback menjelaskan inti nasihat secara segar berdasarkan konteks klip.\n\n"
            "Deskripsi ini tetap ringkas, informatif, dan tidak mengambil metadata lama."
            "\n\n#nasihat #islam #hikmah #shorts"
        ),
        "hashtags": ["nasihat", "islam", "hikmah", "shorts"],
    }


def test_original_rebuild_upload_metadata_falls_back_to_hashed_render_script(monkeypatch):
    import api

    script = (
        "Banyak orang mengira semua amal selesai setelah ibadah dilakukan. "
        "Padahal, makna muqarrabin mengajak kita menilai kembali hubungan antara iman dan amal. "
        "Perbedaan antara dakwah dan iman perlu dipahami melalui konteks yang utuh. "
        "Dari sana, pelajaran hidup dapat diterapkan tanpa membuat kesimpulan yang tergesa-gesa."
    )
    clip = ClipFile(
        name="long_animate_refleksi-iman.mp4",
        url="/outputs/demo/long_animate_refleksi-iman.mp4",
        size_bytes=1,
        title="Memahami Hubungan Iman dan Amal",
        is_correct=True,
    )
    job = ClipJob(
        id="job-rebuild-metadata-fallback",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source",
            clip_mode="original_rebuild",
            automatic_topic_rebuild=True,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    sidecar = {
        "production_model": "codex_original_rebuild_v1",
        "title": clip.title,
        "hook": "Apa hubungan iman dan amal?",
        "core_message": "Iman dan amal perlu dipahami dalam konteks yang utuh.",
        "text": script,
        "source_provenance": {
            "research_only_source": True,
            "source_audio_or_video_used_in_output": False,
        },
        "original_rebuild": {
            "generated_script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
            "source_audio_in_output": False,
            "source_video_in_output": False,
            "source_voice_cloned": False,
        },
    }
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _clip: sidecar)

    metadata = original_rebuild_upload_metadata_fallback(
        job,
        clip,
        ["viralindonesia", "trendingindonesia"],
    )

    assert metadata is not None
    assert metadata["title"] == "Memahami Hubungan Iman dan Amal"
    assert "\n\n" in str(metadata["description"])
    assert len(metadata["hashtags"]) >= 3
    assert "Iman" in metadata["hashtags"]


def test_youtube_upload_metadata_uses_rebuild_fallback_when_ollama_is_unavailable(monkeypatch):
    import api

    script = " ".join(
        [
            "Naskah rebuild ini dibuat baru untuk mengulas makna iman dan amal secara kontekstual.",
            "Setiap bagian menyusun pertanyaan, penjelasan, dan kesimpulan tanpa memakai media sumber.",
            "Hasil akhirnya mengajak penonton memeriksa pesan secara utuh sebelum menarik kesimpulan.",
        ]
    )
    clip = ClipFile(
        name="long_animate_naskah-baru.mp4",
        url="/outputs/demo/long_animate_naskah-baru.mp4",
        size_bytes=1,
        title="Menilai Iman dan Amal Secara Utuh",
        is_correct=True,
    )
    job = ClipJob(
        id="job-rebuild-provider-down",
        status="completed",
        request=ClipJobRequest(clip_mode="original_rebuild"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    monkeypatch.setattr(api, "generate_youtube_metadata", lambda *_args: None)
    monkeypatch.setattr(
        api,
        "clip_sidecar_payload",
        lambda _clip: {
            "production_model": "codex_original_rebuild_v1",
            "title": clip.title,
            "text": script,
            "source_provenance": {
                "research_only_source": True,
                "source_audio_or_video_used_in_output": False,
            },
            "original_rebuild": {
                "generated_script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
                "source_audio_in_output": False,
                "source_video_in_output": False,
                "source_voice_cloned": False,
            },
        },
    )

    metadata, source = youtube_upload_metadata(job, clip, ["islam", "highlight"])

    assert metadata is not None
    assert source == "original_rebuild_render"


def test_generate_youtube_metadata_retries_incomplete_output_then_uses_fallback(monkeypatch):
    import api

    clip = ClipFile(name="clip_01.mp4", url="/outputs/demo/clips/clip_01.mp4", size_bytes=1, title="Judul Kerja")
    monkeypatch.setenv("TELEGRAM_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("TELEGRAM_AI_MODEL", "primary-model")
    monkeypatch.setenv("TELEGRAM_AI_FALLBACK_MODELS", "indonesian-local")
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo", ai_enabled=True),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    calls: list[str] = []

    def fake_chat_completion(config, messages):
        calls.append(config.model)
        if config.model == "primary-model":
            return '{"title": "Terlalu Pendek", "description": "Pendek.", "hashtags": []}'
        return (
            '{"title": "Hikmah Kesabaran Saat Ujian Terasa Berat", '
            '"description": "Klip ini mengajak kita memahami kesabaran ketika ujian terasa berat. '
            'Pesannya menunjukkan bahwa proses sulit tetap dapat menyimpan hikmah yang bermakna.", '
            '"hashtags": ["#Sabar", "#UjianHidup", "#Hikmah", "#Shorts"]}'
        )

    monkeypatch.setattr(api, "chat_completion", fake_chat_completion)

    result = generate_youtube_metadata(job, clip, [])

    assert calls[:2] == ["primary-model", "primary-model"]
    assert "indonesian-local" in calls
    assert result is not None
    assert result["hashtags"] == ["Sabar", "UjianHidup", "Hikmah", "Shorts"]


def test_openrouter_is_first_and_ollama_is_metadata_fallback(monkeypatch):
    import api

    clip = ClipFile(name="clip_01.mp4", url="/outputs/demo/clips/clip_01.mp4", size_bytes=1, title="Judul Kerja")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "google/gemini-test")
    monkeypatch.setenv("TELEGRAM_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("TELEGRAM_AI_MODEL", "llama-local")
    monkeypatch.setenv("TELEGRAM_AI_FALLBACK_MODELS", "llama-local")
    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/demo", ai_enabled=True),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[clip],
    )
    calls: list[tuple[str, str]] = []

    def fake_chat_completion(config, messages):
        calls.append((config.base_url, config.model))
        if "openrouter.ai" in config.base_url:
            raise ValueError("OpenRouter temporary failure")
        return (
            '{"title": "Pelajaran Penting dari Konteks Klip Ini", '
            '"description": "AI lokal membaca konteks klip dan menuliskan kembali inti pesannya secara akurat. '
            'Hasil ini dipakai hanya setelah OpenRouter tidak dapat menyelesaikan permintaan.", '
            '"hashtags": ["#Pelajaran", "#KonteksVideo", "#Hikmah", "#Shorts"]}'
        )

    monkeypatch.setattr(api, "chat_completion", fake_chat_completion)

    providers = youtube_metadata_provider_configs(job)
    result = generate_youtube_metadata(job, clip, [])

    assert [name for name, _config, _models in providers] == ["OpenRouter", "Ollama"]
    assert calls[0] == ("https://openrouter.ai/api/v1", "google/gemini-test")
    assert calls[1] == ("http://127.0.0.1:11434/v1", "llama-local")
    assert result is not None
    assert result["hashtags"] == ["Pelajaran", "KonteksVideo", "Hikmah", "Shorts"]


def test_normalized_generated_metadata_accepts_nested_ollama_payload():
    payload = {
        "metadata": {
            "judul_video": "Sabar Saat Ujian Mengubah Cara Kita Melihat Hidup",
            "deskripsi_video": (
                "Klip ini membahas bagaimana kesabaran menjaga hati ketika ujian datang. "
                "Pesannya mengajak penonton memahami hikmah tanpa mengabaikan proses yang berat."
            ),
            "tags": ["#Sabar", "#UjianHidup", "#HikmahIslam", "#Shorts"],
        }
    }

    assert normalized_generated_metadata(payload, is_compilation=False) == {
        "title": "Sabar Saat Ujian Mengubah Cara Kita Melihat Hidup #Shorts",
        "description": (
            "Bagaimana kesabaran menjaga hati ketika ujian datang.\n\n"
            "Pesannya mengajak penonton memahami hikmah tanpa mengabaikan proses yang berat."
            "\n\n#Sabar #UjianHidup #HikmahIslam #Shorts"
        ),
        "hashtags": ["Sabar", "UjianHidup", "HikmahIslam", "Shorts"],
    }


def test_short_title_trim_does_not_leave_dangling_connector():
    source = (
        "Kenyataan Tidak Pernah Menyakiti, yang Terluka Adalah "
        "Perasaan yang Kita Bangun Terlalu Tinggi"
    )

    for title_builder, max_length in (
        (youtube_shorts_title, 78),
        (uploader_youtube_shorts_title, 100),
    ):
        title = title_builder(source)
        visible_title = title.removesuffix(" #Shorts")

        assert len(title) <= max_length
        assert visible_title.casefold().split()[-1] not in {
            "adalah",
            "dan",
            "dengan",
            "karena",
            "tidak",
            "yang",
        }


def test_normalized_generated_metadata_rejects_incomplete_title_ending():
    payload = {
        "title": "Mengapa Nasihat Baik Ini Justru Tidak",
        "description": (
            "Klip ini membahas alasan sebuah nasihat perlu dipahami dalam konteks yang utuh. "
            "Penonton diajak melihat inti pesan sebelum menarik kesimpulan dari potongan video."
        ),
        "hashtags": ["#Nasihat", "#Konteks", "#HikmahIslam", "#Shorts"],
    }

    assert normalized_generated_metadata(payload, is_compilation=False) is None


@pytest.mark.parametrize(
    "title",
    [
        "Mengapa Saya Hidup Saya Nggak Ngeruti Hidup Anda",
        "Mengaku Turyanya Rasul, Apa Itu Sebenarnya?",
        "DI SEJAK BAIK DIRENCANAKAN MAU JADILAH JIHAD",
        "Orang Dabu Singkat Ini Dulu Tidak Menunggu Enam Bulan",
        "Soalnya Kini Ke Ikam: Ilmu Noko dan Hikmah Roh Hidup",
        "Sederah yang Dipilihkan Allah, Kenapa Masjid Cunyadin Dipilih?",
        "Cari Menantu yang Takat kepada Allah",
    ],
)
def test_public_title_quality_rejects_observed_asr_debris(title):
    assert public_title_quality_issue(title) is not None


def test_public_title_quality_accepts_clear_specific_title():
    assert (
        public_title_quality_issue(
            "Bicara Buruk Bisa Menghapus Nilai Amal Ibadah"
        )
        is None
    )


def test_direct_uploader_title_gate_matches_recovery_policy():
    assert upload_title_quality_issue(
        "Mengaku Turyanya Rasul, Apa Itu Sebenarnya?"
    )
    assert upload_title_quality_issue(
        "Bicara Buruk Bisa Menghapus Nilai Amal Ibadah"
    ) is None


def test_normalized_generated_metadata_deduplicates_required_title_hashtags():
    payload = {
        "title": "Jamaat Tablek dan Makna Sabar #shorts #ISLAM",
        "description": (
            "Kesabaran membantu menjaga hati ketika ujian datang dalam kehidupan. "
            "Pesan ini mengajak kita memahami proses tanpa mengabaikan beratnya keadaan."
        ),
        "hashtags": ["#Sabar", "#UjianHidup", "#Islam", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    assert result["title"] == "Jamaah Tablig dan Makna Sabar #Shorts"


def test_normalized_metadata_removes_generic_title_tail_and_english_leak():
    payload = {
        "title": (
            "Harta Waris Belum Dibagi, Bolehkah Disedekahkan? "
            "Penjelasan Lengkap"
        ),
        "description": (
            "Harta waris yang belum dibagi masih memuat hak para ahli waris. "
            "Setelah menerima bagiannya, setiap ahli waris dapat bersedekah tanpa restriction."
        ),
        "hashtags": ["#HartaWaris", "#HakAhliWaris", "#Sedekah", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    assert result["title"] == "Harta Waris Belum Dibagi, Bolehkah Disedekahkan? #Shorts"
    assert len(str(result["title"])) <= 78
    assert "restriction" not in str(result["description"])
    assert "tanpa batasan" in str(result["description"])


def test_normalized_metadata_rejects_obviously_garbled_public_copy():
    payload = {
        "title": "Peran Pemimpin Pesantren dalam Menjaga Amanah",
        "description": (
            "Pesantren tidak lakhsparan diri sendiri tanpa izin Allah. "
            "Pembahasan ini menekankan pentingnya koordinasi keluarga dan komunitas."
        ),
        "hashtags": ["#Pesantren", "#Tarbiyah", "#PendidikanIslam", "#Shorts"],
    }

    assert normalized_generated_metadata(payload, is_compilation=False) is None


def test_normalized_metadata_repairs_siasihakan_in_public_copy():
    payload = {
        "title": "Jangan Siasihakan Harta yang Dipercayakan",
        "description": (
            "Harta adalah amanah, sehingga kita diingatkan untuk tidak siasihakan harta "
            "yang telah dipercayakan kepada kita. Penggunaannya juga dapat berdampak pada masyarakat.\n\n"
            "Pembicara mengajak kita menggunakan harta dengan penuh tanggung jawab. "
            "Pesan ini menempatkan kepedulian sosial sebagai bagian dari amanah tersebut."
        ),
        "hashtags": ["#JanganSiasihakanHarta", "#Amanah", "#TanggungJawab", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    assert str(result["title"]).startswith("Jangan Sia-siakan Harta")
    assert "tidak menyia-nyiakan harta" in str(result["description"])
    assert "JanganSiaSiakanHarta" in result["hashtags"]


def test_normalized_metadata_preserves_two_explicit_summary_paragraphs():
    payload = {
        "title": "Pemimpin Pesantren Menjaga Amanah Bersama",
        "description": (
            "Pesantren bertumbuh melalui amanah yang dijaga bersama keluarga dan komunitas. "
            "Setiap keputusan perlu berangkat dari tujuan pendidikan yang jelas.\n\n"
            "Koordinasi yang baik membantu pemimpin menyelaraskan kehendak, tindakan, dan makna. "
            "Dari proses itulah terbentuk pribadi yang sabar dan bertanggung jawab."
        ),
        "hashtags": ["#Pesantren", "#Tarbiyah", "#PendidikanIslam", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    summary = str(result["description"]).rsplit("\n\n#", 1)[0]
    assert summary.count("\n\n") == 1


def test_normalized_metadata_repairs_confirmed_asr_word_in_title_and_description():
    payload = {
        "title": "Cara Mencerasikan Pendidikan Anak Bersama",
        "description": (
            "Pendidikan anak memerlukan kerja sama keluarga dan masyarakat. "
            "Keduanya memiliki peran yang saling melengkapi.\n\n"
            "Pembahasan ini menunjukkan cara mencerasikan tanggung jawab tanpa saling melepaskan amanah. "
            "Tujuannya adalah membangun lingkungan pendidikan yang konsisten."
        ),
        "hashtags": ["#PendidikanAnak", "#Keluarga", "#Masyarakat", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    assert "mencerasikan" not in str(result).casefold()
    assert "Menyelaraskan" in str(result["title"])
    assert "menyelaraskan" in str(result["description"])


def test_public_metadata_repairs_compound_asr_phrases_from_existing_jobs():
    payload = {
        "title": "Jangan Kesanah Ke Mari: Pentingnya Dapat Di Mengertos Bahasa Sunda",
        "description": (
            "Bahasa Sunda membantu keluarga menyampaikan maksud secara lebih tepat. "
            "Pilihan kata perlu disesuaikan dengan orang yang diajak berbicara.\n\n"
            "Pembahasan ini mengingatkan agar pesan dapat di mengertos tanpa menimbulkan salah paham. "
            "Konteks percakapan tetap perlu diperhatikan."
        ),
        "hashtags": ["#BahasaSunda", "#Komunikasi", "#Keluarga", "#Shorts"],
    }

    result = normalized_generated_metadata(payload, is_compilation=False)

    assert result is not None
    assert "kesanah" not in str(result).casefold()
    assert "mengertos" not in str(result).casefold()
    assert "ke sana" in str(result["title"]).casefold()
    assert "dapat memahami" in str(result["description"]).casefold()


def test_successful_storage_state_retry_clears_previous_cdp_error(monkeypatch, tmp_path):
    import api
    clip_path = tmp_path / 'outputs/demo/clip_01.mp4'
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b'video')
    upload = YouTubeUploadJob(id='retry-clears-error', source_job_id='job',
        clip_url='/outputs/demo/clip_01.mp4', clip_name='clip_01.mp4', status='queued',
        created_at='2026-11-09T00:00:00+00:00', updated_at='2026-11-09T00:00:00+00:00',
        title='Retry after Studio recovery', visibility='private')
    monkeypatch.setattr(api, 'OUTPUTS_DIR', tmp_path / 'outputs')
    monkeypatch.setattr(api, 'YOUTUBE_UPLOADS_PATH', tmp_path / 'uploads.json')
    monkeypatch.setattr(api, 'youtube_uploads', {upload.id: upload})
    monkeypatch.setattr(api, 'youtube_upload_prefers_cdp', lambda: True)
    monkeypatch.setattr(api, 'youtube_upload_uses_cdp', lambda: True)
    monkeypatch.setattr(api, 'youtube_cdp_ready', lambda: True)
    monkeypatch.setattr(api, 'youtube_auth_state_exists', lambda: True)
    monkeypatch.setattr(api, 'youtube_chromium_profile_ready', lambda: False)
    monkeypatch.setenv('YOUTUBE_CDP_UPLOAD_MAX_ATTEMPTS', '2')
    monkeypatch.setenv('YOUTUBE_UPLOAD_FORCE_CDP', 'true')
    monkeypatch.setattr(api, 'build_youtube_upload_command', lambda *a, **k: [sys.executable, 'youtube_uploader.py', 'upload', str(clip_path)])
    monkeypatch.setattr(api.subprocess, 'Popen', lambda *a, **k: object())
    attempts = []
    def monitor(process, on_line, **kwargs):
        attempts.append(True)
        assert api.youtube_uploads[upload.id].error is None
        if len(attempts) == 1:
            on_line('USER_ERROR: YouTube Studio gagal memuat aplikasi (Maaf, ada yang tidak beres). Session atau channel aktif perlu disegarkan lewat Login Sekali.')
            return 1, False
        on_line('VIDEO_URL: https://www.youtube.com/watch?v=abcDEF12345')
        on_line('UPLOAD_CONFIRMED: transfer selesai')
        return 0, False
    monkeypatch.setattr(api, 'monitor_youtube_upload_process', monitor)
    monkeypatch.setattr(api, 'cleanup_youtube_staging_file', lambda *a: False)
    monkeypatch.setattr(api, 'cross_platform_cleanup_after', lambda *a: None)
    api.run_youtube_upload(upload.id)
    result = api.youtube_uploads[upload.id]
    assert len(attempts) == 2
    assert result.status == 'completed' and result.upload_confirmed, (result.error, result.logs[-8:])
    assert result.error is None
    assert any('USER_ERROR:' in line for line in result.logs)


@pytest.mark.parametrize('file_started', [False, True])
def test_cron_browser_recovery_is_bounded_and_certifies_only_pre_file_failures(monkeypatch, tmp_path, file_started):
    import api
    import automatic_output_cleanup as cleanup
    media = tmp_path / 'outputs/demo/clip.mp4'
    media.parent.mkdir(parents=True)
    media.write_bytes(b'video')
    upload = YouTubeUploadJob(id='bounded', source_job_id='cron', clip_url='/outputs/demo/clip.mp4',
        clip_name='clip.mp4', status='queued', created_at=api.now_iso(), updated_at=api.now_iso(),
        title='Fixture', visibility='private', cron_create_missing_playlist=True)
    api.youtube_uploads[upload.id] = upload
    monkeypatch.setattr(api, 'OUTPUTS_DIR', tmp_path / 'outputs')
    monkeypatch.setattr(api, 'youtube_upload_prefers_cdp', lambda: True)
    monkeypatch.setattr(api, 'youtube_cdp_ready', lambda: True)
    monkeypatch.setattr(api, 'youtube_auth_state_exists', lambda: True)
    monkeypatch.setattr(api, 'youtube_chromium_profile_ready', lambda: False)
    monkeypatch.setenv('YOUTUBE_CDP_UPLOAD_MAX_ATTEMPTS', '6')
    monkeypatch.setenv('YOUTUBE_UPLOAD_FORCE_CDP', 'true')
    monkeypatch.setattr(api, 'build_youtube_upload_command', lambda *a, **k: [sys.executable,
        'youtube_uploader.py', 'upload', str(media)])
    monkeypatch.setattr(api.subprocess, 'Popen', lambda *a, **k: object())
    calls = []
    def monitor(process, on_line, **kwargs):
        calls.append(True)
        if file_started:
            on_line('Menyerahkan file ke YouTube Studio: clip.mp4')
        else:
            on_line(cleanup.BEFORE_FILE_FAILURE + ' fixture')
        on_line('USER_ERROR: YouTube Studio gagal memulihkan halaman channel')
        return 1, False
    monkeypatch.setattr(api, 'monitor_youtube_upload_process', monitor)
    monkeypatch.setattr(api, 'cleanup_youtube_staging_file', lambda *args: False)
    api.run_youtube_upload(upload.id)
    result = api.youtube_uploads[upload.id]
    assert len(calls) == 3 and result.status == 'failed'
    assert result.file_selection_started is file_started
    certified = any(line.startswith(cleanup.EXHAUSTED_BEFORE_FILE) for line in result.logs)
    assert certified is (not file_started)
    assert media.exists()
