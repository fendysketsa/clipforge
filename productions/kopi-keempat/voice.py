"""Performa suara dan efek di warung, tanpa jaringan."""

import json
import subprocess

import numpy as np
from scipy.io.wavfile import write

import pocket
from story import DURATION, LINES, OUT, H

RATE = 48000


def speak():
    pocket.generate()
    clips = []
    for _, actor, text in LINES:
        pitch, tempo = (0.919, 0.866) if actor == H else (1.016, 0.84)
        audio = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(pocket.recording(actor, text)),
                "-af",
                f"asetrate={round(pocket.RATE * pitch)},aresample={RATE},atempo={tempo}",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        clips.append(np.frombuffer(audio, dtype="<f4").copy())
    return clips


def mix(destination=OUT):
    from scipy.signal import butter, sosfilt

    clips = speak()
    size = RATE * DURATION
    gap_scale = (size - sum(map(len, clips)) - int(1.45 * RATE)) / RATE / sum(line[0] for line in LINES)
    if gap_scale < 0.95:
        raise ValueError("Dialog terlalu panjang untuk diputar utuh.")
    stereo = np.zeros((size, 2), np.float32)
    rng = np.random.default_rng(22)

    def place(when, sound, pan=0):
        start = round(when * RATE)
        stereo[start : start + len(sound)] += sound[:, None] * np.array([1 - pan, 1 + pan])

    def time(length):
        return np.arange(round(length * RATE)) / RATE

    def noise(t, lo, hi):
        raw = rng.normal(size=len(t))
        signal = sosfilt(butter(2, [lo, hi], fs=RATE, btype="bandpass", output="sos"), raw)
        return signal / signal.std()

    # Breeze, distant small birds, insects, passing motor.
    t = time(DURATION)
    for side in (-0.6, 0.6):
        place(0, noise(t, 140, 1850) * (0.0018 + 0.0006 * np.sin(1.7 * t + side)), side)
        place(0, noise(t, 5800, 7350) * 0.00034 * (1 + 0.45 * np.sin(43 * t)), side)
    for start in (0.25, 5.85, 12.2, 22.3, 27.4, 34.6, 40, 52, 58.7):
        pan = rng.uniform(-0.6, 0.6)
        for j in range(3):
            t = time(rng.uniform(0.09, 0.24))
            f = rng.uniform(2100, 3000) + 550 * np.sin(23 * t + j * 2)
            place(
                start + j * 0.28,
                0.009 * np.sin(np.pi * t / t[-1]) ** 2 * np.sin(np.cumsum(f) * 2 * np.pi / RATE),
                pan,
            )
    t = time(7)
    phase = 2 * np.pi * (115 * t - 2.6 * t * t + 0.35 * np.sin(5 * t))
    place(
        22,
        (0.008 * np.sin(phase) + 0.006 * np.sin(phase * 2) + 0.003 * noise(t, 90, 900))
        * np.sin(t * np.pi / 7) ** 4,
        -0.28,
    )

    lines = []
    cursor = 0
    for (pause, actor, text), x in zip(LINES, clips, strict=True):
        cursor += round(pause * gap_scale * RATE)
        x = sosfilt(butter(2, 72, fs=RATE, btype="highpass", output="sos"), x)
        x = 0.76 * np.tanh(x * 0.17 / np.sqrt(np.mean(x * x)))
        x[:500] *= np.linspace(0, 1, 500)
        x[-500:] *= np.linspace(1, 0, 500)
        pan = -0.085 if actor == H else 0.085
        begin = cursor / RATE
        place(begin, x, pan)
        place(begin + 0.053, x * 0.038, -pan)
        cursor += len(x)
        lines.append({"start": begin, "end": cursor / RATE, "actor": actor, "text": text})
        print(len(lines) - 1, round(begin, 2), round(cursor / RATE, 2), text)
    a = [row["start"] for row in lines]

    def tap(when, pan, mug=False):
        t = time(0.46)
        hit = np.exp(-t * 93) * (0.097 * noise(t, 100, 1800) + 0.16 * np.sin(t * 840))
        if mug:
            hit += np.exp(-t * 14) * (0.076 * np.sin(t * 12800) + 0.039 * np.sin(t * 21600))
        place(when, hit, pan)

    tap(0.29, -0.22, True)
    tap(a[16] - 0.32, 0.23)
    for j in range(2):
        t = time(0.215)
        place(
            a[7] - 0.48 + j * 0.26,
            0.07
            * np.sin(np.pi * t / t[-1]) ** 0.55
            * (np.sin(t * 1020) + 0.55 * np.sin(t * 2040) + 0.08 * noise(t, 300, 800)),
            0.25,
        )
    for offset in (0.12, 0.43, 0.81):
        tap(a[9] + offset, 0.28)
    for start in (a[16] - 0.65, a[16] + 0.4, a[24] - 0.63):
        t = time(0.55)
        place(start, 0.009 * noise(t, 170, 1800) * np.sin(np.pi * t / t[-1]) ** 2, 0.19)
    # Small rattles of the basket, spokes and freewheel on the cutaway.
    for offset in np.arange(0, a[23] - a[21], 0.082):
        t = time(0.078)
        place(
            a[21] + offset,
            (0.018 + 0.007 * np.sin(offset * 13)) * noise(t, 1350, 5600) * np.exp(-t * 103),
            0.08,
        )
    tap(a[26] + 1.82, -0.19, True)
    assert np.max(abs(stereo)) < 1
    write(destination / "mix.wav", RATE, (stereo * 32767).astype(np.int16))
    (destination / "timeline.json").write_text(json.dumps(lines, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    mix()
