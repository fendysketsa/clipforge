"""QC file akhir, termasuk timing tutur dan frame yang terdekode."""

import hashlib
import json
import subprocess

import cv2
import numpy as np

from film import score
from render import HEIGHT, MASTER, WIDTH
from story import DURATION, FPS, OUT


def verify():
    rows, _, _ = score()
    meta = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,nb_frames,duration,avg_frame_rate,channels,sample_rate",
                "-of",
                "json",
                str(MASTER),
            ]
        )
    )
    video, audio = meta["streams"]
    assert video["codec_name"] == "h264" and (video["width"], video["height"]) == (WIDTH, HEIGHT)
    assert video["avg_frame_rate"] == f"{FPS}/1"
    assert float(video["duration"]) == float(audio["duration"]) == DURATION
    assert audio["channels"] == 2 and audio["sample_rate"] == "48000"
    pcm = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(MASTER), "-vn", "-ac", "1", "-f", "f32le", "pipe:1"]
        ),
        dtype="<f4",
    )
    last = 0
    speech = []
    for row in rows:
        assert last <= row["start"] < row["end"] < DURATION
        last = row["end"]
        block = pcm[round(48000 * row["start"]) : round(48000 * last)]
        speech.append(float(20 * np.log10(np.sqrt(np.mean(block * block)))))
    assert min(speech) > -34
    cap = cv2.VideoCapture(str(MASTER))
    prev = None
    minimum = 255
    duplicates = 0
    count = 0
    samples = []
    moments = [1.4, 5.7, 9.1, 14.1, 16.5, 22.9, 27.2, 34.5, 39.7, 47.5, 51.2, 57.5]
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if count in [round(t * FPS) for t in moments]:
            samples.append(cv2.resize(img, (512, 288), interpolation=cv2.INTER_AREA))
        # Exclude captions so a subtitle change cannot mask a static picture.
        gray = cv2.cvtColor(img[:900:4, ::4], cv2.COLOR_BGR2GRAY)
        if prev is not None:
            duplicates += int(np.array_equal(prev, gray))
        minimum = min(minimum, float(gray.mean()))
        count += 1
        prev = gray
    cap.release()
    assert count == int(video["nb_frames"]) == DURATION * FPS and not duplicates and minimum > 20
    sheet = np.vstack([np.hstack(samples[i : i + 3]) for i in range(0, len(samples), 3)])
    cv2.imwrite(str(OUT / "cuplikan.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 93])
    with MASTER.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    meta.update(
        sha256=sha,
        frames=count,
        adjacent_identical_samples=duplicates,
        min_frame_luma=minimum,
        lines=len(rows),
        min_line_rms_dbfs=min(speech),
        last_line_end=last,
        publication_allowed=False,
    )
    report = json.dumps(meta, indent=2)
    (OUT / "qc.json").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    verify()
