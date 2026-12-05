"""Niche konstitusi: tema Islami dengan POV politik untuk nasib rakyat."""
import api
import ryuundy_growth_learning as growth
from youtube_playlists import classify_youtube_playlist

THEME = "people_constitution_watch"


def test_theme_is_in_cron_rotation_with_required_fields():
    profile = api.RYUUNDY_CRON_THEME_PROFILES[THEME]
    for field in ("label", "tone", "short_role", "long_role", "queries"):
        assert profile.get(field), field
    joined = " ".join(profile["queries"]).lower()
    for pillar in ("cawapres", "pemakzulan", "penyadapan", "perampasan aset"):
        assert pillar in joined, pillar
    assert len(profile["queries"]) == len(set(profile["queries"]))
    assert all(str(query).strip() for query in profile["queries"])


def test_tone_keeps_islamic_ethics_and_epistemic_limits():
    tone = api.RYUUNDY_CRON_THEME_PROFILES[THEME]["tone"].lower()
    for marker in ("islam", "adil", "amanah", "fakta", "opini"):
        assert marker in tone, marker
    # Nilai agama tidak boleh diklaim sebagai fatwa politik.
    assert "fatwa" in tone


def test_signal_matches_constitutional_titles():
    theme, series = growth.content_theme(
        "Skenario cawapres mengundurkan diri dan pemakzulan di MPR",
        api.RYUUNDY_CRON_THEME_SIGNALS,
        set(api.RYUUNDY_CRON_THEME_PROFILES),
    )
    assert theme == THEME
    assert series is None


def test_routes_to_news_playlist_and_is_not_made_for_kids():
    assert classify_youtube_playlist("Judul generik", theme_key=THEME) == "News"
    assert api.auto_viral_youtube_made_for_kids(api.AutoViralRequest(cron_theme_key=THEME)) is False
