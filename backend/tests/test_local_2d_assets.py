"""Local-only 2D asset generation: identity references, validation and manifests."""
import base64
import hashlib
import io
import json
from pathlib import Path

import pytest
from PIL import Image

import local_2d_assets as assets


def artwork(size=(576, 1024), color=0):
    gradient = Image.linear_gradient('L').resize(size)
    tinted = gradient.point(lambda value: (value + color) % 256)
    return Image.merge('RGB', (tinted, gradient, tinted.point(lambda value: 255 - value)))


def payload(image=None):
    image = image or artwork()
    binary = io.BytesIO()
    image.save(binary, format='PNG')
    return {'data': [{'b64_json': base64.b64encode(binary.getvalue()).decode()}]}


def test_generate_writes_png_and_sidecar(tmp_path, monkeypatch):
    calls = {}

    def fake_request(url, body, content_type, timeout):
        calls.update(url=url, body=body, content_type=content_type, timeout=timeout)
        return payload()

    monkeypatch.setattr(assets, '_request', fake_request)
    target = tmp_path / 'scene.png'
    record = assets.generate('A detailed 2D anime story illustration of a rainy market.', target, seed=7)

    assert target.is_file() and record['seed'] == 7 and record['reference'] is None
    assert calls['url'].endswith('/images/generations') and calls['content_type'] == 'application/json'
    assert json.loads((tmp_path / 'scene.json').read_text())['sha256'] == hashlib.sha256(target.read_bytes()).hexdigest()


def test_reference_edit_never_falls_back_to_text_only(tmp_path, monkeypatch):
    reference = tmp_path / 'master.png'
    artwork().save(reference)
    seen = {}

    def fail(url, body, content_type, timeout):
        seen.update(url=url, content_type=content_type)
        raise ValueError('Generator 2D lokal tidak siap; tidak ada fallback ke API luar.')

    monkeypatch.setattr(assets, '_request', fail)
    target = tmp_path / 'expression.png'
    with pytest.raises(ValueError, match='tidak siap'):
        assets.generate('A detailed 2D anime character portrait with a warm smile.', target, reference=reference)
    assert seen['url'].endswith('/images/edits') and seen['content_type'].startswith('multipart/form-data')
    assert not target.exists()


def test_blank_image_is_rejected_before_it_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, '_request', lambda *a, **k: payload(Image.new('RGB', (576, 1024), 'white')))
    target = tmp_path / 'blank.png'
    with pytest.raises(ValueError, match='kosong'):
        assets.generate('A detailed 2D anime story illustration of an empty room.', target)
    assert not target.exists()


def test_character_pack_derives_every_expression_from_the_neutral_master(tmp_path, monkeypatch):
    calls = []

    def fake_generate(prompt, target, *, seed=0, aspect='9:16', reference=None, timeout=None):
        calls.append(dict(prompt=prompt, target=Path(target), seed=seed, reference=Path(reference) if reference else None))
        Path(target).write_bytes(f'{target.name}:{seed}'.encode())
        return dict(path=Path(target).name, sha256=hashlib.sha256(Path(target).read_bytes()).hexdigest(),
                    prompt=prompt, seed=seed, reference=Path(reference).name if reference else None)

    monkeypatch.setattr(assets, 'generate', fake_generate)
    manifest = assets.character_pack('Rina', 'an eight-year-old Indonesian girl with short black hair',
                                     tmp_path, seed=3, expressions=('happy', 'sad'))

    assert [call['target'].name for call in calls] == [
        'character-rina-neutral.png', 'character-rina-happy.png', 'character-rina-sad.png']
    master = tmp_path / 'character-rina-neutral.png'
    assert calls[0]['reference'] is None and all(call['reference'] == master for call in calls[1:])
    assert set(manifest['assets']) == {'neutral', 'happy', 'sad'}
    assert assets.verify_pack(tmp_path / 'character-rina.json')['slug'] == 'rina'


def test_changed_character_asset_is_refused(tmp_path, monkeypatch):
    def fake_generate(prompt, target, *, seed=0, aspect='9:16', reference=None, timeout=None):
        Path(target).write_bytes(b'stable pixels')
        return dict(path=Path(target).name, sha256=hashlib.sha256(b'stable pixels').hexdigest())

    monkeypatch.setattr(assets, 'generate', fake_generate)
    assets.character_pack('Rina', 'an eight-year-old Indonesian girl', tmp_path, expressions=('happy',))
    (tmp_path / 'character-rina-happy.png').write_bytes(b'changed pixels')
    with pytest.raises(ValueError, match='berubah atau hilang'):
        assets.verify_pack(tmp_path / 'character-rina.json')


def test_bible_masters_are_reused_only_when_hash_and_prompt_match(tmp_path, monkeypatch):
    calls = []

    def fake_generate(prompt, target, *, seed=0, aspect='9:16', reference=None, timeout=None):
        calls.append((target, seed))
        artwork().save(target)
        record = dict(path=target.name, sha256=hashlib.sha256(Path(target).read_bytes()).hexdigest(),
                      prompt=prompt, seed=seed)
        Path(target).with_suffix('.json').write_text(json.dumps(record))
        return record

    monkeypatch.setattr(assets, 'generate', fake_generate)
    bible = [dict(id='CHAR_001', name='Rina', gender='female', appearance='An eight-year-old girl with short black hair')]
    first = assets.bible_masters(bible, tmp_path, seed=5)
    second = assets.bible_masters(bible, tmp_path, seed=5)
    assert len(calls) == 1 and first == second
    (tmp_path / 'bible-char-001-rina.png').write_bytes(b'changed')
    assets.bible_masters(bible, tmp_path, seed=5)
    assert len(calls) == 2


def test_reference_sheet_tiles_masters_without_text(tmp_path):
    first, second = tmp_path / 'first.png', tmp_path / 'second.png'
    artwork(color=20).save(first)
    artwork(color=120).save(second)
    target = assets.compose_reference([first, second], tmp_path / 'cast.png')
    with Image.open(target) as image:
        assert image.size == (1024, 1024)
        assert len(set(image.convert('RGB').getdata())) > 100


def test_prompts_are_2d_and_expression_must_be_supported():
    prompt = assets.character_prompt('Rina', 'an eight-year-old Indonesian girl')
    assert '2D anime cel-shaded' in prompt and 'eight-year-old Indonesian girl' in prompt
    assert 'Keep one consistent face' in prompt
    with pytest.raises(ValueError, match='tidak didukung'):
        assets.expression_prompt('angry')
