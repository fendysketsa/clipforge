"""The persisted Story Bible contract shared across the Facebook Reel stages."""
from copy import deepcopy
import json

import pytest

import facebook_story_bible as bible

from test_facebook_film import film_plan


def _duplicate_name(value):
    second = deepcopy(value['characters'][0])
    second.update(id='CHAR_002')
    value['characters'].append(second)


@pytest.mark.parametrize('mutate', [
    lambda value: value['arc'].pop('climax'),
    _duplicate_name,
    lambda value: value['characters'][0].update(gender='female', voice='jv-ID-DimasNeural'),
    lambda value: value.update(genre='space-opera'),
    lambda value: value.update(mood='tense'),
])
def test_validation_rejects_an_incomplete_or_conflicting_bible(film_plan, mutate):
    value = bible.from_plan(film_plan)
    mutate(value)
    with pytest.raises(ValueError):
        bible.validate(value)


def test_real_plan_becomes_one_versioned_manifest(film_plan):
    value = bible.from_plan(film_plan)
    assert value['version'] == bible.VERSION
    assert {actor['id'] for actor in value['characters']} == {
        actor['id'] for actor in film_plan['production']['characters']}
    assert value['locations'] and isinstance(value['props'], list)
    assert all(value['arc'][key] for key in bible.ARC_KEYS)
    payload = json.loads(json.dumps(bible.manifest(value)))
    assert bible.restore(payload) == value
    assert bible.validate_contract({**film_plan['production'], 'story_bible': payload}) == value


def test_manifest_refuses_tampering_and_unknown_versions(film_plan):
    payload = bible.manifest(bible.from_plan(film_plan))
    tampered = deepcopy(payload)
    tampered['bible']['message'] = 'Pesan diubah tanpa memperbarui digest manifest.'
    with pytest.raises(ValueError, match='digest'):
        bible.restore(tampered)
    payload['version'] = 999
    with pytest.raises(ValueError, match='tidak dikenal'):
        bible.restore(payload)


def test_bible_refuses_a_shot_that_contradicts_character_or_location(film_plan):
    value = bible.from_plan(film_plan)
    contract = deepcopy(film_plan['production'])
    assert bible.validate_against_shots(value, contract) is True

    changed = deepcopy(contract)
    changed['scenes'][0]['shots'][0]['characters'] = ['CHAR_099']
    with pytest.raises(ValueError, match='tokoh'):
        bible.validate_against_shots(value, changed)

    changed = deepcopy(contract)
    changed['scenes'][0]['place'] = 'A rooftop at midnight.'
    with pytest.raises(ValueError, match='Lokasi'):
        bible.validate_against_shots(value, changed)

    changed = deepcopy(contract)
    changed['characters'][0]['name'] = 'Orang lain'
    with pytest.raises(ValueError, match='Nama'):
        bible.validate_against_shots(value, changed)


def test_film_validation_gates_a_persisted_bible_without_requiring_one(film_plan):
    import facebook_film as film

    film.validate(film_plan['production'], film_plan)
    contract = deepcopy(film_plan['production'])
    contract['story_bible'] = bible.manifest(bible.from_plan(film_plan))
    film.validate(contract, film_plan)
    contract['characters'][0]['name'] = 'Orang lain'
    with pytest.raises(ValueError, match='Story Bible'):
        film.validate(contract, film_plan)


def test_refresh_follows_an_edited_arc_but_not_a_changed_identity(film_plan):
    value = bible.from_plan(film_plan)
    edited = deepcopy(film_plan)
    edited['production']['narrative'] = {
        'reveal': 'Petunjuk buku akhirnya menjelaskan mengapa teman membutuhkannya.'}
    refreshed = bible.refresh(value, edited)
    assert refreshed['arc']['climax'] == edited['production']['narrative']['reveal']

    changed = deepcopy(edited)
    changed['production']['characters'][0]['name'] = 'Orang lain'
    with pytest.raises(ValueError, match='characters'):
        bible.refresh(value, changed)
