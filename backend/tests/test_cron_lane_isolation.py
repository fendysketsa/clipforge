"""Long renders must not block Short discovery, and evergreen sources may age."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import api


def _job(mode, status="running"):
    return api.ClipJob(
        id="lane-test", status=status,
        created_at=api.now_iso(), updated_at=api.now_iso(),
        request=api.ClipJobRequest(clip_mode=mode),
    )


@pytest.mark.parametrize("mode", ["highlight_5m", "long_animate"])
def test_long_render_does_not_delay_short_wait(monkeypatch, mode):
    monkeypatch.setattr(api, "jobs", {"long": _job(mode)})
    monkeypatch.setattr(api.time, "sleep", lambda _seconds: None)
    api.wait_for_no_active_clipping_job(timeout_seconds=1)


@pytest.mark.parametrize("active_mode,incoming_mode,blocked", [
    ("highlight_5m", "short", False),
    ("long_animate", "short", False),
    ("short", "short", True),
    ("highlight_5m", "highlight_5m", True),
    ("short", "highlight_5m", False),
    ("short", "long_animate", False),
])
def test_queue_guard_separates_long_from_short(monkeypatch, active_mode, incoming_mode, blocked):
    monkeypatch.setattr(api, "jobs", {"active": _job(active_mode)})
    monkeypatch.setattr(api, "cron_source_process_limit_reached", lambda _url: False)
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    request = api.ClipJobRequest(clip_mode=incoming_mode, url="https://youtube.com/watch?v=abcdefghijk")
    if blocked:
        with pytest.raises(RuntimeError, match="clipping lain"):
            api.queue_auto_viral_clip_job(request)
    else:
        assert api.queue_auto_viral_clip_job(request).id


@pytest.mark.parametrize("mode", ["highlight_5m", "long_animate"])
def test_long_modes_use_a_separate_worker_lane(mode):
    lane, limit, label = api.worker_lane_for_request(api.ClipJobRequest(clip_mode=mode))
    assert lane is api.story_job_slots and limit == api.MAX_CONCURRENT_STORY_JOBS
    assert label == "Long Generator"


def test_facebook_render_does_not_block_clipper_cron(monkeypatch):
    job = _job("short")
    job.request.target_platform = "facebook"
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "save_jobs_unlocked", lambda: None)
    monkeypatch.setenv("FENDY_CLIPPER_ALLOW_PARALLEL_LANES", "false")
    monkeypatch.setattr(api.time, "sleep", lambda _: pytest.fail("Cron waited for Facebook"))
    api.wait_for_no_active_clipping_job(timeout_seconds=1)
    assert api.queue_auto_viral_clip_job(api.ClipJobRequest()).id
    assert api.worker_lane_for_request(job.request)[0] is api.facebook_job_slots


def test_tiktok_only_opens_the_next_cron_slot_when_youtube_is_disabled(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "false")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_TIKTOK", "true")
    monkeypatch.setattr(api, "auto_viral_daily_upload_slots", lambda platform, stamp: 2)
    assert api.auto_viral_daily_mix_incomplete(now)
    assert api.auto_viral_daily_mix_not_before(now) is None
    monkeypatch.setattr(api, "auto_viral_daily_upload_slots", lambda platform, stamp: 0)
    assert not api.auto_viral_daily_mix_incomplete(now)
    assert api.auto_viral_daily_mix_not_before(now) == api.auto_viral_next_upload_date(now)


def test_tiktok_only_cron_never_runs_youtube_preflight(monkeypatch):
    checks = []
    monkeypatch.setattr(api, "require_youtube_ready", lambda: pytest.fail("YouTube cannot gate TikTok"))
    monkeypatch.setattr(api, "require_tiktok_ready", lambda: checks.append("tiktok"))
    tiktok = api.AutoViralRequest(auto_upload_youtube=False, auto_upload_tiktok=True)
    api.require_campaign_upload_readiness(tiktok, scheduled=True)
    dual = tiktok.model_copy(update={"auto_upload_youtube": True})
    api.require_campaign_upload_readiness(dual, scheduled=True)
    assert checks == ["tiktok"]


@pytest.mark.parametrize("youtube_block", ["capacity", "qc", "unavailable", "in_flight", "approval"])
def test_cron_queues_tiktok_without_waiting_for_youtube(monkeypatch, youtube_block):
    job = _job("short", status="completed")
    url = "/outputs/lane-test/short.mp4"
    job.clips = [api.ClipFile(name="short.mp4", url=url, size_bytes=1)]
    api.jobs[job.id] = job
    request = api.AutoViralRequest(auto_upload_youtube=True, auto_upload_tiktok=True,
                                   create_paired_long_video=False)
    item = {"job_id": job.id, "job_status": "completed", "status": "awaiting_upload"}
    run = api.AutoViralRun(id="cron", trigger="schedule", status="running", request=request,
                          created_at=api.now_iso(), updated_at=api.now_iso(), processed=[item])
    api.auto_viral_runs[run.id] = run
    monkeypatch.setattr(api, "best_automatic_upload_clip_urls",
                        lambda *args, require_youtube_fyp_target, **kw:
                        [] if require_youtube_fyp_target and youtube_block == "qc" else [url])
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *args: None)

    calls = []
    posted = SimpleNamespace(id="tt", status="completed", clip_url=url, clip_name="short.mp4",
                             profile_url="https://www.tiktok.com/@fixture/video/123456789",
                             upload_confirmed=True, dry_run=False, error=None)
    tiktok = SimpleNamespace(**{**vars(posted), "status": "queued", "upload_confirmed": False})
    monkeypatch.setattr(api, "create_tiktok_upload_batch_records", lambda *a, **kw: [tiktok])
    def queue_tiktok(rows):
        calls.append("tiktok")
        api.tiktok_uploads[tiktok.id] = tiktok
    monkeypatch.setattr(api, "queue_tiktok_upload_jobs", queue_tiktok)
    def wait_tiktok(ids):
        assert ids == ["tt"]
        api.tiktok_uploads[posted.id] = posted
        return [posted]
    monkeypatch.setattr(api, "wait_for_tiktok_uploads", wait_tiktok)

    youtube_status = "awaiting_approval" if youtube_block == "approval" else "queued"
    youtube = SimpleNamespace(id="yt", status=youtube_status, clip_url=url, title="fixture",
                              video_url=None, upload_confirmed=False, dry_run=False, error=None)
    def admit_youtube(*args):
        assert calls == ["tiktok"]
        calls.append("youtube")
        if youtube_block == "capacity":
            raise api.HTTPException(409, "YouTube capacity full")
        if youtube_block == "unavailable":
            raise api.HTTPException(503, "YouTube not available")
        api.youtube_uploads[youtube.id] = youtube
        return [youtube]
    monkeypatch.setattr(api, "create_youtube_upload_batch_records", admit_youtube)
    monkeypatch.setattr(api, "queue_youtube_upload_jobs", lambda rows: None)
    monkeypatch.setattr(api, "wait_for_uploads", lambda ids: pytest.fail("TikTok waited for YouTube"))
    monkeypatch.setattr(api, "cleanup_partially_verified_auto_viral_item", lambda *args: None)

    result = api.upload_auto_viral_processed_jobs(run.id, request, [item])[0]
    assert result["tiktok_uploads"][0]["upload_confirmed"]
    assert calls[0] == "tiktok"
    if youtube_block in {"in_flight", "approval"}:
        assert result["status"] == "awaiting_upload"
        assert result["youtube_uploads"][0]["status"] == youtube_status
        assert job.clips[0].url == url
        cleaned = []
        def cleanup(run_id, _request, item):
            cleaned.append(run_id)
            item.update(status="completed", cleanup_completed=True)
        monkeypatch.setattr(api, "cleanup_verified_auto_viral_item", cleanup)
        api.update_auto_viral_run(run.id, status="completed", processed=[result])
        api.reconcile_split_cron_deliveries_once()
        assert not cleaned
        youtube.status = "failed"
        youtube.error = "Remote verification unavailable"
        api.reconcile_split_cron_deliveries_once()
        assert api.auto_viral_runs[run.id].processed[0]["youtube_uploads"][0]["status"] == "failed"
        assert not cleaned
        youtube.status = "completed"
        youtube.error = None
        youtube.upload_confirmed = True
        youtube.video_url = "https://www.youtube.com/watch?v=abcdefghijk"
        api.reconcile_split_cron_deliveries_once()
        assert cleaned == [run.id]
        assert api.auto_viral_runs[run.id].processed[0]["youtube_uploads"][0]["video_url"] == youtube.video_url
        api.reconcile_split_cron_deliveries_once()
        assert cleaned == [run.id]
    else:
        assert result["failed_platforms"] == ["youtube"]


@pytest.mark.parametrize("checkpoint", [False, True])
def test_tiktok_cron_admission_preserves_quota_and_existing_posts(monkeypatch, checkpoint):
    request = api.AutoViralRequest(auto_upload_tiktok=True, auto_upload_youtube=False)
    run = api.AutoViralRun(id="quota", trigger="schedule", status="running", request=request,
                          created_at=api.now_iso(), updated_at=api.now_iso())
    api.auto_viral_runs[run.id] = run
    item = {"job_id": "owned-short"}
    uploaded = SimpleNamespace(
        id="existing-post", status="completed", clip_name="short.mp4", profile_url="https://www.tiktok.com/@fixture/video/123",
        upload_confirmed=True, dry_run=False, error=None,
    )
    if checkpoint:
        item["tiktok_uploads"] = [{"id": uploaded.id}]
        api.tiktok_uploads[uploaded.id] = uploaded

    def no_slots(platform):
        assert platform == "tiktok"
        raise api.HTTPException(409, "TikTok quota full")

    monkeypatch.setattr(api, "require_auto_viral_daily_upload_slot", no_slots)
    monkeypatch.setattr(api, "create_tiktok_upload_batch_records", lambda *a, **kw: pytest.fail("TikTok created a Post"))
    monkeypatch.setattr(api, "queue_tiktok_upload_jobs", lambda *a: pytest.fail("TikTok queued a Post"))
    admitted, errors = api.queue_auto_viral_short_uploads_while_long_renders(run.id, request, [item], item)
    if checkpoint:
        assert admitted == {"tiktok": [uploaded]}
        assert not errors
    else:
        assert not admitted
        assert errors["tiktok"].detail == "TikTok quota full"


def test_active_short_job_still_blocks(monkeypatch):
    monkeypatch.setattr(api, "jobs", {"short": _job("short")})
    monkeypatch.setattr(api.time, "sleep", lambda _seconds: None)
    with pytest.raises(RuntimeError, match="Short"):
        api.wait_for_no_active_clipping_job(timeout_seconds=0)


@pytest.mark.parametrize("mode,expected", [("short", 1), ("highlight_5m", 0)])
def test_review_hold_only_suppresses_long_auto_upload(monkeypatch, mode, expected):
    job = api.ClipJob(
        id="review-lane", status="completed",
        created_at=api.now_iso(), updated_at=api.now_iso(),
        request=api.ClipJobRequest(clip_mode=mode, publication_review_required=True),
        clips=[api.ClipFile(name="a.mp4", url="/outputs/a.mp4", size_bytes=1)],
    )
    monkeypatch.setattr(api, "best_youtube_clip_urls", lambda j, n: [c.url for c in j.clips])
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda j, c: None)
    assert len(api.best_automatic_upload_clip_urls(job, 1)) == expected


def test_evergreen_window_admits_older_source_but_news_hot_does_not():
    older = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y%m%d")
    info = {"upload_date": older, "duration": 1800, "definition": "hd"}
    evergreen = api.AutoViralRequest(cron_theme_key="lecture_wisdom", max_age_days=30)
    assert api.viral_search_hard_filter_rejection_reason(info, evergreen) == ""
    news = api.AutoViralRequest(cron_theme_key=api.NEWS_HOT_THEME, max_age_days=2)
    assert "News Hot" in api.viral_search_hard_filter_rejection_reason(info, news)
