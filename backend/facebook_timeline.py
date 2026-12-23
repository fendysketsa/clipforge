"""Editable multi-track timeline for illustrated Facebook films.

A film is not one flat list of frames: background, characters, faces, mouths,
props, camera, lighting, dialogue, music and captions move independently. This
module owns that structure. Every track is an ordered list of half-open events
``[start, end)`` with an action, an easing and a JSON payload. Editing one event
(adding, trimming, moving, removing) never changes another track.

The timeline is pure data:

* :func:`resolve` returns the combined per-track state at one instant and is
  deterministic (no clocks, randomness or global state),
* :func:`validate` rejects overlapping or misordered events, unknown tracks and
  dangling actor/object/track references, and reports cross-track conflicts,
* :func:`manifest` / :func:`restore` persist it in a project manifest with a
  content digest so a resumed render cannot silently use an edited timeline.

Records are plain JSON, so the production pipeline (``film_motion``,
``facebook_film`` and ``scripted_story_2d``) can embed them in its manifests and
a human or an editor can still change them.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

VERSION = 1
SECTION = 'timeline'
DEFAULT_FPS = 60
CHARACTER_PREFIX = 'character:'

# Every layer a film can author independently.
TRACK_KINDS = (
    'background', 'midground', 'foreground', 'character', 'facial', 'mouth',
    'props', 'environment', 'camera', 'lighting', 'particle', 'dialogue',
    'narration', 'sfx', 'music', 'subtitle', 'transition',
)
# Kinds that describe one continuous stream and therefore need a single track.
SINGLETON_KINDS = ('camera', 'transition')
# Two tracks of these kinds may not be active at the same instant.
CONFLICT_PAIRS = frozenset({
    frozenset(('dialogue', 'narration')),
})
EASINGS = ('linear', 'ease_in', 'ease_out', 'ease_in_out', 'hold')
# Payload keys that name something else in the project. Values are checked
# against the matching registry during validation.
REFERENCE_FIELDS = {
    'actor': 'actors', 'actors': 'actors', 'speaker': 'actors',
    'addressee': 'actors', 'owner': 'actors', 'lead': 'actors',
    'partner': 'actors',
    'object': 'objects', 'objects': 'objects', 'prop': 'objects',
    'track': 'tracks', 'tracks': 'tracks', 'target_track': 'tracks',
    'source_track': 'tracks',
}
# A narrator is a valid speaker without being a drawn character.
ACTOR_SENTINELS = frozenset({'NARRATOR'})
_EPSILON = 1e-9


def _finite(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{label} timeline bukan angka yang valid.')
    return float(value)


def _positive(value, label):
    value = _finite(value, label)
    if value <= 0:
        raise ValueError(f'{label} timeline harus positif.')
    return value


def _text(value, label, limit=240):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(f'{label} timeline belum lengkap atau terlalu panjang.')
    if any(ord(char) < 32 or char == '<' for char in value):
        raise ValueError(f'{label} timeline memuat karakter terlarang.')
    return value.strip()


def _registry(value, label):
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError(f'Daftar {label} timeline harus berupa list.')
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f'Entri {label} timeline tidak valid.')
        item = item.strip()
        if item not in result:
            result.append(item)
    return result


def _json_safe(value, label='Payload'):
    """Normalize a payload to exactly what survives a JSON round-trip."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f'{label} timeline memuat angka tak hingga.')
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item, label) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f'{label} timeline memakai kunci non-string.')
            result[key] = _json_safe(item, label)
        return result
    raise ValueError(f'{label} timeline memuat nilai yang tidak bisa disimpan sebagai JSON.')


def _identity(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def ease(easing, progress):
    """Map a 0..1 progress through one named easing, clamped and deterministic."""
    if easing not in EASINGS:
        raise ValueError('Easing timeline tidak dikenal.')
    value = max(0.0, min(1.0, float(progress)))
    if easing == 'linear':
        return value
    if easing == 'ease_in':
        return value * value
    if easing == 'ease_out':
        return 1.0 - (1.0 - value) * (1.0 - value)
    if easing == 'ease_in_out':
        return value * value * (3.0 - 2.0 * value)
    return 0.0  # hold: the event payload applies for the whole interval


# --- Construction and editing ------------------------------------------------

def create(*, fps=DEFAULT_FPS, duration=0.0, actors=(), objects=(), tracks=()):
    """Create an empty timeline, optionally with initial tracks and events."""
    timeline = dict(
        version=VERSION, fps=_positive(fps, 'FPS'), duration=_finite(duration, 'Durasi'),
        actors=_registry(actors, 'actors'), objects=_registry(objects, 'objects'), tracks=[])
    if timeline['duration'] < 0:
        raise ValueError('Durasi timeline tidak boleh negatif.')
    for spec in tracks:
        if isinstance(spec, str):
            add_track(timeline, spec)
        elif isinstance(spec, dict):
            row = add_track(timeline, spec['kind'], track_id=spec.get('id'), actor=spec.get('actor'))
            for event in spec.get('events', ()):
                add_event(timeline, row['id'], **event)
        else:
            raise ValueError('Spesifikasi track timeline tidak dikenal.')
    return validate(timeline)


def tracks(timeline):
    return timeline.get('tracks') or []


def track(timeline, track_id):
    for row in tracks(timeline):
        if row.get('id') == track_id:
            return row
    raise ValueError(f'Track timeline {track_id!r} tidak ditemukan.')


def event(timeline, track_id, event_id):
    for row in track(timeline, track_id)['events']:
        if row['id'] == event_id:
            return row
    raise ValueError(f'Event timeline {event_id!r} tidak ditemukan pada {track_id!r}.')


def add_track(timeline, kind, *, track_id=None, actor=None):
    """Add one independent track and return it."""
    if kind not in TRACK_KINDS:
        raise ValueError('Jenis track timeline tidak dikenal.')
    actors = timeline.setdefault('actors', [])
    if kind == 'character':
        if actor is None and isinstance(track_id, str) and track_id.startswith(CHARACTER_PREFIX):
            actor = track_id[len(CHARACTER_PREFIX):]
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError('Track karakter memerlukan identitas aktor.')
        actor = actor.strip()
        track_id = track_id or f'{CHARACTER_PREFIX}{actor}'
        if track_id != f'{CHARACTER_PREFIX}{actor}':
            raise ValueError('Identitas track karakter harus character:<aktor>.')
        if actor not in actors:
            actors.append(actor)
    elif track_id is None:
        base = kind
        existing = {row['id'] for row in tracks(timeline)}
        track_id, suffix = base, 2
        while track_id in existing:
            track_id = f'{base}:{suffix}'
            suffix += 1
    track_id = _text(track_id, 'Identitas track', 120)
    if any(row['id'] == track_id for row in tracks(timeline)):
        raise ValueError('Identitas track timeline harus unik.')
    row = dict(id=track_id, kind=kind, events=[])
    timeline.setdefault('tracks', []).append(row)
    return row


def remove_track(timeline, track_id):
    row = track(timeline, track_id)
    timeline['tracks'].remove(row)
    return row


def _next_event_id(row):
    used = {item['id'] for item in row['events']}
    index = len(row['events']) + 1
    while f'EVT_{index:03}' in used:
        index += 1
    return f'EVT_{index:03}'


def _validate_references(payload, actors, objects, track_ids, owner):
    for key, registry in REFERENCE_FIELDS.items():
        if key not in payload:
            continue
        value = payload[key]
        values = value if isinstance(value, list) else [value]
        for item in values:
            if item is None or item == '':
                continue
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f'Referensi {key} pada {owner} tidak valid.')
            item = item.strip()
            if registry == 'actors':
                if item not in actors and item not in ACTOR_SENTINELS:
                    raise ValueError(f'Referensi aktor {item!r} pada {owner} tidak dikenal.')
            elif registry == 'objects':
                if item not in objects:
                    raise ValueError(f'Referensi objek {item!r} pada {owner} tidak dikenal.')
            elif item not in track_ids:
                raise ValueError(f'Referensi track {item!r} pada {owner} tidak dikenal.')


def _check_span(timeline, start, end):
    start = _finite(start, 'Awal event')
    end = _finite(end, 'Akhir event')
    if start < 0 or end <= start:
        raise ValueError('Event timeline harus memiliki awal < akhir dan awal tidak negatif.')
    if end > _finite(timeline.get('duration', 0.0), 'Durasi') + _EPSILON:
        raise ValueError('Event timeline melewati durasi film.')
    return start, end


def _check_space(row, start, end, *, ignore=None):
    for other in row['events']:
        if ignore is not None and other['id'] == ignore:
            continue
        if start < other['end'] - _EPSILON and end > other['start'] + _EPSILON:
            raise ValueError(
                f"Event timeline bertumpuk pada track {row['id']!r}: "
                f"{other['id']} [{other['start']}, {other['end']}).")


def add_event(timeline, track_id, start, end, action, *, payload=None,
              easing='linear', event_id=None):
    """Append an event, rejecting overlap inside its own track."""
    row = track(timeline, track_id)
    start, end = _check_span(timeline, start, end)
    action = _text(action, 'Aksi event', 160)
    if easing not in EASINGS:
        raise ValueError('Easing timeline tidak dikenal.')
    event_id = _text(event_id, 'Identitas event', 120) if event_id is not None else _next_event_id(row)
    if any(item['id'] == event_id for item in row['events']):
        raise ValueError('Identitas event harus unik di dalam track.')
    payload = _json_safe(payload or {})
    if not isinstance(payload, dict):
        raise ValueError('Payload event timeline harus berupa objek JSON.')
    _validate_references(payload, timeline.get('actors') or [], timeline.get('objects') or [],
                         [item['id'] for item in tracks(timeline)], track_id)
    _check_space(row, start, end)
    item = dict(id=event_id, start=start, end=end, action=action,
                easing=easing, payload=payload)
    row['events'].append(item)
    row['events'].sort(key=lambda value: (value['start'], value['end'], value['id']))
    return item


def trim_event(timeline, track_id, event_id, *, start=None, end=None):
    """Change only one event's boundaries, keeping the track ordered and disjoint."""
    row = track(timeline, track_id)
    item = event(timeline, track_id, event_id)
    new_start = item['start'] if start is None else start
    new_end = item['end'] if end is None else end
    new_start, new_end = _check_span(timeline, new_start, new_end)
    _check_space(row, new_start, new_end, ignore=event_id)
    item.update(start=new_start, end=new_end)
    row['events'].sort(key=lambda value: (value['start'], value['end'], value['id']))
    return item


def move_event(timeline, track_id, event_id, *, start=None, end=None, delta=None):
    """Shift one event, either by absolute bounds or by a relative offset."""
    item = event(timeline, track_id, event_id)
    if delta is not None:
        if start is not None or end is not None:
            raise ValueError('Pindah event memakai delta atau batas baru, bukan keduanya.')
        delta = _finite(delta, 'Geser event')
        start, end = item['start'] + delta, item['end'] + delta
    return trim_event(timeline, track_id, event_id, start=start, end=end)


def remove_event(timeline, track_id, event_id):
    row = track(timeline, track_id)
    item = event(timeline, track_id, event_id)
    row['events'].remove(item)
    return item


# --- Per-frame resolution ----------------------------------------------------

def _blend(first, second, amount):
    if isinstance(first, dict) and isinstance(second, dict):
        return {key: _blend(first[key], second[key], amount)
                for key in first if key in second}
    if isinstance(first, (int, float)) and not isinstance(first, bool) \
            and isinstance(second, (int, float)) and not isinstance(second, bool):
        return first + (second - first) * amount
    return deepcopy(second if amount >= 1.0 else first)


def _payload_state(payload, amount):
    state = deepcopy(payload)
    if isinstance(payload.get('from'), dict) and isinstance(payload.get('to'), dict):
        state['value'] = _blend(payload['from'], payload['to'], amount)
    return state


def resolve(timeline, t):
    """Return the combined state of every track at time ``t``.

    Events are half-open: at exactly an event's end the next event (or the
    inactive state) applies. The result is a plain dict keyed by track id and
    contains no mutable shared state, so repeated calls are identical.
    """
    t = _finite(t, 'Waktu')
    duration = _finite(timeline.get('duration', 0.0), 'Durasi')
    if t < 0 or t > duration + _EPSILON:
        raise ValueError('Waktu query berada di luar durasi timeline.')
    result = {}
    for row in tracks(timeline):
        active = None
        for item in row['events']:
            if item['start'] <= t < item['end']:
                progress = (t - item['start']) / (item['end'] - item['start'])
                eased = ease(item['easing'], progress)
                active = dict(track=row['id'], kind=row['kind'], active=True,
                              event=item['id'], action=item['action'],
                              easing=item['easing'], progress=progress, eased=eased,
                              state=_payload_state(item['payload'], eased))
                break
            if item['start'] > t:
                break
        result[row['id']] = active or dict(
            track=row['id'], kind=row['kind'], active=False, event=None,
            action=None, easing=None, progress=0.0, eased=0.0, state={})
    return result


def state_at(timeline, t, track_id):
    """Convenience wrapper around :func:`resolve` for a single track."""
    return resolve(timeline, t)[track_id]


# --- Cross-track conflicts ---------------------------------------------------

def _overlap(first, second):
    start = max(first['start'], second['start'])
    end = min(first['end'], second['end'])
    return (start, end) if end - start > _EPSILON else None


def _conflicting(first, second):
    if first == second and first in SINGLETON_KINDS:
        return True
    return frozenset((first, second)) in CONFLICT_PAIRS


def conflicts(timeline):
    """Report cross-track conflicts without changing the timeline."""
    issues = []
    rows = [row for row in tracks(timeline) if isinstance(row, dict)]
    for index, first in enumerate(rows):
        for second in rows[index + 1:]:
            if not _conflicting(first.get('kind'), second.get('kind')):
                continue
            for left in first.get('events') or []:
                for right in second.get('events') or []:
                    shared = _overlap(left, right)
                    if shared is None:
                        continue
                    issues.append(dict(
                        code='overlap', tracks=[first.get('id'), second.get('id')],
                        events=[left.get('id'), right.get('id')], start=shared[0], end=shared[1],
                        message=(f"{first.get('kind')} {first.get('id')} dan {second.get('kind')} "
                                 f"{second.get('id')} aktif bersamaan pada {shared[0]:.2f}-{shared[1]:.2f} detik")))
    owners = {}
    for row in rows:
        if row.get('kind') != 'character':
            continue
        identifier = row.get('id') or ''
        actor = identifier.partition(CHARACTER_PREFIX)[2]
        if actor in owners:
            issues.append(dict(
                code='duplicate_actor', tracks=[owners[actor], identifier], events=[], start=0.0,
                end=float(timeline.get('duration', 0.0)),
                message=f'aktor {actor} memiliki lebih dari satu track karakter'))
        else:
            owners[actor] = identifier
    return issues


# --- Validation and manifest round-trip --------------------------------------

def validate(timeline):
    """Return a normalized copy, or raise on any structural problem or conflict."""
    if not isinstance(timeline, dict) or timeline.get('version') != VERSION:
        raise ValueError('Versi timeline multi-track tidak dikenal.')
    fps = _positive(timeline.get('fps', DEFAULT_FPS), 'FPS')
    duration = _finite(timeline.get('duration', 0.0), 'Durasi')
    if duration < 0:
        raise ValueError('Durasi timeline tidak boleh negatif.')
    actors = _registry(timeline.get('actors', ()), 'actors')
    objects = _registry(timeline.get('objects', ()), 'objects')
    raw_tracks = timeline.get('tracks')
    if not isinstance(raw_tracks, list):
        raise ValueError('Timeline multi-track harus memiliki daftar track.')
    track_ids = []
    for row in raw_tracks:
        if not isinstance(row, dict):
            raise ValueError('Track timeline bukan struktur data yang valid.')
        identifier = row.get('id')
        if not isinstance(identifier, str) or not identifier.strip() or identifier.strip() in track_ids:
            raise ValueError('Identitas track timeline harus unik dan tidak kosong.')
        track_ids.append(identifier.strip())
    result = dict(version=VERSION, fps=fps, duration=duration, actors=actors,
                  objects=objects, tracks=[])
    for row in raw_tracks:
        identifier = row['id'].strip()
        kind = row.get('kind')
        if kind not in TRACK_KINDS:
            raise ValueError('Jenis track timeline tidak dikenal.')
        if kind == 'character':
            if not identifier.startswith(CHARACTER_PREFIX):
                raise ValueError('Track karakter harus bernama character:<aktor>.')
            actor = identifier[len(CHARACTER_PREFIX):]
            if actor not in actors:
                raise ValueError(f'Track karakter menyebut aktor {actor!r} yang tidak terdaftar.')
        raw_events = row.get('events')
        if not isinstance(raw_events, list):
            raise ValueError('Track timeline harus memiliki daftar event.')
        seen, previous, events = set(), None, []
        for item in raw_events:
            if not isinstance(item, dict):
                raise ValueError('Event timeline bukan struktur data yang valid.')
            event_id = item.get('id')
            if not isinstance(event_id, str) or not event_id.strip() or event_id.strip() in seen:
                raise ValueError('Identitas event timeline harus unik di dalam track.')
            event_id = event_id.strip()
            seen.add(event_id)
            start = _finite(item.get('start'), 'Awal event')
            end = _finite(item.get('end'), 'Akhir event')
            if start < 0 or end <= start or end > duration + _EPSILON:
                raise ValueError('Event timeline berada di luar durasi film atau tidak berdurasi.')
            if previous is not None and start < previous - _EPSILON:
                raise ValueError('Event timeline tidak berurutan menurut waktu.')
            action = _text(item.get('action'), 'Aksi event', 160)
            easing = item.get('easing', 'linear')
            if easing not in EASINGS:
                raise ValueError('Easing timeline tidak dikenal.')
            payload = _json_safe(item.get('payload') or {})
            if not isinstance(payload, dict):
                raise ValueError('Payload event timeline harus berupa objek JSON.')
            _validate_references(payload, actors, objects, track_ids, identifier)
            events.append(dict(id=event_id.strip(), start=start, end=end, action=action,
                               easing=easing, payload=payload))
            previous = end
        result['tracks'].append(dict(id=identifier, kind=kind, events=events))
    issues = conflicts(result)
    if issues:
        raise ValueError('Timeline multi-track memiliki konflik antar-track: '
                         + '; '.join(issue['message'] for issue in issues))
    return result


def manifest(timeline):
    """Serialize a validated timeline into a project manifest section."""
    current = validate(timeline)
    return dict(section=SECTION, version=VERSION, digest=_identity(current), timeline=current)


def restore(payload):
    """Restore and verify a timeline saved in a project manifest."""
    if payload is None:
        return None
    if (not isinstance(payload, dict) or payload.get('section') != SECTION
            or payload.get('version') != VERSION):
        raise ValueError('Bagian timeline multi-track pada manifest proyek tidak dikenal.')
    current = validate(payload.get('timeline'))
    if payload.get('digest') != _identity(current):
        raise ValueError('Isi timeline tidak cocok dengan digest manifest.')
    return current


def dumps(timeline):
    """JSON text of a manifest section, for a persisted project file."""
    return json.dumps(manifest(timeline), ensure_ascii=False, sort_keys=True)


def loads(text):
    """Restore a timeline from JSON text written by :func:`dumps`."""
    try:
        payload = json.loads(text)
    except (TypeError, ValueError) as error:
        raise ValueError('Timeline bukan JSON yang valid.') from error
    return restore(payload)
