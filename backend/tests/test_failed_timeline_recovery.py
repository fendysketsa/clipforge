import json

import pytest
import api


@pytest.fixture
def failed_render(monkeypatch):
    job = api.ClipJob(id='job', status='failed', created_at=api.now_iso(), updated_at=api.now_iso(),
        request=api.ClipJobRequest(scheduled_public_source_credit=True, clip_mode='highlight_5m',
            publication_review_required=True, url='https://www.youtube.com/watch?v=abcdefghijk'),
        logs=['[Parsed_drawbox_40] Position, size or thickness out of range.',
            "drawbox=x=0:y=1072:w='max(2,iw*t/30.000)':h=8:t=fill"],
        error='Command failed with exit code 234')
    api.jobs[job.id] = job
    monkeypatch.setattr(api, 'save_jobs_unlocked', lambda: None)
    return job


def test_known_failed_render_reuses_original_job_once_preserving_long_hold(failed_render):
    before = failed_render.request.model_dump()
    assert api.queue_failed_timeline_render_recoveries_once(start_workers=False) == 1
    restored = api.ClipJob.model_validate_json(api.jobs['job'].model_dump_json())
    assert restored.status == 'queued' and restored.render_filter_recovery_attempted
    assert restored.request.model_dump() == before and restored.request.publication_review_required
    assert len(api.jobs) == 1
    restored.status = 'failed'
    api.jobs['job'] = restored
    assert api.queue_failed_timeline_render_recoveries_once(start_workers=False) == 0


@pytest.mark.parametrize('risk', ['running', 'manual', 'unknown_error', 'partial_error', 'review_only',
    'facebook', 'youtube', 'tiktok', 'active_child', 'completed_child', 'already_retried', 'has_clip'])
def test_render_recovery_preserves_unrelated_work_and_remote_reservations(failed_render, risk):
    job = failed_render
    if risk == 'running': job.status = 'running'
    if risk == 'manual': job.request.scheduled_public_source_credit = False
    if risk == 'unknown_error': job.logs = ['Unknown render failure']
    if risk == 'partial_error': job.logs = ['Position, size or thickness out of range.']
    if risk == 'review_only': job.request.review_only = True
    if risk == 'facebook': job.request.target_platform = 'facebook'
    if risk == 'already_retried': job.render_filter_recovery_attempted = True
    if risk == 'has_clip': job.clips = [api.ClipFile(name='clip.mp4', url='/outputs/job/clip.mp4', size_bytes=1000)]
    if risk in {'youtube', 'tiktok'}:
        from types import SimpleNamespace
        getattr(api, risk + '_uploads')['upload'] = SimpleNamespace(source_job_id=job.id)
    if risk in {'active_child', 'completed_child'}:
        api.jobs['child'] = job.model_copy(update={'id': 'child', 'status': 'running' if risk == 'active_child' else 'completed',
            'source_recovery_parent_job_id': job.id})
    before = job.model_dump()
    assert api.queue_failed_timeline_render_recoveries_once(start_workers=False) == 0
    assert api.jobs['job'].model_dump() == before
