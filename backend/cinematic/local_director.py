"""Validated, data-only direction for the prepared two-actor local stage."""
from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TITLE = 'Pertemuan di Jalan Desa'
IDEA = 'Raka pulang menyusuri jalan desa pada senja hari. Ia berhenti saat melihat Nara, tersenyum dan melambaikan tangan. Nara menyadarinya dan membalas.'
LOOPBACK = re.compile(r'http://(?:127\.0\.0\.1|localhost|\[::1\]):[1-9][0-9]{0,4}')


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)


class Settings(Contract):
    idea: str = Field(min_length=3, max_length=1600)
    genre: str = Field(default='drama', min_length=2, max_length=80)
    seconds: int = Field(default=15, ge=15, le=60)
    style: Literal['golden', 'daylight', 'moody', 'night'] = 'golden'
    profile: Literal['low', 'balanced', 'high'] = 'balanced'
    aspect: Literal['16:9', '9:16'] = '16:9'
    fps: Literal[24, 30] = 24
    seed: int = Field(default=1842, ge=0, le=2**31-1)
    director: Literal['auto', 'preset', 'manual'] = 'auto'
    audio: Literal['silent', 'local_voice'] = 'silent'
    demo: bool = False

    @model_validator(mode='after')
    def demo_length(self):
        if self.demo and self.seconds != 15:
            raise ValueError('Demo Pertemuan di Jalan Desa berdurasi tepat 15 detik.')
        return self


class Dialogue(Contract):
    actor: Literal[1, 2]
    text: str = Field(min_length=1, max_length=100)


class Beat(Contract):
    title: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=240)
    camera: Literal['establishing', 'wide', 'tracking', 'two_shot', 'medium', 'close',
                    'extreme_close', 'reaction', 'over_shoulder', 'pov']
    move: Literal['hold', 'push_in', 'pull_out', 'pan_left', 'pan_right', 'drift_up', 'tilt_down', 'rack_focus']
    lead: Literal[1, 2]
    dialogue: Dialogue | None = None


class Direction(Contract):
    version: Literal[1] = 1
    title: str = Field(min_length=2, max_length=100)
    names: tuple[str, str]
    setting: Literal['street', 'home', 'school', 'canteen', 'office']
    emotion: Literal['calm', 'curious', 'worried', 'relieved', 'focused']
    wind: float = Field(ge=0, le=2)
    beats: tuple[Beat, Beat, Beat, Beat]

    @model_validator(mode='after')
    def distinct_names(self):
        keys = [re.sub(r'[\W_]+', '', name.casefold()) for name in self.names]
        if not all(key and 1 <= len(name) <= 40 for key, name in zip(keys, self.names)) or keys[0] == keys[1]:
            raise ValueError('Dibutuhkan dua nama tokoh yang berbeda, masing-masing maksimal 40 karakter.')
        if any(key in {'narator', 'narrator', 'voiceover', 'vo'} for key in keys):
            raise ValueError('Gunakan nama tokoh, bukan label narator.')
        return self


def preset(options: Settings) -> Direction:
    idea = options.idea.casefold()
    setting = 'street' if options.demo else next((value for value, cues in (
        ('street', ('jalan', 'desa', 'street')), ('school', ('sekolah', 'kelas')),
        ('canteen', ('warung', 'pasar', 'kantin')), ('office', ('kantor', 'office')),
        ('home', ('rumah', 'teras')),
    ) if any(cue in idea for cue in cues)), 'street')
    voiced = options.demo or options.audio == 'local_voice'
    return Direction(title=TITLE if options.demo else options.idea[:100],
        names=('Raka', 'Nara'), setting=setting, wind=1.0 if setting == 'street' else 0.,
        emotion='worried' if 'horor' in options.genre.casefold() else 'relieved',
        beats=(
            Beat(title='Suasana', action='Dua tokoh terlihat dalam satu ruang.', camera='wide', move='hold', lead=1),
            Beat(title='Mendekat', action='Tokoh pertama melangkah, melambat dan berhenti.', camera='tracking', move='hold', lead=1),
            Beat(title='Sapaan', action='Tokoh pertama menoleh, tersenyum dan melambaikan tangan.', camera='medium', move='push_in', lead=1,
                 dialogue=Dialogue(actor=1, text='Nara! Selamat sore.' if options.demo else 'Hai, Nara!') if voiced else None),
            Beat(title='Balasan', action='Tokoh kedua berkedip, tersenyum dan membalas sapaan.', camera='reaction', move='hold', lead=2,
                 dialogue=Dialogue(actor=2, text='Sore, Raka. Hati-hati di jalan.' if options.demo else 'Hai, Raka!') if voiced else None),
        ))


def local_json(base: str, path: str, payload=None, *, timeout=3, check_cancel=lambda: None):
    if not LOOPBACK.fullmatch(base):
        raise ValueError('Layanan cinematic harus memakai URL HTTP loopback dengan port eksplisit.')
    base = base.replace('http://localhost:', 'http://127.0.0.1:')
    command = ['curl', '-q', '--silent', '--show-error', '--fail-with-body', '--noproxy', '*',
               '--proto', '=http', '--max-time', str(timeout), '--max-filesize', '2000000']
    body = json.dumps(payload).encode() if payload is not None else None
    if body is not None:
        command.extend(['-H', 'Content-Type: application/json', '--data-binary', '@-'])
    with subprocess.Popen([*command, base + path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        try:
            while True:
                check_cancel()
                try:
                    data, error = process.communicate(input=body, timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    body = None
        except BaseException:
            process.kill()
            process.communicate()
            raise
    if process.returncode:
        detail = error.decode(errors='replace').strip()
        try:
            server_error = json.loads(data).get('error')
        except (ValueError, AttributeError):
            server_error = None
        if isinstance(server_error, str):
            detail = f'{detail}: {server_error[:600]}'
        raise OSError(detail)
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError('Respons Ollama bukan objek JSON.')
    return value


def ollama_url() -> str:
    return os.getenv('CLIPFORGE_CINEMATIC_OLLAMA', 'http://127.0.0.1:11434').rstrip('/')


def installed_models(check_cancel=lambda: None) -> list[dict]:
    source = local_json(ollama_url(), '/api/tags', check_cancel=check_cancel)
    models = [row for row in source.get('models', []) if row.get('name') and row.get('size', 0) > 0
              and not row.get('remote_model') and not row.get('remote_host')
              and 'cloud' not in row['name'].lower() and 'embed' not in row['name'].lower()]
    return sorted(models, key=lambda row: (row['size'], row['name']))


def select_model(check_cancel=lambda: None):
    configured = os.getenv('CLIPFORGE_CINEMATIC_MODEL', '').strip()
    models = [row for row in installed_models(check_cancel) if not configured or row['name'] == configured]
    for model in models[:12]:
        check_cancel()
        detail = local_json(ollama_url(), '/api/show', {'model': model['name']}, check_cancel=check_cancel)
        license_text = detail.get('license') or ''
        if ('completion' in detail.get('capabilities', []) and not detail.get('remote_host')
                and re.match(r'\s*Apache License\s+Version 2\.0\b', license_text, re.I)):
            return dict(model, license='Apache-2.0')
    raise ValueError('Tidak ada model Ollama lokal dengan kemampuan completion dan lisensi Apache-2.0 terverifikasi.')


def author(options: Settings, check_cancel=lambda: None) -> tuple[Direction, dict]:
    if options.demo or options.director == 'preset':
        return preset(options), {'provider': 'prepared_preset', 'attempts': 0}
    schema = Direction.model_json_schema()
    system = (
        'Anda director film fiksi berbahasa Indonesia. Tulis hanya JSON sesuai skema. Dua tokoh '
        'dalam satu lokasi. Empat beat fisik yang sudah tersedia: pengenalan ruang, berjalan lalu '
        'berhenti, menoleh dan memberi gestur percakapan (melambai, mengangguk, menunjuk, mengangkat bahu, '
        'atau berjabat tangan setelah berhenti), '
        'kemudian reaksi dan balasan. Jangan rancang aksi fisik lain. '
        'Sesuaikan judul, lokasi, nama, emosi dan dialog sangat pendek dengan ide. '
        'Pakai kata kerja gestur yang eksplisit. Kamera, lead, gestur, emosi dan angin dipakai renderer. '
        'Jangan keluarkan kode, link, path atau perintah.'
    )
    if options.audio == 'local_voice':
        system += ' Isi minimal satu dialog, maksimal enam kata per giliran.'
    attempts = 0
    model = None
    try:
        model = select_model(check_cancel)
        correction = ''
        for attempts in (1, 2):
            check_cancel()
            raw = local_json(ollama_url(), '/api/chat', {
                'model': model['name'], 'stream': False, 'format': schema, 'think': False, 'keep_alive': 0,
                'messages': [{'role': 'system', 'content': system},
                             {'role': 'user', 'content': f'Genre: {options.genre}. Ide: {options.idea}\n{correction}'}],
                'options': {'temperature': 0, 'seed': options.seed, 'num_ctx': 4096, 'num_predict': 1250},
            }, timeout=75, check_cancel=check_cancel)
            check_cancel()
            try:
                message = raw.get('message')
                if not isinstance(message, dict) or not isinstance(message.get('content'), str):
                    raise ValueError('Pesan Ollama tidak berisi teks.')
                text = message['content'].strip()
                text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
                direction = Direction.model_validate_json(text)
                if options.audio == 'local_voice' and not any(beat.dialogue for beat in direction.beats):
                    raise ValueError('Ekspor bersuara memerlukan dialog.')
            except ValueError:
                correction = 'Respons sebelumnya gagal validasi. Isi seluruh field wajib dan gunakan hanya nilai enum skema.'
            else:
                return direction, {'provider': 'ollama', 'model': model['name'], 'digest': model.get('digest'),
                                   'license': model['license'], 'attempts': attempts}
        raise ValueError('JSON Ollama tidak lolos validasi setelah dua percobaan.')
    except (OSError, ValueError) as error:
        selected = f' ({model["name"]})' if model else ''
        raise ValueError(f'Director Ollama{selected} gagal: {error}') from error
