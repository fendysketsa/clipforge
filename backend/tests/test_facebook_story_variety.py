from copy import deepcopy

import pytest

import facebook_story_catalogue as fiction
import facebook_stories as stories
import facebook_production as production
from test_facebook_autopilot import runner
from test_facebook_film import film_plan


@pytest.fixture(autouse=True)
def isolate_cancelled_jobs(monkeypatch):
    import api
    monkeypatch.setattr(api,'cancelled_job_ids',set())


def recorded(brief, index, confirmed=True):
    return dict(editorial=brief['editorial'], custom_topic=brief['text'], created_at=f'{index:05}',
                upload_confirmed=confirmed, video_url='https://www.facebook.com/reel/123456789/' if confirmed else None)


def test_entire_catalogue_rotates_without_repeating_any_old_premise():
    history=[]
    for i in range(len(fiction.catalogue())):
        brief=fiction.choose(f'slot-{i}',history)
        assert stories.normalize_topic(brief['text']) == brief['text']
        assert production.automatic_candidate(brief['text'])
        assert brief['editorial']['story_id'] not in {r['editorial']['story_id'] for r in history}
        assert not fiction.retired(brief['text'])
        if i < 20:
            assert brief['editorial']['genre'] not in [r['editorial']['genre'] for r in history[-1:]]
        history.append(recorded(brief,i))
    assert len(history)==len(fiction.catalogue()) and {r['editorial']['genre'] for r in history}==fiction.ALLOWED_GENRES
    with pytest.raises(ValueError,match='Bank cerita baru habis'):
        fiction.choose('exhausted',history)


def test_old_history_outside_last_seven_is_still_reserved():
    first=fiction.choose('fixed')
    history=[recorded(first,0)]+[dict(custom_topic=f'Cerita lama berbeda {i}',created_at=f'{i:05}') for i in range(1,50)]
    assert fiction.choose('fixed',history)['editorial']['story_id'] != first['editorial']['story_id']
    assert fiction.choose('fixed') == first


def test_manual_topic_chips_cannot_bypass_episode_or_history_rules():
    first=fiction.catalogue()[0]
    assert fiction.for_topic(first['text'])['story_id']==first['editorial']['story_id']
    with pytest.raises(ValueError):fiction.for_topic(first['text'],[recorded(first,0)])
    second=next(r for r in fiction.catalogue() if r['editorial'].get('episode')==2)
    with pytest.raises(ValueError):fiction.for_topic(second['text'])


@pytest.mark.parametrize('confirmed',[False,True])
def test_series_episode_waits_for_confirmed_previous_episode(confirmed,monkeypatch):
    bank=[r for r in fiction.catalogue() if r['editorial'].get('series_id')=='arsip-kamar-tujuh']
    history=[recorded(bank[0],0,confirmed)]
    monkeypatch.setattr(fiction,'catalogue',lambda:bank[1:])
    if not confirmed:
        with pytest.raises(ValueError):fiction.choose('next',history)
    else:
        next_episode=fiction.choose('next',history)
        assert next_episode['editorial']['episode']==2
        assert next_episode['editorial']['previous_episode_summary']==bank[0]['editorial']['premise']
        assert next_episode['editorial']['cast']==bank[0]['editorial']['cast']


def test_exhausted_bank_generates_new_original_premise_using_configured_model(monkeypatch):
    import llm
    history=[recorded(r,i) for i,r in enumerate(fiction.catalogue())]
    premise='Nisa menemukan kain panggung robek; ia menyusun potongannya menjadi layar bayangan untuk pentas bersama adiknya'
    calls=[]
    monkeypatch.setattr(llm,'chat_completion',lambda *a,**k:calls.append((a,k)) or '{}')
    monkeypatch.setattr(llm,'extract_json',lambda _:dict(premise=premise,genre='comedy'))
    brief=fiction.choose('fresh',history,dict(base_url='http://configured',model='project-model'))
    assert brief['text']==premise and brief['editorial']['basis']=='configured_director'
    assert len(calls)==1


@pytest.mark.parametrize('premise',[
    'Pak RT menemukan sebuah payung lalu mengajak tetangga menggunakannya bergantian di halaman rumah',
    fiction.PREMISES[0][2],
    'Seorang pemuda mengajarkan obat untuk mengatasi segala penyakit kepada seluruh tetangganya di sebuah toko',
])
def test_generated_premise_cannot_revive_retired_or_repeated_or_unsourced_topics(monkeypatch,premise):
    import llm
    history=[recorded(r,i) for i,r in enumerate(fiction.catalogue())]
    monkeypatch.setattr(llm,'chat_completion',lambda *a,**k:'{}')
    monkeypatch.setattr(llm,'extract_json',lambda _:dict(premise=premise,genre='horror'))
    with pytest.raises(ValueError):fiction.choose('fresh',history,dict(base_url='http://configured',model='project-model'))


def test_numbered_series_and_plain_caption_are_part_of_film_identity(film_plan):
    series=next(r['editorial'] for r in fiction.catalogue() if r['editorial'].get('series_id'))
    film_plan['editorial']=series
    fiction.title_and_caption(film_plan)
    title=film_plan['title'];caption=film_plan['caption']
    assert title.startswith('Arsip Kamar Tujuh · Ep. 1/3: ')
    assert caption.startswith(series['premise'])
    assert not caption.startswith('Cerita fiksi orisinal.')
    fiction.title_and_caption(film_plan)
    assert film_plan['title']==title and film_plan['caption']==caption
    fiction.validate_plan(film_plan)


def test_similar_script_is_rejected_even_when_title_and_story_id_change(film_plan):
    brief=fiction.catalogue()[0]
    film_plan['editorial']=brief['editorial']
    previous=deepcopy(film_plan)
    previous['title']='Judul berbeda'
    previous['editorial']['story_id']='different'
    with pytest.raises(ValueError,match='Naskah terlalu mirip'):
        fiction.validate_plan(film_plan,[dict(content_seed='other',authored_plan=previous)])
    fiction.validate_plan(film_plan,[dict(content_seed=film_plan['seed'],authored_plan=previous)])


def test_series_continuation_preserves_actual_character_bible(film_plan):
    series=next(r for r in fiction.catalogue() if r['editorial'].get('episode')==2)
    e=deepcopy(series['editorial'])
    e.update(previous_episode_summary='Laras menemukan sebuah kursi dan mencari pemiliknya.',
             previous_post_url='https://www.facebook.com/reel/123456789/',
             previous_character_bible=deepcopy(film_plan['production']['characters']))
    film_plan['editorial']=e
    fiction.validate_plan(film_plan)
    film_plan['production']['characters'][0]['appearance']='Completely different face and clothes'
    with pytest.raises(ValueError,match='tokoh seri berubah'):fiction.validate_plan(film_plan)


def test_retired_style_cannot_return_through_random_fallback():
    assert all(stories.resolve_style('kejadian sederhana',seed=str(i))!='horor_lucu' for i in range(100))


@pytest.mark.parametrize('text',['Pak RT pergi ke pasar','Bapak R.T. datang','ketua RT menyapa','pocong ikut ronda'])
def test_retired_cast_is_rejected_before_render(text,film_plan):
    film_plan['stages'][2]['text']=text
    with pytest.raises(ValueError,match='dinonaktifkan'):fiction.validate_plan(film_plan)


@pytest.mark.parametrize('topic',[
    'Pocong bangkit dari kubur untuk menyampaikan surat terakhir kepada putrinya',
    'Pocong dan hantu penunggu makam dalam cerita horor yang berakhir saat surat terakhir dibaca',
])
def test_requested_original_pocong_horror_is_allowed_without_reviving_retired_ronda(film_plan,topic):
    editorial=fiction.for_topic(topic)
    assert editorial['genre']=='horror' and editorial['fiction'] is True
    source=stories.plan('new-pocong','reel',topic)
    assert source['story']['style']=='cerita_orisinal'
    assert not fiction.retired(source)
    film_plan['editorial']=editorial
    film_plan['stages'][2]['text']=topic
    assert not fiction.retired(film_plan)
    fiction.validate_plan(film_plan)
    legacy=deepcopy(film_plan)
    legacy['story']['scene']='pocong_ronda'
    assert fiction.retired(legacy)


def test_manual_new_original_request_persists_its_story_reservation(runner):
    worker,store,_,_=runner
    store.data['autopilot_runs']={}
    row=worker.request_original('a'*32)
    assert row['editorial']['story_id'] and row['editorial']['fiction']
    assert worker.request_original('a'*32)['editorial']==row['editorial']


@pytest.mark.parametrize('submitted',[False,True])
def test_retirement_cancels_only_proven_unsubmitted_plans(runner,submitted):
    worker,store,key,_=runner
    row=store.data['autopilot_runs'][key]
    row.update(custom_topic='pocong minta koin ke pak RT saat ronda malam',upload_id='u')
    upload=dict(id='u',status='needs_review' if submitted else 'queued',submission_started=submitted,
                upload_confirmed=False,video_url=None)
    store.data['uploads']['u']=deepcopy(upload)
    assert worker.retire_unwanted()==(0 if submitted else 1)
    if submitted:
        assert store.data['uploads']['u']==upload and not row.get('editorial_retired')
    else:
        assert row['status']=='cancelled' and row['editorial_retired']
        assert store.data['uploads']['u']['status']=='cancelled'
        assert worker.retire_unwanted()==0


def test_retirement_preserves_existing_published_post(runner):
    worker,store,key,_=runner
    row=store.data['autopilot_runs'][key]
    row.update(title='Pak RT ronda malam',status='completed',upload_confirmed=True,
               video_url='https://www.facebook.com/reel/123456789/')
    original=deepcopy(row)
    assert worker.retire_unwanted()==0 and row==original
