"""Character Bible and Environment Bible builders with cached master references."""
from __future__ import annotations

from pathlib import Path
import re

from pydantic import BaseModel, ConfigDict, Field

from .image_gen import ImageRequest, UnsupportedCapability, make_backend
from .ollama_local import chat_json, select_text_model
from .prompts import compile_character_prompt, compile_environment_prompt, condense_prompt
from .resources import cached_json, generation_size, sha256_file, sha256_json, write_json
from .schemas import (CharacterBible, CharacterBibleLLM, EnvironmentBible, EnvironmentBibleLLM,
                      StoryUnderstanding)


class BiblesDraft(BaseModel):
    model_config = ConfigDict(extra='forbid')
    characters: list[CharacterBibleLLM] = Field(min_length=1, max_length=24)
    locations: list[EnvironmentBibleLLM] = Field(min_length=1, max_length=24)


SYSTEM = (
    'Anda sutradara karakter dan lingkungan. Dari naskah dan analisis cerita lengkap, susun Character Bible '
    'dan Environment Bible yang konsisten. Untuk setiap karakter gunakan character_id "char_" + nama huruf kecil '
    'tanpa spasi, dan lengkapi: nama, umur, gender, deskripsi fisik, wajah, gaya rambut, warna kulit, proporsi tubuh, '
    'pakaian, warna pakaian, aksesori, kepribadian. Untuk setiap lokasi gunakan location_id "loc_" + nama huruf kecil, '
    'lengkapi arsitektur, furnitur, objek latar, tata letak, palet warna (kode hex), pencahayaan, cuaca, waktu, '
    'dan posisi kamera yang masuk akal. Semua karakter dan lokasi dalam analisis wajib tercakup dengan nama yang sama. '
    'Gunakan detail konkret yang bisa digambar. Balas hanya JSON sesuai skema.'
)


def _norm(value: str) -> str:
    return re.sub(r'[\W_]+', '', value.casefold())


def draft_bibles(understanding: StoryUnderstanding, script: str, *, seed: int = 0,
                 folder: Path | None = None, check_cancel=lambda: None) -> tuple[BiblesDraft, dict]:
    cache_path = Path(folder) / 'bibles_llm.json' if folder else None
    cache_key = sha256_json({'understanding': understanding.model_dump(mode='json'), 'script': script, 'v': 1})
    if cache_path and cache_path.is_file():
        cached = cached_json(cache_path)
        if cached and cached.get('cache_key') == cache_key:
            return BiblesDraft.model_validate(cached['draft']), dict(cached.get('evidence') or {}, cached=True)
    model = select_text_model()
    schema = BiblesDraft.model_json_schema()
    schema['title'] = 'bibles'
    context = understanding.model_dump(mode='json')
    user = (
        'Gunakan analisis cerita dan naskah berikut. Cakup semua karakter dan lokasi.\n\n'
        f'ANALISIS: {context}\n\nNASKAH:\n{script}'
    )
    feedback, last_error = '', None
    for attempt in (1, 2):
        check_cancel()
        data = chat_json(SYSTEM + feedback, user, schema, model=model, timeout=240,
                         num_predict=3600, seed=seed, check_cancel=check_cancel)
        try:
            draft = BiblesDraft.model_validate(data)
            char_names = {_norm(c.name) for c in draft.characters}
            missing_chars = [c.name for c in understanding.characters if _norm(c.name) not in char_names]
            loc_names = {_norm(l.name) for l in draft.locations}
            missing_locs = [l.name for l in understanding.locations if _norm(l.name) not in loc_names]
            if missing_chars or missing_locs:
                raise ValueError(f'Karakter/lokasi belum lengkap: {missing_chars or []} {missing_locs or []}')
            evidence = dict(provider='ollama', model=model['name'], license=model['license'],
                            attempts=attempt, characters=len(draft.characters), locations=len(draft.locations))
            if cache_path:
                write_json(cache_path, dict(cache_key=cache_key, draft=draft.model_dump(mode='json'),
                                            evidence=evidence))
            return draft, evidence
        except Exception as error:
            last_error = error
            feedback = '\nPerbaiki respons. Kesalahan: ' + str(error)[:400]
    raise ValueError(f'Character/Environment Bible gagal validasi: {last_error}')


def prewarm_prompts(draft: BiblesDraft, *, sheets: str = 'standard', style_lock: str | None = None) -> None:
    """Condense all bible prompts to English before any diffusion job loads the GPU."""
    kwargs = dict(style_lock=style_lock) if style_lock else {}
    mode = (sheets or 'standard').casefold()
    views = ['front']
    if mode in {'standard', 'full'}:
        views += ['three_quarter', 'side', 'expression_sheet']
    if mode == 'full':
        views += ['pose_sheet']
    for item in draft.characters:
        bible = CharacterBible(**item.model_dump())
        for view in views:
            condense_prompt(compile_character_prompt(bible, view, **kwargs)[0])
    for item in draft.locations:
        env = EnvironmentBible(**item.model_dump())
        condense_prompt(compile_environment_prompt(env, **kwargs)[0])


def _generate_cached(backend, request: ImageRequest, target: Path) -> dict:
    """Reuse a generated reference when prompt, seed, model and bytes still match."""
    target = Path(target)
    sidecar = target.with_suffix(target.suffix + '.json')
    capabilities = backend.capabilities()
    expected = sha256_json(dict(
        prompt=request.prompt, negative=request.negative_prompt, seed=request.seed,
        width=request.width, height=request.height, reference=str(request.reference) if request.reference else None,
        backend=backend.name, models=capabilities.get('models'),
    ))
    if target.is_file() and sidecar.is_file():
        cached = cached_json(sidecar)
        if cached and cached.get('request_key') == expected and cached.get('sha256') == sha256_file(target):
            return cached
    result = backend.generate(request, target)
    record = result.to_dict()
    record['request_key'] = expected
    write_json(sidecar, record)
    return record


def build_character_bible(draft: BiblesDraft, folder: Path, backend=None, *,
                          sheets: str = 'standard', aspect: str = '16:9',
                          style_lock: str | None = None, seed_base: int = 1000,
                          progress=lambda *_: None) -> dict[str, CharacterBible]:
    """Generate master references (front), then reference-conditioned sheets/views."""
    backend = backend or make_backend()
    folder = Path(folder)
    bibles: dict[str, CharacterBible] = {}
    width, height = generation_size(aspect)
    kwargs = dict(style_lock=style_lock) if style_lock else {}
    for index, item in enumerate(draft.characters):
        bible = CharacterBible(**item.model_dump())
        directory = folder / 'bibles' / 'characters' / bible.character_id
        directory.mkdir(parents=True, exist_ok=True)
        seed = seed_base + index * 17
        prompt, negative = compile_character_prompt(bible, 'front', **kwargs)
        prompt = condense_prompt(prompt)
        master_path = directory / 'front.png'
        progress(f'character master {bible.name}')
        record = _generate_cached(backend, ImageRequest(
            prompt=prompt, negative_prompt=negative, width=width, height=height, seed=seed,
            operation='text_to_image'), master_path)
        bible.front_view = str(master_path.relative_to(folder))
        bible.reference_image = bible.front_view
        generated = {'front': record}
        sheets_mode = (sheets or 'standard').casefold()
        if sheets_mode in {'standard', 'full'}:
            # Turnaround views via reference conditioning keep the same identity.
            for view_index, view in enumerate(('three_quarter', 'side')):
                view_prompt, view_negative = compile_character_prompt(bible, view, **kwargs)
                view_prompt = condense_prompt(view_prompt)
                view_path = directory / f'{view}.png'
                progress(f'character {view} {bible.name}')
                r = _generate_cached(backend, ImageRequest(
                    prompt=view_prompt, negative_prompt=view_negative, width=width, height=height,
                    seed=seed + view_index + 1, reference=master_path,
                    operation='reference_conditioned'), view_path)
                setattr(bible, f'{view}_view', str(view_path.relative_to(folder)))
                generated[view] = r
            expr_prompt, expr_negative = compile_character_prompt(bible, 'expression_sheet', **kwargs)
            expr_prompt = condense_prompt(expr_prompt)
            expr_path = directory / 'expression_sheet.png'
            progress(f'character expression sheet {bible.name}')
            generated['expression_sheet'] = _generate_cached(backend, ImageRequest(
                prompt=expr_prompt, negative_prompt=expr_negative, width=width, height=height,
                seed=seed + 11, reference=master_path, operation='reference_conditioned'), expr_path)
            bible.expression_sheet = str(expr_path.relative_to(folder))
        if sheets_mode == 'full':
            pose_prompt, pose_negative = compile_character_prompt(bible, 'pose_sheet', **kwargs)
            pose_prompt = condense_prompt(pose_prompt)
            pose_path = directory / 'pose_sheet.png'
            progress(f'character pose sheet {bible.name}')
            generated['pose_sheet'] = _generate_cached(backend, ImageRequest(
                prompt=pose_prompt, negative_prompt=pose_negative, width=width, height=height,
                seed=seed + 13, reference=master_path, operation='reference_conditioned'), pose_path)
            bible.pose_sheet = str(pose_path.relative_to(folder))
        bibles[bible.character_id] = bible
        write_json(directory / 'bible.json', dict(bible.model_dump(mode='json'), generation=generated))
    return bibles


def build_environment_bible(draft: BiblesDraft, folder: Path, backend=None, *,
                            aspect: str = '16:9', style_lock: str | None = None,
                            seed_base: int = 2000, progress=lambda *_: None) -> dict[str, EnvironmentBible]:
    backend = backend or make_backend()
    folder = Path(folder)
    bibles: dict[str, EnvironmentBible] = {}
    width, height = generation_size(aspect)
    kwargs = dict(style_lock=style_lock) if style_lock else {}
    for index, item in enumerate(draft.locations):
        env = EnvironmentBible(**item.model_dump())
        directory = folder / 'bibles' / 'environments' / env.location_id
        directory.mkdir(parents=True, exist_ok=True)
        prompt, negative = compile_environment_prompt(env, **kwargs)
        prompt = condense_prompt(prompt)
        ref_path = directory / 'reference.png'
        progress(f'environment master {env.name}')
        record = _generate_cached(backend, ImageRequest(
            prompt=prompt, negative_prompt=negative, width=width, height=height,
            seed=seed_base + index * 13, operation='text_to_image'), ref_path)
        env.reference_image = str(ref_path.relative_to(folder))
        bibles[env.location_id] = env
        write_json(directory / 'bible.json', dict(env.model_dump(mode='json'), generation={'reference': record}))
    return bibles
