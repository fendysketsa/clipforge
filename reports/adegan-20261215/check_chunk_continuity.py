"""Check video continuity across the 24 native chunk boundaries.

A chunk that was resumed must join its neighbour without a frame jump, so the
last decoded frame of chunk N is compared with the first decoded frame of
chunk N+1. The mean absolute per-pixel difference is reported; a large value
means the join is discontinuous and needs a re-render of that chunk.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'backend/outputs/pocong-simpul-terakhir-adegan'
CHUNKS = FOLDER / 'render_chunks'


def frame(path, position, out):
    args = ['ffmpeg', '-v', 'error', '-y']
    args += ['-i', str(path)] if position == 'first' else ['-sseof', '-0.2', '-i', str(path)]
    args += ['-vf', 'scale=180:-2', '-frames:v', '1', '-update', '1', str(out)]
    subprocess.run(args, check=True)
    return np.asarray(__import__('PIL.Image', fromlist=['Image']).open(out).convert('L'), dtype=np.float32)


def main():
    tmp = Path('/tmp/opencode/pocong-qc')
    tmp.mkdir(parents=True, exist_ok=True)
    present = sorted(p for p in CHUNKS.glob('*.mp4'))
    report = dict(boundaries=[], missing=[], note='native 12 fps, 5 s chunks')
    worst = 0.0
    for path in present[:-1]:
        following = CHUNKS / f'{int(path.stem) + 1:03}.mp4'
        if not following.exists():
            report['missing'].append(following.name)
            continue
        a = frame(path, 'last', tmp / 'tail.png')
        b = frame(following, 'first', tmp / 'head.png')
        difference = float(np.abs(a - b).mean())
        worst = max(worst, difference)
        report['boundaries'].append(dict(join=f'{path.stem}->{following.stem}',
            mean_abs_difference=round(difference, 3)))
    report['chunks_present'] = len(present)
    report['worst_join'] = round(worst, 3)
    report['passes'] = len(present) == 24 and not report['missing'] and worst < 8.0
    (Path(__file__).parent / 'chunk-continuity.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['passes'] else 1)


if __name__ == '__main__':
    sys.exit(main())
