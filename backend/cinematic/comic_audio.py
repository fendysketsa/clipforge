"""Place offline Indonesian narration on frame-aligned comic panels."""

import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import wave

import numpy as np

from .comic_script import FPS
from .local_capture import run_process
from .local_voice import PocketFilmSpeech, PROVIDER, RATE, REVISION
from cinematic_media_qc import digest

LEAD = 12
TAIL = 17
PAUSE = round(RATE * .13)


def speech_chunks(text):
    chunks = []
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        words = sentence.split()
        chunk = ''
        for word in words:
            if chunk and len(chunk) + len(word) + 1 > 185:
                chunks.append(chunk)
                chunk = ''
            chunk = f'{chunk} {word}'.strip()
        if chunk:
            chunks.append(chunk)
    return chunks


def _sample(frame):
    return round(frame * RATE / FPS)


def _wave(path, pcm):
    with wave.open(str(path), 'wb') as output:
        output.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        output.writeframes((pcm.clip(-1., 1.) * 32767).astype('<i2').tobytes())


def narrate(panels, seconds, folder, check_cancel, progress):
    available = seconds * FPS - len(panels) * (LEAD + TAIL + 2)
    if available <= 0:
        raise ValueError('Batas durasi terlalu pendek untuk jumlah panel. Kurangi panel atau tambah durasi.')
    folder.mkdir(parents=True, exist_ok=True)
    groups = [speech_chunks(panel['narration']) for panel in panels]
    lines = list(dict.fromkeys((1, text) for group in groups for text in group))
    progress(0, 'Sintesis narasi Indonesia di CPU')
    speech = PocketFilmSpeech(lines, 1842, check_cancel, folder=folder, timeout=1200)
    pause = np.zeros(PAUSE, dtype=np.float32)
    clips = []
    for group in groups:
        check_cancel()
        chunks = []
        for text in group:
            pcm, _ = speech.speak(text, 1)
            pcm = pcm.copy()
            edge = min(round(RATE*.012), len(pcm)//2)
            fade = np.linspace(0, 1, edge, dtype=np.float32)
            pcm[:edge] *= fade
            pcm[-edge:] *= fade[::-1]
            chunks.extend((pcm, pause))
        clips.append(np.concatenate(chunks[:-1]))
    # Leave space for panel entrances and transitions. If the whole script
    # exceeds the target, apply one pitch-preserving tempo to every panel.
    tempo = max(1., sum(map(len, clips)) * FPS / (RATE * available))
    if tempo > 1.40:
        raise ValueError('Narasi terlalu panjang untuk batas durasi ini. Ringkas naskah atau tambah durasi.')
    timeline = []
    start = 0
    audio = folder / 'narration.wav'
    with TemporaryDirectory(prefix='narration-', dir=folder) as scratch:
        work = Path(scratch) / 'voice-panel.wav'
        faster = Path(scratch) / 'voice-tempo.wav'
        result = Path(scratch) / 'narration.wav'
        with wave.open(str(result), 'wb') as master:
            master.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
            for index, pcm in enumerate(clips):
                check_cancel()
                speech_start = _sample(start + LEAD) - _sample(start)
                if tempo > 1.:
                    _wave(work, pcm)
                    run_process(['ffmpeg', '-v', 'error', '-y', '-i', str(work), '-af', f'atempo={tempo:.8f}',
                                 str(faster)], cwd=folder, log=folder / 'tempo.log', check_cancel=check_cancel, timeout=30)
                    with wave.open(str(faster), 'rb') as source:
                        samples = source.readframes(source.getnframes())
                else:
                    samples = (pcm.clip(-1., 1.) * 32767).astype('<i2').tobytes()
                speech_samples = len(samples) // 2
                frames = LEAD + math.ceil(speech_samples * FPS / RATE) + TAIL
                tail = _sample(start + frames) - _sample(start) - speech_start - speech_samples
                master.writeframesraw(b'\0\0' * speech_start + samples + b'\0\0' * tail)
                timeline.append({'start_frame': start, 'frames': frames, 'speech_start_frame': start + LEAD,
                                 'speech_end_seconds': round((_sample(start + LEAD) + speech_samples) / RATE, 6)})
                start += frames
                progress(index + 1, 'Menyelaraskan narasi dan panel')
        if start > seconds * FPS:
            raise ValueError('Narasi hasil sintesis melebihi batas durasi. Ringkas naskah atau tambah durasi.')
        result.replace(audio)
    return {'frames': start, 'timeline': timeline, 'tempo': round(tempo, 5), 'provider': PROVIDER,
            'voice_revision': REVISION, 'audio_sha256': digest(audio)}
