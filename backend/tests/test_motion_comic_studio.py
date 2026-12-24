from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from cinematic import comic_script, local_studio
from inspiration_api import create_router
from inspiration_studio import ProjectStore


def test_comic_project_validates_panels_and_stays_out_of_publication(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    monkeypatch.setenv('INSPIRATION_MAX_SECONDS', '300')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    client = TestClient(app)
    projects = '/api/inspiration/projects'
    comic = {'title': comic_script.TITLE, 'script': comic_script.DEMO, 'seconds': 300}
    assert client.post(projects, json={'comic': {**comic, 'seconds': 301}}).status_code == 422
    assert client.post(projects, json={'comic': {**comic, 'script': 'pasar | kosong'}}).status_code == 422
    assert client.post(projects, json={'comic': comic, 'local_idea': 'Pilihan ganda'}).status_code == 422
    response = client.post(projects, json={'comic': comic})
    assert response.status_code == 201
    project = response.json()
    url = f'{projects}/{project["id"]}'
    assert tuple(project['stages']) == comic_script.STAGES
    assert project['options']['panel_count'] == 24
    assert client.post(url + '/queue').status_code == 409
    assert client.get(url + '/upload-queue').json()['items'] == []
    assert client.post(url + '/upload-queue/unused/approve', json={'operator': 'X', 'evidence': 'Y'}).status_code == 409

    store = ProjectStore(tmp_path)
    for stage in comic_script.STAGES:
        store.update_stage(project['id'], stage, status='completed', payload={})
    store.edit(project['id'], status='completed')
    artwork = BytesIO()
    Image.new('RGB', (640, 640), '#6f7a40').save(artwork, 'PNG')
    files = {'image': ('panel.png', artwork.getvalue(), 'image/png')}
    with local_studio.reserve(store, project['id']):
        assert client.put(url + '/comic/artwork/2', files=files).status_code == 409
    assert client.put(url + '/comic/artwork/25', files=files).status_code == 422
    assert client.put(url + '/comic/artwork/2', files={'image': ('panel.png', b'bad', 'image/png')}).status_code == 422
    saved = client.put(url + '/comic/artwork/2', files=files).json()['project']
    assert saved['status'] == 'draft'
    assert saved['stages']['narration']['status'] == 'completed'
    assert saved['stages']['render']['status'] == saved['stages']['qc']['status'] == 'pending'
    assert client.get(url + '/video').status_code == 404
    with Image.open(store.project_dir(project['id']) / 'comic/artwork/02.jpg') as stored:
        assert stored.size == (1920, 1080)
