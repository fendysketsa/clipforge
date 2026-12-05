from datetime import datetime, timedelta, timezone

import pytest

import daily_boost


NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)


def video(
    video_id: str,
    *,
    views: int,
    days_old: int = 30,
    duration: float = 600,
    title: str = "",
    privacy: str = "public",
) -> dict:
    published = NOW - timedelta(days=days_old)
    return {
        "id": video_id,
        "title": title or f"Video {video_id}",
        "description": "Deskripsi sumber yang menjelaskan isi video asli.",
        "published_at": published.isoformat(),
        "duration": duration,
        "view_count": views,
        "like_count": max(1, views // 20),
        "comment_count": max(1, views // 200),
        "privacy_status": privacy,
    }


def test_plan_returns_one_remix_and_one_repair_for_the_weakest_and_strongest():
    videos = [
        video("weakvideo", views=150),
        video("midvideo1", views=900),
        video("topvideo1", views=4000),
    ]
    state = daily_boost.empty_state()
    plan = daily_boost.plan_day(state, videos, now=NOW)

    assert [action["kind"] for action in plan["actions"]] == ["repair", "remix"]
    assert plan["actions"][0]["video_id"] == "weakvideo"
    assert plan["actions"][1]["video_id"] == "topvideo1"
    assert plan["per_day"] == 2
    assert plan["remaining"] == 2


def test_hard_cap_is_two_even_when_more_is_requested():
    videos = [video(f"video{i}", views=100 * (i + 1)) for i in range(6)]
    plan = daily_boost.plan_day(daily_boost.empty_state(), videos, now=NOW, per_day=7)
    assert plan["per_day"] == 2
    assert len(plan["actions"]) == 2


def test_short_private_and_fresh_videos_are_not_candidates():
    videos = [
        video("short0001", views=5000, duration=45),
        video("private01", views=5000, privacy="private"),
        video("fresh0001", views=5000, days_old=1),
    ]
    plan = daily_boost.plan_day(daily_boost.empty_state(), videos, now=NOW)
    assert plan["actions"] == []
    assert plan["candidate_count"] == 0


def test_remix_and_repair_do_not_share_one_source():
    videos = [
        video("onlyvideo", views=1000),
        video("second001", views=1200),
    ]
    plan = daily_boost.plan_day(daily_boost.empty_state(), videos, now=NOW)
    ids = [action["video_id"] for action in plan["actions"]]
    assert len(ids) == len(set(ids))
    assert set(ids) == {"onlyvideo", "second001"}


def test_single_candidate_never_plans_both_slots_for_one_source():
    plan = daily_boost.plan_day(
        daily_boost.empty_state(), [video("onlyvideo", views=1000)], now=NOW
    )
    assert [action["kind"] for action in plan["actions"]] == ["repair"]


def test_existing_slots_are_not_replanned_the_same_day():
    state = daily_boost.empty_state()
    videos = [video("weakvideo", views=100), video("topvideo1", views=5000)]
    plan = daily_boost.plan_day(state, videos, now=NOW)
    for action in plan["actions"]:
        assert daily_boost.claim_action(state, "2026-12-05", action)
        daily_boost.update_action(
            state,
            "2026-12-05",
            kind=action["kind"],
            video_id=action["video_id"],
            status="completed",
        )

    again = daily_boost.plan_day(state, videos, now=NOW)
    assert again["actions"] == []
    assert again["remaining"] == 0


def test_failed_action_frees_the_slot_but_never_allows_a_third():
    state = daily_boost.empty_state()
    day = "2026-12-05"
    first = daily_boost.plan_day(state, [video("weakvideo", views=100), video("topvideo1", views=9000)], now=NOW)
    for action in first["actions"]:
        assert daily_boost.claim_action(state, day, action)

    failed = daily_boost.actions_for_day(state, day)[0]
    daily_boost.update_action(
        state, day, kind=failed["kind"], video_id=failed["video_id"], status="failed"
    )
    assert daily_boost.remaining_slots(state, day) == 1

    retry = daily_boost.plan_day(state, [video("weakvideo", views=100), video("topvideo1", views=9000)], now=NOW)
    assert [action["kind"] for action in retry["actions"]] == [failed["kind"]]

    assert daily_boost.claim_action(state, day, retry["actions"][0])
    assert daily_boost.remaining_slots(state, day) == 0
    assert not daily_boost.claim_action(
        state,
        day,
        {"kind": "repair" if failed["kind"] == "remix" else "remix", "video_id": "another001"},
    )


def test_cooldown_skips_recent_remix_sources():
    state = daily_boost.empty_state()
    yesterday = (datetime.fromisoformat("2026-12-04")).date().isoformat()
    state["days"][yesterday] = {
        "actions": [
            {"kind": "remix", "video_id": "topvideo1", "status": "completed"},
            {"kind": "repair", "video_id": "weakvideo", "status": "completed"},
        ]
    }
    videos = [
        video("weakvideo", views=100),
        video("topvideo1", views=9000),
        video("second001", views=3000),
    ]
    plan = daily_boost.plan_day(state, videos, now=NOW)
    remix = next(action for action in plan["actions"] if action["kind"] == "remix")
    repair = next(action for action in plan["actions"] if action["kind"] == "repair")
    assert remix["video_id"] != "topvideo1"
    assert repair["video_id"] != "weakvideo"


def test_claim_rejects_duplicate_kind_or_source_without_consuming_a_slot():
    state = daily_boost.empty_state()
    day = "2026-12-05"
    action = {"kind": "remix", "video_id": "topvideo1"}
    assert daily_boost.claim_action(state, day, action)
    assert not daily_boost.claim_action(state, day, {"kind": "remix", "video_id": "other0001"})
    assert not daily_boost.claim_action(state, day, {"kind": "repair", "video_id": "topvideo1"})
    assert daily_boost.remaining_slots(state, day) == 1


def test_state_round_trip_and_prune(tmp_path):
    path = tmp_path / "daily_boost.json"
    state = daily_boost.empty_state()
    day = "2026-12-05"
    assert daily_boost.claim_action(state, day, {"kind": "repair", "video_id": "weakvideo"})
    daily_boost.save_state(path, state)

    loaded = daily_boost.load_state(path)
    assert len(daily_boost.actions_for_day(loaded, day)) == 1
    assert daily_boost.remaining_slots(loaded, day) == 1

    loaded["days"]["2025-01-01"] = {"actions": []}
    assert daily_boost.prune_state(loaded, today=NOW)
    assert "2025-01-01" not in loaded["days"]
    assert day in loaded["days"]


def test_corrupt_state_is_not_fatal(tmp_path):
    path = tmp_path / "daily_boost.json"
    path.write_text("{not json", encoding="utf-8")
    assert daily_boost.load_state(path) == daily_boost.empty_state()


def test_repair_manifest_reads_signals_from_a_plan_action():
    videos = [video("weakvideo", views=150), video("topvideo1", views=5000)]
    plan = daily_boost.plan_day(daily_boost.empty_state(), videos, now=NOW)
    action = next(item for item in plan["actions"] if item["kind"] == "repair")

    manifest = daily_boost.repair_manifest(
        action,
        copy=daily_boost.repair_copy(action),
        variants=[{"label": "A", "path": "/tmp/a.jpg", "url": "/outputs/a.jpg"}],
        day="2026-12-05",
        generated_at="2026-12-05T10:00:00+07:00",
    )

    assert manifest["video"]["id"] == action["video_id"]
    assert manifest["video"]["view_count"] == action["signals"]["view_count"]
    assert manifest["video"]["views_per_day"] == action["signals"]["views_per_day"]
    assert manifest["video"]["published_at"] == action["signals"]["published_at"]
    assert manifest["variants"][0]["url"] == "/outputs/a.jpg"


def test_repair_copy_stays_grounded_in_the_source():
    payload = {
        "title": "[FULL] Kisah Nyata Seorang Guru - YouTube",
        "description": "Guru itu kehilangan segalanya. Namun murid-muridnya kembali membantu.",
    }
    copy = daily_boost.repair_copy(payload)
    assert copy["eyebrow"] == "KISAH NYATA"
    assert "Kisah Nyata Seorang Guru" in copy["headline"]
    assert "Guru itu kehilangan segalanya" in copy["hook"]
    assert "YouTube" not in copy["headline"]
    assert "#" not in copy["headline"]


def test_candidate_views_per_day_uses_age_and_rejects_bad_payloads():
    candidate = daily_boost.normalize_candidate(video("abcdef12345", views=3000, days_old=30), now=NOW)
    assert candidate is not None
    assert candidate["views_per_day"] == pytest.approx(100.0, rel=0.02)
    assert daily_boost.normalize_candidate({"id": "../../etc", "duration": 600}, now=NOW) is None
    assert daily_boost.normalize_candidate({"id": "abcdef12345", "duration": "bad"}, now=NOW) is None


def test_analytics_signals_break_ties_toward_weak_ctr():
    videos = [
        dict(video("lowctr0001", views=1000), ctr=1.8),
        dict(video("highctr001", views=1000), ctr=9.5),
    ]
    plan = daily_boost.plan_day(daily_boost.empty_state(), videos, now=NOW)
    repair = next(action for action in plan["actions"] if action["kind"] == "repair")
    assert repair["video_id"] == "lowctr0001"
