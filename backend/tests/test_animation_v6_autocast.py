import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from cinematic.v6_locomotion import inspect_contacts
from cinematic.v6_rig import Kit, prepare_cast
from cinematic.v6_schema import Settings
from cinematic.v6_world import compile_story
from inspiration_api import create_router


CASES = (
    ('Halte Terakhir', 'Komedi', 'halte sore', 'senja', [('maya', 'manusia dewasa', '#537dae')]),
    ('Penjaga Mercusuar', 'Fantasi', 'dasar mercusuar', 'malam', [('rubi', 'rubah', '#c27142')]),
    ('Stasiun Bulan', 'Fiksi ilmiah', 'pelataran stasiun', 'pagi',
     [('dedek', 'human', '#a25490'), ('kilat', 'fox', '#c53a46')]),
)
BEATS = {
    'Komedi': ('Maya masuk ke halte dengan langkah yakin, lalu ekspresinya berubah saat sadar ia salah halte.',
               'Simpan ekspresi malu untuk setengah detik terakhir.', 'malu'),
    'Fantasi': ('Rubi menyusuri kaki mercusuar dan berhenti ketika cahaya pertama mengenai wajahnya.',
                'Pindah ke mata Rubi setelah ia berhenti.', 'penasaran'),
    'Fiksi ilmiah': ('Dedek dan Kilat mendekati pelataran stasiun bulan, lalu sama-sama terpaku.',
                     'Perlihatkan reaksi ketika langkah kedua pemeran berhenti.', 'terkejut'),
}
APPEARANCE = {'maya':'Rambut panjang, jaket biru.', 'dedek':'Rambut pendek dan kacamata persegi.',
              'rubi':'Bulu tembaga dan telinga tegak.', 'kilat':'Bulu merah dan syal hijau.'}


def screenplay(case):
    title, genre, location, lighting, cast = case
    script, reaction, emotion = BEATS[genre]
    people = [dict(id=actor, name=actor.title(), anatomy=anatomy, color=color, appearance=APPEARANCE.get(actor,'Siluet jelas.'),
                   goal='Tiba sebelum pintu menutup.', personality='Peka pada gerakan.')
              for actor, anatomy, color in cast]
    placements, actions = [], []
    for index, (actor, *_) in enumerate(cast):
        origin = .19 + index*.29
        placements.append(dict(actor=actor, position=[origin,.63]))
        actions.append(dict(id=f'jalan_{actor}', actor=actor, kind='walk', start=.12, end=1.35,
                            position=[origin+.16,.63], emotion=emotion))
    if genre == 'Komedi' and cast[0][1] == 'manusia dewasa':
        actor = cast[0][0]
        actions.extend([dict(id='berhenti',actor=actor,kind='stop',start=1.35,end=1.50),
                        dict(id='senyum',actor=actor,kind='smile',start=1.50,end=1.92)])
    scene = dict(id='masuk', title=title, location=location, time_of_day=lighting, seconds=2,
                 purpose=reaction, actors=[actor[0] for actor in cast],
                 placements=placements, actions=actions,
                 shots=[dict(id='tiba', framing='wide', weight=2.2, purpose='Perlihatkan masuk dan berhenti.'),
                        dict(id='jeda',framing='reaction',subject=cast[0][0],purpose=reaction)])
    return dict(script=f'{title}. {script}', planner='authored',
                max_seconds=3, story=dict(title=title, genre=genre, theme='Perjalanan singkat.',
                                          arc='Tiba dan berhenti.', characters=people, scenes=[scene]))


@pytest.mark.parametrize('case', CASES)
def test_changed_cast_and_story_render_without_kit_upload_or_motion_prompt(case, tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED','true')
    app = FastAPI()
    app.include_router(create_router(tmp_path,start_cron=False))
    with TestClient(app) as api:
        base = '/api/inspiration/projects'
        data = api.post(base+'?plan_only=true', json={'auto_cast':True,'animation_v6':screenplay(case)}).raise_for_status().json()
        project = f"{base}/{data['id']}"
        v6 = project+'/animation-v6'
        cast = api.get(v6+'/rigs').raise_for_status().json()
        assert cast['enabled'] and all(row['source']=='template' for row in cast['actors'])
        if case[1] == 'Fiksi ilmiah':
            kit = api.get(v6+'/rigs/dedek').raise_for_status().json()
            assert all('glasses' in {layer['id'] for layer in view['layers']} for view in kit['views'].values())
        still = api.get(v6+'/image-view/1/middle').raise_for_status()
        assert still.headers['content-type']=='image/png'
        api.post(project+'/run',json={}).raise_for_status()
        ready = api.get(project).raise_for_status().json()
        assert ready['status']=='completed',ready['stages']
        qc = api.get(project+'/stages/qc').raise_for_status().json()['checkpoint']
        assert qc['kind']=='rig_animatic' and qc['video']['decoded_frames']==48
        assert qc['ground_contacts']['samples']>0 and qc['ground_contacts']['max_error_px']<1.5
        expected = {'Komedi':'transit','Fantasi':'coast','Fiksi ilmiah':'orbital'}
        assert qc['backgrounds']==[{'scene':'masuk','source':expected[case[1]]}]


def test_unknown_anatomy_is_not_replaced_with_wrong_character(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED','true')
    app = FastAPI()
    app.include_router(create_router(tmp_path,start_cron=False))
    case = ('Laba-laba Hujan','Fantasi','dasar gua','malam',[('nira','laba-laba berkaki delapan','#be832b')])
    with TestClient(app) as api:
        base = '/api/inspiration/projects'
        data = api.post(base+'?run_now=true', json={'auto_cast':True,'animation_v6':screenplay(case)}).raise_for_status().json()
        project = f"{base}/{data['id']}"
        v6 = project+'/animation-v6'
        row = api.get(project).raise_for_status().json()
        assert row['status']=='failed' and 'nira' in row['stages']['render']['error']
        assert api.get(v6+'/animatic').status_code==404


def test_legacy_rotation_clip_without_foot_binding_gets_visible_quality_issue():
    options = Settings.model_validate(screenplay(CASES[0]))
    plan = compile_story(options.story,options)
    file = Path(__file__).resolve().parents[1]/'cinematic'/'assets'/'v6-cast'/'jati.json'
    raw = json.loads(file.read_text())
    raw['gaits'], raw['grounding'] = {}, None
    actors, cues, _ = prepare_cast(options.story,plan,{'maya':Kit.model_validate(raw)})
    issues, measured = inspect_contacts(plan,actors,cues,(640,360),lambda:None)
    assert issues[0]['reason']=='ground_contact_not_configured' and measured['samples']==0


def test_stop_cannot_teleport_after_a_walk():
    payload = screenplay(CASES[0])
    payload['story']['scenes'][0]['actions'][1]['position'] = [.9,.7]
    options = Settings.model_validate(payload)
    with pytest.raises(ValueError,match='Titik berhenti berbeda'):
        compile_story(options.story,options)
