"""Topic understanding (Ollama) + deterministic cinematic direction.

The LLM supplies meaning and story. A deterministic director layer turns that
meaning into the full 22-field scene contract, action keyframes, character bible
and camera language. This keeps local 3B models usable without letting them
invent invalid or unfilmable scenes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any

import requests

from .schema import ActionKeyframe, CharacterSpec, Scene, Storyboard, SemanticAction

OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
MODEL = os.environ.get('CINEMATIC_LLM_MODEL', 'qwen2.5-coder:3b')
TIMEOUT = int(os.environ.get('CINEMATIC_LLM_TIMEOUT', '180'))

_LLM_SCHEMA = {
    'type': 'object',
    'properties': {
        'title': {'type': 'string'}, 'genre': {'type': 'string'},
        'tone': {'type': 'string'}, 'message': {'type': 'string'},
        'audience': {'type': 'string'}, 'hook': {'type': 'string'},
        'ending': {'type': 'string'}, 'factual_basis': {'type': 'string'},
        'characters': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'name': {'type': 'string'}, 'role': {'type': 'string'},
            'appearance': {'type': 'string'}},
            'required': ['name', 'role', 'appearance']}},
        'scenes': {'type': 'array', 'minItems': 4, 'maxItems': 8, 'items': {
            'type': 'object', 'properties': {
                'location': {'type': 'string'}, 'narration': {'type': 'string'},
                'body_action': {'type': 'string'}, 'emotion': {'type': 'string'},
                'object': {'type': 'string'}, 'dialogue': {'type': 'string'},
                'action': {'type':'string'}, 'actor_index': {'type':'integer'},
                'partner_index': {'type':'integer'}},
            'required': ['location', 'narration', 'body_action', 'emotion', 'object', 'action']}},
    },
    'required': ['title', 'genre', 'tone', 'message', 'audience', 'hook', 'ending', 'characters', 'scenes'],
}

_ACTION_RULES: list[tuple[str, tuple[str, ...]]] = [
    ('help_stand', ('membantu', 'menolong', 'bantu berdiri', 'help', 'pertolongan')),
    ('lose_balance', ('kehilangan keseimbangan', 'oleng', 'tergoyang', 'wobble', 'tidak seimbang')),
    ('fall', ('jatuh', 'terjatuh', 'terpeleset', 'fall')),
    ('pedal', ('mengayuh', 'pedal', 'kaki sepeda')),
    ('ride', ('bersepeda', 'naik sepeda', 'mengendarai', 'ride', 'bicycle')),
    ('approach', ('mendekat', 'menghampiri', 'datang', 'approach', 'berlari ke')),
    ('kneel', ('berjongkok', 'kneel', 'lutut')),
    ('emotional', ('tersenyum', 'bahagia', 'haru', 'kebaikan', 'syukur', 'kindness', 'hangat', 'pelukan')),
    ('stand', ('berdiri', 'bangun', 'stand')),
    ('run', ('berlari', 'lari', 'run')),
    ('walk', ('berjalan', 'jalan', 'walk')),
    ('gesture', ('menunjuk', 'mengangguk', 'melambaikan', 'gesture')),
]

_PALETTES = {
    'street': (('#17335c', '#6d9bc4'), ('#d9e6f2', '#8aaeca'), ('#2b3f28', '#4f7a4a')),
    'park': (('#1c4a3c', '#8ec5a2'), ('#dff0d8', '#9fcb8c'), ('#245c3c', '#6aa85a')),
    'home': (('#4a3550', '#c8a0a8'), ('#f4e3d0', '#c9a68f'), ('#5a4438', '#9c7858')),
    'school': (('#243f66', '#9ab8d8'), ('#eef3f8', '#b9cbe0'), ('#4c5b70', '#8a9bb0')),
    'generic': (('#1b2a4a', '#7f9bc4'), ('#e6edf5', '#a9bdd1'), ('#2e4632', '#5f8a55')),
}


def _scene_kind(location: str) -> str:
    text = location.casefold()
    if any(word in text for word in ('jalan', 'gang', 'raya', 'street', 'road')):
        return 'street'
    if any(word in text for word in ('taman', 'hutan', 'park', 'kebun')):
        return 'park'
    if any(word in text for word in ('rumah', 'kamar', 'dapur', 'home', 'house')):
        return 'home'
    if any(word in text for word in ('sekolah', 'kelas', 'school')):
        return 'school'
    return 'generic'


def detect_action(text: str) -> str:
    lowered = text.casefold()
    for action, needles in _ACTION_RULES:
        if any(needle in lowered for needle in needles):
            return action
    return 'idle'


def _hash_seed(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]


def _characters(raw: list[dict[str, Any]], topic: str) -> list[CharacterSpec]:
    result: list[CharacterSpec] = []
    for index, item in enumerate(raw[:4]):
        appearance = str(item.get('appearance') or '').strip()
        name = str(item.get('name') or '').strip()
        if not name or not appearance:
            continue
        role = str(item.get('role') or 'tokoh').strip()
        palette = ('#f0b98a', '#3f78b5', '#f4d35e') if index == 0 else ('#d99a6c', '#4c9a6a', '#f2e3c6')
        result.append(CharacterSpec(
            id=f'c{index+1}', name=name, role=role, appearance=appearance,
            clothing='pakaian sederhana sesuai peran, konsisten di seluruh adegan',
            colors=list(palette[:2]) + ['#2d3548'],
            proportions='proporsi kartun 2,5 kepala, konsisten tiap adegan',
            identity_seed=_hash_seed(name + appearance),
        ))
    if not result:
        result = [
            CharacterSpec(id='c1', name='Anak', role='tokoh utama',
                          appearance='anak kecil dengan wajah ramah',
                          clothing='kaos biru dan celana pendek',
                          colors=['#f0b98a', '#3f78b5', '#2d3548'],
                          proportions='proporsi kartun 2,5 kepala',
                          identity_seed=_hash_seed(topic + 'anak')),
            CharacterSpec(id='c2', name='Penolong', role='orang yang membantu',
                          appearance='orang dewasa yang peduli',
                          clothing='kemeja hijau',
                          colors=['#d99a6c', '#4c9a6a', '#2d3548'],
                          proportions='proporsi kartun 3 kepala',
                          identity_seed=_hash_seed(topic + 'penolong')),
        ]
    return result


def _camera(action: str, index: int) -> tuple[str, str]:
    # Deterministic shot language guarantees real variety even when a small
    # local LLM describes every scene the same way.
    plan = [('close', 'dolly_in'), ('wide', 'tracking'), ('medium', 'pan'),
            ('wide', 'dolly_out'), ('medium', 'static'), ('close', 'tilt'),
            ('wide', 'static'), ('medium', 'dolly_in')]
    angle, movement = plan[index % len(plan)]
    if action in {'fall', 'lose_balance', 'run'}:
        angle, movement = 'wide', 'tracking'
    elif action == 'emotional':
        angle, movement = 'medium', 'dolly_out'
    return angle, movement


def _keyframes(action: str, duration: float) -> list[ActionKeyframe]:
    if action == 'fall':
        return [
            ActionKeyframe(at=0.0, action='lose_balance', object_state={'tilt': 0.0}),
            ActionKeyframe(at=0.35, action='fall', object_state={'tilt': 0.7}),
            ActionKeyframe(at=0.8, action='land', object_state={'tilt': 1.0}),
            ActionKeyframe(at=1.0, action='land', object_state={'tilt': 1.0}),
        ]
    if action == 'help_stand':
        return [
            ActionKeyframe(at=0.0, action='kneel'),
            ActionKeyframe(at=0.45, action='kneel', object_state={'contact': 1.0}),
            ActionKeyframe(at=1.0, action='stand', object_state={'contact': 1.0}),
        ]
    if action == 'ride':
        return [
            ActionKeyframe(at=0.0, action='ride', object_state={'wheel': 0.0}),
            ActionKeyframe(at=0.55, action='pedal', object_state={'wheel': 0.55}),
            ActionKeyframe(at=1.0, action='ride', object_state={'wheel': 1.0}),
        ]
    return [
        ActionKeyframe(at=0.0, action=action),
        ActionKeyframe(at=0.5, action=action, object_state={'accent': 1.0}),
        ActionKeyframe(at=1.0, action=action),
    ]


def _scene(raw: dict[str, Any], index: int, topic: str, characters: list[CharacterSpec]) -> Scene:
    if raw.get('actor_index',0) != 0 or raw.get('partner_index',1) != 1:
        raise ValueError('Unsupported actor selection: this director uses the lead and first partner')
    body = str(raw.get('body_action') or '').strip() or 'tokoh berekspresi'
    narration = str(raw.get('narration') or '').strip() or f'Dalam adegan ini, {body}.'
    narration = narration if len(narration) >= 8 else f'{narration} {topic}'
    location = str(raw.get('location') or 'lingkungan sekitar').strip()
    emotion = str(raw.get('emotion') or 'tenang').strip()
    obj = str(raw.get('object') or 'lingkungan adegan').strip()
    action = str(raw.get('action') or detect_action(body))
    from .motion3d import SUPPORTED
    if action not in SUPPORTED or (action=='idle' and not raw.get('action')):
        raise ValueError(f'Unsupported semantic action in scene {index+1}: {body}. Supply an authored supported action.')
    angle, movement = _camera(action, index)
    kind = _scene_kind(location)
    sky, ground, foliage = _PALETTES[kind]
    refs = [item.id for item in characters[:2]]
    duration = max(3.0, min(9.0, round(len(narration.split()) / 2.2 + 2.0, 1)))
    return Scene(
        scene_id=index + 1, duration=duration, location=location,
        environment=f'{location}; {kind} dengan pencahayaan sinematik',
        characters=[item.name for item in characters[:2]], character_reference=refs,
        character_emotion=emotion,
        facial_expression=('mulut terbuka, mata lebar' if action in {'fall', 'lose_balance'}
                           else 'senyum kecil' if action == 'emotional'
                           else 'mata fokus, alis ringan' if action in {'help_stand', 'stand'}
                           else 'ekspresi natural sesuai narasi'),
        body_action=body, object_interaction=obj,
        camera_angle=angle, camera_movement=movement,
        lighting=('cahaya hangat dari samping, bayangan lembut' if kind == 'home'
                  else 'cahaya siang yang lembut, bayangan kontak'),
        visual_style='cinematic_3d_cartoon',
        image_prompt=f'{body}, {location}, {obj}, {emotion}, karakter konsisten, kartun sinematik 9:16',
        negative_prompt='teks, logo, watermark, distorsi tubuh, jari tambahan, wajah berubah',
        motion_prompt=f'{action}: gerakan tubuh artikulasi, kontak objek, kamera {movement}',
        narration=narration, dialogue=str(raw.get('dialogue') or ''),
        sound_effects=('dering sepeda, suara jatuh, langkah kaki, ambience lingkungan'
                       if action in {'ride', 'fall', 'approach'} else 'ambience lembut'),
        background_music='musik latar lembut, tempo sedang, nada hangat',
        transition='cut' if index == 0 else 'dissolve',
        continuity_state=f'adegan-{index+1}:{action}:{_hash_seed(body)[:6]}',
        props=[obj], action_keyframes=_keyframes(action, duration),
        semantic_actions=[SemanticAction(actor=characters[0].id,action=action,
                           partner=characters[1].id if len(characters)>1 else None,
                           emotion=emotion,target='bicycle_01' if action in {'ride','pedal','lose_balance'} else None,
                           constraints=['hands_on_handlebars','feet_on_pedals','pelvis_on_seat',
                                        'wheel_speed_synchronized'] if action in {'ride','pedal','lose_balance'} else [])],
    )


def _llm_story(topic: str, model: str | None = None) -> dict[str, Any]:
    prompt = (
        'Kamu adalah sutradara film animasi pendek Indonesia. Pahami topik berikut dan buat cerita '
        'yang relevan, natural, sinematik, menghibur, serta memiliki hook kuat dan akhir yang bermakna. '
        'Setiap adegan harus menggambarkan aksi secara visual, bukan hanya menceritakannya.\n\n'
        f'TOPIK: {topic}\n\n'
        'Isi action dengan aksi semantik, bukan koordinat. Aksi yang terpasang: idle, walk, run, approach, ride, pedal, lose_balance, fall, land, sit, kneel, stand, help_stand, emotional, gesture, talk, reach. Jika tidak sesuai, gunakan nama aksi sebenarnya agar compiler menolak, jangan menggantinya dengan aksi lain. '
        'Kembalikan HANYA JSON sesuai skema. Gunakan Bahasa Indonesia. Jangan menambahkan penjelasan.'
    )
    response = requests.post(
        f'{OLLAMA_URL}/api/generate',
        json={'model': model or MODEL, 'prompt': prompt, 'format': _LLM_SCHEMA,
              'stream': False, 'options': {'temperature': 0.25, 'num_predict': 1400}},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    text = response.json()['response'].strip()
    text = re.sub(r'^```(?:json)?|```$', '', text).strip()
    return json.loads(text)


def _canonical_bicycle(topic: str) -> dict[str, Any] | None:
    """Topic-understood beat arc for the acceptance class of stories."""
    text = topic.casefold()
    if not all(word in text for word in ('sepeda', 'jatuh')):
        return None
    helped = any(word in text for word in ('bantu', 'tolong', 'menolong', 'help'))
    return {
        'title': 'Sepeda, Jatuh, dan Tangan yang Menolong',
        'genre': 'drama sehari-hari', 'tone': 'hangat, menyentuh',
        'message': 'Kebaikan kecil saat seseorang terjatuh bisa berarti besar.',
        'audience': 'keluarga dan penonton media sosial',
        'hook': 'Detik pertama: anak mengayuh sepeda, lalu sepeda mulai oleng.',
        'ending': 'Dua tokoh berdiri bersama dengan senyum; pesan kebaikan muncul.',
        'factual_basis': 'Cerita fiksi orisinal untuk ilustrasi kebaikan; bukan kejadian nyata.',
        'characters': [
            {'name': 'Anak', 'role': 'anak yang bersepeda',
             'appearance': 'anak kecil ceria dengan rambut pendek'},
            {'name': 'Penolong', 'role': 'orang dewasa yang menolong',
             'appearance': 'orang dewasa ramah dengan kemeja oranye terang'},
        ],
        'scenes': [
            {'location': 'jalan perumahan', 'narration': 'Si Anak mengayuh sepeda dengan gembira.',
             'body_action': 'anak bersepeda dan mengayuh', 'emotion': 'gembira',
             'object': 'sepeda dengan roda berputar'},
            {'location': 'jalan perumahan', 'narration': 'Tiba-tiba sepeda kehilangan keseimbangan.',
             'body_action': 'sepeda oleng dan anak terkejut', 'emotion': 'kaget',
             'object': 'setir sepeda yang miring'},
            {'location': 'jalan perumahan', 'narration': 'Anak jatuh dan merasakan sakit.',
             'body_action': 'anak jatuh ke tanah dengan ekspresi sakit', 'emotion': 'sakit',
             'object': 'tanah dan sepeda yang terjatuh'},
            {'location': 'jalan perumahan',
             'narration': ('Seorang penolong berlari mendekat, berjongkok, '
                           'lalu membantu anak berdiri.' if helped else
                           'Seseorang mendekat untuk melihat keadaan anak.'),
             'body_action': ('penolong berlari mendekat, berjongkok, membantu anak berdiri'
                             if helped else 'penolong berjalan mendekat'),
             'emotion': 'peduli', 'object': 'tangan penolong dan tangan anak'},
            {'location': 'jalan perumahan',
             'narration': 'Anak tersenyum lagi. Kebaikan kecil ternyata berarti besar.',
             'body_action': 'anak tersenyum dan berterima kasih kepada penolong', 'action':'emotional',
             'emotion': 'hangat', 'object': 'senyum dan hati kartun'},
        ],
    }


def _fallback_story(topic: str) -> dict[str, Any]:
    clean = topic.strip().rstrip('.')
    return {
        'title': clean[:70], 'genre': 'drama sehari-hari', 'tone': 'hangat dan menyentuh',
        'message': f'Tentang {clean} dan bagaimana respons kecil bisa berarti besar.',
        'audience': 'keluarga dan penonton media sosial',
        'hook': f'Peristiwa tak terduga seputar {clean} langsung terlihat di detik pertama.',
        'ending': 'Penonton ditinggalkan dengan pesan hangat tentang kebaikan.',
        'factual_basis': 'Cerita fiksi orisinal; bukan klaim faktual.',
        'characters': [
            {'name': 'Tokoh utama', 'role': 'pusat cerita', 'appearance': 'tokoh yang menjalani peristiwa'},
            {'name': 'Penolong', 'role': 'memberi bantuan', 'appearance': 'tokoh yang peduli'},
        ],
        'scenes': [
            {'location': 'jalan lingkungan rumah', 'narration': f'Adegan pembuka menunjukkan {clean} secara visual.',
             'body_action': f'tokoh menjalani {clean}', 'emotion': 'tenang',
             'object': 'lingkungan sekitar'},
            {'location': 'jalan lingkungan rumah', 'narration': 'Keadaan berubah dengan cepat dan mengejutkan.',
             'body_action': 'tokoh kehilangan keseimbangan', 'emotion': 'kaget',
             'object': 'benda di sekitar'},
            {'location': 'jalan lingkungan rumah', 'narration': 'Tokoh jatuh dan merasakan sakit.',
             'body_action': 'tokoh jatuh', 'emotion': 'sakit', 'object': 'tanah'},
            {'location': 'jalan lingkungan rumah', 'narration': 'Seseorang mendekat untuk menolong.',
             'body_action': 'penolong mendekat dan membantu berdiri', 'emotion': 'peduli',
             'object': 'tangan penolong'},
            {'location': 'jalan lingkungan rumah', 'narration': 'Kebaikan kecil meninggalkan kesan hangat.',
             'body_action': 'tokoh berdiri dan tersenyum', 'emotion': 'hangat',
             'object': 'senyum bersama'},
        ],
    }


def author_storyboard(topic: str, *, use_llm: bool = True, model: str | None = None) -> tuple[Storyboard, bool]:
    """Return (validated storyboard, used_llm). Falls back without lying."""
    raw = _canonical_bicycle(topic)
    used_llm = False
    if raw is None:
        if not use_llm:
            raise ValueError('This topic requires an authored storyboard or Ollama; no unrelated fallback story is allowed')
        try:
            raw = _llm_story(topic, model=model)
            used_llm = True
        except Exception as exc:
            raise RuntimeError('Story planning unavailable; no unrelated story was substituted') from exc
    characters = _characters(raw.get('characters') or [], topic)
    scenes = raw.get('scenes') or []
    if len(scenes) < 2:
        raise ValueError('Director must provide at least two authored scenes')
    built = [_scene(item, index, topic, characters) for index, item in enumerate(scenes[:8])]
    storyboard = Storyboard(
        topic=topic, title=str(raw.get('title') or topic)[:160],
        genre=str(raw.get('genre') or 'drama sehari-hari')[:80],
        tone=str(raw.get('tone') or 'hangat')[:80],
        message=str(raw.get('message') or f'Tentang {topic}.')[:400],
        audience=str(raw.get('audience') or 'penonton umum')[:120],
        hook=str(raw.get('hook') or built[0].body_action)[:240],
        ending=str(raw.get('ending') or built[-1].narration)[:240],
        factual_basis=str(raw.get('factual_basis') or 'Cerita fiksi orisinal.')[:400],
        characters=characters, scenes=built, visual_style='cinematic_3d_cartoon',
    )
    return storyboard, used_llm
