"""Original local ambience/foley and speech-driven ducking; no paid music assets."""
from pathlib import Path
import subprocess
import wave

import numpy as np

from cinematic_media_qc import digest
from deployment_runtime import write_json

RATE = 48000
VERSION = 1


def speech_envelope(voice):
    hop = 480  # 10 ms envelope, independent of narration length.
    padded = np.pad(voice, (0, (-len(voice)) % hop))
    rms = np.sqrt(np.mean(padded.reshape(-1, hop)**2, axis=1))
    active = (rms > .012).astype(np.float32)
    # A 150 ms release avoids pumping between syllables.
    for index in range(1, len(active)):
        active[index] = max(active[index], active[index-1] * .94)
    return np.repeat(1 - .82*active, hop)[:len(voice)]


def effect(description, seconds, seed):
    """Synthesize only a declared supported sound; retain unsupported requests."""
    text = description.casefold()
    size = max(1, round(seconds*RATE)); t = np.arange(size)/RATE
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, .1, size).astype(np.float32)
    kind = None
    sound = np.zeros(size, dtype=np.float32)
    if any(word in text for word in ('sewing', 'jahit')):
        kind = 'sewing_machine'
        sound = .025*np.sin(2*np.pi*85*t) + noise*np.exp(-((t % .13)*80))
    elif any(word in text for word in ('fabric', 'cloth', 'kain', 'rustle')):
        kind = 'fabric_rustle'
        sound = np.diff(noise, prepend=noise[0]) * .2 * np.sin(np.pi*t/max(seconds, .01))**2
    elif any(word in text for word in ('footstep', 'langkah')):
        kind = 'footsteps'
        sound = noise*np.exp(-(t % .55)*35) + .035*np.sin(2*np.pi*95*t)*np.exp(-(t % .55)*32)
    elif any(word in text for word in ('wind', 'angin', 'rain', 'hujan', 'water', 'air mengalir')):
        kind = 'environment_noise'
        sound = np.convolve(noise, np.ones(24)/24, mode='same') * .7
    fade = min(size//2, round(RATE*.08))
    if fade:
        sound[:fade] *= np.linspace(0, 1, fade)
        sound[-fade:] *= np.linspace(1, 0, fade)
    return sound.astype(np.float32), kind


def mix(narration, output, shots, expected_frames, *, music=True, mood='warm', allow_silent=False):
    narration, output = Path(narration).resolve(), Path(output).resolve()
    if narration == output or output.exists():
        raise ValueError('Audio narasi asli dilindungi; pilih output mix baru.')
    if mood not in {'warm','suspense'}:
        raise ValueError('Suasana musik sinematik belum didukung.')
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(narration),
        '-f', 'f32le', '-ar', str(RATE), '-ac', '1', '-'], timeout=180)
    voice = np.frombuffer(raw, dtype='<f4').copy()
    if not len(voice) or not np.isfinite(voice).all() or (not allow_silent and np.max(np.abs(voice)) < .001):
        raise ValueError('Narasi kosong atau tidak valid.')
    samples = expected_frames*1600
    # Preserve every speech sample, including subframe rounding at the tail.
    if len(voice) > samples + 1600:
        raise ValueError('Narasi lebih panjang dari timeline; regenerasi visual, jangan potong ucapan.')
    samples = max(samples, len(voice))
    voice = np.pad(voice, (0, samples-len(voice)))
    duck = speech_envelope(voice)
    bed = np.zeros((samples, 2), dtype=np.float32)
    if music:
        t = np.arange(samples)/RATE
        frequencies=(73.42,110.,146.83,174.61) if mood=='suspense' else (196.,246.94,293.66)
        # Quiet, original harmonic ambience; no third-party music recording.
        for channel in (0, 1):
            for index, frequency in enumerate(frequencies):
                bed[:, channel] += (.009/(index+1)*np.sin(2*np.pi*frequency*t+channel*.17*index)).astype(np.float32)
        fade = min(samples//2, RATE)
        bed[:fade] *= np.linspace(0, 1, fade)[:, None]
        bed[-fade:] *= np.linspace(1, 0, fade)[:, None]
    effects = []; unsupported = []
    for index, shot in enumerate(shots):
        description = (shot.get('performance') or {}).get('sound_effects', 'none')
        if description.strip().casefold() in ('none', 'no sound', 'silence', 'tidak ada'):
            continue
        start, stop = shot['start_frame']*1600, shot['end_frame']*1600
        if not 0 <= start < stop <= samples:
            raise ValueError('SFX tidak berada dalam timeline visual.')
        sound, kind = effect(description, (stop-start)/RATE, index+31)
        if kind is None:
            unsupported.append(description)
            continue
        bed[start:stop] += sound[:stop-start, None]
        effects.append(dict(shot_id=shot['shot_id'], kind=kind, start_frame=shot['start_frame']))
    bed *= duck[:, None]
    signal = np.clip(voice[:, None]*.95 + bed, -.98, .98)
    output.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output), 'wb') as stream:
        stream.setnchannels(2); stream.setsampwidth(2); stream.setframerate(RATE)
        stream.writeframes((signal*32767).astype('<i2').tobytes())
    report = dict(version=VERSION, source_sha256=digest(narration), output_sha256=digest(output),
                  samples=samples, sample_rate=RATE, channels=2, narration_truncated=False,
                  original_music=music, ducking='measured_speech_rms_with_release',
                  music_mood=mood if music else None,
                  effects=effects, unsupported_sound_requests=unsupported,
                  audio_assets='original_local_synthesis', publication_allowed=False)
    write_json(output.with_suffix('.mix.json'), report)
    return report
