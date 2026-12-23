"""Cross-shot continuity: capture, apply, refusal and manifest round-trip."""
from copy import deepcopy
import json

import pytest

import facebook_continuity as continuity
import facebook_film as film
from test_facebook_film import film_plan

CONTRACT = dict(
    location_bible='The same school veranda with teal doors.',
    characters=[
        dict(id='CHAR_001', name='Dina',
             appearance='A girl in a green cardigan with short black hair.'),
        dict(id='CHAR_002', name='Raka',
             appearance='A boy in a blue sweater with dark hair.'),
    ])


def shot(**overrides):
    base = dict(
        shot_id='SHOT_001', scene_id='SCENE_001', characters=['CHAR_001'],
        framing='medium', angle='eye_level', camera='hold',
        visible_moment='Dina waits by the door.',
        performance=dict(
            objective='Show the lantern.', emotion='curious',
            action='She holds the lantern.', initial_pose='Standing still.',
            final_pose='Facing right.',
            object_interaction='Holds the lantern in her right hand.',
            environment_motion='still environment', lighting='Warm lamp light.',
            sound_effects='none', transition='cut'),
        blocking=[dict(character='CHAR_001', position='center', action='Holds the lantern.')])
    base.update(overrides)
    return base


def scene(shots, **overrides):
    value = dict(scene_id='SCENE_001', place='The veranda at night.', end_state='Dina holds the lantern.')
    value.update(overrides)
    value['shots'] = shots
    return value


def test_capture_reads_the_end_state_of_a_shot():
    record = continuity.capture(shot(), scene=scene([]), contract=CONTRACT)
    assert record['shot_id'] == 'SHOT_001'
    assert record['location'] == 'The veranda at night.'
    assert record['time'] == 'night'
    assert record['lighting'] == 'Warm lamp light.'
    assert record['characters']['CHAR_001']['position'] == 'center'
    assert record['characters']['CHAR_001']['facing'] == 'right'
    assert record['characters']['CHAR_001']['appearance'].startswith('A girl')
    assert record['props']['lantern'] == dict(holder='CHAR_001', hand='right')


def test_apply_carries_implicit_state_into_the_next_shot():
    first = continuity.capture(shot(), scene=scene([]), contract=CONTRACT)
    following = shot(shot_id='SHOT_002', visible_moment='Dina keeps sewing.',
                     performance=dict(action='She keeps sewing.', final_pose='Standing still.',
                                      object_interaction='She keeps sewing.'),
                     blocking=[dict(character='CHAR_001', position='center', action='Sews.')])
    record = continuity.apply(first, following, scene=scene([]), contract=CONTRACT)
    assert record['carried_from'] == 'SHOT_001'
    assert record['location'] == 'The veranda at night.'
    assert record['time'] == 'night'
    assert record['lighting'] == 'Warm lamp light.'
    # The prop is still in the same hand even though this shot omits it.
    assert record['props']['lantern'] == dict(holder='CHAR_001', hand='right')


def test_character_cannot_teleport_across_a_static_camera_view():
    first = continuity.capture(
        shot(blocking=[dict(character='CHAR_001', position='left', action='Waits.')]),
        scene=scene([]), contract=CONTRACT)
    jumping = shot(shot_id='SHOT_002',
                   blocking=[dict(character='CHAR_001', position='right', action='Waits.')])
    with pytest.raises(ValueError, match='berpindah posisi'):
        continuity.apply(first, jumping, scene=scene([]), contract=CONTRACT)


def test_object_cannot_switch_hands_without_an_explained_action():
    first = continuity.capture(shot(), scene=scene([]), contract=CONTRACT)
    switched = shot(shot_id='SHOT_002',
                    performance=dict(action='She stands still.', final_pose='Standing still.',
                                     object_interaction='Holds the lantern in her left hand.'))
    with pytest.raises(ValueError, match='berpindah tangan'):
        continuity.apply(first, switched, scene=scene([]), contract=CONTRACT)


def test_explained_handoff_is_allowed():
    first = continuity.capture(shot(), scene=scene([]), contract=CONTRACT)
    handed = shot(shot_id='SHOT_002', characters=['CHAR_002'],
                  blocking=[dict(character='CHAR_002', position='center', action='Takes the lantern.')],
                  performance=dict(action='Raka takes the lantern.', final_pose='Standing still.',
                                   object_interaction='Raka holds the lantern in his right hand.'))
    record = continuity.apply(first, handed, scene=scene([]), contract=CONTRACT)
    assert record['props']['lantern'] == dict(holder='CHAR_002', hand='right')


def test_carried_prop_is_checked_across_an_intermediate_shot():
    first = continuity.capture(shot(), scene=scene([]), contract=CONTRACT)
    middle = shot(shot_id='SHOT_002', visible_moment='Dina keeps sewing.',
                  performance=dict(action='She keeps sewing.', final_pose='Standing still.',
                                   object_interaction='She keeps sewing.'))
    carried = continuity.apply(first, middle, scene=scene([]), contract=CONTRACT)
    assert carried['props']['lantern']['hand'] == 'right'
    last = shot(shot_id='SHOT_003',
                performance=dict(action='She waits.', final_pose='Standing still.',
                                 object_interaction='Holds the lantern in her left hand.'))
    with pytest.raises(ValueError, match='berpindah tangan'):
        continuity.sequence([middle, last], [scene([])] * 2, CONTRACT, previous=first)


def test_manifest_round_trip_is_validated():
    records = continuity.sequence([shot()], [scene([])], CONTRACT)
    payload = json.loads(json.dumps(continuity.manifest(records)))
    assert continuity.restore(payload) == records
    with pytest.raises(ValueError):
        continuity.restore(dict(payload, version=continuity.VERSION + 1))
    with pytest.raises(ValueError):
        continuity.restore(dict(version=continuity.VERSION, records=[dict(version=1, camera=[],
                                                                          characters={}, props={})]))


def test_contract_validation_rejects_inconsistent_shot_sequence():
    first = shot(blocking=[dict(character='CHAR_001', position='left', action='Waits.')])
    second = shot(shot_id='SHOT_002',
                  blocking=[dict(character='CHAR_001', position='right', action='Waits.')])
    contract = dict(CONTRACT, scenes=[scene([first, second])])
    with pytest.raises(ValueError, match='berpindah posisi'):
        continuity.validate_contract(contract)


def test_film_validation_integrates_the_continuity_engine(film_plan):
    plan = deepcopy(film_plan)
    scene_two = plan['production']['scenes'][1]
    scene_two['shots'][0]['performance'] = dict(
        lighting='Warm veranda light.', action='Raka stands still.', final_pose='Standing still.',
        object_interaction='Holds the book in his left hand.')
    scene_two['shots'][1]['performance'] = dict(
        lighting='Warm veranda light.', action='Raka stands still.', final_pose='Standing still.',
        object_interaction='Holds the book in his right hand.')
    with pytest.raises(ValueError, match='tangan'):
        film.validate(plan['production'], plan)
