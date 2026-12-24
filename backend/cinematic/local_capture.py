"""Capture the existing baked Canvas rig with a pinned, local HyperFrames runtime."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

from remotion_story_renderer import _browser_executable

RUNTIME = Path(__file__).resolve().parent / 'hyperframes'
HYPERFRAMES = '0.10.68'
GSAP = '3.15.0'


def installation():
    modules = Path(os.getenv('CLIPFORGE_CINEMATIC_NODE_MODULES') or RUNTIME / 'node_modules').resolve()
    browser = _browser_executable()
    if not browser or not all(shutil.which(name) for name in ('node', 'ffmpeg', 'ffprobe')):
        raise RuntimeError('Cinematic memerlukan Node, Chromium, FFmpeg dan FFprobe lokal.')
    for package, version in (('hyperframes', HYPERFRAMES), ('gsap', GSAP)):
        manifest = modules / package / 'package.json'
        if not manifest.is_file() or json.loads(manifest.read_text())['version'] != version:
            raise RuntimeError(f'Runtime lokal {package}@{version} belum tersedia.')
    return modules, browser


def _environment(browser):
    return {
        'PATH': os.environ['PATH'], 'HOME': str(Path.home()), 'LANG': 'C.UTF-8',
        'DO_NOT_TRACK': '1', 'HYPERFRAMES_NO_TELEMETRY': '1',
        'HYPERFRAMES_NO_UPDATE_CHECK': '1', 'HYPERFRAMES_NO_AUTO_INSTALL': '1',
        'HYPERFRAMES_NO_OPTIONAL_INSTALL': '1', 'CLIPFORGE_LOCAL_CHROME': browser,
        'HYPERFRAMES_CHROME_ENV_PASSTHROUGH': 'CLIPFORGE_LOCAL_CHROME',
        'PUPPETEER_EXECUTABLE_PATH': str(RUNTIME / 'chrome-local.sh'),
        'HTTP_PROXY': 'http://127.0.0.1:1', 'HTTPS_PROXY': 'http://127.0.0.1:1',
        'NO_PROXY': 'localhost,127.0.0.1,::1',
    }


def verify_installation():
    modules, browser = installation()
    result = subprocess.run([str(modules / '.bin/hyperframes'), 'doctor', '--json'],
                            cwd=RUNTIME, env=_environment(browser), check=True,
                            capture_output=True, text=True, timeout=30)
    doctor = json.loads(result.stdout)
    if not doctor.get('renderReady'):
        raise RuntimeError('HyperFrames doctor belum siap: ' + result.stdout[-1500:])
    return doctor


def write_composition(folder, size, fps, frames):
    modules, _ = installation()
    shutil.copyfile(modules / 'gsap/dist/gsap.min.js', folder / 'gsap.min.js')
    shutil.copyfile(RUNTIME / 'clock.js', folder / 'clock.js')
    width, height = size
    duration = f'{frames/fps:.9f}'
    (folder / 'index.html').write_text(
        '<!doctype html><html lang="id"><head><meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'self\' \'unsafe-inline\'; style-src \'unsafe-inline\'; '
        'img-src \'self\' data: blob:; connect-src \'self\'">'
        '<style>html,body{margin:0;background:#383952}canvas{display:block}</style></head>'
        f'<body><main data-composition-id="film" data-width="{width}" data-height="{height}" '
        f'data-start="0" data-duration="{duration}" data-fps="{fps}">'
        f'<canvas id="c" width="{width}" height="{height}"></canvas></main>'
        '<script src="film-data.js"></script><script src="gsap.min.js"></script>'
        '<script src="clock.js"></script><script type="module" src="film-stage.mjs"></script>'
        '</body></html>', encoding='utf-8')


def run_process(command, *, cwd, log, check_cancel, timeout, env=None):
    deadline = time.monotonic() + timeout
    with log.open('w', encoding='utf-8') as stream:
        with subprocess.Popen(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                              start_new_session=True) as process:
            try:
                while process.poll() is None:
                    check_cancel()
                    if time.monotonic() > deadline:
                        raise TimeoutError(f'{Path(command[0]).name} melampaui {timeout} detik.')
                    time.sleep(.25)
            except BaseException:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=3)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                raise
    if process.returncode:
        with log.open('rb') as stream:
            stream.seek(max(0, log.stat().st_size - 1800))
            detail = stream.read().decode(errors='replace').strip()
        raise RuntimeError(f'{Path(command[0]).name} gagal ({process.returncode}): {detail}')


def capture(folder, output, *, fps, workers, quality, check_cancel, attempt):
    modules, browser = installation()
    run_process([
        str(modules / '.bin/hyperframes'), 'render', '.', '--output', str(output),
        '--fps', str(fps), '--workers', str(workers), '--quality', quality,
        '--no-browser-gpu', '--no-best-effort', '--refuse-outside-files',
        '--frames-cache-dir', 'off', '--browser-timeout', '30',
    ], cwd=folder, log=folder / f'capture-{attempt}.log', check_cancel=check_cancel,
        timeout=360, env=_environment(browser))
