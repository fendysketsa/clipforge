from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

import api
import daily_boost


NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)


def video(video_id: str, *, views: int, days_old: int = 30, duration: float = 600) -> dict:
    return {
        "id": video_id,
        "title": f"Kisah Nyata {video_id}",
        "description": "Deskripsi sumber yang menjelaskan isi video asli.",
        "published_at": (NOW - timedelta(days=days_old)).isoformat(),
        "duration": duration,
        "view_count": views,
        "privacy_status": "public",
    }


@pytest.fixture
def boost_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DAILY_BOOST_ENABLED", "true")
    monkeypatch.setenv("DAILY_BOOST_PER_DAY", "2")
    monkeypatch.setenv("DAILY_BOOST_START_HOUR_WIB", "0")
    monkeypatch.setenv("DAILY_BOOST_STATE_PATH", str(tmp_path / "daily_boost.json"))
    monkeypatch.setenv("DAILY_BOOST_CACHE_TTL_SECONDS", "60")
    monkeypatch.setenv("YOUTUBE_TARGET_CHANNEL_ID", "UCtestchannel")
    monkeypatch.setattr(api, "_daily_boost_last_attempt", 0.0)
    monkeypatch.setattr(
        api,
        "daily_boost_channel_videos",
        lambda force=False: (
            [video("weakvideo", views=150), video("topvideo1", views=5000)],
            "",
        ),
    )
    return tmp_path


def test_snapshot_exposes_a_two_slot_budget(boost_env):
    snapshot = api.daily_boost_snapshot()
    assert snapshot["enabled"] is True
    assert snapshot["per_day"] == 2
    assert snapshot["hard_max_per_day"] == 2
    assert snapshot["remaining"] == 2
    assert [action["kind"] for action in snapshot["plan"]] == ["repair", "remix"]
    assert snapshot["channel_id"] == "UCtestchannel"


def test_execute_runs_exactly_two_actions_then_stops(boost_env, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        api,
        "daily_boost_start_remix",
        lambda action: calls.append("remix") or {"job_id": "job-remix", "status": "queued"},
    )
    monkeypatch.setattr(
        api,
        "daily_boost_prepare_repair",
        lambda action, day: calls.append("repair")
        or {"status": "ready_for_review", "artifacts": ["/tmp/thumb.jpg"]},
    )

    first = api.daily_boost_execute(force=True)
    assert first["remaining"] == 0
    assert sorted(calls) == ["remix", "repair"]
    assert {item["status"] for item in first["executed"]} == {"queued", "ready_for_review"}

    second = api.daily_boost_execute(force=True)
    assert second["status"] == "complete"
    assert len(calls) == 2


def test_per_day_is_hard_capped_at_two(monkeypatch):
    monkeypatch.setenv("DAILY_BOOST_PER_DAY", "9")
    assert api.daily_boost_per_day() == 2
    monkeypatch.setenv("DAILY_BOOST_PER_DAY", "0")
    assert api.daily_boost_per_day() == 1


def test_failed_action_does_not_allow_a_third_slot(boost_env, monkeypatch):
    calls = {"remix": 0, "repair": 0}

    def fail_once(action):
        calls["remix"] += 1
        if calls["remix"] == 1:
            raise RuntimeError("worker sibuk")
        return {"job_id": "job-remix", "status": "queued"}

    monkeypatch.setattr(api, "daily_boost_start_remix", fail_once)
    monkeypatch.setattr(
        api,
        "daily_boost_prepare_repair",
        lambda action, day: calls.__setitem__("repair", calls["repair"] + 1)
        or {"status": "ready_for_review", "artifacts": []},
    )

    result = api.daily_boost_execute(force=True)
    assert result["remaining"] == 1
    statuses = {item["kind"]: item["status"] for item in result["actions"]}
    assert statuses["remix"] == "failed"
    assert statuses["repair"] == "ready_for_review"

    retry = api.daily_boost_execute(force=True)
    assert retry["remaining"] == 0
    assert calls == {"remix": 2, "repair": 1}
    assert not daily_boost.claim_action(
        api.daily_boost_load_state(),
        api.daily_boost.day_key(),
        {"kind": "remix", "video_id": "another001"},
        per_day=2,
    )


def test_busy_short_worker_leaves_remix_unclaimed(boost_env, monkeypatch):
    monkeypatch.setattr(api, "daily_boost_short_worker_busy", lambda: True)
    monkeypatch.setattr(
        api,
        "daily_boost_prepare_repair",
        lambda action, day: {"status": "ready_for_review", "artifacts": []},
    )
    monkeypatch.setattr(
        api,
        "daily_boost_start_remix",
        lambda action: (_ for _ in ()).throw(AssertionError("remix must not start")),
    )

    result = api.daily_boost_execute(force=True)

    assert [action["kind"] for action in result["actions"]] == ["repair"]
    assert result["remaining"] == 1
    assert all(action["kind"] != "remix" for action in result["actions"])


def test_lost_race_with_short_worker_is_deferred_not_failed(boost_env, monkeypatch):
    monkeypatch.setattr(api, "daily_boost_short_worker_busy", lambda: False)
    monkeypatch.setattr(
        api,
        "daily_boost_prepare_repair",
        lambda action, day: {"status": "ready_for_review", "artifacts": []},
    )

    def busy(action):
        raise RuntimeError("Proses clipping lain baru saja dimulai")

    monkeypatch.setattr(api, "daily_boost_start_remix", busy)

    result = api.daily_boost_execute(force=True)

    remix = [action for action in result["actions"] if action["kind"] == "remix"]
    assert remix and remix[-1]["status"] == "deferred"
    assert result["remaining"] == 1


def test_endpoint_rejects_disabled_run_without_force(boost_env, monkeypatch):
    monkeypatch.setenv("DAILY_BOOST_ENABLED", "false")
    with pytest.raises(HTTPException) as error:
        api.run_daily_boost(force=False)
    assert error.value.status_code == 409


def test_remix_duration_never_drops_below_product_floor(monkeypatch):
    monkeypatch.setenv("DAILY_BOOST_REMIX_MIN_SECONDS", "10")
    monkeypatch.setenv("DAILY_BOOST_REMIX_MAX_SECONDS", "15")
    minimum, maximum = api.daily_boost_remix_duration()
    assert minimum == float(api.SHORT_GROWTH_MIN_SECONDS)
    assert maximum == float(api.SHORT_DEFAULT_MAX_SECONDS)


def test_old_repair_outputs_are_pruned_but_fresh_and_unknown_folders_survive(monkeypatch, tmp_path):
    monkeypatch.setenv("DAILY_BOOST_OUTPUT_RETENTION_DAYS", "30")
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)
    old = tmp_path / "daily_boost" / "2020-01-01" / "repair-abcdef12345"
    old.mkdir(parents=True)
    (old / "thumbnail-A.jpg").write_text("x", encoding="utf-8")
    fresh = tmp_path / "daily_boost" / api.daily_boost.day_key() / "repair-abcdef12345"
    fresh.mkdir(parents=True)
    unknown = tmp_path / "daily_boost" / "not-a-day"
    unknown.mkdir()

    api.daily_boost_prune_outputs()

    assert not old.exists()
    assert fresh.exists()
    assert unknown.exists()


def test_channel_video_payload_keeps_exact_published_at_and_privacy(monkeypatch):
    def fake_get(path, params):
        if path == "channels":
            return {"items": [{"id": "UCx", "contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "abcdef12345"}}]}
        if path == "videos":
            return {
                "items": [
                    {
                        "id": "abcdef12345",
                        "snippet": {
                            "title": "Kisah Nyata",
                            "description": "Deskripsi",
                            "publishedAt": "2026-11-01T03:00:00Z",
                        },
                        "statistics": {"viewCount": "1000"},
                        "contentDetails": {"duration": "PT10M"},
                        "status": {"privacyStatus": "public"},
                    }
                ]
            }
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(api, "youtube_data_api_get", fake_get)
    videos = api.daily_boost_uploaded_videos("UCx")
    assert videos[0]["id"] == "abcdef12345"
    assert videos[0]["published_at"] == "2026-11-01T03:00:00Z"
    assert videos[0]["privacy_status"] == "public"
    assert videos[0]["duration"] == 600
    candidate = api.daily_boost.normalize_candidate(videos[0], now=NOW)
    assert candidate is not None
    assert candidate["id"] == "abcdef12345"
