from hashlib import sha256
from io import BytesIO
from math import dist, hypot
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
import pytest

from cinematic import v6_cinematic, v6_preview
from cinematic.v6_rig import CharacterRig, Kit, prepare_cast
from cinematic.v6_schema import Settings
from cinematic.v6_world import compile_story, sample
from inspiration_api import create_router

DEMO = Path(__file__).resolve().parents[2] / 'productions' / 'v6-demos'


def load_kit(name):
    return Kit.model_validate_json((DEMO / 'character-kits' / f'{name}.json').read_text())


@pytest.mark.parametrize('name, view, animated', [
    ('jati', 'tiga_perempat', 'arm'),
    ('suri', 'samping', 'tail'),
])
def test_authorable_kits_render_and_validate_parent_seams(name, view, animated):
    kit = load_kit(name)
    rig = CharacterRig(kit)
    rig.validate_overlaps()
    rest = rig.world({})
    pose = rig.world({animated: 24})
    a = Image.new('RGBA', (340, 290))
    b = a.copy()
    rig.draw(a, view, rest, (145, 241), 1.3)
    rig.draw(b, view, pose, (145, 241), 1.3)
    assert a.getbbox() and b.getbbox() and a.tobytes() != b.tobytes()
    for joint in kit.joints:
        if joint.parent:
            assert dist((pose[joint.parent].x, pose[joint.parent].y),
                        (pose[joint.id].x, pose[joint.id].y)) == pytest.approx(hypot(*joint.offset))
    assert a.getpixel((0, 0))[3] == 0


def test_ik_tracks_reachable_target_and_stops_at_fixed_extension():
    rig = CharacterRig(load_kit('jati'))
    point = (47, -110)
    pose = rig.world({}, {'reach_socket': point})
    tip = pose['wrist']
    assert (tip.x, tip.y) == pytest.approx(point)
    far = rig.world({}, {'reach_socket': (140, -200)})
    assert dist((far['arm'].x, far['arm'].y), (far['wrist'].x, far['wrist'].y)) == pytest.approx(
        hypot(6, 24) + hypot(2, 22))


def test_rig_rejects_cycles_and_detects_separated_joint_art():
    kit = load_kit('jati')
    raw = kit.model_dump(mode='json')
    raw['joints'][1]['parent'] = 'chest'
    with pytest.raises(ValidationError, match='cycle'):
        Kit.model_validate(raw)
    raw = kit.model_dump(mode='json')
    upper = next(layer for layer in raw['views']['profil']['layers'] if layer['id'] == 'sleeve')
    upper['shapes'] = [{'path': [[30,30],[42,30],[42,42],[30,42]],'fill':'#fca437'}]
    with pytest.raises(ValueError, match='pivot'):
        CharacterRig(Kit.model_validate(raw)).validate_overlaps()


def test_alpha_mask_uses_same_pivot_and_does_not_paint_outside():
    kit = dict(anatomy='u ji', units=50, default_view='front', joints=[
        {'id':'root'}, {'id':'face','parent':'root','offset':[10,-15]},
    ], views={'front':{'layers':[
        {'id':'torso','joint':'root','shapes':[{'path':[[-5,-3],[5,-3],[5,4],[-5,4]],'fill':'#ff0000'}]},
        {'id':'face','joint':'face','z':1,
         'shapes':[{'path':[[-9,-8],[8,-8],[8,8],[-9,8]],'fill':'#00ff00'}],
         'mask':[{'path':[[-4,-4],[4,-4],[4,4],[-4,4]],'fill':'#ffffff'}]},
    ]}})
    rig = CharacterRig(Kit.model_validate(kit))
    picture = Image.new('RGBA',(80,80))
    rig.draw(picture, 'front', rig.world({}), (30,45), 1)
    assert picture.getpixel((40,30)) == (0,255,0,255)
    assert picture.getpixel((46,30))[3] == 0
    assert picture.getpixel((30,45)) == (255,0,0,255)


def test_missing_motion_stays_visible_as_issue_instead_of_fake_animation():
    settings = Settings.model_validate_json((DEMO / 'jejak-di-beranda.json').read_text())
    world = compile_story(settings.story, settings)
    kits = {name: load_kit(name) for name in ('jati','suri')}
    rigs, cues, missing = prepare_cast(settings.story, world, kits)
    assert not missing
    shot = world['shots'][1]
    scene = world['scenes'][0]
    state, pos = sample(scene, 123)
    profile = v6_cinematic.draw(shot, scene, state, pos, (380,180), rigs, cues, 123, 24)
    alternate = v6_cinematic.draw(dict(shot, id='suri_bereaksi'), scene, state, pos, (380,180), rigs, cues, 123, 24)
    assert profile.tobytes() != alternate.tobytes()
    raw = kits['jati'].model_dump(mode='json')
    raw['motions'].pop('reach')
    kits['jati'] = Kit.model_validate(raw)
    findings = prepare_cast(settings.story, world, kits)[2]
    assert len(findings) == 1 and findings[0]['kind'] == 'reach'


def test_camera_uses_authored_push_in_and_reveals_light_on_scene_clock():
    settings = Settings.model_validate_json((DEMO / 'jejak-di-beranda.json').read_bytes())
    plan = compile_story(settings.story, settings)
    rigs, cues, _ = prepare_cast(settings.story, plan, {key: load_kit(key) for key in ('jati', 'suri')})
    shot, scene = plan['shots'][1], plan['scenes'][0]
    size = (640, 360)
    first, last = (v6_preview.image_frames(shot)[key] for key in ('first', 'last'))
    for frame, expected in [(first, 1.36), (last, 1.47)]:
        snapshot, positions = sample(scene, frame)
        center, zoom = v6_cinematic.camera_at(shot, scene, snapshot, positions, rigs, size, frame)
        assert zoom == pytest.approx(expected) and all(0 < coordinate < 1 for coordinate in center)
        original = v6_cinematic.draw(shot, scene, snapshot, positions, size, rigs, cues, frame, settings.fps)
        without_lights = v6_cinematic.draw(shot, dict(scene, motes=None), snapshot, positions, size,
                                           rigs, cues, frame, settings.fps)
        assert (original.tobytes() != without_lights.tobytes()) is (frame == last)


def test_workflow_uploads_anatomical_kits_and_renders_guarded_preview(monkeypatch, tmp_path):
    monkeypatch.setenv('INSPIRATION_ENABLED','true')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    settings = Settings.model_validate_json((DEMO / 'jejak-di-beranda.json').read_text())
    with TestClient(app) as client:
        prefix = '/api/inspiration'
        response = client.post(prefix+'/projects', json={'animation_v6': settings.model_dump(mode='json')})
        assert response.status_code == 201
        project = f'{prefix}/projects/{response.json()["id"]}'
        v6 = project+'/animation-v6'
        assert client.put(v6+'/rig-preview?enabled=true').status_code == 422
        assert client.put(v6+'/rigs/jati', json=load_kit('suri').model_dump(mode='json')).status_code == 422
        for actor in ('jati','suri'):
            payload=load_kit(actor).model_dump(mode='json')
            assert client.put(v6+'/rigs/'+actor, json=payload).status_code == 200
            assert client.get(v6+'/rigs/'+actor).json() == payload
        assert all(row['has_kit'] for row in client.get(v6+'/rigs').json()['actors'])
        assert client.post(project+'/run', json={'plan_only': True}).status_code == 202
        planned = client.get(project).json()
        assert planned['status'] == 'draft' and planned['stages']['blocking']['status'] == 'completed'
        assert client.get(v6+'/animatic').status_code == 404
        assert client.put(v6+'/rig-preview?enabled=true').status_code == 200
        image_url = v6+'/image-view/2/middle'
        before_plate = client.get(image_url).content
        float_layer = DEMO / 'art' / 'beranda-background.png'
        assert client.put(v6+'/scene-art/beranda/background',
                          files={'image': (float_layer.name, float_layer.read_bytes(), 'image/png')}).status_code == 200
        board = client.get(v6+'/image-view').json()
        assert board['scenes'][0]['plates'] == ['background']
        assert [row['framing'] for row in board['shots']] == ['wide', 'medium', 'reaction']
        still = client.get(image_url)
        assert still.headers['content-type'] == 'image/png' and still.content != before_plate
        with Image.open(BytesIO(still.content)) as frame:
            expected_pixels = sha256(frame.tobytes()).hexdigest()
        assert client.post(project+'/run',json={}).status_code == 202
        summary = client.get(project).json()
        assert summary['status'] == 'completed', summary['stages']
        render = client.get(project+'/stages/render').json()['checkpoint']
        assert render['shots'][1]['images']['middle']['rgb_sha256'] == expected_pixels
        qc=client.get(project+'/stages/qc').json()['checkpoint']
        assert qc['kind'] == 'rig_animatic' and qc['video']['decoded_frames'] == 168
        assert client.get(v6+'/animatic').status_code == 200
        assert client.get(project+'/video').status_code == 404
        assert client.put(v6+'/rig-preview?enabled=false').status_code == 200
        assert client.get(v6+'/animatic').status_code == 404
