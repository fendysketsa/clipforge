"""CPU-only Indonesian dialogue for the local Studio renderer."""
from __future__ import annotations

import hashlib
import json
from math import gcd
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

REVISION = '382fe85ca848546efb04bf1b7fdba78c6396e2ce'
PROVIDER = 'pocket_tts_indonesian_6l'
REPOSITORY = 'https://huggingface.co/anak10thn/pocket-tts-indonesian'
ROOT = Path(__file__).resolve().parents[1]
RATE = 44_100
CONFIG = 'indonesian_6l.yaml'
WEIGHTS = '6l/model.safetensors'
TOKENIZER = 'tokenizer.model'
VOICES = ('common_voice_id_22918082', 'common_voice_id_20954811')
ASSETS = {
    CONFIG: 'edcd74066eca08247bc4d250f3481c79a50cab3dab966e5d8dee8f69642eede7',
    WEIGHTS: '3b9e74387594d12737fce7e2b34eea249ebc57ae6cb3d157c7ec3a21fb475bf2',
    TOKENIZER: '3ae0af2658bf8f54c6720603b4d965cad97d67cb0f245636d0eb23ff4f865fd8',
    f'voices/{VOICES[0]}.mp3': 'e9bd0651c4816cc4f4e8f090acddab797f70c094b7c855546dc658f88679b747',
    f'voices/{VOICES[1]}.mp3': '359cee5d4a7375ac9ac3e29ce6011de25e57939f454ee1484c79ab8e75bd2b50',
}


def install(folder):
    from build_download import download

    for name, digest in ASSETS.items():
        output = folder / name
        if output.is_file():
            with output.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() == digest:
                    continue
            output.unlink()
        download(f'{REPOSITORY}/resolve/{REVISION}/{name}', output, sha256=digest)


def _generate(assets, request, output):
    import torch
    import yaml
    from pocket_tts import TTSModel
    from scipy.signal import resample_poly

    torch.set_num_threads(min(4, len(os.sched_getaffinity(0))))
    torch.set_num_interop_threads(1)
    data = json.loads(request.read_text(encoding='utf-8'))
    config = yaml.safe_load((assets / CONFIG).read_text(encoding='utf-8'))
    config['weights_path'] = str(assets / WEIGHTS)
    config['flow_lm']['lookup_table']['tokenizer_path'] = str(assets / TOKENIZER)
    # The shipped config is pinned; ensure the loader cannot fetch assets.
    if re.search(r'(?:https?|hf)://', yaml.safe_dump(config)):
        raise RuntimeError('Konfigurasi dialog mengandung aset jarak jauh.')
    with TemporaryDirectory(dir=request.parent) as workspace:
        local_config = Path(workspace) / CONFIG
        local_config.write_text(yaml.safe_dump(config), encoding='utf-8')
        torch.manual_seed(0)
        model = TTSModel.load_model(config=local_config).eval()
        prompts = {}
        samples = []
        divisor = gcd(model.sample_rate, RATE)
        for speaker, text in data['lines']:
            if speaker not in prompts:
                prompt = assets / f'voices/{VOICES[speaker-1]}.mp3'
                prompts[speaker] = model.get_state_for_audio_prompt(prompt)
            seed = f'{data["seed"]}:{speaker}:{text}'.encode()
            torch.manual_seed(int.from_bytes(hashlib.sha256(seed).digest()[:8], 'little'))
            pcm = model.generate_audio(prompts[speaker], text).numpy().reshape(-1)
            pcm = resample_poly(pcm, RATE//divisor, model.sample_rate//divisor)
            peak = float(np.max(np.abs(pcm)))
            if not np.isfinite(peak) or peak < .01:
                raise ValueError('Model dialog tidak menghasilkan suara yang valid.')
            samples.append(pcm.astype(np.float32)*(0.70/peak))
        np.savez(output, *samples)


class PocketFilmSpeech:
    sample_rate = RATE
    provider = PROVIDER

    def __init__(self, lines, seed, check_cancel, *, folder=None, timeout=150):
        from .local_capture import run_process

        self.samples = {}
        if not lines:
            return
        assets = Path(os.getenv('CLIPFORGE_CINEMATIC_VOICE_MODELS', '/opt/clipforge-cinematic-voice')).resolve()
        if not all((assets / name).is_file() for name in ASSETS):
            raise RuntimeError('Model dialog Indonesia belum lengkap pada image ClipForge.')
        python = os.getenv('FREE_ANIMATION_PYTHON', sys.executable)
        with TemporaryDirectory(prefix='clipforge-voice-') as path:
            work = Path(path)
            request, output = work / 'request.json', work / 'speech.npz'
            request.write_text(json.dumps({'seed': seed, 'lines': lines}), encoding='utf-8')
            run_process([python, '-m', 'cinematic.local_voice', 'generate', str(assets), str(request), str(output)],
                        cwd=ROOT, log=(work if folder is None else folder) / 'dialogue.log',
                        check_cancel=check_cancel, timeout=timeout,
                        env=dict(os.environ, HF_HUB_OFFLINE='1', CUDA_VISIBLE_DEVICES=''))
            with np.load(output, allow_pickle=False) as result:
                self.samples = {line: result[f'arr_{index}'] for index, line in enumerate(lines)}

    def speak(self, text, speaker, *, profile=None, delivery='natural'):
        pcm = self.samples[speaker, text]
        words = text.split()
        # The model supplies PCM only. Estimate word boundaries by spreading
        # text weights across audible frames; real pauses still close the mouth.
        step = RATE//100
        blocks = pcm[:len(pcm)//step*step].reshape(-1, step)
        if len(blocks) < 5:
            raise ValueError('Salah satu baris dialog menghasilkan suara kosong.')
        rms = np.sqrt(np.mean(blocks**2, axis=1))
        active = rms > max(.003, float(rms.max())*.034)
        # Decoder startup can produce a click well before the actual speech.
        # Anchor both edges on sustained audio while preserving internal pauses.
        window = 5
        sustained = np.flatnonzero(np.convolve(active, np.ones(window, dtype=int), mode='valid') >= 3)
        if not len(sustained):
            raise ValueError('Salah satu baris dialog menghasilkan suara kosong.')
        first, last = sustained[0], sustained[-1]+window
        audible = first+np.flatnonzero(active[first:last])
        begin = max(0, (audible[0]-5)*step)
        end = (audible[-1]+8)*step
        weights = np.array([max(1, sum(letter.isalnum() for letter in word)) for word in words])
        offsets = np.rint(np.r_[0, weights.cumsum()[:-1]]*(len(audible)-1)/weights.sum()).astype(int)
        bounds = (np.r_[audible[offsets], audible[-1]+1]*step-begin)/RATE
        return pcm[begin:end], [
            SimpleNamespace(text=word, start=start, end=stop)
            for word, start, stop in zip(words, bounds[:-1], bounds[1:], strict=True)
        ]


def verify_installation():
    lines = [(1, 'Selamat sore.'), (2, 'Hati-hati di jalan.')]
    speech = PocketFilmSpeech(lines, 0, lambda: None)
    for speaker, text in lines:
        pcm, words = speech.speak(text, speaker)
        if not words or not .25 < len(pcm)/speech.sample_rate < 5:
            raise RuntimeError('Uji dialog lokal tidak menghasilkan audio dengan durasi yang wajar.')
    return {'provider': PROVIDER, 'revision': REVISION, 'device': 'cpu'}


if __name__ == '__main__':
    if sys.argv[1] == 'install':
        install(Path(sys.argv[2]))
    elif sys.argv[1] == 'generate':
        _generate(*map(Path, sys.argv[2:]))
    else:
        raise SystemExit('Expected install or generate')
