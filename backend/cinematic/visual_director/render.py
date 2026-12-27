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


def _three_source() -> Path | None:
    candidates = []
    configured = os.getenv('CLIPFORGE_THREE_MIN', '').strip()
    if configured:
        candidates.append(Path(configured))
    candidates.append(Path(__file__).resolve().parents[1] / 'vendor' / 'three.min.js')
    candidates.append(Path('/www/wwwroot/clipper/clipforge/backend/cinematic/vendor/three.min.js'))
    for path in candidates:
        if path.is_file():
            return path
    return None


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
    folder = Path(folder).resolve()
    project = folder / 'hyperframes'
    project.mkdir(parents=True, exist_ok=True)
    width, height = size
    shutil.copyfile(_gsap_source(), project / 'gsap.min.js')
    three_source = _three_source() if os.getenv('CLIPFORGE_VISUAL_THREE', '1').strip().lower() not in ('0', 'false', 'no', 'off') else None
    if three_source:
        shutil.copyfile(three_source, project / 'three.min.js')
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
    three_script_tag = '<script src="three.min.js"></script>\n' if three_source else ''
    three_layer_html = '<canvas id="three"></canvas>' if three_source else ''
    html = f'''<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; media-src 'self' blob:;">
<style>
html,body{{margin:0;background:#0b0f1a;overflow:hidden}}
#stage{{position:relative;width:{width}px;height:{height}px;overflow:hidden}}
#stage img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0;transform:scale(1.04);transition:none}}
#stage .active{{opacity:1}}
#three{{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:2;opacity:.55;mix-blend-mode:screen}}
#caption{{position:absolute;left:5%;right:5%;bottom:7%;color:#fff;font:600 24px/1.35 sans-serif;
text-shadow:0 2px 8px rgba(0,0,0,.85);text-align:center;opacity:0;z-index:3}}
</style></head>
<body>
<main data-composition-id="film" data-width="{width}" data-height="{height}" data-start="0"
 data-duration="{total_duration:.9f}" data-fps="{fps}">
<div id="stage"></div>{three_layer_html}<div id="caption"></div></main>
<script src="gsap.min.js"></script>
{three_script_tag}<script>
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
const PALETTES = [0xffb45c, 0x63c7ff, 0xb98bff, 0xff7d9c, 0x7dffc4, 0xffd36b];
const threeCanvas = document.getElementById('three');
let drawThree = null;
if (window.THREE && threeCanvas) {{
  const renderer = new THREE.WebGLRenderer({{ canvas: threeCanvas, alpha: true, antialias: true }});
  renderer.setPixelRatio(1);
  renderer.setSize({width}, {height}, false);
  const scene3 = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, {width} / {height}, 0.1, 100);
  function dotTexture() {{
    const c = document.createElement('canvas'); c.width = 64; c.height = 64;
    const g = c.getContext('2d');
    const grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, 'rgba(255,255,255,1)');
    grad.addColorStop(0.35, 'rgba(255,255,255,0.65)');
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = grad; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  }}
  const COUNT = 240;
  const base = new Float32Array(COUNT * 3);
  const phase = new Float32Array(COUNT);
  const speed = new Float32Array(COUNT);
  const colors = new Float32Array(COUNT * 3);
  let seed = 1234567;
  function rand() {{ seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }}
  for (let i = 0; i < COUNT; i++) {{
    base[i * 3] = (rand() - 0.5) * 13;
    base[i * 3 + 1] = (rand() - 0.5) * 8;
    base[i * 3 + 2] = -6 + rand() * 8;
    phase[i] = rand() * Math.PI * 2;
    speed[i] = 0.25 + rand() * 0.75;
    const tone = 0.55 + rand() * 0.45;
    colors[i * 3] = tone; colors[i * 3 + 1] = tone; colors[i * 3 + 2] = tone;
  }}
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(base), 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  const material = new THREE.PointsMaterial({{ size: 0.16, map: dotTexture(), vertexColors: true,
    transparent: true, opacity: 0.9, depthWrite: false, blending: THREE.AdditiveBlending, sizeAttenuation: true }});
  const points = new THREE.Points(geometry, material);
  scene3.add(points);
  const cumulative = [];
  let acc = 0;
  scenes.forEach((scene) => {{ acc += scene.duration; cumulative.push(acc); }});
  drawThree = (time) => {{
    const t = Math.max(0, Math.min(cumulative[cumulative.length - 1] || 0.001, time));
    let index = 0;
    while (index < cumulative.length - 1 && t >= cumulative[index]) index++;
    const start = index > 0 ? cumulative[index - 1] : 0;
    const duration = scenes[index] ? scenes[index].duration : 1;
    const p = Math.min(1, Math.max(0, (t - start) / Math.max(0.001, duration)));
    const pos = geometry.attributes.position.array;
    for (let i = 0; i < COUNT; i++) {{
      pos[i * 3] = base[i * 3] + Math.sin(t * 0.25 * speed[i] + phase[i]) * 0.45;
      pos[i * 3 + 1] = (((base[i * 3 + 1] + t * 0.22 * speed[i]) + 4) % 8 + 8) % 8 - 4;
      pos[i * 3 + 2] = base[i * 3 + 2] + Math.cos(t * 0.2 * speed[i] + phase[i]) * 0.35;
    }}
    geometry.attributes.position.needsUpdate = true;
    material.color.setHex(PALETTES[index % PALETTES.length]);
    const dir = index % 2 === 0 ? 1 : -1;
    camera.position.x = Math.sin(p * Math.PI) * 0.55 * dir + Math.sin(t * 0.2) * 0.12;
    camera.position.y = Math.cos(p * Math.PI) * 0.18;
    camera.position.z = 6.2 - p * 0.6;
    camera.rotation.z = Math.sin(p * Math.PI) * 0.02 * dir;
    camera.lookAt(0, 0, 0);
    const fade = Math.min(1, p * 7, (1 - p) * 7);
    threeCanvas.style.opacity = (0.18 + 0.42 * fade).toFixed(3);
    renderer.render(scene3, camera);
  }};
  drawThree(0);
}}
window.__timelines = window.__timelines || {{}};
window.__timelines['film'] = tl;
window.__hf_play = () => tl.play();
window.__hf_seek = (t) => {{ tl.seek(t); if (drawThree) drawThree(tl.time()); }};
tl.eventCallback('onUpdate', () => {{ if (drawThree) drawThree(tl.time()); }});
tl.seek(0);
if (drawThree) drawThree(0);
</script>
</body></html>'''
    (project / 'index.html').write_text(html, encoding='utf-8')
    write_json(project / 'scenes.json', scene_refs)
    return project


def _caption(contract) -> str:
    text = contract.narrative_context.split('.')[0]
    return (text[:180] + ('...' if len(text) > 180 else '')).strip()


def render_project(project: Path, output: Path, *, timeout: int = 900) -> dict:
    project = Path(project).resolve()
    output = Path(output).resolve()
    bin_path = _hyperframes_bin()
    env = dict(os.environ)
    env.update({
        'DO_NOT_TRACK': '1', 'HYPERFRAMES_NO_TELEMETRY': '1',
        'HYPERFRAMES_NO_UPDATE_CHECK': '1', 'HYPERFRAMES_NO_AUTO_INSTALL': '1',
        'HYPERFRAMES_NO_OPTIONAL_INSTALL': '1', 'NO_PROXY': 'localhost,127.0.0.1,::1',
    })
    command = [bin_path, 'render', str(project), '--quality', 'looks', '-o', str(output)]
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
