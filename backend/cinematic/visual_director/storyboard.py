"""Storyboard Intelligence: content-driven scene splitting and Scene Visual Contract mapping."""
from __future__ import annotations

import re
from pathlib import Path

from .ollama_local import chat_json, select_text_model
from .resources import cached_json, sha256_json, write_json
from .schemas import (CharacterBible, EnvironmentBible, FacialExpression, GazeTarget,
                      SceneAction, SceneDraft, SceneVisualContract, SceneVisualContract as Contract,
                      StoryUnderstanding, StoryboardDraft, CharacterPosition, MotionPlan)

SEGMENT_RULES = (
    'Pecah cerita menjadi adegan berdasarkan PERUBAHAN aksi, dialog, emosi, lokasi, dan sudut pandang kamera. '
    'Jangan membagi adegan hanya berdasarkan durasi tetap atau jumlah adegan yang sama panjang. '
    'Setiap adegan harus menjawab jelas: siapa di dalam adegan, apa yang dilakukan, kepada siapa, di mana, '
    'ekspresi wajah, apa yang dipegang, posisi tubuh, arah pandang, kejadian sebelum dan sesudahnya, '
    'posisi kamera, apa yang harus terlihat, dan apa yang tidak boleh terlihat. '
    'each scene harus berisi satu momen bermakna; gabungkan kejadian kecil yang pindahannya mulus, '
    'pisahkan saat lokasi, fokus, atau emosi berubah. '
    'Pilih camera_shot dari: establishing, wide, medium, close, reaction, over_shoulder, insert, detail, pov. '
    'Pilih camera_angle dari: eye_level, high_angle, low_angle, dutch_angle. '
    'complex_action=true hanya jika ada gerakan tubuh/properti rumit yang butuh beberapa keyframe. '
    'action_weight 0.5-3 sesuai kepadatan isi adegan. '
    'Tulis character_actions, facial_expressions, gaze_targets dalam format "Nama: deskripsi". '
    'Gunakan persis nama karakter dan lokasi dari analisis cerita; jangan parafrase. '
    'Jangan mengarang tokoh, lokasi, atau properti baru. Balas hanya JSON sesuai skema.'
)

SYSTEM = (
    'Anda sutradara storyboard film animasi. Anda sudah membaca analisis cerita lengkap dan naskah lengkap. '
    'Susun storyboard sinematik berbahasa Indonesia. ' + SEGMENT_RULES
)


def _norm(value: str) -> str:
    return re.sub(r'[\W_]+', '', value.casefold())


class NameMap:
    def __init__(self, pairs: list[tuple[str, str]]):
        self.pairs = pairs

    def find(self, value: str) -> str | None:
        key = _norm(value or '')
        if not key:
            return None
        for name, identity in self.pairs:
            if _norm(name) == key:
                return identity
        for name, identity in self.pairs:
            token = _norm(name)
            if token and (token in key or key in token):
                return identity
        # Fallback: best token overlap, then the only available item.
        best, score = None, 0
        key_tokens = set(re.findall(r'[a-z0-9]+', (value or '').casefold()))
        for name, identity in self.pairs:
            name_tokens = set(re.findall(r'[a-z0-9]+', name.casefold()))
            overlap = len(key_tokens & name_tokens)
            if overlap > score:
                best, score = identity, overlap
        if best is not None and score > 0:
            return best
        if len(self.pairs) == 1:
            return self.pairs[0][1]
        return None


def draft_storyboard(understanding: StoryUnderstanding, script: str, *, folder: Path | None = None,
                     seed: int = 0, check_cancel=lambda: None) -> tuple[StoryboardDraft, dict]:
    cache_path = Path(folder) / 'storyboard_llm.json' if folder else None
    cache_key = sha256_json({'understanding': understanding.model_dump(mode='json'), 'script': script, 'v': 1})
    if cache_path and cache_path.is_file():
        cached = cached_json(cache_path)
        if cached and cached.get('cache_key') == cache_key:
            return StoryboardDraft.model_validate(cached['draft']), dict(cached.get('evidence') or {}, cached=True)
    model = select_text_model()
    schema = StoryboardDraft.model_json_schema()
    schema['title'] = 'storyboard'
    user = (
        'Analisis cerita lengkap (sudah mencakup seluruh naskah):\n'
        f'{understanding.model_dump_json()}\n\nNaskah lengkap:\n{script}\n\n'
        'Buat storyboard yang mencakup seluruh peristiwa berurutan, tanpa mengulang atau melompati kejadian.'
    )
    feedback, last_error = '', None
    for attempt in (1, 2):
        check_cancel()
        data = chat_json(SYSTEM + feedback, user, schema, model=model, timeout=240,
                         num_predict=3600, seed=seed, check_cancel=check_cancel)
        try:
            draft = StoryboardDraft.model_validate(data)
            people = NameMap([(c.name, c.name) for c in understanding.characters])
            places = NameMap([(l.name, l.name) for l in understanding.locations])
            for scene in draft.scenes:
                if places.find(scene.location) is None:
                    raise ValueError(f'Lokasi "{scene.location}" tidak ada di analisis cerita.')
                for name in scene.characters:
                    if people.find(name) is None:
                        raise ValueError(f'Karakter "{name}" tidak ada di analisis cerita.')
            evidence = dict(provider='ollama', model=model['name'], license=model['license'],
                            attempts=attempt, scenes=len(draft.scenes))
            if cache_path:
                write_json(cache_path, dict(cache_key=cache_key, draft=draft.model_dump(mode='json'),
                                            evidence=evidence))
            return draft, evidence
        except Exception as error:
            last_error = error
            feedback = '\nPerbaiki respons. Kesalahan: ' + str(error)[:400]
    raise ValueError(f'Storyboard gagal validasi: {last_error}')


def _split_attributed(lines: list[str], names: list[str], default: str | None = None) -> dict[str, str]:
    """Parse 'Nama: teks' entries; fall back to positional/default assignment."""
    result: dict[str, str] = {}
    for line in lines:
        if ':' in line:
            head, _, body = line.partition(':')
            match = next((name for name in names if _norm(name) == _norm(head)), None)
            if match:
                result[match] = body.strip()
                continue
        if default and default not in result:
            result[default] = line.strip()
    return result


def _pose_from_action(action: str) -> str:
    text = action.casefold()
    if any(word in text for word in ('pegang', 'memegang', 'menggenggam', 'holds', 'holding')):
        return 'standing, holding the object firmly'
    if any(word in text for word in ('jalan', 'berjalan', 'melangkah', 'walks', 'approaches')):
        return 'walking mid-step, natural stride'
    if any(word in text for word in ('duduk', 'sits', 'seated')):
        return 'seated, relaxed upper body'
    if any(word in text for word in ('berbaring', 'tidur', 'lies', 'sleeping')):
        return 'lying down, resting'
    if any(word in text for word in ('berlari', 'lari', 'runs')):
        return 'running, leaning forward'
    if any(word in text for word in ('menunjuk', 'points', 'mengulurkan', 'reaches', 'meraih')):
        return 'standing, one arm extended forward'
    if any(word in text for word in ('menoleh', 'looks', 'menatap', 'turns')):
        return 'standing, head turned toward the other character'
    return 'standing naturally, settled posture'


def _held_from_action(action: str, props: list[str]) -> str | None:
    text = action.casefold()
    for prop in props:
        token = _norm(prop)
        if token and token in _norm(text) and any(
                word in text for word in ('pegang', 'memegang', 'menggenggam', 'membawa', 'hold', 'holding', 'carries')):
            return prop
    return None


def _default_positions(characters: list[str], scale: float = 0.85) -> list[CharacterPosition]:
    count = len(characters)
    positions = []
    for index, cid in enumerate(characters):
        x = (index + 1) / (count + 1)
        # leave a consistent margin so two-shots never overlap at the frame edge
        x = min(0.82, max(0.18, 0.5 + (x - 0.5) * 0.9))
        positions.append(CharacterPosition(character_id=cid, screen_x=round(x, 3),
                                           screen_y=0.72 if count > 1 else 0.7,
                                           scale=round(scale, 2)))
    return positions


def scene_durations(draft: StoryboardDraft, default_total: float, max_seconds: float | None = None) -> list[float]:
    """Weight durations by content, never by a fixed equal split."""
    weights = []
    for scene in draft.scenes:
        words = len(re.findall(r'\w+', ' '.join([
            scene.narrative_context, scene.dialogue, *scene.character_actions])))
        dialogue_words = len(re.findall(r'\w+', scene.dialogue))
        weights.append(max(0.3, scene.action_weight + words / 60 + dialogue_words / 12))
    total = sum(weights)
    if max_seconds is not None and default_total > max_seconds:
        default_total = max_seconds
    raw = [default_total * weight / total for weight in weights]
    # round to half seconds with a minimum of 1.5 s, then fix the largest item
    rounded = [max(1.5, round(value * 2) / 2) for value in raw]
    delta = round(default_total - sum(rounded), 2)
    if abs(delta) >= 0.25:
        index = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[index] = max(1.5, round((rounded[index] + delta) * 2) / 2)
    return rounded


def build_contracts(draft: StoryboardDraft, understanding: StoryUnderstanding,
                    character_bibles: dict[str, CharacterBible],
                    environment_bibles: dict[str, EnvironmentBible], *,
                    total_duration: float = 12.0, max_seconds: float | None = None,
                    style_lock: str | None = None) -> list[SceneVisualContract]:
    """Map an LLM storyboard draft into validated Scene Visual Contracts."""
    people = NameMap([(bible.name, bible.character_id) for bible in character_bibles.values()])
    places = NameMap([(env.name, env.location_id) for env in environment_bibles.values()])
    durations = scene_durations(draft, total_duration, max_seconds)
    contracts: list[SceneVisualContract] = []
    for index, scene in enumerate(draft.scenes):
        scene_id = f'scene_{index + 1:03d}'
        names = [name for name in scene.characters]
        ids = []
        for name in names:
            cid = people.find(name)
            if cid is None:
                raise ValueError(f'{scene_id}: karakter {name!r} tidak punya Character Bible.')
            if cid not in ids:
                ids.append(cid)
        names = [character_bibles[cid].name for cid in ids]
        location_id = places.find(scene.location)
        if location_id is None:
            raise ValueError(f'{scene_id}: lokasi {scene.location!r} tidak punya Environment Bible.')

        actions_map = _split_attributed(scene.character_actions, names, names[0])
        expr_map = _split_attributed(scene.facial_expressions, names, names[0])
        gaze_map = _split_attributed(scene.gaze_targets, names, names[0])
        positions = _default_positions(ids)
        scene_actions, expressions, gazes = [], [], []
        for position, cid, name in zip(positions, ids, names):
            action = actions_map.get(name, '')
            if action:
                target = ''
                for other in names:
                    if other != name and _norm(other) in _norm(action):
                        target = other
                        break
                if not target:
                    for prop in scene.props:
                        if _norm(prop) in _norm(action):
                            target = prop
                            break
                scene_actions.append(SceneAction(character_id=cid, action=action, target=target))
            expressions.append(FacialExpression(
                character_id=cid, expression=expr_map.get(name) or 'natural expression matching the scene'))
            gazes.append(GazeTarget(character_id=cid, target=gaze_map.get(name) or 'the main action'))
            position.pose = _pose_from_action(action or 'standing')
            position.head_direction = gaze_map.get(name, 'toward the main action')
            position.held_object = _held_from_action(action, scene.props)
            position.reference_identity = character_bibles[cid].name
            if scene.speaker:
                for other in names:
                    if other != name and _norm(other) == _norm(scene.speaker):
                        position.body_facing = f'toward {other}'
            elif scene.audience if hasattr(scene, 'audience') else False:
                pass
        # Ensure a speaker that wasn't named in characters is still handled.
        reference_images = []
        for cid in ids:
            ref = character_bibles[cid].reference_image
            if ref and ref not in reference_images:
                reference_images.append(ref)
        env_ref = environment_bibles[location_id].reference_image
        if env_ref and env_ref not in reference_images:
            reference_images.append(env_ref)
        env = environment_bibles[location_id]
        complex_action = scene.complex_action
        motion = MotionPlan(
            camera_move=('pan_follow' if complex_action else
                         'slow_push_in' if scene.camera_shot in {'close', 'reaction', 'medium', 'detail'} else
                         'slow_pull_in'),
            camera_start=[0.5, 0.5, 1.02],
            camera_end=[0.5, 0.5, 1.09 if scene.camera_shot in {'close', 'reaction'} else 1.06],
            complex_action=complex_action,
            keyframes=(['start', 'anticipation', 'main', 'contact', 'end'] if complex_action
                       else ['start', 'main', 'end']),
        )
        narrative = scene.narrative_context
        if scene.dialogue:
            narrative += f' Dialog: "{scene.dialogue}."'
        if scene.before_event:
            narrative += f' Sebelumnya: {scene.before_event}.'
        if scene.after_event:
            narrative += f' Sesudahnya: {scene.after_event}.'
        contract = SceneVisualContract(
            scene_id=scene_id,
            narrative_context=narrative[:1200],
            duration=durations[index],
            location_id=location_id,
            characters=ids,
            character_positions=positions,
            character_actions=scene_actions,
            facial_expressions=expressions,
            gaze_targets=gazes,
            required_props=scene.props,
            forbidden_elements=list(dict.fromkeys([
                *scene.forbidden_elements, 'extra characters not in the script',
                'swapped faces', 'wrong outfit', 'text', 'watermark', 'logo'])),
            camera_shot=scene.camera_shot,
            camera_angle=scene.camera_angle,
            lighting=scene.lighting or env.lighting,
            weather=scene.weather or env.weather,
            time_of_day=scene.time_of_day or env.time_of_day,
            previous_scene_id=f'scene_{index:03d}' if index > 0 else None,
            next_scene_id=f'scene_{index + 2:03d}' if index + 1 < len(draft.scenes) else None,
            reference_images=reference_images,
            generation_prompt='',
            negative_prompt='',
            motion_plan=motion,
        )
        contracts.append(SceneVisualContract.model_validate(contract))
    return contracts
