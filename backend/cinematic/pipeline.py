"""Orchestration: storyboard -> QC -> audio -> articulated render -> mux -> verification."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path

from PIL import Image

from .audio import build_audio
from .director import MODEL, author_storyboard
from .qc import validate
from .render import render_scenes
from .schema import Storyboard

SD_URL = os.environ.get('CINEMATIC_SD_URL', 'http://127.0.0.1:7861').rstrip('/')


def _ffprobe(path: Path) -> dict:
    import json as _json
    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries',
         'format=duration:stream=width,height,codec_name,r_frame_rate',
         '-of', 'json', str(path)], capture_output=True, text=True, check=True)
    return _json.loads(result.stdout)


def _maybe_backgrounds(storyboard: Storyboard, work: Path) -> list[Image.Image | None]:
    """Best-effort local SD backgrounds; procedural fallback is never hidden."""
    result: list[Image.Image | None] = []
    for scene in storyboard.scenes:
        key = hashlib.sha256(scene.image_prompt.encode()).hexdigest()[:16]
        cached = work / f'bg-{key}.png'
        if cached.exists():
            result.append(Image.open(cached).convert('RGB').resize((1080, 1920)))
            continue
        image = None
        try:
            import requests
            response = requests.post(
                f'{SD_URL}/sdapi/v1/txt2img',
                json={'prompt': scene.image_prompt, 'negative_prompt': scene.negative_prompt,
                      'width': 512, 'height': 912, 'steps': 8, 'cfg_scale': 1.0},
                timeout=90)
            if response.ok:
                payload = response.json()
                encoded = payload.get('images', [None])[0]
                if encoded:
                    path = work / f'bg-{key}.png'
                    path.write_bytes(base64.b64decode(encoded))
                    image = Image.open(path).convert('RGB').resize((1080, 1920))
        except Exception:
            image = None
        result.append(image)
    return result


def _verify_output(path: Path) -> None:
    if not path.exists() or path.stat().st_size < 5000:
        raise RuntimeError('Video final tidak valid atau kosong')
    info = _ffprobe(path)
    video = next((stream for stream in info['streams'] if stream.get('codec_name') == 'h264'), None)
    audio = next((stream for stream in info['streams'] if stream.get('codec_name') == 'aac'), None)
    if not video or video.get('width') != 1080 or video.get('height') != 1920:
        raise RuntimeError('Video tidak berformat 1080x1920 H.264')
    if not audio:
        raise RuntimeError('Audio AAC tidak ditemukan')
    if float(info['format']['duration']) < 3:
        raise RuntimeError('Durasi video terlalu pendek')


def generate_from_storyboard(storyboard: Storyboard, out_dir: Path, *, mode: str = 'fast',
                             progress=None) -> dict:
    if mode not in {'fast', 'balanced', 'cinematic'}:
        raise ValueError('Mode harus fast, balanced, atau cinematic')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / 'work'
    work.mkdir(exist_ok=True)

    qc = validate(storyboard)
    if not qc.passed:
        raise RuntimeError('QC storyboard gagal: ' + '; '.join(qc.critical or ['skor di bawah target']))

    audio_path, voice_durations = build_audio(storyboard, work)
    backgrounds = _maybe_backgrounds(storyboard, work) if mode in {'balanced', 'cinematic'} else None
    silent = work / 'silent.mp4'
    render_scenes(storyboard, silent, backgrounds=backgrounds, progress=progress)
    final = out_dir / 'final.mp4'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(audio_path),
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest',
                    '-movflags', '+faststart', str(final)], check=True)
    _verify_output(final)

    receipt = dict(mode=mode, used_llm=False, qc=qc.json(), voice_durations=voice_durations,
                   storyboard=storyboard.model_dump(), output=str(final))
    (out_dir / 'production.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return dict(output=str(final), qc=qc.json(), storyboard=storyboard, mode=mode,
                audio=str(audio_path), voice_durations=voice_durations)


def generate(topic: str, out_dir: Path, *, mode: str = 'fast', use_llm: bool = True,
             model: str | None = None, progress=None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cached = out_dir / 'storyboard.json'
    storyboard = None
    used_llm = False
    if cached.exists():
        try:
            storyboard = Storyboard.model_validate_json(cached.read_text())
        except Exception:
            storyboard = None
    if storyboard is None:
        storyboard, used_llm = author_storyboard(topic, use_llm=use_llm, model=model or MODEL)
        cached.write_text(storyboard.model_dump_json(indent=2))
    result = generate_from_storyboard(storyboard, out_dir, mode=mode, progress=progress)
    result['used_llm'] = used_llm
    receipt = json.loads((out_dir / 'production.json').read_text())
    receipt['used_llm'] = used_llm
    receipt['topic'] = topic
    (out_dir / 'production.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return result
