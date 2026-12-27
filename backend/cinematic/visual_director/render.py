"""HyperFrames project generation and local render for the Visual Intelligence Engine."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .resources import write_json


def _hyperframes_bin() -> str:
    configured = os.getenv('CLIPFORGE_HYPERFRAMES_BIN', '').strip()
    if configured:
        return configured
    which = shutil.which('hyperframes')
    if which:
        return which
    # Fallback to the repository's pinned runtime if present.
    runtime = Path(__file__).resolve().parents[2] / 'cinematic' / 'hyperframes' / 'node_modules' / '.bin' / 'hyperframes'
    if runtime.is_file():
        return str(runtime)
    raise RuntimeError('HyperFrames CLI lokal tidak ditemukan. Set CLIPFORGE_HYPERFRAMES_BIN.')


def _gsap_source() -> Path:
    candidates = []
    configured = os.getenv('CLIPFORGE_GSAP_MIN', '').strip()
    if configured:
        candidates.append(Path(configured))
    npm_root = shutil.which('npm')
    if npm_root:
        try:
            root = subprocess.check_output(['npm', 'root', '-g'], text=True, timeout=10).strip()
            candidates.append(Path(root) / 'hyperframes' / 'dist' / 'vendor' / 'npm' / 'gsap@3.15.0' / 'dist' / 'gsap.min.js')
            candidates.append(Path(root) / 'gsap' / 'dist' / 'gsap.min.js')
        except (OSError, subprocess.SubprocessError):
            pass
    candidates.append(Path('/home/fcn88/.agents/skills/hyperframes/scripts/../..') / 'gsap.min.js')
    candidates.append(Path('/www/wwwroot/clipper/clipforge/productions/nenek-menyeberang/assets/vendor/gsap.min.js'))
    for path in candidates:
        if path.is_file():
            return path
    # search a few likely locations without a broad filesystem scan
    for base in (Path('/home'), Path('/opt'), Path('/www')):
        matches = list(base.rglob('gsap.min.js')) if base.exists() else []
        if matches:
            return matches[0]
    raise RuntimeError('gsap.min.js lokal tidak ditemukan.')


def build_project(folder: Path, contracts, image_paths: dict[str, Path], *, fps: int = 24,
                  size: tuple[int, int] = (768, 432), title: str = 'Visual Intelligence Film') -> Path:
    folder = Path(folder)
    project = folder / 'hyperframes'
    project.mkdir(parents=True, exist_ok=True)
    width, height = size
    shutil.copyfile(_gsap_source(), project / 'gsap.min.js')
    (project / 'clock.js').write_text(
        'window.__hf_clock = function(){ return (performance.now()/1000); };', encoding='utf-8')
    # copy scene images
    images_dir = project / 'images'
    images_dir.mkdir(exist_ok=True)
    scene_refs = []
    for contract in contracts:
        src = Path(image_paths[contract.scene_id])
        dst = images_dir / f'{contract.scene_id}.png'
        shutil.copyfile(src, dst)
        scene_refs.append(dict(id=contract.scene_id, file=f'images/{contract.scene_id}.png',
                               duration=contract.duration, caption=_caption(contract)))
    total_duration = sum(item['duration'] for item in scene_refs)
    scenes_js = json.dumps(scene_refs, ensure_ascii=False)
    html = f'''<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data: blob:;">
<style>
html,body{{margin:0;background:#0b0f1a;overflow:hidden}}
#stage{{position:relative;width:{width}px;height:{height}px;overflow:hidden}}
#stage img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0;transform:scale(1.04);transition:none}}
#stage .active{{opacity:1}}
#caption{{position:absolute;left:5%;right:5%;bottom:7%;color:#fff;font:600 24px/1.35 sans-serif;
text-shadow:0 2px 8px rgba(0,0,0,.85);text-align:center;opacity:0;transition:opacity .35s}}
</style></head>
<body>
<main data-composition-id="film" data-width="{width}" data-height="{height}" data-start="0"
 data-duration="{total_duration:.9f}" data-fps="{fps}">
<div id="stage"></div><div id="caption"></div></main>
<script src="gsap.min.js"></script>
<script>
const scenes = {scenes_js};
const stage = document.getElementById('stage');
const caption = document.getElementById('caption');
scenes.forEach((scene, index) => {{
  const img = document.createElement('img');
  img.src = scene.file;
  img.dataset.index = index;
  stage.appendChild(img);
}});
let cursor = 0;
const tl = gsap.timeline({{ paused: true }});
scenes.forEach((scene, index) => {{
  const img = stage.children[index];
  tl.set(img, {{ opacity: 1 }}, cursor);
  tl.fromTo(img, {{ scale: 1.0 }}, {{ scale: 1.08, duration: scene.duration, ease: 'sine.inOut' }}, cursor);
  tl.to(caption, {{ opacity: 1, duration: 0.25 }}, cursor + 0.1);
  tl.set(caption, {{ textContent: scene.caption }}, cursor + 0.1);
  if (index > 0) {{
    const prev = stage.children[index-1];
    tl.to(prev, {{ opacity: 0, duration: 0.35 }}, cursor);
  }}
  tl.to(caption, {{ opacity: 0, duration: 0.25 }}, cursor + scene.duration - 0.35);
  cursor += scene.duration;
}});
window.__hf_play = () => tl.play();
window.__hf_seek = (t) => tl.seek(t);
</script>
</body></html>'''
    (project / 'index.html').write_text(html, encoding='utf-8')
    write_json(project / 'scenes.json', scene_refs)
    return project


def _caption(contract) -> str:
    text = contract.narrative_context.split('.')[0]
    return (text[:180] + ('...' if len(text) > 180 else '')).strip()


def render_project(project: Path, output: Path, *, timeout: int = 900) -> dict:
    project = Path(project)
    output = Path(output)
    bin_path = _hyperframes_bin()
    env = dict(os.environ)
    env.update({
        'DO_NOT_TRACK': '1', 'HYPERFRAMES_NO_TELEMETRY': '1',
        'HYPERFRAMES_NO_UPDATE_CHECK': '1', 'HYPERFRAMES_NO_AUTO_INSTALL': '1',
        'HYPERFRAMES_NO_OPTIONAL_INSTALL': '1', 'NO_PROXY': 'localhost,127.0.0.1,::1',
    })
    command = [bin_path, 'render', str(project / 'index.html'), '--quality', 'looks', '-o', str(output)]
    log = project / 'render.log'
    started = time.monotonic()
    with log.open('w', encoding='utf-8') as stream:
        process = subprocess.Popen(command, cwd=project, env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise RuntimeError('HyperFrames render timeout.')
    if process.returncode != 0 or not output.is_file():
        detail = log.read_text(encoding='utf-8', errors='replace')[-1500:]
        raise RuntimeError(f'HyperFrames render gagal (exit {process.returncode}): {detail}')
    return dict(output=str(output), size_bytes=output.stat().st_size, elapsed_seconds=round(time.monotonic() - started, 2),
                log=str(log))
