from copy import deepcopy

import pytest

import api
import automatic_retry as policy
from test_tiktok_caption_recovery import failed_caption


ERROR = ('Akun browser aktif @titikbaliq bukan akun target @titikbalikislami '
         '(fendycn88@gmail.com). Upload dihentikan sebelum file dipilih.')


@pytest.fixture
def renamed(failed_caption, monkeypatch):
    path, upload, queued = failed_caption
    monkeypatch.setenv('TIKTOK_TARGET_HANDLE', 'titikbaliq')
    monkeypatch.setenv('TIKTOK_PREVIOUS_TARGET_HANDLE', 'titikbalikislami')
    upload.error = ERROR
    upload.logs = ['Preflight hak sumber dan transformasi editorial lolos.', 'USER_ERROR:' + ERROR]
    return path, upload, queued


def test_confirmed_rename_resumes_same_attempt_and_preserves_operator_choices(renamed):
    _, upload, queued = renamed
    original = deepcopy(upload.model_dump())
    assert api.queue_retryable_tiktok_uploads_once() == 1
    recovered = api.tiktok_uploads[upload.id]
    assert recovered.id == upload.id and recovered.target_handle == 'titikbaliq'
    assert recovered.auto_retry_count == original['auto_retry_count'] + 1
    assert recovered.auto_retry_reason == 'account_renamed_before_file'
    for key in ('caption', 'visibility', 'clip_url', 'clip_sha256', 'source_job_id', 'submission_started', 'submission_accepted'):
        assert getattr(recovered, key) == original[key]
    assert queued == [recovered]
    assert api.queue_retryable_tiktok_uploads_once() == 0
    assert 'TARGET_HANDLE_RENAMED:@titikbalikislami->@titikbaliq' in recovered.logs


@pytest.mark.parametrize('risk', ['unconfigured', 'different_target', 'different_old', 'started', 'accepted',
    'intent', 'url', 'confirmed', 'file', 'draft', 'transfer', 'archived', 'running'])
def test_rename_cannot_release_unrelated_or_uncertain_attempt(renamed, monkeypatch, risk):
    _, upload, queued = renamed
    if risk == 'unconfigured': monkeypatch.delenv('TIKTOK_PREVIOUS_TARGET_HANDLE')
    if risk == 'different_target': monkeypatch.setenv('TIKTOK_TARGET_HANDLE', 'someone_else')
    if risk == 'different_old': monkeypatch.setenv('TIKTOK_PREVIOUS_TARGET_HANDLE', 'someone_else')
    if risk == 'started': upload.submission_started = True
    if risk == 'accepted': upload.submission_accepted = True
    if risk == 'intent': upload.logs.append('POST_SUBMIT_INTENT:issued')
    if risk == 'url': upload.profile_url = 'https://www.tiktok.com/@titikbalikislami/video/1234567890123456789'
    if risk == 'confirmed': upload.upload_confirmed = True
    if risk == 'file': upload.logs.append('Video dipilih:clip.mp4')
    if risk == 'draft': upload.resume_existing_draft_only = True
    if risk == 'transfer': upload.logs.append('CDP_FILE_TRANSFER_RECOVERED:clip.mp4')
    if risk == 'archived': upload.attention_archived_at = api.now_iso()
    if risk == 'running': upload.status = 'running'
    assert api.migrate_tiktok_target_rename_once() == 0
    assert api.tiktok_uploads[upload.id].target_handle == 'titikbalikislami'
    assert not queued


@pytest.mark.parametrize('handle', ['titikbalikislami', 'titikbaliq'])
def test_old_and_new_handle_share_existing_post_reservations(renamed, handle):
    _, upload, queued = renamed
    other = upload.model_copy(update=dict(id='other', target_handle=handle,
        submission_accepted=True, logs=['POST_API_ACCEPTED:accepted']))
    api.tiktok_uploads[other.id] = other
    assert api.queue_retryable_tiktok_uploads_once() == 0
    assert api.reusable_tiktok_upload(upload.source_job_id, upload.clip_url, upload.clip_sha256).id == 'other'
    assert not queued


def test_save_failure_restores_original_target_identity(renamed, monkeypatch):
    _, upload, queued = renamed
    def fail(): raise OSError('disk full')
    monkeypatch.setattr(api, 'save_tiktok_uploads_unlocked', fail)
    with pytest.raises(OSError): api.migrate_tiktok_target_rename_once()
    assert api.tiktok_uploads[upload.id] is upload
    assert not queued


def test_account_error_does_not_claim_post_was_submitted(renamed, monkeypatch):
    _, upload, _ = renamed
    monkeypatch.delenv('TIKTOK_PREVIOUS_TARGET_HANDLE')
    with pytest.raises(api.HTTPException) as error:
        api.retry_failed_tiktok_short(upload.id)
    assert error.value.detail == ERROR
    assert policy.tiktok_retry_reason(ERROR, []) == ''


def test_exhausted_budget_is_reported_without_resetting_it(renamed):
    _, upload, queued = renamed
    upload.auto_retry_count = policy.MAX_RETRIES
    with pytest.raises(api.HTTPException) as error:
        api.retry_failed_tiktok_short(upload.id)
    assert 'Batas tiga retry' in error.value.detail
    assert api.tiktok_uploads[upload.id].auto_retry_count == policy.MAX_RETRIES
    assert not queued
