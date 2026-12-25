from copy import deepcopy
import json

import pytest

import cinematic_direction
import facebook_documentary as documentary
import facebook_film as film
import facebook_originals as originals


LINES = (
    'Roda mobil melewati celah yang melintang di ujung jembatan.',
    'Dari atas jalannya tampak menyatu. Dilihat dari samping, dua ujung bentang bertemu di tempat yang sama.',
    'Saat suhunya naik, bentang memanjang sedikit. Ketika suhu turun, bentang memendek. Perubahan ini membuat kedua ujungnya perlu ruang untuk bergerak.',
    'Sambungan muai menyediakan ruang itu. Celahnya menyempit atau melebar mengikuti gerak bentang, sementara kendaraan tetap bisa lewat.',
    'Garis yang kita lewati tadi adalah ruang kecil yang membuat jembatan bisa bergerak.',
)
EXCERPT = ('Bridge expansion joints allow traffic between structures while accommodating movement and temperature '
           'variations. The span expands as its temperature rises and contracts as its temperature falls.')


@pytest.fixture
def authored(monkeypatch):
    source = dict(id='S1', edition='en', revision=42, title='Expansion joint',
                  url=documentary.source_url('en',42), excerpt=EXCERPT)
    script = dict(title='Kenapa Ada Celah di Jembatan?', caption='Mengenal sambungan muai pada jembatan.',
                  question='Kenapa ada celah di jembatan?', answer='Jembatan membutuhkan ruang untuk memuai.',
                  beats=[dict(title=f'Bagian {i}', text=line,
                              support=[dict(source_id='S1', quote=EXCERPT[:83])])
                         for i,line in enumerate(LINES,1)])
    scenes = []
    for i in range(5):
        shots = [dict(visible_moment=f'Bridge expansion joint cutaway at step {i+1}, view {index+1}.',
                      characters=[], framing='close', camera='hold', weight=1,
                      performance=cinematic_direction.schema()) for index in range(2 if i==2 else 1)]
        scenes.append(dict(scene_id=f'SCENE_{i+1:03}', initial_state='Bridge deck in place.',
                           end_state='Bridge deck in place.', shots=shots))
    scenes[2]['shots'][1]['motion_tracks'] = [
        dict(subject='PROP', detail='Right edge of the bridge deck', mode='drift', direction='left')]
    storyboard = dict(characters=[], art_bible='Neutral blue and stone-grey cutaway art.',
                      location_bible='The same straight two-span bridge.', scenes=scenes)
    failure = dict(checks={key:False for key in documentary.CHECKS}, reason='Perjelas sebab dan akibat.')
    success = dict(checks={key:True for key in documentary.CHECKS})
    responses = iter([dict(id='sambungan muai',en='bridge expansion joint'),
                      script, storyboard, failure, script, storyboard, success])
    calls = []

    def reply(_client, messages, **kwargs):
        calls.append(json.loads(messages[1]['content']))
        return json.dumps(deepcopy(next(responses)))

    monkeypatch.setattr('llm.chat_completion', reply)
    monkeypatch.setattr(documentary, 'research', lambda _queries:[source])
    monkeypatch.setattr(originals, 'director_config', lambda:dict(base_url='http://configured',model='fixture'))
    draft = documentary.draft('requested:abc', 'Mengapa ada celah di jembatan?')
    plan = originals.author(draft, production_version=film.VERSION)
    assert calls[2]['locked_narration'][2]['text'] == LINES[2]
    assert calls[4]['previous_feedback'].endswith('Perjelas sebab dan akibat.')
    assert len(calls) == 7
    return plan


def test_dynamic_documentary_preserves_narration_and_bindings(authored):
    assert not authored.get('story') and not authored.get('storytelling')
    guide = authored['production']
    assert guide['characters']==[] and len(guide['scenes'])==5
    ends = (0,4,11,23,31,37)
    for index,stage in enumerate(authored['stages']):
        stage.update(start=ends[index],end=ends[index+1])
    shots = film.timeline(authored, 37)
    assert len(shots)==6 and [shot['duration'] for shot in shots[2:4]]==[6,6]
    prompt = film.shot_prompt(guide, shots[3], '9:16', documentary.FORMAT)
    assert 'close-up on the mechanism' in prompt and 'facial emotion' not in prompt
    assert shots[3]['motion_tracks'][0]['subject']=='PROP'


def test_bad_source_or_changed_storyboard_cannot_reuse_editorial_review(authored):
    changed=deepcopy(authored)
    changed['documentary']['evidence'][0][0]['quote']='Kutipan yang tidak ada di dokumen.'
    with pytest.raises(ValueError,match='Kutipan'):
        film.validate(changed['production'],changed)
    authored['production']['scenes'][-1]['shots'][0]['visible_moment']='A different final picture.'
    with pytest.raises(ValueError,match='belum lolos'):
        film.validate(authored['production'],authored)


def test_unreadable_sources_hold_production(monkeypatch):
    def offline(*_a,**_k):
        raise TimeoutError()

    monkeypatch.setattr(documentary,'urlopen',offline)
    with pytest.raises(ValueError,match='sumber ensiklopedia'):
        documentary.research(dict(id='sambungan muai',en='bridge joint'))
