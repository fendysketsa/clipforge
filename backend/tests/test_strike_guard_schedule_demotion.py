"""The live strike guard only changes existing video IDs on copyright hold."""
from datetime import datetime, timedelta, timezone
import json

import api

FUTURE = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
PAST = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
VIDEO_ID = "AbCdEfGhIjK"
VIDEO_URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


def enable_guard(monkeypatch):
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    monkeypatch.setenv("CHANNEL_STRIKE_COUNT", "1")
    monkeypatch.setenv("CHANNEL_STRIKE_DATE", "2026-12-07")
    monkeypatch.setenv("CHANNEL_STRIKE_CLAIMANT", "Dunia Farash ROBLOX")
    monkeypatch.setenv("CHANNEL_STRIKE_EXPIRES_AT", "2099-03-07")


def upload(upload_id="up", *, publish_at=FUTURE, video_url=VIDEO_URL, logs=(), status="completed"):
    return api.YouTubeUploadJob(
        id=upload_id,
        source_job_id="job-" + upload_id,
        clip_url="/clip.mp4",
        clip_name="clip.mp4",
        status=status,
        created_at=PAST,
        updated_at=PAST,
        title="Short",
        visibility="public",
        publish_at=publish_at,
        upload_confirmed=True,
        video_url=video_url,
        logs=list(logs),
    )


def install_records(monkeypatch, *rows, held=()):
    monkeypatch.setattr(api, "youtube_uploads", {row.id: row for row in rows})
    monkeypatch.setattr(api, "save_youtube_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "strike_guard_hold_video_ids", lambda **_: set(held))


def test_guard_off_never_selects_scheduled_uploads(monkeypatch):
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "false")
    install_records(monkeypatch, upload())
    assert api.youtube_strike_guard_demotion_candidates() == []


def test_future_schedule_is_left_alone_unless_exact_id_is_held(monkeypatch):
    enable_guard(monkeypatch)
    install_records(monkeypatch, upload())
    assert api.youtube_strike_guard_demotion_candidates() == []
    monkeypatch.setattr(api, "strike_guard_hold_video_ids", lambda **_: {VIDEO_ID})
    assert [row.id for row in api.youtube_strike_guard_demotion_candidates()] == ["up"]


def test_past_schedule_is_left_alone(monkeypatch):
    enable_guard(monkeypatch)
    install_records(monkeypatch, upload(publish_at=PAST))
    assert api.youtube_strike_guard_demotion_candidates() == []


def test_hold_ledger_video_without_schedule_is_selected(monkeypatch, tmp_path):
    enable_guard(monkeypatch)
    record = upload(publish_at=None)
    install_records(monkeypatch, record)
    monkeypatch.setattr(api, "strike_guard_hold_video_ids", lambda **_: {VIDEO_ID})
    assert [row.id for row in api.youtube_strike_guard_demotion_candidates()] == ["up"]


def test_hold_ledger_reads_operator_file(monkeypatch, tmp_path):
    enable_guard(monkeypatch)
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    (tmp_path / "copyright_hold_20261207.json").write_text(
        '{"version": 1, "videos": {"AbCdEfGhIjK": {"state": "private_confirmed"}}}',
        encoding="utf-8",
    )
    assert api.strike_guard_hold_video_ids() == {"AbCdEfGhIjK"}
    assert api.strike_guard_hold_video_ids(incident_verified=True) == set()


def test_remote_edit_requires_proof_for_current_incident_and_channel(monkeypatch, tmp_path):
    enable_guard(monkeypatch)
    monkeypatch.setattr(api, "YOUTUBE_UPLOADS_PATH", tmp_path / "youtube_uploads.json")
    record = {"strike_evidence_type": "matching_source_video_id", "strike_evidence_reference": "Studio roster plus source ID"}
    payload = {"channel_id": api.office_youtube_channel_id(), "incident": "copyright_takedown_2026-12-07",
               "videos": {VIDEO_ID: record, "AbCdEfGhIjL": {"state": "private_confirmed"}}}
    path = tmp_path / "copyright_hold_20261207.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert api.strike_guard_hold_video_ids(incident_verified=True) == {VIDEO_ID}
    payload["channel_id"] = "different-channel"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert api.strike_guard_hold_video_ids(incident_verified=True) == set()


def test_already_confirmed_demotion_is_not_repeated(monkeypatch):
    enable_guard(monkeypatch)
    install_records(
        monkeypatch,
        upload(logs=[f"{api.STRIKE_GUARD_DEMOTION_CONFIRMED}: {VIDEO_ID}"]),
    )
    assert api.youtube_strike_guard_demotion_candidates() == []


def test_operator_hold_is_rechecked_after_its_last_private_verification(monkeypatch):
    enable_guard(monkeypatch)
    now = datetime.now(timezone.utc)
    checked = now - timedelta(hours=23)
    install_records(monkeypatch, upload(publish_at=None, logs=[
        f"{api.STRIKE_GUARD_DEMOTION_CONFIRMED}: {VIDEO_ID}",
        f"{api.STRIKE_GUARD_HOLD_CHECKED}: {VIDEO_ID} {checked.isoformat()}",
    ]))
    monkeypatch.setattr(api, "strike_guard_hold_video_ids", lambda **_: {VIDEO_ID})
    assert api.youtube_strike_guard_demotion_candidates(now) == []
    assert [row.id for row in api.youtube_strike_guard_demotion_candidates(now + timedelta(hours=2))] == ["up"]


def test_recent_failure_parks_the_video_for_a_cooldown(monkeypatch):
    enable_guard(monkeypatch)
    logs = [
        f"{api.STRIKE_GUARD_DEMOTION_FAILED}: {VIDEO_ID} "
        f"{datetime.now(timezone.utc).isoformat()} studio locked"
    ]
    install_records(monkeypatch, upload(logs=logs), held={VIDEO_ID})
    assert api.youtube_strike_guard_demotion_candidates() == []


def test_stale_failure_is_retried_instead_of_abandoned(monkeypatch):
    enable_guard(monkeypatch)
    stale = datetime.now(timezone.utc) - timedelta(hours=7)
    logs = [
        f"{api.STRIKE_GUARD_DEMOTION_FAILED}: {VIDEO_ID} {stale.isoformat()} studio locked"
    ] * (api.STRIKE_GUARD_DEMOTION_MAX_ATTEMPTS + 1)
    install_records(monkeypatch, upload(logs=logs), held={VIDEO_ID})
    assert [row.id for row in api.youtube_strike_guard_demotion_candidates()] == ["up"]


def test_pending_upload_is_not_touched_mid_run(monkeypatch):
    enable_guard(monkeypatch)
    install_records(monkeypatch, upload(status="queued"), held={VIDEO_ID})
    assert api.youtube_strike_guard_demotion_candidates() == []


def test_command_targets_the_exact_video_with_make_private(monkeypatch):
    enable_guard(monkeypatch)
    monkeypatch.setenv("YOUTUBE_UPLOAD_USE_CDP", "true")
    monkeypatch.setattr(api, "YOUTUBE_CDP_URL", "http://127.0.0.1:9333")
    command = api.build_youtube_private_demotion_command(upload())
    assert "make-private" in command
    assert command[command.index("--video-url") + 1] == VIDEO_URL
    assert "--use-cdp" in command
    assert command[command.index("--cdp-url") + 1] == "http://127.0.0.1:9333"


class FakeProcess:
    def __init__(self, code=0):
        self.code = code
        self.stdout = None

    def wait(self):
        return self.code


def install_runner(monkeypatch, monitor):
    monkeypatch.setattr(api.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
    monkeypatch.setattr(api, "monitor_youtube_upload_process", monitor)


def test_confirmed_remote_demotion_cancels_the_local_schedule(monkeypatch):
    enable_guard(monkeypatch)
    install_records(monkeypatch, upload(), held={VIDEO_ID})

    def monitor(process, on_line, **kwargs):
        on_line(f"{api.STRIKE_GUARD_DEMOTION_CONFIRMED}: {VIDEO_ID}")
        on_line(f"VIDEO_URL: {VIDEO_URL}")
        return 0, False

    install_runner(monkeypatch, monitor)
    result = api.run_strike_guard_private_demotion_once()
    after = api.youtube_uploads["up"]
    assert result["demoted"] == 1
    assert after.status == "cancelled"
    assert after.publish_at is None
    assert after.visibility == "private"
    assert after.video_url == VIDEO_URL
    assert any(line.startswith("STRIKE_GUARD: video") for line in after.logs)
    assert any(line.startswith(api.STRIKE_GUARD_DEMOTION_ATTEMPT) for line in after.logs)


def test_unconfirmed_remote_change_keeps_the_local_schedule(monkeypatch):
    enable_guard(monkeypatch)
    install_records(monkeypatch, upload(), held={VIDEO_ID})

    def monitor(process, on_line, **kwargs):
        on_line("Percobaan Private 1/3 gagal: radio tidak ditemukan")
        return 1, False

    install_runner(monkeypatch, monitor)
    result = api.run_strike_guard_private_demotion_once()
    after = api.youtube_uploads["up"]
    assert result["failed"] == 1
    assert after.publish_at == FUTURE
    assert after.status == "completed"
    assert any(line.startswith(api.STRIKE_GUARD_DEMOTION_FAILED) for line in after.logs)


def test_batch_limit_is_enforced(monkeypatch):
    enable_guard(monkeypatch)
    rows = [
        upload(f"up{i}", video_url=f"https://www.youtube.com/watch?v=AbCdEfGhI{i}K")
        for i in range(4)
    ]
    install_records(monkeypatch, *rows, held={api.youtube_upload_demotion_video_id(row) for row in rows})

    calls = []

    def monitor(process, on_line, **kwargs):
        calls.append(1)
        on_line(f"{api.STRIKE_GUARD_DEMOTION_CONFIRMED}: x")
        return 0, False

    install_runner(monkeypatch, monitor)
    result = api.run_strike_guard_private_demotion_once(limit=2)
    assert result["checked"] == 2
    assert len(calls) == 2
