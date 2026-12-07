"""Editorial intensity must stay bounded, deterministic and rebuild-safe."""
import json

import pytest

import clipper
import editorial_elevation


@pytest.fixture(autouse=True)
def isolate_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(
        editorial_elevation, "PROFILE_PATH", tmp_path / "editorial_profile.json"
    )
    monkeypatch.delenv("CLIPFORGE_EDITORIAL_INTENSITY", raising=False)


def test_default_profile_is_standard_and_bounded():
    profile = editorial_elevation.resolve_profile()
    assert profile["intensity"] == "standard"
    assert profile["source"] == "default"
    assert profile["emphasis_beats"] == 2
    assert profile["camera_payoff_anchor"] is True
    assert 0.7 <= profile["camera_cut_scale"] <= 1.35


def test_environment_intensity_and_legacy_aliases(monkeypatch):
    monkeypatch.setenv("CLIPFORGE_EDITORIAL_INTENSITY", "high")
    profile = editorial_elevation.resolve_profile()
    assert profile["intensity"] == "expressive"
    assert profile["emphasis_beats"] == 3
    assert profile["camera_cut_scale"] > 1.0


def test_unknown_intensity_falls_back_instead_of_raising(monkeypatch):
    monkeypatch.setenv("CLIPFORGE_EDITORIAL_INTENSITY", "cinematic")
    profile = editorial_elevation.resolve_profile()
    assert profile["intensity"] == "standard"


def test_numeric_overrides_are_clamped():
    profile = editorial_elevation.normalize_profile(
        {
            "intensity": "expressive",
            "camera_cut_scale": 99,
            "camera_zoom_scale": 0.01,
            "emphasis_beats": 9,
        }
    )
    assert profile["camera_cut_scale"] == 1.35
    assert profile["camera_zoom_scale"] == 0.8
    assert profile["emphasis_beats"] == 4


def test_non_numeric_and_boolean_overrides_are_ignored():
    profile = editorial_elevation.normalize_profile(
        {"intensity": "standard", "camera_cut_scale": True, "emphasis_beats": "x"}
    )
    assert profile["camera_cut_scale"] == 1.0
    assert profile["emphasis_beats"] == 2


def test_save_persists_and_reloads_operator_file():
    saved = editorial_elevation.save_profile({"intensity": "calm", "emphasis_beats": 1})
    assert saved["intensity"] == "calm"
    assert saved["source"] == "operator_file"
    on_disk = json.loads(editorial_elevation.PROFILE_PATH.read_text())
    assert on_disk["intensity"] == "calm"
    assert editorial_elevation.resolve_profile()["emphasis_beats"] == 1


def test_save_rejects_unknown_intensity():
    with pytest.raises(ValueError):
        editorial_elevation.save_profile({"intensity": "hollywood"})


def test_corrupt_operator_file_does_not_break_renders():
    editorial_elevation.PROFILE_PATH.write_text("{not json", encoding="utf-8")
    profile = editorial_elevation.resolve_profile()
    assert profile["intensity"] == "standard"


def test_select_beats_filters_range_spacing_and_cap():
    beats = editorial_elevation.select_beats(
        [1.0, 1.2, 3.0, 3.05, 99.0, "bad", 2.0], 12.0, limit=3, min_gap=1.15
    )
    assert beats == [1.0, 3.0]
    assert editorial_elevation.select_beats(None, 10.0) == []


def test_select_beats_is_idempotent():
    once = editorial_elevation.select_beats([2.0, 5.0, 8.0], 20.0, limit=3)
    twice = editorial_elevation.select_beats(once, 20.0, limit=3)
    assert once == twice


def test_intensity_scales_camera_plan_bounds():
    standard = editorial_elevation.normalize_profile({"intensity": "standard"})
    calm = editorial_elevation.normalize_profile({"intensity": "calm"})
    expressive = editorial_elevation.normalize_profile({"intensity": "expressive"})
    assert editorial_elevation.camera_cut_limit(5, standard) == 5
    assert editorial_elevation.camera_cut_limit(5, calm) == 4
    assert editorial_elevation.camera_cut_limit(5, expressive) == 6
    assert editorial_elevation.camera_cut_limit(50, expressive) == 8
    assert editorial_elevation.camera_min_gap(5.0, expressive) < 5.0
    assert editorial_elevation.camera_target_cadence(9.5, expressive) < 9.5
    assert 16 <= 34 * editorial_elevation.camera_zoom_scale(expressive) <= 60


def _clip(duration=40.0, index=1):
    return clipper.ClipCandidate(
        index=index,
        start=0.0,
        end=duration,
        duration=duration,
        score=80,
        title="Judul",
        reason="test",
        text="hook di awal akhirnya selesai",
    )


def _segments():
    return [
        clipper.TranscriptSegment(2.0, 3.2, "kenapa ini terjadi"),
        clipper.TranscriptSegment(14.0, 15.4, "aku coba pikirkan"),
        clipper.TranscriptSegment(26.0, 27.2, "bayangkan kalau begitu"),
        clipper.TranscriptSegment(36.0, 37.4, "akhirnya semuanya selesai"),
    ]


def test_virtual_camera_reserves_a_payoff_beat():
    cues = clipper.virtual_camera_angle_cues(
        _clip(40.0), _segments(), limit=5, min_gap=4.4, target_cadence=9.5
    )
    assert cues
    assert any(cue.start >= 40.0 * 0.55 for cue in cues)
    for cue in cues:
        assert 1.65 <= cue.start <= 40.0 - 0.35
        assert cue.end <= 40.0
        assert cue.end > cue.start


def test_virtual_camera_respects_spacing_and_limit():
    cues = clipper.virtual_camera_angle_cues(
        _clip(90.0), _segments() + [
            clipper.TranscriptSegment(52.0, 53.0, "tiba tiba bahaya"),
            clipper.TranscriptSegment(70.0, 71.0, "ternyata rahasianya"),
        ],
        limit=3, min_gap=5.2, target_cadence=9.5,
    )
    starts = sorted(cue.start for cue in cues)
    assert len(starts) <= 3
    assert all(b - a >= 5.2 for a, b in zip(starts, starts[1:]))


def test_virtual_camera_zoom_scaling_stays_safe():
    cues = clipper.virtual_camera_angle_cues(
        _clip(40.0), _segments(), limit=5, min_gap=4.4, target_cadence=9.5,
        zoom_scale=1.2,
    )
    assert cues
    for cue in cues:
        assert 16 <= cue.zoom_pixels <= 60


def test_payoff_anchor_can_be_turned_off_for_restrained_modes():
    cues = clipper.virtual_camera_angle_cues(
        _clip(12.5), _segments(), limit=1, min_gap=9.0, target_cadence=9.5,
        reserve_payoff=False,
    )
    assert len(cues) <= 1


def test_api_roundtrip_uses_the_isolated_profile():
    import api
    from fastapi import HTTPException

    assert api.get_editorial_elevation()["intensity"] == "standard"
    saved = api.set_editorial_elevation(
        {"intensity": "expressive", "emphasis_beats": 3}
    )
    assert saved["intensity"] == "expressive"
    assert saved["emphasis_beats"] == 3
    with pytest.raises(HTTPException) as excinfo:
        api.set_editorial_elevation({"intensity": "blockbuster"})
    assert excinfo.value.status_code == 400
