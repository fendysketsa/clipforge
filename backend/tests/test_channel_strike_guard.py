"""The strike guard must block reuse and force Private without touching renders."""
import json
from datetime import datetime, timezone

import pytest

import api
import channel_safety
import source_rights


SOURCE_ID = "ABCDEFGHIJK"
SOURCE_URL = f"https://www.youtube.com/watch?v={SOURCE_ID}"
TRUSTED_CHANNEL = "UC" + "B" * 22
GUARD_ENV = {
    "CHANNEL_STRIKE_GUARD": "true",
    "CHANNEL_STRIKE_COUNT": "1",
    "CHANNEL_STRIKE_DATE": "2026-12-07",
    "CHANNEL_STRIKE_CLAIMANT": "Dunia Farash ROBLOX",
    "CHANNEL_STRIKE_EXPIRES_AT": "2027-03-07",
}


def enable_guard(monkeypatch, **overrides):
    for name in (
        "CHANNEL_STRIKE_GUARD",
        "CHANNEL_STRIKE_COUNT",
        "CHANNEL_STRIKE_DATE",
        "CHANNEL_STRIKE_CLAIMANT",
        "CHANNEL_STRIKE_EXPIRES_AT",
        "CHANNEL_STRIKE_GUARD_BLOCK_TERMS",
        "CHANNEL_STRIKE_GUARD_PRIVATE_FIRST",
        "YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS",
        "YOUTUBE_REFERENCE_ONLY_SOURCE_CHANNEL_IDS",
        "YOUTUBE_COPYRIGHT_HIGH_RISK_TERMS",
        "YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD",
        "YOUTUBE_CHANNEL_RECOVERY_MODE",
    ):
        monkeypatch.delenv(name, raising=False)
    values = {**GUARD_ENV, **overrides}
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def cc_source(**changes):
    return {
        "id": SOURCE_ID,
        "url": SOURCE_URL,
        "title": "Belajar sabar di pagi hari",
        "uploader": "Kanal Nasihat Harian",
        "channel_id": "UC" + "C" * 22,
        "license": "Creative Commons Attribution license (reuse allowed)",
        **changes,
    }


def test_guard_is_off_until_operator_enables_it(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    assert channel_safety.guard_status()["state"] == "off"
    assert source_rights.source_rights_risk_reasons(cc_source()) == []


def test_active_guard_blocks_third_party_reuse(monkeypatch):
    enable_guard(monkeypatch)
    reasons = source_rights.source_rights_risk_reasons(cc_source())
    assert reasons
    assert "Guard strike hak cipta aktif" in reasons[0]


def test_active_guard_flags_known_claimant_terms(monkeypatch):
    enable_guard(monkeypatch)
    reasons = source_rights.source_rights_risk_reasons(
        cc_source(title="Roblox gameplay seru", uploader="Dunia Farash ROBLOX")
    )
    assert any("daftar klaim berisiko" in reason for reason in reasons)
    assert any("roblox" in reason for reason in reasons)


def test_trusted_channel_with_recorded_rights_still_passes(monkeypatch):
    enable_guard(monkeypatch, YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS=TRUSTED_CHANNEL)
    metadata = cc_source(channel_id=TRUSTED_CHANNEL)
    assert source_rights.source_rights_risk_reasons(metadata) == []


def test_expiry_date_requires_operator_studio_verification(monkeypatch):
    enable_guard(monkeypatch)
    expired = datetime(2027, 3, 8, tzinfo=timezone.utc)
    status = channel_safety.guard_status(expired)
    assert status["state"] == "awaiting_studio_verification"
    assert status["active"] is True
    assert status["days_remaining"] == 0
    assert channel_safety.guard_forced_visibility("public", expired) == "private"


def test_emergency_stop_holds_new_youtube_admissions(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_COUNT="2")
    with pytest.raises(api.HTTPException) as denied:
        api.create_youtube_upload_record(
            "not-needed", api.YouTubeUploadRequest(clip_url="/outputs/test/clip.mp4"),
        )
    assert denied.value.status_code == 409
    assert channel_safety.guard_status()["emergency_stop"] is True


def test_recovery_source_requires_exact_ownership_evidence(monkeypatch):
    enable_guard(monkeypatch)
    monkeypatch.setattr(source_rights, "youtube_source_rights_record", lambda _: {"basis": "written_permission"})
    assert source_rights.recovery_source_issue(SOURCE_URL)
    monkeypatch.setattr(source_rights, "youtube_source_rights_record", lambda _: {"basis": "ownership"})
    assert source_rights.recovery_source_issue(SOURCE_URL) is None
    assert api.daily_cron_targets() == {"scheduled_short": 0, "private_short": 2, "long": 0}


def test_emergency_admin_notification_has_one_durable_attempt(monkeypatch, tmp_path):
    enable_guard(monkeypatch, CHANNEL_STRIKE_COUNT="2")
    monkeypatch.setenv("TELEGRAM_OWNER_ID", "123")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    calls = []

    def notify(message, *, owner_only):
        calls.append((message, owner_only))
        return True

    monkeypatch.setattr(api, "send_telegram_alert", notify)
    api.notify_channel_recovery_emergency_once()
    api.notify_channel_recovery_emergency_once()
    assert calls == [(channel_safety.EMERGENCY_STOP_REASON, True)]


def test_guard_reports_days_remaining(monkeypatch):
    enable_guard(monkeypatch)
    status = channel_safety.guard_status(datetime(2026, 12, 7, 12, tzinfo=timezone.utc))
    assert status["strike_count"] == 1
    assert status["claimant"] == "Dunia Farash ROBLOX"
    assert 89 <= status["days_remaining"] <= 90


def test_guard_forces_private_even_when_public_is_allowed(monkeypatch):
    enable_guard(monkeypatch, YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD="true")
    assert api.safe_youtube_visibility("public") == "private"
    assert api.safe_youtube_visibility("unlisted") == "private"


def test_guard_can_be_asked_to_allow_public_without_disabling_source_gate(monkeypatch):
    enable_guard(
        monkeypatch,
        YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD="true",
        CHANNEL_STRIKE_GUARD_PRIVATE_FIRST="false",
    )
    assert api.safe_youtube_visibility("public") == "public"
    assert source_rights.source_rights_risk_reasons(cc_source())


def test_upload_admission_blocks_unrecorded_source_while_guarded(monkeypatch):
    enable_guard(monkeypatch)
    job = api.ClipJob(
        id="job",
        status="completed",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=api.ClipJobRequest(url=SOURCE_URL),
    )
    assert api.youtube_job_source_rights_issue(job) == channel_safety.guard_source_reason()


def test_upload_admission_leaves_original_content_alone(monkeypatch):
    enable_guard(monkeypatch)
    job = api.ClipJob(
        id="job",
        status="completed",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=api.ClipJobRequest(url="", clip_mode="long_animate"),
    )
    assert api.youtube_job_source_rights_issue(job) is None


def test_private_first_can_be_disabled_by_configuration(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD_PRIVATE_FIRST="false")
    assert channel_safety.guard_status()["enforced_visibility"] == "configured"


def queued_upload(**changes):
    return api.YouTubeUploadJob(
        id="up",
        source_job_id="job",
        clip_url="/app/outputs/clip.mp4",
        clip_name="clip.mp4",
        status="queued",
        created_at=api.now_iso(),
        updated_at=api.now_iso(),
        title="Judul",
        **changes,
    )


def test_queued_public_upload_is_demoted_and_unscheduled(monkeypatch):
    enable_guard(monkeypatch)
    updates = api.youtube_guard_visibility_updates(
        queued_upload(visibility="public", publish_at="2026-12-09T09:00:00+00:00")
    )
    assert updates["visibility"] == "private"
    assert updates["publish_at"] is None
    assert any("STRIKE_GUARD" in line for line in updates["logs"])


def test_queued_private_upload_is_left_untouched(monkeypatch):
    enable_guard(monkeypatch)
    assert api.youtube_guard_visibility_updates(queued_upload(visibility="private")) == {}


def test_dry_run_upload_is_not_rewritten(monkeypatch):
    enable_guard(monkeypatch)
    assert api.youtube_guard_visibility_updates(queued_upload(visibility="public", dry_run=True)) == {}


def test_queue_demotion_is_inert_when_guard_is_off(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    assert api.youtube_guard_visibility_updates(queued_upload(visibility="public")) == {}


def write_upload_hold(paused: bool, **extra) -> None:
    channel_safety.YOUTUBE_UPLOAD_CONTROL_PATH.write_text(
        json.dumps({"paused": paused, **extra}), encoding="utf-8"
    )


def test_operator_hold_contains_the_risk_while_guard_is_off(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(True, reason="Fokus Facebook", review_on="2027-03-12")
    status = channel_safety.guard_status()
    assert status["state"] == "off"
    assert status["risk"] == "contained_by_upload_hold"
    assert status["upload_paused"] is True
    assert status["resume_blocked_reason"]


def test_guard_off_without_a_hold_is_reported_as_exposed(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(False)
    status = channel_safety.guard_status()
    assert status["risk"] == "exposed"
    assert channel_safety.upload_resume_block_reason()


def test_missing_hold_file_does_not_crash_status(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    channel_safety.YOUTUBE_UPLOAD_CONTROL_PATH.unlink(missing_ok=True)
    status = channel_safety.guard_status()
    assert status["upload_paused"] is False
    assert status["upload_hold"] == {}
    assert status["risk"] == "exposed"


def test_guard_on_clears_the_resume_interlock(monkeypatch):
    enable_guard(monkeypatch)
    write_upload_hold(False)
    status = channel_safety.guard_status()
    assert status["risk"] == "guarded"
    assert status["resume_blocked_reason"] is None


def test_expired_strike_allows_unguarded_resume(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(False)
    after = datetime(2027, 3, 8, 6, 0, tzinfo=timezone.utc)
    assert channel_safety.upload_resume_block_reason(after) is None
    status = channel_safety.guard_status(after)
    assert status["risk"] == "clear"
    assert status["days_remaining"] == 0


def test_resume_block_names_days_and_the_exact_fix(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    reason = channel_safety.upload_resume_block_reason(
        datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)
    )
    assert "sisa 82 hari" in reason
    assert "CHANNEL_STRIKE_GUARD=true" in reason


class _StubUpload:
    dry_run = False


def test_upload_boundary_refuses_to_resume_without_the_guard(monkeypatch):
    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(False)
    assert api.youtube_upload_content_issue(_StubUpload())


def test_private_publication_gate_honours_the_upload_hold(monkeypatch):
    import youtube_private_publication as publication

    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(True, reason="Fokus Facebook", review_on="2027-03-12")
    assert publication.gate_reason() == channel_safety.youtube_upload_pause_reason()


def test_private_publication_gate_blocks_unguarded_resume(monkeypatch):
    import youtube_private_publication as publication

    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(False)
    assert "CHANNEL_STRIKE_GUARD=true" in publication.gate_reason()


def test_private_publication_gate_reopens_after_the_strike_window(monkeypatch):
    import youtube_private_publication as publication

    enable_guard(monkeypatch, CHANNEL_STRIKE_GUARD="false")
    write_upload_hold(False)
    monkeypatch.setattr(channel_safety, "_now", lambda: datetime(2027, 6, 1, tzinfo=timezone.utc))
    assert publication.gate_reason() in {"", "Publikasi otomatis dijeda."}
