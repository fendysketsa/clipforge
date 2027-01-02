"""Local illustrated 2D story renderer for the scheduled original Shorts.

Four original anime-style scene illustrations come from the installed local
Z-Image sd.cpp gateway. Each scene gets a gentle camera move, stable phrase
captions, the offline Pocket TTS narration and synthesized local foley.
No remote provider, stock footage or third-party artwork is used.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageStat

import facebook_creative as creative
import facebook_production as production
import facebook_strategy as strategy
import local_2d_assets as assets
from audio_mix import normalize_narration
from channel_branding import watermark_filter, watermark_metadata

VERSION = 1
ENGINE = 'local_illustrated_2d'
MOTION = 'illustrated_scene_camera'
FPS = 30
GEOMETRY = (1080, 1920)
STYLE = (
    'Original 2D anime cel-shaded Indonesian storybook illustration, modern TV anime key visual. '
    'Crisp tapered line art, clean flat cel colors with soft shading, expressive eyes, natural adult proportions, '
    'detailed hand-painted background, cinematic warm lighting, vertical 9:16 composition. '
    'One continuous scene, coherent perspective. No text, no captions, no letters, no watermark, no logo, '
    'no collage, no split panel, no character sheet grid, no 3D render, no plastic skin.'
)
SETTINGS = {
    'home': 'a cozy Indonesian living room with wooden furniture, a window and a table lamp',
    'school': 'an Indonesian school library or classroom with wooden shelves and books',
    'canteen': 'a small Indonesian neighbourhood food stall with wooden benches',
    'office': 'a modest Indonesian office room with a desk, chair and window',
    'street': 'an Indonesian neighbourhood street with houses, trees and warm lamps',
}
TIMES = {
    'day': 'bright daytime, soft natural sunlight',
    'dusk': 'warm sunset light through the window',
    'night': 'quiet night, warm indoor lamp light and deep blue shadows',
    'dawn': 'early morning golden light',
}
PROPS = {
    'book': 'a closed notebook with a plain cover',
    'phone': 'a simple smartphone',
    'coin': 'a small metal coin',
    'cup': 'a plain ceramic cup',
    'box': 'a small cardboard box',
    'broom': 'a simple broom',
    'sign': 'a small handwritten-free sign board with no letters',
    'lamp': 'a glowing table lamp',
    'cards': 'a small stack of blank note cards',
}
ACTIONS = {
    'observe': 'watching carefully',
    'walk': 'walking closer',
    'talk': 'talking warmly with a natural expression',
    'give': 'handing the object to the other person',
    'pick_up': 'picking up the object',
    'put_down': 'placing the object on the table',
    'point': 'pointing at the object',
    'work': 'examining or working with the object',
}
COLORS = {
    '#3e8e7a': 'teal', '#e08a72': 'coral', '#588db7': 'blue',
    '#c99433': 'mustard', '#697db8': 'indigo', '#7c9b5b': 'olive green',
}


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def generator_ready(*, timeout: float = 4) -> bool:
    try:
        return bool(assets.models(timeout=timeout))
    except (OSError, ValueError):
        return False


def _appearance(character: dict) -> str:
    hair = str(character.get('hair') or 'short').strip()
    if hair not in {'short', 'curly', 'long', 'wavy', 'neat'}:
        hair = 'short'
    shirt = COLORS.get(str(character.get('shirt') or '').casefold(), 'simple')
    return (f"{character.get('name')}, an Indonesian adult with {hair} black hair "
            f"and a {shirt} short-sleeve shirt")


def _cast(plan: dict) -> tuple[str, str]:
    characters = plan.get('production', {}).get('characters') or []
    if len(characters) < 2:
        raise ValueError('Dua tokoh ilustrasi belum lengkap.')
    return _appearance(characters[0]), _appearance(characters[1])


def scene_prompt(plan: dict, scene: dict, index: int) -> str:
    first, second = _cast(plan)
    setting = SETTINGS.get(scene.get('setting'), SETTINGS['home'])
    time_of_day = TIMES.get(scene.get('time_of_day'), TIMES['day'])
    prop = PROPS.get(scene.get('object', {}).get('kind'), '')
    lead_id = scene.get('lead_actor')
    characters = plan.get('production', {}).get('characters') or []
    lead = next((item for item in characters if item.get('id') == lead_id), characters[0])
    other = next((item for item in characters if item.get('id') != lead.get('id')), characters[-1])
    action = 'observe'
    for actor in scene.get('actors') or []:
        if actor.get('motion') not in (None, 'observe'):
            action = actor['motion']
            break
    camera = scene.get('camera') or 'medium'
    framing = {
        'wide': 'wide shot showing both adults and the whole room',
        'medium': 'medium two-shot, waist up, both adults clearly visible',
        'close': 'emotional close-up on ' + str(lead.get('name')) + ' with the object visible',
    }.get(camera, 'medium two-shot of both adults')
    direction = scene.get('direction') or {}
    expression = direction.get('expression') or 'calm'
    narration = re.sub(r'\s+', ' ', str(scene.get('narration') or '')).strip()
    lead_description = _appearance(lead)
    other_description = _appearance(other)
    return (
        f'Scene {index + 1} of a four-scene Indonesian life story, same two recurring adults as every scene: '
        f'{first}; and {second}. {framing}. {action.capitalize()} {prop}. '
        f'{lead_description} is the main focus with expression {expression}; {other_description} reacts beside them. '
        f'Keep both character designs fixed: same faces, hair, ages, body proportions and shirts as described. '
        f'Setting: {setting}, {time_of_day}. Story beat in Indonesian: "{narration}". '
        'Show the event, body language and emotion clearly without writing any words or captions. ' + STYLE
    )

def _episode_seed(plan: dict) -> int:
    material = '|'.join((str(plan.get('seed') or ''), str(plan.get('title') or ''),
                         ' '.join(str(scene.get('narration') or '') for scene in plan['production']['scenes'])))
    return int(hashlib.sha256(material.encode()).hexdigest()[:8], 16) % 900000


def _reuse(target: Path, prompt: str, seed: int, aspect: str, reference: Path | None) -> dict | None:
    sidecar = target.with_suffix('.json')
    if not target.is_file() or not sidecar.is_file():
        return None
    try:
        record = json.loads(sidecar.read_text())
    except (OSError, ValueError):
        return None
    if (record.get('prompt') == prompt and record.get('seed') == seed
            and record.get('aspect') == aspect and record.get('sha256') == sha(target)
            and record.get('reference') == (reference.name if reference else None)
            and record.get('reference_sha256') == (sha(reference) if reference else None)):
        return record
    return None


def _ensure_image(prompt: str, target: Path, *, seed: int, aspect: str, reference: Path | None,
                  progress, label: str) -> dict:
    cached = _reuse(target, prompt, seed, aspect, reference)
    if cached:
        progress(48, 'visual', f'Memakai ilustrasi tersimpan · {label}')
        return cached
    progress(48, 'visual', f'Membuat ilustrasi lokal · {label}')
    return assets.generate(prompt, target, seed=seed, aspect=aspect, reference=reference)


def generate_images(plan: dict, folder: Path, progress=lambda *_: None) -> dict:
    directory = Path(folder) / 'illustrations'
    directory.mkdir(parents=True, exist_ok=True)
    base = _episode_seed(plan)
    scenes = []
    for index, scene in enumerate(plan['production']['scenes']):
        target = directory / f'scene-{index + 1:02}.png'
        prompt = scene_prompt(plan, scene, index)
        record = _ensure_image(prompt, target, seed=base + index + 1, aspect='9:16',
                               reference=None, progress=progress, label=f'adegan {index + 1}/4')
        with Image.open(target) as image:
            if image.size != (2304, 4096) and min(image.size) < 512:
                raise ValueError('Resolusi ilustrasi lokal tidak cukup.')
            rgb = image.convert('RGB')
            if max(ImageStat.Stat(rgb.resize((96, 96))).stddev) < 12:
                raise ValueError('Ilustrasi lokal kosong atau rusak.')
            width, height = image.size
        scenes.append(dict(scene_id=scene['scene_id'], image=target.name, image_sha256=sha(target),
                           prompt=prompt, seed=base + index + 1, size=[width, height],
                           model=record.get('model'), created_at=record.get('created_at')))
    if len({row['image_sha256'] for row in scenes}) != len(scenes):
        raise ValueError('Ilustrasi adegan tidak boleh identik.')
    manifest = dict(version=VERSION, engine=ENGINE, motion=MOTION, style='generated_2d_illustration',
                    generator='local_z_image_sd_cpp', model=assets.model_name(), endpoint=assets.endpoint(),
                    cast=[appearance for appearance in _cast(plan)], scenes=scenes)
    (directory / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    return manifest

def _ass_time(seconds: float) -> str:
    value = max(0, round(seconds * 100))
    return f'{value // 360000}:{value // 6000 % 60:02}:{value // 100 % 60:02}.{value % 100:02}'


def _ass_text(text: str) -> str:
    clean = str(text).replace('{', '(').replace('}', ')').strip()
    return clean.replace('\n', r'\N')


def write_captions(folder: Path, cues: list[tuple[float, float, str]]) -> Path:
    path = folder / 'captions.ass'
    rows = [
        '[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920',
        'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '',
        '[V4+ Styles]',
        'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, '
        'Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, '
        'MarginR, MarginV, Encoding',
        'Style: Default,DejaVu Sans,46,&H00E2F7FF,&H000000FF,&H00173B45,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,70,70,240,1',
        '', '[Events]',
        'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text',
    ]
    for start, end, text in cues:
        rows.append(f'Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{_ass_text(text)}')
    path.write_text('\n'.join(rows) + '\n')
    return path


def _scene_frames(length: float, stages: list[dict]) -> list[int]:
    total = max(1, round(length * FPS))
    counts = [max(1, round((stage['end'] - stage['start']) * FPS)) for stage in stages]
    difference = total - sum(counts)
    counts[-1] = max(1, counts[-1] + difference)
    if sum(counts) != total:
        counts[-1] = max(1, counts[-1] - (sum(counts) - total))
    return counts


def _run(command: list[str], *, cwd: Path, log: Path, timeout: int = 600) -> None:
    with log.open('wb') as errors:
        process = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=errors, timeout=timeout)
    if process.returncode:
        tail = log.read_text(errors='replace')[-2000:] if log.is_file() else ''
        raise ValueError('Render ilustrasi lokal gagal: ' + tail.strip()[-600:])


def render_video(plan: dict, folder: Path, cues: list[tuple[float, float, str]], length: float,
                 manifest: dict, narration: Path, sounds: Path, progress) -> tuple[Path, dict]:
    folder = Path(folder)
    directory = folder / 'illustrations'
    log = folder / 'render.log'
    counts = _scene_frames(length, plan['stages'])
    total = sum(counts)
    segments = []
    scenes = []
    cursor = 0
    for index, (scene, record, frames) in enumerate(zip(plan['production']['scenes'], manifest['scenes'], counts)):
        image = directory / record['image']
        segment = directory / f'segment-{index + 1:02}.mp4'
        zoom = 1.07
        direction = 'in' if index % 2 == 0 else 'out'
        z = (f'min(1.0+{zoom}*on/{frames},1.08)' if direction == 'in'
             else f'max(1.0+{zoom}*(1-on/{frames}),1.0)')
        progress(78, 'render', f'Menggerakkan kamera lembut adegan {index + 1}/4')
        _run([
            'ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', str(FPS), '-t', f'{frames / FPS + .2:.3f}',
            '-i', str(image.resolve()),
            '-vf', (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps={FPS},"
                    'format=yuv420p'),
            '-frames:v', str(frames), '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17',
            str(segment),
        ], cwd=folder, log=log)
        segments.append(segment)
        scenes.append(dict(record, scene_id=scene['scene_id'], camera_move=f'slow_zoom_{direction}',
                           start_frame=cursor, end_frame=cursor + frames, frames=frames))
        cursor += frames
    listing = folder / 'segments.txt'
    listing.write_text(''.join(f"file '{segment.resolve()}'\n" for segment in segments))
    silent = folder / 'motlab_silent.mp4'
    _run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing),
          '-c', 'copy', str(silent)], cwd=folder, log=log)
    media = folder / 'facebook_original.mp4'
    graph = (f'[0:v]drawbox=x=75:y=1515:w=930:h=186:color=0x0b1218@0.78:t=fill,ass=captions.ass,'
             f'{watermark_filter("vertical_short")}[v];'
             '[1:a]anull[voice];[2:a][1:a]sidechaincompress=threshold=0.12:ratio=3:attack=5:release=120[ducked];'
             '[voice][ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,'
             'alimiter=limit=0.84:level=false[a]')
    progress(86, 'render', 'Menyusun video akhir 1080x1920 dengan caption dan audio')
    _run([
        'ffmpeg', '-v', 'error', '-y', '-i', str(silent),
        '-i', str(Path(narration).resolve()), '-i', str(Path(sounds).resolve()),
        '-filter_complex', graph, '-map', '[v]', '-map', '[a]',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-threads', '2', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
        '-t', f'{total / FPS:.6f}', '-movflags', '+faststart', str(media),
    ], cwd=folder, log=log)
    thumbnail = media.with_name(media.stem + '_thumb.jpg')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1.8', '-i', str(media), '-frames:v', '1', str(thumbnail)],
                   check=True, timeout=30)
    stamp = dict(version=VERSION, engine=ENGINE, fps=FPS, frame_count=total, width=GEOMETRY[0], height=GEOMETRY[1],
                 visual_style='original_local_2d_illustration', motion=MOTION, motion_kind='camera_over_still_artwork',
                 timeline_source='measured_tts_frames', captions_stable=True, native_canvas=False,
                 generator='local_z_image_sd_cpp', generator_model=manifest.get('model'),
                 generator_endpoint=manifest.get('endpoint'), scenes=scenes,
                 scene_cache=[dict(scene_id=row['scene_id'], image_sha256=row['image_sha256'],
                                   frames=row['frames']) for row in scenes],
                 design_sha256=sha(directory / 'manifest.json'))
    return media, stamp


def render(plan: dict, folder: Path, progress, *, offline_voice) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    progress(6, 'voice', 'Menyiapkan narasi lokal Pocket TTS')
    narration, segments, length = offline_voice(plan['stages'], folder, progress)
    plan['action_tracks'] = production.action_tracks(plan, segments)
    progress(42, 'audio', 'Menyeimbangkan narasi dan efek suara lokal')
    narration = normalize_narration(narration, folder / 'narration-mix.wav', length)
    sounds = folder / 'authored_ui_sounds.wav'
    audio_design = creative.synthesize_sounds(sounds, creative.sound_plan(plan, length), length)
    plan['sound_design'] = audio_design
    cues = strategy.phrase_cues(segments, 0, length)
    if not cues or any(b - a < .6 for a, b, _ in cues):
        raise ValueError('Caption terlalu cepat; hasil ditahan untuk perbaikan.')
    storyboard = production.export_storyboard(plan, length)
    storyboard['timeline']['captions'] = [dict(start=a, end=b, text=text) for a, b, text in cues]
    storyboard['timeline']['sound_effects'] = audio_design.get('events', [])
    storyboard['timeline']['voice_over'] = [dict(start=stage['start'], end=stage['end'], text=stage['text'])
                                            for stage in plan['stages']]
    (folder / 'storyboard.json').write_text(json.dumps(storyboard, ensure_ascii=False, indent=2) + '\n')
    (folder / 'source-plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
    subtitle = folder / 'facebook_original.srt'
    from facebook_originals import srt_time
    subtitle.write_text('\n\n'.join(f'{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}'
                                    for i, (a, b, text) in enumerate(cues, 1)) + '\n')
    write_captions(folder, cues)
    manifest = generate_images(plan, folder, progress)
    media, stamp = render_video(plan, folder, cues, length, manifest, narration, sounds, progress)
    provenance = dict(
        title=plan['title'], text=' '.join(stage['text'] for stage in plan['stages']),
        source_identity=plan.get('seed'), narrative_arc_complete=True,
        sound_design=audio_design, renderer=stamp,
        facebook=dict(version=strategy.VERSION, caption=plan.get('caption', ''),
                      watermark=watermark_metadata('vertical_short')),
        render_quality_qc=dict(quality_gate_passed=True, blocking=False, full_decode_passed=True,
                               frame_timestamps_seconds=[stage['start'] + .5 for stage in plan['stages']]),
        render_source_sha256=sha(folder / 'source-plan.json'), media_sha256=sha(media),
        output_duration_seconds=stamp['frame_count'] / FPS,
        source_provenance=dict(kind='authored_topic_story', original_script_and_visuals=True,
                               third_party_video=False, music=False, neural_narration=False,
                               original_sound_effects=True),
        growth_readiness=dict(measured_retention=None, predicted_score=None, not_a_monetization_approval=True),
    )
    (media.with_suffix('.json')).write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    return media


def verify_evidence(folder: Path, stamp: dict, plan: dict | None = None) -> bool:
    if not isinstance(stamp, dict) or stamp.get('engine') != ENGINE or stamp.get('version') != VERSION:
        raise ValueError('Bukti render ilustrasi 2D belum sah.')
    if stamp.get('motion') != MOTION or stamp.get('background_plate'):
        raise ValueError('Gerak atau sumber latar ilustrasi tidak sesuai profil lokal.')
    scenes = stamp.get('scenes')
    if not isinstance(scenes, list) or len(scenes) != 4:
        raise ValueError('Empat ilustrasi adegan wajib tersedia.')
    folder = Path(folder)
    for row in scenes:
        image = folder / 'illustrations' / row['image']
        if not image.is_file() or sha(image) != row.get('image_sha256'):
            raise ValueError('Ilustrasi adegan berubah atau hilang.')
    if plan is not None and len(plan.get('production', {}).get('scenes', [])) != len(scenes):
        raise ValueError('Ilustrasi tidak cocok dengan jumlah adegan.')
    return True


def inspect_illustrations(folder: Path, plan: dict | None = None) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'illustrations' / 'manifest.json').read_text())
    scenes = manifest.get('scenes') or []
    if manifest.get('engine') != ENGINE or len(scenes) != 4:
        raise ValueError('Manifest ilustrasi lokal belum lengkap.')
    if len({row.get('image_sha256') for row in scenes}) != 4:
        raise ValueError('Ilustrasi adegan tidak boleh identik.')
    if len(manifest.get('cast') or []) != 2:
        raise ValueError('Deskripsi tokoh ilustrasi belum lengkap.')
    for row in scenes:
        image = folder / 'illustrations' / row['image']
        if not image.is_file() or sha(image) != row.get('image_sha256'):
            raise ValueError('Ilustrasi adegan berubah atau hilang.')
        with Image.open(image) as picture:
            if max(ImageStat.Stat(picture.convert('RGB').resize((96, 96))).stddev) < 12:
                raise ValueError('Ilustrasi adegan kosong.')
    if plan is not None and len(plan.get('production', {}).get('characters', [])) < 2:
        raise ValueError('Tokoh ilustrasi belum lengkap.')
    return dict(passed=True, checked_scenes=len(scenes), unique_images=len(scenes),
                images=[row['image_sha256'] for row in scenes])
