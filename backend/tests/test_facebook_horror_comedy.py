"""Light horror-comedy story lane: Pocong, Pak RT and the night watch.

The characters are renderer data, not prose claims. The lane stays playful,
never asks for third-party media and never presents fiction as a real event.
"""
import json

import pytest

import facebook_motlab as renderer
import facebook_originals as originals
import facebook_stories as stories


# Historical plans remain readable, but this cast is no longer selectable.
HORROR = [dict(text='pocong minta koin ke pak RT saat ronda malam', style='horor_lucu')]


def test_horror_comedy_style_is_a_registered_first_class_style():
    assert 'horor_lucu' in stories.STYLES
    spec = stories.STYLES['horor_lucu']
    assert spec['layout'] in {'compare', 'steps'}
    assert spec['label'] and spec['concept'] and len(spec['panels']) in (2, 3)
    assert '#HororLucu' in spec['hashtags'] and '#RondaMalam' in spec['hashtags']


def test_retired_horror_cast_is_removed_from_future_topic_bank():
    import facebook_story_catalogue as fiction
    assert not any(fiction.retired(row['text']) for row in stories.DEFAULT_TOPICS)
    assert all(row['text'] == stories.normalize_topic(row['text']) for row in HORROR)
    assert all(stories.resolve_style(row['text'], row['style']) == 'horor_lucu' for row in HORROR)
    assert all(stories.infer_scene(row['text']) == 'pocong_ronda' for row in HORROR)


@pytest.mark.parametrize('topic', [row['text'] for row in HORROR])
def test_each_horror_topic_plans_and_verifies(topic):
    plan = stories.plan('horor-seed:' + topic[:12], 'reel', topic, style='horor_lucu')
    assert plan['story']['style'] == 'horor_lucu'
    assert plan['story']['scene'] == 'pocong_ronda'
    assert len(plan['stages']) == 4
    assert '#HororLucu' in plan['caption']
    stories.verify_plan(plan)
    authored = stories.author(plan)
    stories.verify_plan(authored)
    assert authored['script_sha256'] and authored['authoring'] == 'template_storyboard'
    assert authored['third_party_footage'] is False and authored['third_party_music'] is False


def test_horror_scene_casts_three_stable_cartoon_characters():
    source = (renderer.SCENE.parent / 'story-scene.mjs').read_text()
    assert "pocong_ronda:[" in source
    for name in ("n:'Pocong'", "n:'Pak RT'", "n:'Tim Ronda'"):
        assert name in source
    assert 'shroud:true' in source and 'sarong:true' in source and 'flashlight:true' in source
    assert "scene==='pocong_ronda'" in source
    assert 'CERITA HOROR LUCU' in source
    # The horror lane is a full-frame cartoon scene, not label/step cards.
    assert 'function cinematicScene(' in source
    assert "if(model.scene==='pocong_ronda'){\n      cinematicScene(model,t,pal,data);" in source
    assert "comicText('CERITA HOROR LUCU'" in source
    assert 'function comicText(' in source
    assert 'nightBackdrop(t);' in source


def test_horror_topic_renders_through_the_character_scene_module(tmp_path):
    plan = stories.plan('motlab-horror-test', 'reel', HORROR[0]['text'], style='horor_lucu')
    for i, stage in enumerate(plan['stages']):
        stage.update(start=i * 8.0, end=(i + 1) * 8.0)
    plan['motion_timeline'] = stories.timeline(plan)
    cues = [(0, 16, 'Kaget sebentar.'), (16, 32, 'Lalu tertawa bersama.')]
    page, stamp = renderer.write_project(plan, cues, 32, tmp_path, originals.state)
    film = json.loads(page.with_name('film.json').read_text())
    assert film['frames'][30]['scene'] == 'pocong_ronda'
    assert film['frames'][30]['stage_starts'] == [8.0, 16.0, 24.0]
    assert film['story']['style'] == 'horor_lucu'
    assert stamp['story_scene_sha256']
    renderer.verify_evidence(tmp_path, stamp)


def test_horror_prompt_guides_a_light_non_frightening_comedy(monkeypatch):
    prompts = []
    monkeypatch.setattr(stories, 'chat_completion', lambda *args, **kwargs: prompts.append(args) or '{}')
    monkeypatch.setattr(stories, 'extract_json', lambda _: {})
    plan = stories.plan('seed', 'reel', HORROR[0]['text'], style='horor_lucu')
    authored = stories.author(plan, config=dict(base_url='http://local', model='test'))
    assert authored['authoring'] == 'template_storyboard'
    system = prompts[0][1][0]['content']
    assert 'horor lucu' in system
    assert 'jangan menakut-nakuti' in system and 'tokoh kartun rekaan' in system
