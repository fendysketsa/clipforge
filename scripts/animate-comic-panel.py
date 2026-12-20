#!/usr/bin/env python3
"""Animate one illustrated panel into a narrated MP4.

Example:
    python scripts/animate-comic-panel.py panel.png "Ayo sinau basa Jawa." out.mp4 \
        --voice jv-ID-DimasNeural --caption-position top --mouth 360,612,95,62 \
        --music backend/assets/background_music/happy-moments.ogg
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))

import comic_motion  # noqa: E402
import edge_tts  # noqa: E402


def narrate(text: str, voice: str, path: Path) -> None:
    async def run() -> None:
        await edge_tts.Communicate(text, voice, rate='+4%').save(str(path))

    asyncio.run(run())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('image', type=Path)
    parser.add_argument('text')
    parser.add_argument('output', type=Path)
    parser.add_argument('--audio', type=Path, help='use an existing narration instead of TTS')
    parser.add_argument('--voice', default='id-ID-ArdiNeural')
    parser.add_argument('--caption-position', choices=('top', 'bottom'), default='bottom')
    parser.add_argument('--size', default='720x1280', help='WIDTHxHEIGHT')
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--mouth', help='x,y,rx,ry of the speaking region')
    parser.add_argument('--music', type=Path)
    parser.add_argument('--music-volume', type=float, default=.08)
    args = parser.parse_args()

    if not args.image.is_file():
        parser.error(f'gambar tidak ditemukan: {args.image}')
    width, height = (int(value) for value in args.size.lower().split('x'))
    audio = args.audio or args.output.with_suffix('.wav')
    if args.audio is None:
        narrate(args.text, args.voice, audio)

    regions = (lambda _fraction, _envelope: ())
    if args.mouth:
        try:
            cx, cy, rx, ry = (int(value) for value in args.mouth.split(','))
        except ValueError:
            parser.error('--mouth harus x,y,rx,ry')
        regions = lambda _fraction, envelope, box=(cx, cy, rx, ry): (
            comic_motion.Region(box[:2], box[2:], dy=7.0 * envelope),)

    extras = [(args.music, 0.0, args.music_volume)] if args.music else []
    result = comic_motion.animate(
        args.image, audio, args.output, caption=args.text,
        caption_position=args.caption_position, regions=regions,
        size=(width, height), fps=args.fps, extra_audio=extras)
    print(result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
