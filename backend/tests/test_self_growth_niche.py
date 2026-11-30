"""Self-reflection Shorts remain distinct from religious/clinical claims and Longs."""
import api
import cron_long_strategy
import ryuundy_editorial_themes as themes
import ryuundy_reference_catalog as references
from youtube_playlists import classify_youtube_playlist

KEY = 'self_growth_reflection'


def test_self_growth_is_scheduled_short_only_with_its_own_metadata():
    profile = themes.PROFILES[KEY]
    assert api.RYUUNDY_CRON_THEME_PROFILES[KEY] is profile
    assert profile['short_only'] is True
    assert cron_long_strategy.format_fit(KEY)['short'] is True
    assert cron_long_strategy.format_fit(KEY)['long'] is False
    assert KEY not in api.CRON_ISLAMIC_THEME_KEYS
    assert classify_youtube_playlist('Hati kosong bukan selalu kurang bersyukur', theme_key=KEY) == 'Pengembangan Diri & Refleksi'
    assert api.source_theme_hashtags({}, theme_key=KEY) == [
        'PengembanganDiri', 'RefleksiHidup', 'SelfAwareness', 'ShortsIndonesia']
    assert api.auto_viral_youtube_made_for_kids(api.AutoViralRequest(cron_theme_key=KEY)) is False


def test_reference_uploader_is_not_silently_treated_as_original_source():
    rows = references.reference_catalog()['references']
    clip = next(row for row in rows if row['key'] == 'self_growth_empty_feeling_short')
    assert clip['duration_seconds'] == 174
    assert clip['channel_id'] == 'UCii_UIrzf4ftM_jHV10bPVA'
    assert not clip['channel_search_enabled']
    assert 'automatic captions' in clip['transcript_evidence']
    assert references.channel_search_specs(KEY) == [('', 'UC9pfPuiEDx96OHPOIqT6qWA')]
    assert not references.reference_catalog()['grants_source_rights']
    assert not references.reference_catalog()['automatic_reference_reupload']


def test_niche_editorial_brief_preserves_limits_and_rejects_diagnostic_claims():
    profile = themes.PROFILES[KEY]
    assert 'diagnosis' in profile['tone'] and 'janji kesembuhan' in profile['tone']
    assert 'sesekali' in profile['short_role'] and 'klarifikasi' in profile['short_role']
    request = api.AutoViralRequest(cron_theme_key=KEY, cron_editorial_tone=profile['tone'],
                                  cron_short_role=profile['short_role'])
    prompt = api.auto_viral_format_perspective(request, long_form=False)
    assert references.editorial_brief(KEY) in prompt
    assert 'kurang tidur/olahraga' in prompt and 'jangan menyatakan' in prompt
