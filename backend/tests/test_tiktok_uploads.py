import json
import hashlib
import re
from types import SimpleNamespace

import pytest

import api
import tiktok_uploader
from api import (
    ClipFile,
    ClipJob,
    ClipJobRequest,
    TikTokUploadRequest,
    build_tiktok_upload_command,
    create_tiktok_upload_record,
    delete_completed_youtube_upload_clip,
    tiktok_caption_for_clip,
)
from tiktok_uploader import (
    UploadError,
    _launch_with_retry,
    clean_handle,
    content_caption_matches,
    env_int,
    login_and_capture,
    save_session_state,
    select_google_login,
    select_qr_login,
    set_caption,
    set_only_you,
    set_public,
    tiktok_content_snapshot,
    upload_video,
    validate_target_account,
    wait_for_post_button,
    wait_for_post_submission,
    wait_for_new_tiktok_post,
)
from tiktok_strategy import build_tiktok_strategy, tiktok_caption_from_strategy


@pytest.fixture(autouse=True)
def valid_test_upload_duration(monkeypatch):
    """Synthetic byte fixtures stand in for already validated rendered MP4s."""
    monkeypatch.setattr(api, "upload_media_duration_issue", lambda _path: None)


def make_job(clip: ClipFile) -> ClipJob:
    return ClipJob(
        id="job-tiktok",
        status="completed",
        request=ClipJobRequest(source_file="owned.mp4", confirm_source_rights=True),
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        clips=[clip],
    )


@pytest.mark.parametrize(
    ("setter", "current_label"),
    [
        (set_public, "Everyone"),
        (set_only_you, "Only you"),
    ],
)
def test_tiktok_visibility_accepts_already_selected_value(
    monkeypatch,
    setter,
    current_label,
):
    clicked = []
    trigger = SimpleNamespace(
        inner_text=lambda **_kwargs: current_label,
        click=lambda: clicked.append(True),
    )
    monkeypatch.setattr(tiktok_uploader, "first_visible", lambda *_args, **_kwargs: trigger)

    setter(SimpleNamespace())

    assert clicked == []


def test_tiktok_caption_removes_shorts_and_adds_relevant_islamic_tags():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clip_01.mp4",
        size_bytes=10,
        title="Nasihat ustadz tentang menjaga lisan #Shorts",
        is_correct=True,
    )
    caption = tiktok_caption_for_clip(make_job(clip), clip, 1)

    assert "#Shorts" not in caption
    assert "#Islam" in caption
    assert "#Dakwah" in caption
    assert len(caption) <= 2200


def test_tiktok_cron_caption_adds_compact_source_credit_only_for_schedule():
    clip = ClipFile(
        name="clip_01.mp4",
        url="/outputs/demo/clip_01.mp4",
        size_bytes=10,
        title="Pelajaran dari sebuah kajian",
        is_correct=True,
    )
    cron_job = ClipJob(
        id="job-tiktok-cron",
        status="completed",
        request=ClipJobRequest(
            url="https://youtu.be/source12345",
            scheduled_public_source_credit=True,
        ),
        created_at="2026-10-21T00:00:00+00:00",
        updated_at="2026-10-21T00:00:00+00:00",
        source_title="Kajian Sumber",
        source_url="https://youtu.be/source12345",
        source_uploader="Channel Asli",
        clips=[clip],
    )

    cron_caption = tiktok_caption_for_clip(cron_job, clip, 1)
    manual_caption = tiktok_caption_for_clip(make_job(clip), clip, 1)

    assert "Sumber: Channel Asli — Kajian Sumber" in cron_caption
    assert "https://youtu.be/source12345" in cron_caption
    assert "Sumber:" not in manual_caption
    assert len(cron_caption) <= 2200


@pytest.mark.parametrize(
    ("title", "hook", "expected_series"),
    [
        ("Bolehkah doa setelah shalat?", "Bagaimana hukumnya?", "tanya_jawab_islam"),
        ("Kesalahan wudhu yang sering terjadi", "Periksa bagian ini", "kesalahan_ibadah_sehari_hari"),
        ("Makna sabar saat diuji", "Sabar bukan berarti diam", "nasihat_sering_disalahpahami"),
        ("Ini yang membuat hati terasa indah", "Simak penjelasan ustadz", "kajian_islam_ringkas"),
        ("Pertama, masyarakat sudah siap", "Siapa pun dapat mengambil pelajaran", "cerita_umum"),
    ],
)
def test_tiktok_strategy_selects_a_stable_content_series(title, hook, expected_series):
    first = build_tiktok_strategy(title=title, hook=hook, text=title, stable_key="clip-01")
    second = build_tiktok_strategy(title=title, hook=hook, text=title, stable_key="clip-01")

    assert first["series_id"] == expected_series
    assert first["experiment_id"] == second["experiment_id"]
    assert first["visual_recipe"] == second["visual_recipe"]
    assert first["measure"] == [
        "views",
        "watched_full_percentage",
        "average_watch_time_seconds",
        "shares",
        "saves",
        "comments",
        "followers_gained",
    ]


def test_tiktok_strategy_caption_keeps_source_copy_and_adds_non_coercive_cta():
    strategy = build_tiktok_strategy(
        title="Makna ikhlas",
        hook="Ikhlas tidak menghapus ikhtiar",
        text="Nasihat tentang ikhlas dan ikhtiar.",
        stable_key="clip-ikhlas",
    )

    caption = tiktok_caption_from_strategy("Penjelasan ringkas dari kajian. #Shorts", strategy)

    assert "Penjelasan ringkas dari kajian." in caption
    assert strategy["series_label"] not in caption
    assert "#Shorts" not in caption
    assert "share kalau Muslim" not in caption
    assert len(caption) <= 600


@pytest.mark.parametrize('title,expected',[
    ('Yuta dan Mio takut saat bermain Roblox','gaming'),
    ('Scanner Minecraft membaca inventory','gaming'),
    ('Niatnya jadi drummer, malah mencari bunyinya','komedi'),
    ('Warung ini menyajikan makanan gurih','kuliner'),
    ('Kebijakan pemerintah dibahas warga','konteks_publik'),
    ('Cerita perjalanan seorang teman','cerita_umum'),
])
def test_unrelated_topics_never_get_a_religious_series_or_hashtags(title,expected):
    strategy=build_tiktok_strategy(title=title,text=title,stable_key=title)
    assert strategy['series_id']==expected
    caption=tiktok_caption_from_strategy(title,strategy)
    assert not any(word in (caption+strategy['series_eyebrow']).casefold() for word in ['kajian','ibadah','#islam','dakwah'])


def test_tiktok_caption_uses_new_handle_and_platform_hashtags():
    strategy = build_tiktok_strategy(
        title="Makna ikhlas",
        hook="Ikhlas tidak menghapus ikhtiar",
        text="Nasihat tentang ikhlas dan ikhtiar.",
        stable_key="clip-handle",
    )

    caption = tiktok_caption_from_strategy(
        "Kajian Jamaat Tablek dari @ryuundyofficial. #Islam #Shorts",
        strategy,
    )

    assert "Jamaah Tablig" in caption
    assert "@ryuundy.studio" in caption
    assert "@ryuundyofficial" not in caption
    assert "#Islam" in caption
    assert "#Shorts" not in caption


def test_tiktok_caption_removes_template_noise_and_duplicate_ctas():
    strategy = build_tiktok_strategy(
        title="Kalau orang Islam seperti ini",
        hook="Kalau orang Islam seperti ini, apa yang terjadi dengan mereka?",
        text="Jawaban singkat dari kajian.",
        stable_key="caption-cleanup",
    )
    caption = tiktok_caption_from_strategy(
        """Kalau orang Islam seperti ini, apa yang terjadi dengan mereka?

Untuk direnungkan:
Hikmah mana yang paling ngena?

Bagikan pembahasan ini kepada orang yang mungkin membutuhkannya.

#viralindonesia #trendingindonesia #kontenpilihan #KesehatanReligius #Shorts""",
        strategy,
    )

    assert caption.startswith(
        "Apa yang terjadi ketika seorang Muslim berada dalam kondisi seperti ini?"
    )
    assert "Seri:" not in caption
    assert "Untuk direnungkan" not in caption
    assert "Bagikan pembahasan" not in caption
    assert "#viralindonesia" not in caption
    assert "#KesehatanReligius" not in caption
    assert "#MuslimIndonesia" in caption
    assert caption.count("Simpan") == 1
    assert len(re.findall(r"#[\w\d_]+", caption)) <= 5


def test_tiktok_caption_normalizes_the_full_legacy_caption():
    strategy = build_tiktok_strategy(
        title="Kalau orang Islam seperti ini",
        hook="Kalau orang Islam seperti ini, apa yang terjadi dengan mereka?",
        text="Jawaban singkat dari kajian.",
        stable_key="legacy-caption-cleanup",
    )
    strategy["cta"] = (
        "Simpan untuk dipelajari lagi. Tulis pertanyaan lanjutan dengan santun."
    )
    caption = tiktok_caption_from_strategy(
        """Seri: Jawaban Ustadz 30 Detik

Poin penting dari penjelasan ini: Kalau orang islam seperti ini. wah, udah lama

Kalau orang Islam seperti ini, apa yang terjadi dengan mereka?

Untuk direnungkan:
Hikmah mana yang paling ngena?

Bagikan pembahasan ini kepada orang yang mungkin membutuhkannya.

#viralindonesia #trendingindonesia #kontenpilihan #KesehatanReligius

Simpan untuk dipelajari lagi. Tulis pertanyaan lanjutan dengan santun.

#JawabanUstadz #KajianIslam #BelajarIslam #Islam #Dakwah""",
        strategy,
    )

    assert caption == """Apa yang terjadi ketika seorang Muslim berada dalam kondisi seperti ini?

Penjelasan lengkapnya penting agar pertanyaan dan jawaban tidak dipahami di luar konteks.

Simpan video ini sebagai bahan belajar.

#TanyaJawabIslam #KajianIslam #BelajarIslam #Islam #MuslimIndonesia"""


def test_tiktok_upload_record_is_always_only_you(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"owned-render")
    clip = ClipFile(
        name=video.name,
        url="/outputs/demo/clip_01.mp4",
        size_bytes=video.stat().st_size,
        title="Hikmah sabar",
        is_correct=True,
    )
    job = make_job(clip)
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_args: None)

    upload = create_tiktok_upload_record(job.id, TikTokUploadRequest(clip_url=clip.url))

    assert upload.visibility == "only_you"
    assert upload.target_handle == "titikbalikislami"
    assert upload.upload_confirmed is False
    assert upload.series_label == "Nasihat & Hikmah"
    assert upload.opening_hook
    assert upload.visual_recipe
    assert upload.experiment_id
    assert any("Only you" in line for line in upload.logs)


def test_permissioned_youtube_repost_creates_public_upload_without_a_broken_logger(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_02.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"permissioned-render")
    clip = ClipFile(name=video.name, url="/outputs/demo/clip_02.mp4",
        size_bytes=video.stat().st_size, title="Hikmah sabar", is_correct=True)
    job = ClipJob(id="job-permissioned", status="completed", created_at=api.now_iso(),
        updated_at=api.now_iso(),
        request=ClipJobRequest(source_file="owned.mp4", confirm_source_rights=True,
            source_rights_evidence="Izin tertulis dari pemilik untuk memposting ulang ke TikTok."),
        clips=[clip])
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_args: None)
    monkeypatch.setenv("TIKTOK_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    monkeypatch.setenv("TIKTOK_DEFAULT_VISIBILITY", "public")

    upload = create_tiktok_upload_record(job.id, TikTokUploadRequest(
        clip_url=clip.url, visibility="public"), allow_audited_automation=True)

    assert upload.visibility == "public"
    assert api.tiktok_permissioned_repost_ok(job.request) is True


def test_tiktok_public_upload_requires_explicit_switch(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"owned-render")
    clip = ClipFile(
        name=video.name,
        url="/outputs/demo/clip_01.mp4",
        size_bytes=video.stat().st_size,
        title="Hikmah sabar",
        is_correct=True,
    )
    job = make_job(clip)
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_args: None)

    monkeypatch.delenv("TIKTOK_ALLOW_PUBLIC_AUTO_UPLOAD", raising=False)
    held = create_tiktok_upload_record(
        job.id,
        TikTokUploadRequest(clip_url=clip.url, visibility="public"),
    )
    assert held.visibility == "only_you"

    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setenv("TIKTOK_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    public = create_tiktok_upload_record(
        job.id,
        TikTokUploadRequest(clip_url=clip.url, visibility="public"),
    )
    command = build_tiktok_upload_command(public)

    assert public.visibility == "public"
    assert command[command.index("--visibility") + 1] == "public"
    assert any("semua orang" in line for line in public.logs)


def test_tiktok_upload_command_keeps_account_guard_before_subcommand(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    clip = ClipFile(
        name=video.name,
        url="/outputs/demo/clip_01.mp4",
        size_bytes=5,
        title="Kajian singkat",
        is_correct=True,
    )
    job = make_job(clip)
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "tiktok_uploads", {})
    monkeypatch.setattr(api, "youtube_monetization_preflight_issue", lambda *_args: None)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    upload = create_tiktok_upload_record(job.id, TikTokUploadRequest(clip_url=clip.url, dry_run=True))

    command = build_tiktok_upload_command(upload)
    upload_index = command.index("upload")

    assert command[command.index("--target-handle") + 1] == "titikbalikislami"
    assert command.index("--target-handle") < upload_index
    assert command[upload_index + 1] == str(video)
    assert "--dry-run" in command


def test_tiktok_gui_login_command_uses_cdp_without_locking_profile(monkeypatch):
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "tiktok_chromium_profile_ready", lambda: True)

    command = api.build_tiktok_base_command(
        force_profile=True,
        cdp_url="http://127.0.0.1:9444",
    )

    assert command[command.index("--cdp-url") + 1] == "http://127.0.0.1:9444"
    assert "--chromium-user-data-dir" not in command


def test_tiktok_external_browser_mode_never_launches_chrome_inside_container(monkeypatch):
    monkeypatch.setenv("TIKTOK_CDP_EXTERNAL_BROWSER", "true")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: False)
    monkeypatch.setattr(
        api.subprocess,
        "Popen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not launch")),
    )

    with pytest.raises(RuntimeError, match="Chrome host TikTok tidak aktif"):
        api.open_tiktok_login_browser([])


def test_tiktok_cdp_capture_uses_uploader_identity_validation(monkeypatch):
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")

    command = api.build_tiktok_cdp_capture_command()

    assert command[:2] == [api.sys.executable, "tiktok_uploader.py"]
    assert command[command.index("--cdp-url") + 1] == "http://127.0.0.1:9444"
    assert command[command.index("--target-handle") + 1] == "titikbalikislami"
    assert command[-3] == "login"
    assert "capture-tiktok-cdp-session.py" not in " ".join(command)


def test_tiktok_cdp_launcher_keeps_chrome_supervised(monkeypatch, tmp_path):
    launcher_log = tmp_path / "launcher.log"
    chrome_log = tmp_path / "chrome.log"
    chrome_log.write_text("DevTools listening\n", encoding="utf-8")
    monkeypatch.setattr(api, "TIKTOK_CDP_REFRESH_LOG", launcher_log)
    monkeypatch.setattr(api, "TIKTOK_CHROME_LOG", chrome_log)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "YOUTUBE_CDP_URL", "http://127.0.0.1:9333")
    monkeypatch.setattr(api, "tiktok_cdp_process", None)
    monkeypatch.setattr(api, "build_tiktok_cdp_launcher_command", lambda: ["launcher"])
    monkeypatch.setattr(api, "youtube_graphical_process_env", lambda: {"DISPLAY": ":1"})
    readiness = iter([False, True])
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: next(readiness))
    calls = []

    class Process:
        def poll(self):
            return None

    def popen(command, **kwargs):
        calls.append((command, kwargs))
        return Process()

    monkeypatch.setattr(api.subprocess, "Popen", popen)
    logs = []

    api.open_tiktok_login_browser(logs)

    assert calls[0][0] == ["launcher"]
    assert calls[0][1]["env"]["TIKTOK_CHROME_BACKGROUND"] == "false"
    assert calls[0][1]["start_new_session"] is True
    assert api.tiktok_cdp_process is not None
    assert any("Chrome GUI TikTok siap" in line for line in logs)


def test_tiktok_chrome_startup_error_explains_stale_xauthority_without_noise():
    message = api.tiktok_chrome_startup_error(
        ["Xauthority bridge kedaluwarsa; cookie desktop aktif berubah."],
        [
            "[143:206:ERROR:third_party/webrtc/p2p/base/stun_port.cc:124] Binding request timed out",
            "Invalid MIT-MAGIC-COOKIE-1 key",
        ],
        exit_code=1,
    )

    assert "cookie Xauthority berubah" in message
    assert "tunggu beberapa detik" in message
    assert "stun_port.cc" not in message


def test_text_file_lines_since_excludes_previous_chrome_failures(tmp_path):
    log_path = tmp_path / "chrome.log"
    log_path.write_text("old Invalid MIT-MAGIC-COOKIE-1 key\n", encoding="utf-8")
    offset = log_path.stat().st_size
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write("current startup failure\n")

    assert api.text_file_lines_since(log_path, offset) == ["current startup failure"]


def test_tiktok_upload_prefers_live_persistent_cdp_by_default(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.delenv("TIKTOK_UPLOAD_USE_CDP", raising=False)
    upload = api.TikTokUploadJob(
        id="upload-cdp",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )

    command = api.build_tiktok_upload_command(upload)

    assert command[command.index("--cdp-url") + 1] == "http://127.0.0.1:9444"
    assert "--chromium-user-data-dir" not in command


def test_tiktok_upload_can_explicitly_disable_live_cdp(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "false")
    upload = api.TikTokUploadJob(
        id="upload-cdp-explicit",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )

    command = api.build_tiktok_upload_command(upload)

    assert "--cdp-url" not in command
    assert "--chromium-user-data-dir" not in command


def test_tiktok_upload_command_can_bypass_unresponsive_cdp(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    upload = api.TikTokUploadJob(
        id="upload-storage-fallback",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )

    command = api.build_tiktok_upload_command(upload, allow_cdp=False)

    assert "--cdp-url" not in command
    assert "--chromium-user-data-dir" not in command


def test_tiktok_upload_falls_back_to_saved_session_after_cdp_timeout(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    upload = api.TikTokUploadJob(
        id="upload-cdp-timeout",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setattr(
        api,
        "restart_tiktok_login_browser",
        lambda _logs: (_ for _ in ()).throw(RuntimeError("restart unavailable")),
    )
    monkeypatch.setattr(api, "tiktok_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "schedule_cross_platform_cleanup_after_tiktok", lambda _upload: None)
    process_results = [
        (["USER_ERROR:Uploader TikTok gagal: BrowserType.connect_over_cdp: Timeout 15000ms exceeded.\n"], 1),
        (["UPLOAD_CONFIRMED:private\n", "VIDEO_URL:https://www.tiktok.com/@titikbalikislami\n"], 0),
    ]
    commands = []

    class Process:
        def __init__(self, command, **_kwargs):
            commands.append(command)
            lines, self.returncode = process_results[len(commands) - 1]
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_upload(upload.id)

    assert "--cdp-url" in commands[0]
    assert "--cdp-url" not in commands[1]
    completed = api.tiktok_uploads[upload.id]
    assert completed.status == "completed"
    assert completed.upload_confirmed is True
    assert any("session tersimpan" in line for line in completed.logs)


def test_tiktok_upload_falls_back_after_cdp_file_transfer_timeout(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    upload = api.TikTokUploadJob(
        id="upload-cdp-file-timeout",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setattr(api, "tiktok_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "schedule_cross_platform_cleanup_after_tiktok", lambda _upload: None)
    process_results = [
        ([
            "USER_ERROR:Transfer file CDP TikTok gagal sebelum posting; "
            "tidak ada posting yang dibuat. Detail: Locator.set_input_files: Timeout 300000ms exceeded.\n"
        ], 1),
        (["UPLOAD_CONFIRMED:private\n", "VIDEO_URL:https://www.tiktok.com/@titikbalikislami\n"], 0),
    ]
    commands = []

    class Process:
        def __init__(self, command, **_kwargs):
            commands.append(command)
            lines, self.returncode = process_results[len(commands) - 1]
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_upload(upload.id)

    assert "--cdp-url" in commands[0]
    assert "--cdp-url" not in commands[1]
    completed = api.tiktok_uploads[upload.id]
    assert completed.status == "completed"
    assert completed.upload_confirmed is True
    assert any("macet sebelum posting" in line for line in completed.logs)


def test_tiktok_confirmation_wins_over_late_browser_error(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    upload = api.TikTokUploadJob(
        id="upload-confirmed-then-browser-error",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "schedule_cross_platform_cleanup_after_tiktok", lambda _upload: None)

    class Process:
        stdout = iter([
            "UPLOAD_CONFIRMED:private\n",
            "USER_ERROR:browser disconnected while saving session\n",
        ])

        def __init__(self, _command, **_kwargs):
            pass

        def wait(self):
            return 1

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_upload(upload.id)

    completed = api.tiktok_uploads[upload.id]
    assert completed.status == "completed"
    assert completed.upload_confirmed is True
    assert completed.error is None
    assert any("tidak upload ulang" in line for line in completed.logs)


def test_tiktok_upload_falls_back_to_saved_session_when_cdp_profile_is_logged_out(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    upload = api.TikTokUploadJob(
        id="upload-cdp-logged-out",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setattr(api, "tiktok_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "schedule_cross_platform_cleanup_after_tiktok", lambda _upload: None)
    process_results = [
        (["USER_ERROR:Sesi TikTok belum login. Klik Login TikTok lalu lanjutkan dengan Google di Chrome.\n"], 2),
        (["UPLOAD_CONFIRMED:private\n", "VIDEO_URL:https://www.tiktok.com/@titikbalikislami\n"], 0),
    ]
    commands = []

    class Process:
        def __init__(self, command, **_kwargs):
            commands.append(command)
            lines, self.returncode = process_results[len(commands) - 1]
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_upload(upload.id)

    assert "--cdp-url" in commands[0]
    assert "--cdp-url" not in commands[1]
    completed = api.tiktok_uploads[upload.id]
    assert completed.status == "completed"
    assert completed.upload_confirmed is True
    assert any("sebelum meminta login baru" in line for line in completed.logs)


def test_tiktok_upload_restarts_stuck_cdp_before_falling_back(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    upload = api.TikTokUploadJob(
        id="upload-cdp-restart",
        source_job_id="job-tiktok",
        clip_url="/outputs/demo/clip_01.mp4",
        clip_name=video.name,
        status="queued",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:00:00+00:00",
        caption="caption",
        target_handle="titikbalikislami",
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_uploads", {upload.id: upload})
    monkeypatch.setattr(api, "save_tiktok_uploads_unlocked", lambda: None)
    monkeypatch.setattr(api, "schedule_cross_platform_cleanup_after_tiktok", lambda _upload: None)
    restart_calls = []
    monkeypatch.setattr(api, "restart_tiktok_login_browser", lambda _logs: restart_calls.append(True))
    process_results = [
        (["USER_ERROR:Uploader TikTok gagal: BrowserType.connect_over_cdp: Timeout 15000ms exceeded.\n"], 1),
        (["UPLOAD_CONFIRMED:private\n", "VIDEO_URL:https://www.tiktok.com/@titikbalikislami\n"], 0),
    ]
    commands = []

    class Process:
        def __init__(self, command, **_kwargs):
            commands.append(command)
            lines, self.returncode = process_results[len(commands) - 1]
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_upload(upload.id)

    assert restart_calls == [True]
    assert "--cdp-url" in commands[0]
    assert "--cdp-url" in commands[1]
    assert api.tiktok_uploads[upload.id].status == "completed"


def test_tiktok_session_check_uses_live_cdp_without_saved_state(monkeypatch):
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_login_status", api.YouTubeLoginStatus(active=False))
    commands = []

    def run(command, **_kwargs):
        commands.append(command)
        return SimpleNamespace(
            returncode=0,
            stdout="TARGET_ACCOUNT_CONFIRMED:@titikbalikislami\nSESSION_SAVED:/tmp/state.json\n",
            stderr="",
        )

    monkeypatch.setattr(api.subprocess, "run", run)

    status = api.check_tiktok_session()

    assert status.ok is True
    assert commands[0][commands[0].index("--cdp-url") + 1] == "http://127.0.0.1:9444"


def test_tiktok_session_check_can_use_saved_state_without_touching_live_cdp(monkeypatch):
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setattr(api, "TIKTOK_CDP_URL", "http://127.0.0.1:9444")
    monkeypatch.setattr(api, "tiktok_login_status", api.YouTubeLoginStatus(active=False))
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "false")
    commands = []

    def run(command, **_kwargs):
        commands.append(command)
        return SimpleNamespace(
            returncode=0,
            stdout="TARGET_ACCOUNT_CONFIRMED:@titikbalikislami\nSESSION_SAVED:/tmp/state.json\n",
            stderr="",
        )

    monkeypatch.setattr(api.subprocess, "run", run)

    status = api.check_tiktok_session()

    assert status.ok is True
    assert len(commands) == 1
    assert "--cdp-url" not in commands[0]


def test_tiktok_detects_only_current_chrome_x11_render_failure(monkeypatch, tmp_path):
    chrome_log = tmp_path / "tiktok-chrome.log"
    monkeypatch.setattr(api, "TIKTOK_CHROME_LOG", chrome_log)
    chrome_log.write_text(
        "Authorization required, but no authorization protocol specified\n"
        "DevTools listening on ws://127.0.0.1:9444/devtools/browser/new\n",
        encoding="utf-8",
    )
    assert api.tiktok_chrome_rendering_broken() is False

    with chrome_log.open("a", encoding="utf-8") as handle:
        handle.write("ERR: Could not open the default X display.\n")
    assert api.tiktok_chrome_rendering_broken() is True


def test_tiktok_state_requires_a_tiktok_cookie(monkeypatch, tmp_path):
    state = tmp_path / "state.json"
    state.write_text(
        json.dumps({"cookies": [{"name": "sessionid", "domain": ".youtube.com"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "TIKTOK_PLAYWRIGHT_STATE", state)
    assert api.tiktok_auth_state_exists() is False

    state.write_text(
        json.dumps({"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "expires": -1}]}),
        encoding="utf-8",
    )
    assert api.tiktok_auth_state_exists() is True


def test_tiktok_state_rejects_anonymous_and_expired_cookies(monkeypatch, tmp_path):
    state = tmp_path / "state.json"
    monkeypatch.setattr(api, "TIKTOK_PLAYWRIGHT_STATE", state)

    state.write_text(
        json.dumps({"cookies": [{"name": "ttwid", "domain": ".tiktok.com", "expires": -1}]}),
        encoding="utf-8",
    )
    assert api.tiktok_auth_state_exists() is False

    state.write_text(
        json.dumps({"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "expires": 1}]}),
        encoding="utf-8",
    )
    assert api.tiktok_auth_state_exists() is False


def test_rejected_tiktok_state_is_quarantined_and_no_longer_ready(monkeypatch, tmp_path):
    state = tmp_path / "state.json"
    state.write_text(
        json.dumps({"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "expires": -1}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "TIKTOK_PLAYWRIGHT_STATE", state)

    rejected = api.quarantine_tiktok_auth_state()

    assert rejected == tmp_path / "state.json.invalid"
    assert rejected.is_file()
    assert not state.exists()
    assert api.tiktok_auth_state_exists() is False


def test_account_identity_miss_does_not_invalidate_saved_session():
    mismatch = "Akun browser bukan pemilik @titikbalikislami."
    logged_out = "Sesi TikTok belum login."
    hydration = (
        "Sesi TikTok terdeteksi, tetapi identitas akun @titikbalikislami belum "
        "dapat diverifikasi karena halaman profil belum selesai dimuat."
    )

    assert api.tiktok_error_requires_login(mismatch) is True
    assert api.tiktok_error_invalidates_saved_session(mismatch) is False
    assert api.tiktok_error_invalidates_saved_session(logged_out) is True
    assert api.tiktok_error_is_transient_identity_hydration(hydration) is True
    assert api.tiktok_error_invalidates_saved_session(hydration) is False


def test_current_profile_handle_uses_authenticated_app_context():
    import tiktok_uploader

    class Page:
        def evaluate(self, script):
            assert "webapp.app-context" in script
            assert "webapp.user-detail" not in script
            return "titikbalikislami"

    assert tiktok_uploader.current_profile_handle(Page()) == "titikbalikislami"


def test_live_identity_loading_does_not_quarantine_state_via_failed_fallback(monkeypatch):
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")
    commands = []
    error = "Sesi TikTok terdeteksi, tetapi identitas akun @titikbalikislami belum dapat diverifikasi karena halaman profil belum selesai dimuat."

    def run(command, **_kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=1, stdout="USER_ERROR:" + error, stderr="")

    monkeypatch.setattr(api.subprocess, "run", run)
    monkeypatch.setattr(api, "quarantine_tiktok_auth_state", lambda: pytest.fail("Live session was quarantined"))
    status = api.check_tiktok_session()
    assert not status.ok
    assert "Login tidak perlu diulang" in status.message
    assert len(commands) == 1


@pytest.mark.parametrize("shared", [True, False])
def test_shared_cdp_never_overwrites_live_login_even_with_legacy_hydration_flag(monkeypatch, shared):
    import tiktok_uploader

    monkeypatch.setenv("SOCIAL_BROWSER_SHARED", "true" if shared else "false")
    monkeypatch.setenv("TIKTOK_CDP_HYDRATE_STORAGE_STATE", "true")
    context = SimpleNamespace()
    browser = SimpleNamespace(contexts=[context])
    playwright = SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=lambda *_args, **_kwargs: browser))
    hydrated = []
    monkeypatch.setattr(tiktok_uploader, "hydrate_cdp_context_from_state", lambda *_: hydrated.append(True))
    args = SimpleNamespace(no_headless=False, cdp_url="http://127.0.0.1:9333", state="state.json")
    assert tiktok_uploader.open_context(playwright, args) == (context, browser)
    assert bool(hydrated) is (not shared)


def test_tiktok_profile_without_saved_auth_is_not_upload_ready(monkeypatch):
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: False)
    monkeypatch.setattr(api, "tiktok_chromium_profile_ready", lambda: True)

    config = api.tiktok_config_payload()

    assert config.enabled is False
    assert config.auth_state_exists is False
    assert "Login TikTok" in config.auth_status_message


def test_live_tiktok_studio_browser_is_upload_ready_without_saved_state(monkeypatch):
    monkeypatch.setattr(api, "playwright_installed", lambda: True)
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: False)
    monkeypatch.setattr(api, "tiktok_cdp_ready", lambda: True)
    monkeypatch.setattr(api, "tiktok_chromium_profile_ready", lambda: True)
    monkeypatch.setenv("TIKTOK_UPLOAD_USE_CDP", "true")

    config = api.tiktok_config_payload()

    assert config.enabled is True
    assert config.auth_state_exists is False
    assert "Chrome TikTok Studio aktif" in config.auth_status_message


def test_tiktok_session_state_is_complete_and_atomically_replaced(tmp_path):
    class Context:
        def storage_state(self, **kwargs):
            assert kwargs == {}
            return {
                "cookies": [{"name": "sessionid", "domain": ".tiktok.com"}],
                "origins": [
                    {
                        "origin": "https://www.tiktok.com",
                        "localStorage": [{"name": "user", "value": "active"}],
                    }
                ],
            }

    state = tmp_path / "session.json"
    save_session_state(Context(), state)

    payload = json.loads(state.read_text(encoding="utf-8"))
    assert payload["origins"][0]["localStorage"] == [{"name": "user", "value": "active"}]
    assert list(tmp_path.glob("*.tmp")) == []


def test_shared_browser_session_export_keeps_only_tiktok(monkeypatch, tmp_path):
    monkeypatch.setenv("SOCIAL_BROWSER_SHARED", "true")

    class Context:
        def storage_state(self):
            return {
                "cookies": [
                    {"name": "sessionid", "domain": ".tiktok.com"},
                    {"name": "SID", "domain": ".google.com"},
                    {"name": "LOGIN_INFO", "domain": ".youtube.com"},
                ],
                "origins": [
                    {"origin": "https://www.tiktok.com", "localStorage": []},
                    {"origin": "https://studio.youtube.com", "localStorage": []},
                ],
            }

    state = tmp_path / "session.json"
    save_session_state(Context(), state)

    payload = json.loads(state.read_text(encoding="utf-8"))
    assert [cookie["domain"] for cookie in payload["cookies"]] == [".tiktok.com"]
    assert [origin["origin"] for origin in payload["origins"]] == ["https://www.tiktok.com"]


def test_shared_browser_hydrates_tiktok_state_without_google_cookies(tmp_path):
    state = tmp_path / "session.json"
    state.write_text(
        json.dumps(
            {
                "cookies": [
                    {"name": "sessionid", "domain": ".tiktok.com", "value": "tt"},
                    {"name": "SID", "domain": ".google.com", "value": "google"},
                ],
                "origins": [
                    {
                        "origin": "https://www.tiktok.com",
                        "localStorage": [{"name": "user", "value": "active"}],
                    },
                    {"origin": "https://studio.youtube.com", "localStorage": []},
                ],
            }
        ),
        encoding="utf-8",
    )

    class Context:
        def __init__(self):
            self.cookies = []
            self.scripts = []

        def add_cookies(self, cookies):
            self.cookies.extend(cookies)

        def add_init_script(self, *, script):
            self.scripts.append(script)

    context = Context()
    assert tiktok_uploader.hydrate_cdp_context_from_state(context, state) is True
    assert [cookie["domain"] for cookie in context.cookies] == [".tiktok.com"]
    assert "www.tiktok.com" in context.scripts[0]
    assert "studio.youtube.com" not in context.scripts[0]


def test_shared_browser_selects_tiktok_tab_without_reusing_youtube():
    youtube = SimpleNamespace(url="https://studio.youtube.com/channel/demo")
    tiktok = SimpleNamespace(url="https://www.tiktok.com/tiktokstudio/upload")

    class Context:
        pages = [youtube, tiktok]

        def new_page(self):
            raise AssertionError("existing TikTok tab must be reused")

    assert tiktok_uploader.select_tiktok_page(Context()) is tiktok


def test_successful_cdp_login_minimizes_dedicated_browser_by_default(monkeypatch, tmp_path):
    class Page:
        def set_default_timeout(self, _timeout):
            pass

    class Session:
        def __init__(self):
            self.calls = []

        def send(self, method, params=None):
            self.calls.append((method, params))
            if method == "Browser.getWindowForTarget":
                return {"windowId": 17}
            return {}

        def detach(self):
            pass

    session = Session()

    class Context:
        pages = [Page()]

        def new_cdp_session(self, _page):
            return session

    class Browser:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class PlaywrightManager:
        def __enter__(self):
            return object()

        def __exit__(self, *_args):
            pass

    browser = Browser()
    context = Context()
    monkeypatch.delenv("TIKTOK_CLOSE_CDP_AFTER_LOGIN", raising=False)
    monkeypatch.delenv("TIKTOK_MINIMIZE_CDP_BROWSER", raising=False)
    monkeypatch.setattr(
        tiktok_uploader,
        "import_playwright",
        lambda: (lambda: PlaywrightManager(), RuntimeError),
    )
    monkeypatch.setattr(
        tiktok_uploader,
        "open_context",
        lambda _playwright, _args: (context, browser),
    )
    monkeypatch.setattr(tiktok_uploader, "login_and_capture", lambda *_args: None)
    args = SimpleNamespace(
        command="login",
        state=tmp_path / "state.json",
        target_handle="titikbalikislami",
        target_email="fendycn88@gmail.com",
        timeout=30,
        cdp_url="http://127.0.0.1:9444",
    )

    assert tiktok_uploader.run(args) == 0
    assert browser.closed is False
    assert ("Browser.getWindowForTarget", None) in session.calls
    assert (
        "Browser.setWindowBounds",
        {"windowId": 17, "bounds": {"windowState": "minimized"}},
    ) in session.calls


def test_tiktok_login_does_not_leave_login_page_for_stale_auth_cookie(monkeypatch, tmp_path):
    class Page:
        url = "https://www.tiktok.com/login"

        def wait_for_timeout(self, _milliseconds):
            pass

    timeline = iter([0.0, 1.0, 1.0, 6.0, 6.0, 6.0, 31.0])
    validation_calls = []
    monkeypatch.setattr("tiktok_uploader.time.monotonic", lambda: next(timeline))
    monkeypatch.setattr("tiktok_uploader.has_authenticated_tiktok_cookie", lambda _context: True)
    monkeypatch.setattr(
        "tiktok_uploader.validate_target_account",
        lambda *_args: validation_calls.append(True),
    )

    with pytest.raises(UploadError, match="Login belum terverifikasi"):
        login_and_capture(
            Page(),
            object(),
            tmp_path / "state.json",
            "titikbalikislami",
            "owner@example.com",
            30,
        )

    assert validation_calls == []
    assert not (tmp_path / "state.json").exists()


def test_tiktok_account_validation_waits_for_slow_profile_hydration(monkeypatch):
    class Page:
        url = "https://www.tiktok.com/@titikbalikislami"

        def __init__(self):
            self.waits = []

        def wait_for_timeout(self, milliseconds):
            self.waits.append(milliseconds)

    page = Page()
    handles = iter(["", "", "titikbalikislami"])
    monkeypatch.setattr("tiktok_uploader.has_authenticated_tiktok_cookie", lambda _context: True)
    monkeypatch.setattr("tiktok_uploader.goto", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        "tiktok_uploader.first_visible",
        lambda _page, selectors, **_kwargs: None,
    )
    monkeypatch.setattr("tiktok_uploader.current_profile_handle", lambda _page: next(handles))
    monkeypatch.setattr("tiktok_uploader.profile_owner_controls_visible", lambda _page: False)
    page.context = object()

    validate_target_account(page, "titikbalikislami", "owner@example.com")

    assert page.waits == [1800, 750, 750]


def test_tiktok_login_selects_google_oauth_without_entering_credentials():
    selected = []

    class GoogleOption:
        first = None

        def __init__(self):
            self.first = self

        def wait_for(self, **_kwargs):
            pass

        def click(self, **kwargs):
            selected.append(kwargs)

    google_option = GoogleOption()

    class Page:
        url = "https://www.tiktok.com/login"

        def locator(self, selector):
            assert "Google" in selector
            return google_option

    assert select_google_login(Page()) is True
    assert selected == [{"timeout": 10_000}]


def test_tiktok_login_selects_first_party_qr_without_opening_oauth_popup():
    selected = []

    class QrOption:
        first = None

        def __init__(self):
            self.first = self

        def wait_for(self, **_kwargs):
            pass

        def click(self, **kwargs):
            selected.append(kwargs)

    qr_option = QrOption()

    class Page:
        url = "https://www.tiktok.com/login"

        def locator(self, selector):
            assert "QR" in selector
            return qr_option

    assert select_qr_login(Page()) is True
    assert selected == [{"timeout": 10_000}]


def test_tiktok_browser_launch_retries_closed_browser(monkeypatch):
    attempts = 0
    monkeypatch.setenv("TIKTOK_BROWSER_LAUNCH_ATTEMPTS", "3")
    monkeypatch.setattr("tiktok_uploader.time.sleep", lambda _seconds: None)

    def launch():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("BrowserType.launch: Target page, context or browser has been closed")
        return "browser"

    assert _launch_with_retry(launch, "test") == "browser"
    assert attempts == 3


def test_tiktok_cdp_upload_uses_playwright_remote_file_transfer(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-payload")
    selected = []
    background_ticks = []

    class FileInput:
        def wait_for(self, **_kwargs):
            pass

        def set_input_files(self, value, **kwargs):
            from pathlib import Path
            selected.append((value, kwargs, Path(value).read_bytes()))

    class Locator:
        first = FileInput()

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def wait_for_timeout(self, _milliseconds):
            pass

        def locator(self, selector):
            assert selector == 'input[type="file"]'
            return Locator()

    monkeypatch.setattr("tiktok_uploader.goto", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("tiktok_uploader.dismiss_upload_overlays", lambda *_args: None)
    monkeypatch.setattr("tiktok_uploader.set_caption", lambda *_args: None)
    monkeypatch.setattr("tiktok_uploader.set_only_you", lambda *_args: None)
    monkeypatch.setattr("tiktok_uploader.upload_editor_has_requested_file", lambda *_args: True)

    upload_video(
        Page(),
        video,
        "caption",
        True,
        "titikbalikislami",
        remote_browser=True,
        background_tick=lambda: background_ticks.append(True) or True,
    )

    from pathlib import Path
    payload, kwargs, sent_bytes = selected[0]
    assert Path(payload).name == 'clipforge-' + hashlib.sha256(b'video-payload').hexdigest() + '.mp4'
    assert sent_bytes == video.read_bytes() == b'video-payload'
    assert not Path(payload).exists()  # Only the staging copy is cleaned up.
    assert kwargs["timeout"] == 300_000
    assert len(background_ticks) >= 3


def test_tiktok_resumes_interrupted_draft_without_discarding_transferred_file(monkeypatch, tmp_path):
    clicks = []

    class Button:
        def click(self, **kwargs):
            clicks.append(kwargs)

    class Page:
        def wait_for_timeout(self, _milliseconds):
            pass

        def locator(self, selector):
            assert selector == "body"
            return type("Body", (), {"inner_text": lambda self, **_kwargs: "clip-viral.mp4\nCaption"})()

    monkeypatch.setattr(
        "tiktok_uploader.first_visible",
        lambda _page, selectors, **_kwargs: Button() if "Continue editing" in selectors[0] else None,
    )

    recovered = tiktok_uploader.recover_interrupted_upload_draft(
        Page(), tmp_path / "clip-viral.mp4"
    )

    assert recovered is True
    assert clicks == [{"timeout": 5_000}]


def test_tiktok_continues_when_cdp_errors_after_file_reaches_editor(monkeypatch, tmp_path):
    video = tmp_path / "clip-ready.mp4"
    video.write_bytes(b"video")

    class FileInput:
        def wait_for(self, **_kwargs):
            pass

        def set_input_files(self, *_args, **_kwargs):
            raise RuntimeError("InvalidCharacterError from Playwright transfer")

    class Locator:
        first = FileInput()

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def wait_for_timeout(self, _milliseconds):
            pass

        def locator(self, selector):
            assert selector == 'input[type="file"]'
            return Locator()

    monkeypatch.setattr("tiktok_uploader.goto", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("tiktok_uploader.recover_interrupted_upload_draft", lambda *_args: False)
    monkeypatch.setattr("tiktok_uploader.upload_editor_has_requested_file", lambda *_args: True)
    monkeypatch.setattr("tiktok_uploader.dismiss_upload_overlays", lambda *_args: None)
    monkeypatch.setattr("tiktok_uploader.set_caption", lambda *_args: None)
    monkeypatch.setattr("tiktok_uploader.set_only_you", lambda *_args: None)

    upload_video(
        Page(),
        video,
        "caption",
        True,
        "titikbalikislami",
        remote_browser=True,
    )


def test_tiktok_transfer_status_is_not_post_confirmation():
    caption = "Apa yang membuat kita merasa tidak ada di sini?\n\n#KajianIslam"

    assert content_caption_matches("Uploaded (23.45MB)", caption) == 0
    assert content_caption_matches(
        "Posts (Created on)\nApa yang membuat kita merasa tidak ada di sini? #KajianIslam",
        caption,
    ) == 1


def test_tiktok_post_id_baseline_is_unavailable_until_existing_rows_hydrate(monkeypatch):
    clock=iter([0,21])
    monkeypatch.setattr(tiktok_uploader.time, 'monotonic', lambda: next(clock))
    class EmptyLinks:
        def all(self):
            return []

    class Body:
        def inner_text(self, **_kwargs):
            return "Posts 90\nPosts (Created on)"

    class Page:
        def goto(self, *_args, **_kwargs):
            pass

        def locator(self, selector):
            if selector == "body":
                return Body()
            assert selector == 'a[href*="/video/"]'
            return EmptyLinks()

    matches, post_ids = tiktok_content_snapshot(Page(), "Caption baru")

    assert matches == 0
    assert post_ids is None


def test_tiktok_post_confirmation_polls_settled_content_page_without_renavigating():
    caption = "Apakah dia benar-benar seperti yang mereka bayangkan?\n\n#KajianIslam"
    bodies = iter(
        [
            "Posts (Created on)",
            "Posts (Created on)\nApakah dia benar-benar seperti yang mereka bayangkan? #KajianIslam",
        ]
    )

    class Body:
        def inner_text(self, **_kwargs):
            return next(bodies)

    class Page:
        def __init__(self):
            self.goto_calls = 0

        def goto(self, *_args, **_kwargs):
            self.goto_calls += 1

        def locator(self, selector):
            assert selector == "body"
            return Body()

        def wait_for_timeout(self, _milliseconds):
            pass

        def reload(self, **_kwargs):
            raise AssertionError("the async table should settle before a reload")

    page = Page()

    assert wait_for_new_tiktok_post(page, caption, 0, timeout_ms=5_000) is True
    assert page.goto_calls == 1


def test_tiktok_post_confirmation_accepts_new_video_id_when_caption_is_changed():
    class Link:
        def __init__(self, href):
            self.href = href

        def get_attribute(self, _name, **_kwargs):
            return self.href

    class Locator:
        def __init__(self, items):
            self.items = items

        def all(self):
            return self.items

    class Body:
        def inner_text(self, **_kwargs):
            return "Posts (Created on)\nCaption yang diubah TikTok"

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/content"

        def locator(self, selector):
            if selector == "body":
                return Body()
            assert selector == 'a[href*="/video/"]'
            return Locator([Link("/@target/video/222")])

        def wait_for_timeout(self, _milliseconds):
            pass

        def reload(self, **_kwargs):
            raise AssertionError("a newly hydrated ID should confirm immediately")

    assert wait_for_new_tiktok_post(
        Page(),
        "Caption asli",
        0,
        timeout_ms=5_000,
        previous_post_ids={"111"},
    ) is True


def test_tiktok_post_submission_reports_visible_rejection(monkeypatch):
    class Body:
        def inner_text(self, **_kwargs):
            return "Couldn't post video. Please try again later."

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def locator(self, selector):
            assert selector == "body"
            return Body()

    monkeypatch.setattr("tiktok_uploader.save_debug", lambda *_args: None)

    with pytest.raises(UploadError, match="TikTok menolak posting"):
        wait_for_post_submission(Page(), timeout_ms=15_000)


def test_tiktok_post_submission_accepts_authoritative_api_response():
    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def wait_for_timeout(self, _milliseconds):
            pass

    wait_for_post_submission(
        Page(),
        timeout_ms=15_000,
        submission_state={"seen": True, "accepted": True, "error": ""},
    )


def test_tiktok_post_submission_fails_fast_when_no_request_was_sent(monkeypatch):
    timeline = iter([0.0, 20.0])

    class Body:
        def inner_text(self, **_kwargs):
            return "Upload video"

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def locator(self, selector):
            assert selector == "body"
            return Body()

        def wait_for_timeout(self, _milliseconds):
            pass

    monkeypatch.setattr("tiktok_uploader.time.monotonic", lambda: next(timeline))
    monkeypatch.setattr("tiktok_uploader.confirm_post_submission_modal", lambda _page: ("none", ""))
    monkeypatch.setattr("tiktok_uploader.save_debug", lambda *_args: None)

    with pytest.raises(UploadError, match="tidak mengirim permintaan posting"):
        wait_for_post_submission(
            Page(),
            timeout_ms=15_000,
            submission_state={"seen": False, "accepted": False, "error": ""},
        )


def test_tiktok_restricted_content_warning_closes_then_retries_post_once(monkeypatch):
    timeline = iter([0.0, 1.0, 2.0])
    state = {"seen": False, "accepted": False, "error": ""}

    class Body:
        def inner_text(self, **_kwargs):
            return "Upload video"

    class PostButton:
        def __init__(self):
            self.clicks = 0

        def click(self, **_kwargs):
            self.clicks += 1
            state["seen"] = True
            state["accepted"] = True

    class Page:
        url = "https://www.tiktok.com/tiktokstudio/upload"

        def locator(self, selector):
            assert selector == "body"
            return Body()

        def wait_for_timeout(self, _milliseconds):
            pass

    modal_actions = iter(
        [
            ("retry_post", "Content may be restricted. You can still post."),
            ("none", ""),
        ]
    )
    post_button = PostButton()
    monkeypatch.setattr("tiktok_uploader.time.monotonic", lambda: next(timeline))
    monkeypatch.setattr("tiktok_uploader.confirm_post_submission_modal", lambda _page: next(modal_actions))

    wait_for_post_submission(
        Page(),
        timeout_ms=15_000,
        submission_state=state,
        post_button=post_button,
    )

    assert post_button.clicks == 1


def test_tiktok_modal_selectors_cover_continue_to_post_dialog():
    assert any("Continue to post?" in selector for selector in tiktok_uploader.BLOCKING_MODAL_SELECTORS)
    assert any(selector == '[role="dialog"]' for selector in tiktok_uploader.BLOCKING_MODAL_SELECTORS)


def test_tiktok_caption_replaces_filename_instead_of_appending(monkeypatch):
    expected = "Apa yang membuat kita merasa tidak ada di sini?\n\n#KajianIslam"

    class Editor:
        def __init__(self):
            self.value = "clip_01_abiku-udah-lama-kita-nggak-syihab-sihab-ya"
            self.selected = False

        def click(self, **_kwargs):
            pass

        def press(self, key, **_kwargs):
            if key == "Control+A":
                self.selected = True
            elif key == "Backspace" and self.selected:
                self.value = ""
                self.selected = False

        def fill(self, value, **_kwargs):
            # Model the rich editor behavior that exposed the regression: fill
            # inserts at the caret unless the existing DraftJS value was first
            # removed explicitly.
            self.value += value

        def input_value(self, **_kwargs):
            raise RuntimeError("contenteditable is not an input")

        def inner_text(self, **_kwargs):
            return self.value

    class Keyboard:
        def press(self, _key):
            pass

        def type(self, _value, **_kwargs):
            raise AssertionError("fill should work after the explicit clear")

    class Page:
        keyboard = Keyboard()

        def wait_for_timeout(self, _milliseconds):
            pass

    editor = Editor()
    monkeypatch.setattr("tiktok_uploader.first_visible", lambda *_args, **_kwargs: editor)

    set_caption(Page(), expected)

    assert editor.value == expected
    assert "clip_01" not in editor.value


def test_tiktok_caption_recovers_when_a_late_modal_intercepts_the_first_click(monkeypatch):
    expected = "Caption aman setelah dialog ditutup"
    dismiss_calls = []

    class Editor:
        def __init__(self):
            self.value = "filename.mp4"
            self.clicks = 0
            self.selected = False

        def click(self, **_kwargs):
            self.clicks += 1
            if self.clicks == 1:
                raise RuntimeError("TUXModal-overlay intercepts pointer events")

        def press(self, key, **_kwargs):
            if key == "Control+A":
                self.selected = True
            elif key == "Backspace" and self.selected:
                self.value = ""

        def fill(self, value, **_kwargs):
            self.value = value

        def input_value(self, **_kwargs):
            return self.value

    editor = Editor()

    class Page:
        def wait_for_timeout(self, _milliseconds):
            pass

    monkeypatch.setattr("tiktok_uploader.first_visible", lambda *_args, **_kwargs: editor)
    monkeypatch.setattr(
        "tiktok_uploader.dismiss_blocking_modal",
        lambda _page: (dismiss_calls.append(True) or True, "Long-video information"),
    )

    set_caption(Page(), expected)

    assert editor.value == expected
    assert editor.clicks == 1
    assert dismiss_calls == [True]


def test_tiktok_caption_prefers_current_draftjs_editor_without_legacy_waits(monkeypatch):
    captured_selectors = []

    class Editor:
        value = ""

        def click(self, **_kwargs):
            pass

        def press(self, _key, **_kwargs):
            pass

        def fill(self, value, **_kwargs):
            self.value = value

        def input_value(self, **_kwargs):
            return self.value

    class Page:
        def wait_for_timeout(self, _milliseconds):
            pass

    editor = Editor()

    def capture_first_visible(_page, selectors, **_kwargs):
        captured_selectors.extend(selectors)
        return editor

    monkeypatch.setattr("tiktok_uploader.first_visible", capture_first_visible)

    set_caption(Page(), "Caption cepat")

    assert captured_selectors[0] == '.public-DraftEditor-content[contenteditable="true"]'
    assert editor.value == "Caption cepat"


def test_tiktok_post_button_waits_until_async_upload_enables_it():
    states = iter([False, False, True])

    class Button:
        first = None

        def __init__(self):
            self.first = self
            self.enabled = False

        def wait_for(self, **_kwargs):
            pass

        def is_enabled(self, **_kwargs):
            self.enabled = next(states)
            return self.enabled

        def get_attribute(self, name, **_kwargs):
            if name == "disabled":
                return None
            return "false" if self.enabled else "true"

    button = Button()

    class Missing:
        first = None

        def __init__(self):
            self.first = self

        def wait_for(self, **_kwargs):
            raise RuntimeError("missing")

        def inner_text(self, **_kwargs):
            raise RuntimeError("missing")

    class Page:
        def locator(self, selector):
            if selector == '[data-e2e="post_video_button"]':
                return button
            return Missing()

        def wait_for_timeout(self, _milliseconds):
            pass

    ready = wait_for_post_button(Page(), 5_000)

    assert ready is button
    assert button.enabled is True


def test_tiktok_timeout_env_uses_safe_defaults_and_minimum(monkeypatch):
    monkeypatch.setenv("TIKTOK_TEST_TIMEOUT_MS", "not-a-number")
    assert env_int("TIKTOK_TEST_TIMEOUT_MS", 300_000, minimum=30_000) == 300_000

    monkeypatch.setenv("TIKTOK_TEST_TIMEOUT_MS", "100")
    assert env_int("TIKTOK_TEST_TIMEOUT_MS", 300_000, minimum=30_000) == 30_000


def test_tiktok_large_cdp_files_use_a_smaller_staging_target(monkeypatch):
    monkeypatch.delenv("TIKTOK_CDP_DIRECT_UPLOAD_MAX_MB", raising=False)
    monkeypatch.delenv("TIKTOK_CDP_STAGING_TARGET_MB", raising=False)

    direct_max, target = tiktok_uploader.remote_file_staging_sizes()

    assert direct_max == 20 * 1024 * 1024
    assert target == 16 * 1024 * 1024
    assert target < direct_max < tiktok_uploader.REMOTE_FILE_TRANSFER_LIMIT_BYTES


def test_tiktok_legacy_set_input_timeout_is_safe_to_retry_without_cdp():
    message = (
        "Chrome TikTok tidak dapat menerima file video. Koneksi CDP tetap aman; "
        "tidak ada posting yang dibuat. Detail: Locator.set_input_files: "
        "Timeout 300000ms exceeded."
    )

    assert api.tiktok_error_is_cdp_file_transfer_failure(message) is True


def test_tiktok_click_timeout_behind_modal_has_a_useful_error():
    logs = [
        "USER_ERROR:Uploader TikTok gagal: Locator.click: Timeout 5000ms exceeded.",
        '<div class="TUXModal-overlay"> intercepts pointer events',
    ]

    message = api.tiktok_error_from_logs(logs)

    assert message is not None
    assert "Dialog TikTok menutupi form upload" in message
    assert "Video belum diposting" in message


def test_explicit_tiktok_login_refreshes_even_while_saved_session_exists(monkeypatch):
    monkeypatch.setattr(api, "tiktok_login_process", None)
    monkeypatch.setattr(api, "tiktok_login_status", api.YouTubeLoginStatus(active=False))
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: True)

    class Thread:
        def __init__(self, *, target, daemon):
            self.target = target
            self.daemon = daemon

        def start(self):
            pass

    monkeypatch.setattr(api.threading, "Thread", Thread)

    status = api.start_tiktok_login_if_needed()

    assert status.active is True
    assert status.error is None
    assert "Membuka TikTok" in status.logs[-1]


def test_tiktok_login_restarts_stuck_cdp_and_retries(monkeypatch):
    monkeypatch.setattr(api, "tiktok_login_process", None)
    monkeypatch.setattr(api, "tiktok_login_status", api.YouTubeLoginStatus(active=True))
    monkeypatch.setattr(api, "open_tiktok_login_browser", lambda _logs: None)
    monkeypatch.setattr(api, "build_tiktok_cdp_capture_command", lambda: ["capture"])
    monkeypatch.setattr(api, "youtube_graphical_process_env", lambda: {})
    session_ready = iter([False, True])
    monkeypatch.setattr(api, "tiktok_auth_state_exists", lambda: next(session_ready))
    restart_calls = []
    monkeypatch.setattr(api, "restart_tiktok_login_browser", lambda _logs: restart_calls.append(True))
    process_results = [
        (["USER_ERROR:Uploader TikTok gagal: BrowserType.connect_over_cdp: Timeout 15000ms exceeded.\n"], 1),
        (["TARGET_ACCOUNT_CONFIRMED:@titikbalikislami\n", "SESSION_SAVED:/tmp/state.json\n"], 0),
    ]
    process_calls = []

    class Process:
        def __init__(self, command, **_kwargs):
            process_calls.append(command)
            lines, self.returncode = process_results[len(process_calls) - 1]
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(api.subprocess, "Popen", Process)

    api.run_tiktok_login_process()

    assert restart_calls == [True]
    assert process_calls == [["capture"], ["capture"]]
    assert api.tiktok_login_status.active is False
    assert api.tiktok_login_status.error is None
    assert any("me-restart Chrome" in line for line in api.tiktok_login_status.logs)


def test_youtube_cleanup_is_blocked_until_same_clip_is_confirmed_on_tiktok(monkeypatch, tmp_path):
    output_root = tmp_path / "outputs"
    video = output_root / "demo" / "clip_01.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"keep-me")
    clip = ClipFile(
        name=video.name,
        url="/outputs/demo/clip_01.mp4",
        size_bytes=video.stat().st_size,
        is_correct=True,
    )
    job = make_job(clip)
    youtube_upload = api.YouTubeUploadJob(
        id="youtube-done",
        source_job_id=job.id,
        clip_url=clip.url,
        clip_name=clip.name,
        status="completed",
        created_at="2026-09-06T00:00:00+00:00",
        updated_at="2026-09-06T00:01:00+00:00",
        title="done",
        video_url="https://youtube.com/watch?v=abc12345678",
        upload_confirmed=True,
    )
    monkeypatch.setattr(api, "OUTPUTS_DIR", output_root)
    monkeypatch.setattr(api, "jobs", {job.id: job})
    monkeypatch.setattr(api, "youtube_uploads", {youtube_upload.id: youtube_upload})
    monkeypatch.setattr(api, "tiktok_uploads", {})

    with pytest.raises(RuntimeError, match="dipertahankan.*TikTok"):
        delete_completed_youtube_upload_clip(youtube_upload.id, steps=("video",))

    assert video.is_file()


@pytest.mark.parametrize(
    ("value", "expected"),
    [("@TitikBalikIslami", "titikbalikislami"), (" titik.balik_1 ", "titik.balik_1")],
)
def test_clean_handle(value, expected):
    assert clean_handle(value) == expected
