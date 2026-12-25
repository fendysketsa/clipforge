from copy import deepcopy
import json
import wave

import pytest

import cinematic_direction
from cinematic_audio_mix import mix
import facebook_adaptive as adaptive
import facebook_film as film
import facebook_originals as originals
import facebook_screenplay as screenplay


REFERENCE = 'https://www.youtube.com/watch?v=PnuMzI6bFZM'
SECOND_REFERENCE = 'https://www.youtube.com/watch?v=AbCdeFG1234'
MANUSCRIPT = (
    'Hujan turun ketika toko koran mulai tutup. Penjual melipat koran yang tersisa, lalu melihat '
    'seorang pejalan menunggu di bawah lampu. Ia membuka kembali pintu dan menggeser kursi ke dekatnya. '
    'Pejalan itu duduk sampai hujan reda. Saat jalan kembali terang, kursi sudah kosong dan pintu tetap terbuka.'
)


def outline(*, spoken):
    rows = []
    messages = (
        'Penjual koran sudah bersiap menutup toko saat hujan mulai turun.',
        'Dari balik jendela, ia melihat seseorang menunggu di bawah lampu.',
        'Ketika hujan reda, pintunya sudah terbuka dan kursinya kembali kosong.',
    )
    for index in range(3):
        turns = [dict(speaker=screenplay.SILENT, addressee=None, text='', silent_seconds=5)
                 for _ in range(2)]
        if spoken:
            turns[0] = dict(speaker=screenplay.NARRATOR, addressee=None, text=messages[index])
        shots = [dict(dialogue_turn=i+1, visible_moment=f'Shot {index+1}.{i+1} of a rainy kiosk.',
                      camera='hold',framing='medium',angle='eye_level',characters=[],blocking=[],
                      performance=cinematic_direction.schema(),motion_2d='none') for i in range(2)]
        rows.append(dict(scene_id=f'SCENE_{index+1:03}',title=f'Bagian {index+1}',place='Rainy roadside kiosk.',
                         initial_state='The kiosk at dusk.',end_state='The kiosk at dusk.',
                         participants=[],dialogue_turns=turns,shots=shots))
    rows[0]['shots'][0]['motion_tracks']=[dict(subject='PROP', detail='Rolling rain against the window',
                                              mode='drift', direction='down')]
    return dict(art_bible='Cinematic painted rainy evening.',location_bible='One roadside kiosk at dusk.',
                characters=[],scenes=rows)


def build(monkeypatch, *, spoken):
    form = 'fiction' if spoken else 'visual'
    answer = dict(form=form,title='Pintu yang Tetap Terbuka',caption='Sebuah toko koran di penghujung hari.',
                  manuscript=MANUSCRIPT,meaning='Pintu toko tetap terbuka setelah hujan reda.')
    outputs=iter([answer,outline(spoken=spoken),dict(checks={name:True for name in adaptive.CHECKS})])
    calls=[]

    def completion(_client,messages,**_kwargs):
        calls.append(json.loads(messages[1]['content']))
        return json.dumps(deepcopy(next(outputs)))

    monkeypatch.setattr('llm.chat_completion',completion)
    monkeypatch.setattr('source_insight.ingest_source',lambda url:dict(
        title='Beton dicor di laut',sha256='1'*64,transcript='Pipa baja dan rangka beton berada jauh di dasar laut.'))
    monkeypatch.setattr(originals,'director_config',lambda:dict(base_url='http://configured',model='writer'))
    source=adaptive.draft('preview:fixture','Kisah singkat penjaga toko koran ketika hujan.',[REFERENCE,SECOND_REFERENCE])
    plan=originals.author(source,production_version=film.VERSION)
    assert len(calls)==3 and calls[1]['manuscript']['manuscript']==MANUSCRIPT
    assert [row['url'] for row in plan['adaptive']['references']]==[REFERENCE,SECOND_REFERENCE]
    assert len(calls[0]['references'])==len(calls[2]['references'])==2
    assert 'transcript' not in plan['adaptive']['references'][0]
    return plan


def test_adaptive_manuscript_drives_mixed_narration_and_visual_shots(monkeypatch):
    from types import SimpleNamespace

    plan=build(monkeypatch,spoken=True)
    contract=plan['production']
    assert not screenplay.silent_film(contract) and plan['synthetic_voice'] is True
    voiced=screenplay.spoken_stages(contract)
    cues=[]
    for index,turn in enumerate(voiced):
        turn.update(start=5*index,end=5*(index+1))
        if turn['speaker'] == screenplay.NARRATOR:
            cues.append(SimpleNamespace(turn_index=index,start=turn['start']+.2,
                                        end=turn['end']-.2,text=turn['text']))
    screenplay.bind_timing(plan,voiced,cues)
    timed=film.timeline(plan,30)
    assert len(timed)==6 and timed[1]['speaker']==screenplay.SILENT
    assert len(screenplay.caption_segments(plan,labels=True))==3
    script=screenplay.shot_script(plan,timed)
    assert MANUSCRIPT in script and 'Tanpa ucapan.' in script and 'Visual:' in script
    plan['production']['scenes'][-1]['shots'][-1]['visible_moment']='A different unapproved ending.'
    with pytest.raises(ValueError,match='belum lolos review'):
        film.validate(contract,plan)


def test_visual_only_adaptive_has_no_tts_or_subtitles_and_uses_original_ambience(tmp_path,monkeypatch):
    plan=build(monkeypatch,spoken=False)
    assert screenplay.silent_film(plan['production']) and plan['synthetic_voice'] is False
    voiced=screenplay.spoken_stages(plan['production'])
    pcm,cues,length=originals.voice(voiced,tmp_path,lambda *_:None,word_timing=True)
    assert length == 30 and not cues and not list(tmp_path.glob('*.srt'))
    with wave.open(str(pcm),'rb') as stream:
        assert not any(stream.readframes(stream.getnframes()))
    screenplay.bind_timing(plan,voiced,cues,word_timing=True)
    shots=film.timeline(plan,length)
    tracks=film.shot_timeline(shots)
    assert all(row['kind'] not in {'narration','dialogue'} for row in tracks['tracks'])
    assert len(screenplay.caption_segments(plan,labels=False))==0
    receipt=mix(pcm,tmp_path/'ambience.wav',shots,900,allow_silent=True)
    assert receipt['original_music'] and receipt['samples']==30*48000


def test_adaptive_source_links_are_public_canonical_and_deduplicated():
    assert adaptive.reference_urls([REFERENCE,'https://youtube.com/shorts/PnuMzI6bFZM?si=example'])==[REFERENCE]
    with pytest.raises(ValueError,match='YouTube'):
        adaptive.reference_urls(['https://127.0.0.1/watch?v=PnuMzI6bFZM'])


def test_factual_adaptive_uses_source_review_lane_instead_of_dramatizing(monkeypatch):
    def author(source, previous, config, progress):
        assert source['custom_topic']=='Mengapa bentang jembatan bisa memuai?'
        assert source['adaptive']['form']=='factual'
        return dict(source,stages=[dict(text='Bentang memerlukan ruang untuk bergerak.')])

    monkeypatch.setattr(adaptive.documentary,'reply',lambda *_a,**_kw:
                        dict(form='factual',research_topic='Mengapa bentang jembatan bisa memuai?'))
    monkeypatch.setattr(adaptive.documentary,'author',author)
    source=adaptive.draft('factual-fixture','Jelaskan celah jembatan dengan tenang tanpa tokoh fiksi.')
    result=adaptive.author(source,(),dict(base_url='http://configured',model='writer'),lambda *_:None)
    assert result['documentary']['version']==1
    assert result['adaptive']['original_idea']==source['custom_topic']
