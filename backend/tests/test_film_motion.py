"""Integration of the motion library into the 2D film performance solver."""
import pytest

import facebook_motion_library as library
import film_motion
from local_character_motion import walking_pose

PROP = dict(kind='none', id='', x=0., y=0., table_x=0., table_y=0., radius=0.,
            rotation=0., contact=[], owner='', state='supported')


def actor(**overrides):
    row = dict(id='CHAR_001', speaker=1, shirt='#c9d4ff', hair='curly',
               from_x=400, to_x=400, motion='observe')
    row.update(overrides)
    return row


def pose(*, at=.5, film_time=.5, motion='observe', speaker=1, expression='curious',
         movement=.5):
    return film_motion._pose(actor(motion=motion), 400, None, PROP, at, film_time,
                             movement, (speaker, .4, 0., .2), expression, .5, {}, .31)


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
