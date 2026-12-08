import json
import hashlib

import pytest

import api
import cron_niche_production as policy
import source_rights


SOURCE = {
    "url": "https://www.youtube.com/watch?v=ABCDEFGHIJK",
    "title": "Contoh cerita tentang kerja sama",
    "channel_id": "UC" + "A" * 22,
    "uploader": "Kreator Contoh",
    "license": "Creative Commons Attribution",
}
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


@pytest.fixture
def rights(monkeypatch, tmp_path):
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "false")
    path = tmp_path / "rights.json"
    monkeypatch.setattr(source_rights, "YOUTUBE_RIGHTS_RECORDS", path)

    def record(**changes):
        entry = {
            "basis": "verified_license", "evidence_reference": "verified source record",
            "channel_id": SOURCE["channel_id"], "audio_visual_commercial": True,
            "platforms": ["youtube"], "allow_derivatives": True, "license_url": LICENSE_URL,
            "youtube_download_evidence_reference": "platform download authorization record",
            **changes,
        }
        path.write_text(json.dumps({"version": 1, "sources": {"ABCDEFGHIJK": entry}}))

    return record


@pytest.mark.parametrize("terms", [
    {"allow_derivatives": False},
    {"license_url": "https://creativecommons.org/licenses/by-nc/4.0/"},
    {"license_url": "https://creativecommons.org/licenses/by-nd/4.0/"},
    {"revoked": True},
    {"channel_id": "UC" + "B" * 22},
    {"youtube_download_evidence_reference": ""},
])
def test_niche_refuses_partial_or_mismatched_grants(rights, terms):
    rights(**terms)
    assert not policy.reuse_basis(SOURCE)


def test_cc_label_alone_cannot_admit_but_verified_license_adds_credit(rights, monkeypatch):
    assert not policy.reuse_basis(SOURCE)
    rights()
    assert policy.reuse_basis(SOURCE) == "cc_by"
    credit = policy.attribution(SOURCE)
    assert all(value in credit for value in (
        SOURCE["url"], SOURCE["title"], SOURCE["uploader"], LICENSE_URL, "Perubahan:",
    ))
    assert not policy.reuse_basis({**SOURCE, "license": "CC BY-NC-SA 4.0"})
    monkeypatch.setenv("CHANNEL_STRIKE_GUARD", "true")
    monkeypatch.delenv("CHANNEL_STRIKE_EXPIRES_AT", raising=False)
    assert not policy.reuse_basis(SOURCE)


def test_source_file_from_rights_holder_is_an_alternative_to_youtube_download(rights, tmp_path):
    payload = b"placeholder for a file provided by the rights holder"
    rights(youtube_download_evidence_reference="", local_media_sha256=hashlib.sha256(payload).hexdigest())
    assert policy.source_plan(SOURCE) is None
    folder = tmp_path / "niche_source_media"
    folder.mkdir()
    media = folder / "ABCDEFGHIJK.mp4"
    media.write_bytes(payload)
    assert policy.source_plan(SOURCE)[2] == media


def test_standard_license_requires_written_scope_and_transformation(rights, monkeypatch):
    source = {**SOURCE, "license": "Standard YouTube License"}
    request = api.AutoViralRequest(cron_niche_trial=True, require_creative_commons=False)
    with pytest.raises(RuntimeError, match="Izin edit"):
        api.create_auto_viral_clip_job(source, request, scheduled=True)
    rights(basis="written_permission")
    monkeypatch.setattr(api, "wait_for_no_active_clipping_job", lambda: None)
    monkeypatch.setattr(api, "queue_auto_viral_clip_job", lambda request: request)
    child = api.create_auto_viral_clip_job(source, request, scheduled=True)
    assert child.editorial_followup
    assert child.scheduled_editorial_context["niche_trial"]
    assert api.clipper_worker_environment(child)["CLIPFORGE_CRON_NICHE_REUSE"] == "true"


def test_niche_hold_persists_permission_draft_without_clipping(rights, monkeypatch):
    run = api.AutoViralRun(
        id="trial", created_at=api.now_iso(), updated_at=api.now_iso(),
        trigger="schedule", status="queued",
        request=api.AutoViralRequest(cron_niche_trial=True, cron_theme_key="friendship_twist"),
    )
    monkeypatch.setattr(api, "auto_viral_runs", {run.id: run})
    monkeypatch.setattr(api, "save_auto_viral_runs_unlocked", lambda: None)
    monkeypatch.setattr(api, "recently_processed_job_source_urls", lambda _: set())
    monkeypatch.setattr(api, "discover_auto_viral_campaign_sources", lambda *_: [SOURCE])

    def fail_if_downloaded(*args, **kwargs):
        pytest.fail("Kandidat tanpa izin tidak boleh diteruskan ke clipping")

    monkeypatch.setattr(api, "create_auto_viral_clip_job", fail_if_downloaded)
    api.run_auto_viral_campaign(run.id)
    result = api.auto_viral_runs[run.id]
    draft = result.niche_production["permission_draft"]
    assert result.progress_stage == "niche_rights_hold"
    assert result.processed == []
    assert draft["status"] == "draft"
    assert draft["source_url"] == SOURCE["url"]
    assert "memonetisasi" in draft["body"]
