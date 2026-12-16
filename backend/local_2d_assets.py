"""Local 2D character and scene assets through sd.cpp. No cloud API, no text-only fallback."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

VERSION = 1
DEFAULT_BASE_URL = 'http://127.0.0.1:7860/v1'
DEFAULT_MODEL = 'sd-cpp-local'
EXPRESSIONS = ('neutral', 'happy', 'sad', 'surprised', 'speaking')
NEGATIVE = (
    '3D render, photorealistic, realistic skin, plastic doll, photograph, western cartoon, '
    'extra limbs, extra fingers, deformed hands, text, caption, subtitle, logo, watermark, '
    'collage, grid, multiple panels, reference sheet layout, blurry, low resolution'
)
STYLE = (
    '2D anime cel-shaded illustration, clean Indonesian storybook line art, flat cel colors, '
    'soft hand-painted background, expressive eyes, natural anatomy, vertical 9:16 composition'
)


def endpoint() -> str:
    return os.environ.get('LOCAL_2D_IMAGE_BASE_URL', DEFAULT_BASE_URL).rstrip('/')


def model_name() -> str:
    return os.environ.get('LOCAL_2D_IMAGE_MODEL', DEFAULT_MODEL).strip() or DEFAULT_MODEL


def timeout_seconds() -> float:
    try:
        return max(30.0, float(os.environ.get('LOCAL_2D_IMAGE_TIMEOUT', '600')))
    except ValueError:
        return 600.0


def slug(value: str) -> str:
    cleaned = re.sub(r'[^a-z0-9]+', '-', str(value or '').casefold()).strip('-')
    return cleaned[:60] or 'asset'


def size_for(aspect: str) -> str:
    return {'9:16': '576x1024', '16:9': '1024x576', '1:1': '768x768'}.get(aspect, '576x1024')


def character_prompt(name: str, description: str) -> str:
    """Identity prompt shared by every expression of one character."""
    return (
        f'One single full-body character portrait of {name}, {description}. '
        f'{STYLE}. Keep one consistent face, hair, age, body proportions, outfit and palette. '
        'Show the character alone on a simple soft background, with both hands visible and relaxed.'
    )


def expression_prompt(expression: str) -> str:
    if expression not in EXPRESSIONS:
        raise ValueError('Ekspresi 2D tidak didukung.')
    face = {
        'neutral': 'calm neutral expression, relaxed mouth',
        'happy': 'warm happy smile, bright eyes',
        'sad': 'gentle sad expression, lowered brows',
        'surprised': 'surprised wide eyes, small open mouth',
        'speaking': 'speaking expression, lips slightly parted',
    }[expression]
    return f'Change only the facial expression to {face}. Keep the exact same character, pose, outfit and background.'


def scene_prompt(title: str, description: str) -> str:
    return f'2D anime cel-shaded story illustration: {title}. {description}. {STYLE}.'


def _multipart(prompt: str, reference: Path, seed: int, size: str) -> tuple[bytes, str]:
    boundary = 'clipforge-2d-' + hashlib.sha256(os.urandom(16)).hexdigest()[:24]
    prompt = (
        'Use the input image only as identity and material reference for the same 2D character. '
        'Render ONE new full-bleed anime illustration, never a collage, grid or character sheet. '
        'Keep the same face, hair, age, body proportions, outfit and palette. ' + prompt
    )
    native = dict(prompt=prompt, seed=seed, negative_prompt=NEGATIVE)
    prompt += ' <sd_cpp_extra_args>' + json.dumps(native, separators=(',', ':')) + '</sd_cpp_extra_args>'
    fields = dict(prompt=prompt, size=size, n='1', response_format='b64_json', output_format='png')
    parts = []
    for key, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    from PIL import Image
    with Image.open(reference) as image:
        binary_file = io.BytesIO()
        image = image.convert('RGB')
        image.thumbnail((1024, 1024))
        image.save(binary_file, format='PNG')
    binary = binary_file.getvalue()
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="reference.png"\r\n'
        'Content-Type: image/png\r\n\r\n'.encode()
    )
    parts.extend([binary, f'\r\n--{boundary}--\r\n'.encode()])
    return b''.join(parts), 'multipart/form-data; boundary=' + boundary


def _generation_body(prompt: str, seed: int, size: str) -> bytes:
    native = dict(prompt=prompt, seed=seed, negative_prompt=NEGATIVE)
    native_prompt = prompt + ' <sd_cpp_extra_args>' + json.dumps(native, separators=(',', ':')) + '</sd_cpp_extra_args>'
    return json.dumps(dict(prompt=native_prompt, size=size, n=1,
                           response_format='b64_json', output_format='png')).encode()


def _request(url: str, body: bytes, content_type: str, timeout: float) -> dict:
    request = Request(url, data=body, headers={'Content-Type': content_type})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(48 * 1024 * 1024))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise ValueError('Generator 2D lokal tidak siap; tidak ada fallback ke API luar.') from exc


def _decode(payload: dict):
    from PIL import Image, ImageStat
    try:
        binary = base64.b64decode(payload['data'][0]['b64_json'], validate=True)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError('Balasan generator 2D lokal tidak valid.') from exc
    try:
        with Image.open(io.BytesIO(binary)) as image:
            image.load()
            if min(image.size) < 512 or max(image.size) > 8192:
                raise ValueError('Resolusi aset 2D tidak cukup.')
            rgb = image.convert('RGB')
            if max(ImageStat.Stat(rgb.resize((96, 96))).stddev) < 12:
                raise ValueError('Aset 2D kosong.')
            return rgb
    except OSError as exc:
        raise ValueError('Balasan generator 2D lokal tidak valid.') from exc


def generate(prompt: str, target: Path, *, seed: int = 0, aspect: str = '9:16',
             reference: Path | None = None, timeout: float | None = None) -> dict:
    """Generate one PNG with sd.cpp and write a sidecar record beside it."""
    target = Path(target)
    if target.suffix.casefold() != '.png':
        raise ValueError('Aset 2D harus disimpan sebagai PNG.')
    if not isinstance(prompt, str) or len(prompt.strip()) < 20:
        raise ValueError('Prompt aset 2D terlalu pendek.')
    if type(seed) is not int or seed < 0:
        raise ValueError('Seed aset 2D harus bilangan bulat positif.')
    reference = Path(reference) if reference is not None else None
    if reference is not None and not reference.is_file():
        raise ValueError('Referensi karakter 2D tidak ditemukan.')
    size = size_for(aspect)
    if reference is None:
        body, content_type = _generation_body(prompt, seed, size), 'application/json'
        route = '/images/generations'
    else:
        body, content_type = _multipart(prompt, reference, seed, size)
        route = '/images/edits'
    payload = _request(endpoint() + route, body, content_type, timeout or timeout_seconds())
    image = _decode(payload)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='.2d-', suffix='.png', dir=target.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            image.save(stream, format='PNG')
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    record = dict(path=target.name, sha256=sha256(target), prompt=prompt, seed=seed,
                  aspect=aspect, size=size, model=model_name(),
                  reference=reference.name if reference else None,
                  reference_sha256=sha256(reference) if reference else None,
                  created_at=datetime.now(timezone.utc).isoformat())
    target.with_suffix('.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    return record


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def character_pack(name: str, description: str, directory: Path, *, seed: int = 0,
                   expressions: tuple[str, ...] = EXPRESSIONS) -> dict:
    """Generate a neutral master, then derive every expression from those exact pixels."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    key = slug(name)
    if 'neutral' not in expressions:
        expressions = ('neutral', *expressions)
    assets, master = {}, None
    for index, expression in enumerate(expressions):
        prompt = character_prompt(name, description)
        if expression != 'neutral':
            prompt += ' ' + expression_prompt(expression)
        target = directory / f'character-{key}-{expression}.png'
        record = generate(prompt, target, seed=seed + index, aspect='9:16', reference=master)
        assets[expression] = record
        if expression == 'neutral':
            master = target
    manifest = dict(version=VERSION, kind='character_pack', name=name, slug=key,
                    description=description, model=model_name(), endpoint=endpoint(),
                    created_at=datetime.now(timezone.utc).isoformat(), assets=assets)
    path = directory / f'character-{key}.json'
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    return manifest


def scene_asset(title: str, description: str, target: Path, *, seed: int = 0) -> dict:
    return generate(scene_prompt(title, description), target, seed=seed, aspect='9:16')


def bible_masters(characters: list[dict], directory: Path, *, seed: int = 0) -> dict[str, Path]:
    """Generate or reuse one neutral master per Character Bible actor.

    The sidecar hash is checked before reuse, so a changed character or an
    edited file is regenerated instead of silently conditioning on stale art.
    """
    directory = Path(directory)
    result = {}
    for index, actor in enumerate(characters):
        actor_id = str(actor.get('id') or '')
        name = str(actor.get('name') or '').strip()
        appearance = str(actor.get('appearance') or '').strip()
        gender = str(actor.get('gender') or '').strip()
        if not re.fullmatch(r'CHAR_\d{3}', actor_id) or not name or len(appearance) < 10:
            raise ValueError('Character Bible 2D tidak lengkap.')
        target = directory / f"bible-{slug(f'{actor_id}-{name}')}.png"
        prompt = character_prompt(name, appearance + (f' Gender: {gender}.' if gender else ''))
        sidecar = target.with_suffix('.json')
        record = {}
        if target.is_file() and sidecar.is_file():
            try:
                record = json.loads(sidecar.read_text())
            except (OSError, ValueError):
                record = {}
        if (record.get('prompt') == prompt and record.get('seed') == seed + index
                and record.get('sha256') == sha256(target)):
            result[actor_id] = target
            continue
        generate(prompt, target, seed=seed + index, aspect='9:16')
        result[actor_id] = target
    return result


def compose_reference(paths: list[Path], target: Path, *, size: int = 1024) -> Path:
    """Tile approved masters into one identity reference; never a final frame."""
    from PIL import Image, ImageOps
    paths = [Path(path) for path in paths]
    if not 1 <= len(paths) <= 4:
        raise ValueError('Referensi identitas 2D memerlukan satu sampai empat gambar.')
    tile = size // 2
    canvas = Image.new('RGB', (size, size), '#b8afa0')
    for index, path in enumerate(paths):
        with Image.open(path) as image:
            fitted = ImageOps.contain(image.convert('RGB'), (tile, tile), Image.Resampling.LANCZOS)
        x, y = (index % 2) * tile, (index // 2) * tile
        canvas.paste(fitted, (x + (tile - fitted.width) // 2, y + (tile - fitted.height) // 2))
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target, format='PNG')
    return target


def verify_pack(path: Path) -> dict:
    """Recompute every asset hash before a pack is reused in a production."""
    path = Path(path)
    manifest = json.loads(path.read_text())
    if manifest.get('version') != VERSION or manifest.get('kind') != 'character_pack':
        raise ValueError('Manifest aset 2D tidak dikenal.')
    for expression, record in (manifest.get('assets') or {}).items():
        asset = path.parent / record['path']
        if not asset.is_file() or sha256(asset) != record.get('sha256'):
            raise ValueError(f'Aset 2D {expression} berubah atau hilang.')
    return manifest


def models(*, timeout: float = 10) -> list[str]:
    try:
        with urlopen(endpoint() + '/models', timeout=timeout) as response:
            payload = json.loads(response.read(1024 * 1024))
        return [str(row['id']) for row in payload.get('data', []) if row.get('id')]
    except (HTTPError, URLError, TimeoutError, KeyError, TypeError, ValueError) as exc:
        raise ValueError('Daftar model 2D lokal tidak dapat dibaca.') from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('models')
    one = commands.add_parser('generate')
    one.add_argument('prompt')
    one.add_argument('target', type=Path)
    one.add_argument('--seed', type=int, default=0)
    one.add_argument('--aspect', default='9:16')
    one.add_argument('--reference', type=Path)
    pack = commands.add_parser('character')
    pack.add_argument('name')
    pack.add_argument('description')
    pack.add_argument('directory', type=Path)
    pack.add_argument('--seed', type=int, default=0)
    args = parser.parse_args()
    if args.command == 'models':
        result = models()
    elif args.command == 'generate':
        result = generate(args.prompt, args.target, seed=args.seed, aspect=args.aspect,
                          reference=args.reference)
    else:
        result = character_pack(args.name, args.description, args.directory, seed=args.seed)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
