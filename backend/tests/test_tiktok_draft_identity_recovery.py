from types import SimpleNamespace as NS

import pytest

import api
import automatic_retry
from test_tiktok_caption_recovery import failed_caption


@pytest.fixture
def identity_failure(failed_caption, monkeypatch):
    path, upload, started = failed_caption
    api.jobs[upload.source_job_id].clips[0].is_correct = True
    upload.error = automatic_retry.TIKTOK_DRAFT_IDENTITY_CONFLICT
    upload.visibility = 'public'
    upload.logs = ['TARGET_ACCOUNT_CONFIRMED:@titikbalikislami', 'POST_BASELINE_VISIBLE_IDS:5']
    monkeypatch.setattr(api, 'check_tiktok_session', lambda: NS(ok=True))
    return path, upload, started


def test_retry_of_identity_conflict_only_resumes_same_draft_once(identity_failure, monkeypatch):
    _, upload, started = identity_failure
    recovered = api.retry_failed_tiktok_short(upload.id)
    assert recovered.id == upload.id and recovered.status == 'queued'
    assert recovered.resume_existing_draft_only and recovered.auto_retry_count == 1
    assert recovered.visibility == 'public' and recovered.caption == upload.caption
    assert recovered.clip_sha256 == upload.clip_sha256
    monkeypatch.setattr(api, 'tiktok_cdp_ready', lambda: False)
    monkeypatch.setattr(api, 'build_tiktok_base_command', lambda **_: ['uploader'])
    assert '--resume-existing-draft-only' in api.build_tiktok_upload_command(recovered)
    assert api.retry_failed_tiktok_short(upload.id).id == upload.id
    assert len(started) == 1
    recovered.status = 'failed'
    recovered.error = upload.error
    with pytest.raises(api.HTTPException, match='buka editor TikTok'):
        api.retry_failed_tiktok_short(upload.id)
    assert api.queue_retryable_tiktok_uploads_once() == 0
    assert len(started) == 1


@pytest.mark.parametrize('risk', ['started', 'accepted', 'intent', 'url', 'budget', 'account',
    'hash', 'missing_hash', 'review', 'rights', 'long', 'session', 'sibling', 'archived'])
def test_identity_repair_keeps_submission_and_source_guards(identity_failure, monkeypatch, risk):
    path, upload, started = identity_failure
    if risk == 'started': upload.submission_started = True
    if risk == 'accepted': upload.submission_accepted = True
    if risk == 'intent': upload.logs.append('POST_SUBMIT_INTENT: attempted')
    if risk == 'url': upload.profile_url = 'https://www.tiktok.com/@titikbalikislami/video/7706778926332251393'
    if risk == 'budget': upload.auto_retry_count = 3
    if risk == 'account': upload.target_handle = 'other'
    if risk == 'hash': path.write_bytes(b'changed')
    if risk == 'missing_hash': upload.clip_sha256 = ''
    if risk == 'review': api.jobs[upload.source_job_id].clips[0].is_correct = False
    if risk == 'rights': monkeypatch.setattr(api, 'youtube_monetization_preflight_issue', lambda *_: 'held')
    if risk == 'long': api.jobs[upload.source_job_id].request.clip_mode = 'highlight_5m'
    if risk == 'session': monkeypatch.setattr(api, 'check_tiktok_session', lambda: NS(ok=False, error='held', message=''))
    if risk == 'sibling': api.tiktok_uploads['sibling'] = upload.model_copy(update={'id': 'sibling', 'submission_accepted': True})
    if risk == 'archived':
        monkeypatch.setattr(api, 'ensure_no_archived_upload_resubmission', lambda *_: (_ for _ in ()).throw(api.HTTPException(409, 'archived')))
    with pytest.raises(api.HTTPException):
        api.retry_failed_tiktok_short(upload.id)
    assert api.tiktok_uploads[upload.id].status == 'failed'
    assert not started


def test_unknown_draft_conflict_is_never_a_transfer_retry(identity_failure):
    _, upload, _ = identity_failure
    assert automatic_retry.tiktok_retry_reason(upload.error, upload.logs) == ''
