"""Object interaction: attach, handoff, teleport refusal, grip and round-trip."""
from copy import deepcopy
import json
import math

import pytest

import facebook_film as film
import facebook_object_interaction as interaction
import film_motion
from test_facebook_film import film_plan


def held(position=(100., 200.), *, grip=(-8., 0.), owner='CHAR_001', hand='right'):
    return interaction.create('PROP:book', kind='book', position=position, boundary=(20, 10),
                              grip=grip, owner=owner, hand=hand)


def test_attach_release_and_transfer_keep_one_object_identity():
    prop = interaction.create('PROP:cup', kind='cup', position=(100, 300), boundary=(12, 16),
                              grip=(0, -10))
    held_state = interaction.attach(prop, 'CHAR_001', 'right', end_effector=(140, 260))
    assert held_state['state'] == 'held' and held_state['owner'] == 'CHAR_001'
    assert held_state['id'] == prop['id']
    assert interaction.grip_point(held_state) == pytest.approx([140, 260])

    handed = interaction.transfer(held_state, 'CHAR_002', 'left',
                                  visible_action='Raka hands the cup to Naya',
                                  to_end_effector=(170, 260))
    assert (handed['owner'], handed['hand'], handed['state']) == ('CHAR_002', 'left', 'held')
    assert interaction.grip_point(handed) == pytest.approx([170, 260])

    released = interaction.release(handed, support_y=400)
    assert released['state'] == 'released' and released['owner'] is None
    assert released['position'][1] + released['boundary'][1] == pytest.approx(400)


def test_object_cannot_teleport_between_frames_without_a_transfer():
    before = held()
    after = held(position=(420, 200))
    with pytest.raises(ValueError, match='teleportasi'):
        interaction.validate_transition(before, after, max_step=60)
    # The same jump is legal once a visible transfer explains it.
    assert interaction.validate_transition(before, after, visible_action=True, max_step=60) == after


def test_transfer_requires_a_visible_action():
    before = held()
    with pytest.raises(ValueError, match='aksi yang terlihat'):
        interaction.transfer(before, 'CHAR_002', 'right', visible_action='', to_end_effector=(150, 200))
    with pytest.raises(ValueError, match='aksi yang terlihat'):
        interaction.transfer(before, 'CHAR_002', 'right', visible_action='   ', to_end_effector=(150, 200))
    # A silent hand switch is refused even when both states are otherwise valid.
    switched = held(owner='CHAR_002', hand='left')
    with pytest.raises(ValueError, match='tangan atau pemilik'):
        interaction.validate_transition(before, switched)


def test_transfer_to_an_unreachable_hand_is_refused_as_teleport():
    before = held()
    with pytest.raises(ValueError, match='teleportasi'):
        interaction.transfer(before, 'CHAR_002', 'left', visible_action='hands it over',
                             to_end_effector=(900, 200), max_travel=200)


def test_grip_stays_on_the_hand_at_every_resolved_frame():
    prop = interaction.create('PROP:book', kind='book', boundary=(20, 10), grip=(6, -3),
                              owner='CHAR_001', hand='both', rotation=.4)
    for point in ((120, 240), (133.5, 251.25), (90, 300)):
        frame = interaction.resolve(prop, {'CHAR_001': {'both': point}})
        assert interaction.grip_point(frame) == pytest.approx(list(point))
        # Resolving is idempotent: the object does not drift when the hand holds still.
        assert interaction.resolve(frame, {'CHAR_001': {'both': point}}) == frame


def test_released_object_rests_on_a_support_instead_of_floating():
    prop = held()
    with pytest.raises(ValueError, match='penyangga'):
        interaction.release(prop)
    released = interaction.release(prop, support_y=500)
    assert released['support'] == 500
    assert released['position'][1] + released['boundary'][1] == pytest.approx(500)
    with pytest.raises(ValueError, match='penyangga'):
        interaction.restore(dict(version=interaction.VERSION,
                                 records=[dict(released, support=None)]))


def test_object_cannot_pass_through_a_character_body():
    prop = held(position=(100, 100))
    body = [80, 80, 160, 160]
    assert interaction.penetrates(prop, body) is True
    with pytest.raises(ValueError, match='menembus badan'):
        interaction.validate_collision(prop, {'CHAR_001': body})
    clear = held(position=(100, 320))
    assert interaction.penetrates(clear, body) is False


def test_state_manifest_round_trip_is_validated():
    prop = held()
    handed = interaction.transfer(prop, 'CHAR_002', 'left', visible_action='hands the book',
                                  to_end_effector=(150, 210))
    records = [prop, handed, interaction.release(handed, support_y=420)]
    payload = json.loads(json.dumps(interaction.manifest(records)))
    assert interaction.restore(payload) == records
    with pytest.raises(ValueError):
        interaction.restore(dict(payload, version=interaction.VERSION + 1))
    with pytest.raises(ValueError):
        interaction.restore(dict(version=interaction.VERSION, records=[dict(prop, hand='middle')]))


def test_film_validation_rejects_an_authored_object_teleport(film_plan):
    plan = deepcopy(film_plan)
    shots = plan['production']['scenes'][1]['shots']
    first = held(position=(100, 400))
    second = held(position=(520, 400))
    shots[0]['objects'] = [first]
    shots[1]['objects'] = [second]
    with pytest.raises(ValueError, match='teleportasi'):
        film.validate(plan['production'], plan)


def test_film_validation_accepts_a_move_explained_on_screen(film_plan):
    plan = deepcopy(film_plan)
    shots = plan['production']['scenes'][1]['shots']
    shots[0]['objects'] = [held(position=(100, 400))]
    shots[1]['objects'] = [held(position=(300, 400))]
    shots[1]['visible_moment'] = 'Raka gives the book to his friend at the door.'
    film.validate(plan['production'], plan)


def test_held_prop_follows_the_ik_hand_in_the_renderer():
    radius, _ = film_motion.PROP_BOUNDS['book']
    prop = dict(id='PROP:book', kind='book', x=300., y=500., rotation=0., owner='CHAR_001',
                contact=[dict(actor='CHAR_001', side=1, weight=1.)], state='held',
                table_x=300., table_y=607., radius=radius, scale=1.)
    arm = dict(side=1, end=(340., 520.), attached=True, target=(300., 500.))
    free = dict(side=-1, end=(250., 520.), attached=False, target=None)
    draw = [dict(id='CHAR_001', body_pose=dict(arms=[free, arm]))]
    result = film_motion.follow_hand(prop, draw)
    assert result['x'] == pytest.approx(340 + radius * .8)
    assert result['y'] == pytest.approx(522)
    assert arm['target'] == pytest.approx((340., 520.))
    # A two-handed handoff keeps the authored midpoint until one hand wins.
    shared = dict(prop, contact=[dict(actor='CHAR_001', side=1, weight=1.),
                                 dict(actor='CHAR_002', side=-1, weight=1.)])
    assert film_motion.follow_hand(shared, draw) == shared
