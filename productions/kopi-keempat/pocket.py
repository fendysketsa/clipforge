"""Gunakan suara neural lokal dari ClipForge Studio, simpan per kalimat."""

import hashlib
import os
import sys

from story import HERE, LINES, OUT, H

ROOT = HERE.parents[1] / "backend"
sys.path.insert(0, str(ROOT))
import numpy as np
from cinematic.local_voice import RATE, PocketFilmSpeech
from scipy.io.wavfile import write


def recording(actor, text, seed=16):
    key = hashlib.sha256(str((actor, text, seed)).encode()).hexdigest()[:12]
    return OUT / f"pocket-{key}.wav"


def generate(seed=16):
    os.environ.setdefault("CLIPFORGE_CINEMATIC_VOICE_MODELS", str(ROOT / "data/local-voice/pocket-id"))
    bundled = ROOT / "data/local-voice/python"
    if (bundled / "pocket_tts").is_dir() and "FREE_ANIMATION_PYTHON" not in os.environ:
        inherited = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, (str(bundled), inherited)))
    OUT.mkdir(exist_ok=True)
    missing = [(a, t) for _, a, t in LINES if not recording(a, t, seed).is_file()]
    lines = [(1 if a == H else 2, t) for a, t in missing]
    speech = PocketFilmSpeech(lines, seed, lambda: None, folder=OUT, timeout=900)
    for (speaker, text), (actor, _) in zip(lines, missing):
        x, _ = speech.speak(text, speaker)
        print(text, round(len(x) / RATE, 2))
        write(recording(actor, text, seed), RATE, (np.clip(x, -1, 1) * 32767).astype(np.int16))


if __name__ == "__main__":
    generate()
