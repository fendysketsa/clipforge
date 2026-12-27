"""Animation-ready assets: layered plates, masks, rig points and keyframe plans."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def _copy_or_create(path: Path, image: Image.Image | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if image is not None:
        image.save(path, format='PNG')


def prepare_animation_assets(contracts, image_paths: dict[str, Path], bibles: dict,
                            character_bibles: dict, environment_bibles: dict,
                            folder: Path, *, progress=lambda *_: None) -> dict:
    """Split validated scene plates into animation-ready layers and rig points."""
    folder = Path(folder)
    assets_root = folder / 'animation-assets'
    assets_root.mkdir(parents=True, exist_ok=True)
    manifest = dict(version=1, scenes={})
    for contract in contracts:
        scene_dir = assets_root / contract.scene_id
        scene_dir.mkdir(parents=True, exist_ok=True)
        plate_path = Path(image_paths[contract.scene_id])
        with Image.open(plate_path) as image:
            plate = image.convert('RGBA')
        plate.save(scene_dir / 'scene_plate.png')
        env = environment_bibles.get(contract.location_id)
        if env and env.reference_image and (folder / env.reference_image).is_file():
            env_image = Image.open(folder / env.reference_image).convert('RGBA')
            env_image.save(scene_dir / 'background_plate.png')
            clean_background = True
        else:
            plate.save(scene_dir / 'background_plate.png')
            clean_background = False
        # Foreground layer is kept as a transparent placeholder for compositing.
        Image.new('RGBA', plate.size, (0, 0, 0, 0)).save(scene_dir / 'foreground_layer.png')
        layers = []
        for position in contract.character_positions:
            cid = position.character_id
            x = int(position.screen_x * plate.width)
            y = int(position.screen_y * plate.height)
            scale = position.scale
            box_w = max(24, int(plate.width * 0.16 * scale))
            box_h = max(32, int(plate.height * 0.42 * scale))
            left = max(0, x - box_w // 2)
            top = max(0, y - box_h)
            right = min(plate.width, left + box_w)
            bottom = min(plate.height, top + box_h)
            crop = plate.crop((left, top, right, bottom))
            mask = Image.new('L', (right - left, bottom - top), 0)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((4, 4, mask.width - 4, mask.height - 4), fill=235)
            mask = mask.filter(ImageFilter.GaussianBlur(3))
            crop.putalpha(mask)
            layer_name = f'character_{cid}.png'
            mask_name = f'character_{cid}_mask.png'
            crop.save(scene_dir / 'layers' / layer_name) if False else None
            (scene_dir / 'layers').mkdir(exist_ok=True)
            crop.save(scene_dir / 'layers' / layer_name)
            mask.save(scene_dir / 'layers' / mask_name)
            head_y = top + int(box_h * 0.12)
            hand_y = top + int(box_h * 0.48)
            foot_y = bottom - int(box_h * 0.05)
            rig = dict(
                character_id=cid,
                root=[round(position.screen_x, 4), round(position.screen_y, 4)],
                head=[round(position.screen_x, 4), round(head_y / plate.height, 4)],
                left_hand=[round((x - box_w * 0.35) / plate.width, 4), round(hand_y / plate.height, 4)],
                right_hand=[round((x + box_w * 0.35) / plate.width, 4), round(hand_y / plate.height, 4)],
                left_foot=[round((x - box_w * 0.2) / plate.width, 4), round(foot_y / plate.height, 4)],
                right_foot=[round((x + box_w * 0.2) / plate.width, 4), round(foot_y / plate.height, 4)],
                scale=scale,
                pose=position.pose,
            )
            (scene_dir / 'layers' / f'character_{cid}_rig.json').write_text(
                json.dumps(rig, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            layers.append(dict(character_id=cid, image=f'layers/{layer_name}',
                               mask=f'layers/{mask_name}', rig=f'layers/character_{cid}_rig.json'))
        # Props as metadata (no pixel masks unless a prop layer was generated).
        props = [dict(name=p, layer=None) for p in contract.required_props]
        (scene_dir / 'props.json').write_text(json.dumps(props, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        scene_manifest = dict(
            scene_id=contract.scene_id, plate='scene_plate.png',
            background='background_plate.png', foreground='foreground_layer.png',
            clean_background=clean_background, layers=layers, props=props,
            segmentation='region_estimate_from_layout', note=(
                'Layer masks are estimated from storyboard positions; semantic segmentation is not available '
                'without a local segmentation model.'),
        )
        (scene_dir / 'scene_manifest.json').write_text(
            json.dumps(scene_manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        manifest['scenes'][contract.scene_id] = dict(directory=str(scene_dir.relative_to(folder)),
                                                    **scene_manifest)
        progress(f'assets {contract.scene_id}')
    (assets_root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return manifest


def build_keyframes(contract, character_bibles: dict, folder: Path, backend=None, *,
                    policy: str = 'plan', width: int = 768, height: int = 432,
                    seed: int = 0, progress=lambda *_: None) -> dict:
    """Build a keyframe plan and, when requested, keyframe images with locked identity."""
    folder = Path(folder)
    out_dir = folder / 'keyframes' / contract.scene_id
    out_dir.mkdir(parents=True, exist_ok=True)
    poses = ['start', 'anticipation', 'main', 'contact', 'end'] if contract.motion_plan.complex_action else ['start', 'main', 'end']
    expressions = ['neutral', 'focused', 'intense'] if contract.motion_plan.complex_action else ['neutral', 'focused']
    plan = dict(scene_id=contract.scene_id, complex_action=contract.motion_plan.complex_action,
                poses=poses, expressions=expressions, keyframes=[])
    if policy == 'plan':
        for index, pose in enumerate(poses):
            plan['keyframes'].append(dict(name=pose, image=None, pose=pose,
                                         expression=expressions[min(index, len(expressions) - 1)],
                                         note='Pose plan only; no image generated in plan mode.'))
        (out_dir / 'keyframe_plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return plan
    if backend is None:
        from .image_gen import make_backend
        backend = make_backend('auto')
    from .image_gen import ImageRequest
    from .prompts import compile_character_prompt
    for index, pose in enumerate(poses):
        expression = expressions[min(index, len(expressions) - 1)]
        for cid in contract.characters:
            bible = character_bibles.get(cid)
            if not bible or not bible.reference_image:
                continue
            char_dir = out_dir / cid
            char_dir.mkdir(exist_ok=True)
            prompt = (f'Keyframe {pose} pose for {bible.name}: {contract.character_actions and contract.character_actions[0].action or "natural action"}. '
                      f'Expression: {expression}. Same character identity, same outfit, same proportions. '
                      f'Full body, {pose} pose, clean background.')
            negative = ('different character, changed outfit, deformed anatomy, extra limbs, text, watermark, ' +
                        'blurry, low quality')
            ref_path = folder / bible.reference_image
            image_path = char_dir / f'{pose}.png'
            progress(f'keyframe {contract.scene_id} {cid} {pose}')
            try:
                result = backend.generate(ImageRequest(
                    prompt=prompt, negative_prompt=negative, width=width, height=height,
                    seed=seed + index * 13 + len(cid), reference=ref_path if ref_path.is_file() else None,
                    operation='reference_conditioned' if ref_path.is_file() else 'text_to_image'),
                    image_path)
                plan['keyframes'].append(dict(name=pose, character_id=cid, image=str(image_path.relative_to(folder)),
                                             pose=pose, expression=expression, seed=result.seed,
                                             backend=result.backend))
            except Exception as error:
                plan['keyframes'].append(dict(name=pose, character_id=cid, image=None, pose=pose,
                                             expression=expression, error=str(error)[:200]))
    (out_dir / 'keyframe_plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return plan
