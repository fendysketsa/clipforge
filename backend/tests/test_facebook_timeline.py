"""Multi-track timeline: independent editing, per-frame resolve, conflicts, manifest."""
import json

import pytest

import facebook_film as film
import facebook_timeline as tracks
import film_motion
import scripted_story_2d as story


def sample():
    plan = tracks.create(fps=60, duration=6.0,
                         actors=['CHAR_001', 'CHAR_002'], objects=['PROP:book'])
    camera = tracks.add_track(plan, 'camera')
    background = tracks.add_track(plan, 'background')
    actor = tracks.add_track(plan, 'character', actor='CHAR_001')
    tracks.add_event(plan, camera['id'], 0.0, 2.0, 'push_in', payload=dict(shot_id=0))
    tracks.add_event(plan, camera['id'], 2.0, 4.0, 'pan_left', payload=dict(shot_id=1))
    tracks.add_event(plan, background['id'], 0.0, 6.0, 'still', payload=dict(layer='sky'))
    tracks.add_event(plan, actor['id'], 0.0, 3.0, 'walk',
                     payload=dict(from_x=400, to_x=520, motion='walk'))
    return plan


def test_track_edits_are_independent_and_keep_time_order():
    plan = sample()
    camera = tracks.track(plan, 'camera')
    background = tracks.track(plan, 'background')
    before_camera = json.loads(json.dumps(camera['events']))

    event = tracks.event(plan, 'background', background['events'][0]['id'])
    tracks.trim_event(plan, 'background', event['id'], end=5.0)
    tracks.move_event(plan, 'background', event['id'], start=1.0)
    assert background['events'][0]['start'] == 1.0 and background['events'][0]['end'] == 5.0
    assert camera['events'] == before_camera

    added = tracks.add_event(plan, 'background', 5.0, 6.0, 'fade', easing='ease_out')
    assert [item['id'] for item in background['events']] == [event['id'], added['id']]
    tracks.remove_event(plan, 'background', added['id'])
    assert len(background['events']) == 1
    assert len(tracks.tracks(plan)) == 3


def test_resolve_returns_the_combined_state_per_track_per_frame():
    plan = tracks.create(fps=60, duration=4.0)
    light = tracks.add_track(plan, 'lighting')
    tracks.add_event(plan, light['id'], 1.0, 3.0, 'fade', easing='ease_in_out',
                     payload={'from': dict(intensity=0.0), 'to': dict(intensity=1.0)})

    assert tracks.resolve(plan, 0.0)['lighting']['active'] is False
    start = tracks.resolve(plan, 1.0)['lighting']
    middle = tracks.resolve(plan, 2.0)['lighting']
    assert start['progress'] == 0 and start['state']['value'] == {'intensity': 0.0}
    assert middle['progress'] == pytest.approx(.5)
    assert middle['eased'] == pytest.approx(.5)
    assert middle['state']['value']['intensity'] == pytest.approx(.5)
    # Half-open: the event is gone exactly at its end.
    assert tracks.resolve(plan, 3.0)['lighting']['active'] is False
    assert tracks.resolve(plan, 2.0) == tracks.resolve(plan, 2.0)
    assert tracks.state_at(plan, 2.0, 'lighting')['event'] == middle['event']


def test_events_in_one_track_cannot_overlap_or_run_backwards():
    plan = tracks.create(fps=30, duration=5.0)
    row = tracks.add_track(plan, 'facial')
    tracks.add_event(plan, row['id'], 0.0, 2.0, 'smile')
    with pytest.raises(ValueError, match='bertumpuk'):
        tracks.add_event(plan, row['id'], 1.0, 3.0, 'blink')
    # Touching boundaries are allowed; the tracks are half-open.
    tracks.add_event(plan, row['id'], 2.0, 4.0, 'blink')
    with pytest.raises(ValueError, match='awal < akhir'):
        tracks.add_event(plan, row['id'], 4.5, 4.5, 'hold')
    with pytest.raises(ValueError, match='melewati durasi'):
        tracks.add_event(plan, row['id'], 4.0, 5.5, 'hold')
    with pytest.raises(ValueError, match='bertumpuk'):
        tracks.trim_event(plan, row['id'], 'EVT_001', end=2.5)
    reversed_events = dict(plan, tracks=[dict(row, events=list(reversed(row['events'])))])
    with pytest.raises(ValueError, match='berurutan'):
        tracks.validate(reversed_events)


def test_references_must_resolve_to_actors_objects_and_tracks():
    plan = tracks.create(fps=30, duration=3.0, actors=['CHAR_001'], objects=['PROP:book'])
    row = tracks.add_track(plan, 'dialogue')
    tracks.add_event(plan, row['id'], 0.0, 1.0, 'speak',
                     payload=dict(speaker='CHAR_001', object='PROP:book', addressee='NARRATOR'))
    with pytest.raises(ValueError, match='aktor'):
        tracks.add_event(plan, row['id'], 1.0, 2.0, 'speak', payload=dict(speaker='CHAR_999'))
    with pytest.raises(ValueError, match='objek'):
        tracks.add_event(plan, row['id'], 1.0, 2.0, 'speak', payload=dict(object='PROP:missing'))
    with pytest.raises(ValueError, match='track'):
        tracks.add_event(plan, row['id'], 1.0, 2.0, 'cut', payload=dict(target_track='missing'))
    other = tracks.add_track(plan, 'subtitle')
    tracks.add_event(plan, row['id'], 1.0, 2.0, 'cut', payload=dict(target_track=other['id']))


def test_cross_track_conflicts_are_reported():
    plan = tracks.create(fps=30, duration=4.0)
    dialogue = tracks.add_track(plan, 'dialogue')
    narration = tracks.add_track(plan, 'narration')
    tracks.add_event(plan, dialogue['id'], 0.0, 2.0, 'speak')
    tracks.add_event(plan, narration['id'], 1.0, 3.0, 'narrate')
    issues = tracks.conflicts(plan)
    assert issues and issues[0]['code'] == 'overlap'
    assert set(issues[0]['tracks']) == {'dialogue', 'narration'}
    with pytest.raises(ValueError, match='konflik antar-track'):
        tracks.validate(plan)
    # Editing one track clears the conflict without touching the other event.
    tracks.trim_event(plan, 'dialogue', 'EVT_001', end=1.0)
    assert tracks.conflicts(plan) == []
    assert tracks.validate(plan)

    doubled = tracks.create(fps=30, duration=2.0)
    first = tracks.add_track(doubled, 'camera')
    second = tracks.add_track(doubled, 'camera')
    tracks.add_event(doubled, first['id'], 0.0, 1.0, 'push_in')
    tracks.add_event(doubled, second['id'], .5, 1.5, 'pan_left')
    assert any(issue['code'] == 'overlap' for issue in tracks.conflicts(doubled))
    with pytest.raises(ValueError, match='konflik'):
        tracks.validate(doubled)


def test_manifest_round_trip_rejects_tampering():
    plan = sample()
    payload = tracks.manifest(plan)
    assert payload['section'] == 'timeline' and payload['version'] == tracks.VERSION
    restored = tracks.restore(json.loads(json.dumps(payload)))
    assert restored == tracks.validate(plan)
    assert tracks.loads(tracks.dumps(plan)) == restored
    assert tracks.restore(None) is None

    tampered = json.loads(json.dumps(payload))
    tampered['timeline']['tracks'][0]['events'][0]['action'] = 'pull_out'
    with pytest.raises(ValueError, match='digest'):
        tracks.restore(tampered)
    broken = json.loads(json.dumps(payload))
    broken['timeline']['tracks'][0]['events'][1]['start'] = .5  # overlaps the first
    with pytest.raises(ValueError, match='berurutan'):
        tracks.restore(broken)
    with pytest.raises(ValueError, match='manifest'):
        tracks.restore(dict(payload, section='storyboard'))


def stage_fixture():
    def actor(identifier, speaker, x):
        return dict(id=identifier, speaker=speaker, shirt='#c9d4ff', portrait=3,
                    from_x=x, to_x=x, motion='observe', name=identifier)
    prop = dict(kind='book', id='PROP:school:arsip', x=520., y=546., table_x=520.,
                table_y=558., radius=47., rotation=0., contact=[], owner='', state='supported')
    return dict(actors=[actor('CHAR_001', 1, 400), actor('CHAR_002', 2, 700)],
                action='pick_up', lead='CHAR_001', partner=dict(id='CHAR_002'),
                hand_side=1, object=prop, setting='school', time_of_day='dusk', move='push_in')


def test_film_motion_bakes_through_the_timeline_without_changing_frames():
    stage = stage_fixture()
    speech = [[1, .4, 0., .2]] * 40 + [[2, .5, 0., .1]] * 40 + [[0, 0, 0, 0]] * 10
    timings = [dict(start=0, end=40, speaker=1, delivery='natural', shot='auto'),
               dict(start=40, end=80, speaker=2, delivery='firm', shot='reaction')]
    shots = [dict(frame=0, lead='CHAR_001', camera='wide'),
             dict(frame=40, lead='CHAR_002', camera='close')]
    plan = film_motion.scene_timeline(stage, speech, timings, shots, index=1)
    assert tracks.restore(tracks.manifest(plan)) == plan
    assert {row['kind'] for row in tracks.tracks(plan)} >= {'camera', 'dialogue', 'character', 'props'}
    first = tracks.resolve(plan, 0.0)
    assert first['camera']['state']['shot_id'] == 0
    assert first['dialogue']['state']['speaker'] == 'CHAR_001'
    later = tracks.resolve(plan, 40/film_motion.ANIMATION_FPS)
    assert later['camera']['state']['shot_id'] == 1
    assert later['dialogue']['state']['speaker'] == 'CHAR_002'

    with_timeline = film_motion.bake_scene(stage, speech, timings, shots, index=1, timeline=plan)
    without = film_motion.bake_scene(stage, speech, timings, shots, index=1)
    assert with_timeline == without
    assert film_motion.inspect_world(with_timeline, speech)['samples'] == len(speech)


def test_scripted_project_manifest_stores_the_scene_timeline(tmp_path):
    plan = tracks.create(fps=60, duration=1.0)
    row = tracks.add_track(plan, 'subtitle')
    tracks.add_event(plan, row['id'], 0.0, .5, 'caption', payload=dict(text='Halo.'))
    frames = [dict(production_scene=dict(scene_id='SCENE_001', actors=[], object={},
                                        direction_frame=dict(shot_id=0, camera='wide')))]
    story.write_project(tmp_path/'scene-01', frames, 'Judul', (1600, 900), 0.0,
                        timeline=tracks.manifest(plan))
    payload = json.loads((tmp_path/'scene-01'/'film.json').read_text())
    assert payload['timeline'] == tracks.manifest(plan)
    assert payload['frames'] == frames
    assert tracks.restore(payload['timeline']) == plan


def shot_fixture():
    return [
        dict(shot_id='SHOT_001', scene_id='SCENE_001', start_frame=0, end_frame=30,
             camera='push_in', framing='wide', characters=['CHAR_001'], speaker='CHAR_001',
             delivery='natural', addressee='CHAR_002', lead='CHAR_001', transition='cut',
             blocking=[dict(character='CHAR_001', position='center_left')],
             performance=dict(lighting='warm window light', sfx='footsteps')),
        dict(shot_id='SHOT_002', scene_id='SCENE_001', start_frame=30, end_frame=60,
             camera='close', framing='close', characters=['CHAR_002'], speaker='CHAR_002',
             delivery='firm', addressee='CHAR_001', lead='CHAR_002', transition='match_cut',
             blocking=[dict(character='CHAR_002', position='right')],
             performance=dict(lighting='warm window light', sfx='fabric rustle')),
        dict(shot_id='SHOT_003', scene_id='SCENE_002', start_frame=60, end_frame=90,
             camera='hold', framing='medium', characters=[], speaker='NARRATOR',
             delivery='neutral', transition='cut',
             performance=dict(lighting='moonlight')),
    ]


def test_facebook_film_resolves_each_shot_through_its_multitrack_timeline():
    shots = shot_fixture()
    plan = film.shot_timeline(shots)
    assert tracks.restore(tracks.manifest(plan)) == plan
    kinds = {row['kind'] for row in tracks.tracks(plan)}
    assert {'camera', 'dialogue', 'narration', 'lighting', 'sfx', 'transition', 'character'} <= kinds
    for shot in shots:
        midpoint = (shot['start_frame'] + shot['end_frame'])/(2*film.FPS)
        camera = tracks.resolve(plan, midpoint)['camera']
        assert camera['active'] and camera['state']['shot_id'] == shot['shot_id']
        assert camera['action'] == shot['camera']
        resolved = film.resolved_shot(plan, shot)
        assert resolved['camera'] == shot['camera']
        if shot.get('speaker'):
            kind = 'narration' if shot['speaker'] == 'NARRATOR' else 'dialogue'
            assert tracks.resolve(plan, midpoint)[kind]['state']['speaker'] == shot['speaker']

    edited = tracks.restore(tracks.manifest(plan))
    tracks.trim_event(edited, 'camera', 'EVT_001', end=10/film.FPS)
    with pytest.raises(ValueError, match='tidak sinkron'):
        film.resolved_shot(edited, shots[0])
