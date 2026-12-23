"""Cross-shot continuity for illustrated Facebook films.

Every shot ends in a state: where each visible character stands, which way
they face, what they hold and in which hand, plus the locked location, time,
lighting and costume. The next shot has to begin from that state. This module
captures the state of one shot, applies it to the next shot, and refuses
contradictions that the storyboard cannot explain, such as a character
teleporting across a static camera view, a prop switching hands without a
visible transfer, or a costume/set changing in the middle of a scene.

Records are plain JSON so a film project can persist them in its manifest and
resume an interrupted render from the same continuity state.
"""
from __future__ import annotations

from copy import deepcopy
import re

VERSION = 1
POSITIONS = ('left', 'center_left', 'center', 'center_right', 'right')
HANDS = ('left', 'right', 'both')
_CONTEXT_FIELDS = ('location', 'time', 'lighting')

_ARTICLES = frozenset({'the', 'a', 'an', 'his', 'her', 'their', 'its', 'this', 'that', 'some'})
_HOLD = re.compile(
    r'\b(?:hold|holds|holding|held|carry|carries|carrying|carried|grip|grips|gripping|gripped|'
    r'clutch|clutches|clutching|clasp|clasps|clasping|lift|lifts|lifting|raise|raises|raising)\s+'
    r'(?:(?:the|a|an|his|her|their|its)\s+)?'
    r'(?P<object>[a-z][a-z0-9\'-]*(?:\s+[a-z][a-z0-9\'-]*){0,3}?)\s+'
    r'(?:in|with|using)\s+(?:(?:his|her|their|the)\s+)?(?P<hand>left|right|both)\s+hand', re.I)
_IN_HAND = re.compile(
    r'\b(?:(?:the|a|an|his|her|their)\s+)?'
    r'(?P<object>[a-z][a-z0-9\'-]*(?:\s+[a-z][a-z0-9\'-]*){0,3}?)\s+'
    r'in\s+(?:(?:his|her|their|the)\s+)?(?P<hand>left|right|both)\s+hand', re.I)
_TRANSFER = re.compile(
    r'\b(?:give|gives|gave|given|giving|pass|passes|passed|passing|offer|offers|offered|offering|'
    r'take|takes|took|taken|taking|pick(?:s|ed)?\s+up|put(?:s)?\s+down|drop(?:s|ped)?|'
    r'release[sd]?|receive[sd]?|receiving|swap(?:s|ped)?|transfer(?:s|red)?|snatch(?:es|ed)?|'
    r'place(?:s|d)?|placing|set|sets|setting|slide[sd]?|sliding|shift(?:s|ed)?|shifting|'
    r'move[sd]?|moving|switch(?:es|ed)?|switching|tuck(?:s|ed)?|tucking|stow(?:s|ed)?|stowing|'
    r'pocket(?:s|ed)?|retrieve[sd]?|'
    r'hand(?:s|ed|ing)?\s+(?:over|it|them|the))\b', re.I)
_HAND_SWITCH = re.compile(
    r'\b(?:switch|switches|switched|shift|shifts|shifted|moves?|moved|transfer|transfers|transferred)\b'
    r'[^.]{0,40}\bhands?\b', re.I)
_MOVE = re.compile(
    r'\b(?:walk|walks|walked|walking|step|steps|stepped|stepping|run|runs|ran|running|'
    r'turn|turns|turned|turning|move|moves|moved|moving|approach|approaches|approached|'
    r'shift|shifts|shifted|cross|crosses|crossed|crossing|kneel|kneels|knelt|'
    r'sit|sits|sat|stand|stands|stood|jump|jumps|jumped)\b', re.I)
_FACING = re.compile(
    r'\b(?:facing|faces|faced|turns?\s+to(?:ward)?|turned\s+to(?:ward)?|'
    r'looks?\s+(?:to(?:ward)?|at)|looked\s+(?:to(?:ward)?|at)|gazes?\s+(?:to(?:ward)?|at))\s+'
    r'(?P<target>left|right|forward|ahead|away|the\s+[a-z][a-z ]{1,30}|[A-Za-z][a-z]{2,20})', re.I)
_DAYPARTS = (('night', 'night'), ('malam', 'night'), ('midnight', 'night'),
             ('evening', 'evening'), ('sore', 'evening'), ('sunset', 'evening'),
             ('morning', 'morning'), ('pagi', 'morning'),
             ('dawn', 'dawn'), ('subuh', 'dawn'),
             ('afternoon', 'afternoon'), ('siang', 'day'),
             ('daylight', 'day'), ('day', 'day'))


def _text(value, limit=240):
    if not isinstance(value, str):
        return None
    value = ' '.join(re.sub(r'[\x00-\x1f<>]', ' ', value).split())
    return value[:limit] or None


def _key(value):
    return ' '.join(value.split()).casefold() if isinstance(value, str) else None


def _object_name(value):
    words = [word for word in re.findall(r"[a-z0-9][a-z0-9'-]*", value.casefold())
             if word not in _ARTICLES]
    return ' '.join(words[:4]) or None


def _daypart(value):
    text = _key(value)
    if not text:
        return None
    for token, label in _DAYPARTS:
        if re.search(r'\b' + re.escape(token) + r'\b', text):
            return label
    return None


def daypart(value):
    """Public time-of-day label for a location or scene description."""
    return _daypart(value)


def _shot_text(shot):
    performance = shot.get('performance') if isinstance(shot.get('performance'), dict) else {}
    parts = [shot.get('visible_moment'), performance.get('action'),
             performance.get('object_interaction'), performance.get('initial_pose'),
             performance.get('final_pose')]
    parts.extend(entry.get('action') for entry in shot.get('blocking') or [] if isinstance(entry, dict))
    return ' '.join(part for part in parts if isinstance(part, str))


def _visible(shot):
    seen = []
    for character in shot.get('characters') or []:
        if isinstance(character, str) and character not in seen:
            seen.append(character)
    for entry in shot.get('blocking') or []:
        if isinstance(entry, dict) and isinstance(entry.get('character'), str) \
                and entry['character'] not in seen:
            seen.append(entry['character'])
    return seen


def _bible(contract):
    cast = contract.get('characters') if isinstance(contract, dict) else None
    return {actor['id']: _text(actor.get('appearance'), 800)
            for actor in cast or [] if isinstance(actor, dict) and isinstance(actor.get('id'), str)}


def _holder(shot, visible, name, text):
    if len(visible) == 1:
        return visible[0]
    for entry in shot.get('blocking') or []:
        if not isinstance(entry, dict) or entry.get('character') not in visible:
            continue
        action = _key(entry.get('action')) or ''
        if name and name.split()[0] in action:
            return entry['character']
    for character in visible:
        if character.casefold() in (_key(text) or ''):
            return character
    return None


def _merge(props, name, holder, hand):
    if not name:
        return
    entry = props.get(name)
    if entry is None:
        props[name] = dict(holder=holder, hand=hand)
        return
    if hand and entry['hand'] and hand != entry['hand']:
        entry['hand'] = 'both'
    elif hand and not entry['hand']:
        entry['hand'] = hand
    if holder and entry['holder'] and holder != entry['holder']:
        entry['holder'] = None
    elif holder and not entry['holder']:
        entry['holder'] = holder


def _props(shot, visible, scene):
    text = _shot_text(shot)
    props = {}
    for pattern in (_HOLD, _IN_HAND):
        for match in pattern.finditer(text):
            name = _object_name(match.group('object'))
            _merge(props, name, _holder(shot, visible, name, text), match.group('hand').lower())
    obj = scene.get('object') if isinstance(scene, dict) else None
    if isinstance(obj, dict) and obj.get('kind') not in (None, 'none'):
        owner = obj.get('owner') if obj.get('owner') in visible else None
        _merge(props, _object_name(str(obj['kind'])), owner, None)
    return props


def _facing_text(value):
    if not isinstance(value, str):
        return None
    match = _FACING.search(value)
    if not match:
        return None
    target = ' '.join(match.group('target').casefold().split())
    target = re.sub(r'^(?:the|a|an)\s+', '', target)
    if target in ('left', 'right', 'forward', 'away'):
        return target
    if target == 'ahead':
        return 'forward'
    return 'toward:' + target[:40]


def _facing(shot, performance):
    for value in (performance.get('final_pose'), performance.get('action'),
                  performance.get('initial_pose'), shot.get('visible_moment')):
        found = _facing_text(value)
        if found:
            return found
    return None


def _moving(shot):
    text = _shot_text(shot)
    return bool(_MOVE.search(text) or _TRANSFER.search(text) or _HAND_SWITCH.search(text))


def _transfer(shot):
    text = _shot_text(shot)
    return bool(_TRANSFER.search(text) or _HAND_SWITCH.search(text))


def _releasing(shot):
    return bool(_TRANSFER.search(_shot_text(shot)))


def _camera(shot):
    return dict(framing=_text(shot.get('framing'), 40), angle=_text(shot.get('angle'), 40),
                move=_text(shot.get('camera'), 40))


def _validated(record):
    if not isinstance(record, dict) or record.get('version') != VERSION:
        raise ValueError('Catatan kesinambungan shot tidak dikenal.')
    camera = record.get('camera')
    if not isinstance(camera, dict):
        raise ValueError('Kamera pada catatan kesinambungan tidak valid.')
    characters = record.get('characters')
    if not isinstance(characters, dict):
        raise ValueError('Daftar tokoh pada catatan kesinambungan tidak valid.')
    captured = {}
    for character, entry in characters.items():
        if not isinstance(character, str) or not isinstance(entry, dict):
            raise ValueError('Identitas tokoh pada catatan kesinambungan tidak valid.')
        position = entry.get('position')
        if position is not None and position not in POSITIONS:
            raise ValueError('Posisi tokoh pada catatan kesinambungan tidak dikenal.')
        captured[character] = dict(
            position=position,
            facing=_text(entry.get('facing'), 60),
            expression=_text(entry.get('expression'), 180),
            final_pose=_text(entry.get('final_pose'), 240),
            appearance=_text(entry.get('appearance'), 800))
    props = record.get('props')
    if not isinstance(props, dict):
        raise ValueError('Daftar properti pada catatan kesinambungan tidak valid.')
    carried = {}
    for name, entry in props.items():
        if not isinstance(name, str) or not name or not isinstance(entry, dict):
            raise ValueError('Properti pada catatan kesinambungan tidak valid.')
        hand = entry.get('hand')
        if hand is not None and hand not in HANDS:
            raise ValueError('Tangan pemegang properti tidak dikenal.')
        carried[name] = dict(holder=_text(entry.get('holder'), 40), hand=hand)
    return dict(
        version=VERSION,
        shot_id=_text(record.get('shot_id'), 80),
        scene_id=_text(record.get('scene_id'), 80),
        location=_text(record.get('location'), 300),
        time=_text(record.get('time'), 40),
        lighting=_text(record.get('lighting'), 400),
        moving=bool(record.get('moving')),
        camera=dict(framing=_text(camera.get('framing'), 40), angle=_text(camera.get('angle'), 40),
                    move=_text(camera.get('move'), 40)),
        state=_text(record.get('state'), 800),
        carried_from=_text(record.get('carried_from'), 80),
        characters=captured,
        props=carried)


def capture(shot, *, scene=None, contract=None):
    """Read the end state of one shot into a validated continuity record."""
    if not isinstance(shot, dict):
        raise ValueError('Shot yang akan dicatat bukan struktur data yang valid.')
    scene = scene if isinstance(scene, dict) else {}
    contract = contract if isinstance(contract, dict) else {}
    visible = _visible(shot)
    bible = _bible(contract)
    performance = shot.get('performance') if isinstance(shot.get('performance'), dict) else {}
    positions = {}
    for entry in shot.get('blocking') or []:
        if not isinstance(entry, dict):
            raise ValueError('Blocking shot tidak valid.')
        character, position = entry.get('character'), entry.get('position')
        if character not in visible or (position is not None and position not in POSITIONS):
            raise ValueError('Blocking shot menyebut tokoh atau posisi yang tidak dikenal.')
        positions[character] = position
    characters = {character: dict(
        position=positions.get(character), facing=_facing(shot, performance),
        expression=_text(performance.get('emotion'), 180),
        final_pose=_text(performance.get('final_pose'), 240),
        appearance=bible.get(character)) for character in visible}
    location = (_text(scene.get('place'), 300) or _text(shot.get('scene_place'), 300)
                or _text(contract.get('location_bible'), 300))
    return _validated(dict(
        version=VERSION, shot_id=shot.get('shot_id'), scene_id=scene.get('scene_id') or shot.get('scene_id'),
        location=location, time=_text(scene.get('time_of_day'), 40) or _daypart(location),
        lighting=_text(performance.get('lighting'), 400), moving=_moving(shot),
        camera=_camera(shot), state=_text(scene.get('end_state'), 800),
        characters=characters, props=_props(shot, visible, scene)))


def apply(record, shot, *, scene=None, contract=None):
    """Carry a shot's end state into the next shot and refuse contradictions.

    Returns the next shot's record. Context the next shot leaves implicit
    (location, time, lighting, a prop still in the same hand) is carried
    forward so the saved manifest can resume from it.
    """
    previous = _validated(record)
    current = capture(shot, scene=scene, contract=contract)
    same_scene = bool(previous['scene_id']) and previous['scene_id'] == current['scene_id']
    if same_scene:
        for field in _CONTEXT_FIELDS:
            if previous[field] and current[field] and _key(previous[field]) != _key(current[field]):
                raise ValueError(f'Kesinambungan shot terputus: {field} berubah di dalam babak yang sama.')
    for character, entry in current['characters'].items():
        old = previous['characters'].get(character)
        if not old:
            continue
        if old['appearance'] and entry['appearance'] and _key(old['appearance']) != _key(entry['appearance']):
            raise ValueError(f'Kostum {character} berubah antar-shot tanpa penjelasan.')
        if same_scene and {old['facing'], entry['facing']} == {'left', 'right'} \
                and not (previous['moving'] or current['moving']):
            raise ValueError(f'Arah pandang {character} berbalik antar-shot tanpa gerakan yang terlihat.')
        if same_scene and old['position'] and entry['position'] and old['position'] != entry['position']:
            static_view = (previous['camera'].get('move') == 'hold' and current['camera'].get('move') == 'hold'
                           and previous['camera'].get('framing') == current['camera'].get('framing')
                           and previous['camera'].get('angle') == current['camera'].get('angle'))
            if static_view and not (previous['moving'] or current['moving']):
                raise ValueError(f'{character} berpindah posisi antar-shot pada kamera diam tanpa gerakan.')
    transfer = _transfer(shot)
    for name, prop in current['props'].items():
        old = previous['props'].get(name)
        if not old:
            continue
        if old['holder'] and prop['holder'] and old['holder'] != prop['holder'] and not transfer:
            raise ValueError(f'Objek {name!r} berpindah pemilik antar-shot tanpa aksi penjelas.')
        if old['hand'] and prop['hand'] and 'both' not in (old['hand'], prop['hand']) \
                and old['hand'] != prop['hand'] and not transfer:
            raise ValueError(f'Objek {name!r} berpindah tangan antar-shot tanpa aksi penjelas.')
    if same_scene:
        for field in _CONTEXT_FIELDS:
            if not current[field] and previous[field]:
                current[field] = previous[field]
        for name, prop in previous['props'].items():
            if name in current['props']:
                continue
            if name in (_key(_shot_text(shot)) or '') and _releasing(shot):
                continue
            current['props'][name] = deepcopy(prop)
    current['carried_from'] = previous['shot_id']
    return _validated(current)


def sequence(shots, scenes=None, contract=None, previous=None):
    """Walk an ordered shot list, applying each end state to the next shot."""
    shots = list(shots)
    scenes = [None] * len(shots) if scenes is None else list(scenes)
    if len(scenes) != len(shots):
        raise ValueError('Daftar shot dan babak tidak sejajar untuk pemeriksaan kesinambungan.')
    records = []
    last = _validated(previous) if previous is not None else None
    for shot, scene in zip(shots, scenes):
        last = capture(shot, scene=scene, contract=contract) if last is None \
            else apply(last, shot, scene=scene, contract=contract)
        records.append(last)
    return records


def validate_contract(contract, plan=None):
    """Run continuity over every shot of a production contract, in order."""
    if not isinstance(contract, dict):
        return []
    shots, owners = [], []
    for scene in contract.get('scenes') or []:
        if not isinstance(scene, dict):
            continue
        for shot in scene.get('shots') or []:
            if isinstance(shot, dict):
                shots.append(shot)
                owners.append(scene)
    return sequence(shots, owners, contract)


def manifest(records):
    """Serialize records into a JSON-safe project manifest section."""
    return dict(version=VERSION, records=[_validated(record) for record in records])


def restore(payload):
    """Restore and validate records saved in a project manifest."""
    if not isinstance(payload, dict) or payload.get('version') != VERSION \
            or not isinstance(payload.get('records'), list):
        raise ValueError('Bagian kesinambungan pada manifest proyek tidak dikenal.')
    return [_validated(record) for record in payload['records']]
