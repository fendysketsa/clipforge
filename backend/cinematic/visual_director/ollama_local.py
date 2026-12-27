"""Loopback-only Ollama access for text and vision reasoning.

Reuses the existing ClipForge Ollama transport (local_json) and picks only
models whose local license is Apache-2.0 and whose capabilities include
completion (text) or vision (image review).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
from typing import Callable

from cinematic.local_director import installed_models, local_json, ollama_url

from .resources import write_json

REFUSED_MODEL_MARKERS = ('cloud', 'embed')


class OllamaUnavailable(RuntimeError):
    pass


def _show(name: str) -> dict:
    return local_json(ollama_url(), '/api/show', {'model': name}, timeout=20)


def licensed_models(need: str = 'completion') -> list[dict]:
    """Return installed Apache-2.0 models with the requested capability."""
    configured = os.getenv('CLIPFORGE_VISUAL_MODEL', '').strip()
    result = []
    for model in installed_models():
        name = model['name']
        if configured and name != configured:
            continue
        if any(marker in name.lower() for marker in REFUSED_MODEL_MARKERS):
            continue
        try:
            detail = _show(name)
        except (OSError, ValueError):
            continue
        license_text = detail.get('license') or ''
        capabilities = detail.get('capabilities') or []
        if not re.match(r'\s*Apache License\s+Version 2\.0\b', license_text, re.I):
            continue
        if need not in capabilities:
            continue
        result.append(dict(name=name, size=model.get('size', 0), digest=model.get('digest'),
                           license='Apache-2.0', capabilities=capabilities))
    result.sort(key=lambda row: (row['size'], row['name']))
    return result


def select_text_model() -> dict:
    models = licensed_models('completion')
    if not models:
        raise OllamaUnavailable('Tidak ada model Ollama lokal Apache-2.0 untuk analisis teks.')
    return models[0]


def select_vision_model() -> dict | None:
    models = licensed_models('vision')
    return models[0] if models else None


def _chat(payload: dict, timeout: int = 180) -> dict:
    return local_json(ollama_url(), '/api/chat', payload, timeout=timeout)


def chat_json(system: str, user: str, schema: dict, *, model: dict | None = None,
              timeout: int = 180, num_predict: int = 1800, seed: int = 0,
              temperature: float = 0, check_cancel: Callable[[], None] = lambda: None) -> dict:
    """Ask the local model for JSON that matches `schema` and validate the parse."""
    model = model or select_text_model()
    payload = {
        'model': model['name'], 'stream': False, 'format': schema, 'keep_alive': 0,
        'think': False, 'options': {'temperature': temperature, 'seed': seed,
                                    'num_ctx': 8192, 'num_predict': num_predict},
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
    }
    raw = _chat(payload, timeout=timeout)
    check_cancel()
    content = (raw.get('message') or {}).get('content')
    if not isinstance(content, str) or not content.strip():
        raise ValueError('Model Ollama tidak mengembalikan JSON.')
    content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip())
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError('Respons Ollama bukan objek JSON.')
    return data


def _image_payload(path: str | bytes) -> bytes:
    from PIL import Image
    if isinstance(path, bytes):
        source = io.BytesIO(path)
    else:
        source = path
    with Image.open(source) as image:
        image = image.convert('RGB')
        image.thumbnail((768, 768), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format='JPEG', quality=82)
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def vision_json(prompt: str, images: list[str | bytes], schema: dict, *, model: dict | None = None,
                timeout: int = 180, num_predict: int = 700) -> tuple[dict, dict]:
    """Run a local vision review. Returns (data, model evidence)."""
    model = model or select_vision_model()
    if model is None:
        raise OllamaUnavailable('Model vision lokal Apache-2.0 tidak tersedia.')
    encoded = [_image_payload(image) for image in images]
    payload = {
        'model': model['name'], 'stream': False, 'format': schema, 'keep_alive': 0,
        'think': False, 'options': {'temperature': 0, 'seed': 0, 'num_ctx': 8192,
                                    'num_predict': num_predict},
        'messages': [
            {'role': 'system', 'content': 'Anda pemeriksa visual yang ketat dan jujur. Balas hanya JSON sesuai skema.'},
            {'role': 'user', 'content': prompt, 'images': encoded},
        ],
    }
    raw = _chat(payload, timeout=timeout)
    content = (raw.get('message') or {}).get('content')
    if not isinstance(content, str) or not content.strip():
        raise ValueError('Model vision tidak mengembalikan JSON.')
    content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip())
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError('Respons vision bukan objek JSON.')
    return data, dict(name=model['name'], license=model.get('license'), digest=model.get('digest'))


def unload_models() -> None:
    """Release Ollama VRAM before a diffusion job starts."""
    try:
        models = local_json(ollama_url(), '/api/ps', timeout=5).get('models', [])
    except (OSError, ValueError):
        return
    for row in models:
        name = row.get('name')
        if not name:
            continue
        try:
            _chat({'model': name, 'stream': False, 'keep_alive': 0,
                   'messages': [{'role': 'user', 'content': ''}]}, timeout=20)
        except (OSError, ValueError):
            pass


def status() -> dict:
    info = {'url': ollama_url(), 'text': None, 'vision': None, 'error': None}
    try:
        text = select_text_model()
        info['text'] = text
    except (OllamaUnavailable, OSError, ValueError) as error:
        info['error'] = str(error)[:300]
    try:
        vision = select_vision_model()
        info['vision'] = vision
    except (OSError, ValueError):
        pass
    return info


def save_evidence(path, value) -> None:
    write_json(path, value)
