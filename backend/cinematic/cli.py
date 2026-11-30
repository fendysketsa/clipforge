"""CLI: python -m cinematic.cli generate --topic '...' --out ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .director import MODEL
from .pipeline import generate


def main() -> None:
    parser = argparse.ArgumentParser(description='ClipForge local cinematic animation generator')
    parser.add_argument('command', choices=['generate'])
    parser.add_argument('--topic', required=True, help='Topik bebas dari pengguna')
    parser.add_argument('--out', required=True, help='Folder keluaran')
    parser.add_argument('--mode', default='fast', choices=['fast', 'balanced', 'cinematic'])
    parser.add_argument('--model', default=MODEL)
    parser.add_argument('--no-llm', action='store_true', help='Lewati Ollama; pakai director deterministik')
    args = parser.parse_args()

    def progress(done: int, total: int) -> None:
        print(f'PROGRESS {done}/{total}', flush=True)

    result = generate(args.topic, Path(args.out), mode=args.mode,
                      use_llm=not args.no_llm, model=args.model, progress=progress)
    print(json.dumps(dict(output=result['output'], qc=result['qc'],
                          used_llm=result.get('used_llm')), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Cinematic generation failed: {exc}', file=sys.stderr)
        raise SystemExit(1)
