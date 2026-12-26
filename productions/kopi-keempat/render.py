"""Encode independent GOPs, then join in frame order with the same master audio."""

import argparse
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from film import frame, score
from story import DURATION, FPS, OUT
from village import counter, landscape, plate, stall

WIDTH = 1920
HEIGHT = WIDTH * 9 // 16
MASTER = OUT / "Kopi-Keempat.mp4"


def segment(job, *, natural=False, encoder="libx264"):
    name, start, end = job
    codec = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "18", "-b:v", "0"] if (
        encoder == "h264_nvenc") else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16"]
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr0",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-vf",
        "scale=out_color_matrix=bt709:flags=bicubic,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-an",
        *codec,
        "-threads",
        "2",
        str(name),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for index in range(start, end):
            surface = frame(index / FPS, WIDTH, natural=natural)
            encoder.stdin.write(surface.get_data())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError(f"Encode gagal mulai frame {start}")
    return name.name


def render(master=None):
    score()
    master = MASTER if master is None else master
    for draw in (landscape, stall, counter):
        plate(draw)
    with TemporaryDirectory(dir=OUT) as path:
        work = Path(path)
        step = 3 * FPS
        jobs = [
            (work / f"{start}.mp4", start, min(start + step, FPS * DURATION))
            for start in range(0, FPS * DURATION, step)
        ]
        with (
            ProcessPoolExecutor(max_workers=min(5, len(os.sched_getaffinity(0)))) as pool,
            (work / "cuts.txt").open("w") as f,
        ):
            for name in pool.map(segment, jobs):
                print(f"file '{name}'", file=f)
                print(name, flush=True)
        temp = work / "result.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "concat",
                "-i",
                str(work / "cuts.txt"),
                "-i",
                str(OUT / "mix.wav"),
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c:v",
                "copy",
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=9",
                "-ar",
                "48000",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-metadata",
                "title=Kopi Keempat",
                "-movflags",
                "+faststart",
                str(temp),
            ],
            check=True,
        )
        temp.replace(master)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render lokal Kopi Keempat.")
    parser.add_argument("--v5", action="store_true", help="Gunakan pipeline animasi sinematik V5.")
    parser.add_argument("--shot", metavar="SHOT", help="Render ulang shot V5 ini dari cache master.")
    parser.add_argument("--encoder", choices=("auto", "cpu", "gpu"), default="auto")
    if (args := parser.parse_args()).v5:
        from delivery import run
        run(args.encoder, args.shot)
    else:
        if args.shot or args.encoder != "auto":
            parser.error("--shot/--encoder memerlukan --v5.")
        render()
