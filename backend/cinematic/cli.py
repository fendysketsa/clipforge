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
    parser.add_argument('command', choices=['generate','acceptance'])
    parser.add_argument('--topic', help='Topik bebas dari pengguna')
    parser.add_argument('--out', required=True, help='Folder keluaran')
    parser.add_argument('--mode', default='cinematic', choices=['fast', 'balanced', 'cinematic'])
    parser.add_argument('--model', default=MODEL)
    parser.add_argument('--no-llm', action='store_true', help='Lewati Ollama; pakai director deterministik')
    parser.add_argument('--tts-provider', choices=['edge', 'espeak'],
                        help='espeak: suara Indonesia offline; edge: suara neural online')
    parser.add_argument('--fps',type=int,default=12)
    parser.add_argument('--width',type=int,default=540)
    parser.add_argument('--height',type=int,default=960)
    args = parser.parse_args()
    if args.command == 'acceptance':
        from .acceptance import run_acceptance
        report=run_acceptance(Path(args.out),fps=args.fps,width=args.width,height=args.height)
        print(json.dumps(report,indent=2))
        return
    if not args.topic:
        parser.error('--topic is required for generate')

    def progress(done: int, total: int) -> None:
        print(f'PROGRESS {done}/{total}', flush=True)

    result = generate(args.topic, Path(args.out), mode=args.mode,
                      use_llm=not args.no_llm, model=args.model, progress=progress,
                      tts=args.tts_provider)
    print(json.dumps(dict(output=result['output'], qc=result['qc'],
                          used_llm=result.get('used_llm')), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Cinematic generation failed: {exc}', file=sys.stderr)
        raise SystemExit(1)
