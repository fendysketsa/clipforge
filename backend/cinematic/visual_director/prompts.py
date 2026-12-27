"""Visual Prompt Compiler.

The raw script is never sent to the image generator. Prompts are compiled from
the validated SceneVisualContract plus Character and Environment Bibles using
fixed sections, in the concrete visual language of the target model family.
"""
from __future__ import annotations

import re

from .schemas import CharacterBible, EnvironmentBible, SceneVisualContract

_SD_SYSTEM = (
    'Anda penulis prompt gambar. Ringkas deskripsi berikut menjadi SATU prompt bahasa Inggris maksimal 45 kata '
    'untuk model Stable Diffusion 1.5. Format: gaya ilustrasi 2D storybook, subjek utama (usia, gender, pakaian), '
    'pose/aksi, latar, waktu dan cahaya. Hanya detail penting. Pertahankan instruksi tampilan seperti front view, '
    'full body, atau expression sheet bila ada. Jangan menambah fantasi, sihir, atau kostum yang tidak disebut. '
    'Jangan menulis frasa negatif. Balas hanya JSON sesuai skema.'
)
_CONDENSED: dict[str, str] = {}


def _clean(value) -> str:
    text = str(value or '').strip().strip('{}').strip()
    return re.sub(r'\s+', ' ', text)


def condense_prompt(prompt: str) -> str:
    """Rewrite a long compiled prompt as a concise English SD1.5 prompt, cached per process."""
    key = prompt.strip()
    if not key:
        return prompt
    if key in _CONDENSED:
        return _CONDENSED[key]
    result = key
    try:
        from .ollama_local import chat_json, select_text_model
        schema = {'type': 'object', 'properties': {'prompt': {'type': 'string'}},
                  'required': ['prompt'], 'title': 'image_prompt'}
        data = chat_json(_SD_SYSTEM, key[:5000], schema, model=select_text_model(),
                         timeout=120, num_predict=220, seed=0)
        text = ' '.join(str(data.get('prompt') or '').split())
        if len(text) >= 20:
            result = text
    except Exception:
        result = key
    _CONDENSED[key] = result
    return result

DEFAULT_STYLE_LOCK = (
    '2D cinematic storybook illustration, clean line art with painterly backgrounds, '
    'strong dramatic lighting, rich color contrast, film-still composition, '
    'widescreen 16:9 frame, high detail, no text, no watermark, no logo'
)

DEFAULT_NEGATIVE = (
    'text, caption, subtitle, watermark, logo, signature, photo, photorealistic, 3D render, '
    'extra characters, duplicate character, swapped faces, wrong outfit, extra limbs, extra fingers, '
    'multiple people, crowd, background person, bystander, two people, three people, '
    'deformed hands, cropped head, collage, split screen, panel grid, character sheet, blurry, low quality, '
    'empty scene'
)


def compile_scene_prompt(contract: SceneVisualContract, character_bibles: dict[str, CharacterBible],
                         environment_bibles: dict[str, EnvironmentBible], *,
                         style_lock: str | None = DEFAULT_STYLE_LOCK,
                         continuity_constraints: list[str] | None = None) -> tuple[str, str]:
    """Return (positive_prompt, negative_prompt) with the required section order."""
    style_lock = style_lock or DEFAULT_STYLE_LOCK
    sections: list[str] = [f'STYLE LOCK: {style_lock}']
    people = [character_bibles[cid] for cid in contract.characters if cid in character_bibles]
    env = environment_bibles.get(contract.location_id)
    positions = {p.character_id: p for p in contract.character_positions}
    expressions = {e.character_id: e.expression for e in contract.facial_expressions}
    gazes = {g.character_id: g.target for g in contract.gaze_targets}
    actions = {}
    for action in contract.character_actions:
        actions.setdefault(action.character_id, []).append(
            action.action + (f' (toward {action.target})' if action.target else ''))

    if people:
        identity = []
        for bible in people:
            identity.append(
                f'{bible.name} ({bible.character_id}): {_clean(bible.age)} year old {_clean(bible.gender)}, '
                f'{bible.physical_description}, face: {bible.face_description}, hair: {bible.hair_style}, '
                f'skin: {bible.skin_tone}, body: {bible.body_proportion}, '
                f'outfit: {bible.outfit} in {bible.outfit_color}, '
                f'accessories: {", ".join(bible.accessories) or "none"}, personality: {bible.personality}.')
        sections.append('CHARACTER IDENTITY: ' + ' '.join(identity) + ' Only the characters explicitly named above may appear; no extras.')
        refs = ', '.join(
            f'{b.name} reference image {b.reference_image}' for b in people if b.reference_image)
        sections.append('CHARACTER REFERENCE: ' + (refs or 'keep every character identical to their identity description'))
    else:
        sections.append('CHARACTER IDENTITY: no people in this scene; empty environment shot')

    if env is not None:
        sections.append(
            'LOCATION REFERENCE: ' + f'{env.name} ({env.location_id}) reference {env.reference_image}; '
            f'architecture: {env.architecture}; layout: {env.layout}; '
            f'key objects: {", ".join(env.background_objects) or "none"}; '
            f'furniture: {", ".join(env.furniture) or "none"}; '
            f'palette: {", ".join(env.color_palette)}.')
    else:
        sections.append('LOCATION REFERENCE: keep a coherent environment')

    physical = []
    for bible in people:
        done = actions.get(bible.character_id) or ['in a natural pose for the scene']
        physical.append(f'{bible.name} is ' + '; '.join(done))
    sections.append('PHYSICAL ACTION: ' + (' '.join(physical) if physical else 'environment action only'))

    pose = []
    for bible in people:
        pos = positions.get(bible.character_id)
        if pos:
            pose.append(f'{bible.name}: {pos.pose or "standing"}, body facing {pos.body_facing or "camera"}, '
                        f'head direction {pos.head_direction or "toward the action"}')
    sections.append('BODY POSE: ' + ('; '.join(pose) if pose else 'natural grounded posture'))

    section_expression = '; '.join(
        f'{character_bibles[cid].name}: {expressions.get(cid, "natural expression")}'
        for cid in contract.characters if cid in character_bibles)
    sections.append('FACIAL EXPRESSION: ' + (section_expression or 'not applicable'))

    interactions = []
    for action in contract.character_actions:
        if action.target:
            interactions.append(
                f'{character_bibles[action.character_id].name} interacting with {action.target}: {action.action}')
    held = [f'{b.name} holding {p.held_object}' for cid, p in positions.items()
            if p.held_object and (b := character_bibles.get(cid))]
    props = contract.required_props
    object_text = '; '.join([*interactions, *held])
    if props:
        object_text = (object_text + '; ' if object_text else '') + 'visible required props: ' + ', '.join(props)
    sections.append('OBJECT INTERACTION: ' + (object_text or 'no handheld object; keep hands empty and natural'))

    placements = []
    for bible in people:
        pos = positions.get(bible.character_id)
        if pos:
            band = 'left' if pos.screen_x < 0.4 else 'right' if pos.screen_x > 0.6 else 'center'
            placements.append(
                f'{bible.name} on the {band} side of frame at ({pos.screen_x:.2f}, {pos.screen_y:.2f}), '
                f'relative scale {pos.scale:.2f}; gaze toward {gazes.get(bible.character_id, "the action")}')
    sections.append('CHARACTER POSITION: ' + ('; '.join(placements) if placements else 'centered composition'))

    sections.append(
        f'CAMERA COMPOSITION: {contract.camera_shot} shot, {contract.camera_angle} angle, '
        'clear single-frame cinematic composition, characters fully inside frame')
    sections.append(f'LIGHTING: {contract.lighting}')
    sections.append(
        f'ENVIRONMENT: {env.name if env else contract.location_id}, {contract.location_id}; '
        f'time {contract.time_of_day}; weather {contract.weather or "as described"}; '
        f'mood consistent with the story')
    continuity = continuity_constraints or []
    sections.append('CONTINUITY CONSTRAINTS: ' + (
        '; '.join(continuity) if continuity else 'character outfits, faces, proportions, props and environment match previous scenes'))
    negative_parts = [DEFAULT_NEGATIVE]
    if contract.forbidden_elements:
        negative_parts.insert(0, ', '.join(contract.forbidden_elements))
    sections.append('NEGATIVE PROMPT: ' + ', '.join(negative_parts))
    positive = '. '.join(sections)
    return positive, ', '.join(negative_parts)


def compile_character_prompt(bible: CharacterBible, view: str = 'front', *,
                             style_lock: str | None = DEFAULT_STYLE_LOCK) -> tuple[str, str]:
    """Prompt for a master character reference or a turnaround view."""
    style_lock = style_lock or DEFAULT_STYLE_LOCK
    base = (
        f'{style_lock}. One person only, solo, single full-body character reference of {bible.name}, {_clean(bible.age)} year old '
        f'{_clean(bible.gender)}. Physical: {bible.physical_description}. Face: {bible.face_description}. '
        f'Hair: {bible.hair_style}. Skin: {bible.skin_tone}. Body: {bible.body_proportion}. '
        f'Outfit: {bible.outfit}, color {bible.outfit_color}. Accessories: {", ".join(bible.accessories) or "none"}. '
        f'Personality: {bible.personality}. '
    )
    view_text = {
        'front': 'Front view, standing relaxed, full body visible from head to feet, neutral pose, both hands visible.',
        'side': 'Exact same character seen from the side (profile turnaround view), standing, full body visible.',
        'three_quarter': 'Exact same character seen from a three-quarter angle, standing, full body visible.',
        'expression_sheet': 'Expression sheet of the exact same character: three head-and-shoulder portraits '
                            'side by side showing happy, worried and surprised expressions, identical identity.',
        'pose_sheet': 'Pose sheet of the exact same character: three full-body poses side by side '
                      '(standing, walking, reaching with one hand), identical identity and outfit.',
    }.get(view, view)
    negative = (
        'two people, multiple people, crowd, extra person, duplicate character, different character, changed face, '
        'changed outfit, extra arms, extra legs, deformed hands, text, watermark, logo, ' + DEFAULT_NEGATIVE
    )
    if view == 'front':
        base += 'Plain soft neutral background, character clearly separated from background. '
    return base + view_text, negative


def compile_environment_prompt(env: EnvironmentBible, *, style_lock: str | None = DEFAULT_STYLE_LOCK) -> tuple[str, str]:
    style_lock = style_lock or DEFAULT_STYLE_LOCK
    positive = (
        f'{style_lock}. Empty establishing background plate of {env.name}. Architecture: {env.architecture}. '
        f'Layout: {env.layout}. Furniture: {", ".join(env.furniture) or "none"}. '
        f'Background objects: {", ".join(env.background_objects) or "none"}. '
        f'Color palette: {", ".join(env.color_palette)}. Lighting: {env.lighting}. '
        f'Weather: {env.weather or "clear"}. Time: {env.time_of_day}. '
        'No people, no characters, clean background plate ready for compositing.'
    )
    negative = 'people, person, character, silhouette of person, animals, text, watermark, logo, ' + DEFAULT_NEGATIVE
    return positive, negative
