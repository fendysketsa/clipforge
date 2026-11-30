"""Local media waits for both platform confirmations, manual or cron."""
import api


def _upload(uid, **updates):
    row = api.YouTubeUploadJob(
        id=uid,
        source_job_id='job-' + uid,
        clip_url='/outputs/job-' + uid + '/clips/clip.mp4',
        clip_name='clip.mp4',
        title='Fixture',
        status='completed',
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        upload_confirmed=True,
        video_url='https://www.youtube.com/watch?v=' + uid,
    )
    return row.model_copy(update=updates)


def test_backfill_rearms_confirmed_uploads_without_a_cleanup_marker(monkeypatch):
    scheduled = []
    monkeypatch.setattr(api, 'youtube_uploads', {})
    monkeypatch.setattr(api, 'schedule_completed_upload_cleanup', scheduled.append)
    monkeypatch.setattr(api, 'save_youtube_uploads_unlocked', lambda: None)
    monkeypatch.setattr(api, 'tiktok_upload_is_confirmed', lambda *_: True)

    old = _upload('old', publish_at='2026-12-06T03:00:00+00:00')
    fresh = _upload('fresh', clip_delete_after=api.now_iso())
    done = _upload('done', clip_deleted_at=api.now_iso())
    pending_remote = _upload('pending', status='queued', video_url=None, upload_confirmed=False)
    trial = _upload('dry', dry_run=True)

    for row in (old, fresh, done, pending_remote, trial):
        api.youtube_uploads[row.id] = row

    assert api.schedule_confirmed_upload_cleanup_backfill() == 1
    assert scheduled == ['old']
    assert api.youtube_uploads['old'].clip_delete_after
    assert api.youtube_uploads['fresh'].clip_delete_after == fresh.clip_delete_after
    assert api.youtube_uploads['done'].clip_deleted_at
    assert api.schedule_confirmed_upload_cleanup_backfill() == 0


def test_missing_tiktok_parks_cleanup_without_starting_a_worker(monkeypatch):
    old = _upload('held', clip_delete_after=api.now_iso(),
        clip_delete_error='File dipertahankan sampai upload TikTok terkonfirmasi')
    monkeypatch.setattr(api, 'youtube_uploads', {old.id: old})
    monkeypatch.setattr(api, 'save_youtube_uploads_unlocked', lambda: None)
    monkeypatch.setattr(api.threading, 'Thread', lambda **_: (_ for _ in ()).throw(AssertionError('No worker for a hold')))
    api.schedule_completed_upload_cleanup(old.id)
    parked = api.youtube_uploads[old.id]
    assert parked.clip_cleanup_hold_reason == 'tiktok_confirmation'
    assert parked.clip_delete_after is None and parked.clip_delete_error is None
    assert parked.video_url == old.video_url and parked.upload_confirmed
    # Repeated checks must neither write nor create a new countdown.
    monkeypatch.setattr(api, 'set_youtube_upload', lambda *a, **k: (_ for _ in ()).throw(AssertionError('No redundant writes')))
    assert api.schedule_confirmed_upload_cleanup_backfill() == 0


def test_remote_reconciliation_rearms_parked_cleanup_once(monkeypatch):
    old = _upload('held', clip_cleanup_hold_reason='tiktok_confirmation')
    monkeypatch.setattr(api, 'youtube_uploads', {old.id: old})
    monkeypatch.setattr(api, 'save_youtube_uploads_unlocked', lambda: None)
    monkeypatch.setattr(api, 'tiktok_upload_is_confirmed', lambda *_: True)
    scheduled = []
    monkeypatch.setattr(api, 'schedule_completed_upload_cleanup', scheduled.append)
    assert api.schedule_confirmed_upload_cleanup_backfill() == 1
    assert scheduled == [old.id]
    assert api.youtube_uploads[old.id].clip_cleanup_hold_reason is None
    assert api.youtube_uploads[old.id].clip_delete_after
    assert api.schedule_confirmed_upload_cleanup_backfill() == 0


def test_dry_run_and_different_clip_confirmations_do_not_release_media(monkeypatch):
    old = _upload('held', clip_cleanup_hold_reason='tiktok_confirmation')
    monkeypatch.setattr(api, 'youtube_uploads', {old.id: old})
    monkeypatch.setattr(api, 'save_youtube_uploads_unlocked', lambda: None)
    other = api.TikTokUploadJob(id='tt', source_job_id=old.source_job_id,
        clip_url=old.clip_url, clip_name=old.clip_name, created_at=api.now_iso(), updated_at=api.now_iso(),
        status='completed', upload_confirmed=True, target_handle='titikbalikislami', caption='Approved', dry_run=True)
    monkeypatch.setattr(api, 'tiktok_uploads', {other.id: other})
    scheduled = []
    monkeypatch.setattr(api, 'schedule_completed_upload_cleanup', scheduled.append)
    assert api.schedule_confirmed_upload_cleanup_backfill() == 0
    api.tiktok_uploads[other.id] = other.model_copy(update={'dry_run': False, 'clip_url': '/outputs/different.mp4'})
    assert api.schedule_confirmed_upload_cleanup_backfill() == 0
    assert not scheduled and api.youtube_uploads[old.id].clip_delete_after is None
    api.tiktok_uploads[other.id] = other.model_copy(update={'dry_run': False})
    assert api.schedule_confirmed_upload_cleanup_backfill() == 1
    assert scheduled == [old.id]
    assert api.youtube_uploads[old.id].clip_cleanup_hold_reason is None
    assert api.youtube_uploads[old.id].video_url == old.video_url


def test_restarted_worker_honors_persisted_retry_deadline(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    old = _upload('retry', clip_delete_after=api.now_iso(),
        clip_cleanup_retry_at=(datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat())
    monkeypatch.setattr(api, 'youtube_uploads', {old.id: old})
    monkeypatch.setattr(api, 'youtube_cleanup_scheduled', set())
    monkeypatch.setattr(api, 'save_youtube_uploads_unlocked', lambda: None)
    monkeypatch.setattr(api, 'tiktok_upload_is_confirmed', lambda *_: True)
    monkeypatch.setattr(api.threading, 'Thread', lambda *, target, **_: SimpleNamespace(start=target))
    sleeps = []
    def sleep(seconds):
        sleeps.append(seconds)
        api.set_youtube_upload(old.id, clip_delete_after=None)
    monkeypatch.setattr(api.time, 'sleep', sleep)
    monkeypatch.setattr(api, 'delete_completed_youtube_upload_clip', lambda *_a, **_k: (_ for _ in ()).throw(AssertionError('Must wait before deleting')))
    api.schedule_completed_upload_cleanup(old.id)
    assert sleeps == [60]
    assert not api.youtube_cleanup_scheduled
