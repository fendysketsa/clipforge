"""Restore the requested local delivery using installed production tools only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'backend'
FOLDER = BACKEND / 'outputs/pocong-simpul-terakhir-adegan'
sys.path.insert(0, str(BACKEND))
from gpu_lease import generation_gpu
from facebook_visual_quality import unload_models

def scoped(command, log_name, timeout, environment):
    unit = 'clipforge-pocong-' + uuid4().hex
    prefix = ['systemd-run', '--user', '--scope', '--quiet', '--unit=' + unit,
        '-p', 'CPUQuota=200%', '-p', 'CPUWeight=20', '-p', 'IOWeight=20',
        '-p', 'MemoryMax=4G', '-p', 'MemorySwapMax=2G']
    try:
        with (FOLDER / log_name).open('a') as log:
            subprocess.run(prefix + command, cwd=BACKEND, env=environment,
                stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=True)
    except BaseException:
        subprocess.run(['systemctl', '--user', 'stop', unit + '.scope'],
            capture_output=True, timeout=20)
        raise

def cool_down():
    for attempt in range(18):
        temperature = int(subprocess.check_output(['nvidia-smi', '--query-gpu=temperature.gpu',
            '--format=csv,noheader,nounits'], text=True).strip().splitlines()[0])
        if temperature <= 80:
            return
        print('GPU cooling before next render:', temperature, flush=True)
        time.sleep(5)
    raise RuntimeError('GPU has not cooled sufficiently; checkpoints remain preserved.')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['preview', 'render'])
    args = parser.parse_args()
    assert (FOLDER / 'timing.json').is_file() and (FOLDER / 'review.json').is_file()
    blender = BACKEND / 'data/cinematic-runtime/blender-4.2.3-linux-x64/blender'
    worker = BACKEND / 'cinematic/pocong_film_worker.py'
    environment = dict(os.environ, POCONG_RENDER_ENGINE='CYCLES', PYTHONPATH=str(BACKEND))
    guard = Path(__file__).with_name('thermal_guard.py')
    command = [str(blender), '-b', '-t', '2', '--python-exit-code', '1', '-P', str(guard), '-P', str(worker),
        '--', '--folder', str(FOLDER), '--width', '720', '--height', '1280', '--fps', '12']
    if args.phase == 'preview':
        command += ['--previews', '30', '85', '115']
    else:
        accepted = json.loads((FOLDER / 'preview-review.json').read_text())
        assert accepted['accepted_for_full_render'] is True
        assert accepted['worker_sha256'] == hashlib.sha256(worker.read_bytes()).hexdigest()
        for name, digest in accepted['previews'].items():
            assert hashlib.sha256((FOLDER / name).read_bytes()).hexdigest() == digest
    progress_path = FOLDER / 'render-progress.json'
    completed = int(json.loads(progress_path.read_text()).get('completed_chunks', 0)) if progress_path.exists() else 0
    assert 0 <= completed <= 24
    batches = [(0, 24)] if args.phase == 'preview' else [(start, min(start + 2, 24)) for start in range(completed, 24, 2)]
    for start, end in batches:
        print('Waiting for the shared GPU lease; no concurrent generator is started.', flush=True)
        with generation_gpu(timeout=2400):
            unload_models()
            cool_down()
            print('GPU lease acquired. Rendering', args.phase, start, end, 'with bounded CPU/RAM.', flush=True)
            batch_command = command if args.phase == 'preview' else command + ['--start-chunk', str(start), '--end-chunk', str(end)]
            scoped(batch_command, args.phase + '-render.log', 600 if args.phase == 'preview' else 2400, environment)
        if args.phase == 'render':
            # Give queued production/QC callers an opportunity to take the lease.
            time.sleep(3)
    if args.phase == 'render':
        scoped([str(BACKEND / '.venv/bin/python'), '-m', 'cinematic.pocong_demo',
            '--folder', str(FOLDER), '--finish'], 'export.log', 3600, environment)
    receipt = dict(completed_at=datetime.now(timezone.utc).isoformat(), phase=args.phase,
        worker_sha256=hashlib.sha256(worker.read_bytes()).hexdigest(), publication_allowed=False,
        previews={path.name:hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(FOLDER.glob('preview-*.png'))})
    (FOLDER / (args.phase + '-receipt.json')).write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)

if __name__ == '__main__':
    main()
