from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

import youtube_community as community
import youtube_community_browser as browser
import youtube_community_content as content

NOW = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
REMOTE = 'https://www.youtube.com/post/UgkxABCDEFGHIJKLMNOP'


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.setattr(community, 'now', lambda: NOW)
    api = SimpleNamespace(OUTPUTS_DIR=tmp_path/'outputs', JOBS_PATH=tmp_path/'data/jobs.json',
                          social_upload_turn=nullcontext)
    events = []
    def publish(path, caption, *, before_submit, remote_identity):
        assert path.is_file() and caption
        events.append('prepare')
        before_submit()
        saved = worker.store.read()
        assert any(row['submission_started'] for row in saved['posts'].values())
        events.append('submit')
        count = events.count('submit')
        url = REMOTE if count == 1 else REMOTE + str(count)
        remote_identity(url)
        return dict(upload_confirmed=True, post_url=url, target_channel_id=community.TARGET_ID)
    worker = community.Runner(api, community.Store(tmp_path/'data/youtube_community.json'),
        publisher=publish, verifier=lambda url, caption:
        dict(upload_confirmed=True, post_url=url, target_channel_id=community.TARGET_ID))
    worker.events = events
    return worker


def due(worker):
    worker.prepare()
    return community.parse(worker.store.read()['next_due_at'])


def test_default_schedule_prepares_image_and_caption_but_never_posts_immediately(runner):
    runner.tick(NOW)
    state = runner.state()
    assert state['config']['interval_days'] == 3
    assert state['next_due_at'] == '2026-12-02T07:00:00+07:00'
    assert state['next_post']['status'] == 'ready'
    assert not state['next_post']['submission_started']
    assert state['next_post']['thumbnail_url'].split('?')[0].endswith('post-thumbnail.png')
    assert runner.events == []


def test_publish_checkpoint_precedes_click_and_confirmed_identity_advances_once(runner):
    stamp = due(runner)
    runner.tick(stamp)
    runner.tick(stamp)
    assert runner.events == ['prepare', 'submit']
    rows = runner.history(runner.store.read())
    assert len(rows) == 1 and rows[0]['post_url'] == REMOTE
    assert rows[0]['upload_confirmed']
    assert runner.store.read()['next_due_at'] == '2026-12-05T07:00:00+07:00'


@pytest.mark.parametrize('late_days', [1, 2])
def test_daily_catch_up_keeps_slots_and_waits_one_hour_per_late_day(runner, late_days):
    runner.configure(dict(interval_days=1, post_time='09:00'))
    slot = due(runner)
    current = slot + timedelta(days=late_days)
    runner.tick(current)
    assert len(runner.history(runner.store.read())) == 1
    assert community.parse(runner.store.read()['next_due_at']) == slot + timedelta(days=1)
    restart = community.Runner(runner.api, runner.store, publisher=runner.publisher, verifier=runner.verifier)
    gap = timedelta(hours=late_days)
    restart.tick(current + gap - timedelta(seconds=1))
    assert len(runner.events) == 2
    for index in range(1, late_days + 1):
        restart.tick(current + gap * index)
    assert len(runner.history(runner.store.read())) == late_days + 1
    assert 'catch_up' not in runner.store.read()
    assert community.parse(runner.store.read()['next_due_at']) == current + timedelta(days=1)


def test_unknown_submission_is_held_after_restart_but_other_due_topics_continue(runner):
    dummy_publisher = runner.publisher
    def uncertain(path, caption, *, before_submit, remote_identity):
        before_submit()
        raise TimeoutError('Response timed out')
    runner.publisher = uncertain
    stamp = due(runner)
    runner.tick(stamp)
    saved = runner.store.read()
    row = next(iter(saved['posts'].values()))
    assert row['status'] == 'needs_review' and row['submission_started']
    def publish_other_topic(path, caption, **callbacks):
        assert caption != row['caption']
        return dummy_publisher(path, caption, **callbacks)
    replacement = community.Runner(runner.api, runner.store, publisher=publish_other_topic, verifier=runner.verifier)
    replacement.tick(stamp + timedelta(days=2))
    assert len(replacement.store.read()['posts']) == 1
    replacement.tick(stamp + timedelta(days=3))
    records = replacement.store.read()['posts']
    assert len(records) == 2
    assert records[row['id']]['status'] == 'needs_review'
    assert records[row['id']]['attempts'] == 1


def test_known_remote_identity_is_preserved_when_post_verification_times_out(runner):
    def unknown(path, caption, *, before_submit, remote_identity):
        before_submit()
        remote_identity(REMOTE)
        raise TimeoutError('Verification unavailable')
    runner.publisher = unknown
    runner.tick(due(runner))
    row = next(iter(runner.store.read()['posts'].values()))
    assert row['post_url'] == REMOTE and not row['upload_confirmed']
    verified = runner.reconcile(row['id'])
    assert verified['upload_confirmed']
    next_due = runner.store.read()['next_due_at']
    runner.reconcile(row['id'])
    assert runner.store.read()['next_due_at'] == next_due


def test_remote_match_completes_overdue_post_without_sending_it_again(runner):
    stamp = due(runner)
    data = runner.store.read()
    old = next(iter(data['posts'].values()))
    old.update(submission_started=True, submitted_at=stamp.isoformat(), status='needs_review')
    runner.store.save(data)

    def find(caption, known_urls):
        assert caption == old['caption'] and REMOTE not in known_urls
        return dict(upload_confirmed=True, post_url=REMOTE, target_channel_id=community.TARGET_ID)

    runner.finder = find
    runner.tick(stamp + timedelta(days=3))
    saved = runner.store.read()
    assert saved['posts'][old['id']]['post_url'] == REMOTE
    assert saved['catch_up']['interval_hours'] == 3
    assert runner.events == []


def test_pre_submission_errors_have_bounded_retries_and_a_quiet_period(runner):
    attempts = []
    def failure(*a, **k):
        attempts.append(1)
        raise RuntimeError('Browser unavailable before Post')
    runner.publisher = failure
    stamp = due(runner)
    runner.tick(stamp)
    runner.tick(stamp + timedelta(minutes=29))
    assert len(attempts) == 1
    for delta in (30, 60, 90, 120):
        runner.tick(stamp + timedelta(minutes=delta))
    assert len(attempts) == 3
    assert not next(iter(runner.store.read()['posts'].values()))['submission_started']


def test_an_unconfirmed_publisher_result_cannot_advance_calendar(runner):
    def wrong(*a, before_submit, remote_identity, **k):
        before_submit()
        return dict(upload_confirmed=True, post_url=REMOTE, target_channel_id='other')
    runner.publisher = wrong
    stamp = due(runner)
    original = runner.store.read()['next_due_at']
    runner.tick(stamp)
    assert runner.store.read()['next_due_at'] == original
    assert next(iter(runner.store.read()['posts'].values()))['status'] == 'needs_review'


def test_operator_pause_and_cadence_persist_without_losing_remote_rows(runner):
    runner.tick(due(runner))
    previous = deepcopy(runner.history(runner.store.read())[0])
    runner.configure(dict(enabled=False, interval_days=1, post_time='08:15'))
    runner.tick(NOW + timedelta(days=100))
    assert runner.history(runner.store.read())[0] == previous
    assert runner.store.read()['config']['enabled'] is False
    assert runner.store.read()['next_due_at'] == '2026-11-30T08:15:00+07:00'


def test_disabling_does_not_delete_or_release_unknown_submission(runner):
    stamp = due(runner)
    data = runner.store.read()
    row = next(iter(data['posts'].values()))
    row.update(submission_started=True, status='publishing', post_url=REMOTE)
    runner.store.save(data)
    runner.configure(dict(enabled=False, interval_days=1))
    runner.configure(dict(enabled=True))
    runner.tick(stamp + timedelta(days=20))
    assert not runner.events
    assert runner.store.read()['posts'][row['id']]['post_url'] == REMOTE


def test_two_workers_cannot_reserve_or_publish_the_same_slot(runner):
    with runner.store.exclusive():
        with pytest.raises(ValueError, match='sedang bekerja'):
            runner.prepare()
    assert not runner.store.path.exists()


def test_corrupt_ledger_never_becomes_an_empty_publication_history(runner):
    runner.store.path.parent.mkdir(parents=True)
    runner.store.path.write_text('{bad')
    with pytest.raises(ValueError):
        runner.tick(NOW)
    assert runner.store.path.read_text() == '{bad'


def test_modified_image_blocks_publication_before_browser_access(runner):
    stamp = due(runner)
    row = next(iter(runner.store.read()['posts'].values()))
    runner.image_path(row['id']).write_bytes(b'changed')
    with pytest.raises(ValueError, match='berubah'):
        runner.tick(stamp)
    assert not runner.events


def test_missing_unsubmitted_image_is_regenerated_without_changing_slot(runner):
    row = runner.prepare()
    original_due = runner.store.read()['next_due_at']
    runner.image_path(row['id']).unlink()
    restored = runner.prepare()
    assert restored['id'] == row['id'] and restored['image_sha256'] == row['image_sha256']
    assert runner.store.read()['next_due_at'] == original_due
    assert not runner.events


def test_legacy_prepared_art_is_upgraded_without_changing_caption_schedule_or_identity(runner):
    original = runner.prepare()
    data = runner.store.read()
    row = data['posts'][original['id']]
    row.pop('render_policy_version', None)
    runner.image_path(row['id']).write_bytes(b'legacy simple line card')
    row['image_sha256'] = hashlib.sha256(b'legacy simple line card').hexdigest()
    runner.store.save(data)
    refreshed = runner.prepare()
    assert refreshed['render_policy_version'] == 2
    assert refreshed['visual_source'] == 'approved_ai_illustration'
    assert refreshed['caption'] == original['caption']
    assert refreshed['due_at'] == original['due_at'] and refreshed['id'] == original['id']
    assert refreshed['image_url'] != '/outputs/youtube-community/'+row['id']+'/post.png'
    assert not refreshed['submission_started'] and not runner.events


def test_submitted_legacy_art_and_remote_identity_are_never_replaced(runner):
    prepared = runner.prepare()
    data = runner.store.read()
    row = data['posts'][prepared['id']]
    row.pop('render_policy_version', None)
    row.update(submission_started=True, post_url=REMOTE)
    runner.store.save(data)
    before = runner.image_path(row['id']).read_bytes()
    restored = runner.prepare()
    assert runner.image_path(row['id']).read_bytes() == before
    assert restored['post_url'] == REMOTE and restored['submission_started']
    assert restored.get('render_policy_version', 1) == 1


def test_paused_schedule_refreshes_old_preview_without_releasing_operator_pause(runner):
    prepared = runner.prepare()
    data = runner.store.read()
    data['config']['enabled'] = False
    data['posts'][prepared['id']].pop('render_policy_version', None)
    runner.store.save(data)
    runner.tick(NOW)
    restored = runner.store.read()
    assert restored['config']['enabled'] is False
    assert restored['posts'][prepared['id']]['render_policy_version'] == 2
    assert restored['next_due_at'] == prepared['due_at'] and not runner.events


def test_twelve_topics_rotate_without_invented_attribution_or_repeat():
    rows, seen = [], set()
    for index in range(12):
        planned = content.plan(rows)
        content.validate(planned)
        assert planned['category'] == content.CATEGORIES[index % 4]
        assert planned['key'] not in seen
        assert planned['source_url'] in planned['caption']
        assert 'bukan kutipan' in planned['caption']
        seen.add(planned['key'])
        rows.append(dict(topic_key=planned['key']))


def test_whole_library_is_used_before_any_topic_returns_with_a_new_variant():
    rows, hashes = [], set()
    for _ in range(len(content.TOPICS) + 40):
        planned = content.plan(rows)
        content.validate(planned)
        assert planned['content_hash'] not in hashes
        hashes.add(planned['content_hash'])
        rows.append(dict(topic_key=planned['key']))
    keys = [row['topic_key'] for row in rows]
    assert len(set(keys[:len(content.TOPICS)])) == len(content.TOPICS)
    repeated = content.plan(rows)
    assert repeated['variant'] > 0
    assert repeated['caption'] != content.caption_for(
        next(topic for topic in content.TOPICS if topic['key'] == repeated['key']))


def test_legacy_caption_without_variant_still_validates():
    topic = content.TOPICS[0]
    caption = content.caption_for(topic)
    content.validate({**topic, 'caption': caption,
                      'content_hash': hashlib.sha256(caption.encode()).hexdigest()})


def test_edited_religious_copy_is_refused_even_if_hash_is_recomputed():
    planned = content.plan()
    planned['caption'] += '\nUcapan sahabat yang tidak bersumber.'
    planned['content_hash'] = hashlib.sha256(planned['caption'].encode()).hexdigest()
    with pytest.raises(ValueError):
        content.validate(planned)


@pytest.mark.parametrize('index', range(12))
def test_each_original_poster_has_its_own_thumbnail_and_fits_mobile(index, tmp_path):
    rows = []
    for _ in range(index + 1):
        planned = content.plan(rows)
        rows.append(dict(topic_key=planned['key']))
    result = content.render(planned, tmp_path/'post.png')
    with Image.open(result['image_path']) as image:
        assert image.size == (1200, 1200)
    with Image.open(result['thumbnail_path']) as image:
        assert image.size == (480, 480)
    assert Path(result['image_path']).stat().st_size < 16*1024*1024
    assert result['render_policy_version'] == 2
    assert result['visual_source'] == 'approved_ai_illustration'
    assert result['visual_asset_sha256']


def test_missing_illustrated_asset_holds_instead_of_silently_returning_a_simple_card(tmp_path, monkeypatch):
    monkeypatch.setattr(content, 'ASSETS', tmp_path/'missing-assets')
    with pytest.raises(ValueError, match='publikasi ditahan'):
        content.render(content.plan(), tmp_path/'post.png')
    assert not (tmp_path/'post.png').exists()


def test_build_and_startup_require_all_approved_visuals_and_fonts(monkeypatch, tmp_path):
    content.verify_artwork()
    monkeypatch.setattr(content, 'ASSETS', tmp_path)
    with pytest.raises(ValueError, match='wajib belum tersedia'):
        content.verify_artwork()


@pytest.mark.parametrize('url,valid', [
    (REMOTE, True), ('http://www.youtube.com/post/UgkxABCDEFGHIJKLMNOP', False),
    ('https://evil.test/post/UgkxABCDEFGHIJKLMNOP', False),
    ('https://www.youtube.com/watch?v=abcdefghijk', False),
    (REMOTE+'?channel=wrong', False), ('https://www.youtube.com/post/invalid', False),
])
def test_remote_post_identity_is_exact(url, valid):
    assert browser.valid_post_url(url) is valid


def test_response_post_id_comes_from_structured_response():
    assert browser.response_post_id({'results':[{'postId':REMOTE.rsplit('/', 1)[-1]}]}) == REMOTE.rsplit('/', 1)[-1]
    assert browser.response_post_id({'message':REMOTE}) == ''


def test_api_exposes_youtube_only_schedule_and_rejects_other_intervals(runner):
    app = FastAPI()
    community.install(app, runner.api)
    client = TestClient(app)
    response = client.get('/api/youtube/community')
    assert response.status_code == 200 and response.json()['platform'] == 'youtube'
    assert response.json()['target_handle'] == 'ryuundy88'
    assert client.post('/api/youtube/community/settings', json=dict(enabled=True,interval_days=2)).status_code == 422
    assert client.post('/api/youtube/community/settings', json=dict(enabled=False,interval_days=1,post_time='09:00')).status_code == 200
    assert client.post('/api/youtube/community/preview', json={}).json()['status'] == 'ready'


def test_community_media_is_preserved_by_startup_orphan_cleanup(tmp_path, monkeypatch):
    import api
    monkeypatch.setattr(api, 'OUTPUTS_DIR', tmp_path)
    poster = tmp_path/'youtube-community/slot/post.png'
    poster.parent.mkdir(parents=True)
    poster.write_bytes(b'reserved image')
    for path in (poster, poster.parent, poster.parent.parent):
        os.utime(path, (0, 0))
    api.cleanup_orphan_output_roots(min_age_seconds=60)
    assert poster.exists()
