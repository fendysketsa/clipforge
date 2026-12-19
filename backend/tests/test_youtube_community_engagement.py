from copy import deepcopy
from datetime import timedelta

import pytest

import youtube_community as community
import youtube_community_content as content
import youtube_community_engagement as policy
from test_youtube_community import runner, due, NOW, REMOTE

COMMENT_ID = 'UgxABCDEFGHIJKLMNOPQRSTUV'


def proof(row, **changes):
    return dict(post_url=row['post_url'], target_channel_id=community.TARGET_ID,
        comment_text=row['engagement']['comment_text'], comment_id=COMMENT_ID,
        liked=True, comment_confirmed=True, pinned=True, **changes)


def published(worker):
    stamp = due(worker)
    worker.tick(stamp)
    data = worker.store.read()
    row = worker.history(data)[0]
    return stamp, data, row


def test_each_checked_topic_has_its_own_grounded_comment():
    assert set(policy.QUESTIONS) == {topic['key'] for topic in content.TOPICS}
    comments = set()
    for topic in content.TOPICS:
        planned = {**topic, 'caption': content.caption_for(topic)}
        import hashlib
        planned['content_hash'] = hashlib.sha256(planned['caption'].encode()).hexdigest()
        comment = policy.comment_for(planned)
        assert comment.startswith(topic['line']) and comment.endswith('?')
        assert 40 < len(comment) < 500 and 'like' not in comment.lower()
        comments.add(comment)
    assert len(comments) == len(content.TOPICS)


def test_actions_only_follow_confirmed_publication_and_finish_once(runner):
    calls = []
    runner.engager = lambda row, **_: calls.append(row) or proof(row)
    runner.prepare()
    assert runner.process_engagement_once(NOW) == 0 and not calls
    stamp, data, row = published(runner)
    next_due = data['next_due_at']
    assert runner.process_engagement_once(stamp) == 0
    assert runner.process_engagement_once(stamp + timedelta(minutes=15)) == 1
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 1
    assert runner.process_engagement_once(stamp + timedelta(days=1)) == 0
    saved = runner.store.read()
    state = saved['posts'][row['id']]['engagement']
    assert state['status'] == 'completed' and state['comment_id'] == COMMENT_ID
    assert all(state[key] for key in ('liked', 'comment_confirmed', 'pinned'))
    assert saved['next_due_at'] == next_due and runner.events == ['prepare', 'submit']
    assert len(calls) == 2 and calls[0]['target_channel_id'] == community.TARGET_ID


def test_recovery_pauses_engagement_and_emergency_stops_community_publication(runner, monkeypatch):
    stamp, _, _ = published(runner)
    monkeypatch.setenv('CHANNEL_STRIKE_GUARD', 'true')
    monkeypatch.setenv('CHANNEL_STRIKE_COUNT', '2')
    runner.engager = lambda *args, **kwargs: pytest.fail('Engagement must stay paused')
    assert runner.process_engagement_once(stamp) == 0
    runner.tick(stamp + timedelta(days=20))
    assert runner.events == ['prepare', 'submit']
    assert 'Darurat pemulihan' in runner.message


@pytest.mark.parametrize('flag', ['enabled', 'auto_engagement'])
def test_operator_pause_keeps_publication_identity_and_pending_actions(runner, flag):
    stamp, data, row = published(runner)
    data['config'][flag] = False
    runner.store.save(data)
    runner.engager = lambda *a, **k: pytest.fail('Disabled actions reached browser')
    assert runner.process_engagement_once(stamp) == 0
    saved = runner.store.read()['posts'][row['id']]
    assert saved['engagement']['attempts'] == 0 and saved['status'] == 'published'
    assert saved['post_url'] == REMOTE and saved['upload_confirmed']


def test_schedule_edits_preserve_disabled_after_publish_setting(runner):
    runner.configure({'auto_engagement': False})
    runner.configure({'enabled': True, 'interval_days': 1, 'post_time': '11:30'})
    assert runner.state()['config']['auto_engagement'] is False


def test_existing_published_history_is_never_enrolled(runner):
    stamp, data, row = published(runner)
    row.pop('engagement')
    runner.store.save(data)
    runner.engager = lambda *a, **k: pytest.fail('Old posts must not be changed')
    assert runner.process_engagement_once(stamp) == 0
    assert 'engagement' not in runner.store.read()['posts'][row['id']]


def test_unsubmitted_prepared_slot_gains_plan_without_changing_identity(runner):
    row = runner.prepare()
    data = runner.store.read()
    data['posts'][row['id']].pop('engagement')
    runner.store.save(data)
    upgraded = runner.prepare()
    assert upgraded['engagement']['comment_text']
    for key in ('id', 'due_at', 'caption', 'image_sha256', 'attempts', 'submission_started'):
        assert upgraded[key] == row[key]


@pytest.mark.parametrize('field', ['comment_text', 'caption_sha256', 'post_url', 'version'])
def test_changed_comment_plan_is_held_before_browser_access(runner, field):
    stamp, data, row = published(runner)
    row['engagement'][field] = 99 if field == 'version' else 'changed'
    runner.store.save(data)
    runner.engager = lambda *a, **k: pytest.fail('Changed identity reached browser')
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 0
    saved = runner.store.read()['posts'][row['id']]
    assert saved['engagement']['status'] == ('pending' if field == 'version' else 'held')
    assert saved['engagement']['attempts'] == 0 and saved['status'] == 'published'


def test_unknown_comment_outcome_is_durable_and_reconciled_after_restart(runner):
    stamp, data, row = published(runner)
    def interrupted(payload, *, checkpoint):
        checkpoint(comment_submission_started=True)
        assert runner.store.read()['posts'][row['id']]['engagement']['comment_submission_started']
        raise SystemExit('Backend interrupted after sending comment')
    runner.engager = interrupted
    with pytest.raises(SystemExit):
        runner.process_engagement_once(stamp + timedelta(minutes=25))
    assert runner.store.read()['posts'][row['id']]['engagement']['status'] == 'running'
    def reconcile(payload, *, checkpoint):
        assert payload['engagement']['comment_submission_started']
        checkpoint(comment_id=COMMENT_ID, comment_confirmed=True)
        return proof(payload)
    restarted = community.Runner(runner.api, runner.store, publisher=runner.publisher,
        verifier=runner.verifier, engager=reconcile)
    assert restarted.process_engagement_once(stamp + timedelta(minutes=25)) == 1
    saved = restarted.store.read()
    assert saved['posts'][row['id']]['engagement']['attempts'] == 2
    assert saved['posts'][row['id']]['post_url'] == REMOTE and runner.events == ['prepare', 'submit']


def test_last_reserved_attempt_after_crash_can_only_observe_existing_actions(runner):
    stamp, data, row = published(runner)
    row['engagement'].update(status='running', attempts=policy.MAX_ATTEMPTS,
        comment_submission_started=True, comment_id=COMMENT_ID)
    runner.store.save(data)
    def observe(payload, **_):
        assert payload['engagement']['verify_only'] is True
        return proof(payload)
    runner.engager = observe
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 1
    assert runner.store.read()['posts'][row['id']]['engagement']['attempts'] == policy.MAX_ATTEMPTS


def test_failures_back_off_without_republishing_or_advancing_schedule(runner):
    stamp, data, row = published(runner)
    calls = []
    def failure(payload, *, checkpoint):
        calls.append(payload['id'])
        checkpoint(comment_submission_started=True)
        raise RuntimeError('Response lost')
    runner.engager = failure
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 0
    saved = runner.store.read()
    assert saved['next_due_at'] == data['next_due_at']
    assert saved['posts'][row['id']]['status'] == 'published'
    assert saved['posts'][row['id']]['engagement']['status'] == 'needs_review'
    assert runner.process_engagement_once(stamp + timedelta(minutes=25) + timedelta(seconds=59)) == 0
    assert len(calls) == 1
    assert runner.process_engagement_once(stamp + timedelta(minutes=25) + timedelta(seconds=60)) == 0
    assert len(calls) == 2 and runner.events == ['prepare', 'submit']
    assert runner.process_engagement_once(stamp + timedelta(minutes=25) + timedelta(hours=1)) == 0
    assert runner.process_engagement_once(stamp + timedelta(minutes=25) + timedelta(hours=2)) == 0
    assert len(calls) == policy.MAX_ATTEMPTS


@pytest.mark.parametrize('key,value', [('post_url', 'https://www.youtube.com/post/UgOTHERABCDEFGHIJK'),
    ('target_channel_id', 'UC-wrong'), ('comment_text', 'wrong'), ('comment_id', 'bad'),
    ('liked', False), ('comment_confirmed', False), ('pinned', False)])
def test_incomplete_or_mismatched_remote_evidence_cannot_report_success(runner, key, value):
    stamp, _, row = published(runner)
    runner.engager = lambda payload, **_: {**proof(payload), key: value}
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 0
    saved = runner.store.read()['posts'][row['id']]
    assert saved['engagement']['status'] != 'completed' and saved['upload_confirmed']


def test_existing_comment_id_cannot_be_replaced_by_a_different_valid_id(runner):
    stamp, data, row = published(runner)
    row['engagement']['comment_id'] = 'UgDIFFERENTCOMMENTIDENTITY'
    runner.store.save(data)
    runner.engager = lambda payload, **_: proof(payload)
    assert runner.process_engagement_once(stamp + timedelta(minutes=25)) == 0
    assert runner.store.read()['posts'][row['id']]['engagement']['comment_id'] == 'UgDIFFERENTCOMMENTIDENTITY'


def test_api_preserves_opt_out_when_only_schedule_is_edited(runner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    community.install(app, runner.api)
    client = TestClient(app)
    enabled = client.get('/api/youtube/community').json()
    assert enabled['engagement_version'] == 1 and enabled['engagement_duplicate_guard']
    response = client.post('/api/youtube/community/settings', json=dict(enabled=True, auto_engagement=False))
    assert response.status_code == 200 and response.json()['config']['auto_engagement'] is False
    edited = client.post('/api/youtube/community/settings', json=dict(enabled=True, interval_days=1, post_time='11:30'))
    assert edited.json()['config']['auto_engagement'] is False
    invalid = client.post('/api/youtube/community/settings', json=dict(enabled=True, auto_engagement='false'))
    assert invalid.status_code == 422


def test_unconnected_native_automation_does_not_make_external_writes(runner):
    stamp,_,row=published(runner)
    runner.engager=None
    assert runner.state()['engagement_automation']['available'] is False
    assert runner.process_engagement_once(stamp+timedelta(minutes=25))==0
    assert runner.store.read()['posts'][row['id']]['engagement']['attempts']==0
    with pytest.raises(ValueError,match='belum didukung'):
        runner.configure({'auto_engagement':True})
