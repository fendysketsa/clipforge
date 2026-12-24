from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from cinematic import local_director, local_film, local_studio
from inspiration_api import create_router
from inspiration_studio import ProjectStore


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    return TestClient(app), ProjectStore(tmp_path)


def create(client, **options):
    response = client.post('/api/inspiration/projects', json={
        'cinematic': {'idea': local_director.IDEA, 'director': 'preset', **options},
    })
    assert response.status_code == 201
    return response.json(), '/api/inspiration/projects/' + response.json()['id']


def test_manual_direction_and_publication_boundary(studio):
    client, _ = studio
    project, url = create(client, director='manual')
    assert tuple(project['stages']) == local_studio.STAGES
    assert client.get(url + '/video').status_code == 404
    assert client.post(url + '/queue').status_code == 409
    assert client.get(url + '/upload-queue').json()['items'] == []
    assert client.post(url + '/upload-queue/example/approve', json={
        'operator': 'test', 'evidence': 'reviewed',
    }).status_code == 409
    assert client.post(url + '/run', json={}).status_code == 202
    assert 'Simpan arah manual' in client.get(url).json()['stages']['director']['error']
    direction = client.get(url + '/cinematic/direction').json()
    assert client.put(url + '/cinematic/direction', json={**direction, 'command': 'invalid'}).status_code == 422
    assert client.put(url + '/cinematic/direction', json=direction).status_code == 200
    assert client.get(url).json()['status'] == 'draft'


def test_cancel_releases_lane_and_resume_keeps_director_and_rig(studio, monkeypatch):
    client, store = studio
    project, url = create(client)
    _, other = create(client)
    reached = Event()
    released = Event()
    attempts = []

    def bake(options, direction, plan, folder, check_cancel):
        shot = folder / 'shot-01'
        shot.mkdir(parents=True)
        (shot / 'film-data.js').touch()
        return {'version': 1, 'shots': [{'id': 'shot-01', 'input_sha256': 'fixture'}]}

    def capture(plan, manifest, folder, check_cancel, progress):
        attempts.append('render')
        if len(attempts) == 1:
            reached.set()
            assert released.wait(timeout=5)
            check_cancel()
        return {'version': 1, 'shots': []}

    def fail_assembly(*args):
        raise ValueError('assembly regression fixture')

    monkeypatch.setattr(local_film, 'bake', bake)
    monkeypatch.setattr(local_film, 'composition_digest', lambda *args: 'fixture')
    monkeypatch.setattr(local_film, 'capture', capture)
    monkeypatch.setattr(local_film, 'assemble', fail_assembly)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, url + '/run', json={})
        try:
            assert reached.wait(timeout=5)
            assert client.post(url + '/stages/rig/retry').status_code == 409
            assert client.post(other + '/run', json={}).status_code == 409
            assert client.post(url + '/cancel').json()['project']['job']['cancel_requested']
        finally:
            released.set()
        assert first.result(timeout=5).status_code == 202
    assert client.get(url).json()['status'] == 'cancelled'
    store.edit(project['id'], status='running')
    assert client.get(url).json()['status'] == 'interrupted'
    assert client.post(url + '/run', json={}).status_code == 202
    state = client.get(url).json()['stages']
    assert state['director']['attempts'] == state['rig']['attempts'] == 1
    assert state['render']['attempts'] == 2
    assert state['assembly']['error'] == 'assembly regression fixture'


def test_director_stops_after_two_invalid_model_responses(monkeypatch):
    calls = []

    def request(base, path, payload, **kwargs):
        calls.append(payload)
        return {'message': {'content': None if len(calls) == 1 else '{"invalid": true}'}}

    monkeypatch.setattr(local_director, 'select_model', lambda check: {'name': 'local', 'license': 'Apache-2.0'})
    monkeypatch.setattr(local_director, 'local_json', request)
    options = local_director.Settings(idea=local_director.IDEA)
    with pytest.raises(ValueError, match='dua percobaan'):
        local_director.author(options)
    assert len(calls) == 2
    assert calls[1]['format']['additionalProperties'] is False
