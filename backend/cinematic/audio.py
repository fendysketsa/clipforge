"""Local-first audio: narration, synthesized foley, ambient pad, ducking, subtitles timing."""
from __future__ import annotations

import asyncio
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

from .schema import Storyboard

RATE = 44100
VOICE = 'id-ID-ArdiNeural'


def _decode(path: Path) -> np.ndarray:
    result = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 's16le',
                            '-ar', str(RATE), '-ac', '1', '-'], capture_output=True, check=True)
    return np.frombuffer(result.stdout, dtype='<i2').astype(np.float32) / 32768.0


def _tone(freq: float, seconds: float, gain: float = 0.5, decay: float = 3.0,
          harmonics: tuple[float, ...] = (1.0,)) -> np.ndarray:
    t = np.linspace(0, seconds, int(RATE * seconds), endpoint=False)
    signal = np.zeros_like(t)
    for harmonic in harmonics:
        signal += np.sin(2 * math.pi * freq * harmonic * t) / harmonic
    return signal * gain * np.exp(-decay * t)


def _noise(seconds: float, gain: float = 0.3, decay: float = 6.0) -> np.ndarray:
    rng = np.random.default_rng(7)
    t = np.linspace(0, seconds, int(RATE * seconds), endpoint=False)
    return rng.normal(0, 1, len(t)).astype(np.float32) * gain * np.exp(-decay * t)


def foley(text: str, seconds: float) -> np.ndarray:
    out = np.zeros(int(RATE * seconds), dtype=np.float32)
    lowered = text.casefold()
    def add(signal: np.ndarray, at: float) -> None:
        start = min(len(out) - 1, int(at * RATE))
        end = min(len(out), start + len(signal))
        if end > start:
            out[start:end] += signal[:end - start]
    if 'sepeda' in lowered or 'bell' in lowered:
        for at in (0.2, 0.7, 1.2):
            add(_tone(880, 0.5, 0.18, 6, (1.0, 1.5)), at)
    if 'jatuh' in lowered or 'thud' in lowered:
        add(_tone(70, 0.45, 0.55, 9), min(1.0, seconds * 0.6))
        add(_noise(0.3, 0.35, 12), min(1.0, seconds * 0.6))
    if 'langkah' in lowered or 'berjalan' in lowered or 'steps' in lowered:
        for at in np.arange(0.2, seconds, 0.55):
            add(_noise(0.12, 0.12, 25), float(at))
    if 'hangat' in lowered or 'senyum' in lowered or 'chime' in lowered:
        for at in (0.3, 1.0, 1.7):
            add(_tone(523, 0.9, 0.1, 3, (1.0, 1.26, 1.5)), at)
    return out


def pad(seconds: float, seed: float = 0.0) -> np.ndarray:
    t = np.linspace(0, seconds, int(RATE * seconds), endpoint=False)
    signal = np.zeros_like(t)
    for index, freq in enumerate((196.0, 246.9, 293.7, 392.0)):
        signal += np.sin(2 * math.pi * freq * t + index * seed) * (0.3 / (index + 1))
    envelope = 0.6 + 0.4 * np.sin(2 * math.pi * 0.12 * t)
    return signal * 0.16 * envelope


def _write_wav(path: Path, signal: np.ndarray) -> None:
    clipped = np.clip(signal, -1.0, 1.0)
    pcm = (clipped * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(pcm.tobytes())


def build_audio(storyboard: Storyboard, work_dir: Path) -> tuple[Path, list[float]]:
    """Return (mixed wav, actual voice durations). Scene durations are updated first."""
    work_dir.mkdir(parents=True, exist_ok=True)

    async def speak(index: int, text: str):
        await __import__('edge_tts').Communicate(text, VOICE).save(str(work_dir / f'voice-{index}.mp3'))

    async def all_speak():
        await asyncio.gather(*(speak(i, scene.narration) for i, scene in enumerate(storyboard.scenes)))

    asyncio.run(all_speak())

    voices = [_decode(work_dir / f'voice-{index}.mp3') for index in range(len(storyboard.scenes))]
    actual = [round(len(voice) / RATE, 2) for voice in voices]
    # Tell the renderer to hold each scene long enough for its narration.
    for scene, duration in zip(storyboard.scenes, actual):
        scene.duration = min(30.0, max(scene.duration, round(duration + 0.5, 2)))
    scene_durations = [scene.duration for scene in storyboard.scenes]

    track = np.zeros(int(sum(scene_durations) * RATE) + RATE, dtype=np.float32)
    cursor = 0
    for index, (voice, scene) in enumerate(zip(voices, storyboard.scenes)):
        length = int(scene.duration * RATE)
        segment = np.zeros(length, dtype=np.float32)
        voice_part = voice[:length]
        segment[:len(voice_part)] += voice_part * 0.92
        effects = foley(f'{scene.sound_effects} {scene.body_action}', scene.duration)
        segment[:min(length, len(effects))] += effects[:min(length, len(effects))] * 0.5

        bed = pad(scene.duration, index * 0.7)
        envelope = np.ones(length, dtype=np.float32)
        speech_window = int(min(length, len(voice)) + RATE * 0.2)
        if speech_window > 0:
            envelope[:speech_window] = 0.35
        segment += bed[:length] * envelope
        track[cursor:cursor + length] += segment
        cursor += length
    track = track[:cursor] / 1.35
    output = work_dir / 'mixed.wav'
    _write_wav(output, track)
    return output, actual
