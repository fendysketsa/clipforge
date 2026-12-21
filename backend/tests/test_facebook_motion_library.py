import math

import pytest

import facebook_motion_library as library


def test_registry_is_complete_and_categorised():
    names = library.available()
    assert {'idle', 'breathe', 'walk', 'run', 'wave', 'nod', 'shake_head', 'point',
            'talk', 'listen', 'laugh', 'turn_head', 'pick_up', 'hold_object'} <= set(names)
    for name in names:
        clip = library.motion(name)
        assert clip.name == name
        assert clip.category in library.CATEGORIES
        assert clip.keyframes[0].at == 0
        assert clip.keyframes[-1].at == pytest.approx(clip.duration)


def assert_pose_close(actual, expected):
    assert set(actual) == set(expected)
    for key in expected:
        a, b = actual[key], expected[key]
        if isinstance(b, tuple):
            assert a == pytest.approx(b)
        else:
            assert a == pytest.approx(b)


def test_every_clip_samples_its_own_keyframes():
    for name in library.available():
        clip = library.motion(name)
        assert_pose_close(clip.sample(0), clip.keyframes[0].pose)
        # A looping clip wraps its duration back to zero by design.
        expected = clip.sample(0) if clip.loop else clip.keyframes[-1].pose
        assert_pose_close(clip.sample(clip.duration), expected)


def test_loop_wraps_and_one_shot_clamps():
    walk = library.motion('walk')
    assert walk.loop
    assert walk.sample(walk.duration + 0.25) == walk.sample(0.25)
    nod = library.motion('nod')
    assert not nod.loop
    assert nod.sample(nod.duration + 10) == nod.sample(nod.duration)


def test_walk_alternates_feet_from_the_shared_rig_cycle():
    pose = library.sample('walk', 0.25)
    assert pose['left_foot'] == pytest.approx(-pose['right_foot'])
    assert pose['left_foot'] != 0


def test_blend_endpoints_and_midpoint():
    a = library.sample('idle', 0.8)['torso_y']
    b = library.sample('nod', 0.2)['head_pitch']
    assert library.blend('idle', 'nod', 0.0, 0.8)['torso_y'] == pytest.approx(a)
    assert library.blend('idle', 'nod', 1.0, 0.2)['head_pitch'] == pytest.approx(b)
    mixed = library.blend('idle', 'nod', 0.5, 0.2)
    assert mixed['head_pitch'] == pytest.approx(library.sample('nod', 0.2)['head_pitch'] / 2)


def test_sequence_offsets_each_segment():
    clip = library.sequence('wave', 'nod', name='greet')
    assert clip.duration == pytest.approx(library.motion('wave').duration + library.motion('nod').duration)
    assert clip.sample(0) == library.motion('wave').sample(0)
    offset = library.motion('wave').duration
    assert clip.sample(offset + 0.2) == library.motion('nod').sample(0.2)
    assert clip.name == 'greet'


def test_serialization_round_trip():
    for name in library.available():
        clip = library.motion(name)
        restored = library.MotionClip.from_dict(clip.to_dict())
        assert restored == clip
        assert restored.sample(0.37) == clip.sample(0.37)


def test_invalid_clips_are_rejected():
    good = library.Keyframe(at=0.0, pose={'head': 0.0})
    with pytest.raises(ValueError):
        library.MotionClip(name='x', category='gesture', duration=0, keyframes=(good,))
    with pytest.raises(ValueError):
        library.MotionClip(name='x', category='gesture', duration=1,
                           keyframes=(good, library.Keyframe(at=1.0, pose={'head': 1.0}, easing='bounce')))
    with pytest.raises(ValueError):
        library.MotionClip(name='x', category='gesture', duration=1,
                           keyframes=(library.Keyframe(at=0.5, pose={}), library.Keyframe(at=1.0, pose={})))
    with pytest.raises(ValueError):
        library.Keyframe(at=-1.0, pose={})
    with pytest.raises(ValueError):
        library.Keyframe(at=0.0, pose={'head': float('nan')})
    with pytest.raises(ValueError):
        library.Keyframe(at=0.0, pose={'head': 'up'})


def test_unknown_motion_reports_available_names():
    with pytest.raises(KeyError) as error:
        library.motion('dance')
    assert 'dance' in str(error.value)
    assert 'walk' in str(error.value)
    with pytest.raises(ValueError):
        library.available('nonsense')


def test_register_is_explicit_about_duplicates():
    clip = library.MotionClip(
        name='custom_nod', category='gesture', duration=1.0,
        keyframes=(library.Keyframe(at=0.0, pose={'head_pitch': 0.0}),
                   library.Keyframe(at=1.0, pose={'head_pitch': 5.0})),
    )
    try:
        library.register(clip)
        with pytest.raises(ValueError):
            library.register(clip)
        library.register(clip, replace=True)
        assert library.motion('custom_nod') is clip
    finally:
        library._REGISTRY.pop('custom_nod', None)


def test_samples_are_finite_numbers():
    for name in library.available():
        clip = library.motion(name)
        for step in range(13):
            t = clip.duration * step / 12
            for key, value in clip.sample(t).items():
                values = value if isinstance(value, tuple) else (value,)
                assert all(math.isfinite(v) for v in values), (name, key, t)
