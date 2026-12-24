"""Integration of the motion library into the 2D film performance solver."""
import pytest

import facebook_motion_library as library
import film_motion
from local_character_motion import walking_pose

PROP = dict(kind='none', id='', x=0., y=0., table_x=0., table_y=0., radius=0.,
            rotation=0., contact=[], owner='', state='supported')


def actor(**overrides):
    row = dict(id='CHAR_001', speaker=1, shirt='#c9d4ff', portrait=3,
               from_x=400, to_x=400, motion='observe')
    row.update(overrides)
    return row


def pose(*, at=.5, film_time=.5, motion='observe', speaker=1, expression='curious',
         movement=.5, gesture='still', prop=None, partner=None, opening=.4, rounding=0.,
         spread=.2, seed=.31, beat=.5):
    return film_motion._pose(actor(motion=motion), 400, partner, prop or PROP, at, film_time,
                             movement, (speaker, opening, rounding, spread), expression, beat, {},
                             seed, gesture)


def test_motion_channels_map_the_library_onto_renderer_channels():
    at = .25
    walk = library.sample('walk', at)
    channels = film_motion.motion_channels(at, walking=True)
    assert channels['weight'] == pytest.approx(walk['hip_offset'] * film_motion.WALK_HIP_GAIN)
    assert channels['tilt'] == pytest.approx(walk['shoulder_counter'] * film_motion.WALK_SHOULDER_GAIN)
    breathe = library.sample('breathe', at)['torso_scale']
    assert channels['offset'] == pytest.approx((breathe - 1.) * film_motion.BREATHE_OFFSET_GAIN)

    listen = film_motion.motion_channels(.6, hearing=True)
    assert listen['tilt'] == pytest.approx(
        library.sample('listen', .6)['head_tilt'] * film_motion.LISTEN_TILT_GAIN)
    assert listen['weight'] == 0

    idle = film_motion.motion_channels(.8)
    idle_clip = library.sample('idle', .8)
    assert idle['tilt'] == pytest.approx(idle_clip['head_tilt'] * film_motion.IDLE_TILT_GAIN)
    assert idle['offset'] == pytest.approx(
        (library.sample('breathe', .8)['torso_scale'] - 1.) * film_motion.BREATHE_OFFSET_GAIN
        + idle_clip['torso_y'] * film_motion.IDLE_OFFSET_GAIN)


def test_motion_channels_are_bounded_and_deterministic():
    for index in range(240):
        at = index / 60
        for options in ({}, {'hearing': True}, {'walking': True}):
            first = film_motion.motion_channels(at, **options)
            assert first == film_motion.motion_channels(at, **options)
            for key, value in first.items():
                assert abs(value) <= film_motion.MOTION_LIMITS[key]


def test_body_pose_is_deterministic_and_leaves_feet_to_the_walk_solver():
    assert pose() == pose()
    walked = pose(motion='walk', at=.4, film_time=.4, movement=.3)
    assert walked['feet'] == walking_pose(400, 400, .3)  # from_x == to_x stays planted
    walking = actor(motion='walk', to_x=480)
    result = film_motion._pose(walking, 400, None, PROP, .4, .4, .3, (1, .4, 0., .2),
                               'curious', .5, {}, .31)
    assert result['feet'] == walking_pose(400, 480, .3)


def test_body_pose_reads_a_registered_library_clip():
    original = library.motion('breathe')
    try:
        library.register(library.MotionClip(
            name='breathe', category='idle', duration=1., loop=True,
            keyframes=(library.Keyframe(at=0., pose={'torso_scale': 1.5}),
                       library.Keyframe(at=1., pose={'torso_scale': 1.5}))), replace=True)
        changed = pose(film_time=.5)
    finally:
        library.register(original, replace=True)
    baseline = pose(film_time=.5)
    assert changed['offset'] != pytest.approx(baseline['offset'])


def arm_length(arm):
    return ((arm['end'][0]-arm['root'][0])**2+(arm['end'][1]-arm['root'][1])**2)**.5


def test_speaking_hand_follows_word_emphasis_instead_of_a_generic_sine():
    quiet = pose(gesture='explain', opening=.05, spread=.05)
    stressed = pose(gesture='explain', opening=.95, spread=.6)
    quiet_arm = min(quiet['arms'], key=arm_length)
    stressed_arm = min(stressed['arms'], key=arm_length)
    assert stressed_arm['end'][1] < quiet_arm['end'][1] - 8
    assert arm_length(stressed_arm) < film_motion.ARM + film_motion.FOREARM - 30


def test_relaxed_hands_stay_below_the_elbows_at_rest():
    for gesture in ('still', 'explain', 'nod', 'indicate_prop'):
        body = pose(gesture=gesture)
        for arm in body['arms']:
            # A relaxed arm hangs close to the hip with a small elbow bend.
            assert arm['end'][1] <= film_motion.GROUND - film_motion.REST_DROP + 22
            assert arm_length(arm) <= film_motion.ARM + film_motion.FOREARM
            if gesture == 'still':
                assert arm['end'][1] > arm['joint'][1]
                assert abs(arm['joint'][0]-arm['root'][0]) < 20


def test_speaking_and_listening_use_different_hand_gestures():
    speaking = pose(speaker=1, gesture='explain', partner=700, opening=.9, spread=.5)
    listening = pose(speaker=2, gesture='explain', partner=700, opening=.9, spread=.5)
    assert speaking['speaking'] and not listening['speaking']
    assert listening['reacting'] > 0
    assert [tuple(arm['end']) for arm in speaking['arms']] != [tuple(arm['end']) for arm in listening['arms']]
    # While listening the hands acknowledge the partner without swinging free.
    for arm in listening['arms']:
        assert abs(arm['end'][0]-400) <= film_motion.REST_SPREAD + 14


def test_held_prop_pins_the_grip_hand_while_the_free_arm_gestures():
    prop = dict(PROP, kind='book', id='PROP:school:arsip', x=520., y=544., radius=47.,
                owner='CHAR_001', state='held',
                contact=[dict(actor='CHAR_001', side=1, weight=1.)])
    held = pose(prop=prop, gesture='explain', opening=.9, spread=.5)
    grip = next(arm for arm in held['arms'] if arm['side'] == 1)
    free = next(arm for arm in held['arms'] if arm['side'] == -1)
    assert grip['attached'] and grip['target'] == pytest.approx(grip['end'])
    assert grip['end'][1] < prop['y'] - 2  # the object rises with the stressed word
    assert tuple(free['end']) != tuple(next(arm for arm in pose(gesture='still')['arms']
                                           if arm['side'] == -1)['end'])


def test_gesture_transition_is_smooth_and_deterministic():
    previous = None
    for step in range(51):
        beat = step / 50
        body = pose(gesture='explain', opening=.9, spread=.5, beat=beat, at=beat*.8)
        assert body == pose(gesture='explain', opening=.9, spread=.5, beat=beat, at=beat*.8)
        if previous:
            for before, after in zip(previous['arms'], body['arms'], strict=True):
                assert ((after['end'][0]-before['end'][0])**2
                        + (after['end'][1]-before['end'][1])**2)**.5 < 22
        previous = body


def test_bake_scene_carries_the_library_micro_motion_into_frames():
    stage = dict(
        actors=[actor(id='CHAR_001', speaker=1, from_x=400, to_x=400),
                actor(id='CHAR_002', speaker=2, from_x=700, to_x=700)],
        action='none', lead='CHAR_001', partner=None, hand_side=1,
        object=dict(PROP), setting='school', time_of_day='dusk', move='static')
    speech = [[1, .4, 0., .2]] * 30
    timings = [dict(start=0, end=30, speaker=1, delivery='natural', shot='auto')]
    shots = [dict(frame=0, lead='CHAR_001', camera='medium')]
    frames = film_motion.bake_scene(stage, speech, timings, shots, index=1)
    assert len(frames) == 30
    assert frames == film_motion.bake_scene(stage, speech, timings, shots, index=1)
    for frame in frames:
        for draw in frame['production_scene']['actors']:
            body = draw['body_pose']
            assert set(body) >= {'feet', 'arms', 'legs', 'tilt', 'offset', 'weight', 'speaking'}


def test_natural_elbow_never_folds_backwards_when_idle():
    from math import hypot
    stage = dict(actors=[dict(id='CHAR_001', speaker=1, shirt='#438d81', hair='#222222',
                              motion='idle', from_x=400, to_x=400)],
                 action='none', lead='CHAR_001', partner=None, hand_side=1,
                 object=dict(PROP), setting='school', time_of_day='dusk', move='static')
    speech = [[1, .4, 0., .2]] * 30
    timings = [dict(start=0, end=30, speaker=1, delivery='natural', shot='auto')]
    shots = [dict(frame=0, lead='CHAR_001', camera='medium')]
    frames = film_motion.bake_scene(stage, speech, timings, shots, index=1)
    checked = 0
    for row in frames[::3]:
        for actor in row['production_scene']['actors']:
            for arm in actor['body_pose']['arms']:
                if arm['attached']:
                    continue
                dx = arm['joint'][0] - arm['root'][0]
                dy = arm['joint'][1] - arm['root'][1]
                assert dx * arm["side"] >= film_motion.ARM * .12, (actor['actor'], arm['side'], dx)
                assert hypot(dx, dy) <= film_motion.ARM + 1
                assert hypot(arm['end'][0]-arm['joint'][0], arm['end'][1]-arm['joint'][1]) <= film_motion.FOREARM + 1
                checked += 1
    assert checked > 10


def test_sustained_line_keeps_visible_motion_after_the_emphasis_fades():
    stage = dict(actors=[actor(id='CHAR_001', speaker=1, from_x=400, to_x=400)],
                 action='none', lead='CHAR_001', partner=None, hand_side=1,
                 object=dict(PROP), setting='school', time_of_day='dusk', move='static')
    speech = [[1, .7, 0., .5]] * 180
    timings = [dict(start=0, end=180, speaker=1, delivery='natural', shot='auto')]
    shots = [dict(frame=0, lead='CHAR_001', camera='wide')]
    frames = film_motion.bake_scene(stage, speech, timings, shots, index=1)
    # The dramatic accent has faded by 92% of the turn; the tail must still move.
    tail = [row['production_scene']['actors'][0]['body_pose'] for row in frames[166:179]]
    hand_positions = [arm['end'][0] for pose in tail for arm in pose['arms']]
    assert max(hand_positions) - min(hand_positions) > 1.
    assert tail[0]['tilt'] != pytest.approx(tail[-1]['tilt'])
