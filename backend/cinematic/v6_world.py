"""Compile storyboard and persistent world state onto one integer frame clock."""
from __future__ import annotations

from bisect import bisect_right
from copy import deepcopy
from itertools import accumulate

from .v6_schema import Settings, Story

HAND_ACTIONS = {'pick_up', 'hold', 'put_down', 'pass', 'drink', 'eat', 'use'}
LOCOMOTION = {'walk', 'run', 'move'}
POSTURES = {'sit': 'seated', 'stand': 'standing', 'sleep': 'sleeping', 'wake': 'standing'}
EXPRESSIVE_ACTIONS = {'smile': 'warm', 'frown': 'concerned'}
SUPPORTED_BLOCKING = HAND_ACTIONS | LOCOMOTION | POSTURES.keys() | EXPRESSIVE_ACTIONS.keys() | {'look', 'idle', 'stop'}


def _compile_action(action, scene, state, predicate, moves, first, last):
    person = state['actors'][action.actor]
    if action.emotion is not None:
        person['emotion'] = action.emotion
    if action.kind in EXPRESSIVE_ACTIONS:
        person['emotion'] = EXPRESSIVE_ACTIONS[action.kind]
    if action.kind in LOCOMOTION:
        predicate(action.position is not None, 'Gerak posisi memerlukan titik akhir.')
        moves.append(dict(actor=action.actor, kind=action.kind, start=first, end=last,
                          origin=person['position'], destination=action.position))
        dx = action.position[0]-person['position'][0]
        if abs(dx) > .01:
            person['facing'] = 1 if dx > 0 else -1
        person['position'] = action.position
    elif action.kind in POSTURES:
        person['pose'] = POSTURES[action.kind]
    elif action.kind == 'stop':
        predicate(action.position is None or all(abs(a-b) <= .045 for a,b in
                  zip(action.position,person['position'],strict=True)),
                  'Titik berhenti berbeda dari tujuan gerak. Pertahankan posisi akhir gerak.')
    elif action.kind == 'look':
        predicate(action.target is not None, 'Tatapan memerlukan target.')
        person['gaze'] = action.target
    elif action.kind in HAND_ACTIONS:
        predicate(action.target in scene.props, 'Interaksi tangan memerlukan objek yang ada di adegan.')
        prop = state['props'][action.target]
        if action.kind == 'pick_up':
            occupied = any(row['holder'] == action.actor and row['hand'] == action.hand
                           for row in state['props'].values())
            predicate(prop['holder'] is None and prop['location'] == scene.location and not occupied,
                      'Objek atau tangan tidak bebas untuk mengambil.')
            prop.update(holder=action.actor, hand=action.hand)
        else:
            predicate((prop['holder'], prop['hand']) == (action.actor, action.hand),
                      'Objek belum dipegang oleh pemain/tangan ini.')
            if action.kind == 'put_down':
                predicate(action.position is not None, 'Letakkan objek pada koordinat yang eksplisit.')
                prop.update(holder=None, hand=None, position=action.position, location=scene.location)
            elif action.kind == 'pass':
                predicate(action.recipient is not None and action.recipient != action.actor,
                          'Serah terima memerlukan penerima berbeda.')
                predicate(not any(row['holder'] == action.recipient and row['hand'] == action.hand
                                  for row in state['props'].values()), 'Tangan penerima tidak bebas.')
                prop.update(holder=action.recipient)


def compile_story(story: Story, options: Settings, *, check_cancel=lambda: None):
    """Actions commit at the end frame; cuts never reset positions or ownership."""
    fps = options.fps
    state = {
        'actors': {},
        'props': {prop.id: dict(position=prop.position, holder=None, hand=None, location=prop.initial_location)
                  for prop in story.props},
        'environment': {'location': None, 'time_of_day': None, 'atmosphere': None},
    }
    cast = {character.id: character for character in story.characters}
    scenes, shots, unsupported = [], [], []
    cursor = 0
    counts = [round(scene.seconds*fps) for scene in story.scenes]
    if options.target_seconds is not None:
        total = sum(scene.seconds for scene in story.scenes)
        exact = options.target_seconds * fps
        boundaries = [0, *(round(exact * fraction/total) for fraction in
                           accumulate(scene.seconds for scene in story.scenes))]
        boundaries[-1] = exact
        counts = [stop-start for start, stop in zip(boundaries[:-1], boundaries[1:], strict=True)]
    for scene, count in zip(story.scenes, counts, strict=True):
        check_cancel()
        if count < 2:
            raise ValueError(f'{scene.id}: target durasi tidak menyediakan cukup frame.')
        cue_fps = count/scene.seconds if options.target_seconds is not None else fps
        environment = state['environment']
        environment.update(location=scene.location,
                           time_of_day=scene.time_of_day or environment['time_of_day'],
                           atmosphere=scene.atmosphere or environment['atmosphere'])
        placements = {item.actor: item for item in scene.placements}
        visible_props = list(dict.fromkeys([
            *scene.props, *(key for key, row in state['props'].items() if row['holder'] in scene.actors),
        ]))
        for index, actor in enumerate(scene.actors, 1):
            known = actor in state['actors']
            person = state['actors'].setdefault(actor, dict(
                position=(index / (len(scene.actors) + 1), .58), location=scene.location,
                costume=cast[actor].costume, pose='standing', emotion='neutral', gaze=None))
            if known and person['location'] != scene.location and actor not in placements:
                raise ValueError(f'{scene.id}/{actor}: posisi masuk lokasi baru belum ditentukan.')
            if actor in placements:
                place = placements[actor]
                person.update(position=place.position, location=scene.location)
                if place.costume is not None:
                    person['costume'] = place.costume
            if person['gaze'] not in {*scene.actors, *visible_props}:
                person['gaze'] = None
        for prop in visible_props:
            item = state['props'][prop]
            if item['holder'] in scene.actors or item['location'] is None:
                item['location'] = scene.location
            if item['location'] != scene.location or (item['holder'] and item['holder'] not in scene.actors):
                raise ValueError(f'{scene.id}/{prop}: objek masih di lokasi lain ({item["location"]!r}, '
                                 f'adegan di {scene.location!r}) atau dibawa pemain yang tidak hadir.')

        def visible_state():
            return deepcopy({
                'actors': {actor: state['actors'][actor] for actor in scene.actors},
                'props': {prop: state['props'][prop] for prop in visible_props},
            })

        snapshots = [{'frame': 0, **visible_state()}]
        moves, scheduled, lanes, cues = [], [], {}, []
        for action in sorted(scene.actions, key=lambda a: (a.start, a.id)):
            first, last = round(action.start * cue_fps), round(action.end * cue_fps)
            if last <= first:
                raise ValueError(f'{scene.id}/{action.id}: aksi terlalu pendek untuk clock proyek.')
            cues.append(dict(id=action.id, actor=action.actor, kind=action.kind, start=first, end=last,
                             target=action.target, emotion=action.emotion))
            if action.kind not in SUPPORTED_BLOCKING:
                unsupported.append(dict(scene=scene.id, action=action.id, kind=action.kind,
                                        actor=action.actor, start=cursor+first, end=cursor+last))
                if action.emotion is not None:
                    scheduled.append((last, first, action))
                continue
            channel = (action.hand if action.kind in HAND_ACTIONS
                       else 'body' if action.kind in LOCOMOTION or action.kind in POSTURES or action.kind == 'stop'
                       else action.kind)
            lane = (action.actor, channel)
            if first < lanes.get(lane, 0):
                raise ValueError(f'{scene.id}/{action.id}: kanal {channel} bertumpuk pada {action.actor}.')
            lanes[lane] = last
            scheduled.append((last, first, action))
        mutations = set()
        for last, first, action in sorted(scheduled, key=lambda row: (row[0], row[1], row[2].id)):
            def require(ok, reason):
                if not ok:
                    raise ValueError(f'{scene.id}/{action.id} @ frame {cursor + last}: {reason}')

            if action.kind in {'pick_up', 'put_down', 'pass'}:
                event = (last, action.target)
                require(event not in mutations, 'Dua aksi mengubah objek pada frame yang sama.')
                mutations.add(event)
            _compile_action(action, scene, state, require, moves, first, last)
            checkpoint = {'frame': last, **visible_state()}
            if snapshots[-1]['frame'] == last:
                snapshots[-1] = checkpoint
            else:
                snapshots.append(checkpoint)

        dialogues = [dict(actor=d.actor, text=d.text, start=round(d.start * cue_fps), end=round(d.end * cue_fps))
                     for d in scene.dialogue]
        if any(line['end'] <= line['start'] for line in dialogues):
            raise ValueError(f'{scene.id}: dialog terlalu pendek untuk clock proyek.')
        scenes.append(dict(id=scene.id, title=scene.title, purpose=scene.purpose, **environment,
                           project_title=story.title, project_genre=story.genre,
                           motes=scene.motes.model_dump(mode='json') if scene.motes is not None else None,
                           start=cursor, frames=count, snapshots=snapshots, moves=moves, dialogue=dialogues, cues=cues))
        total_weight = sum(shot.weight for shot in scene.shots)
        cuts = [0, *(round(count * value / total_weight)
                     for value in accumulate(shot.weight for shot in scene.shots))]
        cuts[-1] = count
        for shot, start, stop in zip(scene.shots, cuts[:-1], cuts[1:], strict=True):
            if stop - start < 2:
                raise ValueError(f'{scene.id}/{shot.id}: terlalu banyak shot untuk durasi adegan.')
            shots.append(dict(shot.model_dump(), number=len(shots) + 1, scene=scene.id,
                              offset=start, start=cursor + start, frames=stop-start))
        cursor += count
    if cursor > options.max_seconds * fps:
        raise ValueError('Durasi storyboard melewati batas proyek setelah kuantisasi frame.')
    return dict(fps=fps, frames=cursor, scenes=scenes, shots=shots, final=state, unsupported=unsupported)


def sample(scene, frame):
    times = [row['frame'] for row in scene['snapshots']]
    snapshot = scene['snapshots'][bisect_right(times, frame)-1]
    positions = {actor: row['position'] for actor, row in snapshot['actors'].items()}
    for move in scene['moves']:
        if move['start'] <= frame < move['end']:
            u = (frame-move['start']) / (move['end']-move['start'])
            u = u*u*(3-2*u)
            positions[move['actor']] = [a+(b-a)*u for a, b in zip(move['origin'], move['destination'], strict=True)]
    return snapshot, positions
