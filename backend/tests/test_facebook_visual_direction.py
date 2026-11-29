"""The authoring model chooses time, setting and character looks as safe data."""
import json
import pathlib

import facebook_stories as stories


def test_fallback_visual_is_inferred_from_script_keywords():
    visual = stories.infer_visual('hantu di hutan pada malam hari', 'horor_lucu')
    assert visual['time_of_day'] == 'night'
    assert visual['setting'] == 'forest'
    assert visual['mood'] == 'funny'
    assert visual['basis'] == 'keyword_fallback'
    day = stories.infer_visual('anak jujur di kantin sekolah')
    assert day['time_of_day'] == 'day' and day['setting'] in {'school', 'canteen'}


def test_unknown_model_values_fall_back_to_safe_enums():
    value = stories.clean_visual({'time_of_day': 'midnight', 'setting': '<script>',
                                  'mood': 'dangerous'})
    assert value['time_of_day'] == 'day' and value['setting'] == 'neutral'
    assert value['mood'] == 'calm' and value['basis'] == 'model'
    looks = stories.clean_characters([{'hair': 'wild', 'expression': 'wide', 'accessory': 'scarf'},
                                      {'hair': '<img>', 'expression': 'evil', 'accessory': 'gun'}])
    assert looks[0] == {'hair': 'wild', 'expression': 'wide', 'accessory': 'scarf'}
    assert looks[1] == {'hair': 'neat', 'expression': 'calm', 'accessory': 'none'}


def test_process_topics_request_a_grounded_simulation():
    visual = stories.infer_visual('cara kerja mesin penggilingan gabah jadi beras')
    assert visual['simulation'] is True
    board = stories.clean_storyboard([], visual)
    assert [shot['focus'] for shot in board] == ['input', 'mechanism', 'mechanism', 'output']
    assert all(shot['prop'] == 'none' for shot in board)
    assert stories.infer_visual('anak jujur mengembalikan uang kembalian')['simulation'] is False


def test_renderer_has_a_process_simulation_path():
    source = (pathlib.Path(stories.__file__).parent / 'motlab' / 'story-scene.mjs').read_text()
    assert 'function simulationScene(' in source
    assert 'model.visual_scene.simulation' in source
    assert 'highlightRing(' in source and 'function arrow(' in source
    assert 'SIMULASI · ' in source


def test_author_model_supplies_visual_and_character_looks(monkeypatch):
    plan = stories.plan('visual-seed', 'reel', 'orang gila di pasar bikin warga bingung',
                        style='mitos_fakta')
    raw = dict(
        title='Contoh cerita di pasar',
        narration=[stage['text'] for stage in plan['stages']],
        panels=[{key: row[key] for key in ('label', 'caption', 'icon')}
                for row in plan['story']['panels']],
        caption='Cerita contoh tentang orang yang berperilaku aneh di pasar.',
        visual_scene=dict(time_of_day='dusk', setting='street', mood='funny'),
        characters=[dict(hair='wild', expression='wide', accessory='scarf')],
        breakdown='Contoh cerita tentang orang yang berperilaku aneh di pasar.',
        storyboard=[
            dict(role='hook', time_of_day='dusk', setting='street', mood='funny', camera='close', prop='sign'),
            dict(role='context', time_of_day='dusk', setting='street', mood='funny', camera='medium', prop='cup'),
            dict(role='turn', time_of_day='dusk', setting='street', mood='tense', camera='wide', prop='phone'),
            dict(role='payoff', time_of_day='dusk', setting='street', mood='funny', camera='medium', prop='coin'),
        ],
    )
    monkeypatch.setattr(stories, 'chat_completion', lambda *a, **k: json.dumps(raw))
    monkeypatch.setattr(stories, 'extract_json', json.loads)
    value = stories.author(plan, config=dict(base_url='http://local', model='test'))
    assert value['story']['visual_scene']['time_of_day'] == 'dusk'
    assert value['story']['visual_scene']['setting'] == 'street'
    assert value['story']['visual_scene']['basis'] == 'model'
    assert value['story']['characters'][0]['hair'] == 'wild'
    assert value['story']['characters'][0]['expression'] == 'wide'
    assert value['story']['breakdown'].startswith('Contoh cerita')
    assert [shot['role'] for shot in value['story']['storyboard']] == list(stories.VISUAL_SHOT_ROLES)
    assert value['story']['storyboard'][0]['camera'] == 'close'
    assert value['story']['storyboard'][0]['prop'] == 'sign'
    stories.verify_plan(value)


def test_scene_model_carries_visual_direction_into_frames():
    plan = stories.plan('visual-frame', 'reel', 'pocong minta koin ke pak RT saat ronda malam',
                        style='horor_lucu')
    plan['story']['characters'] = [dict(hair='wild', expression='wide', accessory='shroud')]
    for index, stage in enumerate(plan['stages']):
        stage.update(start=index * 8.0, end=(index + 1) * 8.0)
    frame = stories.scene(plan, 9.0)
    assert frame['visual_scene']['time_of_day'] == 'night'
    assert frame['visual_scene']['setting'] == 'street'
    assert frame['characters'][0]['hair'] == 'wild'
    assert frame['breakdown'] == ''
    assert len(frame['shot']['role']) > 0
    assert frame['shot']['time_of_day'] == 'night'


def test_renderer_draws_ai_chosen_time_and_looks():
    source = (pathlib.Path(stories.__file__).parent / 'motlab' / 'story-scene.mjs').read_text()
    assert 'function sceneBackdrop(' in source and 'function lookFrom(' in source
    assert 'hairStyle' in source and "hs==='wild'" in source
    assert "expr==='wide'" in source and 'model.characters' in source
    assert 'model.shot' in source and 'cameraZoom' in source
    assert "kind==='lamp'" in source and "kind==='sign'" in source
