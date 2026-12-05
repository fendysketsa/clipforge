from copy import deepcopy
import json

from PIL import Image
import pytest

from cinematic_identity import CharacterLock, edit_request
import cinematic_direction as direction


CAST = [dict(id='CHAR_001', name='Raka', appearance='Short black hair, white uniform.'),
        dict(id='CHAR_002', name='Ibu', appearance='Black hair in low bun, indigo blouse.')]


def test_cast_masters_are_immutable_and_survive_resume(tmp_path):
    lock = CharacterLock(tmp_path, CAST, 'Warm tactile 3D.', 'Wooden home.')
    boy = tmp_path/'SHOT_001.png'; Image.new('RGB', (576, 1024), 'teal').save(boy)
    assert lock.conditioning(['CHAR_001'], 'SHOT_001') is None
    lock.establish(['CHAR_001'], boy)
    resumed = CharacterLock(tmp_path, CAST, 'Warm tactile 3D.', 'Wooden home.')
    assert resumed.conditioning(['CHAR_001'], 'SHOT_001') is None  # No self reference/cache churn.
    assert resumed.conditioning(['CHAR_001'], 'SHOT_002') == boy
    changed = deepcopy(CAST); changed[0]['appearance'] = 'Different red uniform.'
    with pytest.raises(ValueError, match='lock berubah'):
        CharacterLock(tmp_path, changed, 'Warm tactile 3D.', 'Wooden home.')
    Image.new('RGB', (576, 1024), 'red').save(boy)
    with pytest.raises(ValueError, match='Master karakter berubah'):
        CharacterLock(tmp_path, CAST, 'Warm tactile 3D.', 'Wooden home.')


def test_multi_character_conditioning_includes_all_visible_masters(tmp_path):
    lock = CharacterLock(tmp_path, CAST, 'Warm tactile 3D.', 'Wooden home.')
    for i, color in enumerate(('red', 'blue')):
        path = tmp_path/f'SHOT_{i+1:03}.png'; Image.new('RGB', (576, 1024), color).save(path)
        lock.establish([CAST[i]['id']], path)
    combined = lock.conditioning(['CHAR_001', 'CHAR_002'], 'SHOT_003')
    with Image.open(combined) as image:
        assert image.getpixel((256, 256)) == (255, 0, 0)
        assert image.getpixel((768, 256)) == (0, 0, 255)
    body, content_type = edit_request('One boy hugs his mother.', combined, 42, '9:16', 'collage')
    assert 'multipart/form-data' in content_type
    assert b'name="image[]"' in body and b'\x89PNG' in body
    assert b'"seed":42' in body and b'never a reference sheet' in body


def performance():
    return dict(objective='Reveal the oversized sleeve.', emotion='Embarrassed.', action='Tug sleeve once.',
                initial_pose='Boy holds sleeve.', final_pose='Boy lowers gaze.', object_interaction='Hand grips fabric.',
                environment_motion='Curtain sways softly.', lighting='Warm window, fixed exposure and white balance.',
                sound_effects='Soft fabric rustle.', transition='cut')


def test_director_requires_complete_action_and_consistent_scene_light():
    shot = dict(camera='push_in', motion_prompt='The same boy tugs his oversized white sleeve.', performance=performance())
    scene = dict(shots=[shot, deepcopy(shot)])
    direction.validate_scene(scene)
    assert 'dolly-in' in direction.motion_prompt(shot)
    assert 'initial pose: Boy holds sleeve' in direction.motion_prompt(shot)
    scene['shots'][1]['performance']['lighting'] = 'Purple night with hard blue light.'
    with pytest.raises(ValueError, match='Pencahayaan'):
        direction.validate_scene(scene)
    scene['shots'] = [shot]
    shot['performance']['transition'] = 'crossfade'
    with pytest.raises(ValueError, match='crossfade'):
        direction.validate_scene(scene)
