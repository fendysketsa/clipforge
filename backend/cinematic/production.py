"""Blender production backend with portable evidence and explicit visual holds."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLENDER_VERSION = '4.2.3'
VISUAL_FILES = ('blender_worker.py', 'motion3d.py', 'assets/studio.json')


def source_identity() -> str:
    """Hash the actual Blender render dependencies, including the pinned engine.

    Application/orchestration changes are independently verified by the full
    image manifest. They do not require rendering identical pixels again.
    """
    digest = hashlib.sha256(f'Blender {BLENDER_VERSION} / CYCLES'.encode())
    for relative in VISUAL_FILES:
        digest.update(relative.encode())
        digest.update((HERE / relative).read_bytes())
    return digest.hexdigest()


def blender_binary() -> str:
    binary = os.environ.get('CINEMATIC_BLENDER_BIN') or shutil.which('blender')
    if not binary or not Path(binary).is_file():
        raise RuntimeError('Blender production backend is unavailable; rebuild with the standard Compose command. No primitive fallback.')
    return binary


def verify_backend() -> dict:
    result = subprocess.run(
        [blender_binary(), '--background', '--factory-startup', '--python-exit-code', '1',
         '--python', str(HERE / 'blender_worker.py'), '--', '--check'],
        capture_output=True, text=True, timeout=60, check=True)
    if f'CLIPFORGE_BLENDER_READY {BLENDER_VERSION}' not in result.stdout:
        raise RuntimeError(f'The audited Blender {BLENDER_VERSION} backend did not confirm readiness')
    return {'backend': 'blender', 'version': BLENDER_VERSION, 'source_identity': source_identity()}


def default_acceptance_report() -> Path:
    explicit = os.environ.get('CINEMATIC_ACCEPTANCE_REPORT')
    if explicit:
        return Path(explicit)
    persisted = HERE.parent / 'data/cinematic/acceptance.json'
    # An operator's existing hold wins, including a stale/failed report. Never
    # replace it with an image default during deployment.
    if persisted.is_file():
        return persisted
    return HERE / 'assets/acceptance/manifest.json'


def render_job(job: dict, work: Path, *, progress=None) -> Path:
    identity = source_identity()
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    frame_dir = work / 'frames'
    if frame_dir.exists() and any(frame_dir.iterdir()):
        raise RuntimeError('Render workspace already contains frames; choose a new work directory')
    payload = {**job, 'source_identity': identity, 'frames': str(frame_dir),
               'telemetry': str(work / 'telemetry.json')}
    bible = json.loads((HERE / 'assets/studio.json').read_text())
    bible['cast'] = job['characters']
    (work / 'visual-bible.json').write_text(json.dumps(bible, indent=2))
    (work / 'job.json').write_text(json.dumps(payload, indent=2))
    command = [blender_binary(), '--background', '--factory-startup', '--threads', '4',
               '--python-exit-code', '1', '--python', str(HERE / 'blender_worker.py'),
               '--', '--job', str(work / 'job.json')]
    with (work / 'blender.log').open('w') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=7200)
    if source_identity() != identity:
        raise RuntimeError('Visual source changed during render; discard stale acceptance evidence')
    count = sum(round(shot['duration'] * job['fps']) for shot in job['shots'])
    if len(list(frame_dir.glob('*.png'))) != count:
        raise RuntimeError('Blender frame count differs from the compiled timeline')
    output = work / 'silent.mp4'
    subprocess.run(
        ['ffmpeg', '-y', '-v', 'error', '-framerate', str(job['fps']),
         '-i', str(frame_dir / '%06d.png'), '-frames:v', str(count), '-c:v', 'libx264',
         '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output)], check=True)
    return output


def _evidence(path: Path, *, require_visual_review: bool) -> dict:
    path = Path(path)
    if not path.is_file():
        raise RuntimeError('Production held: rendered acceptance tests A–F have not passed for this source')
    report = json.loads(path.read_text())
    if not report.get('passed') or report.get('source_identity') != source_identity():
        raise RuntimeError('Production held: acceptance evidence is stale or failed')
    if require_visual_review and (report.get('visual_review') != 'reviewed' or not report.get('visual_passed')):
        raise RuntimeError('Production held: rendered art and motion review has not passed')
    tests = report.get('tests', {})
    if set(tests) != set('ABCDEF') or not all(item.get('passed') for item in tests.values()):
        raise RuntimeError('Production held: all six rendered acceptance tests are required')
    for item in tests.values():
        artifact = Path(item['output'])
        if not artifact.is_absolute():
            artifact = path.parent / artifact
        video = item.get('video', {})
        if video.get('fps', 0) < 12 or video.get('decoded_frames', 0) < 5 * video['fps']:
            raise RuntimeError('Production held: acceptance clip is shorter than five seconds or undersampled')
        if not artifact.is_file() or hashlib.sha256(artifact.read_bytes()).hexdigest() != item.get('sha256'):
            raise RuntimeError('Production held: acceptance video is missing or changed')
    return report


def acceptance_gate(path: Path) -> dict:
    return _evidence(path, require_visual_review=True)


def verify_packaged_evidence() -> dict:
    """Build/startup validates installed evidence even while art remains held."""
    return _evidence(HERE / 'assets/acceptance/manifest.json', require_visual_review=False)
