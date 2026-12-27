"""Foundation regressions: validated planning, continuity, render and resume."""
from contextlib import nullcontext
from multiprocessing import get_context
import os
from pathlib import Path
import shutil

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from cinematic import local_studio, v6_local, v6_preview
from cinematic.v6_schema import Settings, Story
from cinematic.v6_world import compile_story, sample
from inspiration_api import create_router
from inspiration_studio import ProjectStore

DEMOS = Path(__file__).resolve().parents[2] / 'productions' / 'v6-demos'


def demo(title):
    return Settings.model_validate_json((DEMOS / f'{title}.json').read_text())


@pytest.mark.parametrize('name, frames', [
    ('kursi-kosong', 216), ('lentera-ujung-jembatan', 264), ('pasang-pertama', 192),
])
def test_authored_story_compiles_contiguous_shots_with_no_unknown_actions(name, frames):
    options = demo(name)
    plan = compile_story(options.story, options)
    assert plan['frames'] == frames
    assert not plan['unsupported']
    assert plan['shots'][0]['start'] == 0
    assert [shot['start'] for shot in plan['shots'][1:]] + [frames] == [
        shot['start']+shot['frames'] for shot in plan['shots']
    ]


def test_clock_continuity_keeps_lantern_in_hand_across_cut_and_location():
    options = demo('lentera-ujung-jembatan')
    plan = compile_story(options.story, options)
    scene, arriving = plan['scenes']
    cut = plan['shots'][1]['offset']
    assert sample(scene, cut-1)[0]['props']['lentera']['holder'] == 'banu'
    assert sample(scene, cut)[0]['props']['lentera']['holder'] == 'banu'
    assert sample(arriving, 0)[0]['props']['lentera']['holder'] == 'sari'
    assert plan['final']['props']['lentera'] == dict(
        holder=None, hand=None, position=(.76, .72), location='Ambang jembatan',
    )
    _, positions = sample(scene, 80)
    assert .16 < positions['banu'][0] < .65


def test_exact_target_rescales_scene_clock_cuts_and_dialogue():
    options = demo('kursi-kosong').model_copy(update={'target_seconds': 6})
    plan = compile_story(options.story, options)
    assert plan['frames'] == 144 and sum(shot['frames'] for shot in plan['shots']) == 144
    assert plan['scenes'][0]['dialogue'][0]['end'] == 64
    assert sample(plan['scenes'][0], 13)[0]['actors']['laras']['pose'] == 'seated'

def test_world_rejects_an_invalid_release_and_same_body_overlap():
    options = demo('lentera-ujung-jembatan')
    payload = options.story.model_dump(mode='json')
    payload['scenes'][0]['actions'] = [a for a in payload['scenes'][0]['actions'] if a['kind'] != 'pick_up']
    with pytest.raises(ValueError, match='Objek belum dipegang'):
        compile_story(Story.model_validate(payload), options)
    payload = options.story.model_dump(mode='json')
    action = next(a for a in payload['scenes'][0]['actions'] if a['kind'] == 'walk')
    payload['scenes'][0]['actions'].append(dict(action, id='walk_twice'))
    with pytest.raises(ValueError, match='kanal body bertumpuk'):
        compile_story(Story.model_validate(payload), options)


def test_schema_rejects_unknown_cast_and_nonfinite_coordinates():
    options = demo('pasang-pertama')
    payload = options.story.model_dump(mode='json')
    payload['scenes'][0]['shots'][0]['subject'] = 'not_here'
    with pytest.raises(ValidationError, match='subjek kamera'):
        Story.model_validate(payload)
    payload = options.story.model_dump(mode='json')
    payload['scenes'][0]['placements'][0]['position'] = [float('inf'), 0]
    with pytest.raises(ValidationError):
        Story.model_validate(payload)


def test_environment_persists_into_silent_empty_scenes_on_long_timeline():
    base = dict(location='Taman', purpose='Tunjukkan perubahan suasana.', seconds=80,
                shots=[dict(id='wide', framing='wide', purpose='Kenalkan ruang.')])
    story = Story(title='Taman', genre='Observasi', theme='Suasana', arc='Peralihan cahaya.',
                  scenes=[dict(base, id='a', title='Malam', time_of_day='malam', atmosphere='hujan'),
                          dict(base, id='b', title='Hening'),
                          dict(base, id='c', title='Pagi', time_of_day='pagi', atmosphere='tenang')])
    options = Settings(script='Perubahan cuaca di sebuah taman.', planner='authored', max_seconds=240, story=story)
    plan = compile_story(story, options)
    assert plan['frames'] == 5760
    assert plan['scenes'][1]['time_of_day'] == 'malam' and plan['scenes'][1]['atmosphere'] == 'hujan'
    assert plan['final']['environment'] == dict(location='Taman', time_of_day='pagi', atmosphere='tenang')


def test_pillow_blocking_preview_moves_character_and_keeps_color():
    options = demo('pasang-pertama')
    plan = compile_story(options.story, options)
    scene = plan['scenes'][0]
    shot = plan['shots'][1]
    cast = {character.id: character for character in options.story.characters}
    start = v6_preview.draw_frame(shot, scene, cast, {}, (640, 360), 0, 70)
    end = v6_preview.draw_frame(shot, scene, cast, {}, (640, 360), 0, 170)
    # Sample the center of the subject marker in the plan's local stage grid.
    before = (round(53+534*.16), round(114+122*.75))
    after = (round(53+534*.61), round(114+122*.46))
    assert start.getpixel(before) == end.getpixel(after) == (223, 175, 131)
    assert end.getpixel(before) != start.getpixel(before)


def test_device_uses_actual_free_vram_and_cpu_fallback(monkeypatch, tmp_path):
    default = {'gpus': [{'free_mib': 900, 'total_mib': 4096}], 'ram_available_mib': 5000}
    assert v6_local.choose_device(2048*v6_local.MIB, default, 4096) == 'cpu'
    assert v6_local.choose_device(2048*v6_local.MIB,
                                  {**default, 'gpus': [{'free_mib': 3900}]}, 4096) == 'gpu'
    assert v6_local.choose_device(3100*v6_local.MIB,
                                  {**default, 'gpus': [{'free_mib': 3700}]}, 8192) == 'hybrid'
    with pytest.raises(ValueError, match='RAM bebas'):
        v6_local.choose_device(2048*v6_local.MIB, {**default, 'gpus': [], 'ram_available_mib': 900}, 4096)
    monkeypatch.setenv('CUDA_VISIBLE_DEVICES', '-1')
    assert v6_local.hardware(tmp_path)['gpus'] == []


def test_ollama_schema_repair_and_vram_retry(monkeypatch, tmp_path):
    options = demo('kursi-kosong').model_copy(update={'planner': 'ollama', 'story': None})
    expected = demo('kursi-kosong').story
    monkeypatch.setattr(v6_local, 'generation_gpu', lambda **_: nullcontext())
    monkeypatch.setattr(v6_local, 'select_model', lambda _: {'name': 'local-model', 'size': 1024, 'license': 'Apache-2.0'})
    monkeypatch.setattr(v6_local, 'hardware', lambda _: {'ram_available_mib': 5000, 'gpus': [{'free_mib': 4096}]})
    calls = []

    def chat(base, path, payload, **_):
        calls.append(payload)
        assert path == '/api/chat' and payload['keep_alive'] == 0 and payload['format']['type'] == 'object'
        assert {'characters', 'props'} <= set(payload['format']['required'])
        assert {'actors', 'dialogue', 'actions'} <= set(payload['format']['$defs']['Scene']['required'])
        if len(calls) == 1:
            raise OSError('CUDA out of memory')
        if len(calls) == 2:
            return {'message': {'content': '{}'}}
        return {'message': {'content': expected.model_dump_json()}}

    monkeypatch.setattr(v6_local, 'local_json', chat)
    actual, evidence = v6_local.plan_story(options, tmp_path, lambda: None)
    assert actual == expected and evidence['cpu_recovery'] and evidence['attempts'] == 2
    assert evidence['device_policy'] == 'cpu'
    assert 'num_gpu' not in calls[0]['options']
    assert calls[-1]['options']['num_gpu'] == 0
    assert 'Perbaiki respons sebelumnya' in calls[-1]['messages'][-1]['content']


def test_automatic_single_scene_padding_preserves_dialogue_clock(monkeypatch, tmp_path):
    source = demo('kursi-kosong')
    options = source.model_copy(update={'planner': 'ollama', 'story': None, 'max_seconds': 12, 'target_seconds': 12})
    monkeypatch.setattr(v6_local, 'generation_gpu', lambda **_: nullcontext())
    monkeypatch.setattr(v6_local, 'select_model', lambda _: {'name': 'local-model', 'size': 1024, 'license': 'Apache-2.0'})
    monkeypatch.setattr(v6_local, 'hardware', lambda _: {'ram_available_mib': 5000, 'gpus': []})
    monkeypatch.setattr(v6_local, '_chat', lambda *_: {'message': {'content': source.story.model_dump_json()}})

    story, evidence = v6_local.plan_story(options, tmp_path, lambda: None)
    plan = compile_story(story, options)
    assert plan['frames'] == 12 * options.fps
    assert plan['scenes'][0]['dialogue'] == compile_story(source.story, source)['scenes'][0]['dialogue']
    assert evidence['repairs'] == ['single_scene_target_padding']


def test_unavailable_model_only_uses_authored_fallback(monkeypatch, tmp_path):
    def disconnected(_):
        raise OSError('Ollama tidak berjalan')

    monkeypatch.setattr(v6_local, 'generation_gpu', lambda **_: nullcontext())
    monkeypatch.setattr(v6_local, 'select_model', disconnected)
    options = demo('kursi-kosong').model_copy(update={'planner': 'ollama'})
    expected, evidence = v6_local.plan_story(options, tmp_path, lambda: None)
    assert evidence['provider'] == 'authored' and expected == options.story
    with pytest.raises(ValueError, match='Ollama tidak berjalan'):
        v6_local.plan_story(options.model_copy(update={'story': None}), tmp_path, lambda: None)


def test_local_repair_resolves_exact_aliases_without_guessing_action_targets():
    import json
    original = demo('kursi-kosong').story
    payload = original.model_dump(mode='json')
    scene = payload['scenes'][0]
    scene['actors'] = ['Laras', 'Ibu']
    scene['actions'][2]['target'] = 'Kursi Kakek'
    scene['shots'][0]['subject'] = 'pair'
    story, repairs = v6_local._parse_story(json.dumps(payload))
    assert story == original
    assert repairs.count('reference_alias') == 3 and 'optional_wide_subject' in repairs
    scene['actors'] = ['Laras']
    assert v6_local._parse_story(json.dumps(payload))[0] == original
    scene['actions'][2]['target'] = 'unknown_prop'
    with pytest.raises(ValidationError, match='target di luar adegan'):
        v6_local._parse_story(json.dumps(payload))


def test_auto_repairs_one_frame_timing_only_not_invalid_dialogue():
    import json
    payload = demo('kursi-kosong').story.model_dump(mode='json')
    scene = payload['scenes'][0]
    scene['actions'][0]['end'] = scene['actions'][0]['start']
    scene['dialogue'][-1]['end'] = 9.01
    story, repairs = v6_local._parse_story(json.dumps(payload))
    assert repairs == ['frame_rounding', 'single_frame_action']
    assert story.scenes[0].actions[0].end == pytest.approx(1/24)
    assert story.scenes[0].dialogue[-1].end == 9
    scene['dialogue'][-1]['end'] = 22
    with pytest.raises(ValidationError, match='interval'):
        v6_local._parse_story(json.dumps(payload), max_seconds=10)
    scene['dialogue'][-1]['end'] = 9.6
    story, repairs = v6_local._parse_story(json.dumps(payload), max_seconds=10)
    assert story.scenes[0].seconds == 9.6 and 'scene_covers_timed_cues' in repairs


def _short_options(*, unsupported=False):
    scene = dict(id='adegan', title='Rancangan laut', location='Pesisir', purpose='Kenalkan perubahan arah.',
                 seconds=1.25, actors=['aktor'], shots=[
                     dict(id='a', framing='wide', purpose='Tetapkan posisi.'),
                     dict(id='b', framing='close', subject='aktor', purpose='Perlihatkan reaksi.'),
                 ])
    if unsupported:
        scene['actions'] = [dict(id='fly', actor='aktor', kind='fly', start=.1, end=.5)]
    return Settings(script='Seekor burung mencari jalur di pesisir.', planner='authored', max_seconds=2,
                    story=Story(title='Burung', genre='Petualangan', theme='Arah', arc='Mencari jalur.',
                                characters=[dict(id='aktor', name='Satu', anatomy='burung', appearance='Abu-abu',
                                                 personality='Berani', goal='Mencari jalur')], scenes=[scene]))


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg diperlukan')
def test_job_resumes_only_failed_shot_and_validates_cached_media(monkeypatch, tmp_path):
    store = ProjectStore(tmp_path)
    options = _short_options()
    project = store.create('', {'animation_v6': options.model_dump(mode='json')})
    project_id = project['id']
    real_encode = v6_preview._encode
    attempts = []

    def encode(path, shot, *args):
        attempts.append(shot['number'])
        if shot['number'] == 2:
            raise RuntimeError('encode gagal dalam uji pemulihan')
        return real_encode(path, shot, *args)

    monkeypatch.setattr(v6_preview, '_encode', encode)
    result = local_studio.execute(store, project_id, local_studio.start(store, project_id, None))
    assert attempts == [1, 2, 2] and result['status'] == 'failed'
    assert 'adegan/b' in result['stages']['render']['error']

    # A new store simulates the server restarting with only disk checkpoints.
    monkeypatch.setattr(v6_preview, '_encode', real_encode)
    store = ProjectStore(tmp_path)
    result = local_studio.execute(store, project_id, local_studio.start(store, project_id, None))
    assert result['status'] == 'completed'
    assert result['stages']['story']['attempts'] == 1
    assert store.stage_checkpoint(project_id, 'render')['reused'] == 1
    assert store.stage_checkpoint(project_id, 'qc')['video']['decoded_frames'] == 30

    v6_preview.shot_file(store.project_dir(project_id)/'animation-v6', 1).write_bytes(b'bad')
    result = local_studio.execute(store, project_id, local_studio.start(store, project_id, None))
    assert result['status'] == 'completed'
    assert store.stage_checkpoint(project_id, 'render')['reused'] == 1


def _interrupt_after_first(root, project_id):
    original = v6_preview.capture

    def interrupted(folder, settings, story, plan, revision, cancel, progress):
        def after_shot(done, message, total):
            progress(done, message, total)
            if done == 1:
                os._exit(17)
        return original(folder, settings, story, plan, revision, cancel, after_shot)

    v6_preview.capture = interrupted
    store = ProjectStore(root)
    local_studio.execute(store, project_id, local_studio.start(store, project_id, None))


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg diperlukan')
def test_resume_after_process_exit_releases_lock_and_reuses_first_shot(monkeypatch, tmp_path):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    store = ProjectStore(tmp_path)
    options = _short_options()
    project_id = store.create('', {'animation_v6': options.model_dump(mode='json')})['id']
    process = get_context('spawn').Process(target=_interrupt_after_first, args=(tmp_path, project_id))
    process.start()
    try:
        process.join(15)
        assert process.exitcode == 17
    finally:
        if process.is_alive():
            process.terminate()
            process.join()

    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    with TestClient(app) as client:
        path = '/api/inspiration/projects/' + project_id
        assert client.get(path).json()['status'] == 'interrupted'
        assert client.post(path+'/run', json={}).status_code == 202
        assert client.get(path).json()['status'] == 'completed'
        assert store.stage_checkpoint(project_id, 'render')['reused'] == 1


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg diperlukan')
def test_studio_keeps_unsupported_action_in_review_and_media_separate(monkeypatch, tmp_path):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    with TestClient(app) as client:
        base = '/api/inspiration'
        assert client.get(base+'/animation-v6/readiness').json()['preview']['installed']
        response = client.post(base+'/projects?run_now=true',
                               json={'animation_v6': _short_options(unsupported=True).model_dump(mode='json')})
        assert response.status_code == 201
        row = response.json()
        assert row['status'] == 'queued' and 'story' not in row['options']['animation_v6']
        project = base+'/projects/'+row['id']
        assert client.get(project).json()['status'] == 'needs_review'
        qc = client.get(project+'/stages/qc').json()['checkpoint']
        assert qc['unsupported'][0]['kind'] == 'fly'
        assert qc['kind'] == 'blocking_animatic' and not qc['publication_allowed']
        assert client.get(project+'/animation-v6/animatic').headers['content-type'] == 'video/mp4'
        assert client.get(project+'/animation-v6/shots/2').headers['content-type'] == 'video/mp4'
        assert client.get(project+'/animation-v6/shots/3').status_code == 404
        assert client.get(project+'/video').status_code == 404
        assert client.get(project+'/upload-queue').json()['items'] == []

        storyboard = client.get(project+'/animation-v6/storyboard').json()
        storyboard['scenes'][0]['actions'][0]['actor'] = 'missing'
        assert client.put(project+'/animation-v6/storyboard', json=storyboard).status_code == 422
        assert client.get(project).json()['status'] == 'needs_review'
        storyboard['scenes'][0]['actions'] = []
        edited = client.put(project+'/animation-v6/storyboard', json=storyboard)
        assert edited.status_code == 200 and edited.json()['status'] == 'draft'
        assert client.get(project+'/animation-v6/animatic').status_code == 404
        assert client.post(project+'/run', json={}).status_code == 202
        assert client.get(project).json()['status'] == 'completed'
