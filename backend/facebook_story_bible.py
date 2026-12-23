"""One versioned Story Bible shared by every stage of a Facebook Reel.

The film pipeline already owns the facts this module needs: the cast and their
immutable visual identity live in the production contract, locations live in
each scene (or in ``location_bible``), the theme and genre come from the
editorial brief, the arc comes from ``narrative`` and the measured scene text,
and props are already extracted by :mod:`facebook_continuity`.

This module does not re-implement any of that.  It reads those authorities,
normalizes them into one JSON-safe contract, validates it strictly, and
serializes it into a manifest section that a project can persist and restore.
It also refuses a bible whose cast or locations disagree with the shots that
are actually about to be rendered.
"""
from __future__ import annotations

import hashlib
import json
import re

import facebook_continuity as continuity
import facebook_screenplay as screenplay
import facebook_storytelling as storytelling

VERSION = 1
SECTION = 'story_bible'
ARC_KEYS = ('opening', 'conflict', 'climax', 'resolution')
GENDERS = ('female', 'male', 'neutral')
GENRES = tuple(dict.fromkeys((*storytelling.GENRES, 'drama', 'children', 'education', 'motivation')))
GENRE_BY_STYLE = {
    'moral_anak': 'family', 'horor_lucu': 'horror', 'cerita_orisinal': 'drama',
    'dulu_sekarang': 'drama', 'mitos_fakta': 'education', 'salah_benar': 'education',
    'masalah_solusi': 'education', 'tiga_langkah': 'education', 'pilihan_a_b': 'drama',
}
AUDIENCE_BY_GENRE = {
    'horror': 'Remaja dan dewasa muda', 'comedy': 'Keluarga dan remaja',
    'family': 'Keluarga', 'worklife': 'Dewasa muda', 'adventure': 'Anak dan keluarga',
    'mystery': 'Remaja dan dewasa', 'animal': 'Anak dan keluarga',
    'empathy': 'Remaja dan dewasa', 'friendship': 'Anak dan remaja',
    'drama': 'Keluarga dan dewasa muda', 'children': 'Anak-anak',
    'education': 'Pelajar dan keluarga', 'motivation': 'Dewasa muda',
}
TIME_LABELS = {'day': 'siang', 'dusk': 'sore', 'night': 'malam', 'dawn': 'pagi'}
FIELDS = frozenset(('version', 'theme', 'message', 'genre', 'audience', 'time', 'characters',
                    'locations', 'conflict', 'arc', 'direction', 'props'))
_CHARACTER_FIELDS = frozenset(('id', 'name', 'gender', 'voice', 'visual_identity'))
_LOCATION_FIELDS = frozenset(('id', 'description', 'time'))
_DIRECTION_FIELDS = frozenset(('art', 'location', 'tone'))
_CONTROL = re.compile(r'[\x00-\x1f<>]')
_URL = re.compile(r'(?:https?://|www\.|@\w+)', re.I)


def _text(value, label, minimum=2, maximum=500):
    if (not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum
            or _CONTROL.search(value) or _URL.search(value)):
        raise ValueError(f'{label} Story Bible belum lengkap atau memuat tautan/karakter terlarang.')
    return ' '.join(value.split())


def _optional(value, label, minimum=2, maximum=500):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _text(value, label, minimum, maximum)


def _place(value):
    return ' '.join(str(value).split()).casefold()


def _identity(bible):
    return hashlib.sha256(json.dumps(bible, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _characters(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 4:
        raise ValueError('Story Bible memerlukan satu sampai empat tokoh.')
    result, ids, names, voices = [], set(), set(), set()
    for index, actor in enumerate(value):
        if not isinstance(actor, dict) or set(actor) != _CHARACTER_FIELDS:
            raise ValueError('Identitas tokoh Story Bible tidak lengkap.')
        identifier = actor.get('id')
        if identifier != f'CHAR_{index+1:03}' or identifier in ids:
            raise ValueError('Identitas tokoh Story Bible tidak stabil dan berurutan.')
        ids.add(identifier)
        name = _text(actor.get('name'), 'Nama tokoh', 2, 80)
        if name.casefold() in names:
            raise ValueError('Nama tokoh Story Bible harus berbeda.')
        names.add(name.casefold())
        gender = actor.get('gender')
        if gender is not None:
            gender = str(gender).casefold()
            if gender not in GENDERS:
                raise ValueError('Gender tokoh Story Bible harus female, male atau neutral.')
        voice = actor.get('voice')
        if voice is not None:
            if voice not in screenplay.CAST_VOICES or voice in voices:
                raise ValueError('Suara tokoh Story Bible harus berbeda dan berasal dari daftar neural.')
            voices.add(voice)
            if gender in ('female', 'male') and screenplay.voice_gender(voice) != gender:
                raise ValueError('Suara tokoh Story Bible tidak cocok dengan gendernya.')
        result.append(dict(id=identifier, name=name, gender=gender, voice=voice,
                           visual_identity=_text(actor.get('visual_identity'), 'Identitas visual tokoh', 3, 800)))
    return result


def _locations(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 8:
        raise ValueError('Story Bible memerlukan satu sampai delapan lokasi.')
    result, ids, descriptions = [], set(), set()
    for index, place in enumerate(value):
        if not isinstance(place, dict) or set(place) != _LOCATION_FIELDS:
            raise ValueError('Lokasi Story Bible tidak lengkap.')
        identifier = place.get('id')
        if identifier != f'LOC_{index+1:03}' or identifier in ids:
            raise ValueError('Identitas lokasi Story Bible tidak stabil dan berurutan.')
        ids.add(identifier)
        description = _text(place.get('description'), 'Deskripsi lokasi', 5, 300)
        if _place(description) in descriptions:
            raise ValueError('Lokasi Story Bible harus berbeda satu sama lain.')
        descriptions.add(_place(description))
        result.append(dict(id=identifier, description=description,
                           time=_optional(place.get('time'), 'Waktu lokasi', 2, 40)))
    return result


def _props(value):
    if not isinstance(value, list) or len(value) > 24:
        raise ValueError('Daftar properti Story Bible tidak valid.')
    result, seen = [], set()
    for item in value:
        name = _text(item, 'Nama properti', 2, 80)
        if name.casefold() in seen or name.casefold() == 'none':
            continue
        seen.add(name.casefold())
        result.append(name)
    return result


def validate(bible):
    """Return a normalized copy, or raise on any incomplete/conflicting field."""
    if not isinstance(bible, dict) or bible.get('version') != VERSION:
        raise ValueError('Versi Story Bible tidak dikenal.')
    if set(bible) != FIELDS:
        raise ValueError('Field Story Bible tidak lengkap atau tidak dikenal.')
    genre = str(bible.get('genre') or '').strip().casefold()
    if genre not in GENRES:
        raise ValueError('Genre Story Bible tidak didukung.')
    arc = bible.get('arc')
    if not isinstance(arc, dict) or set(arc) != set(ARC_KEYS):
        raise ValueError('Alur Story Bible harus memuat pembukaan, konflik, klimaks dan penutup.')
    direction = bible.get('direction')
    if not isinstance(direction, dict) or set(direction) != _DIRECTION_FIELDS:
        raise ValueError('Arah penyutradaraan Story Bible tidak lengkap.')
    return dict(
        version=VERSION,
        theme=_text(bible.get('theme'), 'Tema', 3, 240),
        message=_text(bible.get('message'), 'Pesan', 3, 400),
        genre=genre,
        audience=_text(bible.get('audience'), 'Target penonton', 3, 80),
        time=_text(bible.get('time'), 'Waktu cerita', 2, 80),
        characters=_characters(bible.get('characters')),
        locations=_locations(bible.get('locations')),
        conflict=_text(bible.get('conflict'), 'Konflik', 3, 400),
        arc={key: _text(arc.get(key), f'Alur {key}', 3, 600) for key in ARC_KEYS},
        direction=dict(art=_text(direction.get('art'), 'Gaya seni', 3, 800),
                       location=_text(direction.get('location'), 'Gaya lokasi', 3, 800),
                       tone=_text(direction.get('tone'), 'Nada penyutradaraan', 3, 240)),
        props=_props(bible.get('props')),
    )


def manifest(bible):
    """Serialize a bible into the JSON-safe section stored in a project manifest."""
    current = validate(bible)
    return dict(section=SECTION, version=VERSION, digest=_identity(current), bible=current)


def restore(payload):
    """Restore and verify the bible section saved in a project manifest."""
    if payload is None:
        return None
    if (not isinstance(payload, dict) or payload.get('section') != SECTION
            or payload.get('version') != VERSION):
        raise ValueError('Bagian Story Bible pada manifest proyek tidak dikenal.')
    bible = validate(payload.get('bible'))
    if payload.get('digest') != _identity(bible):
        raise ValueError('Isi Story Bible tidak cocok dengan digest manifest.')
    return bible


# --- Reading the existing authorities ---------------------------------------

def _scene_lines(contract):
    scenes = contract.get('scenes')
    return [scene.get('narration') for scene in scenes or []
            if isinstance(scene, dict) and isinstance(scene.get('narration'), str)]


def _stage_lines(plan):
    return [stage.get('text') for stage in plan.get('stages') or []
            if isinstance(stage, dict) and isinstance(stage.get('text'), str)]


def _first(*values):
    for value in values:
        if isinstance(value, str) and value.strip():
            return value
    return ''


def _locations_from(plan, contract):
    rows = []
    for scene in contract.get('scenes') or []:
        if isinstance(scene, dict) and isinstance(scene.get('place'), str) and scene['place'].strip():
            rows.append((scene['place'], scene.get('time_of_day')))
    if isinstance(contract.get('location_bible'), str) and contract['location_bible'].strip():
        rows.append((contract['location_bible'], None))
    if not rows:
        raise ValueError('Lokasi cerita tidak tercatat pada rencana.')
    result, seen = [], set()
    for description, when in rows:
        key = _place(description)
        if key in seen or len(result) == 8:
            continue
        seen.add(key)
        result.append(dict(id=f'LOC_{len(result)+1:03}', description=description,
                           time=str(when).strip() if isinstance(when, str) and when.strip() else None))
    return result


def _time_from(plan, contract, locations):
    labels = []
    story = plan.get('story') if isinstance(plan.get('story'), dict) else {}
    visual = story.get('visual_scene') if isinstance(story.get('visual_scene'), dict) else {}
    if visual.get('time_of_day') in TIME_LABELS:
        labels.append(TIME_LABELS[visual['time_of_day']])
    for scene in contract.get('scenes') or []:
        if isinstance(scene, dict) and isinstance(scene.get('time_of_day'), str):
            labels.append(scene['time_of_day'])
    for place in locations:
        if place.get('time'):
            labels.append(place['time'])
        label = continuity.daypart(place['description'])
        if label:
            labels.append(label)
    if isinstance(contract.get('location_bible'), str):
        label = continuity.daypart(contract['location_bible'])
        if label:
            labels.append(label)
    unique = list(dict.fromkeys(label.strip() for label in labels if label and label.strip()))
    if not unique:
        raise ValueError('Waktu cerita tidak dapat dibaca dari rencana.')
    return ', '.join(unique)[:80]


def _props_from(contract):
    names = []
    for key in ('props', 'property_bible'):
        value = contract.get(key)
        if isinstance(value, list):
            names.extend(value)
        elif isinstance(value, str):
            names.extend(part for part in re.split(r'[,;]', value) if part.strip())
    for scene in contract.get('scenes') or []:
        if not isinstance(scene, dict):
            continue
        for shot in scene.get('shots') or []:
            if not isinstance(shot, dict):
                continue
            for key in ('objects', 'object_states'):
                value = shot.get(key)
                if isinstance(value, dict):
                    names.extend(value)
                elif isinstance(value, list):
                    names.extend(item.get('id') for item in value if isinstance(item, dict))
            performance = shot.get('performance')
            if isinstance(performance, dict):
                value = performance.get('objects')
                if isinstance(value, dict):
                    names.extend(value)
                elif isinstance(value, list):
                    names.extend(item.get('id') for item in value if isinstance(item, dict))
            # The continuity engine is the authority on which prop is carried,
            # by whom and in which hand; do not re-parse prose here.
            record = continuity.capture(shot, scene=scene, contract=contract)
            names.extend(record['props'])
    return [name for name in names if isinstance(name, str)]


def _genre_from(plan, editorial):
    value = editorial.get('genre')
    if isinstance(value, str) and value.strip():
        return value.strip().casefold()
    story = plan.get('story') if isinstance(plan.get('story'), dict) else {}
    return GENRE_BY_STYLE.get(story.get('style'), 'drama')


def from_plan(plan):
    """Build the bible from the plan's existing authorities, without copying logic."""
    if not isinstance(plan, dict):
        raise ValueError('Rencana bukan struktur data yang valid.')
    contract = plan.get('production')
    if not isinstance(contract, dict):
        raise ValueError('Story Bible memerlukan kontrak produksi yang sudah ditulis.')
    editorial = plan.get('editorial') if isinstance(plan.get('editorial'), dict) else {}
    narrative = contract.get('narrative') if isinstance(contract.get('narrative'), dict) else {}
    story = plan.get('story') if isinstance(plan.get('story'), dict) else {}
    visual = story.get('visual_scene') if isinstance(story.get('visual_scene'), dict) else {}
    scenes, stages = _scene_lines(contract), _stage_lines(plan)
    genre = _genre_from(plan, editorial)
    locations = _locations_from(plan, contract)
    payoff, echo = narrative.get('meaningful_payoff'), narrative.get('ending_echo')
    resolution = _first(payoff, scenes[-1] if scenes else '', stages[-1] if stages else '')
    if isinstance(payoff, str) and isinstance(echo, str) and payoff.strip() and echo.strip():
        combined = f'{payoff.strip()} {echo.strip()}'
        if len(combined) <= 600:
            resolution = combined
    theme = _first(editorial.get('premise'), plan.get('custom_topic'), plan.get('title'))
    mood = visual.get('mood')
    bible = dict(
        version=VERSION,
        theme=theme,
        message=_first(contract.get('meaning'), payoff, editorial.get('premise'), theme),
        genre=genre,
        audience=_first(editorial.get('audience'), AUDIENCE_BY_GENRE.get(genre, 'Penonton umum')),
        time=_time_from(plan, contract, locations),
        characters=[dict(id=actor.get('id'), name=actor.get('name'), gender=actor.get('gender'),
                         voice=actor.get('voice'), visual_identity=actor.get('appearance'))
                    for actor in contract.get('characters') or [] if isinstance(actor, dict)],
        locations=locations,
        conflict=_first(narrative.get('dramatic_question'), editorial.get('premise'),
                        scenes[1] if len(scenes) > 1 else '', theme),
        arc=dict(
            opening=_first(narrative.get('opening_clue'), scenes[0] if scenes else '',
                           stages[0] if stages else ''),
            conflict=_first(narrative.get('dramatic_question'),
                            scenes[1] if len(scenes) > 1 else '', scenes[0] if scenes else ''),
            climax=_first(narrative.get('reveal'), scenes[-2] if len(scenes) > 1 else '',
                          scenes[-1] if scenes else ''),
            resolution=_first(resolution, scenes[-1] if scenes else ''),
        ),
        direction=dict(
            art=_first(contract.get('art_bible'), 'Gaya ilustrasi 2D yang konsisten.'),
            location=_first(contract.get('location_bible'), locations[0]['description']),
            tone=(f'{genre} dengan suasana {mood}' if isinstance(mood, str) and mood.strip()
                  else f'{genre} yang konsisten dengan peristiwa cerita'),
        ),
        props=_props_from(contract),
    )
    return validate(bible)


def refresh(bible, plan):
    """Re-read a project's bible after an edit.

    Identity (cast, locations, genre, audience, time, direction and theme) must
    not drift.  Story-dependent fields may follow a legitimate script edit, and
    props may grow when the storyboard finally shows them.
    """
    current = validate(bible)
    updated = from_plan(plan)
    for key in ('characters', 'locations', 'genre', 'audience', 'time', 'direction', 'theme'):
        if updated[key] != current[key]:
            raise ValueError(f'Story Bible berubah pada {key}; produksi ditahan.')
    if not set(current['props']) <= set(updated['props']):
        raise ValueError('Properti Story Bible hilang setelah edit; produksi ditahan.')
    return updated


# --- Cross-checking the bible against the shots ------------------------------

def validate_against_shots(bible, contract):
    """Reject a bible whose cast, identity or locations the shots contradict."""
    current = validate(bible)
    if not isinstance(contract, dict):
        raise ValueError('Kontrak produksi untuk Story Bible tidak valid.')
    cast = contract.get('characters')
    expected = current['characters']
    if not isinstance(cast, list) or len(cast) != len(expected):
        raise ValueError('Daftar tokoh shot tidak cocok dengan Story Bible.')
    for actor, entry in zip(cast, expected):
        if not isinstance(actor, dict) or actor.get('id') != entry['id']:
            raise ValueError('Identitas tokoh shot tidak cocok dengan Story Bible.')
        if _text(actor.get('name'), 'Nama tokoh', 2, 80) != entry['name']:
            raise ValueError('Nama tokoh shot tidak cocok dengan Story Bible.')
        gender = actor.get('gender')
        gender = str(gender).casefold() if isinstance(gender, str) and gender.strip() else None
        if gender != entry['gender']:
            raise ValueError('Gender tokoh shot tidak cocok dengan Story Bible.')
        voice = actor.get('voice') if isinstance(actor.get('voice'), str) and actor['voice'].strip() else None
        if voice != entry['voice']:
            raise ValueError('Suara tokoh shot tidak cocok dengan Story Bible.')
        appearance = actor.get('appearance')
        appearance = ' '.join(appearance.split()) if isinstance(appearance, str) else ''
        if appearance != entry['visual_identity']:
            raise ValueError('Identitas visual tokoh shot tidak cocok dengan Story Bible.')
    ids = {entry['id'] for entry in expected}
    places = {_place(place['description']) for place in current['locations']}
    scenes = contract.get('scenes')
    if not isinstance(scenes, list) or not scenes:
        raise ValueError('Story Bible memerlukan babak yang akan diperiksa.')
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError('Babak pada kontrak produksi tidak valid.')
        if scene.get('place') is not None and _place(scene['place']) not in places:
            raise ValueError('Lokasi babak bertentangan dengan Story Bible.')
        participants = scene.get('participants')
        if participants is not None and (not isinstance(participants, list)
                                         or not set(participants) <= ids):
            raise ValueError('Tokoh yang hadir di babak bertentangan dengan Story Bible.')
        for turn in scene.get('dialogue_turns') or []:
            if not isinstance(turn, dict):
                continue
            for role in ('speaker', 'addressee'):
                actor = turn.get(role)
                if actor and actor != screenplay.NARRATOR and actor not in ids:
                    raise ValueError('Dialog menyebut tokoh di luar Story Bible.')
        for shot in scene.get('shots') or []:
            if not isinstance(shot, dict):
                raise ValueError('Shot pada kontrak produksi tidak valid.')
            visible = shot.get('characters')
            if not isinstance(visible, list) or not set(visible) <= ids:
                raise ValueError('Shot menyebut tokoh di luar Story Bible.')
            for entry in shot.get('blocking') or []:
                if isinstance(entry, dict) and entry.get('character') not in ids:
                    raise ValueError('Blocking shot menyebut tokoh di luar Story Bible.')
            if shot.get('scene_place') is not None and _place(shot['scene_place']) not in places:
                raise ValueError('Lokasi shot bertentangan dengan Story Bible.')
    return True


def validate_contract(contract):
    """Validate the optional persisted bible section attached to a contract."""
    if not isinstance(contract, dict):
        raise ValueError('Kontrak produksi tidak valid.')
    payload = contract.get('story_bible')
    if payload is None:
        return None
    bible = restore(payload)
    validate_against_shots(bible, contract)
    return bible
