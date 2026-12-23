import json
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import accuracy_gate
import inspiration_api
import inspiration_studio
import originality_guard
import source_insight
from llm import AIConfig


SOURCE_TEXT = (
    "Seorang pemuda kehilangan pekerjaan lalu merawat ibunya yang sakit. "
    "Ia belajar sabar, membuka warung kecil, dan akhirnya membantu tetangganya. "
    "Kisah ini mengajarkan bahwa kesulitan bukan akhir dari segalanya."
)


def test_ingest_builds_insight_record_with_fingerprint_and_rights():
    metadata = {
        "webpage_url": "https://example.com/watch/insight-1",
        "title": "Kisah Ujian",
        "uploader": "Kanal Uji",
        "description": "Dokumenter keluarga",
        "duration": 321,
    }
    record = source_insight.build_insight_record(
        metadata,
        "baris satu\nbaris satu\nbaris dua",
        caption={"language": "id", "kind": "manual", "ext": "vtt"},
        captured_at="2026-12-23T00:00:00+00:00",
    )
    assert record["source_url"] == metadata["webpage_url"]
    assert record["transcript"] == "baris satu\nbaris dua"
    assert len(record["sha256"]) == 64
    int(record["sha256"], 16)
    assert record["rights"]["insight_use_allowed"] is True
    assert record["rights"]["media_reuse_allowed"] is False
    assert record["rights"]["decision"] == "reference_only"
    assert record["media_downloaded"] is False


def test_ingest_reads_only_the_best_caption_track():
    metadata = {
        "webpage_url": "https://example.com/watch/insight-2",
        "title": "Captions",
        "automatic_captions": {"en": [{"url": "https://captions.example/en.vtt", "ext": "vtt"}]},
        "subtitles": {"id": [{"url": "https://captions.example/id.vtt", "ext": "vtt"}]},
    }
    seen = []

    def caption_loader(track):
        seen.append(track)
        return "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nHalo dunia\n\n00:00:03.000 --> 00:00:05.000\nHalo dunia\n"

    record = source_insight.ingest_source(
        metadata["webpage_url"],
        metadata_loader=lambda url: metadata,
        caption_loader=caption_loader,
    )
    assert seen and seen[0]["language"] == "id" and seen[0]["kind"] == "manual"
    assert record["transcript"] == "Halo dunia"


def test_dissection_uses_the_configured_model_and_abstract_schema():
    record = source_insight.build_insight_record(
        {"webpage_url": "https://example.com/watch/insight-3", "title": "Judul"},
        SOURCE_TEXT,
    )
    calls = []

    def completion(config, messages, **kwargs):
        calls.append((config, messages, kwargs))
        return json.dumps({
            "tema": ["kesabaran", "keluarga"],
            "premis": "Seorang anak memilih bertahan saat hidup sulit.",
            "beats": [{"label": "Awal", "summary": "Kehilangan pekerjaan."}],
            "arketipe_tokoh": [{"peran": "Tokoh utama", "arketipe": "perawat", "fungsi": "berkorban"}],
            "pesan": ["Kesulitan dapat ditumbuhkan menjadi pelayanan."],
            "niche_guess": "kisah hidup",
        })

    insight = source_insight.dissect_insight(
        record,
        config=AIConfig(enabled=True, base_url="http://model.example/v1", model="writer"),
        completion=completion,
    )
    assert calls and calls[0][0].model == "writer"
    assert insight["dissection"]["tema"] == ["kesabaran", "keluarga"]
    assert insight["basis"] == "transcript"


def test_originality_guard_rejects_copied_script_and_accepts_new_wording():
    copied = SOURCE_TEXT
    rejected = originality_guard.overlap_report(copied, SOURCE_TEXT, max_similarity=0.18)
    assert rejected["passed"] is False
    assert rejected["similarity"] >= 0.9

    original = (
        "Di sebuah kampung, seorang guru muda mendirikan kelas malam. "
        "Ia menghadapi ejekan, tetapi muridnya berhasil menulis buku pertama. "
        "Cerita ini menutup dengan pesan bahwa ketekunan menumbuhkan harapan."
    )
    accepted = originality_guard.overlap_report(original, SOURCE_TEXT, max_similarity=0.18)
    assert accepted["passed"] is True
    assert accepted["similarity"] == 0


def test_originality_guard_blocks_forbidden_phrase():
    report = originality_guard.overlap_report(
        "Ringkasan bebas lalu kalimat terlarang ini muncul.",
        SOURCE_TEXT,
        forbidden_phrases=["kalimat terlarang ini"],
    )
    assert report["passed"] is False
    assert report["forbidden_hits"]


def test_accuracy_gate_rejects_hadith_and_quran_quote_without_source():
    hadith = accuracy_gate.evaluate_claims(
        'Nabi bersabda: "Sebaik-baik manusia adalah yang paling bermanfaat."'
    )
    assert hadith["blocked"] is True
    assert any("Hadis tanpa sumber" in reason for reason in hadith["reasons"])

    quran = accuracy_gate.evaluate_claims(
        'Allah berfirman: "Sesungguhnya bersama kesulitan ada kemudahan."'
    )
    assert quran["blocked"] is True
    assert any("tanpa rujukan" in reason for reason in quran["reasons"])


def test_accuracy_gate_validates_quran_reference_and_invalid_bounds():
    valid = accuracy_gate.evaluate_claims(
        'Allah berfirman: "Sesungguhnya beserta kesulitan ada kemudahan." (QS. Al-Insyirah [94]: 5)',
        strict=False,
    )
    quran_claims = [row for row in valid["claims"] if row["type"] == "quran"]
    assert quran_claims and quran_claims[0]["reference_valid"] is True
    assert quran_claims[0]["verified"] is True
    assert valid["review_required"] is True
    assert valid["publishable"] is False
    assert accuracy_gate.evaluate_claims(
        'Allah berfirman: "Uji." (QS. Tidak Ada [115]: 1)', strict=False,
    )["blocked"] is True


def test_checkpoint_resume_does_not_rerun_completed_stages(tmp_path):
    store = inspiration_studio.ProjectStore(tmp_path)
    project = store.create("https://example.com/watch/resume", {"duration_seconds": 30})
    calls = []
    fail_once = {"value": True}

    def ingest(project_row, context):
        calls.append("ingest")
        return {"transcript": "sumber", "source_url": project_row["source_url"]}

    def dissect(project_row, context):
        calls.append("dissect")
        if fail_once["value"]:
            fail_once["value"] = False
            raise RuntimeError("model sedang sibuk")
        return {"dissection": {"tema": ["uji"]}}

    runners = {"ingest": ingest, "dissect": dissect}
    with pytest.raises(RuntimeError):
        inspiration_studio.run_project(project["id"], store, runners=runners, stages=("ingest", "dissect"))
    after_failure = store.load(project["id"])
    assert after_failure["stages"]["ingest"]["status"] == "completed"
    assert after_failure["stages"]["dissect"]["status"] == "failed"
    assert calls == ["ingest", "dissect"]

    inspiration_studio.run_project(project["id"], store, runners=runners, stages=("ingest", "dissect"))
    assert calls == ["ingest", "dissect", "dissect"]
    resumed = store.load(project["id"])
    assert resumed["stages"]["dissect"]["status"] == "completed"
    assert resumed["stages"]["dissect"]["attempts"] == 2


def test_from_stage_takes_priority_over_stage_filter(tmp_path):
    store = inspiration_studio.ProjectStore(tmp_path)
    project = store.create("https://example.com/watch/priority", {})
    calls = []

    def make_runner(name):
        def runner(project_row, context):
            calls.append(name)
            return {"stage": name}
        return runner

    runners = {stage: make_runner(stage) for stage in inspiration_studio.STAGES}
    inspiration_studio.run_project(project["id"], store, runners=runners, stages=("ingest",))
    assert calls == ["ingest"]

    inspiration_studio.run_project(
        project["id"], store, runners=runners, from_stage="script", stages=("ingest",),
    )
    assert calls == ["ingest", "script", "originality", "accuracy"]


def test_cron_tick_respects_daily_target_without_stacking(tmp_path, monkeypatch):
    monkeypatch.setenv("INSPIRATION_ENABLED", "true")
    monkeypatch.setenv("INSPIRATION_CRON_ENABLED", "true")
    monkeypatch.setenv("INSPIRATION_DAILY_TARGET", "1")
    monkeypatch.setenv("INSPIRATION_CRON_HOUR", "8")
    store = inspiration_studio.ProjectStore(tmp_path)
    first = store.create("https://example.com/watch/a", {}, status="queued")
    store.create("https://example.com/watch/b", {}, status="queued")
    ran = []

    def runner(project_id, target):
        ran.append(project_id)
        return {"status": "completed"}

    moment = datetime(2026, 12, 23, 3, 0, tzinfo=timezone.utc)  # 10:00 WIB
    result = inspiration_studio.cron_tick(store, now=moment, runner=runner)
    assert result["ran"] is True and ran == [first["id"]]
    second = inspiration_studio.cron_tick(store, now=moment, runner=runner)
    assert second["ran"] is False
    assert ran == [first["id"]]


def test_inspiration_endpoints_create_list_and_status(tmp_path, monkeypatch):
    monkeypatch.setenv("INSPIRATION_ENABLED", "false")
    app = FastAPI()
    app.include_router(inspiration_api.create_router(tmp_path, start_cron=False))
    client = TestClient(app)

    capabilities = client.get("/api/inspiration")
    assert capabilities.status_code == 200
    assert capabilities.json()["enabled"] is False
    assert client.post("/api/inspiration/projects", json={"source_url": "https://example.com/watch/x"}).status_code == 503

    monkeypatch.setenv("INSPIRATION_ENABLED", "true")
    created = client.post("/api/inspiration/projects", json={
        "source_url": "https://example.com/watch/x",
        "duration_seconds": 9999,
        "niche": "islami",
        "mode": "review",
    })
    assert created.status_code == 201
    project_id = created.json()["id"]
    assert created.json()["options"]["duration_seconds"] == 300

    listed = client.get("/api/inspiration/projects").json()["projects"]
    assert [row["id"] for row in listed] == [project_id]
    assert client.get(f"/api/inspiration/projects/{project_id}").status_code == 200
    assert client.get(f"/api/inspiration/projects/{project_id}/stages/ingest").status_code == 404
    assert client.get("/api/inspiration/projects/" + "0" * 32).status_code == 404
    assert client.post("/api/inspiration/projects", json={"source_url": "bukan-link"}).status_code == 422
    assert client.get("/api/inspiration/cron/status").status_code == 200
