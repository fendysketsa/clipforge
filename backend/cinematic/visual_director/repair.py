"""Automatic Visual Repair: localized fixes and bounded scene-only retries."""
from __future__ import annotations

import os
from pathlib import Path
import re

from .image_gen import UnsupportedCapability
from .prompts import compile_scene_prompt, condense_prompt
from .resources import write_json
from .validation import run_validation


def _corrective_constraints(validation, contract) -> list[str]:
    constraints = []
    issues_text = ' '.join(validation.issues).casefold()
    if any(word in issues_text for word in ('karakter', 'character', 'wajah', 'face', 'pakaian', 'outfit')):
        constraints.append('Render exactly the requested characters, no duplicates, no extra people.')
        constraints.append('Keep each face and outfit identical to the character reference.')
    if any(word in issues_text for word in ('blur', 'kontras', 'brightness', 'kosong', 'blank')):
        constraints.append('Sharp focus, crisp details, balanced contrast, no blur, no empty areas.')
    if any(word in issues_text for word in ('prop', 'objek', 'object', 'pegang', 'holding')):
        constraints.append('Show the required handheld props clearly in the correct hand.')
    if any(word in issues_text for word in ('lokasi', 'location', 'cuaca', 'weather', 'waktu', 'time')):
        constraints.append('Keep the requested location, time of day and weather clearly visible.')
    if validation.recommended_fixes:
        constraints.extend(str(item)[:180] for item in validation.recommended_fixes[:3])
    return list(dict.fromkeys(constraints))


def repair_scene(contract, image_path: Path, validation, context: dict, backend,
                 character_bibles: dict, environment_bibles: dict, *,
                 max_retries: int = 2, check_cancel=lambda: None,
                 save_dir: Path | None = None) -> tuple[object, Path, object, dict]:
    """Repair one failed scene only; never regenerate the whole storyboard."""
    repair_log = dict(scene_id=contract.scene_id, started_status=validation.status,
                      attempts=[], strategy='none', final_status=validation.status)
    current_contract = contract
    current_image = Path(image_path)
    current_validation = validation
    if current_validation.status == 'passed':
        repair_log['strategy'] = 'none_needed'
        return current_contract, current_image, current_validation, repair_log

    continuity_constraints = list(context.get('continuity_constraints') or [])
    for attempt in range(1, max_retries + 1):
        check_cancel()
        attempt_record = dict(attempt=attempt, strategy='regenerate_prompt', issues=list(current_validation.issues))
        constraints = continuity_constraints + _corrective_constraints(current_validation, current_contract)
        positive, negative = compile_scene_prompt(
            current_contract, character_bibles, environment_bibles,
            style_lock=context.get('style_lock'), continuity_constraints=constraints)
        positive = condense_prompt(positive)
        current_contract = current_contract.model_copy(update={
            'generation_prompt': positive, 'negative_prompt': negative})
        seed = context.get('seed', 0) + attempt * 97 + len(current_contract.scene_id)
        image_path = Path(save_dir or current_image.parent) / f'{current_contract.scene_id}-repair-{attempt}.png'
        try:
            reference = _resolve_reference(current_contract, character_bibles, context.get('folder'))
            caps = {}
            try:
                caps = backend.capabilities() or {}
            except Exception:
                caps = {}
            ip_adapter = None
            if reference is not None and caps.get('ip_adapter'):
                ip_adapter = dict(preset=os.getenv('CLIPFORGE_VISUAL_IPADAPTER_PRESET', 'PLUS (high strength)'),
                                  weight=float(os.getenv('CLIPFORGE_VISUAL_IPADAPTER_WEIGHT', '0.75')))
            controlnets = {}
            if current_image.is_file():
                if caps.get('controlnet_openpose'):
                    controlnets['openpose'] = dict(
                        image=str(current_image),
                        strength=float(os.getenv('CLIPFORGE_VISUAL_OPENPOSE_STRENGTH', '0.6')))
                if caps.get('controlnet_depth'):
                    controlnets['depth'] = dict(
                        image=str(current_image),
                        strength=float(os.getenv('CLIPFORGE_VISUAL_DEPTH_STRENGTH', '0.5')))
            request = __import__('cinematic.visual_director.image_gen', fromlist=['ImageRequest']).ImageRequest(
                prompt=positive, negative_prompt=negative,
                width=context.get('width', 768), height=context.get('height', 432),
                seed=seed, reference=reference,
                init_image=current_image if controlnets else None,
                denoise=float(os.getenv('CLIPFORGE_VISUAL_REPAIR_DENOISE', '0.55')),
                ip_adapter=ip_adapter, controlnets=controlnets,
                operation='reference_conditioned' if reference else 'text_to_image')
            result = backend.generate(request, image_path)
            current_image = Path(result.path)
            attempt_record['image'] = str(current_image)
            attempt_record['backend'] = result.backend
        except (UnsupportedCapability, Exception) as error:
            attempt_record['error'] = str(error)[:300]
            attempt_record['strategy'] = 'generation_failed'
            repair_log['attempts'].append(attempt_record)
            break
        current_validation = run_validation(
            current_image, current_contract, character_bibles, environment_bibles,
            other_paths=context.get('other_image_paths'), model=context.get('vision_model'),
            save_to=(Path(save_dir) / f'{current_contract.scene_id}-repair-{attempt}.validation.json') if save_dir else None,
            root=context.get('folder'))
        attempt_record['status'] = current_validation.status
        attempt_record['issues'] = list(current_validation.issues)
        repair_log['attempts'].append(attempt_record)
        if current_validation.status == 'passed':
            break
    repair_log['final_status'] = current_validation.status
    repair_log['final_image'] = str(current_image)
    if save_dir:
        write_json(Path(save_dir) / f'{current_contract.scene_id}-repair-log.json', repair_log)
    return current_contract, current_image, current_validation, repair_log


def _resolve_reference(contract, character_bibles, folder):
    if not folder:
        return None
    folder = Path(folder)
    for cid in contract.characters:
        bible = character_bibles.get(cid)
        if bible and bible.reference_image:
            candidate = folder / bible.reference_image
            if candidate.is_file():
                return candidate
    return None
