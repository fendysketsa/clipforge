"""Cinematic routing, measured edits, recovery evidence and publication holds."""
from contextlib import nullcontext
from copy import deepcopy
import base64
import io
import json
import subprocess
from urllib.error import HTTPError

import pytest
from PIL import Image

import facebook_film as film
import facebook_originals as originals
import facebook_production as production
import facebook_stories as stories


def test_series_cast_keeps_verified_art_after_movie_cleanup(tmp_path,monkeypatch):
    monkeypatch.setattr(film,'SERIES_REFERENCES',tmp_path/'archived')
    prior=tmp_path/'facebook_autopilot'/('a'*32)
    directory=prior/'film_project'
    directory.mkdir(parents=True)
    image=directory/'SHOT_001.png'
    Image.new('RGB',(16,16),'green').save(image)
    digest=film.sha(image)
    asset=dict(image=image.name,image_sha256=digest,characters=['CHAR_001','CHAR_002'],
               visual_quality=dict(result=dict(accepted=True),identity=dict(media_sha256=digest)))
    editorial=dict(mode='series',series_id='same-series',episode=1,episode_count=2)
    film.save_series_references(prior,editorial,dict(assets=[asset]))
    image.unlink()
    successor=prior.parent/('b'*32)
    target=successor/'film_project'
    target.mkdir(parents=True)
    editorial.update(episode=2,previous_reference_job=prior.name,
        previous_character_bible=[dict(id=actor) for actor in asset['characters']])
    references=film.series_references(successor,editorial)
    assert len(references)==1
    anchor=film.shot_identity_reference(target,dict(characters=asset['characters']),[],references)
    assert anchor.parent==target and film.sha(anchor)==digest
    assert film.series_references(successor,{**editorial,'series_id':'new-series'})==[]


def test_rejected_shout_preview_retries_with_a_different_renderable_aperture(tmp_path,monkeypatch):
    from PIL import ImageDraw

    image=tmp_path/'shot.png'
    base=Image.new('RGB',(576,1024),'#e6b395')
    ImageDraw.Draw(base).line([(239,585),(286,592),(342,583)],fill='#76382f',width=3)
    base.save(image)
    landmarks=dict(face=[240,160,760,770],mouth=[414,563,597,592])
    pose=film.facial.SHAPES.index('shout_open')
    shot=dict(speaker='CHAR_001',delivery='shout',face_poses=[0,pose,pose,0])
    candidates=[]

    def review(path,*args,**kwargs):
        candidates.append(film.sha(path))
        if len(candidates)==1:
            raise film.visual_quality.VisualQualityRejected(dict(defects=['The opening strains the lip corners.']))
        return dict(result=dict(accepted=True))

    monkeypatch.setattr(film.visual_quality,'review',review)
    checked=film.checked_face(tmp_path,image,shot,landmarks,42,'9:16',None)
    assert len(set(candidates))==2 and checked['aperture_scale']==film.facial.APERTURE_SCALES[1]
    with Image.open(tmp_path/checked['image']) as audited:
        assert audited.tobytes()==film.face_preview(image,shot,landmarks,'9:16',checked['aperture_scale']).tobytes()


@pytest.fixture
def film_plan():
    source = stories.plan('film-test', 'reel', 'berbagi buku dengan teman di sekolah', style='moral_anak')
    lines = [s['text'] for s in source['stages']]
    # Preserve the curated narrative. These fixtures test the film contract,
    # not model quality or artistic acceptance.
    words = sum(len(line.split()) for line in lines)
    assert 65 <= words <= 100
    states = ['Buku di tangan Raka','Teman melihat buku','Teman berdiri di dekat Raka',
              'Buku diterima teman','Teman menyimpan buku dan berterima kasih']
    raw = dict(title='Satu Buku untuk Teman',caption='Cerita berbagi buku agar seorang teman bisa ikut belajar.',
        production=dict(version=2,engine=film.ENGINE,topic=source['custom_topic'],
            motion_kind='camera_over_still_artwork',meaning='Berbagi membantu seorang teman belajar.',
            art_bible='Cinematic illustrated realism, warm window light and textured materials.',
            location_bible='Same school veranda with teal doors and terracotta tiles.',
            characters=[dict(id='CHAR_001',name='Raka',appearance='Boy aged twelve, green cardigan, short black hair.')],
            scenes=[dict(scene_id=f'SCENE_{i+1:03}',narration=line,initial_state=states[i],end_state=states[i+1],
                shots=[dict(visible_moment='Raka holds a closed green book near the school door.',
                            characters=['CHAR_001'],framing=framing,camera='push_in',weight=1)
                       for framing in (('close',) if i==0 else ('wide','medium'))]) for i,line in enumerate(lines)]))
    return film.assemble(source,raw)


def test_character_master_reference_covers_the_visible_cast(tmp_path):
    master=tmp_path/'bible.png'
    Image.linear_gradient('L').resize((512,512)).convert('RGB').save(master)
    shot=dict(characters=['CHAR_001'])
    assert film.shot_identity_reference(tmp_path,shot,[],[],None) is None
    reference=film.shot_identity_reference(tmp_path,shot,[],[],{'CHAR_001':master})
    assert reference==tmp_path/'cast-CHAR_001.identity-reference.png'
    with Image.open(reference) as image:
        assert image.size==(1024,1024)


def test_character_gender_is_validated_and_used_in_shot_prompt(film_plan):
    plan=deepcopy(film_plan)
    plan['production']['characters'][0]['gender']='female'
    film.validate(plan['production'],plan)
    prompt=film.shot_prompt(plan['production'],plan['production']['scenes'][0]['shots'][0],'9:16')
    assert 'Raka (female)' in prompt
    plan['production']['characters'][0]['gender']='woman'
    with pytest.raises(ValueError):film.validate(plan['production'],plan)


def test_short_story_author_keeps_legacy_prompts_and_uses_expression_for_new_plans(film_plan, monkeypatch):
    import llm

    contract = deepcopy(film_plan['production'])
    contract.update(motion_kind=film.MOTION_KIND, direction_version=film.direction.VERSION,
                    narrative={key:f'Kejadian konkret: {key}.' for key in film.storytelling.NARRATIVE_FIELDS})
    for scene in contract['scenes']:
        for shot in scene['shots']:
            shot['performance'] = film.direction.schema()
            shot['performance']['emotion'] = 'Raised brows and a hesitant smile'
            shot['performance']['action'] = 'Slides the book closer'
    first = contract['scenes'][0]['shots'][0]
    first['motion_2d'] = 'blink'
    calls = []

    def reply(_client, messages, **_kwargs):
        calls.append(messages[0]['content'])
        return json.dumps(dict(title=film_plan['title'],caption=film_plan['caption'],production=contract))

    monkeypatch.setattr(llm, 'chat_completion', reply)
    result = film.author(film_plan, (), dict(base_url='http://configured', model='director'))
    authored = result['production']
    assert authored['narration_direction_version'] == film.NARRATION_DIRECTION_VERSION
    assert len(calls) == 1 and 'Jangan jelaskan punchline' in calls[0]
    assert 'Raised brows and a hesitant smile' not in film.shot_prompt(contract, first, '9:16')
    prompt = film.shot_prompt(authored, authored['scenes'][0]['shots'][0], '9:16')
    assert all(text in prompt for text in ('Raised brows and a hesitant smile', 'Slides the book closer'))
    authored['scenes'][0]['shots'][0]['motion_2d'] = 'speak'
    with pytest.raises(ValueError, match='narator'):
        film.validate(authored, result)


def test_new_blink_uses_local_eyelid_art_and_a_distinct_qc_repair(tmp_path, monkeypatch):
    image = tmp_path/'SHOT_001.png'
    Image.new('RGB', (20, 30), 'white').save(image)
    closed = Image.new('RGB', (20, 30), 'tan')
    monkeypatch.setattr(film, 'closed_eyelid_cel', lambda *_: closed)
    repairs = []

    def repair(_prompt, target, seed, _aspect, **_kwargs):
        repairs.append(seed)
        closed.save(target)

    def check(path, prompt, seed, aspect, generator, **kwargs):
        assert kwargs['reference'] == image
        assert 'the pupil is no longer visible' in prompt
        generator(prompt, path, seed, aspect)
        assert Image.open(path).tobytes() == closed.tobytes()
        generator(prompt, path, seed+104729, aspect)
        return {'result': {'accepted': True}}

    monkeypatch.setattr(film, 'generate_motion_variant', repair)
    monkeypatch.setattr(film.visual_quality, 'checked_image', check)
    records = film.checked_motion_variants(tmp_path, image, dict(motion_2d='blink', motion_key='story'), 42, '9:16', None)
    assert [record['cel'] for record in records] == ['eyes_closed']
    assert repairs == [104771]


def test_new_contract_does_not_migrate_existing_vectors(film_plan):
    assert film_plan['render_engine'] == film.ENGINE
    assert 'motion_version' not in film_plan and 'creative_policy' not in film_plan
    assert production.validate(film_plan['production'],film_plan) == film_plan['production']
    legacy=stories.plan('old', 'reel', 'berbagi buku dengan teman di sekolah',style='moral_anak')
    stories.verify_plan(legacy)
    assert legacy['render_engine']=='motlab'
    assert production.capabilities()['default_story_engine']['character_animation'] is True
    assert film.capabilities()['motion_kind']==film.MOTION_KIND


@pytest.mark.parametrize('version',[1,2])
def test_director_refusal_stays_terminal_for_both_contract_versions(monkeypatch,version):
    source=stories.plan('refused', 'reel', 'berbagi buku dengan teman di sekolah',style='moral_anak')
    calls=[]
    def refuse(*args):
        calls.append(True)
        raise HTTPError('http://test.invalid',422,'refused',{},None)
    monkeypatch.setattr(film if version==2 else production,'author',refuse)
    monkeypatch.setattr(originals,'director_config',lambda:{'base_url':'http://test.invalid','model':'test'})
    with pytest.raises(originals.SourceRejected):originals.author(source,production_version=version)
    assert calls==[True]


@pytest.mark.parametrize('fault',['cast','narration','continuity','motion_claim','unsafe_weight','too_few_shots'])
def test_bad_film_contract_stops_before_any_generation(film_plan,fault):
    p=deepcopy(film_plan);c=p['production']
    if fault=='cast':c['scenes'][0]['shots'][0]['characters']=['invented']
    if fault=='narration':c['scenes'][0]['narration']='Cerita lain tanpa hubungan.'
    if fault=='continuity':c['scenes'][1]['initial_state']='Objek menghilang tanpa sebab.'
    if fault=='motion_claim':c['motion_kind']='full_character_animation'
    if fault=='unsafe_weight':c['scenes'][0]['shots'][0]['weight']=float('nan')
    if fault=='too_few_shots':
        for scene in c['scenes']:scene['shots']=scene['shots'][:1]
    with pytest.raises(ValueError):film.validate(c,p)


def test_spoken_audio_boundaries_define_every_frame(film_plan):
    bounds=[0,3.312,11.328,21.312,33.167]
    for i,stage in enumerate(film_plan['stages']):stage.update(start=bounds[i],end=bounds[i+1])
    shots=film.timeline(film_plan,bounds[-1])
    assert shots[0]['start_frame']==0 and shots[-1]['end_frame']==995
    assert all(a['end_frame']==b['start_frame'] for a,b in zip(shots,shots[1:]))
    assert sum(s['end_frame']-s['start_frame'] for s in shots)==995
    film_plan['stages'][2]['start']+=.5
    with pytest.raises(ValueError,match='Timeline'):film.timeline(film_plan,bounds[-1])


def test_closing_stage_rounding_is_not_a_broken_timeline(film_plan):
    bounds=[0,3.312,11.328,21.312,33.167]
    for i,stage in enumerate(film_plan['stages']):stage.update(start=bounds[i],end=bounds[i+1])
    # The planner rounds its last beat up to a whole second; the voice is shorter.
    film_plan['stages'][-1]['end']=33.5
    shots=film.timeline(film_plan,bounds[-1])
    assert shots[-1]['end_frame']==round(bounds[-1]*film.FPS)
    # A real disagreement between plan and audio still fails loudly.
    with pytest.raises(ValueError,match='Timeline'):film.timeline(film_plan,bounds[-1]-1.5)


def test_provider_unavailable_stops_before_tts_or_vector(film_plan,tmp_path,monkeypatch):
    def offline():raise ValueError('offline')
    monkeypatch.setattr(film,'require_provider',offline)
    monkeypatch.setattr(originals,'voice',lambda *a,**k:pytest.fail('No TTS before images are available'))
    monkeypatch.setattr(originals,'frame',lambda *a,**k:pytest.fail('No primitive fallback'))
    with pytest.raises(ValueError,match='offline'):originals.render(film_plan,tmp_path)
    assert not (tmp_path/'source-plan.json').exists()


def test_legacy_3d_plan_resumes_as_2d_instead_of_being_discarded(film_plan):
    p=deepcopy(film_plan);p['production'].update(motion_kind=film.LEGACY_3D_MOTION,motion_version=1)
    with pytest.raises(ValueError,match='3D sudah dihapus'):film.validate(p['production'],p)
    migrated=film.migrate_legacy_plan(p)
    assert migrated['production']['motion_kind']==film.STILL_MOTION_KIND
    assert migrated['migrated_from_3d'] is True and 'motion_version' not in migrated['production']
    film.validate(migrated['production'],migrated)
    assert p['production']['motion_kind']==film.LEGACY_3D_MOTION
    assert not film.legacy_motion(film_plan) and film.migrate_legacy_plan(film_plan)==film_plan


def test_review_samples_the_middle_of_every_shot():
    stamp=dict(motion_kind=film.MOTION_KIND,assets=[
        dict(start_frame=i*150,end_frame=(i+1)*150) for i in range(24)])
    stamps=film.review_timestamps(stamp,120)
    assert all((i*150+75)/30 in stamps for i in range(24))


def test_failed_image_inspection_stops_before_camera_encode(film_plan,tmp_path,monkeypatch):
    monkeypatch.setenv('FACEBOOK_2D_CHARACTER_MASTERS','0')
    shot={**film_plan['production']['scenes'][0]['shots'][0], 'shot_id':'SHOT_001','scene_id':'SCENE_001',
          'start_frame':0,'end_frame':30,'duration':1}
    monkeypatch.setattr(film,'timeline',lambda *a:[shot])
    def reject(*a,**k):raise ValueError('joint not clean')
    monkeypatch.setattr(film.visual_quality,'checked_image',reject)
    monkeypatch.setattr(film.subprocess,'run',lambda *a,**k:pytest.fail('bad image entered the encoder'))
    with pytest.raises(ValueError,match='joint not clean'):
        film.render_picture(film_plan,[],1,tmp_path,lambda *a:None)


def test_mouth_detection_converts_cropped_coordinates_back_to_shot(tmp_path,monkeypatch):
    shot=tmp_path/'speaker.png'
    Image.new('RGB',(576,1024),'#e9b780').save(shot)
    monkeypatch.setattr('gpu_lease.generation_gpu',lambda **kwargs:nullcontext())
    standardized={'visible':True,'confidence':.97,'box':[412,540,558,587]}
    monkeypatch.setattr(film.visual_quality,'call',lambda *args,**kwargs:
        {'message':{'content':json.dumps(standardized)}})
    assert film.locate_mouth(shot)==[412,340,558,370]


def test_image_response_cannot_redirect_or_become_a_blank_placeholder(tmp_path,monkeypatch):
    monkeypatch.setattr(film,'urlopen',lambda *a,**k:io.BytesIO(b'{"data":[{"url":"http://untrusted/asset"}]}'))
    with pytest.raises(ValueError,match='tidak diganti'):film.generate_image('prompt',tmp_path/'x.png',42,'9:16')
    assert not (tmp_path/'x.png').exists()
    monkeypatch.setenv('FACEBOOK_FILM_IMAGE_BASE_URL','https://paid.example/v1')
    with pytest.raises(ValueError,match='lokal'):film.endpoint()


def test_native_image_controls_preserve_authored_framing_and_seed(tmp_path,monkeypatch):
    image=Image.new('RGB',(512,512),'white');image.paste('teal',(0,0,256,512))
    stream=io.BytesIO();image.save(stream,format='PNG')
    calls=[]
    def response(request,**kwargs):
        calls.append((json.loads(request.data),dict(request.header_items())))
        return io.BytesIO(json.dumps({'data':[{'b64_json':base64.b64encode(stream.getvalue()).decode()}]}).encode())
    monkeypatch.setattr(film,'urlopen',response)
    film.generate_image('A wide view of the original school.',tmp_path/'wide.png',123,'16:9')
    body,headers=calls[0]
    native=json.loads(body['prompt'].split('<sd_cpp_extra_args>')[1].split('</sd_cpp_extra_args>')[0])
    assert native['seed']==123 and native['prompt']=='A wide view of the original school.'
    assert native['negative_prompt']==film.NEGATIVE and body['size']=='1024x576'
    assert headers['X-clipforge-upscaler']=='anime'


def test_recurring_character_is_conditioned_with_pixels_and_never_falls_back_to_text(tmp_path,monkeypatch):
    reference=tmp_path/'master.png';Image.new('RGB',(576,1024),'blue').save(reference)
    before=film.sha(reference); calls=[]
    def unsupported(request,**kwargs):
        calls.append(request)
        raise HTTPError(request.full_url,422,'unsupported edit',{},None)
    monkeypatch.setattr(film,'urlopen',unsupported)
    with pytest.raises(ValueError,match='tidak diganti'):
        film.generate_image('Same boy in a new school shot.',tmp_path/'next.png',42,'9:16',reference=reference)
    assert len(calls)==1 and calls[0].full_url.endswith('/images/edits')
    assert b'name="image[]"' in calls[0].data and b'\x89PNG' in calls[0].data
    assert film.sha(reference)==before and not (tmp_path/'next.png').exists()


def test_image_evidence_tampering_cannot_keep_upload_eligibility(tmp_path,monkeypatch):
    monkeypatch.setattr(film.visual_quality,'verify_image',lambda *a:None)
    directory=tmp_path/'film_project';directory.mkdir()
    (directory/'captions.ass').write_text('timed captions')
    (directory/'silent.mp4').write_bytes(b'hashed intermediate; final decode is checked separately')
    assets=[]
    for index in range(6):
        image=directory/f'{index}.png';video=directory/f'{index}.mp4'
        image.write_bytes(b'original raster');video.write_bytes(b'original camera encode')
        assets.append(dict(image=image.name,video=video.name,prompt='authored original scene',
                           image_sha256=film.sha(image),video_sha256=film.sha(video)))
    stamp=dict(version=2,engine=film.ENGINE,motion_kind=film.STILL_MOTION_KIND,source_sha256=film.PREVIOUS_STILL_SOURCE,assets=assets,
               caption_sha256=film.sha(directory/'captions.ass'),silent_sha256=film.sha(directory/'silent.mp4'))
    (directory/'manifest.json').write_text(json.dumps(stamp))
    film.verify_evidence(tmp_path,stamp)
    (directory/'0.png').write_bytes(b'replaced raster')
    with pytest.raises(ValueError,match='Aset bukti'):film.verify_evidence(tmp_path,stamp)


def test_motion_requires_a_visible_subject_and_reaches_qc_and_encode(film_plan, tmp_path, monkeypatch):
    monkeypatch.setenv('FACEBOOK_2D_CHARACTER_MASTERS','0')
    plan=film.directed_plan(film_plan)
    shot=plan['production']['scenes'][0]['shots'][0]
    shot['motion_2d']='blink'
    film.validate(plan['production'],plan)
    shot['characters']=[]
    with pytest.raises(ValueError,match='satu tokoh'):film.validate(plan['production'],plan)
    shot['characters']=['CHAR_001']
    timed=dict(shot,shot_id='SHOT_001',scene_id='SCENE_001',start_frame=0,end_frame=30,duration=1)
    monkeypatch.setattr(film,'timeline',lambda *_:[timed])
    seen=[]

    def checked_image(path, prompt, seed, aspect, generator, **kwargs):
        if kwargs.get('reference'):
            seen.append(('qc', kwargs['reference'].name, seed))
            generator(prompt,path,seed,aspect)
        else:
            Image.new('RGB',(108,192),'white').save(path)
        return {'fixture':'visual gate called'}

    def generate(prompt, target, seed, aspect, *, reference, change):
        seen.append(('generate', reference.name, seed))
        edited=Image.open(reference).convert('RGB')
        edited.paste('teal',(21,38,60,64))
        edited.save(target)

    monkeypatch.setattr(film.visual_quality,'checked_image',checked_image)
    monkeypatch.setattr(film,'generate_motion_variant',generate)
    _,stamp=film.render_picture(plan,[],1,tmp_path,lambda *a:None)
    asset=stamp['assets'][0]
    assert stamp['motion_kind']==film.MOTION_KIND and asset['variants'][0]['cel']=='eyes_closed'
    assert seen==[('qc','SHOT_001.png',asset['seed']),('generate','SHOT_001.png',asset['seed'])]
    assert {0,13/30,12/30} <= film.review_timestamps(stamp,1)
    decoded=subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
        '-show_entries','stream=nb_read_frames','-of','csv=p=0',str(tmp_path/'film_project'/asset['video'])],text=True)
    assert decoded.strip()=='30'
    monkeypatch.setattr(film.visual_quality,'verify_image',lambda *args:None)
    (tmp_path/'film_project'/asset['variants'][0]['image']).write_bytes(b'unapproved replacement')
    with pytest.raises(ValueError,match='Aset bukti varian 2D berubah'):
        film.verify_evidence(tmp_path,stamp)


def test_captions_are_stable_and_cannot_inject_ass_commands(tmp_path):
    path=tmp_path/'caption.ass'
    film.write_captions([(0,2,r'{\pos(0,0)}Cerita tenang.')],path,1920,1080)
    text=path.read_text()
    assert r'\pos' not in text and '{' not in text
    assert 'PlayResX: 1920' in text and 'Dialogue: 0,0:00:00.00,0:00:02.00' in text
    assert r'\fad' not in text and r'\k' not in text


def test_cinematic_captions_reserve_platform_controls_and_reject_overlap(tmp_path):
    path=tmp_path/'captions.ass'
    film.write_captions([(0,2,'Seragam itu terlalu besar untuk Raka.')],path,1080,1920)
    value=path.read_text()
    assert 'Alignment, MarginL, MarginR, MarginV' in value
    assert ',2,86,164,365,1' in value
    with pytest.raises(ValueError):
        film.write_captions([(0,2,'Pertama.'),(1,3,'Bertabrakan.')],path,1080,1920)


def test_regenerated_artwork_invalidates_camera_video_cache(film_plan,tmp_path,monkeypatch):
    monkeypatch.setenv('FACEBOOK_2D_CHARACTER_MASTERS','0')
    plan=film.directed_plan(film_plan)
    first=deepcopy(plan['production']['scenes'][0]['shots'][0])
    first.update(shot_id='SHOT_001',scene_id='SCENE_001',start_frame=0,end_frame=30,duration=1)
    monkeypatch.setattr(film,'timeline',lambda *a:[first])
    # The camera encode is verified separately; keep this test on cache keys.
    monkeypatch.setattr(film,'camera_filter',lambda *a:'scale=192:108')
    current=['green']
    def checked_image(path,*args,**kwargs):
        Image.new('RGB',(108,192),current[0]).save(path)
        return {'fixture':'image gate tested separately'}
    monkeypatch.setattr(film.visual_quality,'checked_image',checked_image)
    _,original=film.render_picture(plan,[],1,tmp_path,lambda *a:None)
    current[0]='blue'
    _,updated=film.render_picture(plan,[],1,tmp_path,lambda *a:None)
    assert not updated['assets'][0]['video_reused']
    assert original['assets'][0]['video_sha256']!=updated['assets'][0]['video_sha256']
    _,cached=film.render_picture(plan,[],1,tmp_path,lambda *a:None)
    assert cached['assets'][0]['video_reused']


@pytest.mark.parametrize('reframe',[None,[.1,.1,.8,.8]])
def test_actual_camera_output_decodes_with_finite_smooth_travel(tmp_path,reframe):
    import cv2
    import numpy as np
    image=Image.new('RGB',(384,216),'#cebe94')
    for x in range(0,384,24):image.paste('#39685d',(x,0,x+10,216))
    source=tmp_path/'frame.png';image.save(source)
    output=tmp_path/'shot.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(source),'-vf',film.camera_filter('pan_right',60,192,108,reframe),
                    '-frames:v','60','-c:v','libx264','-pix_fmt','yuv420p',str(output)],check=True,capture_output=True)
    cap=cv2.VideoCapture(str(output));frames=[]
    while True:
        ok,frame=cap.read()
        if not ok:break
        frames.append(frame)
    cap.release()
    assert len(frames)==60 and frames[0].shape==(108,192,3)
    assert np.mean(np.abs(frames[0].astype(float)-frames[-1]))>1
    differences=[np.mean(np.abs(a.astype(float)-b)) for a,b in zip(frames,frames[1:])]
    # Even this high-contrast stripe fixture must avoid large camera jumps.
    assert max(differences)<12 and min(float(frame.mean()) for frame in frames)>30


def test_reframe_cannot_reference_a_future_shot_or_arbitrary_file(film_plan):
    shot=film_plan['production']['scenes'][-1]['shots'][-1]
    shot.update(reuse_shot='SHOT_006',reframe=[.5,.25,.5,.5])
    film.validate(film_plan['production'],film_plan)
    for bad in ('SHOT_007','../../private.png'):
        shot['reuse_shot']=bad
        with pytest.raises(ValueError,match='sebelumnya'):film.validate(film_plan['production'],film_plan)
    shot['reuse_shot']='SHOT_006';shot['reframe']=[.8,.2,.5,.5]
    with pytest.raises(ValueError,match='rasio'):film.validate(film_plan['production'],film_plan)


def test_actual_reframe_keeps_the_selected_subject_instead_of_the_other_half(tmp_path):
    import cv2
    import numpy as np
    source=tmp_path/'two-subjects.png'
    image=Image.new('RGB',(384,216),'white');image.paste('#008080',(192,0,384,216));image.save(source)
    output=tmp_path/'reframed.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-filter_threads','2','-i',str(source),
        '-vf',film.camera_filter('push_in',30,192,108,[.5,.25,.5,.5]),'-frames:v','30',
        '-c:v','libx264','-pix_fmt','yuv420p',str(output)],check=True,capture_output=True)
    cap=cv2.VideoCapture(str(output));ok,frame=cap.read();cap.release()
    assert ok and np.mean(frame[:,:,2])<10 and np.mean(frame[:,:,1])>110


def test_bounded_visual_repair_rejects_narration_changes(film_plan,monkeypatch):
    original=film_plan['production']['scenes'][1]
    changed=deepcopy(original);changed['shots'][0]['framing']='close'
    monkeypatch.setattr('llm.chat_completion',lambda *a,**k:json.dumps(dict(scenes=[changed])))
    result=production.repair(film_plan,['SCENE_002'],['Improve framing'],dict(base_url='http://local',model='test'))
    assert result['repair_attempted'] and result['stages']==film_plan['stages']
    assert result['production']['characters']==film_plan['production']['characters']
    changed['narration']='Naskah yang telah diganti.'
    with pytest.raises(ValueError,match='naskah'):production.repair(film_plan,['SCENE_002'],[],dict(base_url='http://local',model='test'))
    with pytest.raises(ValueError,match='satu perbaikan'):production.repair(result,['SCENE_002'],[],{})
