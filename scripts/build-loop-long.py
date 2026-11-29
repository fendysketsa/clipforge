#!/usr/bin/env python3
"""Build an hours-long loop video from one reviewed local render.

Usage: python scripts/build-loop-long.py BASE.mp4 OUT.mp4 --hours 5 --segment 300 \
       [--source-url URL --rights-evidence TEXT --channel NAME]
Any channel is allowed when rights and ambient suitability are documented.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import loop_long_export as loop  # noqa: E402
import loop_source  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--hours", type=float, default=float(os.environ.get(
        "AUTO_VIRAL_LOOP_LONG_HOURS", "5")))
    parser.add_argument("--segment", type=float, default=float(os.environ.get(
        "AUTO_VIRAL_LOOP_SEGMENT_SECONDS", "300")))
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG_BINARY", "ffmpeg"))
    parser.add_argument("--ffprobe", default=os.environ.get("FFPROBE_BINARY", "ffprobe"))
    parser.add_argument("--source-url", default="")
    parser.add_argument("--rights-evidence", default=os.environ.get("LOOP_RIGHTS_EVIDENCE", ""))
    parser.add_argument("--channel", default="")
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    source_info = dict(url=args.source_url, channel=args.channel, title=args.title,
                       rights_evidence=args.rights_evidence, observed_at="")
    if args.source_url:
        reason = loop_source.source_rejection_reason(source_info)
        if reason:
            raise SystemExit(f"Sumber ditolak: {reason}")
    record = loop.build_loop_video(
        args.base, args.output, hours=args.hours,
        segment_seconds=args.segment, ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
    if args.source_url:
        record["source"] = loop_source.source_summary(source_info)
    path = loop.write_sidecar(args.output, record)
    print(json.dumps({**record, "sidecar": str(path)}, ensure_ascii=False))
    return 1 if record.get("upload_block_reason") else 0


if __name__ == "__main__":
    raise SystemExit(main())
