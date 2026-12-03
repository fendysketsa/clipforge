import pytest

import youtube_video_engagement as engagement


VIDEO_ID = 'Ug1234567890abcdefghijk'


def test_comment_text_is_deterministic_and_safe():
    text = engagement.comment_text(VIDEO_ID, 'Kebaikan sederhana', 'Ringkasan cerita.')
    assert isinstance(text, str) and text.strip()
    assert engagement.comment_text(VIDEO_ID, 'Kebaikan sederhana', 'Ringkasan cerita.') == text


def test_publish_completes_comment_then_pin_from_scratch(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store
    calls = []

    def action(comment_text, *, checkpoint):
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

    def action(comment_text, *, checkpoint):
        return dict(video_id=VIDEO_ID, comment_id='UgAbc123XYZabcdefghijk', pinned=True,
                    comment_confirmed=True, comment_text=comment_text)

    first = engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=action)
    assert first['status'] == 'pinned'
    assert engagement.publish(VIDEO_ID, comment_text='komentar pertama', caption='Judul cerita',
        checkpoint=lambda **updates: None, action=lambda comment_text, *, checkpoint: (_ for _ in ()).throw(
            AssertionError('Aksi harus dihindari saat Short sudah diamankan.')))['status'] == 'pinned'


def test_publish_holds_when_comment_identity_changes_after_completion(tmp_path):
    store = engagement.Store(tmp_path / 'youtube_video_comment.json')
    engagement._STORE = store

    def action(comment_text, *, checkpoint):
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
