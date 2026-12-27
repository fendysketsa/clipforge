"""Local resource detection and conservative policies for a 4 GiB RTX 3050 laptop."""
from __future__ import annotations

from contextlib import contextmanager
import csv
import hashlib
import json
from pathlib import Path
import os
import shutil
import subprocess
import time

from gpu_lease import generation_gpu

MIB = 1024 ** 2


def vram_mib() -> int:
    try:
        row = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
            timeout=3, stderr=subprocess.DEVNULL, text=True).splitlines()[0]
        return max(0, int(float(row)))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return 0


def ram_available_mib() -> int:
    try:
        info = dict(line.partition(': ')[::2] for line in Path('/proc/meminfo').read_text().splitlines())
        return int(info['MemAvailable'].split()[0]) // 1024
    except (OSError, KeyError, ValueError):
        return 0


def hardware() -> dict:
    gpus = []
    try:
        output = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=name,memory.total,memory.free', '--format=csv,noheader,nounits'],
            timeout=3, stderr=subprocess.DEVNULL, text=True)
        for row in csv.reader(output.splitlines(), skipinitialspace=True):
            if len(row) == 3:
                gpus.append(dict(name=row[0].strip(), total_mib=int(float(row[1])), free_mib=int(float(row[2]))))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return dict(gpus=gpus, vram_free_mib=vram_mib(), ram_available_mib=ram_available_mib(),
                ram_total_mib=_ram_total(), disk_free_gib=round(shutil.disk_usage(Path.cwd()).free / 1024 ** 3, 1),
                cpu_threads=os.cpu_count() or 1,
                ffmpeg=bool(shutil.which('ffmpeg') and shutil.which('ffprobe')))


def _ram_total_mib() -> int:
    try:
        info = dict(line.partition(': ')[::2] for line in Path('/proc/meminfo').read_text().splitlines())
        return int(info['MemTotal'].split()[0]) // 1024
    except (OSError, KeyError, ValueError):
        return 0


def generation_size(aspect: str = '16:9', vram: int | None = None) -> tuple[int, int]:
    """Pick a low-res generation size that fits actual VRAM; upscale only later."""
    free = vram_mib() if vram is None else vram
    if free and free < 5000:
        base = 512
    elif free and free < 8000:
        base = 640
    else:
        base = 768
    if aspect == '9:16':
        return (base, round(base * 16 / 9 / 2) * 2)
    if aspect == '1:1':
        return (base, base)
    return (round(base * 16 / 9 / 2) * 2, base)


@contextmanager
def single_diffusion_job(timeout: int = 1800):
    """Only one diffusion generation may run at a time on this machine."""
    with generation_gpu(timeout=timeout):
        yield


def wait_for_gpu_idle(timeout: int = 60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            output = subprocess.check_output(
                ['nvidia-smi', '--query-compute-apps=pid,process_name', '--format=csv,noheader'],
                timeout=3, stderr=subprocess.DEVNULL, text=True).strip()
            if not output:
                return True
        except (OSError, subprocess.SubprocessError):
            return True
        time.sleep(1)
    return False


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def sha256_json(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def cached_json(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def write_json(path: Path, value) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return path
