"""Pekerja TTS lokal Piper: sintesis daftar baris dari jobs.json tanpa jaringan.

Dijalankan oleh audio_build.py dengan PYTHONPATH=tools/pylibs:
    python3 tools/tts_piper.py jobs.json
Setiap job: {id, text, voice, speaker, length_scale, out}.
"""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

from piper_tts import PiperVoice, SynthesisConfig

HERE = Path(__file__).resolve().parent
VOICES = HERE / 'voices'
MODELS = {
    'tutur': 'tutur.onnx',        # 4 speaker Indonesia (0-2 perempuan, 3 laki-laki)
    'goreng': 'indo_goreng.onnx',  # laki-laki Indonesia
    'news': 'news.onnx',           # berita perempuan Indonesia (rhasspy)
}


def main() -> None:
    jobs = json.loads(Path(sys.argv[1]).read_text())
    loaded: dict[str, PiperVoice] = {}
    for job in jobs:
        model = MODELS[job['voice']]
        if model not in loaded:
            loaded[model] = PiperVoice.load(VOICES / model)
        cfg = SynthesisConfig(
            speaker_id=job.get('speaker', 0),
            length_scale=job.get('length_scale', 1.0),
            noise_scale=0.667,
            noise_w_scale=0.8,
            normalize_audio=True,
            volume=1.0,
        )
        with wave.open(job['out'], 'wb') as wav:
            loaded[model].synthesize_wav(job['text'], wav, cfg)
    print(f'[piper] {len(jobs)} baris selesai')


if __name__ == '__main__':
    main()
