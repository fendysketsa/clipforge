import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import accuracy_gate
import inspiration_api
import inspiration_production
import inspiration_publication
import inspiration_studio
import inspiration_treatment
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
    assert calls == ["ingest", *inspiration_studio.STAGES[inspiration_studio.STAGES.index("script"):]]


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
    assert {"story_bible", "storyboard", "production_2d", "qc", "packaging", "upload_queue"} <= {
        row["key"] for row in capabilities.json()["stages"]}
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
    assert created.json()["progress"]["total"] == len(inspiration_studio.STAGES)
    assert set(created.json()["stages"]) == set(inspiration_studio.STAGES)

    listed = client.get("/api/inspiration/projects").json()["projects"]
    assert [row["id"] for row in listed] == [project_id]
    assert client.get(f"/api/inspiration/projects/{project_id}").status_code == 200
    assert client.get(f"/api/inspiration/projects/{project_id}/stages/ingest").status_code == 404
    assert client.get("/api/inspiration/projects/" + "0" * 32).status_code == 404
    assert client.post("/api/inspiration/projects", json={"source_url": "bukan-link"}).status_code == 422
    assert client.get("/api/inspiration/cron/status").status_code == 200


SAMPLE_SCRIPT = {
    "title": "Jalan Pulang",
    "logline": "Seorang pemuda belajar sabar merawat ibunya.",
    "moral": "Ketekunan menumbuhkan harapan.",
    "scenes": [
        {"heading": "Rumah pagi", "emotion": "sedih", "seconds": 8,
         "narration": "Pagi itu hujan turun di teras rumah. Arif melihat ibunya batuk.",
         "dialogue": [
             {"speaker": "Arif", "line": "Bu, obatnya habis.", "emotion": "khawatir"},
             {"speaker": "Ibu", "line": "Tidak apa, nak.", "emotion": "lembut"},
         ]},
        {"heading": "Warung siang", "emotion": "semangat", "seconds": 10,
         "narration": "Arif membuka warung kecil di depan pasar.",
         "dialogue": [
             {"speaker": "Arif", "line": "Silakan, bu.", "emotion": "ramah"},
             {"speaker": "Ibu", "line": "Kamu anak baik.", "emotion": "haru"},
         ]},
        {"heading": "Rumah malam", "emotion": "hangat", "seconds": 8,
         "narration": "Malam itu ibu tersenyum melihat Arif pulang.",
         "dialogue": [
             {"speaker": "Ibu", "line": "Terima kasih, nak.", "emotion": "haru"},
             {"speaker": "Arif", "line": "Ini untuk ibu.", "emotion": "bahagia"},
         ]},
    ],
}

SAMPLE_TREATMENT = {
    "title": "Jalan Pulang",
    "logline": "Anak merawat ibu.",
    "pesan": ["Sabar", "Berbakti"],
    "karakter": [
        {"name": "Arif", "role": "anak", "archetype": "perawat", "arc": "tumbuh"},
        {"name": "Ibu", "role": "ibu", "archetype": "penjaga", "arc": "sembuh"},
    ],
    "struktur": [{"act": "Babak 1", "beats": ["kehilangan", "usaha"]}],
    "visual_style": "2D kartun",
}

SAMPLE_OPTIONS = {"niche": "islami", "islamic": True, "style": "2D kartun", "language": "id"}


def _bible():
    return inspiration_production.build_story_bible(SAMPLE_SCRIPT, SAMPLE_TREATMENT, SAMPLE_OPTIONS)


def test_production_stages_follow_the_accuracy_gate():
    stages = list(inspiration_studio.STAGES)
    assert stages.index("accuracy") < stages.index("story_bible") < stages.index("storyboard")
    assert stages.index("storyboard") < stages.index("production_2d") < stages.index("qc")
    assert stages.index("qc") < stages.index("packaging") < stages.index("upload_queue")
    assert inspiration_studio.stages_for_mode("review")[-1] == "accuracy"
    assert inspiration_studio.stages_for_mode("full_auto") == tuple(stages)


def test_story_bible_and_storyboard_are_validated_by_existing_authorities():
    import facebook_continuity
    import facebook_story_bible

    bible = _bible()
    assert facebook_story_bible.restore(bible["manifest"]) == bible["bible"]
    storyboard = inspiration_production.build_storyboard(SAMPLE_SCRIPT, bible, SAMPLE_OPTIONS)
    assert storyboard["shot_count"] >= 3
    assert storyboard["total_seconds"] == pytest.approx(26.0)
    assert facebook_continuity.restore(storyboard["continuity"])
    assert storyboard["timeline"]["section"] == "timeline"
    # Every shot really belongs to the bible cast and a bible location.
    assert facebook_story_bible.validate_against_shots(
        bible["bible"], storyboard["contract"],
    ) is True


def test_production_script_text_is_directed_markdown_the_renderer_can_parse():
    from long_animate import _scene_sections

    text = inspiration_production.production_script_text(SAMPLE_SCRIPT, _bible())
    sections = _scene_sections(text)
    assert len(sections) == 3
    assert all(section["dialogue_turns"] for section in sections)
    assert sections[0]["title"] == "Rumah pagi"
    assert "set=" in text and "time=" in text


def test_production_refuses_a_script_that_would_need_model_expansion():
    short = {**SAMPLE_SCRIPT, "scenes": SAMPLE_SCRIPT["scenes"][:1]}
    with pytest.raises(inspiration_production.ProductionError, match="tiga adegan"):
        inspiration_production.production_script_text(short, _bible())


def test_script_fallback_reads_the_name_key_and_flattens_dict_beats():
    from long_animate import _scene_sections
    import scripted_story_2d

    treatment = {
        "title": "Matahari Yang Terbenam",
        "logline": "Ricky belajar menerima cinta yang tidak terbalas.",
        "tema": ["Kesetiaan"],
        "karakter": [
            {"name": "Ricky", "role": "Protagonis"},
            {"name": "Luna", "role": "Teman"},
        ],
        "struktur": [{
            "act": "1",
            "beats": [
                "{'beat': 1, 'description': 'Pengenalan antara Ricky dan Luna'}",
                "{'beat': 2, 'action': 'Ricky mencari jalan keluar'}",
                "{'beat': 3, 'description': 'Ricky menemukan ketenangan'}",
            ],
        }],
        "pesan": ["Kesetiaan membawa kebahagiaan"],
    }
    script = inspiration_treatment._script_from_treatment(treatment, {"duration_seconds": 60})
    speakers = {line["speaker"] for scene in script["scenes"] for line in scene["dialogue"]}
    assert speakers == {"Ricky", "Luna"}
    assert all("Tokoh" not in speaker for speaker in speakers)
    raw = json.dumps(script, ensure_ascii=False)
    assert "{'beat'" not in raw and "description" not in raw
    assert script["scenes"][0]["narration"] == "Pengenalan antara Ricky dan Luna"
    # Every scene carries a two-sided exchange the 2D renderer accepts.
    assert all(len(scene["dialogue"]) >= 2 for scene in script["scenes"])
    assert all(scene["dialogue"][0]["speaker"] != scene["dialogue"][1]["speaker"]
               for scene in script["scenes"])
    text = inspiration_production.production_script_text(script, None)
    _, cast = scripted_story_2d.scene_script(_scene_sections(text), factual=False)
    assert sorted(actor["name"] for actor in cast.values()) == ["Luna", "Ricky"]


def test_build_script_uses_treatment_cast_when_the_model_writes_monologues():
    from long_animate import _scene_sections
    import scripted_story_2d

    config = AIConfig(enabled=True, base_url="http://local", model="small")
    payload = {
        "title": "Hati yang Tidak Terbalas",
        "logline": "Ricky belajar ikhlas.",
        "moral": "Kesabaran",
        "scenes": [
            {"heading": f"Adegan {index}", "narration": "Ricky merenung.", "emotion": "tenang",
             "seconds": 8,
             "dialogue": [{"speaker": "Ricky", "line": "Aku merasa sendiri.", "emotion": "sedih"}]}
            for index in (1, 2, 3)
        ],
    }
    script = inspiration_treatment.build_script(
        SAMPLE_TREATMENT,
        options={**SAMPLE_OPTIONS, "duration_seconds": 30},
        config=config,
        completion=lambda *args, **kwargs: json.dumps(payload),
    )
    assert all(len(scene["dialogue"]) >= 2 for scene in script["scenes"])
    assert all({line["speaker"] for line in scene["dialogue"]} == {"Ricky", "Arif"}
               for scene in script["scenes"])
    text = inspiration_production.production_script_text(script, None)
    scripted_story_2d.scene_script(_scene_sections(text), factual=False)


def test_build_script_falls_back_when_the_model_call_fails():
    config = AIConfig(enabled=True, base_url="http://local", model="small")

    def broken(*args, **kwargs):
        raise RuntimeError("model lokal tidak tersedia")

    script = inspiration_treatment.build_script(
        SAMPLE_TREATMENT,
        options={**SAMPLE_OPTIONS, "duration_seconds": 30},
        config=config,
        completion=broken,
    )
    assert len(script["scenes"]) >= 3
    assert all(len(scene["dialogue"]) == 2 for scene in script["scenes"])
    assert script["warnings"]


def test_render_2d_reports_a_renderer_that_produces_no_file(tmp_path):
    project = {"id": "a" * 32, "options": SAMPLE_OPTIONS}

    def empty_renderer(*args, **kwargs):
        return tmp_path / "missing.mp4", {}

    with pytest.raises(inspiration_production.ProductionError, match="tidak menghasilkan"):
        inspiration_production.render_2d(
            project,
            {"script": SAMPLE_SCRIPT, "story_bible": _bible()},
            project_dir=tmp_path,
            renderer=empty_renderer,
        )


def test_packaging_builds_private_metadata_and_ordered_subtitles(tmp_path):
    result = inspiration_production.package_project(
        {"id": "a" * 32, "options": SAMPLE_OPTIONS},
        {"script": SAMPLE_SCRIPT, "treatment": SAMPLE_TREATMENT,
         "production_2d": {"duration_seconds": 26}},
        project_dir=tmp_path,
    )
    assert result["title"] == "Jalan Pulang"
    assert result["hashtags"] and all(tag.startswith("#") for tag in result["hashtags"])
    assert "#islami" in result["hashtags"]
    subtitle = (tmp_path / result["subtitle_path"]).read_text(encoding="utf-8")
    assert "-->" in subtitle
    assert result["subtitle_cues"] >= 3
    assert "#" not in result["title"]


def test_islamic_upload_queue_never_goes_public_without_human_review(tmp_path):
    packaging = {"title": "T", "description": "D", "tags": ["islami"],
                 "subtitle_path": "packaging/subtitles.srt"}
    result = inspiration_production.enqueue_upload(
        {"id": "a" * 32, "options": SAMPLE_OPTIONS},
        {"packaging": packaging,
         "production_2d": {"video_path": "production/final.mp4", "video_sha256": "b" * 64},
         "accuracy": {"review_required": True, "reasons": ["1 klaim keagamaan menunggu review."]}},
        project_dir=tmp_path,
    )
    assert result["state"] == inspiration_publication.REVIEW_STATE
    assert result["visibility"] == "private"
    assert result["upload_allowed"] is False
    assert result["publication_allowed"] is False
    queue = inspiration_publication.UploadQueue(tmp_path)
    item = queue.items()[0]
    assert item["visibility"] == "private"
    with pytest.raises(inspiration_publication.PublicationError):
        queue.enqueue({**item, "visibility": "public"})
    approved = queue.approve(
        item["id"], operator="operator-uji",
        evidence="Sudah memeriksa rujukan ayat dan redaksi naskah di Studio.",
    )
    assert approved["state"] == inspiration_publication.QUEUED_STATE
    assert approved["visibility"] == "private"
    assert approved["publication_allowed"] is False


def test_clean_non_islamic_upload_is_still_private_only(tmp_path):
    packaging = {"title": "T", "description": "D", "tags": ["umum"],
                 "subtitle_path": "packaging/subtitles.srt"}
    result = inspiration_production.enqueue_upload(
        {"id": "a" * 32, "options": {**SAMPLE_OPTIONS, "islamic": False}},
        {"packaging": packaging,
         "production_2d": {"video_path": "production/final.mp4", "video_sha256": "e" * 64},
         "accuracy": {"review_required": False, "blocked": False}},
        project_dir=tmp_path,
    )
    assert result["state"] == inspiration_publication.QUEUED_STATE
    assert result["upload_allowed"] is True
    assert result["visibility"] == "private"
    assert result["publication_allowed"] is False


def test_blocked_accuracy_cannot_be_approved_for_upload(tmp_path):
    packaging = {"title": "T", "description": "D", "tags": [],
                 "subtitle_path": "packaging/subtitles.srt"}
    result = inspiration_production.enqueue_upload(
        {"id": "a" * 32, "options": SAMPLE_OPTIONS},
        {"packaging": packaging,
         "production_2d": {"video_path": "production/final.mp4", "video_sha256": "c" * 64},
         "accuracy": {"blocked": True, "reasons": ["Hadis tanpa sumber."]}},
        project_dir=tmp_path,
    )
    assert result["state"] == inspiration_publication.BLOCKED_STATE
    assert result["upload_allowed"] is False
    item = inspiration_publication.UploadQueue(tmp_path).items()[0]
    with pytest.raises(inspiration_publication.PublicationError, match="diblokir"):
        inspiration_publication.UploadQueue(tmp_path).approve(
            item["id"], operator="operator-uji",
            evidence="Percobaan menyetujui klaim yang sudah diblokir oleh gate akurasi.",
        )


def test_production_stage_failure_resumes_at_its_own_checkpoint(tmp_path):
    store = inspiration_studio.ProjectStore(tmp_path)
    project = store.create("https://example.com/watch/production", SAMPLE_OPTIONS)
    for stage in inspiration_studio.STAGES[: inspiration_studio.STAGES.index("story_bible")]:
        store.update_stage(project["id"], stage, status="completed", payload={"stage": stage})
    calls = []
    fail_once = {"value": True}

    def make_runner(name):
        def runner(project_row, context):
            calls.append(name)
            assert Path(context["project_dir"]).is_dir()
            if name == "production_2d" and fail_once["value"]:
                fail_once["value"] = False
                raise RuntimeError("suara neural belum siap")
            return {"stage": name}
        return runner

    runners = {stage: make_runner(stage) for stage in inspiration_studio.PRODUCTION_STAGES}
    with pytest.raises(RuntimeError, match="suara neural"):
        inspiration_studio.run_project(project["id"], store, runners=runners, from_stage="story_bible")
    failed = store.load(project["id"])
    assert failed["stages"]["story_bible"]["status"] == "completed"
    assert failed["stages"]["storyboard"]["status"] == "completed"
    assert failed["stages"]["production_2d"]["status"] == "failed"
    first_round = list(calls)

    inspiration_studio.run_project(project["id"], store, runners=runners, from_stage="production_2d")
    assert calls[: len(first_round)] == first_round
    assert calls[len(first_round):] == ["production_2d", "qc", "packaging", "upload_queue"]
    resumed = store.load(project["id"])
    assert all(resumed["stages"][stage]["status"] == "completed"
               for stage in inspiration_studio.PRODUCTION_STAGES)


def _tiny_film(path: Path) -> Path:
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
        "-frames:v", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", str(path),
    ], check=True, capture_output=True)
    return path


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg tidak tersedia")
def test_qc_runs_real_media_checks_and_reports_failure(tmp_path):
    video = _tiny_film(tmp_path / "final.mp4")
    (tmp_path / "final.srt").write_text(
        "1\n00:00:00,100 --> 00:00:00,800\nUji film pendek.\n", encoding="utf-8",
    )
    project = {"id": "a" * 32, "options": SAMPLE_OPTIONS}
    context = {"production_2d": {"video_path": video.name, "video_sha256": "d" * 64}}
    report = inspiration_production.run_qc(project, context, project_dir=tmp_path)
    assert report["passed"] is True
    assert report["checks"]["visual_audio"]["full_decode_passed"] is True
    assert report["checks"]["subtitle"]["passed"] is True
    assert (tmp_path / "qc" / "report.json").is_file()

    (tmp_path / "final.srt").write_text(
        "1\n00:00:00,800 --> 00:00:00,100\nTiming rusak.\n", encoding="utf-8",
    )
    with pytest.raises(inspiration_production.ProductionError, match="QC produksi gagal"):
        inspiration_production.run_qc(project, context, project_dir=tmp_path)
