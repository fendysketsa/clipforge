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


def generate_from_storyboard(storyboard: Storyboard, out_dir: Path, *, mode: str = 'cinematic',
                             progress=None, tts: str | None = None) -> dict:
    if mode not in {'fast', 'balanced', 'cinematic'}:
        raise ValueError('Mode harus fast, balanced, atau cinematic')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / 'work'
    work.mkdir(exist_ok=True)

    qc = validate(storyboard)
    if not qc.passed:
        raise RuntimeError('QC storyboard gagal: ' + '; '.join(qc.critical or ['skor di bawah target']))

    render_evidence = None
    if mode == 'fast':
        # Explicit legacy preview. No claim of production/art acceptance.
        audio_path, voice_durations = build_audio(storyboard, work, provider=tts)
        silent = work / 'silent.mp4'
        render_scenes(storyboard, silent, progress=progress)
    else:
        from .compiler import compile_storyboard
        from .production import acceptance_gate, render_job, verify_backend, default_acceptance_report
        from .evidence import inspect_render
        compile_storyboard(storyboard)  # Reject unsupported semantics before synthesis.
        verify_backend()
        acceptance_gate(default_acceptance_report())
        audio_path, voice_durations = build_audio(storyboard, work, provider=tts)
        # Synthesis sets measured scene lengths before the visual timeline is compiled.
        shots = compile_storyboard(storyboard)
        render_work = work / 'blender'
        job = dict(characters=[item.model_dump() for item in storyboard.characters],
                   shots=shots, fps=30, width=1080, height=1920, engine='CYCLES', samples=24)
        silent = render_job(job, render_work, progress=progress)
        render_evidence = inspect_render(silent, render_work/'telemetry.json',
                                        expected_frames=sum(round(shot['duration']*30) for shot in shots),
                                        fps=30, size=(1080,1920))
        (out_dir/'render-qc.json').write_text(json.dumps(render_evidence,indent=2))
        if not render_evidence['passed']:
            raise RuntimeError('Production render failed decoded video/contact QC; output held in work directory')
        # Captions are composed in screen space after the 3D camera.
        from .subtitles import compose_captions
        silent = compose_captions(silent, storyboard, work/'captioned.mp4')
    final = out_dir / ('preview.mp4' if mode == 'fast' else 'final.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(audio_path),
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
                    '-movflags', '+faststart', str(final)], check=True)
    _verify_output(final)
    from cinematic_media_qc import inspect_master
    master_qc = inspect_master(final, expected_frames=sum(round(s.duration*30) for s in storyboard.scenes))
    (out_dir/'master-qc.json').write_text(json.dumps(master_qc, indent=2))
    if not master_qc['passed']:
        raise RuntimeError('Master audio/video QC gagal: ' + '; '.join(master_qc['issues']))

    receipt = dict(mode=mode, backend='legacy_preview' if mode=='fast' else 'blender',
                   production_accepted=False, publication_allowed=False,
                   storyboard_qc=qc.json(), render_qc=render_evidence, master_qc=master_qc,
                   used_llm=False, qc=qc.json(), voice_durations=voice_durations,
                   audio_production=json.loads((work / 'audio-production.json').read_text()),
                   storyboard=storyboard.model_dump(), output=str(final))
    (out_dir / 'production.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return dict(output=str(final), qc=qc.json(), storyboard=storyboard, mode=mode,
                audio=str(audio_path), voice_durations=voice_durations)


def generate(topic: str, out_dir: Path, *, mode: str = 'cinematic', use_llm: bool = True,
             model: str | None = None, progress=None, tts: str | None = None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cached = out_dir / 'storyboard.json'
    storyboard = None
    used_llm = False
    if cached.exists():
        try:
            storyboard = Storyboard.model_validate_json(cached.read_text())
            if storyboard.topic.strip() != topic.strip():
                raise ValueError('Cached storyboard belongs to another topic; choose a new output directory')
        except ValueError as exc:
            raise ValueError('Cannot reuse storyboard cache: ' + str(exc)) from exc
    if storyboard is None:
        storyboard, used_llm = author_storyboard(topic, use_llm=use_llm, model=model or MODEL)
        cached.write_text(storyboard.model_dump_json(indent=2))
    result = generate_from_storyboard(storyboard, out_dir, mode=mode, progress=progress, tts=tts)
    result['used_llm'] = used_llm
    receipt = json.loads((out_dir / 'production.json').read_text())
    receipt['used_llm'] = used_llm
    receipt['topic'] = topic
    (out_dir / 'production.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return result
