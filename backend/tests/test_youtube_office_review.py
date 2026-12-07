import pytest

import api
import youtube_office_review as office


@pytest.fixture
def candidate(monkeypatch, tmp_path):
    media = tmp_path / "cut.mp4"
    media.write_bytes(b"final video")
    media.with_suffix(".srt").write_text("reviewed transcript")
    media.with_suffix(".json").write_text("{}")
    thumb = tmp_path / "cover.jpg"
    thumb.write_bytes(b"reviewed thumbnail")
    files = {"/outputs/edit/cut.mp4": media, "/outputs/edit/cover.jpg": thumb}
    monkeypatch.setattr(api, "output_path_from_url", files.get)
    clip = api.ClipFile(name=media.name, url="/outputs/edit/cut.mp4", size_bytes=100)
    job = api.ClipJob(id="edit", status="completed", request=api.ClipJobRequest(),
                      created_at=api.now_iso(), updated_at=api.now_iso(), clips=[clip])
    row = api.YouTubeUploadJob(
        id="candidate", source_job_id=job.id, clip_url=clip.url, clip_name=clip.name,
        clip_sha256=api.file_sha256(media), title="Analisis video", visibility="private",
        thumbnail_url="/outputs/edit/cover.jpg", status="awaiting_approval",
        created_at=api.now_iso(), updated_at=api.now_iso(), office_target_channel_id=api.office_youtube_channel_id(),
    )
    monkeypatch.setattr(api, "youtube_uploads", {row.id: row})
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "save_youtube_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_: None)
    monkeypatch.setattr(api, "require_youtube_ready", lambda: None)
    return row, media


def ai_result(decision="PASS_UPLOAD"):
    return {role: {"decision": decision, "evidence": "Bukti aktual dari output", "seconds": 2,
                   "payoff_seconds": 8} for role in office.ROLES}


def apply_review(monkeypatch):
    monkeypatch.setattr(office, "review", lambda *args: office.verdict(ai_result(), 32))
    api.review_next_youtube_office_candidate()


def test_ai_recommendation_is_not_upload_approval(candidate, monkeypatch):
    row, _ = candidate
    monkeypatch.setattr(api, "start_youtube_worker_if_needed", lambda: pytest.fail("AI started transfer"))
    apply_review(monkeypatch)
    current = api.youtube_uploads[row.id]
    assert current.office_review["decision"] == "PASS_UPLOAD"
    assert current.status == "awaiting_approval"
    assert office.approval_issue(current)


def test_yes_queues_once_and_no_never_starts_transfer(candidate, monkeypatch):
    row, _ = candidate
    calls = []
    monkeypatch.setattr(api, "start_youtube_worker_if_needed", lambda: calls.append(row.id))
    apply_review(monkeypatch)
    request = api.YouTubeOfficeDecision(decision="yes", plan_key=office.plan_key(row))
    assert api.decide_youtube_office_upload(row.id, request) == {"status": "queued"}
    assert api.decide_youtube_office_upload(row.id, request) == {"status": "queued"}
    assert calls == [row.id]
    assert not api.youtube_upload_content_issue(api.youtube_uploads[row.id])


def test_no_cannot_be_overridden_by_a_delayed_yes(candidate, monkeypatch):
    row, _ = candidate
    apply_review(monkeypatch)
    monkeypatch.setattr(api, "start_youtube_worker_if_needed", lambda: pytest.fail("Declined video"))
    key = office.plan_key(row)
    assert api.decide_youtube_office_upload(row.id, api.YouTubeOfficeDecision(decision="no", plan_key=key)) == {
        "status": "cancelled",
    }
    with pytest.raises(api.HTTPException):
        api.decide_youtube_office_upload(row.id, api.YouTubeOfficeDecision(decision="yes", plan_key=key))
    assert api.reusable_youtube_upload(row.source_job_id, row.clip_url, row.clip_sha256).office_decision == "no"


def test_changed_final_render_requires_new_review(candidate, monkeypatch):
    row, media = candidate
    apply_review(monkeypatch)
    media.write_bytes(b"changed cut")
    with pytest.raises(api.HTTPException, match="Bukti hasil final"):
        api.decide_youtube_office_upload(row.id, api.YouTubeOfficeDecision(
            decision="yes", plan_key=office.plan_key(row)))


def test_missing_invalid_and_disagreeing_ai_results_hold():
    with pytest.raises(ValueError):
        office.verdict({"editorial": ai_result()["editorial"]}, 32)
    raw = ai_result()
    raw["direksi"]["decision"] = "DROP_SOURCE"
    assert office.verdict(raw, 32)["decision"] == "DROP_SOURCE"
    raw = ai_result()
    raw["editorial"]["payoff_seconds"] = 2
    with pytest.raises(ValueError):
        office.verdict(raw, 32)


def test_changed_visibility_cannot_reuse_a_yes(candidate, monkeypatch):
    row, _ = candidate
    apply_review(monkeypatch)
    current = api.youtube_uploads[row.id].model_copy(update={"office_decision": "yes", "visibility": "public"})
    assert office.approval_issue(current)


def test_pending_decision_releases_the_production_worker(candidate):
    row, _ = candidate
    assert api.wait_for_uploads([row.id], timeout_seconds=1) == [row]


def test_presdireksi_gets_the_two_prior_reports_without_resending_frames(monkeypatch):
    calls = []
    sample = {"timestamp_seconds": 2, "data_url": "data:image/jpeg;base64,fixture"}
    report = ai_result()

    def complete(config, base, content):
        calls.append(content)
        if len(calls) == 1:
            return {role: report[role] for role in ("editorial", "direksi")}
        return report["presdireksi"]

    monkeypatch.setattr(office, "complete", complete)
    result = office.request_review({"samples": []}, [sample], {
        "base_url": "http://localhost:8011/v1", "model": "fixture",
    })
    assert len(calls) == 2 and any(item["type"] == "image_url" for item in calls[0])
    assert all(item["type"] == "text" for item in calls[1])
    assert "editorial" in calls[1][0]["text"] and "direksi" in calls[1][0]["text"]
    assert office.verdict(result, 32)["decision"] == "PASS_UPLOAD"
