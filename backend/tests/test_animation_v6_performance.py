from pathlib import Path

from PIL import Image
import pytest

from cinematic.v6_performance import sample_face
from cinematic.v6_rig import CharacterRig, Kit
from cinematic.v6_schema import Settings, Story
from cinematic.v6_world import compile_story, sample

DEMO = Path(__file__).resolve().parents[2] / 'productions' / 'v6-demos'


def test_tracks_dialogue_listener_and_blinks_on_scene_clock():
    options = Settings.model_validate_json((DEMO/'bisik-cahaya.json').read_bytes())
    scene, = compile_story(options.story, options)['scenes']

    def take(actor, frame):
        state, positions = sample(scene, frame)
        return sample_face(scene, state, positions, actor, frame, 24, 8)

    line, = scene['dialogue']
    assert take('jati',line['start']-1)['mouth_open'] == take('jati',line['end'])['mouth_open'] == 0
    mouth = [take('jati',frame)['mouth_open'] for frame in range(line['start'],line['end'])]
    assert max(mouth) > .6 and min(mouth) < .2
    assert all(take('suri',frame)['mouth_open'] == 0 for frame in range(line['start'],line['end']))
    assert take('suri',line['start']+1)['listen'] == 0
    assert take('suri',line['start']+9)['listen'] > .4
    assert take('suri',line['start']+9)['gaze_x'] < 0
    assert max(take('jati',frame)['blink'] for frame in range(scene['frames'])) > .75
    assert take('jati',113) == take('jati',113)


def test_authored_eyelids_gaze_and_mouth_actually_change_artwork():
    kit = Kit.model_validate_json((DEMO/'character-kits/jati.json').read_bytes())
    rig = CharacterRig(kit)
    rig.validate_overlaps()
    for view, channels in rig.performance_channels.items():
        assert {'blink','gaze_x','gaze_y','mouth_open','mouth_round','mouth_spread'} <= channels
        world = rig.world({})

        def render(performance):
            canvas = Image.new('RGBA',(250,270))
            rig.draw(canvas, view, world, (120,245), 1.45, performance)
            return canvas

        neutral, eyelid, mouth = (render(cue) for cue in ({}, {'blink':1}, {'mouth_open':.86,'mouth_round':.74}))
        for changed in (eyelid, mouth):
            assert neutral.getbbox() == changed.getbbox()
            assert neutral.tobytes() != changed.tobytes()


def test_human_weight_shift_keeps_the_support_foot_planted():
    kit = Kit.model_validate_json((DEMO/'character-kits/jati.json').read_bytes())
    rig = CharacterRig(kit)
    distance = 38
    stance = []
    for phase in (.12,.19,.25):
        pose = rig.motions_at(12, 24, 'standing', (), ('walk', distance, 0, phase))
        foot = pose['foot']
        stance.append((foot.x+phase*distance, foot.y, foot.angle))
        assert pose['root'].y > rig.rest_world['root'].y
        assert pose['foot'].angle == pytest.approx(0,abs=1e-7)
    expected = rig.rest_world['foot']
    for contact in stance:
        assert contact == pytest.approx((expected.x,expected.y,expected.angle))
    swinging = rig.motions_at(19, 24, 'standing', (), ('walk', distance, 0, .81))
    assert swinging['foot'].y < expected.y-4


def test_emotion_continues_after_unsupported_motion_and_location_cut():
    options = Settings.model_validate_json((DEMO/'bisik-cahaya.json').read_bytes())
    story = options.story.model_dump(mode='json')
    scene = story['scenes'][0]
    scene['actions'].append(dict(id='merasakan',actor='jati',kind='hesitate',emotion='cemas',start=6.5,end=6.7))
    story['scenes'].append(dict(id='same_room',title='Hening',location=scene['location'],purpose='Tahan rasa ragu.',
                                seconds=1,actors=['jati'],shots=[dict(id='hold',framing='close',purpose='Lihat alis.')]))
    plan = compile_story(Story.model_validate(story),options.model_copy(update={'max_seconds':8}))
    second = plan['scenes'][1]
    state, positions = sample(second,0)
    assert state['actors']['jati']['emotion'] == 'cemas'
    assert sample_face(second,state,positions,'jati',0,24,5)['brow'] == pytest.approx(-.32)
