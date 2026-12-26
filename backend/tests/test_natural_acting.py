from math import acos, dist, pi

import numpy as np
import pytest

from animation_rig import Skeleton2D, Transform2D, default_rig, two_bone_ik
from cinematic.acting import Action, ActingTrack, Beat, Focus, blink_closure, spring, viseme_track
from cinematic.local_director import Beat as Shot, Settings
from cinematic.local_film import gesture_for, performance, scene_plan
from cinematic.local_director import preset


def test_blinks_and_spring_are_seekable_and_independent():
    times = [frame/60 for frame in range(60*60)]
    lids = [blink_closure('harun', t) for t in times]
    centers = [i for i, value in enumerate(lids) if value > .9 and (i == 0 or lids[i-1] <= .9)]
    periods = [(b-a)/60 for a, b in zip(centers, centers[1:])]
    assert 10 <= len(centers) <= 25 and max(periods)-min(periods) > 1.
    assert [blink_closure('harun', t) for t in reversed(times)] == lids[::-1]
    assert any(blink_closure('nisa', times[index]) < .1 for index in centers)
    assert spring(0) == 0 and spring(1) == pytest.approx(1, abs=1e-4)


def test_acting_state_intention_reaction_and_object_focus():
    lines = [Beat('A', 1., 2., 'surprised', 'ask'), Beat('B', 2.45, 3.05, 'warm', 'answer')]
    gaze = [Focus('B', 'phone', 1.15, 1.58)]
    speaker, listener = ActingTrack('A', 'B', lines, gaze), ActingTrack('B', 'A', lines, gaze)
    assert speaker.at(.82).state == 'preparing'
    assert speaker.at(1.1).intention == 'ask'
    assert listener.at(1.1).state == 'listening'
    assert listener.at(1.5).reaction > .2 and listener.at(1.5).target == 'phone'
    assert listener.at(2.15).state == 'reacting'
    assert listener.at(2.56).state == 'speaking' and listener.at(2.56).target == 'A'
    cue = Action(1., 1.1, 1.2, 1.6, 1.8, 2., 2.2)
    assert cue.phase(1.4) == 'approach' and cue.phase(2.07) == 'release'
    assert cue.weight(1.6) == 1 and cue.weight(2.) == 0
    with pytest.raises(ValueError):
        Action(1., 1., 1.2, 1.6, 1.8, 2., 2.2)


def test_fk_skinning_and_ik_constraints():
    skeleton = Skeleton2D(default_rig('A'), {'chest': (-pi/2, pi/2)})
    bind = skeleton.forward({'shoulder_l': Transform2D(3, -2)})
    pose = skeleton.forward({'root': Transform2D(10, 5), 'chest': Transform2D(angle=pi),
                             'shoulder_l': Transform2D(3, -2)})
    assert pose['shoulder_l'].point((0., 0.)) == pytest.approx((12., 8.))
    weighted = [((3., -2.), [('root', .5), ('shoulder_l', .5)])]
    (vertex,) = skeleton.deform(weighted, bind, pose)
    assert vertex == pytest.approx((12.5, 5.5))
    for target in ((0., 0.), (9., -4.), (100., 0.)):
        joint, end = two_bone_ik((0., 0.), target, 6., 5., hinge=(.30, 2.25))
        assert dist((0, 0), joint) == pytest.approx(6)
        assert dist(joint, end) == pytest.approx(5)
        angle = acos((dist((0., 0.), end)**2 - 36 - 25)/60)
        assert .299 <= angle <= 2.251


def test_visemes_leave_internal_pcm_pause_and_other_actor_closed():
    rate, fps = 48000, 24
    at = np.arange(rate * 2)/rate
    pcm = np.sin(800*at) * (
        ((at > .25) & (at < .68)) | ((at > 1.03) & (at < 1.48))
    ) * .23
    track = viseme_track(pcm, rate, fps, [
        dict(actor='A', start=.2, end=1.5, text='Mau kopi?'),
        dict(actor='B', start=1.54, end=1.82, text='Ya.'),
    ])
    assert (track['A'][17:23] == 0.).all() and (track['B'] == 0.).all()
    assert (track['A'][:, 1] > .34).any() and (track['A'][:, 2] > .35).any()
    assert track['A'][2, 0] == track['A'][45, 0] == 0.


def test_manual_context_reaches_studio_limbs_and_camera():
    options = Settings(idea='Dua warga menunjuk ke arah temannya', director='manual')
    default = preset(options)
    shot = Shot(title='Menunjuk', action='Raka menoleh dan menunjuk.',
                camera='extreme_close', move='rack_focus', lead=1)
    direction = default.model_copy(update={'beats': (*default.beats[:2], shot, default.beats[-1])})
    plan = scene_plan(options, direction)
    frame_data, _, _, _ = performance(options, direction, plan)
    assert gesture_for('Nara mengangkat bahu.', 'wave') == 'shrug'
    assert gesture_for('Nara menyimak.', 'wave') == 'listen'
    segment = plan['shots'][2]
    first = frame_data[segment['source_start']]['production_scene']
    assert first['direction_frame']['camera'] == 'extreme_close'
    assert first['direction_frame']['move'] == 'rack_focus'
    assert any(limb.get('point', 0) > .85
               for frame in frame_data
               for limb in frame['production_scene']['actors'][0]['body_pose']['arms'])


def test_studio_handshake_has_two_synchronized_and_reachable_hands():
    options = Settings(idea='Raka dan Nara bersalaman', director='manual')
    default = preset(options)
    beat = Shot(title='Jabat tangan', action='Kedua tokoh berjabat tangan setelah berhenti.',
                camera='two_shot', move='hold', lead=1)
    direction = default.model_copy(update={'beats': (*default.beats[:2], beat, default.beats[-1])})
    frames, _, report, _ = performance(options, direction, scene_plan(options, direction))
    assert report['handshake_frames'] > 5
    for frame in frames:
        gripping = [arm['end'] for actor in frame['production_scene']['actors']
                    for arm in actor['body_pose']['arms'] if arm.get('handshake', 0) >= .999]
        if gripping:
            assert len(gripping) == 2 and dist(*gripping) < .2
