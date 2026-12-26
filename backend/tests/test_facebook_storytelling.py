from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import wave

import pytest

import api
import facebook_film as film
import facebook_originals as originals
import facebook_story_catalogue as catalogue
import facebook_storytelling as story
import facebook_screenplay as screenplay
import facebook_strategy as strategy
import long_video_qc as qc
from test_facebook_film import film_plan


@pytest.fixture
def long_plan(film_plan):
    plan=deepcopy(film_plan)
    plan['editorial']=deepcopy(catalogue.catalogue()[0]['editorial'])
    plan['storytelling']=deepcopy(story.LEGACY_PROFILE)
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
    plan['stages']=[dict(title=title,text=scene['narration']) for title,scene in zip(story.LEGACY_BEATS,scenes)]
    spans=[4.]+[116/7]*7
    cursor=0.
    for stage,span in zip(plan['stages'],spans):
        stage.update(start=cursor,end=cursor+span);cursor+=span
    return plan


@pytest.fixture
def minute_plan(long_plan):
    plan=deepcopy(long_plan)
    plan['storytelling']=deepcopy(story.PROFILE)
    scenes=plan['production']['scenes'][:5]
    plan['production'].update(scenes=scenes,motion_kind=film.MOTION_KIND)
    start=0
    plan['stages']=[]
    for index,(title,scene,end) in enumerate(zip(story.BEATS,scenes,(4,17,31,45,60))):
        if index:
            scene['narration']=' '.join(scene['narration'].split()[:33])
        if index in (0,2,3):
            scene['shots'][1]['motion_2d']='blink'
        plan['stages'].append(dict(title=title,text=scene['narration'],start=start,end=end))
        start=end
    return plan


@pytest.fixture
def dialogue_plan(minute_plan):
    plan=deepcopy(minute_plan)
    contract=plan['production']
    contract['screenplay_version']=screenplay.VERSION
    contract['characters'][0].update(name='Dina',gender='female',voice='id-ID-GadisNeural')
    contract['characters'].extend([
        dict(id='CHAR_002',name='Raka',gender='male',appearance='Dark hair and a blue sweater.',voice='jv-ID-DimasNeural'),
        dict(id='CHAR_003',name='Mira',gender='female',appearance='Green scarf and a light apron.',voice='jv-ID-SitiNeural')])
    spoken=[]
    for index,(scene,stage) in enumerate(zip(contract['scenes'],plan['stages'])):
        group=index==2
        cast=['CHAR_001','CHAR_002','CHAR_003'] if group else ['CHAR_001']
        speakers=['CHAR_002','CHAR_003'] if group else ['NARRATOR','CHAR_001']
        words=stage['text'].split()
        cut=len(words)//2
        scene.update(place='The same room with a green door.',participants=cast,
            dialogue_turns=[dict(speaker=speaker,addressee='CHAR_001' if group else None,text=' '.join(line))
                            for speaker,line in zip(speakers,(words[:cut],words[cut:]))])
        for number,(shot,speaker) in enumerate(zip(scene['shots'],speakers),1):
            people=cast if group and number==1 else [speaker if speaker!='NARRATOR' else 'CHAR_001']
            shot.update(characters=people,framing='wide' if len(people)>1 else 'close',angle='eye_level',
                dialogue_turn=number,motion_2d='speak' if speaker!='NARRATOR' and len(people)==1 else 'none',
                blocking=[dict(character=person,position=position,action=action) for person,position,action
                          in zip(people,('left','center','right') if len(people)>1 else ('center',),
                                 ('Checks a folded note.','Points to the green door.','Listens with raised eyebrows.'))])
            begin,end=stage['start'],stage['end']
            middle=(begin+end)/2
            start,stop=(begin,middle) if number==1 else (middle,end)
            spoken.append((start,stop))
    plan['dialogue_timing']=[dict(turn,start=start,end=end,speech_windows=[[start+.1,end-.1]])
        for turn,(start,end) in zip(screenplay.spoken_stages(contract),spoken)]
    return plan


def test_group_coverage_and_two_speakers_follow_measured_turns(dialogue_plan):
    shots=film.timeline(dialogue_plan,60)
    group,close=shots[4:6]
    assert group['characters']==['CHAR_001','CHAR_002','CHAR_003'] and group['framing']=='wide'
    assert group['speaker']=='CHAR_002' and close['speaker']=='CHAR_003'
    assert group['voice']=='jv-ID-DimasNeural' and close['voice']=='jv-ID-SitiNeural'
    assert (group['start_frame'],group['end_frame'],close['start_frame'],close['end_frame'])==(510,720,720,930)
    prompt=film.shot_prompt(dialogue_plan['production'],group,'9:16')
    assert all(term in prompt for term in ('Exactly 3 characters','Raka at frame center','Mira at frame right'))
    assert screenplay.caption_segments(dialogue_plan,labels=True)[4].text.startswith('Raka: ')
    assert not screenplay.caption_segments(dialogue_plan,labels=False)[4].text.startswith('Raka: ')


@pytest.mark.parametrize('count',[6,7])
def test_fixed_shots_have_300_frames_and_each_visible_actor_has_a_track(dialogue_plan,count):
    plan=deepcopy(dialogue_plan)
    plan['storytelling']=story.profile('reel',plan['editorial'],count)
    plan['stages']=plan['stages'][:3]
    plan['production']['scenes']=scenes=plan['production']['scenes'][:3]
    if count==7:
        last=scenes[-1]
        new=deepcopy(last['shots'][-1]);new['dialogue_turn']=3
        last['shots'].append(new)
        last['dialogue_turns'].append(dict(speaker='CHAR_003',addressee='CHAR_001',
            text='Kalau semuanya sudah mendengar petunjuk itu, mari kita buka pintu bersama dan periksa hasilnya.'))
        last['narration']=screenplay.spoken_text(last)
        plan['stages'][-1]['text']=last['narration']
    cursor=0
    for stage,scene in zip(plan['stages'],scenes):
        stop=cursor+10*len(scene['shots'])
        stage.update(start=cursor,end=stop)
        cursor=stop
        for shot in scene['shots']:
            shot['motion_tracks']=[dict(subject=actor,detail='Face and upper shoulders',mode='lean',direction='left')
                                   for actor in shot['characters']]
    plan['dialogue_timing']=[dict(turn,start=i*10,end=(i+1)*10,speech_windows=[[i*10+.2,i*10+7]])
        for i,turn in enumerate(screenplay.spoken_stages(plan['production']))]
    shots=film.timeline(plan,count*10)
    assert len(shots)==count and shots[-1]['end_frame']==count*300
    assert all(shot['end_frame']-shot['start_frame']==300 for shot in shots)
    assert len(shots[4]['motion_tracks'])==3
    scene3=scenes[-1]
    scene3['shots'][0]['motion_tracks'].pop()
    with pytest.raises(ValueError,match='setiap tokoh'):
        film.timeline(plan,count*10)


@pytest.mark.parametrize('fault',['missing_actor','missing_action','hidden_speaker','wrong_turn','same_voice','wrong_gender','wrong_time'])
def test_screenplay_rejects_unclear_coverage_or_dialogue(dialogue_plan,fault):
    production=dialogue_plan['production']
    wide,close=production['scenes'][2]['shots']
    if fault=='missing_actor':wide['characters'].pop()
    if fault=='missing_action':wide['blocking'][0]['action']=''
    if fault=='hidden_speaker':
        close.update(characters=['CHAR_001'])
        close['blocking'][0]['character']='CHAR_001'
    if fault=='wrong_turn':close['dialogue_turn']=1
    if fault=='same_voice':production['characters'][2]['voice']=production['characters'][1]['voice']
    if fault=='wrong_gender':production['characters'][1]['gender']='female'
    if fault=='wrong_time':dialogue_plan['dialogue_timing'][5]['start']+=.5
    with pytest.raises(ValueError):film.timeline(dialogue_plan,60)


def test_reel_minute_covers_1800_frames_with_motion_in_three_scenes(minute_plan):
    minute_plan['production']['scenes'][2]['shots'][0]['weight']=10
    minute_plan['production']['scenes'][2]['shots'][1]['weight']=.1
    shots=film.timeline(minute_plan,60)
    assert len(shots)==10 and shots[0]['start_frame']==0 and shots[-1]['end_frame']==1800
    assert all(a['end_frame']==b['start_frame'] for a,b in zip(shots,shots[1:]))
    assert all(1<=shot['duration']<=8.5 for shot in shots)
    assert [shot['scene_id'] for shot in shots if shot.get('motion_2d')]==['SCENE_001','SCENE_003','SCENE_004']
    probe=dict(format=dict(duration='60'),streams=[dict(codec_type='video',codec_name='h264',width=1080,height=1920),dict(codec_type='audio')])
    assert not strategy.media_issues(probe,storytelling_plan=minute_plan)
    assert strategy.media_issues(probe)
    generated=api.ClipJobRequest(target_platform='facebook',facebook_autopilot_key='minute',max_duration=62)
    assert (generated.min_duration,generated.max_duration)==(58,62)


def test_new_minute_plan_rejects_camera_only_and_slow_opening(minute_plan):
    minute_plan['stages'][0]['end']=6
    with pytest.raises(ValueError,match='Pembuka Reel 60 detik'):
        film.timeline(minute_plan,60)
    minute_plan['production']['scenes'][0]['shots'][1].pop('motion_2d')
    with pytest.raises(ValueError,match='sedikitnya tiga babak'):
        film.validate(minute_plan['production'],minute_plan)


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


@pytest.mark.parametrize('fixture,batch_size',[('dialogue_plan',3),('long_plan',4)])
def test_author_locks_narrative_before_two_small_visual_batches(fixture,batch_size,request,monkeypatch):
    import llm
    long_plan=request.getfixturevalue(fixture)
    raw={k:deepcopy(long_plan[k]) for k in ('title','caption','production')}
    visual=[]
    count=long_plan['storytelling']['scene_count']
    for start in (0,batch_size):
        visual.append(dict(scenes=[dict(scene_id=s['scene_id'],shots=deepcopy(s['shots']))
                                  for s in raw['production']['scenes'][start:start+batch_size]]))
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
    assert len(calls)==3 and len(result['production']['scenes'])==count
    assert [len(json.loads(call[1][1]['content'])['scenes']) for call in calls[1:]]==[batch_size,count-batch_size]
    film.validate(result['production'],result)
    assert result['production']['motion_kind']==film.MOTION_KIND


def test_local_editor_repairs_shout_and_preserves_the_cast(dialogue_plan,monkeypatch):
    editor=film.story_editor
    script=dialogue_plan['production']
    original=deepcopy(script)
    scene=script['scenes'][0]
    index=next(i for i,turn in enumerate(scene['dialogue_turns'],1) if turn['speaker']!=screenplay.NARRATOR)
    requested=dict(scene_id=scene['scene_id'],turn=index)
    calls=[]

    def model(system,data,schema):
        calls.append(data)
        return dict(checks={name:True for name in editor.CHECKS},note='Penutur memperingatkan temannya dari jauh.',
                    turns=[],states=[],beats={},shouts=[requested]),'local-digest'

    def validate(replacement):
        for item in replacement['scenes']:
            item['narration']=screenplay.spoken_text(item)
        screenplay.validate_script(replacement)

    monkeypatch.setattr(editor,'local_reply',model)
    history=[dict(premise='Sebelumnya tokoh salah membawa kotak kue.')]
    result=editor.polish(script,dialogue_plan['editorial'],history,validate,None)
    after=result['scenes'][0]['dialogue_turns'][index-1]
    before=original['scenes'][0]['dialogue_turns'][index-1]
    assert after=={**before,'delivery':'shout'}
    assert result['characters']==original['characters'] and script==original
    assert len(calls)==2 and calls[1]['recheck'] and calls[0]['previous_stories']==history
    records=result['editorial_review']['reviews']
    assert not records[0]['checks']['delivery'] and records[1]['checks']['delivery']


def test_editor_holds_a_repeated_reveal_and_payoff_even_when_model_marks_pass(dialogue_plan,monkeypatch):
    editor=film.story_editor
    script=dialogue_plan['production']
    repeat=dict(premise='Premis sebelumnya',reveal=script['narrative']['reveal'],
                payoff=script['narrative']['meaningful_payoff'])
    monkeypatch.setattr(editor,'local_reply',lambda *args: (dict(
        checks={name:True for name in editor.CHECKS},note='Naskah lengkap.',
        turns=[],states=[],beats={},shouts=[]),'local-digest'))
    result,_=editor.review(script,dialogue_plan['editorial'],[repeat],recheck=False)
    assert not result['checks']['novelty'] and 'Premis sebelumnya' in result['note']


def test_local_editor_reasks_once_when_checks_fail_without_any_correction(dialogue_plan,monkeypatch):
    editor=film.story_editor
    script=dialogue_plan['production']
    calls=[]
    def model(system,data,schema):
        calls.append(data)
        checks={name:len(calls)>1 for name in editor.CHECKS}
        return dict(checks=checks,note='Naskah sudah sesuai.',turns=[],states=[],beats={},shouts=[]),'local-digest'
    monkeypatch.setattr(editor,'local_reply',model)
    result,_=editor.review(script,dialogue_plan['editorial'],[],recheck=False)
    assert len(calls)==2 and all(result['checks'].values())


def test_local_editor_skips_invalid_proposal_and_keeps_valid_one(dialogue_plan):
    editor=film.story_editor
    script=dialogue_plan['production']
    scene=script['scenes'][0]
    index=next(i for i,turn in enumerate(scene['dialogue_turns'],1) if turn['speaker']!=screenplay.NARRATOR)
    valid=dict(scene_id=scene['scene_id'],turn=index,text='Kalimat baru yang tetap singkat dan jelas.',delivery='firm')
    invalid=dict(scene_id='SCENE_999',turn=1,text='Tidak valid.',delivery='neutral')
    def validate(replacement):
        for item in replacement['scenes']:
            item['narration']=screenplay.spoken_text(item)
        screenplay.validate_script(replacement)
    out=editor.apply_valid_edits(script,dict(turns=[invalid,valid],states=[],beats={}),validate)
    after=out['scenes'][0]['dialogue_turns'][index-1]
    assert after['text']=='Kalimat baru yang tetap singkat dan jelas.' and after['delivery']=='firm'
    assert script['scenes'][0]['dialogue_turns'][index-1] is not after


def test_local_editor_state_edit_keeps_scene_continuity(dialogue_plan):
    editor=film.story_editor
    script=dialogue_plan['production']
    first,second=script['scenes'][:2]
    assert first['end_state']==second['initial_state']
    revised=editor.apply_edits(script,dict(turns=[],states=[dict(scene_id=first['scene_id'],
        initial_state=first['initial_state'],end_state='Keadaan baru yang menyambung ke babak berikutnya.')],beats={}))
    assert revised['scenes'][1]['initial_state']=='Keadaan baru yang menyambung ke babak berikutnya.'
    assert script['scenes'][0]['end_state']==first['end_state']


def test_new_reel_runs_local_editor_before_authoring_its_six_shots(dialogue_plan,monkeypatch):
    import llm

    plan=deepcopy(dialogue_plan)
    plan['storytelling']=story.profile('reel',plan['editorial'])
    scenes=plan['production']['scenes'][:3]
    plan['production']['scenes']=scenes
    raw={key:deepcopy(plan[key]) for key in ('title','caption','production')}
    storyboard=[]
    for scene in raw['production']['scenes']:
        shots=scene.pop('shots')
        for shot in shots:
            shot['motion_tracks']=[dict(subject=actor,detail='Head and shoulders',mode='lean',direction='left')
                                   for actor in shot['characters']]
            shot['performance']=dict(objective='Reveal the clue.',emotion='Careful.',action='Turn toward the clue.',
                initial_pose='Looking forward.',final_pose='Looking at the clue.',object_interaction='Hold the lamp steadily.',
                environment_motion='Curtain moves softly.',lighting='Warm practical lamp, fixed exposure.',
                sound_effects='none',transition='cut')
        storyboard.append(dict(scene_id=scene['scene_id'],shots=shots))
    events=[]
    replies=iter([raw,dict(scenes=storyboard)])

    def write(_config,messages,**kwargs):
        user=json.loads(messages[1]['content'])
        if 'scenes' in user:
            assert user['scenes'][0]['dialogue_turns'][1]['delivery']=='shout'
            events.append('storyboard')
        else:
            events.append('draft')
        return json.dumps(next(replies))

    def polish(contract,editorial,history,validate,progress):
        events.append('local_editor')
        assert history[0]['premise']=='Cerita sebelumnya berbeda.'
        contract['scenes'][0]['dialogue_turns'][1]['delivery']='shout'
        validate(contract)
        return contract

    history=[dict(editorial=dict(premise='Cerita sebelumnya berbeda.',genre='comedy'),
                  authored_plan=deepcopy(dialogue_plan))]
    monkeypatch.setattr(llm,'chat_completion',write)
    monkeypatch.setattr(film.story_editor,'polish',polish)
    result=film.author(plan,[],dict(base_url='http://configured',model='writer'),history=history)
    assert events==['draft','local_editor','storyboard']
    assert sum(len(scene['shots']) for scene in result['production']['scenes'])==6


@pytest.mark.parametrize('target',[60,120])
@pytest.mark.parametrize('seconds',[30,80,150,300,float('nan')])
def test_unnatural_audio_speed_cannot_fake_a_duration(seconds,target):
    with pytest.raises(ValueError):story.measured_tempo(seconds,target)


@pytest.mark.parametrize('profile',[story.PROFILE,story.LEGACY_PROFILE])
def test_measured_audio_clock_and_all_subtitles_are_retimed_together(tmp_path,profile):
    if not shutil.which('ffmpeg'):pytest.skip('ffmpeg required')
    target=profile['target_seconds']
    stages=[dict(text=f'Narasi adegan {i}') for i in range(profile['scene_count'])]
    part=target*1.035/len(stages)
    for i,stage in enumerate(stages):
        decoded=tmp_path/f'voice_{i}.wav';subtitle=tmp_path/f'voice_{i}.srt'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'sine=frequency=440:duration={part}',
                        '-ar','48000','-ac','1',str(decoded)],check=True,capture_output=True)
        subtitle.write_text(f'1\n00:00:00,000 --> {originals.srt_time(part-.1)}\n{stage["text"]}\n')
        (tmp_path/f'voice_{i}.json').write_text(json.dumps(dict(
            identity=dict(text=stage['text'],voice='id-ID-ArdiNeural',rate='-5%',provider='edge_tts'),
            audio_sha256=originals.qc.sha256(decoded),subtitles_sha256=originals.qc.sha256(subtitle))))
    _,cues,length=originals.voice(stages,tmp_path,lambda *_:None,rate='-5%',
        **{key:profile[key] for key in ('min_seconds','max_seconds','target_seconds')})
    assert abs(length-target)<.1
    assert stages[-1]['end']==length
    assert target-1<cues[-1].end<=length
    assert all(a.end<=b.start for a,b in zip(cues,cues[1:]))


def test_fixed_shot_audio_keeps_dialogue_inside_its_own_slot(tmp_path):
    sources=[]
    for index in range(2):
        path=tmp_path/f'voice_{index}.wav'
        with wave.open(str(path),'wb') as track:
            track.setparams((1,2,48000,0,'NONE','not compressed'))
            track.writeframes(bytes(3*48000*2))
        sources.append(path)
    stages=[dict(start=0.,end=3.),dict(start=3.,end=6.)]
    cues=[SimpleNamespace(turn_index=i,start=i*3+.5,end=i*3+2.5) for i in range(2)]
    path,rows,length=originals.fixed_shot_voice(stages,sources,cues,tmp_path,10)
    assert length==20 and originals.duration(path)==20
    assert [(cue.start,cue.end) for cue in rows]==[(.5,2.5),(10.5,12.5)]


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
    snapshot['bonus']['minimum_duration_seconds']=90
    result=policy.bonus_plan(snapshot,[row],current)
    assert result['locally_confirmed_reels']==1 and result['priority'] is False
    assert result['state']=='duration_not_supported'


def test_new_schedule_uses_minute_story_when_two_minute_opt_in_is_disabled(tmp_path):
    from facebook_api import Store
    from facebook_runner import Runner
    store=Store(tmp_path/'facebook_workspace.json')
    store.data['autopilot']=dict(long_story_enabled=False,render_style='cinematic_3d')
    worker=Runner(None,lambda:store,session_check=None,enqueue=None,retry=None)
    assert worker.story_settings('reel',dict(genre='comedy'))['storytelling']==story.DEFAULT_PROFILE
    assert worker.story_settings('reel',dict(genre='comedy'),shot_count=7)['storytelling']==story.FIXED_PROFILES[7]
    assert all(worker.story_settings('reel',entry['editorial'])['storytelling']==story.DEFAULT_PROFILE
               for entry in catalogue.catalogue())
    assert worker.story_settings('story',dict(genre='comedy'))['storytelling'] is None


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
        result['screenplay_checks']={key:True for key in screenplay.QC_CHECKS}
        if failure=='missing_check' and len(calls)==2:result.pop('screenplay_checks')
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(result)))])).encode())
    monkeypatch.setattr(qc.urllib.request,'urlopen',response)
    evidence=dict(storytelling=story.PROFILE,target_platform='facebook',original_demo=True,
                  production_contract=dict(engine=film.ENGINE,screenplay_version=screenplay.VERSION,
                      scenes=[dict(scene_id=f'SCENE_{i+1:03}') for i in range(5)]))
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
