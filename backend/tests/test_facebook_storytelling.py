from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import subprocess

import pytest

import api
import facebook_film as film
import facebook_originals as originals
import facebook_story_catalogue as catalogue
import facebook_storytelling as story
import facebook_strategy as strategy
import long_video_qc as qc
from test_facebook_film import film_plan


@pytest.fixture
def long_plan(film_plan):
    plan=deepcopy(film_plan)
    plan['editorial']=deepcopy(catalogue.catalogue()[0]['editorial'])
    plan['storytelling']=story.profile('reel',plan['editorial'])
    first='Maya mendengar tiga ketukan dari lantai kosong malam itu.'
    # Contract fixture only; actual model/narration examples are recorded separately.
    rest='Maya mengikuti bunyi itu sambil membawa sebuah lampu kecil dan menemukan pintu tua yang tertutup rapat. Ia memeriksa bingkai pintu dengan hati hati lalu melihat selembar pesan dari ayah yang selama ini belum pernah dibacanya sendiri. Pesan itu mengingatkannya pada janji yang terlupakan.'
    states=[f'Keadaan cerita {i}' for i in range(9)]
    template=deepcopy(plan['production']['scenes'][1])
    scenes=[]
    for i in range(8):
        scene=deepcopy(template)
        scene.update(scene_id=f'SCENE_{i+1:03}',narration=first if i==0 else rest,
                     initial_state=states[i],end_state=states[i+1])
        scenes.append(scene)
    plan['production']['scenes']=scenes
    plan['production']['narrative']={key:'Petunjuk ketukan di awal akhirnya menjelaskan pesan ayah yang belum dibaca.' for key in
        ('dramatic_question','opening_clue','reveal','meaningful_payoff','ending_echo')}
    plan['stages']=[dict(title=title,text=scene['narration']) for title,scene in zip(story.BEATS,scenes)]
    spans=[4.]+[116/7]*7
    cursor=0.
    for stage,span in zip(plan['stages'],spans):
        stage.update(start=cursor,end=cursor+span);cursor+=span
    return plan


def test_complete_eight_beat_story_covers_120_seconds_without_gaps(long_plan):
    film.validate(long_plan['production'],long_plan)
    shots=film.timeline(long_plan,120)
    assert len(shots)==16 and shots[0]['start_frame']==0 and shots[-1]['end_frame']==3600
    assert all(a['end_frame']==b['start_frame'] for a,b in zip(shots,shots[1:]))
    assert all(1<=s['duration']<=10 for s in shots)


@pytest.mark.parametrize('fault',['too_short','too_long','missing_payoff','short_script','missing_scene','missing_shot','profile','story_kind'])
def test_long_story_contract_cannot_be_satisfied_by_stretching_a_short(long_plan,fault):
    if fault=='too_short':
        with pytest.raises(ValueError):film.timeline(long_plan,55)
        return
    if fault=='too_long':
        with pytest.raises(ValueError):film.timeline(long_plan,140)
        return
    if fault=='missing_payoff':long_plan['production'].pop('narrative')
    if fault=='short_script':
        long_plan['stages'][1]['text']='Terlalu singkat.'
        long_plan['production']['scenes'][1]['narration']='Terlalu singkat.'
    if fault=='missing_scene':long_plan['production']['scenes'].pop()
    if fault=='missing_shot':long_plan['production']['scenes'][2]['shots'].pop()
    if fault=='profile':long_plan['storytelling']['max_seconds']=999
    if fault=='story_kind':long_plan['kind']='story'
    with pytest.raises(ValueError):film.validate(long_plan['production'],long_plan)


def test_two_minute_duration_is_scoped_to_generated_reels(long_plan):
    probe=dict(format=dict(duration='120'),streams=[dict(codec_type='video',codec_name='h264',width=1080,height=1920),dict(codec_type='audio')])
    assert not strategy.media_issues(probe,storytelling_plan=long_plan)
    assert strategy.media_issues(probe)
    assert story.profile('story',long_plan['editorial']) is None
    manual=api.ClipJobRequest(target_platform='facebook',max_duration=130)
    generated=api.ClipJobRequest(target_platform='facebook',facebook_autopilot_key='approved-slot',max_duration=130)
    assert manual.max_duration==55 and generated.max_duration==130 and generated.min_duration==110


def test_horror_lighting_is_atmospheric_but_keeps_visual_evidence_readable(long_plan):
    shot=long_plan['production']['scenes'][0]['shots'][0]
    prompt=film.shot_prompt(long_plan['production'],shot,'9:16','horror')
    assert 'Motivated moonlight' in prompt and 'readable faces and props' in prompt
    assert 'Warm directional sunlight' not in prompt


def test_two_minute_author_locks_narrative_before_two_small_visual_batches(long_plan,monkeypatch):
    import llm
    raw={k:deepcopy(long_plan[k]) for k in ('title','caption','production')}
    visual=[]
    for start in (0,4):
        visual.append(dict(scenes=[dict(scene_id=s['scene_id'],shots=deepcopy(s['shots']))
                                  for s in raw['production']['scenes'][start:start+4]]))
    for batch in visual:
        for scene in batch['scenes']:
            for shot in scene['shots']:
                shot['motion_prompt']='The same 3D character gently turns and gestures, fixed camera and unchanged clothing.'
                shot['performance']=dict(objective='Reveal the clue.', emotion='Curious and cautious.',
                    action='Turn toward the clue.',initial_pose='Looking forward.',final_pose='Looking at the clue.',
                    object_interaction='Hold the lamp steadily.',environment_motion='Curtain moves softly.',
                    lighting='Warm practical lamp, fixed exposure and white balance.',sound_effects='none',transition='cut')
    for scene in raw['production']['scenes']:scene.pop('shots')
    responses=iter([raw,*visual]);calls=[]
    def complete(*args,**kwargs):
        calls.append(args)
        return json.dumps(next(responses))
    monkeypatch.setattr(llm,'chat_completion',complete)
    result=film.author(long_plan,[],dict(base_url='http://configured',model='configured'))
    assert len(calls)==3 and len(result['production']['scenes'])==8
    assert all(len(json.loads(call[1][1]['content'])['scenes'])==4 for call in calls[1:])
    film.validate(result['production'],result)
    assert result['production']['motion_kind']=='camera_over_still_artwork'


@pytest.mark.parametrize('seconds',[30,80,150,300,float('nan')])
def test_unnatural_audio_speed_cannot_fake_a_two_minute_story(seconds):
    with pytest.raises(ValueError):story.measured_tempo(seconds)


def test_measured_audio_clock_and_all_subtitles_are_retimed_together(tmp_path):
    if not shutil.which('ffmpeg'):pytest.skip('ffmpeg required')
    stages=[dict(text=f'Narasi adegan {i}') for i in range(8)]
    for i,stage in enumerate(stages):
        decoded=tmp_path/f'voice_{i}.wav';subtitle=tmp_path/f'voice_{i}.srt'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=frequency=440:duration=15.5',
                        '-ar','48000','-ac','1',str(decoded)],check=True,capture_output=True)
        subtitle.write_text(f'1\n00:00:00,000 --> 00:00:15,400\n{stage["text"]}\n')
        (tmp_path/f'voice_{i}.json').write_text(json.dumps(dict(
            identity=dict(text=stage['text'],voice='id-ID-ArdiNeural',rate='-5%',provider='edge_tts'),
            audio_sha256=originals.qc.sha256(decoded),subtitles_sha256=originals.qc.sha256(subtitle))))
    _,cues,length=originals.voice(stages,tmp_path,lambda *_:None,rate='-5%',
                                min_seconds=110,max_seconds=130,target_seconds=120)
    assert abs(length-120)<.1
    assert stages[-1]['end']==length
    assert 119<cues[-1].end<=120
    assert all(a.end<=b.start for a,b in zip(cues,cues[1:]))


def test_cached_upload_approval_cannot_omit_new_narrative_checks(long_plan,tmp_path,monkeypatch):
    import facebook_production as production
    media=tmp_path/'story.mp4';media.write_bytes(b'fixture identity only')
    media.with_suffix('.json').write_text(json.dumps(dict(original_demo=long_plan)))
    media.with_suffix('.auto-qc.json').write_text(json.dumps(dict(
        provider_model='configured',production_checks={k:True for k in production.QC_CHECKS},audit={})))
    monkeypatch.setattr(originals,'recovery_providers',lambda:[dict(model='configured')])
    assert originals.automatic_pass(media,'job','/clip.mp4') is False


def test_two_minute_reel_is_counted_without_claiming_bonus_awarded():
    from test_facebook_autopilot import bonus_snapshot,moment
    import facebook_autopilot as policy
    current=moment()
    snapshot=bonus_snapshot(current)
    row=dict(kind='reel',upload_confirmed=True,video_url='https://www.facebook.com/reel/123456789/',
             created_at=current.isoformat(),duration_seconds=120)
    result=policy.bonus_plan(snapshot,[row],current)
    assert result['locally_confirmed_reels']==1 and result['awarded'] is False


def complete_review(decision='PASS_UPLOAD'):
    import facebook_production as production
    return dict(decision=decision,confidence=.95,hard_gates={k:True for k in qc.GATES},
                ai_checks={k:True for k in qc.CHECKS},production_checks={k:True for k in production.QC_CHECKS},
                storytelling_checks={k:True for k in story.QC_CHECKS},evidence=['Complete payoff at 118s.'],
                repair_instructions=[],scene_repairs=[])


@pytest.mark.parametrize('failure',[None,'DROP_SOURCE','missing_check'])
def test_every_long_story_frame_is_reviewed_under_provider_image_limit(monkeypatch,failure):
    config=dict(base_url='http://localhost/v1',model='configured',api_key='',media_export_authorized=False)
    frames=[dict(timestamp_seconds=i,data_url=f'data:image/jpeg;base64,frame{i}') for i in range(26)]
    calls=[]
    def response(request,**_):
        body=json.loads(request.data);calls.append(body)
        result=complete_review('DROP_SOURCE' if failure=='DROP_SOURCE' and len(calls)==2 else 'PASS_UPLOAD')
        if failure=='missing_check' and len(calls)==2:result.pop('storytelling_checks')
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(result)))])).encode())
    monkeypatch.setattr(qc.urllib.request,'urlopen',response)
    evidence=dict(storytelling=story.PROFILE,target_platform='facebook',original_demo=True,
                  production_contract=dict(engine=film.ENGINE,scenes=[dict(scene_id=f'SCENE_{i+1:03}') for i in range(8)]))
    if failure=='missing_check':
        with pytest.raises(ValueError,match='batch visual'):qc.vision_review(evidence,frames,config=config)
    else:
        result=qc.vision_review(evidence,frames,config=config)
        assert result['decision']==('DROP_SOURCE' if failure else 'PASS_UPLOAD')
        assert len(result['visual_review_batches'])==3
    seen=set()
    for call in calls:
        images=[item['image_url']['url'] for item in call['messages'][0]['content'] if item['type']=='image_url']
        assert len(images)<=qc.MAX_REVIEW_IMAGES
        seen.update(images)
    assert seen=={f['data_url'] for f in frames}


def test_motion_review_keeps_temporal_pairs_under_image_limit(monkeypatch):
    config=dict(base_url='http://localhost/v1',model='configured',api_key='',media_export_authorized=False)
    frames=[dict(timestamp_seconds=i,data_url=f'data:image/jpeg;base64,motion{i}') for i in range(50)]
    batches=[]
    def response(request,**_):
        body=json.loads(request.data)
        content=body['messages'][0]['content']
        assert 'actual character or meaningful object motion' in content[0]['text']
        images={item['image_url']['url'] for item in content if item['type']=='image_url'}
        assert len(images)<=qc.MAX_REVIEW_IMAGES
        batches.append(images)
        review=complete_review();review.pop('storytelling_checks')
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(review)))])).encode())
    monkeypatch.setattr(qc.urllib.request,'urlopen',response)
    result=qc.vision_review(dict(target_platform='facebook',original_demo=True,
        production_contract=dict(engine=film.ENGINE,motion_kind=film.LEGACY_3D_MOTION,scenes=[])),frames,config=config)
    assert result['production_checks']['motion'] is True
    assert set().union(*batches)=={f['data_url'] for f in frames}
    assert all(any({frames[i]['data_url'],frames[i+1]['data_url']}<=batch for batch in batches)
               for i in range(len(frames)-1))
