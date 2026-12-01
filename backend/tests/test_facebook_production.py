"""Semantic production, physical continuity, scene reuse and publication holds."""
import base64
from copy import deepcopy
from datetime import datetime
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

import facebook_autopilot as policy
import facebook_motlab as renderer
import facebook_originals as originals
import facebook_production as production
import facebook_stories as stories


@pytest.fixture
def planned():
    plan=stories.plan('semantic-test','reel','berbagi buku dengan teman di sekolah',style='moral_anak')
    cast=[dict(id=f'CHAR_{i+1:03}',name=name,role='Teman sekolah',personality='Baik dan peduli',
          hair='neat',expression='curious',accessory='none',shirt=production.COLORS[i])
          for i,name in enumerate(('Raka','Naya'))]
    states=('Raka memegang buku','Teman mendekati Raka','Keduanya siap berbagi','Buku diterima teman','Teman berterima kasih')
    positions=((320,800,320,600),(320,600,320,600),(320,600,320,600),(320,600,320,600))
    objects=((400,1260,400,1260),(400,1260,400,1260),(400,1260,520,1260),(520,1260,520,1260))
    motions=(('observe','walk'),('talk','observe'),('give','give'),('wave','wave'))
    scenes=[]
    for i,(a,b,c,d) in enumerate(positions):
        ox,oy,tx,ty=objects[i]
        scenes.append(dict(scene_id=f'SCENE_{i+1:03}',role=production.STRUCTURES['story'][i],
            objective='Memperlihatkan contoh berbagi buku',initial_state=states[i],end_state=states[i+1],
            action='Teman berjalan mendekat' if i==0 else 'Buku diberikan kepada teman' if i==2 else 'Kedua teman saling berbicara',
            camera='medium',setting='school',time_of_day='day',narration=plan['stages'][i]['text'],
            actors=[dict(id='CHAR_001',motion=motions[i][0],from_x=a,to_x=c),
                    dict(id='CHAR_002',motion=motions[i][1],from_x=b,to_x=d)],
            object=dict(kind='book',from_x=ox,from_y=oy,to_x=tx,to_y=ty)))
        plan['stages'][i].update(start=i*8.,end=(i+1)*8.)
    plan['production']=dict(version=1,topic=plan['custom_topic'],engine='motlab',visual_style='authored_2d_cartoon',
        analysis=dict(category='moral_story',structure='story',meaning='Berbagi membantu teman',
                      message='Tawarkan buku kepada teman',audience='Anak sekolah dan keluarga'),characters=cast,scenes=scenes)
    plan['motion_timeline']=stories.timeline(plan)
    return plan


def test_scene_models_animate_actual_actions_and_keep_the_character_bible(planned):
    production.validate(planned['production'],planned)
    before=stories.scene(planned,16.2)['production_scene']
    middle=stories.scene(planned,20)['production_scene']
    after=stories.scene(planned,23.8)['production_scene']
    assert before['object']['x']==400 and middle['object']['x']==460 and after['object']['x']==520
    assert before['characters']==after['characters']==planned['production']['characters']
    assert stories.scene(planned,4)['production_scene']['actors'][1]['x']==700
    result=production.export_storyboard(planned,32)
    assert sum(s['duration'] for s in result['scenes'])==32


def test_measured_phrase_drives_prop_insert_and_foley(planned):
    scene = planned['production']['scenes'][2]
    phrase = scene['narration'].split()[0]
    scene['direction'] = dict(expression='focused', action_cue=phrase)
    planned['motion_direction_version'] = production.DIRECTION_VERSION
    production.validate(planned['production'], planned)
    planned['action_tracks'] = production.action_tracks(planned, [SimpleNamespace(start=18.2, text=phrase)])
    track = planned['action_tracks'][2]
    assert track['action']['start'] == 18.2
    assert [shot['camera'] for shot in track['shots']] == ['medium', 'insert']
    before = production.scene_at(planned, 2, 17)
    after = production.scene_at(planned, 2, 20)
    assert before['object']['x'] == 400 and after['object']['x'] == 520
    assert before['direction_frame']['camera'] == 'medium'
    assert after['direction_frame']['camera'] == 'insert'
    storyboard = production.export_storyboard(planned, 32)
    assert storyboard['timeline']['timebase'] == 'measured_tts_seconds'
    assert storyboard['timeline']['scenes'][2]['animation'][-1]['keyframes'][-1]['x'] == 520
    effects = originals.creative.sound_plan(planned, 32)['events']
    assert any(event['kind'] == 'footstep' for event in effects)
    assert any(event['kind'] == 'prop_contact' and event['start'] == round(track['action']['end'], 3)
               for event in effects)


def test_new_director_rejects_prop_travel_outside_hand_reach(planned):
    planned['motion_direction_version'] = production.DIRECTION_VERSION
    for scene in planned['production']['scenes']:
        scene['object'].update(from_x=780, to_x=780)
    planned['production']['scenes'][2]['object']['to_x'] = 820
    planned['production']['scenes'][3]['object'].update(from_x=820, to_x=820)
    with pytest.raises(ValueError, match='tidak terjangkau'):
        production.validate(planned['production'], planned)


def test_closing_closeup_follows_the_actor_named_in_narration(planned):
    final = planned['production']['scenes'][-1]
    final['narration'] = 'Naya melambaikan tangan dan Raka membalas.'
    final['camera'] = 'close'
    planned['stages'][-1]['text'] = final['narration']
    track = production.action_tracks(planned, [])[-1]
    assert track['lead']=='CHAR_002'
    assert [shot['camera'] for shot in track['shots']]==['medium','close']


def test_opt_in_flux_plate_is_validated_and_reused(planned,tmp_path,monkeypatch):
    monkeypatch.setenv('FACEBOOK_CINEMATIC_IMAGE_PROVIDER','cloudflare_flux')
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID','a'*32)
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN','test-token')
    image = Image.new('RGB',(512,768),'white')
    image.paste('blue',(0,0,256,768))
    encoded = io.BytesIO()
    image.save(encoded,format='JPEG')
    calls = []
    def respond(request,timeout):
        calls.append(request)
        return io.BytesIO(json.dumps({'result':{'image':base64.b64encode(encoded.getvalue()).decode()}}).encode())
    monkeypatch.setattr(renderer,'urlopen',respond)
    first = renderer.background_plate(planned,tmp_path)
    assert first == renderer.background_plate(planned,tmp_path)
    assert first['sha256'] == renderer.sha(tmp_path/renderer.PLATE_NAME)
    assert len(calls) == 1 and calls[0].full_url.endswith(renderer.FLUX_MODEL)
    monkeypatch.setenv('FACEBOOK_CINEMATIC_IMAGE_PROVIDER','local')
    assert renderer.background_plate(planned,tmp_path) == {}


@pytest.mark.parametrize('fault',['teleport_actor','teleport_object','change_prop','change_cast','change_narration','change_state','unsupported_action','static_only','nonfinite','overlap','feet_level_prop'])
def test_invalid_continuity_blocks_before_render(planned,fault):
    p=planned['production'];s=p['scenes']
    if fault=='teleport_actor':s[1]['actors'][1]['from_x']=800
    if fault=='teleport_object':s[1]['object']['from_x']=500
    if fault=='change_prop':s[1]['object']['kind']='coin'
    if fault=='change_cast':s[1]['actors'][1]['id']='OTHER'
    if fault=='change_narration':s[1]['narration']='Kejadian lain yang tidak ditampilkan'
    if fault=='change_state':s[1]['initial_state']='Keadaan tidak berkaitan'
    if fault=='unsupported_action':s[2]['actors'][0]['motion']='fly'
    if fault=='static_only':
        for shot in s:
            for actor in shot['actors']:actor.update(motion='talk',from_x=320,to_x=320)
            shot['object'].update(from_x=400,to_x=400)
    if fault=='nonfinite':s[0]['object']['from_x']=float('nan')
    if fault=='overlap':s[0]['actors'][1]['to_x']=400
    if fault=='feet_level_prop':s[0]['object']['from_y']=1340
    with pytest.raises(ValueError):production.validate(p,planned)


def test_cron_selects_varied_topics_supported_by_installed_engine():
    recent=[];styles=[]
    for i in range(20):
        topic=production.choose_topic(str(i),recent[-7:],styles[-3:])
        assert production.automatic_candidate(topic['text'])
        assert topic['text'] not in recent[-7:]
        recent.append(topic['text']);styles.append(topic['style'])
    assert len(set(styles))>=5
    assert not production.automatic_candidate('sejarah kerajaan Majapahit')
    assert not production.automatic_candidate('cara kerja mesin motor')
    assert production.classify('cara membuat kopi')['structure']=='tutorial'
    assert production.classify('menolong teman')['structure']=='story'
    assert production.classify('kenapa notifikasi ramai')['structure']=='explanation'


def test_uncertain_story_holds_its_identity_without_blocking_independent_reels():
    current=datetime.fromisoformat('2026-11-30T20:00:00+07:00')
    runs={'old-story':dict(status='needs_review',kind='story',upload_id='submitted-once')}
    before=deepcopy(runs)
    selected=policy.eligible(current,{},runs,[])
    assert selected['kind']=='reel' and runs==before
    runs.update({s['key']:{**s,'status':'completed'} for s in policy.slots(current) if s['kind']=='reel'})
    assert policy.eligible(current,{},runs,[]) is None


def test_new_semantic_lane_never_silently_uses_generic_template(planned):
    with pytest.raises(ValueError,match='Perencana AI'):
        production.author(planned,config={})


def test_model_contract_is_validated_and_forwarded_to_real_renderer(planned,monkeypatch):
    raw=dict(title=planned['title'],caption='Contoh berbagi buku yang membantu teman belajar bersama.',
        narration=[s['text'] for s in planned['stages']],panels=planned['story']['panels'],production=planned['production'])
    monkeypatch.setattr(production,'chat_completion',lambda *a,**k:json.dumps(raw))
    monkeypatch.setattr(production,'extract_json',json.loads)
    result=production.author(planned,config=dict(base_url='http://local',model='test'))
    assert result['authoring']=='semantic_production_pending_render_qc'
    assert result['production']==planned['production']
    with pytest.raises(ValueError,match='identik'):
        production.author(planned,[result['script_sha256']],dict(base_url='http://local',model='test'))


def test_invalid_model_json_gets_one_automatic_correction_then_stops(planned,monkeypatch):
    good=dict(title=planned['title'],caption='Contoh berbagi buku yang membantu teman belajar bersama.',
        narration=[s['text'] for s in planned['stages']],panels=planned['story']['panels'],production=planned['production'])
    calls=[]
    def respond(*args,**kwargs):
        calls.append(deepcopy(args[1]));return '{}' if len(calls)==1 else json.dumps(good)
    monkeypatch.setattr(production,'chat_completion',respond)
    monkeypatch.setattr(production,'extract_json',json.loads)
    assert production.author(planned,config=dict(base_url='http://local',model='test'))['production']
    assert len(calls)==2 and 'Koreksi tepat satu kali' in calls[1][-1]['content']
    attempts=[]
    monkeypatch.setattr(production,'chat_completion',lambda *a,**k:attempts.append(True) or '{}')
    with pytest.raises(ValueError,match='setelah satu koreksi'):
        production.author(planned,config=dict(base_url='http://local',model='test'))
    assert len(attempts)==2


def test_valid_storyboard_with_short_narration_uses_one_focused_rewrite(planned,monkeypatch):
    raw=dict(title=planned['title'],caption='Contoh berbagi buku yang membantu teman belajar bersama.',
        narration=['Contoh teman membawa buku sekolah']*4,panels=planned['story']['panels'],production=deepcopy(planned['production']))
    for shot,line in zip(raw['production']['scenes'],raw['narration']):shot['narration']=line
    calls=[]
    def respond(*args,**kwargs):
        calls.append(deepcopy(args[1]))
        return json.dumps(raw if len(calls)==1 else {'narration':[s['text'] for s in planned['stages']]})
    monkeypatch.setattr(production,'chat_completion',respond)
    monkeypatch.setattr(production,'extract_json',json.loads)
    result=production.author(planned,config=dict(base_url='http://local',model='test'))
    assert len(calls)==2 and 'Tulis narasi Indonesia natural' in calls[1][0]['content']
    assert result['production']['characters']==planned['production']['characters']
    assert [s['text'] for s in result['stages']]==[s['text'] for s in planned['stages']]


def test_explicit_fiction_contract_does_not_require_a_filler_word_in_voiceover(planned):
    lines=[
        'Raka tiba sekolah sambil membawa buku pelajaran.',
        'Siti menunggu di bangku kelas tanpa buku pelajaran untuk mengikuti pelajaran yang dimulai hari ini.',
        'Raka berjalan ke bangku Siti dan meletakkan buku di tangannya, kemudian Siti membuka buku serta membaca baris pelajaran sambil Raka memperhatikan dengan teliti dari samping.',
        'Siti menaruh buku di tengah bangku agar mereka dapat melihat halaman yang sama, lalu keduanya membaca bersama hingga selesai belajar hari ini karena berbagi buku sangat bermanfaat.',
    ]
    raw=dict(title=planned['title'],caption='Berbagi buku membantu teman belajar bersama di sekolah.',
             narration=lines,panels=planned['story']['panels'],production=deepcopy(planned['production']))
    for shot,line in zip(raw['production']['scenes'],lines):shot['narration']=line
    assert not stories.FRAMING.search(' '.join(lines))
    assert production.assemble(planned,raw)['authoring']=='semantic_production_pending_render_qc'
    with pytest.raises(ValueError,match='klaim atau tautan'):stories._validated_ai(raw,'moral_anak')


def test_cached_upload_permission_requires_all_actual_production_checks(planned,tmp_path,monkeypatch):
    media=tmp_path/'clip.mp4';media.write_bytes(b'identity fixture')
    source=tmp_path/'source-plan.json';source.write_text(json.dumps(planned))
    media.with_suffix('.json').write_text(json.dumps(dict(original_demo=planned,render_source_sha256=originals.qc.sha256(source))))
    config=dict(model='test')
    monkeypatch.setattr(originals,'provider_config',lambda:config)
    monkeypatch.setattr(originals,'recovery_providers',lambda:[config])
    monkeypatch.setattr(originals,'audit_fingerprint',lambda *a,**k:'exact-fingerprint')
    monkeypatch.setattr(originals.motlab,'verify_evidence',lambda *a:None)
    report=dict(provider_model='test',fingerprint='exact-fingerprint',media_sha256=originals.qc.sha256(media),
        audit=dict(source_job_id='job',source_clip_url='/outputs/clip.mp4',decision='PASS_UPLOAD',confidence=1,
            upload_allowed=True,hard_gates={k:True for k in originals.qc.GATES},ai_checks={k:True for k in originals.qc.CHECKS}))
    def save():media.with_suffix('.auto-qc.json').write_text(json.dumps(report))
    save();assert not originals.automatic_pass(media,'job','/outputs/clip.mp4')
    report['production_checks']={k:True for k in production.QC_CHECKS}
    save();assert originals.automatic_pass(media,'job','/outputs/clip.mp4')
    report['production_checks']['motion']=False
    save();assert not originals.automatic_pass(media,'job','/outputs/clip.mp4')


def test_only_failed_scene_is_rendered_again_and_tampering_is_rejected(planned,tmp_path,monkeypatch):
    calls=[]
    def render(**kwargs):
        calls.append(kwargs['output'].parent.name)
        kwargs['output'].write_bytes(kwargs['page'].with_name('film.json').read_bytes())
    monkeypatch.setattr(renderer,'render_canvas_with_motlab',render)
    monkeypatch.setattr(renderer.subprocess,'run',lambda *a,**k:None)
    cues=[(i*8.,(i+1)*8.,f'Adegan {i+1}') for i in range(4)]
    _,stamp=renderer.render(planned,cues,32,tmp_path,originals.state,lambda *a:None)
    assert len(calls)==4
    renderer.verify_evidence(tmp_path,stamp)
    calls.clear()
    renderer.render(planned,cues,32,tmp_path,originals.state,lambda *a:None)
    assert calls==[]
    planned['production']['scenes'][2]['camera']='close'
    _,stamp=renderer.render(planned,cues,32,tmp_path,originals.state,lambda *a:None)
    assert calls==['scene-003']
    renderer.verify_evidence(tmp_path,stamp)
    (tmp_path/'scene-003/scene.mp4').write_bytes(b'changed')
    with pytest.raises(ValueError,match='Cache media'):renderer.verify_evidence(tmp_path,stamp)


def test_scene_repair_preserves_narration_endpoints_and_one_attempt(planned,monkeypatch):
    changed=deepcopy(planned['production']['scenes'][2]);changed['camera']='close'
    monkeypatch.setattr(production,'chat_completion',lambda *a,**k:json.dumps({'scenes':[changed]}))
    monkeypatch.setattr(production,'extract_json',json.loads)
    config=dict(base_url='http://local',model='test')
    result=production.repair(planned,['SCENE_003'],['Perjelas perpindahan buku.'],config)
    assert result['stages']==planned['stages'] and result['production']['characters']==planned['production']['characters']
    assert result['production']['scenes'][1]==planned['production']['scenes'][1]
    with pytest.raises(ValueError,match='satu perbaikan'):production.repair(result,['SCENE_003'],['Lagi'],config)
    changed['narration']='Mengganti kejadian agar terlihat bagus'
    with pytest.raises(ValueError,match='mengubah naskah'):production.repair(planned,['SCENE_003'],['Ubah'],config)
