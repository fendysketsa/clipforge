"""Requested topics enter cron with their own Long roles and review policy."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import api
import ryuundy_editorial_themes as themes

def test_hype_niche_is_grounded_and_rejects_manufactured_virality():
    profile = themes.PROFILES['hype_context']
    assert profile['duration_filter'] == 'any'
    assert 'belum terverifikasi' in profile['tone'] and 'pasti viral' in profile['tone']
    assert 'pertanyaan diskusi' in profile['long_role']
    assert themes.SIGNALS['hype_context'] & {'kenapa ramai', 'jadi perbincangan', 'hype'}
    assert 'TopikHype' in themes.HASHTAGS['hype_context']
    assert api.RYUUNDY_CRON_THEME_PROFILES['hype_context'] is profile
    assert api.RYUUNDY_CRON_THEME_SIGNALS['hype_context'] is themes.SIGNALS['hype_context']


def test_originality_briefs_forbid_reuse_and_virality_claims():
    film = themes.FILM_STORY_EDITOR_BRIEF.casefold()
    trend = themes.MEASURED_TREND_EDITOR_BRIEF.casefold()
    assert "jangan memakai footage film" in film and "orisinal" in film
    assert "jangan mengarang angka" in trend and "fyp" in trend and "viral" in trend


TITLES = {
    themes.FELIX_SIAUW_THEME: "Kajian Ustadz Felix Siauw: Menjaga Lisan Saat Marah",
    "self_growth_reflection": "Alasan Kenapa Hati Lu Kosong: self awareness dan ekspektasi hidup",
    "minecraft_story": "Minecraft survival Indonesia nyaris jatuh ke lava tapi berhasil selamat",
    "practical_knowledge": "Sains teknologi Indonesia eksperimen cara kerja kecerdasan buatan",
    "moral_animation_story": "Animasi cerita moral Indonesia tentang pedagang curang dan kejujuran",
    "nostalgia_indonesia": "Nostalgia kehidupan Indonesia tahun 1980 dan sejarah sekolah tempo dulu",
    "legend_folklore": "Cerita rakyat legenda Danau Toba dalam bahasa Indonesia",
    "domestic_politics": "Analisis politik Indonesia kronologi kebijakan pemerintah dan dampak masyarakat",
    "political_commentary_short": "Komentar politik Indonesia: SBY angkat bicara soal politik kotor dan peringatan presiden",
    "president_vice_president_lineup": "Jejak kekuasaan presiden dan wakil presiden Indonesia termasuk Jokowi dan Gibran",
    "food_healthy_review": "Review makanan sehat Indonesia bahan porsi dan cara masak",
    "food_taste_review": "Review kuliner Indonesia rasa tekstur porsi dan harga makanan",
    "film_story_lesson": "Alur cerita film pilihan tokoh, konflik keluarga, akibat, dan akhir yang tuntas",
    "measured_trend_lesson": "Topik sedang ramai dibicarakan orang Indonesia minggu ini dan penjelasan konteksnya",
    "game_story_competitive": "Mobile legends dan free fire cerita mabar comeback tim indonesia",
    "podcast_kisah_hidup": "Podcast kisah hidup indonesia obrolan jujur tentang pilihan dan pengalaman",
    "podcast_trend_terkini": "Podcast tren terkini indonesia obrolan topik hangat dan perbincangan",
    "hype_context": "Kenapa topik ini jadi perbincangan ramai dibicarakan orang indonesia minggu ini",
    "humor_inspiration": "Momen lucu olahraga Indonesia dengan pelajaran hidup yang tuntas",
    "people_constitution_watch": "Pengawasan konstitusi dan kelembagaan publik Indonesia",
}


@pytest.mark.parametrize("key", themes.PROFILES)
def test_requested_topic_reaches_search_and_configured_formats(key, monkeypatch):
    profile = themes.PROFILES[key]
    monkeypatch.setattr(api, "scheduled_news_hot_due", lambda: False)
    monkeypatch.setattr(api, "scheduled_cron_life_story_request", lambda: None)
    monkeypatch.setattr(api, "cron_editorial_enabled", lambda: False)
    monkeypatch.setattr(api, "scheduled_ryuundy_theme_profile", lambda: (key, profile))
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED", "true")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_PAIRED_LONG_COUNT", "1")
    monkeypatch.setenv("AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE", "false")
    request = api.scheduled_auto_viral_request()
    assert request.cron_theme_key == key and request.duration_filter == "any"
    assert request.theme_focus in profile["queries"]
    assert set(request.queries) <= set(profile["queries"])
    assert profile["long_role"] in api.auto_viral_format_perspective(request, long_form=True)
    assert profile["short_role"] in api.auto_viral_format_perspective(request, long_form=False)
    source = dict(url="https://www.youtube.com/watch?v=abcdefghijk", title=TITLES[key],
                  duration=1200, view_count=5000, license="Creative Commons Attribution license")
    captured = []
    monkeypatch.setattr(api, "wait_for_no_active_clipping_job", lambda: None)
    monkeypatch.setattr(api, "normalize_job_request", lambda request: request)
    monkeypatch.setattr(api, "queue_auto_viral_clip_job", lambda request:
        captured.append(request) or SimpleNamespace(id="short", request=request))
    short = api.create_auto_viral_clip_job(source, request, scheduled=True)
    if profile.get("short_only"):
        assert not request.create_paired_long_video
        assert not request.auto_publish_paired_long_video
        assert [r.clip_mode for r in captured] == ["short"]
        return
    short.candidates = [SimpleNamespace(start=10, end=45)]
    api.create_auto_viral_paired_long_job(source, request, short, wait_for_slot=False)
    assert [r.clip_mode for r in captured] == ["short", "highlight_5m"]
    assert captured[-1].cron_long_strategy and captured[-1].scheduled_theme_key == key
    for row in captured:
        assert not {"Islam", "KisahIslami", "KisahNyata"} & set(row.required_hashtags)
    if key == "domestic_politics":
        assert all(r.publication_review_required for r in captured)
        assert not request.auto_upload_youtube and not request.auto_upload_tiktok
        assert not request.auto_publish_paired_long_video


@pytest.mark.parametrize("key", themes.PROFILES)
def test_new_topics_participate_in_rotation(key, monkeypatch):
    for name in ("scheduled_podcast_trend_trial_profile",
                 "scheduled_islamic_animation_trial_profile", "scheduled_performance_winner_profile",
                 "scheduled_search_term_winner_profile"):
        monkeypatch.setattr(api, name, lambda: None)
    monkeypatch.setattr(api, "auto_viral_runs", {
        other: SimpleNamespace(trigger="schedule", created_at=datetime.now(timezone.utc).isoformat(),
                               request=SimpleNamespace(cron_theme_key=other))
        for other in api.RYUUNDY_CRON_THEME_PROFILES if other != key
    })
    assert api.scheduled_ryuundy_theme_profile()[0] == key


@pytest.mark.parametrize("key", themes.PROFILES)
def test_source_discovery_rejects_unrelated_theme(key, monkeypatch):
    monkeypatch.setattr(api, "cron_trend_score", lambda *a: (90, []))
    monkeypatch.setattr(api, "indonesian_language_score", lambda *a: 100)
    assert not api.cron_trend_candidate_rejection_reason({"title": TITLES[key]}, theme_key=key)
    assert api.cron_trend_candidate_rejection_reason(
        {"title": "Roblox mabar dan gameplay Indonesia"}, theme_key=key)


def test_felix_short_keeps_targeted_queries_on_reload_and_api_search(monkeypatch):
    key = themes.FELIX_SIAUW_THEME
    monkeypatch.setattr(api, "scheduled_news_hot_due", lambda: False)
    monkeypatch.setattr(api, "scheduled_cron_life_story_request", lambda: None)
    monkeypatch.setattr(api, "scheduled_ryuundy_theme_profile", lambda: (key, themes.PROFILES[key]))
    monkeypatch.setenv("VIRAL_CC_MAX_API_QUERIES", "1")
    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "test")
    monkeypatch.setenv("VIRAL_CC_FAST_API_QUERY", "ceramah umum indonesia")
    request = api.scheduled_auto_viral_request()
    restored = api.AutoViralRequest.model_validate(request.model_dump())
    assert restored.queries == request.queries
    monkeypatch.setitem(api.auto_viral_runs, "felix", SimpleNamespace(trigger="schedule", logs=[]))
    monkeypatch.setattr(api, "append_auto_viral_log", lambda *args: None)
    searched = []
    monkeypatch.setattr(api, "youtube_data_api_get",
                        lambda resource, params: searched.append((resource, params["q"])) or {"items": []})
    assert api.search_youtube_data_api_viral_sources(restored, "felix") == []
    assert searched == [("search", request.theme_focus)]
    assert api.cron_long_strategy.format_fit(key)["short"] is True
    assert api.cron_long_strategy.format_fit(key)["long"] is False


def test_felix_short_rejects_mentions_and_routes_kajian_metadata():
    key = themes.FELIX_SIAUW_THEME
    request = api.AutoViralRequest(cron_theme_key=key, require_creative_commons=False)
    assert api.cron_trend_candidate_rejection_reason(
        {"title": TITLES[key], "default_language": "id"}, theme_key=key) == ""
    for source in [
        {"title": "Kajian menjaga lisan", "description": "Link rekomendasi: Felix Siauw"},
        {"title": "Tanggapan tentang Ust. Felix Siauw"},
    ]:
        assert "Felix Siauw" in api.viral_search_hard_filter_rejection_reason(source, request)
        with pytest.raises(RuntimeError, match="Felix Siauw"):
            api.create_auto_viral_clip_job(source, request, scheduled=True)
    assert api.source_theme_hashtags({}, theme_key=key) == [
        "FelixSiauw", "KajianIslam", "DakwahIslam", "ShortsIndonesia"]
    assert api.classify_youtube_playlist("Menjaga Lisan Saat Marah", theme_key=key) == "Islam"


def test_political_commentary_short_is_short_native_political_lane():
    key = "political_commentary_short"
    profile = themes.PROFILES[key]
    assert api.RYUUNDY_CRON_THEME_PROFILES[key] is profile
    assert api.RYUUNDY_CRON_THEME_SIGNALS[key] is themes.SIGNALS[key]
    assert profile["short_only"] is True and profile["manual_review_required"] is True
    assert api.cron_long_strategy.format_fit(key)["short"] is True
    assert api.cron_long_strategy.format_fit(key)["long"] is False
    assert api.cron_trend_candidate_rejection_reason(
        {"title": TITLES[key], "default_language": "id"}, theme_key=key) == ""
    assert "SBY" in " ".join(profile["queries"])
    # Political lanes never auto-upload: fact, opinion and accusation separation
    # still needs a human before anything reaches the public.
    assert api.AutoViralRequest(cron_theme_key=key).auto_upload_youtube is False


def test_political_upload_flags_cannot_bypass_review_after_persisted_reload():
    request = api.AutoViralRequest(cron_theme_key="domestic_politics",
        auto_upload_youtube=True, auto_upload_tiktok=True, auto_publish_paired_long_video=True,
        create_paired_long_video=True, paired_long_video_count=1)
    restored = api.AutoViralRequest.model_validate(request.model_dump())
    assert restored.create_paired_long_video
    assert not restored.auto_upload_youtube and not restored.auto_upload_tiktok
    assert not restored.auto_publish_paired_long_video


def test_president_vice_president_lineup_is_short_native_political_lane():
    key = "president_vice_president_lineup"
    profile = themes.PROFILES[key]
    assert api.RYUUNDY_CRON_THEME_PROFILES[key] is profile
    assert api.RYUUNDY_CRON_THEME_SIGNALS[key] is themes.SIGNALS[key]
    assert profile["short_only"] is True and profile["manual_review_required"] is True
    assert api.cron_long_strategy.format_fit(key)["short"] is True
    assert api.cron_long_strategy.format_fit(key)["long"] is False
    assert api.cron_trend_candidate_rejection_reason(
        {"title": TITLES[key], "default_language": "id"}, theme_key=key) == ""
    assert "jokowi" in " ".join(query.lower() for query in profile["queries"])
    # Political lanes never auto-upload: fact, opinion and accusation separation
    # still needs a human before anything reaches the public.
    assert api.AutoViralRequest(cron_theme_key=key).auto_upload_youtube is False


def test_mystery_does_not_invent_true_story_attribution():
    assert "KisahNyata" not in api.source_theme_hashtags(
        {"title": "Pengalaman misteri"}, theme_key="mystery_story", long_form=True)


def test_compose_capability_contract_reports_all_requested_topics():
    contract = api.get_cron_long_strategy()
    assert contract["version"] == 2 and contract["semantic_story_review_required"]
    profiles = {p["key"]: p for p in contract["themes"]}
    assert {"mystery_story", *themes.PROFILES} <= profiles.keys()
    assert profiles["domestic_politics"]["manual_review_required"]
    assert not contract["future_views_guaranteed"]
