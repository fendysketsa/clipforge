from contextlib import nullcontext
from datetime import datetime,timezone
import json

from fastapi.testclient import TestClient
import pytest

import api
import facebook_api
import facebook_browser
import facebook_destinations as destinations
import facebook_identity
import facebook_trends as trends
import facebook_story_catalogue as fiction
import facebook_autopilot as policy
from test_facebook_autopilot import runner
from test_facebook_workspace import rendered


def data():
    return dict(session=dict(account_verified=True,verified_profile_id='11111',profile_id='11111',
        profile_url='https://www.facebook.com/profile.php?id=11111',profile_name='Owner'),
        destinations={'fnd':dict(label='FND',kind='page',owner_id='11111',profile_id='22222',
            profile_url='https://www.facebook.com/profile.php?id=22222',enabled=True,verified=True,
            theme_keys=['comedy','digital_life'],niche='Humor kehidupan digital dan kerja')},
        destination_rotation=dict(enabled=True,last_reserved_id='main'))


def test_rotation_reservations_are_durable_and_old_jobs_stay_on_main():
    state=data();first={};target=destinations.choose(state)
    assert target['id']=='fnd'
    destinations.reserve(state,first,target)
    restored=json.loads(json.dumps(state))
    assert destinations.choose(restored)['id']=='main'
    assert destinations.row_destination(restored,first)['id']=='fnd'
    assert destinations.row_destination(restored,{})['id']=='main'
    restored['destinations']['fnd']['profile_id']='33333'
    with pytest.raises(ValueError,match='Identitas tujuan berubah'):destinations.row_destination(restored,first)


def test_unverified_page_turn_never_silently_falls_back_to_main():
    state=data();state['destinations']['fnd']['verified']=False
    with pytest.raises(ValueError,match='tidak dialihkan'):destinations.choose(state)
    state=data();state['session']['verified_profile_id']='99999'
    assert not destinations.targets(state)['fnd']['verified']


@pytest.mark.parametrize('url',['https://www.facebook.com.evil.test/fnd','http://facebook.com/fnd',
    'https://user:password@facebook.com/fnd','https://facebook.com/me','https://facebook.com/reels/create'])
def test_target_url_must_identify_a_real_facebook_profile(url):
    with pytest.raises(ValueError):destinations.canonical_profile_url(url)


def test_repeat_build_keeps_target_and_does_not_consume_another_turn(runner):
    worker,store,key,_=runner
    store.data.update(data());store.data['autopilot_runs'][key]['status']='dropped'
    first=worker.request_original('e'*32,'group',series='digital')
    assert first['destination_id']=='fnd'
    with worker.lock:
        repeat=worker.request_original('e'*32,'group',series='digital')
    assert repeat['job_id']==first['job_id'] and repeat['destination_id']=='fnd'
    assert store.data['destination_rotation']['reservations']==1
    store.data['autopilot_runs'][first['key']]['status']='dropped'
    second=worker.request_original('f'*32,'copy',series='digital')
    assert second['destination_id']=='main'


def test_identity_rejects_wrong_owner_or_active_actor_before_any_navigation(monkeypatch):
    target=destinations.targets(data())['fnd']
    monkeypatch.setattr(facebook_browser,'logged_user',lambda _: '99999')
    monkeypatch.setattr(facebook_browser,'active_user',lambda _: '22222')
    with pytest.raises(RuntimeError,match='Identitas akun/Page berubah'):facebook_identity.identity(object(),target)
    monkeypatch.setattr(facebook_browser,'logged_user',lambda _: '11111')
    monkeypatch.setattr(facebook_browser,'active_user',lambda _: '33333')
    with pytest.raises(RuntimeError,match='Identitas akun/Page berubah'):facebook_identity.identity(object(),target)


def test_page_needs_native_verification_before_rotation_can_be_enabled(monkeypatch):
    state=data();state.update(schema=1,uploads={},autopilot={'enabled':True,'trends_enabled':True});state['destinations']={};state['destination_rotation']={}
    ledger=api.JOBS_PATH.parent/'facebook_workspace.json';ledger.write_text(json.dumps(state))
    client=TestClient(api.app)
    payload=dict(id='fnd',label='FND',profile_url='https://www.facebook.com/profile.php?id=22222',
                 niche='Humor kehidupan digital dan kerja',theme_keys=['comedy','digital_life'])
    result=client.post('/api/facebook/destinations',json=payload)
    assert result.status_code==200,result.text
    page=result.json()['targets'][1]
    assert not page['verified'] and not page['enabled']
    assert client.post('/api/facebook/destinations/rotation',json={'enabled':True}).status_code==409
    monkeypatch.setattr(api,'social_upload_turn',lambda:nullcontext())
    monkeypatch.setattr(facebook_browser,'connection',lambda:nullcontext(object()))
    monkeypatch.setattr(facebook_identity,'bind_page',lambda context,target,owner:dict(target,
        verified=True,profile_id='22222',owner_switch_label='Owner',checked_at=datetime.now(timezone.utc).isoformat()))
    assert client.post('/api/facebook/destinations/fnd/verify').status_code==200
    enabled=client.post('/api/facebook/destinations/rotation',json={'enabled':True})
    assert enabled.status_code==200,enabled.text
    assert enabled.json()['next_destination_id']=='fnd'
    moved={**payload,'profile_url':'https://www.facebook.com/profile.php?id=33333'}
    assert client.post('/api/facebook/destinations',json=moved).status_code==409


def test_disjoint_target_themes_use_dated_evidence_without_relabeling_horror(monkeypatch):
    now=datetime.now(timezone.utc)
    snapshot=dict(state='ready',checked_at=now.isoformat(),basis='fixture',
        themes=[dict(key='horror',genre='horror',angle='Misteri',score=50),
                dict(key='digital_life',genre='comedy',angle='Humor teknologi',score=1)],
        evidence=[dict(theme='horror',url='https://example.org/horror'),
                  dict(theme='digital_life',url='https://example.org/tech')])
    calls=[]
    monkeypatch.setattr(fiction,'generate',lambda *args,trend_context=None:
        calls.append(trend_context) or dict(editorial={}))
    brief=trends.choose('seed',[],snapshot,{},now,render_style='cinematic_3d',allowed_themes=['comedy','digital_life'])
    assert calls[0]['genre']=='comedy' and brief['editorial']['trend']['theme']=='digital_life'
    with pytest.raises(ValueError):trends.choose('seed',[],snapshot,{},now,allowed_themes=['comedy'])


def test_same_file_cannot_be_cross_posted_to_page_from_another_job(rendered,monkeypatch):
    job,clip,_,_=rendered
    state=data();state.update(schema=1,uploads={})
    state['session']['checked_at']=datetime.now(timezone.utc).isoformat()
    ledger=api.JOBS_PATH.parent/'facebook_workspace.json';ledger.write_text(json.dumps(state))
    calls=[];monkeypatch.setattr(facebook_api,'start_background',lambda *args:calls.append(args))
    client=TestClient(api.app)
    first=client.post('/api/facebook/uploads',json=dict(job_id=job.id,clip_url=clip.url))
    assert first.status_code==200,first.text
    second_job=job.model_copy(deep=True);second_job.id='second-job';api.jobs[second_job.id]=second_job
    duplicate=client.post('/api/facebook/uploads',json=dict(job_id=second_job.id,clip_url=clip.url,destination_id='fnd'))
    assert duplicate.status_code==409 and 'lintas tujuan' in duplicate.json()['detail']
    assert len(calls)==1 and len(json.loads(ledger.read_text())['uploads'])==1


def test_page_context_restores_main_even_after_transfer_failure(monkeypatch):
    state=data();target=destinations.targets(state)['fnd'];owner=state['session'];active=['11111']
    monkeypatch.setattr(facebook_browser,'connection',lambda:nullcontext(object()))
    monkeypatch.setattr(facebook_browser,'logged_user',lambda _: '11111')
    monkeypatch.setattr(facebook_browser,'active_user',lambda _: active[0])
    monkeypatch.setattr(facebook_browser,'session',lambda *args,**kwargs:dict(account_verified=True,profile_name='Owner'))
    monkeypatch.setattr(facebook_identity,'switch',lambda context,label,expected_id:active.__setitem__(0,expected_id))
    monkeypatch.setattr(facebook_identity,'identity',lambda *args:dict(account_verified=True))
    with pytest.raises(ConnectionError):
        with facebook_identity.using(target,owner):
            assert active[0]=='22222'
            raise ConnectionError('offline')
    assert active[0]=='11111'


def test_page_publications_never_count_toward_main_profile_bonus():
    current=datetime(2026,12,13,12,tzinfo=timezone.utc)
    native=dict(account_verified=True,checked_at=current.isoformat(),bonus=dict(
        period_label='10 Des - 20 Des',required_reels=2,minimum_duration_seconds=10,completed_reels=0))
    uploads=[dict(destination_id='fnd',kind='reel',upload_confirmed=True,video_url='https://www.facebook.com/reel/1/',
                  duration_seconds=30,created_at=current.isoformat())]
    assert policy.bonus_plan(native,uploads,current)['locally_confirmed_reels']==0
    assert policy.bonus_plan(native,uploads,current,destination_id='fnd')['locally_confirmed_reels']==1


def test_main_qc_hold_does_not_block_an_independent_page_slot():
    current=datetime(2026,12,13,16,tzinfo=timezone.utc)
    rows={f'held-{kind}':dict(kind=kind,status='qc_wait',destination_id='main') for kind in ('reel','story')}
    assert policy.eligible(current,{},rows,[]) is None
    assert policy.eligible(current,{},rows,[],destination_id='fnd') is not None


def test_known_page_session_recovers_main_using_its_bound_identity(monkeypatch):
    state=data();state.update(schema=1,uploads={})
    ledger=api.JOBS_PATH.parent/'facebook_workspace.json';ledger.write_text(json.dumps(state))
    calls=[]
    monkeypatch.setattr(api,'social_upload_turn',lambda:nullcontext())
    monkeypatch.setattr(facebook_browser,'connection',lambda:nullcontext(object()))
    monkeypatch.setattr(facebook_browser,'active_user',lambda _: '22222')
    monkeypatch.setattr(facebook_browser,'logged_user',lambda _: '11111')
    monkeypatch.setattr(facebook_identity,'switch',lambda context,name,expected_id:calls.append(expected_id))
    monkeypatch.setattr(facebook_browser,'check_session',lambda **kwargs:dict(account_verified=True,profile_id='11111',profile_name='Owner'))
    result=TestClient(api.app).post('/api/facebook/session/check')
    assert result.status_code==200 and calls==['11111']
