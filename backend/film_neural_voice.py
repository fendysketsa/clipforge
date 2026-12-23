"""Neural Indonesian dialogue and word timing from the actual speech used in the mix."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import BadZipFile

import numpy as np

from cinematic.audio import RATE

PROVIDER = 'edge_tts'
DEFAULT_VOICES = {'male': 'id-ID-ArdiNeural', 'female': 'id-ID-GadisNeural'}
# One timbre and pace per actor, stable across scene cuts.
CAST_PROSODY = ((0, 1), (-8, -7), (5, 9), (-4, 5), (3, -9), (-11, 3))
DELIVERY = {
    'natural': (0, 0, 0),
    'soft': (-7, -2, -8),
    'tense': (6, 4, 2),
    'firm': (-3, -3, 4),
    'relieved': (-4, 3, -2),
    'whisper': (-11, -4, -16),
}
PHONES = re.compile(r'ng|ny|sy|kh|[a-z]', re.I)


def voice_name(gender):
    return os.environ.get(f'LONG_ANIMATE_VOICE_{gender.upper()}', '').strip() or DEFAULT_VOICES[gender]


def voice_profile(gender, slot):
    speed, pitch = CAST_PROSODY[slot]
    return voice_name(gender), speed, pitch


def articulation_events(words):
    """Approximate articulation inside each measured neural word boundary."""
    events = {}
    for word in words:
        sounds = PHONES.findall(word.text.casefold()) or ['a']
        weights = [1.6 if sound in 'aeiou' else 1.0 for sound in sounds]
        unit = (word.end - word.start) / sum(weights)
        at = word.start
        for sound, weight in zip(sounds, weights, strict=True):
            events[at] = sound
            at += weight * unit
        events[word.end] = ''
    return sorted(events.items())


class NeuralFilmSpeech:
    sample_rate = RATE

    def __init__(self, folder: Path):
        self.folder = folder / 'neural-speech'
        self.folder.mkdir(exist_ok=True)

    def speak(self, text, speaker, *, profile=None, delivery='natural'):
        voice, rate, pitch = profile or (voice_name('male'), -9, -12)
        rate_delta, pitch_delta, volume = DELIVERY[delivery]
        prosody = dict(rate=f'{rate+rate_delta:+d}%', pitch=f'{pitch+pitch_delta:+d}Hz', volume=f'{volume:+d}%')
        key = hashlib.sha256(json.dumps([PROVIDER, RATE, text, voice, prosody]).encode()).hexdigest()
        cache = self.folder / f'{key}.npz'
        try:
            with np.load(cache, allow_pickle=False) as receipt:
                pcm = receipt['pcm']
                words = [SimpleNamespace(text=word, start=float(start), end=float(end))
                         for word, start, end in zip(receipt['words'], receipt['starts'],
                                                     receipt['ends'], strict=True)]
            self.validate(pcm, words)
        except (OSError, ValueError, KeyError, EOFError, BadZipFile):
            pcm, words = self._record(text, speaker, voice, prosody, cache)
        return pcm, words

    @staticmethod
    def validate(pcm, words):
        if (pcm.ndim != 1 or not pcm.size or not np.isfinite(pcm).all() or not words
                or any(not 0 <= word.start < word.end <= len(pcm)/RATE+.15 for word in words)):
            raise ValueError('Audio neural atau timing kata tidak dapat diverifikasi.')

    def _record(self, text, speaker, voice, prosody, cache):
        from facebook_dialogue_motion import save_word_speech
        from facebook_originals import parse_srt

        with TemporaryDirectory(prefix='neural-turn-', dir=self.folder) as scratch:
            audio, timings = Path(scratch) / 'speech.mp3', Path(scratch) / 'words.srt'
            for attempt in range(2):
                try:
                    asyncio.run(asyncio.wait_for(save_word_speech(
                        text, voice, prosody['rate'], audio, timings,
                        pitch=prosody['pitch'], volume=prosody['volume'],
                    ), timeout=35))
                    break
                except Exception as exc:
                    if attempt:
                        raise RuntimeError(
                            f'Suara neural {voice} belum tersedia untuk tokoh {speaker or "narator"}.'
                        ) from exc
            samples = subprocess.check_output([
                'ffmpeg', '-v', 'error', '-xerror', '-i', str(audio), '-ar', str(RATE),
                '-ac', '1', '-f', 'f32le', 'pipe:1',
            ], timeout=30)
            pcm = np.frombuffer(samples, dtype='<f4')
            words = parse_srt(timings.read_text(encoding='utf-8'))
            self.validate(pcm, words)
            receipt = Path(scratch) / 'ready.npz'
            np.savez(receipt, pcm=pcm, words=[word.text for word in words],
                     starts=[word.start for word in words], ends=[word.end for word in words])
            receipt.replace(cache)
            return pcm, words


def verify_installation():
    # Startup checks the installed backend. Each render verifies its own remote response.
    from edge_tts import Communicate
    for voice in DEFAULT_VOICES.values():
        Communicate('Satu baris uji.', voice, boundary='WordBoundary')
