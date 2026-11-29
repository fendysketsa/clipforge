"""Hours-long loop files are assembled from one reviewed render, stream-copy only."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
import loop_long_export as loop  # noqa: E402


def make_base(path):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=12:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(path)], check=True)


def test_request_bounds_are_explicit():
    assert loop.validate_request(5, 300) is None
    assert loop.validate_request(0.5, 300)
    assert loop.validate_request(13, 300)
    assert loop.validate_request(5, 1)


def test_loop_file_keeps_exact_hours_and_records_honest_limits(tmp_path):
    base = tmp_path / "base.mp4"
    out = tmp_path / "loop.mp4"
    make_base(base)
    record = loop.build_loop_video(base, out, hours=1, segment_seconds=5,
                                   hour_block_seconds=6)
    assert record["long_format"] == "loop"
    assert abs(record["actual_duration_seconds"] - 3600) <= 36
    assert record["loop_hours"] == 1
    assert record["upload_platforms"] == ["youtube"]
    assert record["views_guaranteed"] is False
    assert record["monetization_guaranteed"] is False
    sidecar = loop.write_sidecar(out, record)
    assert '"long_format": "loop"' in sidecar.read_text()


def test_oversized_loop_is_explicitly_blocked_from_browser_upload(tmp_path):
    base = tmp_path / "base.mp4"
    out = tmp_path / "loop.mp4"
    make_base(base)
    record = loop.build_loop_video(base, out, hours=1, segment_seconds=5,
                                   hour_block_seconds=6, max_upload_bytes=1024)
    assert record["upload_block_reason"] and "batas upload" in record["upload_block_reason"]
