"""Object interaction engine for illustrated Facebook films.

A prop is not just a picture that moves: it has an identity, a place in the
world, a boundary, an owner and a hand that actually holds it. This module owns
that state. It attaches an object to a character's hand, releases it onto a
support, transfers it between hands or characters only when a visible action
explains the move, and resolves its position every frame from the end effector
(the hand position produced by the animation rig's IK).

The rules enforced here are the ones a viewer would notice:
- an object never changes hands or owner without a transfer that is on screen,
- an object never jumps across the stage without such a transfer,
- a released object rests on a support instead of floating,
- a held object follows its hand and keeps its grip point on that hand,
- an object never disappears while it is still held,
- a prop's box never sinks into a character's body except at the grip.

All records are plain JSON so a film manifest can persist and resume them.
"""
from __future__ import annotations

from copy import deepcopy
import math
import re

VERSION = 1
HANDS = ('left', 'right', 'both')
STATES = ('idle', 'held', 'opening', 'transferring', 'released')
DEFAULT_REACH = 260.0
DEFAULT_STEP = 200.0


def _text(value, limit=160):
    if not isinstance(value, str):
        return None
    value = ' '.join(value.split())
    return value[:limit] or None


def _finite(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{label} objek bukan angka yang valid.')
    return float(value)


def _point(value, label='Posisi'):
    if isinstance(value, dict):
        value = (value.get('x'), value.get('y'))
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f'{label} objek harus berupa pasangan x,y.')
    return [_finite(value[0], label), _finite(value[1], label)]


def _vector(value):
    return math.hypot(value[0], value[1])


def _rotated(offset, rotation, scale=1.0):
    cosine, sine = math.cos(rotation), math.sin(rotation)
    x, y = offset[0] * scale, offset[1] * scale
    return [cosine * x - sine * y, sine * x + cosine * y]


def _validated(state):
    """Normalize one object record and reject impossible combinations."""
    if not isinstance(state, dict):
        raise ValueError('Keadaan objek bukan struktur data yang valid.')
    version = state.get('version', VERSION)
    if version != VERSION:
        raise ValueError('Versi keadaan objek tidak dikenal.')
    identifier = state.get('id')
    if not isinstance(identifier, str) or not identifier.strip() or len(identifier.strip()) > 120:
        raise ValueError('Objek harus memiliki identitas yang stabil.')
    kind = _text(state.get('kind'), 40) or 'object'
    position = _point(state.get('position', [0, 0]))
    rotation = _finite(state.get('rotation', 0.0), 'Rotasi')
    scale = _finite(state.get('scale', 1.0), 'Skala')
    if scale <= 0:
        raise ValueError('Skala objek harus positif.')
    boundary = _point(state.get('boundary', [12, 12]), 'Batas')
    if boundary[0] <= 0 or boundary[1] <= 0:
        raise ValueError('Batas tabrakan objek harus positif.')
    attachment = _text(state.get('attachment'), 40) or 'grip'
    grip = _point(state.get('grip', [0, 0]), 'Titik pegang')
    owner = state.get('owner')
    if owner is not None and (not isinstance(owner, str) or not owner.strip()):
        raise ValueError('Pemilik objek tidak valid.')
    hand = state.get('hand')
    if hand is not None and hand not in HANDS:
        raise ValueError('Tangan pemegang objek tidak dikenal.')
    status = state.get('state', 'idle')
    if status not in STATES:
        raise ValueError('Status interaksi objek tidak dikenal.')
    support = state.get('support')
    support = None if support is None else _finite(support, 'Penyangga')
    transfer = state.get('transfer')
    if transfer is not None:
        if not isinstance(transfer, dict):
            raise ValueError('Catatan transfer objek tidak valid.')
        transfer = dict(
            from_owner=_text(transfer.get('from_owner'), 40),
            from_hand=transfer.get('from_hand') if transfer.get('from_hand') in HANDS else None,
            to_owner=_text(transfer.get('to_owner'), 40),
            to_hand=transfer.get('to_hand') if transfer.get('to_hand') in HANDS else None,
            action=_text(transfer.get('action'), 160),
            progress=max(0.0, min(1.0, _finite(transfer.get('progress', 0.0), 'Progres transfer'))),
            from_point=_point(transfer.get('from_point', grip), 'Titik transfer awal'),
            to_point=_point(transfer.get('to_point', grip), 'Titik transfer akhir'))
        if not transfer['action']:
            raise ValueError('Transfer objek harus memiliki aksi yang terlihat.')
    if status in ('held', 'opening', 'transferring'):
        if not owner or not hand:
            raise ValueError('Objek yang dipegang harus memiliki pemilik dan tangan.')
    elif owner or hand:
        raise ValueError('Objek yang tidak dipegang tidak boleh menyimpan pemilik atau tangan.')
    if status == 'transferring' and (transfer is None or not transfer['to_owner']):
        raise ValueError('Status transfer objek memerlukan tujuan yang jelas.')
    if status == 'released' and support is None:
        raise ValueError('Objek yang dilepas harus punya penyangga agar tidak melayang.')
    return dict(version=VERSION, id=identifier.strip(), kind=kind, position=position,
                rotation=rotation, scale=scale, attachment=attachment, grip=grip,
                boundary=boundary, owner=owner, hand=hand, state=status,
                support=support, transfer=transfer,
                last_action=_text(state.get('last_action'), 160))


def create(identifier, *, kind='object', position=(0, 0), rotation=0.0, scale=1.0,
           attachment='grip', grip=(0, 0), boundary=(12, 12), owner=None, hand=None,
           state=None, support=None):
    """Build a validated object record.

    With an owner the object starts held in that hand; without one it starts
    idle on the stage (or released on a support when ``state='released'``).
    """
    if owner is not None and hand is None:
        raise ValueError('Objek yang dimiliki harus menyebut tangan pemegangnya.')
    if state is None:
        state = 'held' if owner else 'idle'
    return _validated(dict(
        version=VERSION, id=identifier, kind=kind, position=position, rotation=rotation,
        scale=scale, attachment=attachment, grip=grip, boundary=boundary,
        owner=owner, hand=hand, state=state, support=support))


def grip_point(state):
    """World position of the grip, i.e. where the hand touches the object."""
    state = _validated(state)
    offset = _rotated(state['grip'], state['rotation'], state['scale'])
    return [state['position'][0] + offset[0], state['position'][1] + offset[1]]


def _hand_point(end_effectors, owner, hand):
    """Read one hand position from several practical end-effector shapes."""
    if callable(end_effectors):
        value = end_effectors(owner, hand)
        return _point(value, 'End effector')
    if not isinstance(end_effectors, dict):
        raise ValueError('End effector tangan belum tersedia.')
    source = end_effectors.get(owner)
    if isinstance(source, dict):
        if hand in source:
            return _point(source[hand], 'End effector')
        if hand == 'both':
            sides = [source.get(side) for side in ('left', 'right')]
            sides = [side for side in sides if side is not None]
            if sides:
                points = [_point(side, 'End effector') for side in sides]
                return [sum(point[0] for point in points) / len(points),
                        sum(point[1] for point in points) / len(points)]
    if (owner, hand) in end_effectors:
        return _point(end_effectors[(owner, hand)], 'End effector')
    if f'{owner}:{hand}' in end_effectors:
        return _point(end_effectors[f'{owner}:{hand}'], 'End effector')
    if hand in end_effectors and not isinstance(end_effectors[hand], dict):
        return _point(end_effectors[hand], 'End effector')
    raise ValueError('Tangan pemegang objek tidak ditemukan pada end effector.')


def resolve(state, end_effectors=None, *, bodies=None):
    """Place the object so its grip stays on the hand for this frame."""
    state = _validated(state)
    if state['state'] == 'transferring' and state['transfer']:
        transfer = state['transfer']
        try:
            start = _hand_point(end_effectors, transfer['from_owner'], transfer['from_hand'])
        except ValueError:
            start = transfer['from_point']
        try:
            target = _hand_point(end_effectors, transfer['to_owner'], transfer['to_hand'])
        except ValueError:
            target = transfer['to_point']
        progress = transfer['progress']
        grip = [start[0] + (target[0] - start[0]) * progress,
                start[1] + (target[1] - start[1]) * progress]
    elif state['owner']:
        grip = _hand_point(end_effectors, state['owner'], state['hand'])
    else:
        return state
    offset = _rotated(state['grip'], state['rotation'], state['scale'])
    result = dict(state, position=[grip[0] - offset[0], grip[1] - offset[1]])
    result = _validated(result)
    if bodies:
        validate_collision(result, bodies)
    return result


def attach(state, character, hand, *, end_effector=None, grip=None, attachment=None,
           opening=False, bodies=None):
    """Put an object into a hand, refusing a silent hand over."""
    state = _validated(state)
    if not isinstance(character, str) or not character.strip():
        raise ValueError('Karakter pemegang objek tidak dikenal.')
    if hand not in HANDS:
        raise ValueError('Tangan pemegang objek tidak dikenal.')
    if state['owner'] and (state['owner'] != character or state['hand'] != hand):
        raise ValueError('Objek berpindah tangan tanpa transfer yang terlihat.')
    result = dict(state, owner=character, hand=hand,
                  state='opening' if opening else 'held', transfer=None, support=None)
    if grip is not None:
        result['grip'] = _point(grip, 'Titik pegang')
    if attachment is not None:
        result['attachment'] = _text(attachment, 40) or result['attachment']
    result = _validated(result)
    if end_effector is not None:
        result = resolve(result, {character: {hand: end_effector}})
    if bodies:
        validate_collision(result, bodies)
    return result


def release(state, *, support_y=None, end_effector=None):
    """Let go and rest the object on a support instead of leaving it floating."""
    state = _validated(state)
    if not state['owner']:
        raise ValueError('Objek tidak sedang dipegang, jadi tidak bisa dilepas.')
    support = support_y if support_y is not None else state.get('support')
    if support is None:
        raise ValueError('Objek dilepas tanpa penyangga; tentukan permukaan agar tidak melayang.')
    support = _finite(support, 'Penyangga')
    position = list(state['position'])
    if end_effector is not None:
        point = _point(end_effector, 'End effector')
        offset = _rotated(state['grip'], state['rotation'], state['scale'])
        position = [point[0] - offset[0], point[1] - offset[1]]
    _, half_height = _world_extents(state)
    position[1] += support - (position[1] + half_height)
    return _validated(dict(state, owner=None, hand=None, state='released',
                           support=support, transfer=None, position=position))


def transfer(state, character, hand, *, visible_action, from_end_effector=None,
             to_end_effector=None, progress=1.0, max_travel=DEFAULT_REACH):
    """Move an object to another hand/owner, requiring an on-screen action."""
    state = _validated(state)
    if not state['owner']:
        raise ValueError('Objek harus dipegang sebelum ditransfer.')
    action = _text(visible_action, 160)
    if not action:
        raise ValueError('Transfer objek memerlukan aksi yang terlihat.')
    if not isinstance(character, str) or not character.strip():
        raise ValueError('Penerima objek tidak dikenal.')
    if hand not in HANDS:
        raise ValueError('Tangan penerima objek tidak dikenal.')
    if character == state['owner'] and hand == state['hand']:
        raise ValueError('Transfer harus menuju tangan atau pemilik lain.')
    start = _point(from_end_effector, 'End effector asal') if from_end_effector is not None else grip_point(state)
    if to_end_effector is None:
        raise ValueError('Transfer memerlukan posisi tangan penerima.')
    target = _point(to_end_effector, 'End effector tujuan')
    travel = math.hypot(target[0] - start[0], target[1] - start[1])
    if travel > _finite(max_travel, 'Jangkauan'):
        raise ValueError('Objek berpindah terlalu jauh dari tangan ke tangan; kemungkinan teleportasi.')
    offset = _rotated(state['grip'], state['rotation'], state['scale'])
    target_position = [target[0] - offset[0], target[1] - offset[1]]
    fraction = _finite(progress, 'Progres transfer')
    fraction = max(0.0, min(1.0, fraction))
    if fraction >= 1.0:
        return _validated(dict(state, owner=character, hand=hand, state='held',
                               position=target_position, support=None, transfer=None,
                               last_action=action))
    position = [state['position'][0] + (target_position[0] - state['position'][0]) * fraction,
                state['position'][1] + (target_position[1] - state['position'][1]) * fraction]
    return _validated(dict(state, state='transferring', position=position,
                           transfer=dict(from_owner=state['owner'], from_hand=state['hand'],
                                         to_owner=character, to_hand=hand, action=action,
                                         progress=fraction, from_point=start, to_point=target),
                           last_action=action))


def _world_extents(state):
    half_width, half_height = state['boundary'][0] * state['scale'], state['boundary'][1] * state['scale']
    cosine, sine = abs(math.cos(state['rotation'])), abs(math.sin(state['rotation']))
    return half_width * cosine + half_height * sine, half_width * sine + half_height * cosine


def boundary_box(state):
    """Axis-aligned world box around the rotated object boundary."""
    state = _validated(state)
    half_width, half_height = _world_extents(state)
    x, y = state['position']
    return [x - half_width, y - half_height, x + half_width, y + half_height]


def _overlap(first, second):
    width = min(first[2], second[2]) - max(first[0], second[0])
    height = min(first[3], second[3]) - max(first[1], second[1])
    return width, height


def penetrates(state, body_box, *, margin=2.0):
    """True when the prop box sinks into a body away from the gripping hand."""
    state = _validated(state)
    if not isinstance(body_box, (list, tuple)) or len(body_box) != 4:
        raise ValueError('Kotak badan karakter tidak valid.')
    body = _point([body_box[0], body_box[1]], 'Kotak badan') + _point([body_box[2], body_box[3]], 'Kotak badan')
    width, height = _overlap(boundary_box(state), body)
    if width <= margin or height <= margin:
        return False
    # A hand may touch the outline, but a grip buried inside the body means the
    # object is drawn through the character rather than held in front of it.
    grip = grip_point(state)
    return (body[0] + margin < grip[0] < body[2] - margin
            and body[1] + margin < grip[1] < body[3] - margin)


def validate_collision(state, bodies, *, margin=2.0):
    """Reject a prop that passes through a character instead of being held."""
    state = _validated(state)
    if not isinstance(bodies, dict):
        raise ValueError('Daftar badan karakter tidak valid.')
    for character, box in bodies.items():
        if isinstance(box, dict):
            box = box.get('box')
        if penetrates(state, box, margin=margin):
            raise ValueError(f'Objek menembus badan {character} di luar titik pegang.')
    return state


def validate_transition(previous, current, *, visible_action=False, max_step=None, bodies=None):
    """Compare two frames/shots of the same object and refuse magic moves."""
    previous = _validated(previous)
    current = _validated(current)
    if previous['id'] != current['id']:
        raise ValueError('Identitas objek berubah di tengah cerita.')
    moved = math.hypot(current['position'][0] - previous['position'][0],
                       current['position'][1] - previous['position'][1])
    if previous['owner'] and not current['owner'] and current['state'] != 'released':
        raise ValueError('Objek menghilang tanpa state released.')
    if (previous['owner'] and current['owner']
            and (previous['owner'] != current['owner'] or previous['hand'] != current['hand'])
            and not visible_action):
        raise ValueError('Objek berpindah tangan atau pemilik tanpa aksi yang terlihat.')
    if not previous['owner'] and current['owner'] and not visible_action and moved > 0:
        raise ValueError('Objek terangkat tanpa aksi yang terlihat.')
    if max_step is not None and not visible_action and current['state'] != 'transferring' and moved > max_step:
        raise ValueError('Objek berpindah tanpa transfer yang terlihat; kemungkinan teleportasi.')
    if bodies and current['owner']:
        validate_collision(current, bodies)
    return current


_TRANSFER = ('give', 'gives', 'gave', 'hand', 'hands', 'handed', 'pass', 'passes', 'passed',
             'take', 'takes', 'took', 'taken', 'pick up', 'picks up', 'picked up',
             'put down', 'puts down', 'place', 'places', 'drop', 'drops', 'dropped',
             'release', 'releases', 'receive', 'receives', 'swap', 'swaps', 'transfer',
             'transfers', 'switch', 'switches', 'open', 'opens', 'opened', 'close', 'closes')
_TRANSFER_WORDS = re.compile(r'\b(?:' + '|'.join(re.escape(word) for word in _TRANSFER) + r')\b', re.I)


def _visible_action(shot):
    performance = shot.get('performance') if isinstance(shot.get('performance'), dict) else {}
    parts = [shot.get('visible_moment'), performance.get('action'),
             performance.get('object_interaction'), shot.get('object_action')]
    parts.extend(entry.get('action') for entry in shot.get('blocking') or [] if isinstance(entry, dict))
    text = ' '.join(part for part in parts if isinstance(part, str))
    return bool(_TRANSFER_WORDS.search(text))


def _explicit_states(shot):
    rows = []
    for key in ('objects', 'object_states'):
        if isinstance(shot.get(key), list):
            rows.extend(shot[key])
    performance = shot.get('performance')
    if isinstance(performance, dict):
        for key in ('objects', 'object_states'):
            if isinstance(performance.get(key), list):
                rows.extend(performance[key])
    return rows


def validate_contract(contract, plan=None):
    """Walk a production contract and validate every explicit object state.

    States are authored per shot as ``shot['objects']`` (or
    ``shot['performance']['objects']``). Shots without explicit object records
    are carried forward unchanged, so plans that never authored object geometry
    keep exactly their previous behaviour.
    """
    if not isinstance(contract, dict):
        return []
    step = plan.get('object_step') if isinstance(plan, dict) else None
    step = DEFAULT_STEP if step is None else _finite(step, 'Langkah objek')
    current, records = {}, []
    for scene in contract.get('scenes') or []:
        if not isinstance(scene, dict):
            continue
        for shot in scene.get('shots') or []:
            if not isinstance(shot, dict):
                continue
            action = _visible_action(shot)
            bodies = shot.get('bodies') if isinstance(shot.get('bodies'), dict) else None
            for row in _explicit_states(shot):
                state = _validated(row)
                previous = current.get(state['id'])
                if previous is not None:
                    validate_transition(previous, state, visible_action=action,
                                        max_step=step, bodies=bodies)
                current[state['id']] = state
            records.append(dict(shot_id=shot.get('shot_id') or shot.get('scene_id'),
                                visible_action=action,
                                objects={key: deepcopy(value) for key, value in current.items()}))
    return records


def manifest(records):
    """Serialize object records into a JSON-safe manifest section."""
    return dict(version=VERSION, records=[_validated(record) for record in records])


def restore(payload):
    """Restore records persisted in a project manifest."""
    if not isinstance(payload, dict) or payload.get('version') != VERSION \
            or not isinstance(payload.get('records'), list):
        raise ValueError('Bagian interaksi objek pada manifest tidak dikenal.')
    return [_validated(record) for record in payload['records']]
