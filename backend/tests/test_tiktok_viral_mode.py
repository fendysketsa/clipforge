"""TikTok viral structure is a bounded experiment, never a view guarantee."""
import pytest

import tiktok_strategy as strategy


def test_mode_off_and_always_respect_the_operator_switch(monkeypatch):
    monkeypatch.setenv("TIKTOK_VIRAL_MODE", "off")
    assert not any(strategy.viral_active(f"clip-{i}") for i in range(40))
    monkeypatch.setenv("TIKTOK_VIRAL_MODE", "always")
    assert all(strategy.viral_active(f"clip-{i}") for i in range(40))


def test_rotating_mode_keeps_the_normal_mode_alongside_viral(monkeypatch):
    monkeypatch.setenv("TIKTOK_VIRAL_MODE", "rotating")
    monkeypatch.setenv("TIKTOK_VIRAL_EVERY_N", "3")
    flags = [strategy.viral_active(f"clip-{i}") for i in range(60)]
    assert 0 < sum(flags) < len(flags)


def test_viral_package_changes_structure_without_claiming_reach():
    base = dict(title="Hukum menyia-nyiakan shalat", hook="Apa yang terjadi bila shalat ditinggalkan?",
                text="Penjelasan ringkas dari sumber kajian.", stable_key="clip-viral")
    normal = strategy.build_tiktok_strategy(**base, viral=False)
    viral = strategy.build_tiktok_strategy(**base, viral=True)
    assert normal["mode"] == "normal" and normal["hook_window_seconds"] == 3
    assert viral["mode"] == "viral_structure" and viral["hook_window_seconds"] == 2
    assert viral["views_guaranteed"] is False
    assert viral["viral_reference_min_views"] == strategy.VIRAL_REFERENCE_MIN_VIEWS
    assert any("tidak ada klaim views" in row.casefold() for row in viral["guardrails"])
    assert viral["opening_hook"] != normal["opening_hook"]


def test_permissioned_youtube_repost_requires_real_written_permission_evidence():
    import api

    allowed = api.ClipJobRequest(url="https://www.youtube.com/watch?v=abcdefghijk",
        confirm_source_rights=True,
        source_rights_evidence="Izin tertulis dari pemilik video untuk diposting ulang ke TikTok.")
    assert api.tiktok_permissioned_repost_ok(allowed) is True
    assert api.tiktok_permissioned_repost_ok(allowed.model_copy(update={"confirm_source_rights": False})) is False
    assert api.tiktok_permissioned_repost_ok(allowed.model_copy(update={"source_rights_evidence": "izin"})) is False
