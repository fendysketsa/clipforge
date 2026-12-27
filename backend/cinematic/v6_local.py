"""Local hardware probes and sequential execution of a licensed Ollama model."""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from gpu_lease import generation_gpu
from pydantic import ValidationError
from resource_manager import sample as system_load

from .local_director import local_json, ollama_url, select_model
from .v6_schema import Story
from .v6_world import compile_story

MIB = 1024**2


def _ram():
    try:
        memory = dict(line.partition(': ')[::2]
                      for line in Path('/proc/meminfo').read_text().splitlines())
        total, available = (int(memory[key].split()[0]) // 1024
                            for key in ('MemTotal', 'MemAvailable'))
    except (OSError, KeyError, ValueError):
        return None, None
    try:
        root = Path('/sys/fs/cgroup')
        limit = int((root / 'memory.max').read_text())
        used = int((root / 'memory.current').read_text())
    except (OSError, ValueError):
        return total, available
    return min(total, limit//MIB), min(available, max(0, (limit-used)//MIB))


def _gpus():
    visible = os.getenv('CUDA_VISIBLE_DEVICES')
    if visible in {'', '-1'} or os.getenv('NVIDIA_VISIBLE_DEVICES') in {'none', 'void'}:
        return []
    try:
        output = subprocess.check_output([
            'nvidia-smi', '--query-gpu=index,uuid,name,memory.total,memory.free', '--format=csv,noheader,nounits',
        ], timeout=3, stderr=subprocess.DEVNULL, text=True)
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    configured = {x.strip() for x in visible.split(',')} if visible is not None else None
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        try:
            index, uuid, name, total, free = row
            if configured is None or index in configured or uuid in configured:
                found.append(dict(index=int(index), name=name, total_mib=int(total), free_mib=int(free)))
        except ValueError:
            continue
    return found


def hardware(path):
    total, available = _ram()
    usage = system_load()
    return dict(cpu_threads=len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count(),
                cpu_percent=usage.cpu_percent,
                ram_total_mib=total, ram_available_mib=available, gpus=_gpus(),
                disk_free_mib=shutil.disk_usage(path).free // MIB,
                ffmpeg=bool(shutil.which('ffmpeg') and shutil.which('ffprobe')))


def choose_device(model_size, host, context_size):
    estimated_mib = (model_size + MIB-1)//MIB + max(1024, context_size//8)
    best_vram = max((gpu['free_mib'] for gpu in host['gpus']), default=0)
    if best_vram >= estimated_mib:
        return 'gpu'
    available = host['ram_available_mib']
    # Let Ollama place layers where they fit instead of pinning a nearly
    # fitting quantized model to CPU. Leave host room for its non-GPU layers.
    if (best_vram >= max(2048, estimated_mib*.65)
            and (available is None or available >= max(1536, estimated_mib-best_vram+1024))):
        return 'hybrid'
    if available is not None and available < estimated_mib:
        raise ValueError(f'Model membutuhkan sekitar {estimated_mib} MiB; RAM bebas tidak cukup untuk CPU.')
    return 'cpu'


def model_status():
    try:
        model = select_model()
    except (OSError, ValueError) as error:
        return {'ready': False, 'error': str(error)}
    return {'ready': True, 'name': model['name'], 'license': model['license'], 'size_bytes': model['size']}


def _model_schema(max_seconds):
    schema = Story.model_json_schema()
    scene = schema['$defs']['Scene']
    # Defaults are convenient for authored data. They would make Ollama's
    # grammar allow a storyboard with references but no declarations.
    schema['required'] = [*schema['required'], 'characters', 'props']
    scene['required'] = [*scene['required'], 'time_of_day', 'atmosphere', 'actors', 'props', 'dialogue', 'actions']
    scene['properties']['seconds']['maximum'] = max_seconds
    # Fine camera moves are an editable art-direction control. The planner
    # continues to specify framing and subject without emitting camera curves.
    schema['$defs']['Shot']['properties'].pop('camera')
    schema['$defs'].pop('Camera')
    # Automatic plans establish objects at their first rostered location.
    # An authored plan can still declare an explicit pre-scene location.
    schema['$defs']['Prop']['properties'].pop('initial_location')
    scene['properties'].pop('motes')
    schema['$defs'].pop('Motes')
    return schema


def _chat(options, model, device, feedback, context_size, check_cancel):
    system = (
        'Anda director storyboard animasi. Ubah naskah menjadi JSON sesuai skema. '
        'Pertahankan nama, genre, peristiwa, dialog dan maksud cerita. Setiap scene harus punya tujuan naratif dan shot '
        'yang menunjukkan aksi atau reaksi relevan. Jumlah tokoh/scene mengikuti naskah. '
        'Arahkan gambarnya dengan imajinasi: pilih motif visual dari elemen naskah (siluet, bentuk, warna, pantulan, '
        'atau ruang kosong), lalu gunakan framing yang berbeda ketika informasi atau emosi berubah. '
        'Tulis komposisi konkret dan alasan cut di shots.purpose; pilih insert atau reaksi hanya bila punya fungsi. '
        'Arah visual boleh ekspresif tanpa menambah kejadian, tokoh, dialog, atau objek cerita baru. '
        'Untuk setiap scene, isi direction secara ringkas: staging (urutan gerak/reaksi spesifik naskah), '
        'visual_motif (elemen naskah yang menjadi fokus gambar), light (sumber atau suasana cahaya), '
        'sound (suara, dialog, atau jeda yang dimaksud), continuity (apa yang harus konsisten ke adegan berikut). '
        'Gunakan null jika detail tidak relevan. Pertahankan detail penting; jangan menyingkat isi dialog. '
        'Daftarkan setiap tokoh dan objek yang dirujuk di characters/props, lalu salin ID yang sama '
        'ke roster scene dan semua referensi. ID kecil ASCII seperti aktor_a. Untuk shot grup pakai subject null. '
        'Anatomi pemeran berupa jenis tubuh atau spesies, misalnya manusia dewasa; pisahkan dari pakaian dan gaya. '
        'Pisahkan nama lokasi, waktu (time_of_day) dan kondisi ruang/cuaca (atmosphere). '
        'Isi waktu dan kondisi yang disebut dalam naskah; null berarti tidak disebut atau diwarisi. '
        'scenes.dialogue/actions memakai detik lokal, '
        'start < end <= scene.seconds. Jangan tumpang-tindihkan aksi badan atau tangan yang sama. '
        'Aksi yang belum dimulai atau tidak disebut tidak perlu ditambahkan; arrays kosong boleh. '
        'Position adalah dua angka normalisasi 0..1. Untuk berpindah lokasi sertakan placements pada scene baru. '
        'Untuk tokoh yang mulai berjalan, isi placements dengan titik asal sesuai naskah; position pada walk '
        'adalah titik tujuan, bukan titik asal. Stop mempertahankan titik tujuan; jangan beri posisi berbeda. '
        'Daftarkan objek relevan dalam props dan salin ID ke roster scene. Lokasi awal objek mengikuti '
        'scene pertama yang memuatnya; setelah itu objek hanya berpindah lewat aksi. '
        'walk/run/move memerlukan position. Untuk ambil, pegang, letakkan atau serahkan, pakai pick_up/hold/put_down/pass, '
        'target ID objek, hand left/right, put_down dengan position, pass dengan recipient. '
        'Jika aksi lain memang penting, tuliskan kind yang spesifik; jangan mengubah maknanya menjadi gesture. '
        'Berikan respons ringkas; abaikan properti opsional yang tidak perlu. Jangan hasilkan kode, perintah atau URL.'
    )
    tuning = {'temperature': 0, 'seed': options.seed, 'num_ctx': context_size,
              'num_predict': min(context_size//2, 5000)}
    if device == 'cpu':
        tuning['num_gpu'] = 0
    target = f' Target durasi: {options.target_seconds} detik.' if options.target_seconds is not None else ''
    direction = (f'\nArahan visual (komposisi saja): {options.visual_direction.strip()}'
                 if options.visual_direction and options.visual_direction.strip() else '')
    messages = [
        {'role': 'system', 'content': system},
        {'role': 'user', 'content': (
            f'Batas total: {options.max_seconds} detik.{target} FPS: {options.fps}.'
            f'{direction}\nNaskah:\n{options.script}'
        )},
    ]
    if feedback:
        previous, error = feedback
        if previous:
            messages.append({'role': 'assistant', 'content': previous[:4400]})
        messages.append({'role': 'user', 'content': f'Perbaiki respons sebelumnya. Kirim JSON lengkap: {error}'})
    return local_json(ollama_url(), '/api/chat', {
        'model': model['name'], 'stream': False, 'format': _model_schema(options.max_seconds),
        'keep_alive': 0, 'think': False, 'options': tuning,
        'messages': messages,
    }, timeout=180, check_cancel=check_cancel)


def _parse_story(content, fps=24, max_seconds=None):
    if not isinstance(content, str):
        raise ValueError('Model tidak mengembalikan teks JSON.')
    data = json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip()))
    if not isinstance(data, dict):
        raise ValueError('Respons model bukan objek storyboard.')

    def rows(record, key):
        values = record.get(key)
        return [value for value in values if isinstance(value, dict)] if isinstance(values, list) else []

    def normal(value):
        return re.sub(r'[\W_]+', '', value.casefold()) if isinstance(value, str) else ''

    people, objects = rows(data, 'characters'), rows(data, 'props')
    actor_ids = {item['id'] for item in people if isinstance(item.get('id'), str)}
    prop_ids = {item['id'] for item in objects if isinstance(item.get('id'), str)}
    ids = actor_ids | prop_ids
    aliases = {}
    for item in (*people, *objects):
        identity = item.get('id')
        if not isinstance(identity, str):
            continue
        for key in (normal(identity), normal(item.get('name'))):
            if key:
                aliases.setdefault(key, set()).add(identity)

    repairs = []
    scenes = rows(data, 'scenes')

    def cover_timed_cues(scene):
        # Retain authored timestamps from the model if the declared scene
        # was shorter than its own cues, but never exceed the project budget.
        length = scene.get('seconds')
        if max_seconds is None or type(length) not in (int, float) or length < .5:
            return
        ends = [row.get('end') for row in (*rows(scene, 'dialogue'), *rows(scene, 'actions'))]
        needed = max((end for end in ends if type(end) in (int, float)), default=length)
        if needed <= length + 1/fps:
            return
        total = sum(max(length, needed) if other is scene else other['seconds'] for other in scenes
                    if type(other.get('seconds')) in (int, float))
        if total <= max_seconds:
            scene['seconds'] = needed
            repairs.append('scene_covers_timed_cues')

    def resolve(value):
        if not isinstance(value, str) or value in ids:
            return value
        matches = aliases.get(normal(value), ())
        if len(matches) == 1:
            canonical, = matches
            repairs.append('reference_alias')
            return canonical
        return value

    for scene in scenes:
        cover_timed_cues(scene)
        for key in ('actors', 'props'):
            if isinstance(scene.get(key), list):
                scene[key] = [resolve(item) for item in scene[key]]
        referenced = []
        for key, fields in (('placements', ('actor',)), ('dialogue', ('actor',)),
                            ('actions', ('actor', 'target', 'recipient')), ('shots', ('subject',))):
            for row in rows(scene, key):
                for field in fields:
                    if field in row:
                        row[field] = resolve(row[field])
                # Wide framing does not require a subject. Drop an unresolved
                # label here, but never guess the target of a close-up or action.
                subject = row.get('subject')
                if (key == 'shots' and row.get('framing') in {'wide', 'establishing'}
                        and isinstance(subject, str) and subject not in ids):
                    row['subject'] = None
                    repairs.append('optional_wide_subject')
                if key in {'actions', 'dialogue'}:
                    start, end, length = row.get('start'), row.get('end'), scene.get('seconds')
                    if all(type(value) in (int, float) for value in (start, end, length)):
                        if start < length < end <= length + 1/fps:
                            row['end'] = length
                            repairs.append('frame_rounding')
                        elif key == 'actions' and 0 <= start == end <= length:
                            if end + 1/fps <= length:
                                row['end'] = end + 1/fps
                            elif start >= 1/fps:
                                row['start'] = start - 1/fps
                            repairs.append('single_frame_action')
                referenced.extend(row[field] for field in fields if isinstance(row.get(field), str))
        # A shot, dialogue or action can already name a globally declared
        # entity even when the model omitted it from this scene's roster.
        for field, allowed in (('actors', actor_ids), ('props', prop_ids)):
            roster = scene.get(field, [])
            if not isinstance(roster, list):
                continue
            for identity in referenced:
                if identity in allowed and identity not in roster:
                    roster.append(identity)
                    repairs.append('scene_roster')
            if roster:
                scene[field] = roster
    return Story.model_validate(data), repairs


def _issue(error):
    if isinstance(error, ValidationError):
        return '; '.join(
            f'{"/".join(map(str, item["loc"]))}: {item["msg"]}'
            for item in error.errors(include_url=False, include_input=False)[:3]
        )[:450]
    return str(error)[:450]


def plan_story(options, folder, check_cancel, *, compact=False):
    def authored(reason=None):
        compile_story(options.story, options, check_cancel=check_cancel)
        return options.story, {'provider': 'authored', 'fallback_reason': reason}

    if options.planner == 'authored':
        return authored()
    try:
        with generation_gpu(timeout=120, check_cancel=check_cancel):
            model = select_model(check_cancel)
            context = 4096 if len(options.script) <= 1000 else 8192 if len(options.script) < 4000 else 16384
            device = choose_device(model['size'], hardware(folder), context)
            compact_issue = None
            from . import v6_beat_plan
            if (compact and len(options.script) <= 4500 and not options.visual_direction
                    and not v6_beat_plan.TIMESTAMP.search(options.script)):
                try:
                    story = v6_beat_plan.request(
                        options, model, device, context,
                        lambda payload, cancel: local_json(ollama_url(), '/api/chat', payload, timeout=125, check_cancel=cancel),
                        check_cancel,
                    )
                except (KeyError, OSError, TypeError, ValueError) as error:
                    compact_issue = _issue(error)
                else:
                    return story, dict(provider='ollama', model=model['name'], license=model['license'],
                                       model_digest=model.get('digest'), device_policy=device, attempts=1,
                                       cpu_recovery=False, repairs=[], strategy='beat_layout')
            feedback, attempts, cpu_retry = None, 0, False
            while attempts < 2:
                check_cancel()
                try:
                    raw = _chat(options, model, device, feedback, context, check_cancel)
                except OSError as error:
                    message = str(error).lower()
                    if device == 'cpu' or not any(term in message for term in (
                            'out of memory', 'cuda', 'vram', 'allocate', 'requires more system memory')):
                        raise
                    device = choose_device(model['size'], {**hardware(folder), 'gpus': []}, context)
                    cpu_retry = True
                    continue
                attempts += 1
                content = ''
                try:
                    content = raw['message']['content']
                    story, repairs = _parse_story(content, options.fps, options.max_seconds)
                    seen = set()
                    for scene in story.scenes:
                        entrances = {action.actor for action in scene.actions if action.kind in {'walk','run','move'}}
                        missing = entrances-seen-{place.actor for place in scene.placements}
                        if missing:
                            raise ValueError(f'{scene.id}: placements perlu titik asal saat pertama berjalan: '
                                             + ', '.join(sorted(missing)))
                        seen.update(scene.actors)
                    # A short single-scene draft can fill the requested runtime
                    # without stretching dialogue or actions beyond their cues.
                    target = options.target_seconds
                    if target is not None and len(story.scenes) == 1 and story.scenes[0].seconds < target:
                        scene = story.scenes[0].model_copy(update={'seconds': float(target)})
                        story = story.model_copy(update={'scenes': [scene]})
                        repairs.append('single_scene_target_padding')
                    compile_story(story, options, check_cancel=check_cancel)
                except (KeyError, TypeError, ValueError) as error:
                    feedback = (content if isinstance(content, str) else '', _issue(error))
                else:
                    return story, dict(provider='ollama', model=model['name'], license=model['license'],
                                        model_digest=model.get('digest'), device_policy=device, attempts=attempts,
                                        cpu_recovery=cpu_retry, repairs=repairs,
                                        **({'compact_issue': compact_issue} if compact_issue else {}))
            raise ValueError(feedback[1])
    except (OSError, ValueError) as error:
        if options.story is not None:
            return authored(str(error)[:450])
        raise ValueError(f'Planning lokal belum berhasil: {error}. Gunakan storyboard authored bila perlu.') from error
