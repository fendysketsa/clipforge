import io
import json
import os
import tempfile
import time
from pathlib import Path

import pytest
import clipper

from api import (
    ClipCandidate,
    ClipFile,
    ClipJob,
    ClipJobRequest,
    cleanup_clip_files,
    clip_artifact_paths,
    cleanup_job_files,
    cleanup_orphan_output_roots,
    cleanup_stale_runtime_artifacts,
    run_job,
)
from clipper import (
    UserFacingError,
    cleanup_intermediate,
    download_video,
    download_review_audio,
    extract_audio,
    fetch_metadata,
    friendly_youtube_error,
    prepare_uploaded_source,
    select_usable_source_media,
    source_media_integrity_error,
    source_media_candidates,
    ytdlp_base_options,
    youtube_download_strategies,
    youtube_ytdlp_cookie_source,
    youtube_review_audio_strategies,
    youtube_retry_reason,
)


def test_cleanup_removes_source_and_audio_keeps_clips():
    work = Path(tempfile.mkdtemp())
    (work / "source.mp4").write_bytes(b"x" * 100)
    (work / "audio_1800s.wav").write_bytes(b"y" * 100)
    (work / "transcript.json").write_text("[]")
    (work / "clips").mkdir()
    (work / "clips" / "clip_01.mp4").write_bytes(b"z" * 10)

    cleanup_intermediate(work, work / "source.mp4")

    names = {p.name for p in work.iterdir()}
    assert "source.mp4" not in names
    assert "audio_1800s.wav" not in names
    assert "transcript.json" in names
    assert "clips" in names
    assert (work / "clips" / "clip_01.mp4").exists()


def test_clip_artifact_paths_include_all_thumbnail_test_variants(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_dir = outputs / "demo" / "clips"
    clip_dir.mkdir(parents=True)
    video = clip_dir / "long_animate_demo.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    clip = ClipFile(
        name=video.name,
        url="/outputs/demo/clips/long_animate_demo.mp4",
        size_bytes=video.stat().st_size,
        thumbnail_variants=[
            "/outputs/demo/clips/long_animate_demo_thumb.jpg",
            "/outputs/demo/clips/long_animate_demo_thumb_b.jpg",
            "/outputs/demo/clips/long_animate_demo_thumb_c.jpg",
        ],
    )

    names = {path.name for path in clip_artifact_paths(clip)}

    assert "long_animate_demo_thumb.jpg" in names
    assert "long_animate_demo_thumb_b.jpg" in names
    assert "long_animate_demo_thumb_c.jpg" in names


def test_prepare_uploaded_source_does_not_copy():
    upload = Path(tempfile.mkdtemp()) / "video.mp4"
    upload.write_bytes(b"u" * 100)
    work = Path(tempfile.mkdtemp())

    returned, meta = prepare_uploaded_source(upload, work)

    # The upload is read in place, not duplicated into the work dir.
    assert returned == upload
    assert list(work.iterdir()) == []
    assert meta["ext"] == "mp4"


def test_prepare_rendered_clip_preserves_original_source_provenance(tmp_path):
    upload = tmp_path / "clip_01.mp4"
    upload.write_bytes(b"u" * 100)
    upload.with_suffix(".json").write_text(
        json.dumps(
            {
                "source_provenance": {
                    "title": "Sumber Asli",
                    "creator": "Kreator Asli",
                    "url": "https://youtu.be/source",
                    "license": "Creative Commons Attribution license",
                }
            }
        ),
        encoding="utf-8",
    )
    work = tmp_path / "work"
    work.mkdir()

    returned, meta = prepare_uploaded_source(upload, work)

    assert returned == upload
    assert meta["webpage_url"] == "https://youtu.be/source"
    assert meta["license"] == "Creative Commons Attribution license"
    assert meta["targeted_clip_repair"] is True


def test_cleanup_does_not_delete_external_upload():
    upload = Path(tempfile.mkdtemp()) / "video.mp4"
    upload.write_bytes(b"u" * 100)
    work = Path(tempfile.mkdtemp())

    # An uploaded source lives outside the work dir and must survive cleanup.
    cleanup_intermediate(work, upload)

    assert upload.exists()


class FinishedClipperProcess:
    def __init__(self, code: int, lines: list[str] | None = None):
        self.code = code
        self.pid = 999999
        self.stdout = iter(lines or [])

    def wait(self, timeout=None):
        return self.code

    def poll(self):
        return self.code


@pytest.mark.parametrize("exit_code", [0, 7])
def test_failed_or_empty_job_removes_entire_partial_workspace(monkeypatch, tmp_path, exit_code):
    import api

    outputs = tmp_path / "outputs"
    job = ClipJob(
        id=f"failed-{exit_code}",
        status="queued",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    workspace = outputs / job.id
    workspace.mkdir(parents=True)
    (workspace / "source.mp4.part").write_bytes(b"partial")
    (workspace / "audio.wav").write_bytes(b"partial audio")

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "job_secrets", {})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "preserve_job_files_on_cancel", set())
    monkeypatch.setattr(api, "build_clipper_command", lambda *_args, **_kwargs: ["clipper"])
    monkeypatch.setattr(
        api.subprocess,
        "Popen",
        lambda *_args, **_kwargs: FinishedClipperProcess(
            exit_code,
            ["USER_ERROR: rate/quality kandidat kurang tinggi"] if exit_code else [],
        ),
    )

    run_job(job.id)

    failed = api.jobs[job.id]
    assert failed.status == "failed"
    assert failed.clips == []
    assert failed.candidates == []
    assert not workspace.exists()
    assert "telah dihapus" in failed.logs[-1]


def test_rendered_file_without_surviving_candidate_audit_is_preserved_for_diagnosis(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    job = ClipJob(
        id="missing-candidate-audit",
        status="queued",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    workspace = outputs / job.id
    clip_path = workspace / "clips" / "clip_01.mp4"
    clip_path.parent.mkdir(parents=True)
    clip_path.write_bytes(b"rendered-but-unaudited")

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "job_secrets", {})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "preserve_job_files_on_cancel", set())
    monkeypatch.setattr(api, "build_clipper_command", lambda *_args, **_kwargs: ["clipper"])
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: FinishedClipperProcess(0))
    monkeypatch.setattr(
        api,
        "discover_clips",
        lambda *_args, **_kwargs: [
            ClipFile(name="clip_01.mp4", url="/outputs/demo/clips/clip_01.mp4", size_bytes=24)
        ],
    )
    monkeypatch.setattr(api, "discover_candidates", lambda *_args, **_kwargs: [])
    telegram_calls = []
    monkeypatch.setattr(api, "send_clip_success_telegram_alert", telegram_calls.append)

    run_job(job.id)

    failed = api.jobs[job.id]
    assert failed.status == "failed"
    assert workspace.exists()
    assert clip_path.exists()
    assert telegram_calls == []


def test_completed_clip_job_sends_telegram_success_alert(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    job = ClipJob(
        id="successful-alert",
        status="queued",
        request=ClipJobRequest(url="https://youtu.be/demo"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    candidate = ClipCandidate(
        index=1,
        start=0,
        end=30,
        duration=30,
        score=88,
        title="Hikmah yang Baik",
        reason="pesan lengkap",
        text="Pelajarannya, kita harus saling menghormati.",
    )
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clips/clip_01.mp4",
        size_bytes=24,
        title="Hikmah yang Baik",
        fyp_score=88,
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "job_secrets", {})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "preserve_job_files_on_cancel", set())
    monkeypatch.setattr(api, "build_clipper_command", lambda *_args, **_kwargs: ["clipper"])
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: FinishedClipperProcess(0))
    monkeypatch.setattr(api, "discover_clips", lambda *_args, **_kwargs: [clip])
    monkeypatch.setattr(api, "discover_candidates", lambda *_args, **_kwargs: [candidate])
    monkeypatch.setattr(
        api,
        "partition_completed_clips_by_integrity",
        lambda _request, clips: (clips, []),
    )
    monkeypatch.setattr(api, "remember_processed_source", lambda *_args, **_kwargs: None)
    telegram_calls = []
    monkeypatch.setattr(api, "send_clip_success_telegram_alert", telegram_calls.append)

    run_job(job.id)

    assert api.jobs[job.id].status == "completed"
    assert len(telegram_calls) == 1
    assert telegram_calls[0].id == job.id


def test_review_only_job_completes_with_candidates_and_no_render(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    job = ClipJob(
        id="viral-scan",
        status="queued",
        request=ClipJobRequest(
            url="https://youtu.be/demo",
            review_only=True,
            require_creative_commons=False,
        ),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    candidate = ClipCandidate(
        index=1,
        start=5,
        end=38,
        duration=33,
        score=86,
        title="Hook kuat dengan jawaban utuh",
        reason="Momen berdiri sendiri dan berakhir pada payoff.",
        text="Pertanyaan dibuka cepat dan dijawab sampai tuntas.",
        hook="Kenapa jawaban sederhana ini sering terlewat?",
        key_point_score=88,
        loop_score=84,
        retention_score=90,
        narrative_arc_score=87,
        narrative_arc_complete=True,
        boundary_quality="utuh",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "job_secrets", {})
    monkeypatch.setattr(api, "job_processes", {})
    monkeypatch.setattr(api, "cancelled_job_ids", set())
    monkeypatch.setattr(api, "preserve_job_files_on_cancel", set())
    monkeypatch.setattr(api, "build_clipper_command", lambda *_args, **_kwargs: ["clipper"])
    monkeypatch.setattr(api.subprocess, "Popen", lambda *_args, **_kwargs: FinishedClipperProcess(0))
    monkeypatch.setattr(api, "discover_clips", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(api, "discover_candidates", lambda *_args, **_kwargs: [candidate])
    telegram_calls = []
    monkeypatch.setattr(api, "send_clip_success_telegram_alert", telegram_calls.append)

    run_job(job.id)

    completed = api.jobs[job.id]
    assert completed.status == "completed"
    assert completed.clips == []
    assert len(completed.candidates) == 1
    assert completed.progress_detail == "Ranking potensi viral siap direview"
    assert telegram_calls == []


def test_source_media_candidates_never_reuses_ytdlp_partials(tmp_path):
    (tmp_path / "source.f137.mp4.part").write_bytes(b"incomplete")
    final = tmp_path / "source.mp4"
    final.write_bytes(b"complete")

    assert source_media_candidates(tmp_path) == [final]


def test_select_usable_source_skips_video_only_and_uses_audio_video(monkeypatch, tmp_path):
    import clipper

    video_only = tmp_path / "source.mp4"
    fallback = tmp_path / "source_fallback.webm"
    video_only.write_bytes(b"x" * 2048)
    fallback.write_bytes(b"y" * 2048)
    monkeypatch.setattr(
        clipper,
        "probe_media_stream_types",
        lambda path: {"video"} if path == video_only else {"video", "audio"},
    )

    assert select_usable_source_media(tmp_path) == fallback


def test_extract_audio_rejects_missing_track_before_running_ffmpeg(monkeypatch, tmp_path):
    import pytest
    import clipper

    source = tmp_path / "source.mp4"
    source.write_bytes(b"x" * 2048)
    monkeypatch.setattr(clipper, "probe_media_stream_types", lambda _path: {"video"})

    with pytest.raises(UserFacingError, match="tidak memiliki track audio"):
        extract_audio(source, tmp_path / "audio.wav")


def test_friendly_youtube_error_explains_network_failure():
    message = friendly_youtube_error(RuntimeError("[Errno 101] Network is unreachable"), "membaca metadata")

    assert "Upload Video" in message
    assert "membaca metadata" in message


def test_friendly_youtube_error_explains_403_after_embedded_retry():
    message = friendly_youtube_error(
        RuntimeError("unable to download video data: HTTP Error 403: Forbidden"),
        "mengunduh video",
    )

    assert "embedded/EJS" in message
    assert "Upload Video" in message
    assert "bukan penolakan hak cipta" in message
    assert "ERROR:" not in message


def test_youtube_retry_reason_distinguishes_recoverable_attempt_failures():
    assert "format audio-video" in youtube_retry_reason(
        RuntimeError("Requested format is not available")
    )
    assert "FFmpeg" in youtube_retry_reason(RuntimeError("ffmpeg exited with code 8"))
    assert "ditolak sementara" in youtube_retry_reason(
        RuntimeError("HTTP Error 403: Forbidden")
    )


def test_youtube_download_strategies_isolate_partial_files_and_add_embedded_retry(tmp_path):
    strategies = youtube_download_strategies(2160, tmp_path)

    assert [item["name"] for item in strategies] == [
        "default",
        "compatible_muxed",
        "web_embedded_ejs",
        "web_embedded_muxed",
        "web_safari_hls",
    ]
    assert len({item["outtmpl"] for item in strategies}) == 5
    assert "acodec!=none" in strategies[1]["format"]
    assert strategies[2]["extractor_args"]["youtube"]["player_client"] == ["web_embedded"]
    assert "acodec!=none" in strategies[3]["format"]
    assert "protocol^=m3u8" in strategies[4]["format"]
    assert strategies[4]["extractor_args"]["youtube"]["player_client"] == ["web_safari"]



def test_review_audio_strategies_are_audio_only_and_isolate_retries(tmp_path):
    strategies = youtube_review_audio_strategies(tmp_path, "1200s")

    assert [item["name"] for item in strategies] == [
        "default",
        "web_embedded_ejs",
        "web_safari",
    ]
    assert len({item["outtmpl"] for item in strategies}) == 3
    assert all("bestaudio" in item["format"] for item in strategies)
    assert all("bestvideo" not in item["format"] for item in strategies)


def test_download_review_audio_limits_range_and_uses_fallback(monkeypatch, tmp_path):
    import clipper

    attempted_options = []

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download is True
            attempted_options.append(self.options)
            if "embedded" not in self.options["outtmpl"]:
                raise RuntimeError("HTTP Error 403: Forbidden")
            target = Path(self.options["outtmpl"].replace("%(ext)s", "m4a"))
            target.write_bytes(b"audio-only")
            return {"id": "demo", "title": "Demo", "ext": "m4a"}

    monkeypatch.setattr(clipper, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(
        clipper,
        "probe_media_stream_types",
        lambda path: {"audio"} if path.exists() else set(),
    )
    monkeypatch.setattr(clipper, "ffmpeg_path", lambda: "/usr/bin/ffmpeg")

    path, metadata = download_review_audio(
        "https://youtu.be/demo",
        tmp_path,
        limit_seconds=1200,
    )

    assert path.name == "source_review_1200s_embedded.m4a"
    assert metadata["id"] == "demo"
    assert len(attempted_options) == 2
    assert all("bestvideo" not in item["format"] for item in attempted_options)
    assert attempted_options[1]["download_ranges"]({}, None) == [
        {"start_time": 0.0, "end_time": 1200.0}
    ]


def test_ytdlp_base_options_does_not_pin_a_stale_browser_user_agent():
    options = ytdlp_base_options()

    assert "User-Agent" not in options["http_headers"]
    assert options["http_headers"]["Accept-Language"].startswith("id-ID")
    assert "cookiefile" not in options


def test_external_ffmpeg_network_reads_are_bounded_before_each_input():
    from yt_dlp.downloader.external import FFmpegFD
    options = ytdlp_base_options()
    # Check yt-dlp's actual argument resolver instead of only mirroring a dict:
    # ffmpeg_i applies to all inputs; a wrong key silently loses the timeout.
    from yt_dlp import YoutubeDL
    downloader = FFmpegFD(YoutubeDL(options), options)
    assert downloader._configuration_args(('_i1', '_i')) == ['-rw_timeout', '25000000']
    assert downloader._configuration_args(('_i2', '_i')) == ['-rw_timeout', '25000000']
    assert '-rw_timeout' not in downloader._configuration_args(('_o1', '_o', ''))


def test_machine_progress_is_never_wrapped_into_fake_log_lines(capsys):
    detail = (
        "Mengunduh video sumber 50% · 450.0 MB/900 MB · 5.0 MB/dtk · "
        "ETA 90 dtk · jalur 1/5"
    )

    clipper.emit_progress(9, "source", detail)

    assert capsys.readouterr().out.splitlines() == [
        f"FENDY_CLIPPER_PROGRESS:9|source|{detail}"
    ]


def test_ytdlp_progress_reporter_emits_bounded_live_download_detail(monkeypatch):
    emitted = []
    reporter = clipper.YtdlpProgressReporter(
        media_label="video sumber",
        attempt=1,
        total_attempts=1,
        min_emit_interval=0,
    )
    monkeypatch.setattr(
        clipper,
        "emit_progress",
        lambda percent, stage, detail: emitted.append((percent, stage, detail)),
    )

    reporter(
        {
            "status": "downloading",
            "downloaded_bytes": 50 * 1024 * 1024,
            "total_bytes": 100 * 1024 * 1024,
            "speed": 5 * 1024 * 1024,
            "eta": 10,
        }
    )

    assert emitted == [
        (
            9,
            "source",
            "Mengunduh video sumber 50% · 50.0 MB/100 MB · 5.0 MB/dtk · ETA 10 dtk",
        )
    ]


def test_ytdlp_progress_reporter_throttles_same_progress_bucket(monkeypatch):
    emitted = []
    ticks = iter((100.0, 100.5, 102.1))
    reporter = clipper.YtdlpProgressReporter(
        media_label="video sumber",
        attempt=1,
        total_attempts=5,
        min_emit_interval=2,
    )
    monkeypatch.setattr(clipper.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(
        clipper,
        "emit_progress",
        lambda percent, stage, detail: emitted.append((percent, stage, detail)),
    )
    payload = {
        "status": "downloading",
        "downloaded_bytes": 25,
        "total_bytes": 100,
    }

    reporter(payload)
    reporter(payload)
    reporter(payload)

    assert len(emitted) == 2
    assert all(item[0] == 6 for item in emitted)
    assert all("jalur 1/5" in item[2] for item in emitted)


def test_ytdlp_base_options_uses_saved_youtube_login_without_disk_cookie_copy(
    monkeypatch, tmp_path
):
    state_path = tmp_path / "youtube_storage_state.json"
    state_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {
                        "name": "SID",
                        "value": "secret-auth-value",
                        "domain": ".youtube.com",
                        "path": "/",
                        "expires": time.time() + 3600,
                        "secure": True,
                    },
                    {
                        "name": "PREF",
                        "value": "hl=id",
                        "domain": ".youtube.com",
                        "path": "/",
                        "expires": -1,
                        "secure": True,
                    },
                    {
                        "name": "unrelated",
                        "value": "must-not-leak",
                        "domain": ".example.com",
                        "path": "/",
                        "expires": -1,
                        "secure": False,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("YOUTUBE_PLAYWRIGHT_STATE", str(state_path))
    monkeypatch.delenv("YOUTUBE_YTDLP_COOKIE_FILE", raising=False)
    monkeypatch.delenv("YOUTUBE_YTDLP_USE_AUTH", raising=False)

    options = ytdlp_base_options(use_youtube_auth=True)
    cookie_source = options["cookiefile"]
    cookie_text = cookie_source.getvalue()

    assert isinstance(cookie_source, io.StringIO)
    assert "\tSID\tsecret-auth-value" in cookie_text
    assert "\tPREF\thl=id" in cookie_text
    assert "must-not-leak" not in cookie_text


def test_youtube_cookie_source_rejects_expired_or_anonymous_state(monkeypatch, tmp_path):
    state_path = tmp_path / "youtube_storage_state.json"
    state_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {
                        "name": "SID",
                        "value": "expired",
                        "domain": ".youtube.com",
                        "expires": time.time() - 60,
                    },
                    {
                        "name": "PREF",
                        "value": "hl=id",
                        "domain": ".youtube.com",
                        "expires": -1,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("YOUTUBE_PLAYWRIGHT_STATE", str(state_path))
    monkeypatch.delenv("YOUTUBE_YTDLP_COOKIE_FILE", raising=False)
    monkeypatch.delenv("YOUTUBE_YTDLP_USE_AUTH", raising=False)

    assert youtube_ytdlp_cookie_source() is None


def test_youtube_cookie_source_can_be_disabled(monkeypatch, tmp_path):
    state_path = tmp_path / "youtube_storage_state.json"
    state_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {
                        "name": "SID",
                        "value": "secret-auth-value",
                        "domain": ".youtube.com",
                        "expires": -1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("YOUTUBE_PLAYWRIGHT_STATE", str(state_path))
    monkeypatch.setenv("YOUTUBE_YTDLP_USE_AUTH", "false")

    assert youtube_ytdlp_cookie_source() is None


def test_fetch_metadata_retries_bot_challenge_with_saved_session(monkeypatch, tmp_path):
    import clipper

    state_path = tmp_path / "youtube_storage_state.json"
    state_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {
                        "name": "SID",
                        "value": "secret-auth-value",
                        "domain": ".youtube.com",
                        "path": "/",
                        "expires": time.time() + 3600,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("YOUTUBE_PLAYWRIGHT_STATE", str(state_path))
    monkeypatch.delenv("YOUTUBE_YTDLP_COOKIE_FILE", raising=False)
    monkeypatch.delenv("YOUTUBE_YTDLP_USE_AUTH", raising=False)
    monkeypatch.setattr(clipper, "_YOUTUBE_AUTH_REQUIRED", False)
    attempted_options = []

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download is False
            attempted_options.append(self.options)
            if "cookiefile" not in self.options:
                raise RuntimeError("Sign in to confirm you're not a bot")
            return {"id": "demo", "title": "Demo"}

    monkeypatch.setattr(clipper, "YoutubeDL", FakeYoutubeDL)

    metadata = fetch_metadata("https://youtu.be/demo")

    assert metadata["id"] == "demo"
    assert len(attempted_options) == 2
    assert "cookiefile" not in attempted_options[0]
    assert isinstance(attempted_options[1]["cookiefile"], io.StringIO)
    assert clipper._YOUTUBE_AUTH_REQUIRED is True


def test_download_video_reaches_muxed_fallback_after_default_403(monkeypatch, tmp_path, capsys):
    import clipper

    attempted_options = []
    downloaded = tmp_path / "source_muxed.mp4"

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download is True
            attempted_options.append(self.options)
            if "source_muxed" not in self.options["outtmpl"]:
                self.options["logger"].error("ERROR: HTTP Error 403: Forbidden")
                raise RuntimeError("HTTP Error 403: Forbidden")
            downloaded.write_bytes(b"audio-video")
            return {"id": "demo", "title": "Demo", "ext": "mp4"}

    select_calls = 0

    def fake_select(_work_dir):
        nonlocal select_calls
        select_calls += 1
        return downloaded if downloaded.exists() else None

    monkeypatch.setattr(clipper, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(clipper, "select_usable_source_media", fake_select)
    monkeypatch.setattr(clipper, "source_media_integrity_error", lambda _path: None)
    monkeypatch.setattr(clipper, "ffmpeg_path", lambda: "/usr/bin/ffmpeg")

    path, metadata = download_video(
        "https://youtu.be/demo",
        tmp_path,
        limit_seconds=1200,
    )

    assert path == downloaded
    assert metadata["id"] == "demo"
    assert len(attempted_options) == 2
    assert attempted_options[0]["outtmpl"].endswith("source.%(ext)s")
    assert attempted_options[1]["outtmpl"].endswith("source_muxed.%(ext)s")
    assert all(
        item["download_ranges"]({}, None)
        == [{"start_time": 0.0, "end_time": 1200.0}]
        for item in attempted_options
    )
    assert select_calls >= 2
    assert all("logger" in item for item in attempted_options)
    output = capsys.readouterr().out
    assert "ERROR:" not in output
    assert "Mencoba alternatif berikutnya" in output
    assert "Fallback download berhasil" in output


def test_download_video_discards_corrupt_final_file_and_uses_next_strategy(
    monkeypatch, tmp_path, capsys
):
    import clipper

    attempted_options = []

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download is True
            attempted_options.append(self.options)
            output_name = (
                "source.mp4"
                if len(attempted_options) == 1
                else "source_muxed.mp4"
            )
            (tmp_path / output_name).write_bytes(b"downloaded-media")
            return {"id": "demo", "title": "Demo", "ext": "mp4"}

    monkeypatch.setattr(clipper, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(
        clipper,
        "probe_media_stream_types",
        lambda _path: {"video", "audio"},
    )
    monkeypatch.setattr(
        clipper,
        "source_media_integrity_error",
        lambda path: "Invalid NAL unit size" if path.name == "source.mp4" else None,
    )
    monkeypatch.setattr(clipper, "ffmpeg_path", lambda: "/usr/bin/ffmpeg")

    path, metadata = download_video("https://youtu.be/demo", tmp_path, limit_seconds=1200)

    assert path.name == "source_muxed.mp4"
    assert metadata["id"] == "demo"
    assert len(attempted_options) == 2
    assert not (tmp_path / "source.mp4").exists()
    output = capsys.readouterr().out
    assert "file dibuang dan jalur lain dicoba" in output


def test_source_media_integrity_error_decodes_video_and_audio(monkeypatch, tmp_path):
    import clipper

    source = tmp_path / "source.mp4"
    source.write_bytes(b"media")
    captured = {}

    class Result:
        returncode = 1
        stdout = ""
        stderr = "Invalid NAL unit size"

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Result()

    monkeypatch.setattr(
        clipper,
        "probe_media_stream_types",
        lambda _path: {"video", "audio"},
    )
    monkeypatch.setattr(clipper.subprocess, "run", fake_run)
    monkeypatch.setattr(clipper, "ffmpeg_path", lambda: "/usr/bin/ffmpeg")

    error = source_media_integrity_error(source)

    assert error == "Invalid NAL unit size"
    assert "-xerror" in captured["command"]
    assert captured["command"].count("-map") == 2
    assert captured["command"][-2:] == ["null", "-"]


def test_cleanup_clip_files_removes_output_artifacts(monkeypatch):
    import api

    outputs = Path(tempfile.mkdtemp())
    clip_dir = outputs / "work" / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_01.mp4"
    thumb_path = clip_dir / "clip_01_thumb.jpg"
    prompt_path = clip_dir / "clip_01_thumb.txt"
    caption_path = clip_dir / "clip_01_caption.txt"
    subtitle_path = clip_dir / "clip_01.srt"
    dynamic_caption_path = clip_dir / "clip_01.dynamic.ass"
    for path in (
        clip_path,
        thumb_path,
        prompt_path,
        caption_path,
        subtitle_path,
        dynamic_caption_path,
    ):
        path.write_bytes(b"x")

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/work/clips/clip_01.mp4",
        size_bytes=1,
        thumbnail_url="/outputs/work/clips/clip_01_thumb.jpg",
    )

    assert cleanup_clip_files(clip) == 8
    assert not clip_path.exists()
    assert not thumb_path.exists()
    assert not prompt_path.exists()
    assert not caption_path.exists()
    assert not subtitle_path.exists()
    assert not dynamic_caption_path.exists()
    assert not clip_dir.exists()


def test_clip_sidecar_title_reads_full_title(monkeypatch):
    import api

    outputs = Path(tempfile.mkdtemp())
    clip_dir = outputs / "work" / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_01_saya-tidak-condong-tidak-setuju-kepada-buy.mp4"
    clip_path.write_bytes(b"x")
    clip_path.with_suffix(".json").write_text(
        '{"title": "Saya Tidak Condong, Tidak Setuju Kepada Buyut Saya"}',
        encoding="utf-8",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    clip = ClipFile(
        name=clip_path.name,
        url="/outputs/work/clips/clip_01_saya-tidak-condong-tidak-setuju-kepada-buy.mp4",
        size_bytes=1,
    )

    assert api.clip_sidecar_title(clip) == "Saya Tidak Condong, Tidak Setuju Kepada Buyut Saya"


def test_enrich_clip_title_from_candidate_index_when_sidecar_missing(monkeypatch):
    import api

    outputs = Path(tempfile.mkdtemp())
    clip_dir = outputs / "work" / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_09_saya-tidak-condong-tidak-setuju-kepada-buy.mp4"
    clip_path.write_bytes(b"x")

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    clips = [
        ClipFile(
            name=clip_path.name,
            url="/outputs/work/clips/clip_09_saya-tidak-condong-tidak-setuju-kepada-buy.mp4",
            size_bytes=1,
        )
    ]
    candidates = [
        ClipCandidate(
            index=9,
            start=0,
            end=10,
            duration=10,
            score=90,
            title="Saya Tidak Condong Tidak Setuju Kepada Buya Arrazi",
            reason="test",
            text="test",
        )
    ]

    enriched = api.enrich_clips_with_candidate_titles(clips, candidates)

    assert enriched[0].title == "Saya Tidak Condong Tidak Setuju Kepada Buya Arrazi"


def test_enrich_job_source_metadata_from_output_metadata(monkeypatch):
    import api

    outputs = Path(tempfile.mkdtemp())
    clip_dir = outputs / "video-title" / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_01.mp4"
    clip_path.write_bytes(b"x")
    (outputs / "video-title" / "metadata.json").write_text(
        '{"title": "Judul Video Asli", "webpage_url": "https://youtu.be/demo", "uploader": "Channel Demo"}',
        encoding="utf-8",
    )

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)

    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/fallback"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name="clip_01.mp4",
                url="/outputs/video-title/clips/clip_01.mp4",
                size_bytes=1,
            )
        ],
    )

    enriched = api.enrich_job_source_metadata(job)

    assert enriched.source_title == "Judul Video Asli"
    assert enriched.source_url == "https://youtu.be/demo"
    assert enriched.source_uploader == "Channel Demo"


def test_cleanup_job_files_removes_related_output_folder(monkeypatch):
    import api

    outputs = Path(tempfile.mkdtemp())
    clip_dir = outputs / "video-title" / "clips"
    clip_dir.mkdir(parents=True)
    (outputs / "video-title" / "metadata.json").write_text("{}")
    (outputs / "video-title" / "candidates.json").write_text("[]")
    clip_path = clip_dir / "clip_01.mp4"
    clip_path.write_bytes(b"x")

    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {})

    job = ClipJob(
        id="job-1",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/x"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name="clip_01.mp4",
                url="/outputs/video-title/clips/clip_01.mp4",
                size_bytes=1,
            )
        ],
    )

    cleanup_job_files(job)

    assert not (outputs / "video-title").exists()


def test_cleanup_job_files_also_prunes_empty_job_id_parent(monkeypatch, tmp_path):
    import api

    outputs = tmp_path / "outputs"
    clip_dir = outputs / "job-uuid" / "video-title" / "clips"
    clip_dir.mkdir(parents=True)
    clip_path = clip_dir / "clip_01.mp4"
    clip_path.write_bytes(b"video")
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {})
    job = ClipJob(
        id="job-uuid",
        status="completed",
        request=ClipJobRequest(url="https://youtu.be/x"),
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        clips=[
            ClipFile(
                name=clip_path.name,
                url="/outputs/job-uuid/video-title/clips/clip_01.mp4",
                size_bytes=1,
            )
        ],
    )

    cleanup_job_files(job)

    assert not (outputs / "job-uuid").exists()


def test_orphan_sweep_preserves_referenced_and_recent_nonempty_roots(monkeypatch, tmp_path):
    import api
    import os

    outputs = tmp_path / "outputs"
    protected_file = outputs / "job-live" / "video" / "clips" / "clip_01.mp4"
    protected_file.parent.mkdir(parents=True)
    protected_file.write_bytes(b"keep")
    orphan_file = outputs / "job-orphan-old" / "video" / "source.mp4"
    orphan_file.parent.mkdir(parents=True)
    orphan_file.write_bytes(b"remove")
    recent_file = outputs / "job-orphan-recent" / "video" / "source.mp4"
    recent_file.parent.mkdir(parents=True)
    recent_file.write_bytes(b"keep for grace")
    empty_orphan = outputs / "job-orphan-empty"
    empty_orphan.mkdir(parents=True)

    old_timestamp = time.time() - 7200
    for path in [orphan_file, orphan_file.parent, orphan_file.parent.parent]:
        os.utime(path, (old_timestamp, old_timestamp))

    live_clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/job-live/video/clips/clip_01.mp4",
        size_bytes=1,
    )
    live_job = ClipJob(
        id="job-live",
        status="running",
        request=ClipJobRequest(url="https://youtu.be/live"),
        created_at="2026-08-22T00:00:00+00:00",
        updated_at="2026-08-22T00:00:00+00:00",
        clips=[live_clip],
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", outputs)
    monkeypatch.setattr(api, "jobs", {live_job.id: live_job})
    monkeypatch.setattr(api, "youtube_uploads", {})

    removed = cleanup_orphan_output_roots(min_age_seconds=3600)

    assert removed == 2
    assert protected_file.exists()
    assert recent_file.exists()
    assert not orphan_file.parent.parent.exists()
    assert not empty_orphan.exists()


def test_runtime_autoclean_removes_only_expired_disposable_files(monkeypatch, tmp_path):
    import api
    import os

    youtube_debug = tmp_path / "youtube_debug"
    tiktok_debug = tmp_path / "tiktok_debug"
    staging = tmp_path / "youtube_cdp_uploads"
    old_files = [
        youtube_debug / "old.html",
        tiktok_debug / "nested" / "old.png",
        staging / "old.mp4",
    ]
    recent_files = [
        youtube_debug / "recent.html",
        staging / "recent.mp4",
    ]
    for path in [*old_files, *recent_files]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"data")

    now = time.time()
    old_timestamp = now - 172_800
    for path in old_files:
        os.utime(path, (old_timestamp, old_timestamp))

    monkeypatch.setattr(api, "YOUTUBE_UPLOAD_DEBUG_DIR", youtube_debug)
    monkeypatch.setattr(api, "TIKTOK_UPLOAD_DEBUG_DIR", tiktok_debug)
    monkeypatch.setattr(api, "YOUTUBE_CDP_STAGING_DIR", staging)
    monkeypatch.setattr(api, "REPORT_CACHE_DIR", tmp_path / "report_cache")

    result = cleanup_stale_runtime_artifacts(
        now=now,
        debug_retention_seconds=86_400,
        staging_retention_seconds=86_400,
    )

    assert (result["files"], result["directories"], result["bytes"], result["errors"]) == (3, 1, 12, 0)
    assert all(not path.exists() for path in old_files)
    assert all(path.exists() for path in recent_files)


def test_browser_cache_cleanup_removes_only_regenerable_cache(tmp_path):
    import api
    import os

    profile = tmp_path / "data" / "social-chrome-profile"
    old_cache = profile / "Default" / "Cache" / "old.bin"
    fresh_cache = profile / "Default" / "Code Cache" / "fresh.bin"
    worker_cache = profile / "Default" / "Service Worker" / "CacheStorage" / "old-cache.bin"
    preserved = [
        profile / "Default" / "Cookies",
        profile / "Default" / "Login Data",
        profile / "Default" / "Local Storage" / "leveldb" / "data.ldb",
        profile / "Default" / "IndexedDB" / "site" / "data.ldb",
    ]
    for path in (old_cache, fresh_cache, worker_cache, *preserved):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * 8)
    now = time.time()
    for path in (old_cache, worker_cache):
        os.utime(path, (now - 3 * 86_400, now - 3 * 86_400))

    result = api.cleanup_browser_profile_caches(now=now, profiles=[profile])

    assert result["files"] == 2
    assert not old_cache.exists() and not worker_cache.exists()
    assert fresh_cache.exists()
    assert all(path.exists() for path in preserved)


def test_browser_profile_discovery_ignores_paths_outside_data(monkeypatch, tmp_path):
    import api

    monkeypatch.setattr(api, "BASE_DIR", tmp_path)
    outside = tmp_path / "outside-profile"
    outside.mkdir()
    monkeypatch.setattr(api, "YOUTUBE_LOGIN_PROFILE_DIR", str(outside))
    monkeypatch.setattr(api, "YOUTUBE_CHROMIUM_USER_DATA_DIR", "")
    monkeypatch.setattr(api, "TIKTOK_CHROMIUM_USER_DATA_DIR", "")

    assert api.browser_profile_dirs() == []


def test_runtime_autoclean_caps_each_debug_dir_oldest_first(monkeypatch, tmp_path):
    import api
    import os

    now = 100_000
    youtube_debug = tmp_path / "youtube_debug"
    youtube_debug.mkdir()
    tiktok_debug = tmp_path / "tiktok_debug"
    tiktok_debug.mkdir()
    oldest = youtube_debug / "oldest.png"
    kept = [
        youtube_debug / "newer.png",
        youtube_debug / "fresh.png",
        tiktok_debug / "older.png",
    ]
    for path, age in zip([oldest, *kept], [7200, 5400, 60, 9000]):
        path.write_bytes(b"x" * (512 * 1024))
        os.utime(path, (now - age, now - age))
    outside = tmp_path / "session.json"
    outside.write_text("{}")
    symlink = youtube_debug / "session.json"
    symlink.symlink_to(outside)
    monkeypatch.setenv("DATA_DEBUG_MAX_MB", "1")
    monkeypatch.setattr(api, "YOUTUBE_UPLOAD_DEBUG_DIR", youtube_debug)
    monkeypatch.setattr(api, "TIKTOK_UPLOAD_DEBUG_DIR", tiktok_debug)
    monkeypatch.setattr(api, "YOUTUBE_CDP_STAGING_DIR", tmp_path / "staging")
    monkeypatch.setattr(api, "REPORT_CACHE_DIR", tmp_path / "report_cache")

    result = cleanup_stale_runtime_artifacts(now=now)
    assert (result["files"], result["directories"], result["bytes"]) == (1, 0, 512 * 1024)
    assert not oldest.exists()
    assert all(path.exists() for path in [*kept, symlink, outside])

    monkeypatch.setenv("DATA_DEBUG_MAX_MB", "0")
    cleanup_stale_runtime_artifacts(now=now)
    assert kept[1].exists()


def test_runtime_cache_api_preview_cleanup_and_defer_active_upload(monkeypatch, tmp_path):
    import api
    from fastapi.testclient import TestClient

    debug = tmp_path / "data" / "youtube_debug"
    staging = tmp_path / "data" / "youtube_cdp_uploads"
    reports = tmp_path / "reports"
    cache = reports / ".cache"
    old_debug = debug / "trace.html"
    old_staged = staging / "staged.mp4"
    old_preview = cache / "preview.mp4"
    expired_report = cache / "expired.mp4"
    archive = reports / "archive.mp4"
    fresh = cache / "fresh.png"
    ignore = cache / ".gitignore"
    for file in (old_debug, old_staged, old_preview, expired_report, archive, ignore, fresh):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"fixture")
        if file != fresh:
            age = {old_staged: 2 * 86400, expired_report: 3 * 86400}.get(file, 7200)
            timestamp = time.time() - age
            os.utime(file, (timestamp, timestamp))
    linked_folder = cache / "linked"
    linked_folder.symlink_to(reports, target_is_directory=True)
    linked_archive = cache / "archive-copy.mp4"
    os.link(archive, linked_archive)
    monkeypatch.setattr(api, "YOUTUBE_UPLOAD_DEBUG_DIR", debug)
    monkeypatch.setattr(api, "TIKTOK_UPLOAD_DEBUG_DIR", tmp_path / "tiktok_debug")
    monkeypatch.setattr(api, "YOUTUBE_CDP_STAGING_DIR", staging)
    monkeypatch.setattr(api, "REPORT_CACHE_DIR", cache)
    monkeypatch.setattr(api, "BASE_DIR", tmp_path)
    monkeypatch.setattr(api, "runtime_data_cleanup_last_run", None)
    monkeypatch.setenv("DATA_AUTOCLEAN_ENABLED", "false")
    monkeypatch.setenv("DATA_DEBUG_RETENTION_DAYS", "2")
    monkeypatch.setenv("DATA_STAGING_RETENTION_DAYS", "1")
    monkeypatch.setenv("DATA_REPORT_CACHE_RETENTION_HOURS", "48")
    client = TestClient(api.app)

    with api.social_upload_execution_lock:
        automatic = api.run_runtime_data_cleanup()
        assert automatic["files"] == 1 and not expired_report.exists()
        status = client.get("/api/runtime/cache").json()
        assert status["automatic_enabled"] is False
        assert status["last_run"]["trigger"] == "automatic"
        assert status["preview"]["files"] == 2
        assert status["preview"]["categories"]["youtube_staging"]["deferred"] is True
        assert client.post("/api/runtime/cache/cleanup", json={"confirm": False}).status_code == 422
        assert old_debug.exists() and old_preview.exists() and old_staged.exists()
        result = client.post("/api/runtime/cache/cleanup", json={"confirm": True}).json()
        assert (result["files"], result["bytes"]) == (2, 14)

    assert not old_debug.exists() and not old_preview.exists()
    assert all(file.exists() for file in (old_staged, archive, fresh, ignore, linked_folder, linked_archive))
    status = client.get("/api/runtime/cache").json()
    assert status["last_run"]["trigger"] == "manual"
    assert status["preview"]["categories"]["youtube_staging"]["files"] == 1
    assert client.post("/api/runtime/cache/cleanup", json={"confirm": True}).json()["files"] == 1
    assert client.post("/api/runtime/cache/cleanup", json={"confirm": True}).json()["files"] == 0
