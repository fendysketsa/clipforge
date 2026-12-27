"""Story Understanding Engine: read the complete script before any storyboard or image prompt."""
from __future__ import annotations

import json
from pathlib import Path

from .ollama_local import chat_json, select_text_model
from .resources import cached_json, sha256_json, write_json
from .schemas import StoryUnderstanding

SYSTEM = (
    'Anda sutradara dan analis naskah film. Baca SELURUH naskah dari awal sampai akhir sebelum menjawab. '
    'Jangan menganalisis hanya kalimat pertama. ' 
    'Ekstrak konteks cerita lengkap: semua karakter, hubungan antarkarakter, siapa yang berbicara, '
    'siapa yang mendengar, semua lokasi, waktu kejadian, urutan peristiwa, emosi, aktivitas, properti, '
    'pakaian, konflik, suasana, dan perubahan kondisi lingkungan. '
    'Setiap peristiwa harus berdiri sendiri dengan urutan order 1,2,3,... dan menyebut lokasi, karakter, '
    'dialog (bila ada), emosi, properti, dan ringkasan kejadian. '
    'Gunakan nama karakter dan lokasi yang sama persis dengan naskah. Jangan menambah kejadian atau tokoh '
    'yang tidak ada di naskah. Tulis dalam bahasa Indonesia. Balas hanya JSON sesuai skema.'
)


def understand_script(script: str, *, folder: Path | None = None, seed: int = 0,
                      check_cancel=lambda: None) -> tuple[StoryUnderstanding, dict]:
    """Return the validated whole-story understanding and evidence."""
    if not isinstance(script, str) or len(script.strip()) < 8:
        raise ValueError('Naskah terlalu pendek untuk analisis.')
    script = script.strip()
    cache_key = sha256_json({'script': script, 'model': 'text-v1', 'seed': seed})
    cache_path = Path(folder) / 'understanding.json' if folder else None
    if cache_path and cache_path.is_file():
        cached = cached_json(cache_path)
        if cached and cached.get('cache_key') == cache_key:
            understanding = StoryUnderstanding.model_validate(cached['understanding'])
            return understanding, dict(cached.get('evidence') or {}, cached=True)

    model = select_text_model()
    schema = StoryUnderstanding.model_json_schema()
    schema['title'] = 'story_understanding'
    user = (
        'Naskah lengkap di bawah ini. Baca semuanya, lalu ekstrak konteks cerita lengkap.\n\n'
        f'NASKAH:\n{script}'
    )
    feedback = ''
    last_error = None
    for attempt in (1, 2):
        check_cancel()
        data = chat_json(SYSTEM + feedback, user, schema, model=model, timeout=240,
                         num_predict=3600, seed=seed, check_cancel=check_cancel)
        try:
            understanding = StoryUnderstanding.model_validate(data)
            evidence = dict(provider='ollama', model=model['name'], license=model['license'],
                            digest=model.get('digest'), attempts=attempt, script_sha256=sha256_json(script),
                            events=len(understanding.events), characters=len(understanding.characters))
            if cache_path:
                write_json(cache_path, dict(cache_key=cache_key, understanding=understanding.model_dump(mode='json'),
                                            evidence=evidence))
            return understanding, evidence
        except Exception as error:  # pydantic ValidationError and ValueError
            last_error = error
            feedback = ('\nPerbaiki respons sebelumnya. Kesalahan: ' + str(error)[:350]
                        + '\nPastikan semua field wajib terisi dan nama karakter/lokasi konsisten.')
    raise ValueError(f'Story Understanding gagal validasi: {last_error}')
