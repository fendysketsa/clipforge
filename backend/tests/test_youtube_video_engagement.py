import pytest

import youtube_video_engagement as engagement


VIDEO_ID = 'AbCdEfGh123'


def test_comment_text_is_deterministic_and_safe():
    text = engagement.comment_text(VIDEO_ID, 'Kebaikan sederhana', 'Ringkasan cerita.')
    assert isinstance(text, str) and text.strip()
    assert engagement.comment_text(VIDEO_ID, 'Kebaikan sederhana', 'Ringkasan cerita.') == text


def test_publish_completes_comment_then_pin_from_scratch(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store
    calls = []

    def action(comment_text, *, checkpoint, state=None):
        calls.append(comment_text)
        checkpoint(comment_id='UgAbc123XYZabcdefghijk', pinned=True)
        return dict(video_id=VIDEO_ID, comment_id='UgAbc123XYZabcdefghijk', pinned=True,
                    comment_confirmed=True, comment_text=comment_text)

    proof = engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=action)
    assert proof['status'] == 'pinned' and proof['pinned'] is True and proof['comment_confirmed'] is True
    assert calls == ['komentar pertama']
    saved = store.read()['videos'][VIDEO_ID]
    assert saved['status'] == 'pinned'
    assert saved['comment_id'] == 'UgAbc123XYZabcdefghijk'
    assert saved['pinned'] is True


def test_publish_skips_the_action_when_the_short_is_already_pinned(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store

    def action(comment_text, *, checkpoint, state=None):
        return dict(video_id=VIDEO_ID, comment_id='UgAbc123XYZabcdefghijk', pinned=True,
                    comment_confirmed=True, comment_text=comment_text)

    first = engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=action)
    assert first['status'] == 'pinned'
    assert engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=lambda comment_text, *, checkpoint, state=None: (_ for _ in ()).throw(
            AssertionError('Aksi harus dihindari saat Short sudah diamankan.')))['status'] == 'pinned'


def test_publish_holds_when_comment_identity_changes_after_completion(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store

    def action(comment_text, *, checkpoint, state=None):
        return dict(video_id=VIDEO_ID, comment_id='UgAbc123XYZabcdefghijk', pinned=True,
                    comment_confirmed=True, comment_text=comment_text)

    assert engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=action)['status'] == 'pinned'
    with pytest.raises(ValueError, match='Identitas Short'):
        engagement.publish(VIDEO_ID, comment_text='komentar kedua', caption='Judul cerita',
            checkpoint=lambda **updates: None, action=action)


def test_mark_failed_sets_retry_or_review_state(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store
    engagement.mark_failed(VIDEO_ID, 'Navigasi YouTube gagal', submission_started=True)
    row = store.read()['videos'][VIDEO_ID]
    assert row['status'] == 'needs_review'
    assert row['last_error']


def test_interrupted_submission_keeps_identity_on_retry(tmp_path,monkeypatch):
    store=engagement.Store(tmp_path/'comments.json');monkeypatch.setattr(engagement,'_STORE',store)
    def interrupted(comment_text,*,checkpoint,state):
        checkpoint(comment_submission_started=True)
        raise ConnectionError('response lost after submit')
    with pytest.raises(ConnectionError):
        engagement.publish(VIDEO_ID,comment_text='Topical creator note',caption='Title',checkpoint=None,action=interrupted)
    assert store.read()['videos'][VIDEO_ID]['status']=='needs_review'
    def reconcile(comment_text,*,checkpoint,state):
        assert state['comment_submission_started'] is True
        return dict(video_id=VIDEO_ID,comment_text=comment_text,comment_id='UgAbc123XYZabcdefghijk',comment_confirmed=True,pinned=True)
    assert engagement.publish(VIDEO_ID,comment_text='Topical creator note',caption='Title',checkpoint=None,action=reconcile)['pinned']


def test_mismatched_remote_video_cannot_complete_the_ledger(tmp_path,monkeypatch):
    store=engagement.Store(tmp_path/'comments.json');monkeypatch.setattr(engagement,'_STORE',store)
    def wrong(**kwargs):
        return dict(video_id='OtherVid123',comment_text=kwargs['comment_text'],comment_id='UgAbc123XYZabcdefghijk',comment_confirmed=True,pinned=True)
    with pytest.raises(ValueError,match='Bukti identitas'):
        engagement.publish(VIDEO_ID,comment_text='Creator note',caption='Title',checkpoint=None,action=wrong)
    assert store.read()['videos'][VIDEO_ID]['status']=='retry'


def test_exhausted_attempts_allow_observation_only(tmp_path,monkeypatch):
    store=engagement.Store(tmp_path/'comments.json');monkeypatch.setattr(engagement,'_STORE',store)
    row=engagement.initial_row(VIDEO_ID,'Creator note','Title');row.update(attempts=3,comment_submission_started=True)
    store.save(dict(version=1,videos={VIDEO_ID:row}))
    def observe(**kwargs):
        assert kwargs['state']['verify_only'] is True
        return dict(video_id=VIDEO_ID,comment_text=kwargs['comment_text'],comment_id='UgAbc123XYZabcdefghijk',comment_confirmed=True,pinned=True)
    assert engagement.publish(VIDEO_ID,comment_text='Creator note',caption='Title',checkpoint=None,action=observe)['attempts']==3
