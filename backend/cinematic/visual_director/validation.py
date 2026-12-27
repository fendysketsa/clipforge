"""Visual Validation Engine: OpenCV technical checks plus local vision-language review."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

import cv2
import numpy as np

from .ollama_local import vision_json, select_vision_model
from .resources import write_json
from .schemas import ValidationResult


VISION_SCHEMA = {
    'type': 'object',
    'properties': {
        'character_count_visible': {'type': 'integer'},
        'character_match': {'type': 'boolean'},
        'location_match': {'type': 'boolean'},
        'action_match': {'type': 'boolean'},
        'expression_match': {'type': 'boolean'},
        'continuity_match': {'type': 'boolean'},
        'issues': {'type': 'array', 'items': {'type': 'string'}},
        'recommended_fixes': {'type': 'array', 'items': {'type': 'string'}},
    },
    'required': ['character_count_visible', 'character_match', 'location_match',
                 'action_match', 'expression_match', 'continuity_match', 'issues', 'recommended_fixes'],
}


def _bool(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value >= 0.5
    return None


def technical_checks(path: Path, contract, char_bibles: dict, other_paths: list[Path] | None = None) -> dict:
    """Real OpenCV measurements; no fake scores beyond measurable thresholds."""
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        return dict(passed=False, issues=['Gambar tidak dapat dibaca OpenCV'], metrics={},
                    technical_quality=0.0)
    height, width = image.shape[:2]
    expected_ratio = 16 / 9
    actual_ratio = width / max(1, height)
    ratio_error = abs(actual_ratio - expected_ratio)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = float(gray.std())
    edges = cv2.Canny(gray, 80, 160)
    edge_density = float(edges.mean()) / 255.0
    # blank/low-information check
    blank = bool(contrast < 8 or edge_density < 0.015)
    # border letterboxing check
    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    letterbox = bool(border.std() < 2 and brightness < 12)
    issues = []
    if ratio_error > 0.03:
        issues.append(f'rasio aspek tidak sesuai (error {ratio_error:.3f})')
    if laplacian_var < 40:
        issues.append(f'gambar blur (varians Laplacian {laplacian_var:.1f})')
    if brightness < 18 or brightness > 238:
        issues.append(f'kecerahan ekstrem ({brightness:.1f})')
    if contrast < 18:
        issues.append(f'kontras rendah ({contrast:.1f})')
    if blank:
        issues.append('gambar hampir kosong atau satu warna')
    if letterbox:
        issues.append('deteksi letterbox/border hitam')
    # duplicate against other scenes
    duplicate = False
    try:
        current_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for other in other_paths or []:
            if other != path and Path(other).is_file() and hashlib.sha256(Path(other).read_bytes()).hexdigest() == current_hash:
                duplicate = True
                break
    except OSError:
        pass
    if duplicate:
        issues.append('gambar duplikat dengan scene lain')
    # measurable technical quality (0..1)
    score = 1.0
    score -= min(0.3, ratio_error * 3)
    score -= 0.25 if laplacian_var < 40 else 0
    score -= 0.15 if brightness < 18 or brightness > 238 else 0
    score -= 0.15 if contrast < 18 else 0
    score -= 0.25 if blank else 0
    score -= 0.15 if duplicate else 0
    score = max(0.0, min(1.0, score))
    return dict(
        passed=not issues, issues=issues, technical_quality=round(score, 3),
        metrics=dict(width=width, height=height, ratio_error=round(ratio_error, 4),
                    laplacian_var=round(laplacian_var, 2), brightness=round(brightness, 2),
                    contrast=round(contrast, 2), edge_density=round(edge_density, 4),
                    blank=blank, letterbox=letterbox, duplicate=duplicate),
    )


def vision_validate(path: Path, contract: SceneVisualContract, character_bibles: dict,
                    environment_bibles: dict, *, model=None, root: Path | None = None) -> tuple[dict, dict | None]:
    """Use the local vision model when available; otherwise request manual review."""
    def _resolve(value: str) -> str:
        ref = Path(value)
        return str(ref if ref.is_absolute() or root is None else Path(root) / ref)
    model = model or select_vision_model()
    if model is None:
        return dict(manual_review_required=True), None
    env = environment_bibles.get(contract.location_id)
    char_summary = '; '.join(
        f'{character_bibles[cid].name}: {character_bibles[cid].face_description}; '
        f'outfit {character_bibles[cid].outfit} {character_bibles[cid].outfit_color}'
        for cid in contract.characters if cid in character_bibles)
    prompt = (
        'Bandingkan gambar dengan kontrak adegan. Jawab jujur berdasarkan gambar. '
        f'Jumlah karakter yang diharapkan: {len(contract.characters)}. '
        f'Karakter yang diharapkan: {char_summary}. '
        f'Lokasi yang diharapkan: {env.name if env else contract.location_id}. '
        f'Waktu: {contract.time_of_day}, cuaca: {contract.weather}. '
        f'Aksi yang diharapkan: {"; ".join(a.action for a in contract.character_actions)}. '
        f'Ekspresi yang diharapkan: {"; ".join(f.expression for f in contract.facial_expressions)}. '
        f'Properti yang harus ada: {", ".join(contract.required_props) or "none"}. '
        f'Elemen yang tidak boleh ada: {", ".join(contract.forbidden_elements)}. '
        'character_match true jika semua karakter yang diharapkan hadir dengan identitas, pakaian dan proporsi yang cocok. '
        'location_match true jika lokasi, waktu dan cuaca cocok. '
        'action_match true jika aksi utama terlihat. expression_match true jika ekspresi cocok. '
        'continuity_match true jika tidak ada ketidakkonsistenan yang jelas dengan referensi. '
        'character_count_visible adalah jumlah orang/manusia yang terlihat. '
        'issues berisi masalah nyata; recommended_fixes berisi perbaikan konkret. '
        'Jangan memberi nilai palsu.'
    )
    images = [str(path)]
    for cid in contract.characters:
        ref = character_bibles.get(cid, {}).reference_image if hasattr(character_bibles.get(cid, {}), 'reference_image') else None
        if ref:
            images.append(_resolve(ref))
    if env and env.reference_image:
        images.append(_resolve(env.reference_image))
    try:
        data, evidence = vision_json(prompt, images, VISION_SCHEMA, model=model, timeout=180, num_predict=700)
    except Exception as error:
        return dict(vision_error=str(error)[:400], manual_review_required=True), None
    return data, evidence


def run_validation(path: Path, contract: SceneVisualContract, character_bibles: dict,
                   environment_bibles: dict, *, other_paths: list[Path] | None = None,
                   model=None, save_to: Path | None = None, root: Path | None = None) -> ValidationResult:
    path = Path(path)
    technical = technical_checks(path, contract, character_bibles, other_paths)
    vision, evidence = vision_validate(path, contract, character_bibles, environment_bibles, model=model, root=root)
    manual = bool(vision.get('manual_review_required') or vision.get('vision_error'))
    if manual:
        result = ValidationResult(
            scene_id=contract.scene_id,
            character_match=None, location_match=None, action_match=None,
            expression_match=None, continuity_match=None,
            technical_quality=technical['technical_quality'],
            issues=[*technical['issues'], *(vision.get('issues') or []),
                    vision.get('vision_error') or 'Model vision tidak tersedia; review manual diperlukan.'],
            recommended_fixes=vision.get('recommended_fixes') or ['Periksa gambar secara manual.'],
            status='manual_review_required',
        )
    else:
        def to_float(value):
            b = _bool(value)
            return None if b is None else float(b)
        result = ValidationResult(
            scene_id=contract.scene_id,
            character_match=to_float(vision.get('character_match')),
            location_match=to_float(vision.get('location_match')),
            action_match=to_float(vision.get('action_match')),
            expression_match=to_float(vision.get('expression_match')),
            continuity_match=to_float(vision.get('continuity_match')),
            technical_quality=technical['technical_quality'],
            issues=[*technical['issues'], *(vision.get('issues') or [])],
            recommended_fixes=vision.get('recommended_fixes') or [],
            status='pending_review',
        )
        expected_characters = len(contract.characters)
        visible = vision.get('character_count_visible')
        if isinstance(visible, int) and visible != expected_characters:
            result.issues.append(f'jumlah karakter terlihat {visible}, diharapkan {expected_characters}')
            result.character_match = 0.0
        matches = [result.character_match, result.location_match, result.action_match,
                   result.expression_match, result.continuity_match]
        if all(value == 1.0 for value in matches if value is not None) and technical['technical_quality'] >= 0.6:
            result.status = 'passed'
        else:
            result.status = 'failed'
    if save_to:
        write_json(save_to, dict(result.model_dump(mode='json'), technical=technical,
                                vision_raw=vision, vision_model=evidence))
    return result
