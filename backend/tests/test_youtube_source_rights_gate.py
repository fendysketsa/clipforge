from datetime import datetime, timezone
import json

import pytest

import api
import source_rights


SOURCE_ID = "ABCDEFGHIJK"
OTHER_ID = "LMNOPQRSTUV"
SOURCE_URL = f"https://www.youtube.com/watch?v={SOURCE_ID}"
CHANNEL_ID = "UC" + "A" * 22


@pytest.fixture
def rights_file(tmp_path, monkeypatch):
    path = tmp_path / "youtube_source_rights.json"
    monkeypatch.setattr(source_rights, "YOUTUBE_RIGHTS_RECORDS", path)
    return path


def write_rights(path, **changes):
    entry = {
        "basis": "written_permission", "evidence_reference": "contract record 217",
        "channel_id": CHANNEL_ID, "audio_visual_commercial": True, "platforms": ["youtube"],
        **changes,
    }
    path.write_text(json.dumps({"version": 1, "sources": {SOURCE_ID: entry}}))


def job_for(url, **updates):
    return api.ClipJob(
        id="job", status="completed", created_at=api.now_iso(), updated_at=api.now_iso(),
        request=api.ClipJobRequest(url=url, **updates),
    )


def test_permission_matches_exact_video_and_is_revocable(rights_file):
    assert source_rights.youtube_source_rights_issue(SOURCE_URL)
    rights_file.write_text("invalid json")
    assert source_rights.youtube_source_rights_issue(SOURCE_URL)
    write_rights(rights_file)
    assert source_rights.youtube_source_rights_issue(f"https://youtu.be/{SOURCE_ID}") is None
    assert source_rights.youtube_source_rights_issue(f"https://youtu.be/{OTHER_ID}")
    write_rights(rights_file, revoked=True)
    assert source_rights.youtube_source_rights_issue(SOURCE_URL)


@pytest.mark.parametrize("change", [
    {"audio_visual_commercial": False}, {"evidence_reference": " "},
    {"platforms": ["tiktok"]}, {"expires_at": "2026-12-06T00:00:00+00:00"},
    {"expires_at": "2026-12-31"}, {"channel_id": "unknown"},
])
def test_partial_or_invalid_authorization_is_held(rights_file, change):
    write_rights(rights_file, **change)
    assert source_rights.youtube_source_rights_issue(
        SOURCE_URL, now=datetime(2026, 12, 7, tzinfo=timezone.utc),
    )


def test_reference_only_channel_cannot_be_authorized_by_stale_record(rights_file, monkeypatch):
    write_rights(rights_file)
    monkeypatch.setenv("YOUTUBE_REFERENCE_ONLY_SOURCE_CHANNEL_IDS", CHANNEL_ID)
    assert source_rights.youtube_source_rights_issue(SOURCE_URL)


@pytest.mark.parametrize("dry_run", [False, True])
def test_checkbox_and_old_general_note_do_not_admit_a_new_upload(rights_file, monkeypatch, dry_run):
    job = job_for(SOURCE_URL, confirm_source_rights=True,
                  source_rights_evidence=api.AUTOMATIC_SOURCE_RIGHTS_ATTESTATION)
    monkeypatch.setattr(api, "find_job_clip", lambda *_: (job, None, 0))
    with pytest.raises(api.HTTPException) as denied:
        api.create_youtube_upload_record(job.id, api.YouTubeUploadRequest(
            clip_url="/outputs/clip.mp4", dry_run=dry_run,
        ))
    assert denied.value.status_code == 409
    assert "ID video sumber" in denied.value.detail


def test_old_queued_source_is_rechecked_before_worker_can_open_studio(rights_file, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setitem(api.jobs, "job", job_for(SOURCE_URL))
    monkeypatch.setitem(api.youtube_uploads, "upload", SimpleNamespace(
        id="upload", source_job_id="job", source_video_url=SOURCE_URL,
        dry_run=False, attention_archived_at=None, logs=[],
    ))
    calls = []
    monkeypatch.setattr(api, "set_youtube_upload", lambda upload_id, **changes: calls.append(changes))
    api.run_youtube_upload("upload")
    assert len(calls) == 1
    assert calls[0]["status"] == "failed"
    assert calls[0]["logs"][0].startswith("YOUTUBE_SOURCE_RIGHTS_HOLD:")


def test_scheduled_youtube_candidate_without_approval_is_rejected_before_media_work(rights_file):
    with pytest.raises(RuntimeError, match="ID video sumber"):
        api.create_auto_viral_clip_job({"url": SOURCE_URL},
            api.AutoViralRequest(auto_upload_youtube=True), scheduled=True)


def test_local_or_generated_job_keeps_its_existing_review_path(rights_file):
    assert api.youtube_job_source_rights_issue(job_for("")) is None


def test_old_studio_draft_without_a_source_identity_cannot_resume(monkeypatch, rights_file):
    row = api.YouTubeUploadJob(
        id="orphan", source_job_id="removed", clip_url="/outputs/removed/clip.mp4",
        clip_name="clip.mp4", status="failed", title="Existing",
        created_at=api.now_iso(), updated_at=api.now_iso(),
        video_url="https://www.youtube.com/watch?v=abcdefghijk",
    )
    monkeypatch.setattr(api, "jobs", {})
    monkeypatch.setattr(api, "youtube_uploads", {row.id: row})
    assert api.youtube_upload_content_issue(row) == source_rights.YOUTUBE_RIGHTS_HOLD
    assert api.queue_youtube_draft_recoveries_once() == 0
    with pytest.raises(api.HTTPException) as denied:
        api.reuse_youtube_remote_draft(row.source_job_id, api.YouTubeUploadRequest(clip_url=row.clip_url))
    assert denied.value.status_code == 409
    assert api.youtube_uploads[row.id].status == "failed"
