"""Free local animation: SDXL/ControlNet -> Wan VACE -> conservative OpenCV finish.

No paid endpoint, token or remote inference provider. Model assets are downloaded
from a fixed public allowlist on first neural use and cached on the data volume.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MODELS = {
    'sdxl': 'stabilityai/stable-diffusion-xl-base-1.0',
    'controlnet': 'diffusers/controlnet-canny-sdxl-1.0',
    'wan': 'Wan-AI/Wan2.1-VACE-1.3B-diffusers',
}
FPS = 16


def file_hash(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def data_dir() -> Path:
    return Path(os.environ.get('FREE_ANIMATION_DATA_DIR', str(ROOT / 'data/free-animation')))


def python_binary() -> str:
    return os.environ.get('FREE_ANIMATION_PYTHON', sys.executable)


def worker_command(*args: str) -> list[str]:
    return [python_binary(), str(ROOT / 'free_animation_worker.py'), *args]


def capabilities() -> dict:
    """Probe libraries/GPU, not model download or artistic acceptance."""
    import cv2
    result = {'version': 1, 'billing': 'local_only_no_paid_api',
              'opencv_ready': all(hasattr(cv2, name) for name in ('stylization', 'edgePreservingFilter')),
              'models': dict(MODELS), 'neural_ready': False, 'cuda_available': False,
              'checkpoint_policy': 'public_allowlist_download_on_first_neural_request',
              'publication_allowed': False}
    result['model_snapshots_present'] = {
        name: any((data_dir() / 'models' / ('models--' + model.replace('/', '--')) / 'snapshots').glob('*/model_index.json'))
        if name != 'controlnet' else any((data_dir() / 'models' / ('models--' + model.replace('/', '--')) / 'snapshots').glob('*/config.json'))
        for name, model in MODELS.items()}
    result['readiness_scope'] = 'library_and_gpu_probe_only; checkpoint files are validated at load time'
    try:
        probe = subprocess.run(worker_command('--check'), capture_output=True, text=True, timeout=45)
        if probe.returncode:
            result['reason'] = 'Neural worker dependencies unavailable; rebuild using the standard Compose command'
        else:
            detail = json.loads(probe.stdout.strip().splitlines()[-1])
            result.update(detail)
            result['neural_ready'] = bool(detail.get('cuda_available') and detail.get('dependencies_ready') and detail.get('resource_ready'))
            if not result['neural_ready']:
                result['reason'] = ('CUDA GPU unavailable; OpenCV remains usable on CPU' if not detail.get('cuda_available')
                                    else 'Insufficient free local resources: neural loading requires 12 GiB available RAM and 2 GiB free VRAM; OpenCV remains usable')
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        result['reason'] = 'Neural worker probe failed; no neural inference has been confirmed'
    return result


def verify_installation() -> dict:
    """Build/startup check: CPU filter executes; neural imports must work in image."""
    import cv2
    import numpy as np
    frame = np.full((32, 32, 3), 128, dtype=np.uint8)
    if finish_frame(frame).shape != frame.shape:
        raise RuntimeError('OpenCV animation finish failed')
    result = subprocess.run(worker_command('--check'), capture_output=True, text=True, timeout=60, check=True)
    detail = json.loads(result.stdout.strip().splitlines()[-1])
    if not detail.get('dependencies_ready'):
        raise RuntimeError('Free animation worker dependencies missing')
    return detail  # A build need not have GPU access or download model weights.


@contextmanager
def inference_lock():
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / 'inference.lock').open('a') as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Another free-animation render owns the GPU; retry after it finishes') from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def finish_frame(frame):
    """Mild edge-preserving finish; no warp, quantization, or temporal blending."""
    import cv2
    import numpy as np
    smooth = cv2.edgePreservingFilter(frame, flags=1, sigma_s=30, sigma_r=0.15)
    return np.clip(frame.astype(np.float32) * .75 + smooth.astype(np.float32) * .25, 0, 255).astype('uint8')


def _probe(path: Path) -> dict:
    return json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)], timeout=30))


def finish_video(source: Path, output: Path, *, seconds: float | None = None) -> dict:
    """Encode every frame and mux the original optional audio. Never overwrite input."""
    import cv2
    import numpy as np
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or output.exists():
        raise ValueError('Choose a new output path; input media is protected')
    info = _probe(source)
    stream = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    if not stream:
        raise ValueError('Input has no video stream')
    numerator, denominator = map(int, stream['avg_frame_rate'].split('/'))
    fps = numerator / denominator if denominator else 0
    width, height = stream['width'], stream['height']
    if not 0 < fps <= 120 or width % 2 or height % 2:
        raise ValueError('Video requires a valid frame rate and even dimensions')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.opencv-', dir=output.parent) as directory:
        silent = Path(directory) / 'silent.mp4'
        process = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
                                    '-s', f'{width}x{height}', '-r', stream['avg_frame_rate'], '-i', '-', '-an',
                                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', str(silent)],
                                   stdin=subprocess.PIPE)
        cap = cv2.VideoCapture(str(source))
        count, minimum_mean = 0, 255.
        limit = math.ceil(seconds * fps) if seconds is not None else None
        try:
            while limit is None or count < limit:
                ok, frame = cap.read()
                if not ok:
                    break
                frame = finish_frame(frame)
                minimum_mean = min(minimum_mean, float(np.mean(frame)))
                process.stdin.write(frame.tobytes())
                count += 1
            process.stdin.close()
            if process.wait(timeout=60) or count == 0:
                raise RuntimeError('OpenCV video encode failed or input was empty')
        finally:
            cap.release()
            if process.poll() is None:
                process.kill()
                process.wait()
        final = Path(directory) / 'final.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(silent), '-i', str(source),
                        '-map', '0:v:0', '-map', '1:a?', '-c:v', 'copy', '-c:a', 'aac',
                        '-t', str(count / fps), '-movflags', '+faststart', str(final)], check=True, timeout=120)
        # Decode the encoded result rather than counting only submitted frames.
        verify = cv2.VideoCapture(str(final)); decoded = 0
        try:
            while True:
                ok, _ = verify.read()
                if not ok:
                    break
                decoded += 1
        finally:
            verify.release()
        if decoded != count:
            raise RuntimeError('Finished video frame count differs from input timeline')
        os.replace(final, output)
    return {'frames': count, 'decoded_frames': decoded, 'fps': fps, 'width': width, 'height': height,
            'duration': count / fps, 'minimum_input_frame_mean': minimum_mean,
            'source_audio_present': any(s['codec_type'] == 'audio' for s in info['streams']),
            'sha256': file_hash(output)}


def run(source: Path, output_dir: Path, *, prompt: str = '', mode: str = 'hybrid',
        seconds: float = 3., seed: int = 42) -> dict:
    """Explicit bounded experiment. Missing neural stages stop, never fall back."""
    source, output_dir = Path(source).resolve(), Path(output_dir).resolve()
    if mode not in {'opencv', 'hybrid'} or not 1 <= seconds <= 5:
        raise ValueError('Use opencv or hybrid with a duration from 1 to 5 seconds')
    if not source.is_file():
        raise ValueError('Source media does not exist')
    if source == output_dir or output_dir in source.parents:
        raise ValueError('Output must not contain the source media')
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError('Output directory must be new or empty')
    if mode == 'hybrid' and not prompt.strip():
        raise ValueError('Hybrid animation requires a visual/action prompt')
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt = {'version': 1, 'status': 'running', 'mode': mode, 'billing': 'local_only_no_paid_api',
               'source': str(source), 'source_sha256': file_hash(source),
               'prompt': prompt, 'seed': seed, 'seconds_requested': seconds, 'stages': [],
               'publication_allowed': False, 'review_required': True}
    receipt_path = output_dir / 'receipt.json'
    def save():
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    save()
    try:
        with inference_lock():
            active_source = source
            if mode == 'hybrid':
                readiness = capabilities()
                if not readiness['neural_ready']:
                    raise RuntimeError(readiness.get('reason', 'Neural worker not ready'))
                request = {'source': str(source), 'output_dir': str(output_dir), 'prompt': prompt,
                           'seconds': seconds, 'seed': seed, 'cache_dir': str(data_dir() / 'models')}
                request_path = output_dir / 'request.json'
                request_path.write_text(json.dumps(request))
                with (output_dir / 'worker.log').open('w') as log:
                    subprocess.run(worker_command('--request', str(request_path)), check=True,
                                   stdout=log, stderr=subprocess.STDOUT, timeout=7200)
                stages = json.loads((output_dir / 'neural-stages.json').read_text())
                if [s['engine'] for s in stages] != ['sdxl_controlnet', 'wan_vace']:
                    raise RuntimeError('Neural stage evidence missing or incomplete')
                receipt['stages'].extend(stages)
                active_source = output_dir / 'wan.mp4'
            final = output_dir / 'final.mp4'
            evidence = finish_video(active_source, final, seconds=seconds if mode == 'opencv' else None)
            # Preserve original video audio after neural generation (which emits silent frames).
            if mode == 'hybrid' and any(s['codec_type'] == 'audio' for s in _probe(source)['streams']):
                with_audio = output_dir / 'with-audio.mp4'
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(final), '-i', str(source),
                                '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac',
                                '-t', str(evidence['duration']), '-movflags', '+faststart', str(with_audio)], check=True, timeout=120)
                os.replace(with_audio, final)
                evidence['source_audio_present'] = True
                evidence['sha256'] = file_hash(final)
            receipt['stages'].append({'engine': 'opencv', 'evidence': evidence})
            receipt.update(status='completed', output=str(final))
    except Exception as exc:
        receipt.update(status='failed', error=str(exc))
        save()
        raise
    save()
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Local free animation; no paid providers')
    parser.add_argument('--status', action='store_true')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--mode', choices=['opencv', 'hybrid'], default='hybrid')
    parser.add_argument('--prompt', default='')
    parser.add_argument('--seconds', type=float, default=3.)
    args = parser.parse_args()
    if args.status:
        print(json.dumps(capabilities(), indent=2))
    elif args.source and args.out:
        print(json.dumps(run(args.source, args.out, prompt=args.prompt, mode=args.mode, seconds=args.seconds), indent=2))
    else:
        parser.error('--source and --out are required')
