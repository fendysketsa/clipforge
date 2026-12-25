"""Sintesis suara, musik orisinal, ambience, dan timeline film 'Salah Langkah di Pasar'."""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from story import FPS, SCENES, SCENE_SECONDS, SCENE_TITLES, SHOTS, flat_lines

HERE = Path(__file__).resolve().parent
AUDIO = HERE / 'audio'
LINES = AUDIO / 'lines'
RATE = 44100
TOOLS_DIR = HERE / 'tools'
ESPEAK_BIN = TOOLS_DIR / 'espeak-ng'
ESPEAK = str(ESPEAK_BIN) if ESPEAK_BIN.exists() else (shutil.which('espeak-ng') or 'espeak-ng')
VOICE_ALIAS = {'pedagang': 'ikan'}

# Suara lokal espeak-ng (tanpa jaringan): varian, kecepatan (wpm), pitch 0-99, amplitudo 0-200.
LOCAL_VOICES = {
    'doni': ('id+m2', 172, 44, 150),
    'siti': ('id+f3', 166, 62, 150),
    'slamet': ('id+m4', 154, 32, 142),
    'bowo': ('id+m7', 160, 24, 168),
    'udin': ('id+m1', 184, 58, 160),
    'joko': ('id+m5', 162, 36, 160),
    'marni': ('id+f1', 156, 52, 142),
    'arif': ('id+m3', 168, 38, 160),
    'penjual': ('id+f4', 168, 64, 146),
    'pembeli': ('id+f2', 170, 64, 150),
    'ikan': ('id+m3', 176, 50, 156),
    'warga1': ('id+m6', 184, 54, 172),
    'warga2': ('id+f2', 182, 64, 166),
    'warga3': ('id+m2', 180, 46, 160),
    'narrator': ('id+m4', 160, 42, 146),
}
LOUD_IDS = {'s5_7', 's8_8', 's8_9', 's8_11', 's6_1', 's6_8', 's9_1'}
TTS_TEXT = {
    's5_7': 'Copet! Tolong! Copet!',
    's6_1': 'Woy! Berhenti kamu!',
    's6_8': 'Berhenti! Jangan lari!',
    's8_8': 'Woy! Sudah! Berhenti!',
    's9_1': 'Mundur semuanya! Jangan berkerumun!',
}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, **kw)


# Pelafalan istilah Islam: ejaan fonetik agar model Indonesia membacanya benar
# (Allah = "Al-laah" dengan l ganda & a panjang; astaghfirullah = "astagh-fir-ul-laah").
ISLAMIC_SAY = {
    'Ya Allah': 'Yaa All-laah',
    'Astaghfirullah': 'Astaghfirul-laah',
}


def spoken_text(line) -> str:
    text = TTS_TEXT.get(line['id'], line['text'])
    text = text.replace('Hehehe', 'He he he').replace('COPEEET', 'Copet')
    for old, new in ISLAMIC_SAY.items():
        text = text.replace(old, new)
    return text


PIPER_VOICES = {
    # speaker: (model, speaker_id, faktor pitch, length_scale)
    'doni': ('goreng', 0, 1.06, 0.94),
    'siti': ('tutur', 0, 1.00, 0.96),
    'slamet': ('tutur', 3, 0.93, 0.98),
    'bowo': ('tutur', 3, 0.82, 0.99),
    'udin': ('goreng', 0, 1.13, 0.88),
    'joko': ('goreng', 0, 0.95, 0.94),
    'marni': ('tutur', 2, 0.94, 0.98),
    'arif': ('goreng', 0, 1.00, 0.94),
    'penjual': ('news', 0, 1.00, 0.95),
    'pembeli': ('news', 0, 1.07, 0.95),
    'ikan': ('tutur', 3, 0.99, 0.92),
    'warga1': ('goreng', 0, 1.03, 0.90),
    'warga2': ('tutur', 2, 1.07, 0.92),
    'warga3': ('tutur', 3, 0.88, 0.90),
    'narrator': ('tutur', 3, 0.95, 1.00),
}


def piper_job(line) -> dict:
    source = VOICE_ALIAS.get(line['speaker'], line['speaker'])
    voice, speaker, _, length_scale = PIPER_VOICES[source]
    if line['loud'] or line['id'] in LOUD_IDS:
        length_scale = max(0.78, length_scale - 0.06)
    return {
        'id': line['id'], 'text': spoken_text(line), 'voice': voice, 'speaker': speaker,
        'length_scale': round(length_scale, 3),
        'out': str(LINES / f"{line['id']}.tmpvoice.wav"),
    }


def finish_line(line) -> None:
    """Pitch-shift ringan + volume per tokoh, lalu simpan raw 44,1 kHz mono."""
    source = VOICE_ALIAS.get(line['speaker'], line['speaker'])
    _, _, pitch, _ = PIPER_VOICES[source]
    tmp = LINES / f"{line['id']}.tmpvoice.wav"
    raw = LINES / f"{line['id']}.raw.wav"
    filters = []
    if abs(pitch - 1.0) > 0.004:
        filters += [f'asetrate=22050*{pitch:.4f}', f'atempo={1.0 / pitch:.5f}']
    if line['loud'] or line['id'] in LOUD_IDS:
        filters.append('volume=1.35')
    cmd = ['ffmpeg', '-v', 'error', '-y', '-i', str(tmp)]
    if filters:
        cmd += ['-filter:a', ','.join(filters)]
    cmd += ['-ac', '1', '-ar', str(RATE), '-c:a', 'pcm_s16le', str(raw)]
    run(cmd)
    tmp.unlink(missing_ok=True)


def phonemes(line) -> str:
    source = VOICE_ALIAS.get(line['speaker'], line['speaker'])
    variant = LOCAL_VOICES[source][0]
    out = subprocess.run([ESPEAK, '-v', variant, '-q', '-x', '--stdin'], input=spoken_text(line),
                         text=True, capture_output=True, check=True, timeout=60)
    return out.stdout


def decode(src: Path, dst: Path) -> None:
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-ac', '1', '-ar', str(RATE),
         '-c:a', 'pcm_s16le', str(dst)])


def duration(path: Path) -> float:
    out = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)])
    return float(out.stdout.decode().strip())


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), 'rb') as stream:
        data = stream.readframes(stream.getnframes())
        return np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768.0


def write_wav(path: Path, signal: np.ndarray, channels: int = 1) -> None:
    clipped = np.clip(signal, -1.0, 1.0)
    pcm = (clipped * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(channels)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(pcm.tobytes())


def atempo_filter(factor: float) -> str:
    parts = []
    remaining = factor
    while remaining > 2.0:
        parts.append('atempo=2.0')
        remaining /= 2.0
    while remaining < 0.5:
        parts.append('atempo=0.5')
        remaining /= 0.5
    parts.append(f'atempo={remaining:.5f}')
    return ','.join(parts)


def synthesize_all(lines):
    """TTS lokal Piper (model ONNX di tools/voices, tanpa jaringan) -> raw WAV 44,1 kHz mono."""
    LINES.mkdir(parents=True, exist_ok=True)
    for old in list(LINES.glob('*.mp3')) + list(LINES.glob('*.espeak.wav')):
        old.unlink(missing_ok=True)
    jobs = []
    by_id = {}
    for line in lines:
        raw = LINES / f"{line['id']}.raw.wav"
        if not (raw.exists() and raw.stat().st_size > 2000):
            job = piper_job(line)
            jobs.append(job)
            by_id[line['id']] = line
        else:
            line['raw_seconds'] = duration(raw)
    if jobs:
        jobfile = LINES / '_jobs.json'
        jobfile.write_text(json.dumps(jobs, ensure_ascii=False))
        import os
        env = dict(os.environ)
        env['PYTHONPATH'] = str(TOOLS_DIR / 'pylibs') + (':' + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
        subprocess.run([sys.executable, str(TOOLS_DIR / 'tts_piper.py'), str(jobfile)], check=True, env=env)
        jobfile.unlink(missing_ok=True)
        for job in jobs:
            line = by_id[job['id']]
            finish_line(line)
            line['raw_seconds'] = duration(LINES / f"{line['id']}.raw.wav")
    for line in lines:
        if 'raw_seconds' not in line:
            line['raw_seconds'] = duration(LINES / f"{line['id']}.raw.wav")


def prepare_timeline(lines):
    """TTS -> atempo (maks 1,3x) -> durasi shot -> penempatan dialog."""
    by_id = {line['id']: line for line in lines}
    work = {}
    for sid, _, target in SCENES:
        scene_lines = [line for line in lines if line['scene'] == sid]
        specs = SHOTS[sid]

        def needs_for(factor):
            durs = {line['id']: line['raw_seconds'] / factor for line in scene_lines}
            needs = []
            for min_dur, ids in specs:
                soft = min_dur * 0.55
                if ids:
                    speech = sum(durs[i] for i in ids)
                    need = 0.12 + speech + 0.12 * len(ids) + 0.12
                else:
                    need = soft
                needs.append((max(soft, need), ids, speech if ids else 0.0))
            return needs

        factor = 1.0
        for _ in range(10):
            needs = needs_for(factor)
            total = sum(n[0] for n in needs)
            if total <= target * 0.985 or factor >= 1.42:
                break
            factor = min(1.42, factor * (total / (target * 0.94)) * 1.01)
        for line in scene_lines:
            final = LINES / f"{line['id']}.wav"
            raw = LINES / f"{line['id']}.raw.wav"
            if factor > 1.004:
                run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), '-filter:a', atempo_filter(factor),
                     '-ac', '1', '-ar', str(RATE), '-c:a', 'pcm_s16le', str(final)])
            else:
                if final.exists() or final.is_symlink():
                    final.unlink()
                final.symlink_to(raw.name)
            line['speed'] = round(factor, 3)
            line['seconds'] = final.stat().st_size and duration(final)
            line['wav'] = str(final)
        work[sid] = needs

    timeline_scenes = []
    cursor_global = 0.0
    clipped = []
    for sid, title, target in SCENES:
        scene_lines = [line for line in lines if line['scene'] == sid]
        needs = work[sid]
        total = sum(n[0] for n in needs)
        if total <= target:
            extra = target - total
            durations = [n[0] + extra * n[0] / total for n in needs]
        else:
            durations = [n[0] * target / total for n in needs]
        scene_entry = {'id': sid, 'title': title, 'start': cursor_global, 'end': cursor_global + target,
                       'shots': []}
        local = 0.0
        for (_, ids, _speech), dur in zip(needs, durations):
            shot = {'start': cursor_global + local, 'end': cursor_global + local + dur, 'lines': []}
            cursor = shot['start'] + 0.12
            for line_id in ids:
                line = by_id[line_id]
                line_start = cursor
                limit = shot['end'] - 0.08
                line_end = line_start + line['seconds']
                if line_end > limit + 0.05:
                    clipped.append((line_id, round(line_end - limit, 2)))
                line_end = min(limit, line_end)
                shot['lines'].append({'id': line_id, 'speaker': line['speaker'], 'text': line['text'],
                                      'start': line_start, 'end': max(line_start + 0.15, line_end)})
                line['start'] = line_start
                line['end'] = max(line_start + 0.15, line_end)
                cursor = line['end'] + 0.12
            scene_entry['shots'].append(shot)
            local += dur
        timeline_scenes.append(scene_entry)
        cursor_global += target
    if clipped:
        print('  peringatan clamp dialog:', clipped[:8], '...' if len(clipped) > 8 else '')
    return timeline_scenes
VOWEL_VISEME = {
    'a': (1.08, 0.08, 1.12), 'e': (1.02, 0.05, 0.82), 'i': (1.12, 0.04, 0.66),
    'o': (0.82, 0.88, 1.05), 'u': (0.78, 0.92, 0.92), '@': (0.95, 0.22, 0.74),
}


def viseme_schedule(ph_text: str, env: np.ndarray) -> np.ndarray:
    """Peta bentuk mulut per frame dari fonem lokal, digerbangi envelope suara."""
    tokens = []
    for ch in ph_text:
        c = ch.lower()
        if c in VOWEL_VISEME:
            w, r, o = VOWEL_VISEME[c]
            tokens.append((w, r, o, 2.4))
        elif c in 'mbp':
            tokens.append((0.92, 0.04, 0.32, 1.0))
        elif c in 'fv':
            tokens.append((1.05, 0.32, 0.58, 1.0))
        elif c.isalpha():
            tokens.append((1.0, 0.16, 0.55, 1.0))
    frames = len(env)
    width = np.ones(frames, dtype=np.float32)
    rnd = np.zeros(frames, dtype=np.float32)
    opn = np.ones(frames, dtype=np.float32)
    active = [i for i, v in enumerate(env) if v > 0.22]
    if not tokens or not active:
        return np.stack([width, rnd, opn])
    weights = np.array([t[3] for t in tokens])
    cumulative = np.cumsum(weights)
    total = float(cumulative[-1])
    bounds = np.linspace(0, total, len(active) + 1)
    for k, fi in enumerate(active):
        target = (bounds[k] + bounds[k + 1]) / 2
        ti = min(int(np.searchsorted(cumulative, target)), len(tokens) - 1)
        width[fi], rnd[fi], opn[fi] = tokens[ti][:3]
    for arr in (width, rnd, opn):
        src = arr.copy()
        for fi in active:
            if 0 < fi < frames - 1:
                arr[fi] = 0.6 * src[fi] + 0.2 * src[fi - 1] + 0.2 * src[fi + 1]
    return np.stack([width, rnd, opn])


def build_envelopes(lines):
    env = {}
    vis = {}
    for line in lines:
        pcm = read_wav(Path(line['wav']))
        frames = max(1, int(math.ceil(line['seconds'] * FPS)))
        hop = RATE / FPS
        values = np.zeros(frames, dtype=np.float32)
        for i in range(frames):
            a, b = int(i * hop), int((i + 1) * hop)
            chunk = pcm[a:b]
            values[i] = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0
        peak = float(np.percentile(values, 92)) or 1.0
        values = np.clip(values / peak, 0, 1)
        smooth = np.zeros_like(values)
        prev = 0.0
        for i, v in enumerate(values):
            prev = prev * 0.45 + v * 0.55 if v > prev else prev * 0.62 + v * 0.38
            smooth[i] = prev
        shaped = np.clip(smooth * 0.86 + 0.04, 0, 1).astype(np.float32)
        env[line['id']] = shaped
        vis[line['id']] = viseme_schedule(phonemes(line), shaped)
    np.savez(AUDIO / 'envelopes.npz', **env)
    np.savez(AUDIO / 'visemes.npz', **vis)


# ---------------------------------------------------------------- music ----
NOTES = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}


def freq(note, octave):
    return 440.0 * 2 ** ((NOTES[note] + (octave - 4) * 12 - 9) / 12)


def pluck(f, dur, amp=0.3, bright=0.5, decay=4.5, vibrato=0.0):
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float32) / RATE
    sig = np.zeros(n, dtype=np.float32)
    for h, w in ((1, 1.0), (2, 0.42 * bright), (3, 0.22 * bright), (4, 0.11 * bright)):
        sig += np.sin(2 * np.pi * f * h * t + 0.3 * h) * w
    if vibrato:
        sig *= 1 + 0.08 * np.sin(2 * np.pi * vibrato * t)
    env = np.exp(-decay * t) * np.minimum(1.0, t * 240)
    return (sig * env * amp).astype(np.float32)


def pad_chord(freqs, dur, amp=0.12, attack=1.4, release=1.4):
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float32) / RATE
    sig = np.zeros(n, dtype=np.float32)
    for i, f in enumerate(freqs):
        sig += np.sin(2 * np.pi * f * t + i * 1.7) * 0.55
        sig += np.sin(2 * np.pi * f * 1.003 * t + i * 0.3) * 0.35
        sig += np.sin(2 * np.pi * f * 0.5 * t) * 0.12
    env = np.minimum(1.0, t / attack) * np.minimum(1.0, (dur - t) / release)
    env = np.clip(env, 0, 1)
    return (sig * env * amp / max(1, len(freqs))).astype(np.float32)


def add_at(bus, signal, at):
    start = int(at * RATE)
    end = min(len(bus), start + len(signal))
    if end > start and start >= 0:
        bus[start:end] += signal[:end - start]


def drum(bus, at, kind='kick', amp=0.3):
    n = int(RATE * (0.28 if kind == 'kick' else 0.16))
    t = np.arange(n, dtype=np.float32) / RATE
    rng = np.random.default_rng(int(at * 1000) % 9999)
    if kind == 'kick':
        f = 95 * np.exp(-t * 22) + 42
        sig = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 16)
    elif kind == 'snare':
        sig = rng.normal(0, 1, n).astype(np.float32) * np.exp(-t * 28) * 0.8 + np.sin(2 * np.pi * 180 * t) * np.exp(-t * 35) * 0.4
    else:
        sig = rng.normal(0, 1, n).astype(np.float32) * np.exp(-t * 70)
    add_at(bus, (sig * amp).astype(np.float32), at)


def music_scene(sid: str, seconds: float) -> np.ndarray:
    n = int(RATE * seconds)
    bus = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(abs(hash(sid)) % 10000)

    def notes(seq, step, start, amp=0.22, bright=0.5, decay=4.5, octave=4, sing=False):
        for i, item in enumerate(seq):
            note, length = (item, 1) if isinstance(item, str) or item is None else item
            if note is None:
                continue
            f = freq(note, octave + (1 if sing else 0))
            add_at(bus, pluck(f, max(0.4, step * length * 1.6), amp, bright, decay, vibrato=5.0 if sing else 0), start + i * step)

    def pads(chords, bar, start, amp=0.1):
        for i, chord in enumerate(chords):
            at = start + i * bar
            if at >= seconds:
                break
            add_at(bus, pad_chord([freq(n, 3) for n in chord], min(bar + 1.0, seconds - at + 0.2), amp), at)

    if sid == 's1':  # pagi ceria, gamelan-pentatonis lembut
        pads([['C', 'E', 'G'], ['F', 'A', 'C'], ['C', 'E', 'G'], ['G', 'B', 'D']], 2.5, 0, 0.085)
        melody = ['E', 'G', 'A', 'G', 'E', 'D', 'C', None, 'G', 'A', 'C', 'A', 'G', 'E', 'D', None]
        notes(melody, 0.31, 0.4, 0.2, 0.65, 5.2, 4)
        for beat in np.arange(0.2, seconds, 0.62):
            add_at(bus, pluck(freq('C', 2), 0.35, 0.12, 0.2, 8), beat)
    elif sid == 's2':  # sedih, pilu
        pads([['A', 'C', 'E'], ['F', 'A', 'C'], ['D', 'F', 'A'], ['E', 'G', 'B']], 2.8, 0, 0.13)
        mel = [(None, 1), ('A', 1), ('C', 1.5), ('B', 1), ('A', 2), (None, 1), ('G', 1), ('E', 1.5), ('D', 1), ('E', 2.4)]
        notes(mel, 0.56, 0.3, 0.18, 0.4, 3.0, 4, sing=False)
    elif sid == 's3':  # ringan sehari-hari
        pads([['C', 'E', 'G'], ['A', 'C', 'E'], ['F', 'A', 'C'], ['G', 'B', 'D']], 2.4, 0, 0.065)
        mel = ['C', 'E', 'G', 'E', 'D', 'E', 'C', None, 'G', 'E', 'D', 'C', 'E', None, 'D', 'G']
        notes(mel, 0.34, 0.2, 0.15, 0.5, 5.5, 4)
    elif sid == 's4':  # bimbang lalu menegang
        pads([['D', 'F', 'A'], ['D', 'F', 'A'], ['A#', 'D', 'F'], ['A', 'C#', 'E']], 2.5, 0, 0.12)
        for beat in np.arange(0.3, seconds, 0.78):
            add_at(bus, pluck(freq('D', 2), 0.4, 0.16 + 0.08 * (beat / seconds), 0.25, 7), beat)
        mel = [(None, 3), ('D', 1), ('F', 1.4), ('E', 1), (None, 3), ('A', 1), ('G', 1.5), ('F', 1), ('E', 2)]
        notes(mel, 0.62, 0.5, 0.12, 0.35, 3.2, 4)
    elif sid == 's5':  # menegangkan, detak
        pads([['D', 'F', 'A'], ['D#', 'F#', 'A#'], ['D', 'F', 'A'], ['C#', 'E', 'G#']], 1.9, 0, 0.15)
        for beat in np.arange(0.0, seconds, 0.42):
            add_at(bus, pluck(freq('D', 2), 0.18, 0.16, 0.2, 12), beat)
        for beat in np.arange(0.2, seconds, 0.84):
            drum(bus, beat, 'kick', 0.16)
        for at, note in ((0.6, 'A'), (3.0, 'A#'), (5.6, 'A'), (9.0, 'C#'), (13.0, 'D'), (19.0, 'E')):
            if at < seconds:
                add_at(bus, pluck(freq(note, 5), 1.2, 0.13, 0.8, 2.2), at)
    elif sid == 's6':  # pengejaran cepat
        pads([['E', 'G', 'B'], ['C', 'E', 'G'], ['D', 'F#', 'A'], ['B', 'D#', 'F#']], 1.5, 0, 0.11)
        step = 0.19
        bassline = ['E', 'E', 'G', 'E', 'E', 'E', 'A', 'G']
        for i, beat in enumerate(np.arange(0, seconds, step)):
            add_at(bus, pluck(freq(bassline[i % 8], 2), 0.2, 0.17, 0.3, 9), beat)
        for i, beat in enumerate(np.arange(0, seconds, step * 2)):
            drum(bus, beat, 'kick', 0.26)
            drum(bus, beat + step, 'snare', 0.12)
        for i, beat in enumerate(np.arange(0, seconds, step * 4)):
            drum(bus, beat + step * 3.5, 'hat', 0.08)
        run_mel = ['E', 'G', 'A', 'B', 'A', 'G', 'E', 'D', 'E', 'G', 'B', 'D', 'B', 'A', 'G', 'E']
        for i, beat in enumerate(np.arange(0, seconds, step * 2)):
            add_at(bus, pluck(freq(run_mel[i % 16], 4), 0.35, 0.1, 0.8, 5), beat)
    elif sid == 's7':  # tegang tertahan
        pads([['D', 'F', 'A'], ['D', 'F', 'A'], ['G', 'A#', 'D'], ['A', 'C#', 'E']], 2.0, 0, 0.14)
        for beat in np.arange(0, seconds, 0.55):
            drum(bus, beat, 'kick', 0.16)
        for at in (1.0, 5.5, 10.5, 16.0, 21.0, 27.0, 33.0):
            if at < seconds:
                add_at(bus, pluck(freq('D', 4), 0.9, 0.12, 0.5, 3.0), at)
    elif sid == 's8':  # kacau, lalu mereda saat Pak Slamet datang (detik 30)
        cutoff = 30.0
        pads([['D', 'F', 'A'], ['C#', 'E', 'G'], ['D', 'F', 'A'], ['D#', 'F#', 'A#']], 1.5, 0, 0.16)
        for i, beat in enumerate(np.arange(0, cutoff, 0.3)):
            drum(bus, beat, 'kick' if i % 2 == 0 else 'snare', 0.22 if i % 2 == 0 else 0.13)
            add_at(bus, pluck(freq(['D', 'D', 'F', 'E'][i % 4], 2), 0.22, 0.15, 0.4, 10), beat)
        for at in (0.2, 2.4, 4.9, 8.0, 11.0, 15.0, 19.0, 23.0, 27.0):
            add_at(bus, pad_chord([freq('D', 5), freq('F', 5)], 0.6, 0.05, 0.05, 0.4), at)
        # hush: setelah "WOY! SUDAH! BERHENTI!" musik turun ke pad rendah
        add_at(bus, pad_chord([freq('A', 2), freq('E', 3), freq('A', 3)], seconds - cutoff + 0.3, 0.16, 0.5, 1.5), cutoff)
        for at in np.arange(cutoff + 1.5, seconds - 1, 3.8):
            add_at(bus, pluck(freq('A', 3), 1.6, 0.08, 0.3, 2.2), at)
    elif sid == 's9':  # lega & tertib
        pads([['C', 'E', 'G'], ['F', 'A', 'C'], ['C', 'E', 'G'], ['G', 'B', 'D']], 2.2, 0, 0.1)
        mel = ['E', 'G', 'C', 'G', 'A', 'G', 'E', None, 'D', 'E', 'G', 'A', 'G', 'E', 'D', 'C']
        notes(mel, 0.42, 0.3, 0.15, 0.5, 5, 4)
    elif sid == 's10':  # renung, menyesal
        pads([['A', 'C', 'E'], ['E', 'G', 'B'], ['F', 'A', 'C'], ['D', 'F', 'A']], 2.6, 0, 0.13)
        mel = [(None, 2), ('E', 1), ('C', 1.4), ('D', 1), ('E', 2), ('A', 1), ('G', 1.3), ('F', 1), ('E', 2.2)]
        notes(mel, 0.62, 0.4, 0.17, 0.4, 3.0, 4)
    elif sid == 's11':  # tegas, berwibawa
        pads([['G', 'B', 'D'], ['C', 'E', 'G'], ['D', 'F#', 'A'], ['G', 'B', 'D']], 2.2, 0, 0.1)
        for beat in np.arange(0, seconds, 1.1):
            add_at(bus, pluck(freq('G', 2), 0.8, 0.13, 0.3, 5), beat)
        mel = ['G', 'B', 'D', 'C', 'B', 'A', 'G', None, 'D', 'E', 'G', 'E', 'D', 'B', 'A', 'G']
        notes(mel, 0.48, 0.4, 0.13, 0.45, 4.5, 4)
    elif sid == 's12':  # hangat, sedikit jenaka
        pads([['C', 'E', 'G'], ['F', 'A', 'C'], ['G', 'B', 'D'], ['C', 'E', 'G']], 2.1, 0, 0.075)
        mel = ['C', 'E', 'G', 'A', 'G', 'E', 'D', 'C', None, 'E', 'G', 'C', 'A', 'G', 'E', 'D']
        notes(mel, 0.32, 0.3, 0.16, 0.6, 5.5, 4)
        for beat in np.arange(0.2, seconds, 0.64):
            add_at(bus, pluck(freq('G', 2), 0.3, 0.09, 0.2, 9), beat)
    else:  # s13 harapan & kesempatan kedua
        pads([['F', 'A', 'C'], ['C', 'E', 'G'], ['D', 'F', 'A'], ['G', 'B', 'D'], ['C', 'E', 'G']], 2.2, 0, 0.12)
        mel = ['A', 'C', 'F', 'A', 'G', 'E', 'C', None, 'D', 'F', 'A', 'G', 'E', 'G', 'C', None,
               'A', 'C', 'D', 'E', 'G', 'E', 'D', 'C']
        notes(mel, 0.36, 0.3, 0.19, 0.6, 4.2, 4)
        harm = ['C', 'E', 'G', 'C', 'B', 'G', 'E', None, 'F', 'A', 'C', 'B', 'G', 'B', 'D', None]
        notes(harm, 0.36, 0.3, 0.09, 0.4, 4.2, 3)
        for beat in np.arange(0.2, seconds, 0.72):
            add_at(bus, pluck(freq('C', 2), 0.4, 0.11, 0.2, 8), beat)

    # fade in/out halus di batas tiap scene
    fade = int(RATE * 0.45)
    if n > 2 * fade:
        bus[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
        bus[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return bus


def crowd_bed(seconds, seed, level=0.05):
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(seed)
    n = int(RATE * seconds)
    noise = rng.normal(0, 1, n).astype(np.float32)
    sos = butter(2, [180, 1900], btype='bandpass', fs=RATE, output='sos')
    bed = sosfilt(sos, noise).astype(np.float32)
    t = np.arange(n, dtype=np.float32) / RATE
    mod = 0.65 + 0.35 * np.sin(2 * np.pi * 0.17 * t + seed) * np.sin(2 * np.pi * 0.07 * t + 1.1)
    # blip percakapan samar
    blips = np.zeros(n, dtype=np.float32)
    for _ in range(int(seconds * 2.2)):
        at = rng.uniform(0, max(0.1, seconds - 0.3))
        f = rng.uniform(230, 520)
        dur = rng.uniform(0.06, 0.19)
        k = int(RATE * dur)
        tt = np.arange(k, dtype=np.float32) / RATE
        sig = np.sin(2 * np.pi * (f + 120 * np.sin(2 * np.pi * 3.1 * tt)) * tt) * np.sin(np.pi * tt / dur) * rng.uniform(0.08, 0.2)
        add_at(blips, sig.astype(np.float32), at)
    return ((bed * 0.55 + blips) * mod * level).astype(np.float32)


def chicken(bus, at, amp=0.08):
    rng = np.random.default_rng(int(at * 100))
    for k in range(3):
        dur = 0.09
        n = int(RATE * dur)
        t = np.arange(n, dtype=np.float32) / RATE
        f0 = rng.uniform(520, 900)
        sig = np.sin(2 * np.pi * (f0 + 500 * t * 6) * t) * np.exp(-t * 22)
        add_at(bus, (sig * amp).astype(np.float32), at + k * 0.12)


def motorbike(bus, at, dur=1.6, amp=0.12):
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float32) / RATE
    rng = np.random.default_rng(int(at * 10))
    f = 62 + 16 * np.sin(2 * np.pi * 1.7 * t) + 40 * t
    sig = (np.sin(2 * np.pi * np.cumsum(f) / RATE) * 0.5 +
           rng.normal(0, 1, n).astype(np.float32) * 0.35)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.4
    add_at(bus, (sig * env * amp).astype(np.float32), at)


def footstep_cluster(bus, at, count=8, interval=0.17, amp=0.12):
    rng = np.random.default_rng(int(at * 1000) % 999)
    for k in range(count):
        n = int(RATE * 0.08)
        t = np.arange(n, dtype=np.float32) / RATE
        sig = rng.normal(0, 1, n).astype(np.float32) * np.exp(-t * 55) * amp
        add_at(bus, sig, at + k * interval)


def thud(bus, at, amp=0.4):
    n = int(RATE * 0.4)
    t = np.arange(n, dtype=np.float32) / RATE
    sig = np.sin(2 * np.pi * (70 * np.exp(-t * 10) + 38) * t) * np.exp(-t * 12)
    rng = np.random.default_rng(7)
    sig += rng.normal(0, 1, n).astype(np.float32) * np.exp(-t * 30) * 0.4
    add_at(bus, (sig * amp).astype(np.float32), at)


def whistle(bus, at, amp=0.16):
    dur = 0.55
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float32) / RATE
    f = 2350 + 240 * np.sin(2 * np.pi * 30 * t)
    sig = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.minimum(1, t * 60) * np.exp(-t * 4.5)
    sig += np.sin(2 * np.pi * np.cumsum(f * 1.5) / RATE) * 0.2 * np.minimum(1, t * 60) * np.exp(-t * 4.5)
    add_at(bus, (sig * amp).astype(np.float32), at)


def siren(bus, at, dur=2.6, amp=0.055):
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float32) / RATE
    f = 720 + 250 * np.sin(2 * np.pi * 0.75 * t)
    sig = np.sin(2 * np.pi * np.cumsum(f) / RATE)
    env = np.minimum(1, t / 0.3) * np.minimum(1, (dur - t) / 0.6)
    add_at(bus, (sig * np.clip(env, 0, 1) * amp).astype(np.float32), at)


def mix_audio(timeline):
    total = sum(SCENE_SECONDS.values())
    n = int(RATE * total)
    music = np.zeros(n, dtype=np.float32)
    ambience = np.zeros(n, dtype=np.float32)
    sfx = np.zeros(n, dtype=np.float32)
    speech = np.zeros(n, dtype=np.float32)

    offsets = {'s1': 0, 's2': 40, 's3': 80, 's4': 120, 's5': 160, 's6': 200, 's7': 260,
               's8': 300, 's9': 360, 's10': 405, 's11': 465, 's12': 510, 's13': 555}
    outdoor_levels = {'s1': 0.085, 's2': 0.06, 's3': 0.06, 's4': 0.06, 's5': 0.07, 's6': 0.085,
                      's7': 0.075, 's8': 0.085, 's9': 0.06, 's10': 0.015, 's11': 0.02,
                      's12': 0.065, 's13': 0.065}
    for index, (sid, title, seconds) in enumerate(SCENES):
        off = offsets[sid]
        add_at(music, music_scene(sid, seconds), off)
        add_at(ambience, crowd_bed(seconds, 11 + index, outdoor_levels[sid]), off)
        # suara latar spesifik
        rng = np.random.default_rng(100 + index)
        if sid in ('s1', 's2', 's3', 's4', 's5', 's12', 's13'):
            for at in np.arange(1.2, seconds - 1.0, 7.3):
                chicken(sfx, off + at + rng.uniform(-0.4, 0.4), 0.05)
        if sid in ('s1', 's2', 's6', 's9', 's12', 's13'):
            for at in np.arange(1.0, seconds - 2, 6.1):
                motorbike(sfx, off + at + rng.uniform(-0.6, 0.6), 1.5, 0.065 if sid != 's6' else 0.085)
        if sid == 's6':
            for at in np.arange(0.3, seconds - 2.2, 1.1):
                footstep_cluster(sfx, off + at, 5, 0.12, 0.09)
            thud(sfx, off + 56.5, 0.32)
        if sid == 's7':
            thud(sfx, off + 0.25, 0.22)
        if sid == 's8':
            for at in (1.0, 4.5, 8.2, 12.5, 16.0, 21.0):
                thud(sfx, off + at, 0.14)
            # sorak massa naik lalu turun setelah hush
            for at in np.arange(0.5, 29.0, 2.2):
                n2 = int(RATE * 0.5)
                tt = np.arange(n2, dtype=np.float32) / RATE
                sig = np.sin(2 * np.pi * (300 + 180 * np.sin(2 * np.pi * 2.4 * tt)) * tt) * np.sin(np.pi * tt / 0.5) * 0.035
                add_at(sfx, sig.astype(np.float32), off + at)
        if sid == 's9':
            whistle(sfx, off + 0.5, 0.14)
            whistle(sfx, off + 1.0, 0.1)
        if sid == 's11':
            siren(sfx, off + 0.0, 2.5, 0.05)
            motorbike(sfx, off + 1.0, 2.4, 0.07)
            footstep_cluster(sfx, off + 3.0, 6, 0.2, 0.07)
        if sid == 's13' and index == 12:
            pass

    # dialog
    for scene in timeline:
        for shot in scene['shots']:
            for row in shot['lines']:
                wav_path = LINES / f"{row['id']}.wav"
                pcm = read_wav(wav_path)
                peak = float(np.max(np.abs(pcm))) or 1.0
                pcm = pcm / peak * 0.82
                add_at(speech, pcm, row['start'])

    # ducking musik & ambience selama dialog
    energy = np.abs(speech)
    win = int(RATE * 0.18)
    kernel = np.ones(win, dtype=np.float32) / win
    env = np.convolve(energy, kernel, mode='same')
    duck = np.clip(env * 18, 0, 1)
    duck = np.convolve(duck, kernel, mode='same')
    music_gain = 1.0 - 0.55 * duck
    amb_gain = 1.0 - 0.35 * duck
    bus = speech * 0.95 + music * music_gain * 0.95 + ambience * amb_gain * 1.0 + sfx * 0.9

    # master: normalisasi halus
    peak = float(np.max(np.abs(bus))) or 1.0
    bus *= 0.92 / peak
    stereo = np.stack([bus, bus], axis=1).reshape(-1)
    mix_path = AUDIO / 'mix.wav'
    write_wav(mix_path, stereo, channels=2)
    return mix_path


def main():
    AUDIO.mkdir(parents=True, exist_ok=True)
    lines = flat_lines()
    print(f'[audio] {len(lines)} baris dialog')
    synthesize_all(lines)
    timeline = prepare_timeline(lines)
    build_envelopes(lines)
    meta = {
        'fps': FPS,
        'total_seconds': sum(SCENE_SECONDS.values()),
        'scenes': timeline,
        'lines': [{k: line[k] for k in ('id', 'scene', 'index', 'speaker', 'text', 'voice',
                                         'start', 'end', 'seconds', 'speed', 'wav')} for line in lines],
    }
    (AUDIO / 'timeline.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    for scene in timeline:
        used = sum(row['end'] - row['start'] for shot in scene['shots'] for row in shot['lines'])
        print(f"  {scene['id']}: {len(scene['shots'])} shot, {scene['end']-scene['start']:.1f}s, dialog {used:.1f}s")
    print('[audio] mixing music + ambience + sfx...')
    mix_path = mix_audio(timeline)
    print('[audio] selesai:', mix_path)


if __name__ == '__main__':
    main()
