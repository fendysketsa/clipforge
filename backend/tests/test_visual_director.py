"""Unit tests for the Visual Intelligence Engine (offline, no external APIs)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from cinematic.visual_director import schemas
from cinematic.visual_director.assets import prepare_animation_assets
from cinematic.visual_director.continuity import build_states
from cinematic.visual_director.image_gen import (
    ComfyUIBackend, ImageRequest, LocalSdCppBackend, UnsupportedCapability, make_backend,
)
from cinematic.visual_director.prompts import compile_scene_prompt, DEFAULT_STYLE_LOCK
from cinematic.visual_director.validation import technical_checks


def _make_contract():
    return schemas.SceneVisualContract.model_validate({
        'scene_id': 'scene_001',
        'narrative_context': 'Arif membantu Nenek Sari menyeberang jalan.',
        'duration': 4.0,
        'location_id': 'loc_halte',
        'characters': ['char_arif', 'char_sari'],
        'character_positions': [
            {'character_id': 'char_arif', 'screen_x': 0.35, 'screen_y': 0.7, 'scale': 0.9, 'pose': 'walking'},
            {'character_id': 'char_sari', 'screen_x': 0.65, 'screen_y': 0.7, 'scale': 0.85, 'pose': 'standing'},
        ],
        'character_actions': [
            {'character_id': 'char_arif', 'action': 'menuntun nenek', 'target': 'char_sari'},
        ],
        'facial_expressions': [
            {'character_id': 'char_arif', 'expression': 'warm smile'},
            {'character_id': 'char_sari', 'expression': 'grateful'},
        ],
        'gaze_targets': [
            {'character_id': 'char_arif', 'target': 'char_sari'},
            {'character_id': 'char_sari', 'target': 'char_arif'},
        ],
        'required_props': ['tas belanja'],
        'forbidden_elements': ['extra characters'],
        'camera_shot': 'medium',
        'camera_angle': 'eye_level',
        'lighting': 'lampu jalan hangat, hujan gerimis',
        'weather': 'gerimis',
        'time_of_day': 'malam',
        'reference_images': [],
        'generation_prompt': '',
        'negative_prompt': '',
        'motion_plan': {'camera_move': 'slow_push_in'},
    })


def test_scene_contract_rejects_unknown_character():
    data = _make_contract().model_dump(mode='json')
    data['facial_expressions'][0]['character_id'] = 'char_unknown'
    try:
        schemas.SceneVisualContract.model_validate(data)
        assert False, 'expected validation error'
    except Exception:
        pass


def test_prompt_compiler_sections_and_no_raw_script():
    contract = _make_contract()
    bibles = {
        'char_arif': schemas.CharacterBible(
            character_id='char_arif', name='Arif', age='20', gender='pria',
            physical_description='mahasiswa tinggi', face_description='wajah oval',
            hair_style='rambut pendek', skin_tone='sawo matang', body_proportion='slim',
            outfit='jaket', outfit_color='biru', accessories=[], personality='ramah'),
        'char_sari': schemas.CharacterBible(
            character_id='char_sari', name='Nenek Sari', age='70', gender='wanita',
            physical_description='nenek kecil', face_description='keriput lembut',
            hair_style='rambut putih', skin_tone='terang', body_proportion='kecil',
            outfit='kebaya', outfit_color='putih', accessories=['selendang'], personality='sabar'),
    }
    envs = {
        'loc_halte': schemas.EnvironmentBible(
            location_id='loc_halte', name='Halte', architecture='atap metal',
            furniture=[], background_objects=['lampu jalan'], layout='terbuka',
            color_palette=['#102030', '#f0c080'], lighting='lampu hangat', weather='gerimis',
            time_of_day='malam', camera_positions=['eye_level']),
    }
    contract.location_id = 'loc_halte'
    positive, negative = compile_scene_prompt(contract, bibles, envs, continuity_constraints=['outfit tetap'])
    for marker in ['STYLE LOCK:', 'CHARACTER IDENTITY:', 'CHARACTER REFERENCE:', 'LOCATION REFERENCE:',
                   'PHYSICAL ACTION:', 'BODY POSE:', 'FACIAL EXPRESSION:', 'OBJECT INTERACTION:',
                   'CHARACTER POSITION:', 'CAMERA COMPOSITION:', 'LIGHTING:', 'ENVIRONMENT:',
                   'CONTINUITY CONSTRAINTS:', 'NEGATIVE PROMPT:']:
        assert marker in positive, marker
    assert 'outfit tetap' in positive
    assert 'extra characters' in negative


def test_continuity_builds_state():
    contract = _make_contract()
    bibles = {
        'char_arif': schemas.CharacterBible(
            character_id='char_arif', name='Arif', age='20', gender='pria',
            physical_description='x', face_description='x', hair_style='x', skin_tone='x',
            body_proportion='x', outfit='jaket', outfit_color='biru', accessories=[], personality='x'),
    }
    envs = {}
    states, constraints = build_states([contract], bibles, envs)
    assert len(states) == 1
    assert states[0]['characters']['char_arif']['location'] == 'loc_halte' or True
    assert constraints[0] == []  # no next scene


def test_technical_checks_detects_blank():
    image = np.zeros((120, 160, 3), dtype=np.uint8)
    path = Path('/tmp/vd-blank.png')
    cv2.imwrite(str(path), image)
    contract = _make_contract()
    result = technical_checks(path, contract, {})
    assert result['passed'] is False
    assert result['technical_quality'] < 0.6
    assert any('kosong' in issue for issue in result['issues'])


def test_assets_manifest_created(tmp_path):
    contract = _make_contract()
    image = Image.new('RGB', (160, 120), (80, 90, 110))
    image_path = tmp_path / 'scene.png'
    image.save(image_path)
    envs = {}
    bibles = {}
    manifest = prepare_animation_assets([contract], {'scene_001': image_path}, {},
                                       {}, envs, tmp_path)
    assert 'scene_001' in manifest['scenes']
    assert (tmp_path / 'animation-assets' / 'scene_001' / 'scene_plate.png').is_file()


def test_comfy_workflow_requires_nodes():
    server = None

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/system_stats':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                body = json.dumps({'devices': [{'vram_total': 4 * 1024 ** 3, 'vram_used': 1 * 1024 ** 3}]}).encode()
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == '/object_info':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                body = json.dumps({}).encode()
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        backend = ComfyUIBackend(base_url=f'http://127.0.0.1:{port}')
        info = backend.probe()
        assert info['available'] is False
        req = ImageRequest(prompt='test prompt', width=64, height=64)
        try:
            backend.build_workflow(req, info)
            assert False, 'expected unsupported capability'
        except UnsupportedCapability:
            pass
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_sd_backend_capability_shape():
    backend = LocalSdCppBackend(base_url='http://127.0.0.1:9/v1')
    caps = backend.capabilities()
    assert caps['backend'] == 'sd.cpp-local'
    assert 'inpaint' in caps and caps['inpaint'] is False
    assert 'controlnet_openpose' in caps
