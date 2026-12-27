"""Local recorded dialogue: cue-bound PCM, lip motion, and frame-exact mux input."""
from hashlib import sha256
from io import BytesIO
import json
from math import gcd
import wave

import numpy as np
from scipy.signal import resample_poly

from cinematic_media_qc import digest

from .acting import viseme_track

RATE = 48_000
MAX_UPLOAD = 12 * 1024 * 1024


def take_path(folder, scene, number, line, fps):
    # Revisions of a line must not silently use a recording of different words.
    identity = json.dumps([line['actor'], line['text'], line['end']-line['start'], fps], ensure_ascii=False)
    key = sha256(identity.encode()).hexdigest()[:24]
    return folder/'dialogue-audio'/scene/f'{number:03d}-{key}.npy'


def decode_wav(file, frame_count, fps):
    raw = file.read(MAX_UPLOAD+1)
    if len(raw) > MAX_UPLOAD:
        raise ValueError('Rekaman dialog WAV maksimal 12 MB.')
    try:
        with wave.open(BytesIO(raw), 'rb') as source:
            channels, rate, width, count = (source.getnchannels(), source.getframerate(),
                                            source.getsampwidth(), source.getnframes())
            if channels not in (1, 2) or width != 2 or not 8000 <= rate <= 96000:
                raise ValueError('Gunakan WAV PCM 16-bit mono atau stereo (8–96 kHz).')
            if count*fps > frame_count*rate:
                raise ValueError('Rekaman lebih panjang dari cue. Perpanjang cue atau pilih take yang lebih pendek.')
            data = source.readframes(count)
    except (wave.Error, EOFError) as error:
        raise ValueError('Rekaman harus berupa WAV PCM 16-bit yang dapat dibaca.') from error
    if not count or len(data) != 2*count*channels:
        raise ValueError('Rekaman kosong atau tidak lengkap.')
    clip = np.frombuffer(data, dtype='<i2').reshape(-1, channels).mean(axis=1, dtype=np.float32)/32768
    if rate != RATE:
        divisor = gcd(rate, RATE)
        clip = resample_poly(clip, RATE//divisor, rate//divisor)
    peak = float(np.abs(clip).max())
    if peak < .005:
        raise ValueError('Rekaman dialog terlalu pelan atau hening.')
    return np.rint(clip*min(3., .68/peak)*32767).astype('<i2')


def takes(folder, scene, fps):
    return {number: file for number, line in enumerate(scene['dialogue'], 1)
            if (file := take_path(folder, scene['id'], number, line, fps)).is_file()}


def scene_revision(files):
    return {number: digest(path) for number, path in files.items()}


def _read_take(path, capacity):
    pcm = np.load(path, mmap_mode='r', allow_pickle=False)
    if pcm.ndim != 1 or not 0 < len(pcm) <= capacity or pcm.dtype != np.dtype('<i2'):
        raise ValueError('Rekaman tersimpan tidak cocok dengan cue dialog.')
    return pcm


def wav_bytes(path, frame_count, fps):
    clip = _read_take(path, frame_count*(RATE//fps))
    output = BytesIO()
    with wave.open(output, 'wb') as wav:
        wav.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        wav.writeframes(clip.tobytes())
    return output.getvalue()


def for_picture(scene, files, fps):
    if not files:
        return scene
    step = RATE//fps
    lines = []
    for number, line in enumerate(scene['dialogue'], 1):
        if number in files:
            pcm = _read_take(files[number], (line['end']-line['start'])*step)
            blocks = (len(pcm)+step-1)//step
            signal = np.zeros(blocks*step, dtype=np.float32)
            signal[:len(pcm)] = pcm.astype(np.float32)/32768
            lip = viseme_track(signal, RATE, fps, [dict(actor=line['actor'], text=line['text'], start=0, end=blocks/fps)])
            line = {**line, 'recorded_mouth': lip[line['actor']].tolist()}
        lines.append(line)
    return {**scene, 'dialogue': lines}


def mix_wav(path, plan, files_by_scene, check_cancel):
    fps = plan['fps']
    step = RATE//fps
    with wave.open(str(path), 'wb') as output:
        output.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        for scene in plan['scenes']:
            takes_by_number = files_by_scene.get(scene['id'], {})
            clips = [(line['start']*step, _read_take(takes_by_number[number], (line['end']-line['start'])*step))
                     for number, line in enumerate(scene['dialogue'], 1) if number in takes_by_number]
            count = scene['frames']*step
            for start in range(0, count, RATE):
                check_cancel()
                end = min(count, start+RATE)
                buffer = np.zeros(end-start, dtype=np.float32)
                for origin, pcm in clips:
                    lo, hi = max(start, origin), min(end, origin+len(pcm))
                    if lo < hi:
                        buffer[lo-start:hi-start] += pcm[lo-origin:hi-origin]/32768
                # Preserve lone voices; protect overlapping dialogue smoothly.
                magnitude = np.abs(buffer)
                above = magnitude > .75
                buffer[above] = np.sign(buffer[above])*(.75+.20*np.tanh((magnitude[above]-.75)/.20))
                output.writeframesraw(np.rint(buffer*32767).astype('<i2').tobytes())
