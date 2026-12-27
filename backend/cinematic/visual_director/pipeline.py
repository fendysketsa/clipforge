"""End-to-end pipeline: Script -> Story Understanding -> Bibles -> Storyboard ->
Visual Prompt Compiler -> Local Image Generation -> Validation -> Repair ->
Animation Assets -> Keyframes -> HyperFrames -> Final Video."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

from .assets import build_keyframes, prepare_animation_assets
from .bibles import build_character_bible, build_environment_bible, draft_bibles, prewarm_prompts
from .continuity import build_states, detect_conflicts
from .image_gen import make_backend
from .ollama_local import select_text_model, select_vision_model, status as ollama_status, unload_models
from .prompts import compile_scene_prompt, condense_prompt
from .render import build_project, render_project
from .repair import repair_scene
from .resources import generation_size, write_json, sha256_json
from .schemas import StoryUnderstanding, SceneVisualContract
from .storyboard import build_contracts, draft_storyboard, scene_durations
from .understanding import understand_script
from .validation import run_validation


def run_pipeline(script: str, out_dir: str | Path, *, aspect: str = '16:9', fps: int = 24,
                 max_seconds: int = 60, target_seconds: int | None = None,
                 seed: int = 42, style_lock: str | None = None, sheets: str = 'standard',
                 keyframes: str = 'plan', backend_name: str = 'auto', render: bool = True,
                 progress=lambda *_: None, check_cancel=lambda: None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    folder = out_dir
    started = time.monotonic()
    report = dict(out=str(folder), started_at=time.strftime('%Y-%m-%dT%H:%M:%S'), stages={})
    progress('stage: story understanding')
    check_cancel()
    understanding, ev = understand_script(script, folder=folder, seed=seed, check_cancel=check_cancel)
    report['stages']['story_understanding'] = ev
    write_json(folder / 'story_understanding.json', understanding.model_dump(mode='json'))

    progress('stage: character and environment bibles')
    check_cancel()
    draft, ev = draft_bibles(understanding, script, folder=folder, seed=seed, check_cancel=check_cancel)
    report['stages']['bibles_llm'] = ev
    backend = make_backend(backend_name)
    width, height = generation_size(aspect)
    unload_models()
    prewarm_prompts(draft, sheets=sheets, style_lock=style_lock)
    character_bibles = build_character_bible(
        draft, folder, backend=backend, sheets=sheets, aspect=aspect,
        style_lock=style_lock, seed_base=seed + 1000, progress=progress)
    environment_bibles = build_environment_bible(
        draft, folder, backend=backend, aspect=aspect, style_lock=style_lock,
        seed_base=seed + 2000, progress=progress)
    report['stages']['bibles'] = dict(characters=list(character_bibles), locations=list(environment_bibles),
                                     backend=backend.name, capabilities=backend.capabilities(),
                                     sheets=sheets)
    write_json(folder / 'character_bibles.json',
               {k: v.model_dump(mode='json') for k, v in character_bibles.items()})
    write_json(folder / 'environment_bibles.json',
               {k: v.model_dump(mode='json') for k, v in environment_bibles.items()})

    progress('stage: storyboard')
    check_cancel()
    storyboard, ev = draft_storyboard(understanding, script, folder=folder, seed=seed, check_cancel=check_cancel)
    report['stages']['storyboard_llm'] = ev
    total_duration = target_seconds if target_seconds else min(max_seconds, max(6, len(storyboard.scenes) * 4))
    contracts = build_contracts(storyboard, understanding, character_bibles, environment_bibles,
                               total_duration=total_duration, max_seconds=max_seconds,
                               style_lock=style_lock)
    # Validate contracts explicitly (already validated in constructor, but re-check).
    for contract in contracts:
        SceneVisualContract.model_validate(contract.model_dump(mode='json'))

    progress('stage: continuity')
    states, constraints = build_states(contracts, character_bibles, environment_bibles)
    conflicts = detect_conflicts(contracts, states)
    report['stages']['continuity'] = dict(states=states, conflicts=conflicts)
    write_json(folder / 'continuity.json', dict(states=states, constraints=constraints, conflicts=conflicts))

    progress('stage: prompt compiler')
    for index, contract in enumerate(contracts):
        continuity_for_scene = constraints[index] if index < len(constraints) else []
        positive, negative = compile_scene_prompt(
            contract, character_bibles, environment_bibles, style_lock=style_lock or None,
            continuity_constraints=continuity_for_scene)
        contract.generation_prompt = condense_prompt(positive)
        contract.negative_prompt = negative
        contract.model_validate(contract.model_dump(mode='json'))
    write_json(folder / 'storyboard.json', [c.model_dump(mode='json') for c in contracts])

    progress('stage: image generation')
    image_paths: dict[str, Path] = {}
    vision_model = select_vision_model()
    other_paths = []
    unload_models()
    backend_caps = {}
    try:
        backend_caps = backend.capabilities()
    except Exception:
        backend_caps = {}
    for contract in contracts:
        check_cancel()
        progress(f'generate {contract.scene_id}')
        path = folder / 'images' / f'{contract.scene_id}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        ref = None
        for cid in contract.characters:
            bible = character_bibles.get(cid)
            if bible and bible.reference_image:
                candidate = folder / bible.reference_image
                if candidate.is_file():
                    ref = candidate
                    break
        from .image_gen import ImageRequest
        ip_adapter = None
        if ref is not None and backend_caps.get('ip_adapter'):
            ip_adapter = dict(preset=os.getenv('CLIPFORGE_VISUAL_IPADAPTER_PRESET', 'PLUS (high strength)'),
                              weight=float(os.getenv('CLIPFORGE_VISUAL_IPADAPTER_WEIGHT', '0.75')))
        controlnets = {}
        env = environment_bibles.get(contract.location_id)
        env_ref = folder / env.reference_image if env and env.reference_image else None
        if env_ref is not None and env_ref.is_file() and backend_caps.get('controlnet_depth'):
            controlnets['depth'] = dict(image=str(env_ref),
                                        strength=float(os.getenv('CLIPFORGE_VISUAL_DEPTH_STRENGTH', '0.5')))
        request = ImageRequest(
            prompt=contract.generation_prompt, negative_prompt=contract.negative_prompt,
            width=width, height=height, seed=seed + int(contract.scene_id.split('_')[1]) * 31,
            reference=ref, operation='reference_conditioned' if ref else 'text_to_image',
            ip_adapter=ip_adapter, controlnets=controlnets)
        result = backend.generate(request, path)
        image_paths[contract.scene_id] = Path(result.path)
        other_paths.append(Path(result.path))
    report['stages']['images'] = dict(paths={k: str(v) for k, v in image_paths.items()},
                                     count=len(image_paths), backend=backend.name)

    progress('stage: visual validation')
    validations = {}
    for contract in contracts:
        check_cancel()
        vpath = folder / 'validation' / f'{contract.scene_id}.json'
        vpath.parent.mkdir(parents=True, exist_ok=True)
        result = run_validation(image_paths[contract.scene_id], contract, character_bibles,
                                environment_bibles, other_paths=[p for p in other_paths if p != image_paths[contract.scene_id]],
                                model=vision_model, save_to=vpath, root=folder)
        validations[contract.scene_id] = result
    report['stages']['validation'] = {k: v.model_dump(mode='json') for k, v in validations.items()}

    progress('stage: automatic repair')
    repair_logs = {}
    for contract in contracts:
        check_cancel()
        if validations[contract.scene_id].status == 'passed':
            repair_logs[contract.scene_id] = dict(scene_id=contract.scene_id, strategy='none_needed',
                                                 final_status='passed', attempts=[])
            continue
        progress(f'repair {contract.scene_id}')
        new_contract, new_image, new_validation, log = repair_scene(
            contract, image_paths[contract.scene_id], validations[contract.scene_id],
            dict(folder=folder, continuity_constraints=constraints[contracts.index(contract)],
                 style_lock=style_lock, seed=seed, width=width, height=height,
                 other_image_paths=other_paths, vision_model=vision_model),
            backend, character_bibles, environment_bibles, max_retries=2,
            save_dir=folder / 'repair', check_cancel=check_cancel)
        contracts[contracts.index(contract)] = new_contract
        image_paths[contract.scene_id] = new_image
        validations[contract.scene_id] = new_validation
        repair_logs[contract.scene_id] = log
    report['stages']['repair'] = repair_logs
    write_json(folder / 'storyboard.json', [c.model_dump(mode='json') for c in contracts])

    progress('stage: animation assets')
    check_cancel()
    asset_manifest = prepare_animation_assets(contracts, image_paths, {}, character_bibles,
                                             environment_bibles, folder, progress=progress)
    report['stages']['assets'] = dict(manifest='animation-assets/manifest.json',
                                     scenes=list(asset_manifest['scenes'].keys()))

    progress('stage: keyframes')
    check_cancel()
    keyframe_reports = {}
    for contract in contracts:
        if contract.motion_plan.complex_action or keyframes != 'plan':
            kf = build_keyframes(contract, character_bibles, folder, backend=backend if keyframes == 'full' else None,
                                 policy=keyframes, width=width, height=height, seed=seed, progress=progress)
            keyframe_reports[contract.scene_id] = kf
    report['stages']['keyframes'] = dict(policy=keyframes, scenes=list(keyframe_reports))

    progress('stage: hyperframes render')
    final_video = None
    if render:
        check_cancel()
        project = build_project(folder, contracts, image_paths, fps=fps, size=(width, height),
                                title=understanding.title)
        output_path = folder / 'final.mp4'
        render_info = render_project(project, output_path, timeout=900)
        final_video = render_info
        report['stages']['render'] = render_info
    else:
        report['stages']['render'] = dict(skipped=True)

    report['elapsed_seconds'] = round(time.monotonic() - started, 2)
    report['limitations'] = [
        'Character consistency depends on local sd.cpp reference conditioning; if /images/edits is unavailable, '
        'generation falls back to text-only prompts with the same identity description.',
        'Layer masks are estimated from storyboard positions, not semantic segmentation, because no local '
        'segmentation model is installed.',
        'ComfyUI-only features (ControlNet, IP-Adapter, regional prompts, inpaint/outpaint) are implemented '
        'in the adapter but require a running ComfyUI with compatible models; the default local backend is sd.cpp.',
        'Vision validation uses qwen3-vl:4b and can be wrong; failed scenes are retried at most twice.',
    ]
    write_json(folder / 'report.json', report)
    progress('done')
    return dict(out=str(folder), report=report, final_video=final_video, validations=validations)


def run_acceptance(stories: list[tuple[str, str]], root: Path, **kwargs) -> dict:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    results = {}
    for slug, script in stories:
        story_dir = root / slug
        results[slug] = run_pipeline(script, story_dir, **kwargs)
    summary = dict(stories=list(results), elapsed_seconds=sum(r['report']['elapsed_seconds'] for r in results.values()))
    write_json(root / 'acceptance-summary.json', summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description='ClipForge Visual Intelligence Engine')
    parser.add_argument('--script', help='Naskah lengkap')
    parser.add_argument('--script-file', type=Path, help='File naskah')
    parser.add_argument('--out', type=Path, required=True, help='Folder keluaran')
    parser.add_argument('--aspect', default='16:9', choices=['16:9', '9:16', '1:1'])
    parser.add_argument('--fps', type=int, default=24, choices=[24, 30])
    parser.add_argument('--max-seconds', type=int, default=60)
    parser.add_argument('--target-seconds', type=int, default=None)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--style-lock', default=None)
    parser.add_argument('--sheets', default='standard', choices=['compact', 'standard', 'full'])
    parser.add_argument('--keyframes', default='plan', choices=['plan', 'full'])
    parser.add_argument('--backend', default='auto', choices=['auto', 'sd', 'comfy'])
    parser.add_argument('--no-render', action='store_true')
    parser.add_argument('--acceptance', action='store_true', help='Jalankan dua cerita contoh')
    args = parser.parse_args()
    if args.acceptance:
        stories = _acceptance_stories()
        summary = run_acceptance(stories, args.out, aspect=args.aspect, fps=args.fps,
                                 max_seconds=args.max_seconds, seed=args.seed, sheets=args.sheets,
                                 keyframes=args.keyframes, backend_name=args.backend, render=not args.no_render,
                                 progress=lambda *a: print('PROGRESS', *a, flush=True))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return
    script = args.script
    if args.script_file:
        script = args.script_file.read_text(encoding='utf-8')
    if not script:
        parser.error('--script atau --script-file wajib diisi')
    result = run_pipeline(script, args.out, aspect=args.aspect, fps=args.fps,
                          max_seconds=args.max_seconds, target_seconds=args.target_seconds,
                          seed=args.seed, style_lock=args.style_lock, sheets=args.sheets,
                          keyframes=args.keyframes, backend_name=args.backend,
                          render=not args.no_render, progress=lambda *a: print('PROGRESS', *a, flush=True))
    print(json.dumps(dict(out=result['out'], final_video=result['final_video'],
                          validations={k: v.status for k, v in result['validations'].items()}),
                      ensure_ascii=False, indent=2))


def _acceptance_stories():
    return [
        ('cerita-anak-kura-kura', (
            'Di halaman sekolah yang teduh, seekor kura-kura kecil bernama Tiko sedang menangis karena cangkangnya '
            'retak setelah terjatuh dari tangga. Seekor kancil bernama Liko mendekat, bertanya apa yang terjadi, lalu '
            'mengambil kain bersih dari tasnya dan menutup retakan cangkang Tiko dengan lembut. Tiko berhenti menangis '
            'dan tersenyum. Mereka berjalan bersama menuju ruang UKS, sementara guru piket melihat dari jendela dan '
            'mengangguk senang. Cuaca cerah, burung berkicau, dan bendera sekolah berkibar di halaman.'
        )),
        ('cerita-drama-lampu-merah', (
            'Malam hari di halte bus yang sepi, seorang mahasiswa bernama Arif melihat seorang nenek bernama Nenek Sari '
            'duduk sendirian dengan tas belanja yang berat. Lampu jalan berkedip, hujan gerimis turun, dan angin malam '
            'dingin. Arif menawarkan diri membawakan tas nenek, menuntunnya menyeberang jalan yang basah, lalu '
            'menunggu bus bersamanya. Nenek Sari tersenyum dan mendoakan Arif. Saat bus datang, Arif membantu nenek '
            'naik, lalu melambaikan tangan dari halte yang mulai sepi. Lampu merah berubah hijau, dan hujan berhenti.'
        )),
    ]


if __name__ == '__main__':
    main()
