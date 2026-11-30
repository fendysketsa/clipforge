import math

import pytest
from pydantic import ValidationError

from cinematic.director import author_storyboard, detect_action
from cinematic.qc import validate
from cinematic.rig import joints, pose_at
from cinematic.render import render_frame
from cinematic.schema import ActionKeyframe, Scene, Storyboard


def topic_storyboard(topic='Anak jatuh dari sepeda lalu dibantu orang lain'):
    storyboard, _ = author_storyboard(topic, use_llm=False)
    return storyboard


def test_schema_requires_every_cinematic_field():
    storyboard = topic_storyboard()
    data = storyboard.model_dump()
    scene = data['scenes'][0]
    required = {'scene_id', 'duration', 'location', 'environment', 'characters',
                'character_reference', 'character_emotion', 'facial_expression',
                'body_action', 'object_interaction', 'camera_angle', 'camera_movement',
                'lighting', 'visual_style', 'image_prompt', 'negative_prompt',
                'motion_prompt', 'narration', 'dialogue', 'sound_effects',
                'background_music', 'transition', 'continuity_state', 'action_keyframes'}
    assert required <= set(scene)
    with pytest.raises(ValidationError):
        Scene(**{key: value for key, value in scene.items() if key != 'object_interaction'})


def test_topic_understanding_produces_canonical_help_arc():
    storyboard = topic_storyboard()
    actions = [[frame.action for frame in scene.action_keyframes] for scene in storyboard.scenes]
    assert any('pedal' in row for row in actions)
    assert any('fall' in row or 'land' in row for row in actions)
    assert any('kneel' in row or 'stand' in row for row in actions)
    assert any('emotional' in row for row in actions)
    assert len({scene.camera_angle for scene in storyboard.scenes}) >= 2
    assert len({scene.camera_movement for scene in storyboard.scenes}) >= 2


def test_action_detection_is_semantic_not_keyword_collision():
    assert detect_action('anak berjalan ke taman') == 'walk'
    assert detect_action('anak mengayuh sepeda') == 'pedal'
    assert detect_action('sepeda oleng kehilangan keseimbangan') == 'lose_balance'
    assert detect_action('anak jatuh ke tanah') == 'fall'
    assert detect_action('penolong membantu anak berdiri') == 'help_stand'


def test_rig_is_articulated_and_keyframes_interpolate():
    frames = [ActionKeyframe(at=0.0, action='ride'),
              ActionKeyframe(at=0.5, action='fall'),
              ActionKeyframe(at=1.0, action='land')]
    first, middle, last = (pose_at(frames, value) for value in (0.0, 0.5, 1.0))
    assert 'pedal' in first['_action'] or 'ride' in first['_action']
    assert middle['_action'] == 'fall' and last['_action'] == 'land'
    assert first['legL'] != middle['legL'] != last['legL']
    assert first['mouth'] != last['mouth']
    skeleton = joints(last)
    assert skeleton['foot_l'] != skeleton['foot_r']
    assert all(math.isfinite(value) for pair in skeleton.values() for value in pair)


def test_qc_blocks_critical_failures_even_with_high_score():
    storyboard = topic_storyboard()
    report = validate(storyboard)
    assert report.passed and report.score >= 85
    storyboard.scenes[1].continuity_state = storyboard.scenes[0].continuity_state
    broken = validate(storyboard)
    assert not broken.passed and 'Continuity state tidak unik atau urutan adegan rusak' in broken.critical
    storyboard.scenes[1].action_keyframes = [ActionKeyframe(at=0.0, action='idle'),
                                             ActionKeyframe(at=1.0, action='idle')]
    static = validate(storyboard)
    assert not static.passed and any('statis' in item for item in static.critical)


def test_renderer_draws_a_real_frame_with_caption_scrim():
    storyboard = topic_storyboard()
    scene = storyboard.scenes[2]
    image = render_frame(storyboard, scene, 0.5)
    assert image.size == (1080, 1920)
    dark_bottom = sum(1 for y in range(1560, 1830, 20) for x in range(0, 1080, 40)
                      if sum(image.getpixel((x, y))) < 150)
    assert dark_bottom > 100  # subtitle scrim, not a bare slide
    assert len(image.getcolors(maxcolors=2_000_000)) > 100
