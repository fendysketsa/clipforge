from copy import deepcopy
from datetime import datetime, timedelta

import pytest

import youtube_private_publication as publication


NOW = datetime(2026, 12, 8, 20, tzinfo=publication.ZONE)
VID = "AbCdEfGhIjK"


def video(identity=VID):
    return {"id": identity, "etag": "version", "snippet": {"channelId": "RYUUNDY", "title": "Cerita Asli"},
            "contentDetails": {"duration": "PT44S"},
            "status": {"privacyStatus": "private", "uploadStatus": "processed", "license": "creativeCommon",
                       "embeddable": False, "publicStatsViewable": True, "selfDeclaredMadeForKids": False}}


class FakeYouTube:
    def __init__(self):
        self.remote = {VID: video()}
        self.changes = []
        self.raise_after_write = False

    def video(self, key):
        return deepcopy(self.remote.get(key))

    def inventory(self):
        return deepcopy(list(self.remote.values()))

    def change(self, observed, *, publish_at=None, public=False):
        key = observed["id"]
        self.changes.append((key, publish_at, public))
        remote = self.remote[key]["status"]
        remote["privacyStatus"] = "public" if public else "private"
        if publish_at:
            remote["publishAt"] = publish_at.isoformat()
        else:
            remote.pop("publishAt", None)
        if self.raise_after_write:
            self.raise_after_write = False
            raise TimeoutError("Unconfirmed response")
        return self.video(key)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_PRIVATE_PUBLICATION_ENABLED", "true")
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "false")
    monkeypatch.setenv("CHANNEL_RECOVERY_EMERGENCY_STOP", "false")
    monkeypatch.delenv("YOUTUBE_PUBLIC_PAUSE_UNTIL", raising=False)
    monkeypatch.setattr(publication, "utcnow", lambda: NOW)
    remote = FakeYouTube()
    holds = {}
    queue = publication.Queue(tmp_path / "private.json", client=lambda: remote,
                              local_hold=lambda key: holds.get(key, ""), local_reservations=dict)
    return queue, remote, holds


def approve(queue, remote, *, previous=False):
    return queue.approve(VID, publication.Approval(
        original_confirmed=True, quality_confirmed=True, studio_checks_clear=True,
        channel_status_checked=True, previously_public=previous,
        evidence_reference="Studio Checks, bukti aset asli dan review operator",
        review_key=publication.review_key(remote.video(VID)),
    ))


def test_recovery_pause_covers_the_entire_jakarta_review_date(setup, monkeypatch):
    deadline = datetime(2027, 3, 21, tzinfo=publication.ZONE)
    monkeypatch.setenv("CHANNEL_STRIKE_COUNT", "0")
    monkeypatch.setenv("YOUTUBE_PUBLIC_PAUSE_UNTIL", deadline.isoformat())
    monkeypatch.setattr(publication, "utcnow", lambda: deadline - timedelta(seconds=1))
    assert "Jeda publikasi" in publication.gate_reason()
    status = publication.channel_safety.guard_status()
    assert status["public_pause_until"] == "2027-03-21T00:00:00+07:00"

    monkeypatch.setattr(publication, "utcnow", lambda: deadline)
    assert publication.gate_reason() == ""
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    assert "verifikasi Studio" in publication.gate_reason()


def test_100_shorts_use_50_distinct_jakarta_dates_and_keep_reserved_slots():
    import itertools

    days = list(itertools.islice(publication.slots_after(NOW, []), 100))
    assert len({slot.date() for slot in days}) == 50
    assert {slot.hour for slot in days} == {12, 19}
    assert (days[0].day, days[0].hour) == (9, 12)
    busy = [days[0], days[0].replace(hour=16)]
    assert next(publication.slots_after(NOW, busy)).date() == days[2].date()


def test_native_restart_reconciles_a_write_with_no_response_and_never_reuploads(setup):
    queue, remote, _ = setup
    approve(queue, remote)
    remote.raise_after_write = True
    queue.tick(NOW)
    row = queue.read()[VID]
    assert row["state"] == "FAILED"
    slot = publication.parse(row["scheduled_at"])
    assert remote.changes == [(VID, slot, False)]
    restarted = publication.Queue(queue.path, client=lambda: remote, local_hold=lambda _: "", local_reservations=dict)
    restarted.tick(NOW + timedelta(minutes=6))
    assert restarted.read()[VID]["native_confirmed"]
    assert remote.changes == [(VID, slot, False)]
    remote.remote[VID]["status"].update(privacyStatus="public")
    remote.remote[VID]["status"].pop("publishAt")
    restarted.tick(slot + timedelta(minutes=1))
    assert restarted.read()[VID]["state"] == "PUBLISHED"
    assert len(remote.changes) == 1


def test_does_not_overwrite_existing_native_schedule(setup):
    queue, remote, _ = setup
    existing = NOW + timedelta(days=6)
    remote.remote[VID]["status"]["publishAt"] = existing.isoformat()
    approve(queue, remote)
    queue.tick()
    assert publication.parse(queue.read()[VID]["scheduled_at"]) == existing
    assert not remote.changes


def test_channel_strike_leaves_external_schedule_until_exact_hold_is_recorded(setup, monkeypatch):
    queue, remote, holds = setup
    existing = NOW + timedelta(days=6)
    remote.remote[VID]["status"]["publishAt"] = existing.isoformat()
    approve(queue, remote)
    queue.tick()
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    monkeypatch.setenv("CHANNEL_STRIKE_COUNT", "1")
    queue.tick(NOW + timedelta(minutes=5))
    assert publication.parse(queue.read()[VID]["scheduled_at"]) == existing
    assert not remote.changes

    holds[VID] = "Video berada dalam daftar hold hak cipta operator."
    queue.copyright_hold = holds.__contains__
    queue.tick(NOW + timedelta(minutes=10))
    assert queue.read()[VID]["state"] == "BLOCKED"
    assert remote.changes == [(VID, None, False)]


def test_worker_reserves_100_approved_ids_without_arming_all_remote_schedules(setup):
    queue, remote, _ = setup
    approve(queue, remote)
    reviewed = queue.read()[VID]
    records = {}
    for index in range(100):
        identity = f"AB{index:09}"
        remote.remote[identity] = video(identity)
        records[identity] = {**reviewed, "id": identity, "review_key": publication.review_key(video(identity))}
    queue.save(records)
    queue.tick(NOW)
    planned = queue.read()
    times = {publication.parse(row["scheduled_at"]) for row in planned.values()}
    assert len(times) == 100 and len({value.date() for value in times}) == 50
    assert len(remote.changes) == 2
    assert all(change[1] is not None and not change[2] for change in remote.changes)


def test_internal_scheduler_rebooks_missed_slot_and_changes_same_id_at_new_slot(setup):
    queue, remote, _ = setup
    approve(queue, remote, previous=True)
    queue.tick()
    first = publication.parse(queue.read()[VID]["scheduled_at"])
    queue.tick(first + timedelta(minutes=21))
    assert queue.read()[VID]["state"] == "APPROVED"
    queue.tick(first + timedelta(minutes=22))
    second = publication.parse(queue.read()[VID]["scheduled_at"])
    assert second > first
    assert not remote.changes
    queue.tick(second + timedelta(minutes=2))
    assert queue.read()[VID]["state"] == "PUBLISHED"
    assert remote.changes == [(VID, None, True)]


def test_known_hold_blocks_approval_and_unconfirmed_private_is_only_audit(setup):
    queue, remote, holds = setup
    assert queue.audit()["counts"] == {"COPYRIGHT_REVIEW": 1}
    queue.tick()
    assert not remote.changes
    holds[VID] = "Copyright takedown"
    with pytest.raises(ValueError, match="takedown"):
        approve(queue, remote)
    assert not remote.changes


def test_guard_blocks_new_schedules_and_preserves_existing_native_schedule(setup, monkeypatch):
    queue, remote, _ = setup
    approve(queue, remote)
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    queue.tick()
    assert not remote.changes
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "false")
    queue.tick()
    assert queue.read()[VID]["native_confirmed"]
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    queue.tick(NOW + timedelta(minutes=5))
    assert queue.read()[VID]["state"] == "SCHEDULED"
    assert queue.read()[VID]["native_confirmed"]
    assert len(remote.changes) == 1
    assert "publishAt" in remote.video(VID)["status"]


def test_administrator_removing_native_schedule_blocks_rebooking(setup):
    queue, remote, _ = setup
    approve(queue, remote)
    queue.tick()
    del remote.remote[VID]["status"]["publishAt"]
    queue.tick(NOW + timedelta(minutes=5))
    assert queue.read()[VID]["state"] == "BLOCKED"
    assert len(remote.changes) == 1


def test_stale_studio_evidence_keeps_future_slots_reserved(setup, monkeypatch):
    queue, remote, _ = setup
    approve(queue, remote, previous=True)
    queue.tick()
    slot = publication.parse(queue.read()[VID]["scheduled_at"])
    late = NOW + timedelta(days=2)
    queue.tick(late)
    assert not remote.changes
    assert publication.parse(queue.read()[VID]["scheduled_at"]) == slot
    monkeypatch.setattr(publication, "utcnow", lambda: late)
    queue.verify_channel(publication.ChannelReview(studio_checked=True, evidence_reference="Cek channel resmi"))
    queue.tick(late)
    assert queue.read()[VID]["state"] == "APPROVED"
    assert not remote.changes


def test_data_api_updates_only_status_and_keeps_writable_settings(monkeypatch):
    monkeypatch.setattr(publication, "utcnow", lambda: NOW)
    client = publication.DataAPI.__new__(publication.DataAPI)
    observed = video()
    calls = []
    client.call = lambda resource, **kwargs: calls.append((resource, kwargs))
    client.video = lambda identity: {"id": identity}
    slot = NOW + timedelta(hours=16)
    client.change(observed, publish_at=slot)
    assert calls == [("videos", {"part": "status", "etag": "version", "body": {
        "id": VID, "status": {"privacyStatus": "private", "publishAt": slot.isoformat(),
                              "license": "creativeCommon", "embeddable": False,
                              "publicStatsViewable": True, "selfDeclaredMadeForKids": False}}})]
    with pytest.raises(ValueError, match="lampau"):
        client.change(observed, publish_at=NOW - timedelta(hours=1))
