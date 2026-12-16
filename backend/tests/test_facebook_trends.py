from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json

import pytest

import facebook_autopilot as policy
import facebook_story_catalogue as fiction
import facebook_trends as trends
from test_facebook_autopilot import runner


NOW = datetime(2026, 12, 12, 16, tzinfo=timezone.utc)


def feed(title, published):
    return ('<rss><channel><item><title>'+title+'</title><pubDate>'+published+
        '</pubDate><link>https://example.org/article</link></item></channel></rss>').encode()


def test_feed_requires_a_recent_dated_signal():
    recent = format_datetime(NOW-timedelta(hours=2))
    rows = trends.parse_feed(feed('Cerita horor Indonesia', recent), 'news_horror', NOW)
    assert rows[0]['theme']=='horror'
    assert trends.parse_feed(feed('Cerita horor Indonesia',''), 'news_horror', NOW)==[]
    assert trends.parse_feed(feed('Politik menjadi cerita horor',recent),'news_horror',NOW)==[]
    for stamp in (NOW-timedelta(days=8), NOW+timedelta(hours=1)):
        assert trends.parse_feed(feed('Cerita horor Indonesia',format_datetime(stamp)), 'news_horror', NOW)==[]


def test_discovery_cache_refreshes_after_six_hours(tmp_path,monkeypatch):
    calls=[]
    def collect(current):
        calls.append(current)
        return dict(checked_at=current.isoformat(),state='unavailable',themes=[])
    monkeypatch.setattr(trends,'collect',collect)
    path=tmp_path/'trends.json'
    trends.refresh(path,NOW)
    trends.refresh(path,NOW+timedelta(hours=5))
    trends.refresh(path,NOW+timedelta(hours=6))
    assert len(calls)==2
    assert json.loads(path.read_text())['state']=='unavailable'


def snapshot():
    return dict(checked_at=NOW.isoformat(),state='ready',basis='Indonesian discovery signals',
        themes=[dict(key='horror',genre='horror',angle='Petunjuk visual dan pengungkapan',score=8),
                dict(key='nostalgia',genre='family',angle='Kenangan keluarga',score=7)],
        evidence=[dict(theme='horror',title='An existing story title',url='https://example.org/horror'),
                  dict(theme='nostalgia',title='Another existing title',url='https://example.org/nostalgia')])


def test_director_gets_abstract_theme_and_preserves_discovery_proof(monkeypatch):
    calls=[]
    def generate(seed,history,config,trend_context=None):
        calls.append(trend_context)
        return dict(text='Premis baru',editorial={})
    monkeypatch.setattr(fiction,'generate',generate)
    brief=trends.choose('seed',[],snapshot(),{},NOW)
    assert 'title' not in json.dumps(calls)
    assert calls[0]['theme']=='horror'
    assert brief['editorial']['trend']['evidence'][0]['url']=='https://example.org/horror'
    assert brief['editorial']['trend']['facebook_performance_verified'] is False
    history=[dict(editorial=dict(trend=dict(theme='horror')))]
    trends.choose('next',history,snapshot(),{},NOW)
    assert calls[-1]['theme']=='nostalgia'


def test_unavailable_or_stale_trends_hold_selection(monkeypatch):
    monkeypatch.setattr(fiction,'generate',lambda *a,**k:pytest.fail('No dated discovery evidence'))
    stale=snapshot()
    stale['checked_at']=(NOW-timedelta(days=2)).isoformat()
    with pytest.raises(ValueError):trends.choose('seed',[],stale,{},NOW)
    stale.update(checked_at=NOW.isoformat(),state='unavailable',themes=[])
    with pytest.raises(ValueError):trends.choose('seed',[],stale,{},NOW)


def test_animated_story_reservation_uses_the_selected_engine(runner):
    worker,store,key,queued=runner
    store.data['autopilot']=policy.config(dict(enabled=True,trends_enabled=True,render_style='animated_2d'))
    selected=worker.story_settings('reel',dict(genre='horror'))
    assert selected==dict(production_version=1,storytelling=None)
    assert store.data['autopilot']['series']=='topik'
    store.data['autopilot']=policy.config(dict(enabled=True,render_style='cinematic_3d'))
    storytelling=worker.story_settings('reel',dict(genre='horror'))['storytelling']
    assert storytelling['target_seconds']==60 and storytelling['shot_seconds']==10
    store.data['autopilot']=policy.config(dict(enabled=True,render_style='cinematic_3d',long_story_enabled=False))
    assert worker.story_settings('reel',dict(genre='horror'))==dict(production_version=2,storytelling=storytelling)


def test_cinematic_readiness_is_checked_before_authoring(runner,monkeypatch):
    import facebook_originals as originals
    worker,store,key,queued=runner
    store.data['autopilot_runs'][key]['production_version']=originals.production.CURRENT_VERSION
    def unavailable():
        raise ValueError('Generator gambar lokal belum siap.')
    monkeypatch.setattr(originals.film,'require_provider',unavailable)
    monkeypatch.setattr(originals,'author',lambda *a,**k:pytest.fail('Authoring started before renderer readiness'))
    worker.process(key)
    assert store.data['autopilot_runs'][key]['status']=='failed'
    assert 'belum siap' in store.data['autopilot_runs'][key]['message']
    assert queued==[]
