"""Minecraft discovery must reach Shorts without cross-game labels or Longs."""
import pytest
import api
import cron_long_strategy
import ryuundy_growth_learning as growth
import ryuundy_reference_catalog as catalog
from youtube_playlists import classify_youtube_playlist

THEME = 'minecraft_story'


@pytest.mark.parametrize('title', [
    'Minecraft mabar Indonesia nyaris jatuh ke lava tapi berhasil selamat',
    'Menghadapi Raksasa Bersama 10,000 Villager Minecraft Indonesia',
    '100 Hari Minecraft SKYBLOCK BEDROCK ONLY',
])
def test_minecraft_sources_match_without_lowering_quality_gates(title):
    assert api.cron_trend_candidate_rejection_reason(
        {'title': title, 'default_language': 'id'}, theme_key=THEME) == ''


def test_promotional_description_cannot_turn_roblox_into_minecraft():
    reason = api.cron_trend_candidate_rejection_reason({
        'title': 'Roblox mabar lucu Indonesia',
        'description': 'Follow channel Minecraft https://youtube.com/@minecraft',
        'default_language': 'id',
    }, theme_key=THEME)
    assert 'lane Minecraft' in reason


@pytest.mark.parametrize('theme', ['', THEME])
def test_minecraft_metadata_never_labels_mabar_as_roblox_or_real_horror(theme):
    tags = api.source_theme_hashtags(
        {'title': 'Minecraft mabar gameplay misteri creeper Indonesia'}, theme_key=theme)
    assert {'Minecraft', 'MinecraftIndonesia', 'GamingIndonesia'} <= set(tags)
    assert not {'RobloxIndonesia', 'RobloxStory', 'KisahNyata', 'KisahIslami'} & set(tags)
    assert classify_youtube_playlist('Creeper di desa', theme_key=THEME) == 'Gaming'
    assert not api.auto_viral_youtube_made_for_kids(api.AutoViralRequest(cron_theme_key=THEME))


def test_scheduled_minecraft_keeps_rights_and_produces_short_only(monkeypatch):
    monkeypatch.setattr(api, 'scheduled_news_hot_due', lambda: False)
    monkeypatch.setattr(api, 'scheduled_cron_life_story_request', lambda: None)
    monkeypatch.setattr(api, 'scheduled_ryuundy_theme_profile', lambda:
        (THEME, dict(api.RYUUNDY_CRON_THEME_PROFILES[THEME])))
    monkeypatch.setattr(api, 'cron_editorial_enabled', lambda: False)
    monkeypatch.setenv('AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED', 'true')
    monkeypatch.setenv('AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED', 'false')
    request = api.scheduled_auto_viral_request()
    assert request.cron_theme_key == THEME and request.duration_filter == 'any'
    assert request.source_urls == [] and not request.source_rights_confirmed
    assert not request.create_paired_long_video and not request.auto_publish_paired_long_video
    assert request.min_views >= 1000
    assert set(request.queries) <= set(api.RYUUNDY_CRON_THEME_PROFILES[THEME]['queries'])
    assert 'dua detik' in api.auto_viral_format_perspective(request, long_form=False)
    assert cron_long_strategy.format_fit(THEME)['short']
    assert not cron_long_strategy.format_fit(THEME)['long']


def test_minecraft_growth_does_not_borrow_roblox_character_success():
    assert growth.content_theme('Minecraft gameplay comeback lucu',
        api.RYUUNDY_CRON_THEME_SIGNALS, set(api.RYUUNDY_CRON_THEME_PROFILES)) == (THEME, None)
    assert growth.content_theme('Kak Yuta menyelamatkan Mio',
        api.RYUUNDY_CRON_THEME_SIGNALS, set(api.RYUUNDY_CRON_THEME_PROFILES)) == ('gaming_story', 'character_roleplay')


def test_minecraft_reference_channels_are_scheduled_hints_only(monkeypatch):
    expected = [('', 'UCUJ0K_e0ac1vBBqss99wudQ'), ('', 'UCRTsD38mMGi7HnWFzlDUFYA'),
                ('', 'UC-k9YuHccYMQJ4BgMKWuYEQ')]
    assert catalog.channel_search_specs(THEME) == expected
    monkeypatch.setattr(api, 'scheduled_auto_viral_discovery_active', lambda run: False)
    assert api.cron_reference_channel_query_specs(api.AutoViralRequest(cron_theme_key=THEME), 'manual') == []
    assert not catalog.reference_catalog()['grants_source_rights']


@pytest.mark.parametrize('budget,director', [(1, False), (2, False), (6, False), (2, True)])
def test_live_editorial_search_includes_references_and_general_channels_within_budget(monkeypatch, budget, director):
    monkeypatch.setenv('YOUTUBE_DATA_API_KEY', 'test-only-key')
    monkeypatch.setenv('VIRAL_CC_MAX_API_QUERIES', str(budget))
    monkeypatch.setattr(api, 'cron_editorial_enabled', lambda: True)
    monkeypatch.setattr(api, 'scheduled_auto_viral_discovery_active', lambda run: True)
    monkeypatch.setattr(api, 'cron_humor_discovery_active', lambda *a: False)
    monkeypatch.setattr(api, 'cron_trend_discovery_active', lambda *a: False)
    monkeypatch.setattr(api, 'director_source_discovery_active', lambda *a: director)
    monkeypatch.setattr(api, 'youtube_trend_signals', lambda *a, **k: ([], set()))
    queries = api.RYUUNDY_CRON_THEME_PROFILES[THEME]['queries']
    monkeypatch.setattr(api, 'youtube_data_api_search_queries', lambda *a, **k: queries)
    monkeypatch.setattr(api, 'append_auto_viral_log', lambda *a: None)
    observed = []
    def get(path, params):
        assert path == 'search'
        observed.append(params)
        return {'items': []}
    monkeypatch.setattr(api, 'youtube_data_api_get', get)
    request = api.AutoViralRequest(cron_theme_key=THEME, queries=queries)
    assert api.search_youtube_data_api_viral_sources(request, 'run') == []
    assert len(observed) <= budget
    assert any('channelId' not in params for params in observed)
    if budget > 1 and not director:
        assert observed[0]['channelId'] == 'UCUJ0K_e0ac1vBBqss99wudQ'
    else:
        assert all('channelId' not in params for params in observed)
