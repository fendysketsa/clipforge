import sys

import pytest

import youtube_uploader
from youtube_uploader import (
    FENDY_CLIPPER_UPLOAD_PAGE_NAME,
    ThumbnailDailyLimitUploadError,
    VideoDailyLimitUploadError,
    UploadError,
    click_final_upload_action,
    clear_existing_studio_tags,
    close_duplicate_target_studio_tabs,
    close_idle_fendy_clipper_upload_tabs,
    close_upload_tab,
    copyright_claim_is_explicitly_non_blocking,
    copyright_issue_detected,
    copyright_issue_blocks_upload,
    fill_optional_tags,
    discard_studio_video,
    mark_fendy_clipper_upload_tab,
    next_upload_step_timeout_ms,
    normalize_youtube_video_url,
    open_advanced_upload_settings,
    private_review_check_options,
    reload_after_publish,
    resume_saved_draft_and_finalize,
    safe_upload_visibility,
    set_altered_content_disclosure,
    set_upload_text_field,
    set_thumbnail,
    should_upload_custom_thumbnail,
    custom_thumbnail_daily_limit_detected,
    require_video_daily_upload_slot,
    video_daily_upload_limit_detected,
    fill_tags,
    normalized_studio_tags,
    wait_for_assigned_video_url,
    validate_thumbnail_file,
    verify_saved_video_in_studio,
    wait_for_copyright_checks,
    wait_for_final_upload_confirmation,
    wait_for_review_checks_safe_before_publish,
)


class TagsField:
    def __init__(self, page):
        self.page = page
        self.value = ""
        self.selected_chip = False

    def fill(self, value, **_kwargs):
        self.value = value

    def press(self, key):
        if key == "Enter":
            self.page.saved_tags.append(self.value)
            self.value = ""
            self.selected_chip = False
        elif key == "Backspace" and not self.value and self.page.existing_tags:
            if self.selected_chip:
                self.page.existing_tags.pop()
                self.selected_chip = False
            else:
                self.selected_chip = True

    def click(self, **_kwargs):
        self.selected_chip = False
        return None


class TagsPage:
    def __init__(self):
        self.saved_tags = []
        self.existing_tags = []
        self.field = TagsField(self)


class DiscardPage:
    def __init__(self):
        self.url = ""
        self.goto_calls = []

    def goto(self, url, **kwargs):
        self.url = url
        self.goto_calls.append((url, kwargs))

    def wait_for_load_state(self, *_args, **_kwargs):
        return None


def test_claimed_studio_video_is_deleted_by_exact_video_id(monkeypatch):
    page = DiscardPage()
    clicks = []
    monkeypatch.setattr(youtube_uploader, "ensure_logged_in", lambda _page: None)
    monkeypatch.setattr(
        youtube_uploader,
        "deep_click",
        lambda *_args, **kwargs: clicks.append(kwargs) or True,
    )
    monkeypatch.setattr(
        youtube_uploader,
        "normalized_page_text",
        lambda _page: "Video deleted",
    )
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    assert discard_studio_video(
        page,
        "https://www.youtube.com/watch?v=abcDEF12345",
    ) is True
    assert page.goto_calls[0][0] == (
        "https://studio.youtube.com/video/abcDEF12345/edit"
    )
    assert len(clicks) == 4


def test_studio_tags_are_normalized_deduplicated_and_bounded():
    raw = "#Shorts, BPJN, shorts,  Asuransi   Pekerja, , Proyek"

    assert normalized_studio_tags(raw) == [
        "Shorts",
        "BPJN",
        "Asuransi Pekerja",
        "Proyek",
    ]
    assert len(normalized_studio_tags(",".join(f"tag-{index}" for index in range(30)))) == 15


def test_large_video_input_uses_extended_timeout(tmp_path, monkeypatch):
    video_path = tmp_path / "long.mp4"
    video_path.write_bytes(b"0" * (2 * 1024 * 1024))
    calls = []

    class FileInput:
        def set_input_files(self, path, **kwargs):
            calls.append((path, kwargs))

    monkeypatch.setenv("YOUTUBE_SET_INPUT_FILES_TIMEOUT_MS", "120000")
    monkeypatch.setenv("YOUTUBE_LARGE_FILE_INPUT_THRESHOLD_MB", "1")
    monkeypatch.setenv("YOUTUBE_LARGE_FILE_SET_INPUT_FILES_TIMEOUT_MS", "900000")
    monkeypatch.setenv("YOUTUBE_FILE_INPUT_HEARTBEAT_SECONDS", "60")
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    assert youtube_uploader.set_video_input_files(None, FileInput(), video_path) is True
    assert calls == [(str(video_path), {"timeout": 900000})]


def test_small_video_input_keeps_normal_timeout(tmp_path, monkeypatch):
    video_path = tmp_path / "short.mp4"
    video_path.write_bytes(b"short")
    timeouts = []

    class FileInput:
        def set_input_files(self, _path, **kwargs):
            timeouts.append(kwargs["timeout"])

    monkeypatch.setenv("YOUTUBE_SET_INPUT_FILES_TIMEOUT_MS", "120000")
    monkeypatch.setenv("YOUTUBE_LARGE_FILE_INPUT_THRESHOLD_MB", "24")
    monkeypatch.setenv("YOUTUBE_LARGE_FILE_SET_INPUT_FILES_TIMEOUT_MS", "900000")
    monkeypatch.setenv("YOUTUBE_FILE_INPUT_HEARTBEAT_SECONDS", "60")
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    assert youtube_uploader.set_video_input_files(None, FileInput(), video_path) is True
    assert timeouts == [120000]


def test_existing_channel_default_tags_are_removed_before_upload(monkeypatch):
    page = TagsPage()
    page.existing_tags = ["cerita horor", "urban legend", "hantu Indonesia"]
    monkeypatch.setattr(youtube_uploader, "find_studio_tags_input", lambda _page: page.field)
    monkeypatch.setattr(
        youtube_uploader,
        "studio_tags_state",
        lambda _page: {
            "found": True,
            "chips": list(page.existing_tags),
            "text": " ".join(page.existing_tags),
        },
    )

    clear_existing_studio_tags(page, page.field)

    assert page.existing_tags == []


def test_assigned_video_id_is_captured_before_later_upload_steps(monkeypatch):
    attempts = iter(["", "", "https://www.youtube.com/watch?v=abcDEF12345"])
    monkeypatch.setattr(
        youtube_uploader,
        "extract_video_url",
        lambda *_args, **_kwargs: next(attempts),
    )
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)

    assert wait_for_assigned_video_url(object(), "Upload title", timeout_ms=1000) == (
        "https://www.youtube.com/watch?v=abcDEF12345"
    )


def test_fill_tags_replaces_defaults_and_verifies_contextual_tags(monkeypatch):
    page = TagsPage()
    logs = []
    monkeypatch.setattr(youtube_uploader, "open_advanced_upload_settings", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "find_studio_tags_input", lambda _page: page.field)
    monkeypatch.setattr(youtube_uploader, "clear_existing_studio_tags", lambda *_args: None)
    monkeypatch.setattr(
        youtube_uploader,
        "studio_tags_state",
        lambda _page: {"found": True, "chips": list(page.saved_tags), "text": ""},
    )
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    fill_tags(page, "#Shorts, BPJN, Asuransi Pekerja, Proyek")

    assert page.saved_tags == ["Shorts", "BPJN", "Asuransi Pekerja", "Proyek"]
    assert logs == ["Tags YouTube terverifikasi: Shorts, BPJN, Asuransi Pekerja, Proyek"]


def test_fill_tags_stops_upload_when_studio_does_not_persist_a_tag(monkeypatch):
    page = TagsPage()
    monkeypatch.setattr(youtube_uploader, "open_advanced_upload_settings", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "find_studio_tags_input", lambda _page: page.field)
    monkeypatch.setattr(youtube_uploader, "clear_existing_studio_tags", lambda *_args: None)
    monkeypatch.setattr(
        youtube_uploader,
        "studio_tags_state",
        lambda _page: {"found": True, "chips": ["Shorts"], "text": ""},
    )
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="belum tersimpan lengkap"):
        fill_tags(page, "Shorts, BPJN")


def test_optional_tags_do_not_strand_upload_as_draft(monkeypatch):
    logs = []
    monkeypatch.setattr(
        youtube_uploader,
        "fill_tags",
        lambda *_args: (_ for _ in ()).throw(UploadError("tag UI timeout")),
    )
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    assert fill_optional_tags(object(), "Islam, Shorts") is False
    assert logs and logs[0].startswith("TAGS_WARNING:")


@pytest.mark.parametrize("identity_matches", [True, False, "late"])
@pytest.mark.parametrize("initial_step", ["DETAILS", "VIDEO_ELEMENTS", "CHECKS", "REVIEW"])
def test_resume_saved_draft_finishes_exact_video_without_reupload(monkeypatch, identity_matches, initial_step):
    class DraftPage:
        def __init__(self):
            self.goto_calls = []

        def goto(self, url, **kwargs):
            self.goto_calls.append((url, kwargs))

    page = DraftPage()
    state = {"step": initial_step}
    video_url = "https://www.youtube.com/watch?v=abcDEF12345"
    events = []

    monkeypatch.setattr(youtube_uploader, "ensure_logged_in", lambda _page: None)
    monkeypatch.setattr(youtube_uploader, "active_upload_dialog_text", lambda *_args, **_kwargs: "draft")
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: state["step"])
    monkeypatch.setattr(youtube_uploader, "ensure_upload_metadata_fields", lambda _page, title, description:
        events.append(("metadata", title, description)))
    monkeypatch.setattr(youtube_uploader, "select_playlist", lambda _page, playlist, **kwargs:
        events.append(("playlist", playlist, kwargs["create_missing"])))
    def back(_page, patterns, **kwargs):
        if kwargs.get('optional'):
            return False
        assert r"^back$" in patterns
        state['step'] = {'REVIEW':'CHECKS', 'CHECKS':'VIDEO_ELEMENTS', 'VIDEO_ELEMENTS':'DETAILS'}[state['step']]
        events.append(('back',state['step']))
    monkeypatch.setattr(youtube_uploader, 'click_text', back)
    monkeypatch.setattr(youtube_uploader, 'wait_for_upload_workflow_step', lambda _page, expected, **kwargs: state['step'])
    monkeypatch.setattr(
        youtube_uploader,
        "fill_optional_tags",
        lambda _page, tags: events.append(("tags", tags)) or True,
    )

    def next_step(_page, **kwargs):
        state["step"] = kwargs["expected_step"]
        events.append(("next", state["step"]))

    monkeypatch.setattr(youtube_uploader, "click_next_upload_step", next_step)
    monkeypatch.setattr(youtube_uploader, "private_review_check_options", lambda _visibility: (False, False))
    monkeypatch.setattr(youtube_uploader, "wait_for_copyright_checks", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(youtube_uploader, "wait_for_visibility_step", lambda *_args, **_kwargs: None)
    identity_checks = []
    def identity_ready(*args):
        identity_checks.append(True)
        return identity_matches is True or (identity_matches == 'late' and len(identity_checks) > 1)
    monkeypatch.setattr(youtube_uploader, "saved_draft_identity_matches", identity_ready)
    monkeypatch.setattr(youtube_uploader, "set_visibility", lambda _page, value: events.append(("visibility", value)))
    monkeypatch.setattr(youtube_uploader, "wait_for_review_checks_safe_before_publish", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "click_final_upload_action", lambda *_args, **_kwargs: events.append(("final", "clicked")))
    monkeypatch.setattr(youtube_uploader, "wait_for_final_upload_confirmation", lambda *_args, **_kwargs: video_url)
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    if not identity_matches:
        with pytest.raises(UploadError, match="Dialog draft .* ID yang cocok"):
            resume_saved_draft_and_finalize(page, "Draft title", "public", video_url=video_url, description="Reviewed description", timeout_ms=1000)
        assert not any(event[0] in {"metadata", "tags", "next", "visibility", "final"} for event in events)
        return

    assert resume_saved_draft_and_finalize(
        page,
        "Draft title",
        "public",
        video_url=video_url,
        description="Reviewed description",
        tags="Islam, Shorts",
        playlist="Islam",
        content_type="shorts",
        timeout_ms=1000,
    ) == video_url
    assert page.goto_calls[0][0] == "https://studio.youtube.com/video/abcDEF12345/edit"
    backwards = {'DETAILS': [], 'VIDEO_ELEMENTS': [('back','DETAILS')],
        'CHECKS': [('back','VIDEO_ELEMENTS'),('back','DETAILS')],
        'REVIEW': [('back','CHECKS'),('back','VIDEO_ELEMENTS'),('back','DETAILS')]}[initial_step]
    assert events == backwards + [
        ("tags", "Islam, Shorts"),
        ("metadata", "Draft title", "Reviewed description"),
        ("playlist", "Islam", True),
        ("next", "VIDEO_ELEMENTS"),
        ("next", "CHECKS"),
        ("next", "REVIEW"),
        ("visibility", "public"),
        ("final", "clicked"),
    ]


def test_schedule_time_is_converted_to_wib_and_verified(monkeypatch):
    class SchedulePage:
        def __init__(self):
            self.payload = None

        def evaluate(self, _script, payload):
            if "Intl.DateTimeFormat" in _script:
                return "Asia/Jakarta"
            self.payload = payload
            return {
                "ok": True,
                "dateText": payload["dayFirstDate"],
                "timeText": payload["time"],
            }

    page = SchedulePage()
    selected = []
    logs = []
    monkeypatch.setenv("YOUTUBE_PUBLISH_TIMEZONE", "Asia/Jakarta")
    monkeypatch.setattr(
        youtube_uploader,
        "set_visibility",
        lambda _page, visibility: selected.append(visibility),
    )
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    youtube_uploader.set_scheduled_publish_time(
        page,
        "2099-01-02T00:00:00+00:00",
    )

    assert selected == ["scheduled"]
    assert page.payload["isoDate"] == "2099-01-02"
    assert page.payload["time"] == "07:00"
    assert page.payload["monthIndex"] == 0
    assert page.payload["day"] == 2
    assert page.payload["minutes"] == 7 * 60
    assert page.payload["seconds"] == 7 * 3600
    assert any("07:00" in line for line in logs)


def test_scheduled_visibility_expands_current_studio_schedule_panel(monkeypatch):
    class ScheduleMouse:
        def __init__(self, page):
            self.page = page

        def move(self, _x, _y):
            return None

        def down(self):
            self.page.schedule_panel_open = True

        def up(self):
            return None

    class ScheduleVisibilityPage:
        def __init__(self):
            self.schedule_panel_open = False
            self.payloads = []
            self.scripts = []
            self.mouse = ScheduleMouse(self)

        def evaluate(self, script, payload):
            self.scripts.append(script)
            self.payloads.append(payload)
            return {
                "already": self.schedule_panel_open,
                "x": 540,
                "y": 600,
                "exact": True,
            }

    page = ScheduleVisibilityPage()
    logs = []
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    youtube_uploader.set_visibility(page, "scheduled")

    assert page.schedule_panel_open is True
    assert all(payload["isScheduled"] is True for payload in page.payloads)
    assert all(payload["radioName"] == "SCHEDULE" for payload in page.payloads)
    assert "#second-container-expand-button" in page.scripts[0]
    assert logs[-1] == "Visibilitas diklik dan terverifikasi: scheduled."


def test_cli_accepts_publish_at_for_upload_and_recovery():
    parser = youtube_uploader.build_parser()
    publish_at = "2026-11-03T00:00:00+00:00"

    upload = parser.parse_args(
        [
            "upload",
            "clip.mp4",
            "--title",
            "Judul",
            "--visibility",
            "public",
            "--publish-at",
            publish_at,
        ]
    )
    recovery = parser.parse_args(
        [
            "verify-upload",
            "--title",
            "Judul",
            "--visibility",
            "public",
            "--publish-at",
            publish_at,
        ]
    )

    assert upload.publish_at == publish_at
    assert recovery.publish_at == publish_at


class TextPage:
    def __init__(self, body):
        self.body = body

    def locator(self, _selector):
        return self

    def count(self):
        return 1

    def inner_text(self, **_kwargs):
        return self.body


class SequenceTextPage(TextPage):
    def __init__(self, bodies):
        super().__init__(bodies[-1])
        self.bodies = list(bodies)

    def inner_text(self, **_kwargs):
        if len(self.bodies) > 1:
            return self.bodies.pop(0)
        return self.bodies[0]


class StaleUploadDialogsPage(TextPage):
    """Studio page with a hidden stale dialog plus one visible active dialog."""

    def evaluate(self, _script):
        return self.body

    def locator(self, selector):
        if selector == "ytcp-uploads-dialog":
            raise AssertionError("an unindexed multi-dialog locator must not be read")
        return super().locator(selector)


class PendingPublishPage:
    def locator(self, selector):
        if selector == "body":
            return TextPage("Video yang dipublikasikan")
        return TextPage("Visibilitas Publik Publikasikan")


class ClosedUploadStatusPage:
    def __init__(self, bodies):
        self.body = SequenceTextPage(bodies)

    def locator(self, selector):
        if selector == "ytcp-uploads-dialog":
            return type("ClosedDialogLocator", (), {"count": lambda _self: 0})()
        if selector == "body":
            return self.body
        return TextPage("")


class StudioVerificationPage:
    def __init__(self):
        self.goto_calls = []
        self.closed = False
        self.url = ""

    def goto(self, url, **kwargs):
        self.url = url
        self.goto_calls.append((url, kwargs))

    def close(self):
        self.closed = True


class StudioVerificationContext:
    def __init__(self):
        self.page = StudioVerificationPage()

    def new_page(self):
        return self.page


class StudioSourcePage:
    def __init__(self):
        self.context = StudioVerificationContext()
        self.url = "https://studio.youtube.com/channel/test-channel"


class ReloadPage:
    def __init__(self):
        self.reload_calls = []

    def once(self, *_args):
        return None

    def reload(self, **kwargs):
        self.reload_calls.append(kwargs)


class BrowserPage:
    def __init__(self, url="", window_name=""):
        self.url = url
        self.window_name = window_name
        self.closed = False

    def evaluate(self, script):
        if script == "window.name":
            return self.window_name
        if script.startswith("window.name = "):
            self.window_name = FENDY_CLIPPER_UPLOAD_PAGE_NAME
            return None
        raise AssertionError(f"Unexpected script: {script}")

    def is_closed(self):
        return self.closed

    def close(self):
        self.closed = True


class ClickableLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector

    @property
    def first(self):
        return self

    def count(self):
        return int(self.selector == "ytcp-video-metadata-editor ytcp-button#toggle-button button")

    def is_visible(self, **_kwargs):
        return bool(self.count())

    def click(self, **_kwargs):
        self.page.clicked_selectors.append(self.selector)


class AdvancedSettingsPage:
    def __init__(self):
        self.clicked_selectors = []

    def locator(self, selector):
        return ClickableLocator(self, selector)


class DisclosurePage(AdvancedSettingsPage):
    def __init__(self, results):
        super().__init__()
        self.results = list(results)
        self.scripts = []

    def evaluate(self, script):
        self.scripts.append(script)
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


class ThumbnailInputLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector

    @property
    def first(self):
        return self

    def count(self):
        return int(
            self.selector
            == 'ytcp-uploads-dialog input[type="file"][accept*="image"]'
        )

    def set_input_files(self, path, **_kwargs):
        self.page.set_input_calls.append(path)
        self.page.upload_started = True


class ThumbnailFrame:
    def __init__(self, page):
        self.page = page

    def locator(self, selector):
        return ThumbnailInputLocator(self.page, selector)

    def evaluate(self, _script):
        if not self.page.upload_started:
            return {"found": True, "selected": False, "uploading": False, "error": ""}
        if self.page.state_reads == 0:
            self.page.state_reads += 1
            return {"found": True, "selected": True, "uploading": True, "error": ""}
        return {"found": True, "selected": True, "uploading": False, "error": ""}


class ThumbnailUploadPage:
    def __init__(self):
        self.upload_started = False
        self.state_reads = 0
        self.set_input_calls = []
        self.frames = [ThumbnailFrame(self)]

    def locator(self, selector):
        if selector == "body":
            return TextPage("")
        return ThumbnailInputLocator(self, selector)


class MetadataKeyboard:
    def __init__(self, page):
        self.page = page
        self.presses = []
        self.inserted = []

    def press(self, key):
        self.presses.append(key)

    def insert_text(self, value):
        self.inserted.append(value)
        self.page.field_text = value

    def type(self, *_args, **_kwargs):
        raise AssertionError("metadata must not be typed character-by-character")


class MetadataFieldPage:
    def __init__(self):
        self.keyboard = MetadataKeyboard(self)
        self.field_text = ""
        self.scripts = []

    def evaluate(self, script, payload):
        self.scripts.append(script)
        if "target.scrollIntoView" in script:
            return True
        if "expectedText = normalizeText(expected)" in script:
            return self.field_text == payload["expected"]
        raise AssertionError("Unexpected metadata script")


def test_required_checks_do_not_continue_after_timeout_by_default(monkeypatch):
    monkeypatch.delenv("YOUTUBE_CONTINUE_WHEN_CHECKS_STUCK", raising=False)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="Step 3 Checks belum selesai"):
        wait_for_copyright_checks(object(), timeout_ms=0, require_checks=True)


def test_next_step_wait_defaults_to_fifteen_minutes(monkeypatch):
    monkeypatch.delenv("YOUTUBE_NEXT_STEP_TIMEOUT_SECONDS", raising=False)

    assert next_upload_step_timeout_ms(5_400_000) == 900_000


def test_long_form_next_step_wait_allows_slow_processing(monkeypatch):
    monkeypatch.delenv("YOUTUBE_LONG_FORM_NEXT_STEP_TIMEOUT_SECONDS", raising=False)

    assert next_upload_step_timeout_ms(5_400_000, "long-form") == 3_600_000


def test_metadata_description_uses_atomic_insert_and_normalized_verification(monkeypatch):
    page = MetadataFieldPage()
    description = "🔥 DUKUNG @RYUUNDYOFFICIAL\n👍 Like jika bermanfaat.\n\n⚠️ CATATAN KONTEN"
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    set_upload_text_field(
        page,
        description,
        "deskripsi",
        (r"description|deskripsi", r"beri tahu penonton"),
    )

    assert page.keyboard.inserted == [description]
    assert page.keyboard.presses == ["Control+A", "Backspace", "Tab"]
    verification_script = page.scripts[-1]
    assert "normalize('NFKC')" in verification_script
    assert "\\u2066-\\u2069" in verification_script
    assert "normalizeText(text) !== expectedText" in verification_script
    assert "description-textarea" in verification_script
    assert "ytcp-uploads-dialog" in verification_script
    assert "isVisible(surface)" in verification_script


def test_metadata_title_and_description_use_their_exact_active_dialog_ids(monkeypatch):
    page = MetadataFieldPage()
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    set_upload_text_field(
        page,
        "Judul yang benar #Shorts",
        "judul",
        (r"title|judul",),
        reject_patterns=(r"description|deskripsi",),
    )

    focus_script = page.scripts[0]
    verification_script = page.scripts[-1]
    assert "title-textarea" in focus_script
    assert "description-textarea" in focus_script
    assert "activeDialogs.reverse()" in focus_script
    assert "fieldKind === 'description'" in verification_script
    assert "dialog.querySelector" in verification_script


def test_next_step_wait_never_exceeds_total_upload_timeout(monkeypatch):
    monkeypatch.setenv("YOUTUBE_NEXT_STEP_TIMEOUT_SECONDS", "1800")

    assert next_upload_step_timeout_ms(600_000) == 600_000


def test_advanced_settings_uses_current_indonesian_studio_toggle():
    page = AdvancedSettingsPage()

    assert open_advanced_upload_settings(page)
    assert page.clicked_selectors == [
        "ytcp-video-metadata-editor ytcp-button#toggle-button button"
    ]


def test_altered_content_disclosure_is_verified_after_selection(monkeypatch):
    page = DisclosurePage(
        [
            {"found": True, "clicked": True, "selected": False},
            {"found": True, "clicked": False, "selected": True},
        ]
    )
    logs = []
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    set_altered_content_disclosure(page, required=True)

    assert len(page.scripts) == 2
    assert "'ai use'" in page.scripts[0]
    assert "'penggunaan ai'" in page.scripts[0]
    assert any("terverifikasi" in message for message in logs)


def test_altered_content_disclosure_is_skipped_when_not_required():
    page = DisclosurePage([{"found": False, "clicked": False, "selected": False}])

    set_altered_content_disclosure(page, required=False)

    assert page.clicked_selectors == []
    assert page.scripts == []


def test_checks_wait_when_one_item_is_safe_but_another_is_checking(monkeypatch):
    clock = iter((0.0, 0.0, 1.0))
    monkeypatch.delenv("YOUTUBE_CONTINUE_WHEN_CHECKS_STUCK", raising=False)
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = TextPage("Copyright: No issues found\nCommunity Guidelines: Checking")

    with pytest.raises(UploadError, match="Step 3 Checks belum selesai"):
        wait_for_copyright_checks(page, timeout_ms=100, require_checks=True)


def test_checks_emit_heartbeat_when_modal_text_is_temporarily_blank(monkeypatch):
    clock = iter((0.0, 0.0, 61.0, 121.0))
    logs = []
    monkeypatch.setenv("YOUTUBE_CHECKS_PROGRESS_LOG_INTERVAL_SECONDS", "60")
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    with pytest.raises(UploadError, match="Step 3 Checks belum selesai"):
        wait_for_copyright_checks(TextPage(""), timeout_ms=120_000, require_checks=True)

    heartbeats = [message for message in logs if "uploader tetap aktif" in message]
    assert len(heartbeats) == 2


def test_review_wait_emits_heartbeat_while_publish_button_is_not_ready(monkeypatch):
    clock = iter((0.0, 0.0, 0.0, 61.0, 61.0, 121.0))
    logs = []
    monkeypatch.setenv("YOUTUBE_CHECKS_PROGRESS_LOG_INTERVAL_SECONDS", "60")
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(youtube_uploader, "visibility_is_selected", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader, "final_action_button_is_ready", lambda *_args: False)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    with pytest.raises(UploadError, match="belum siap"):
        wait_for_review_checks_safe_before_publish(TextPage("Tidak ada klaim"), 120_000)

    heartbeats = [message for message in logs if "Verifikasi akhir masih berjalan" in message]
    assert len(heartbeats) == 2


def test_private_review_does_not_wait_for_pending_community_check(monkeypatch):
    logs = []
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)
    page = TextPage("Hak cipta Tidak ditemukan masalah\nPedoman Komunitas Masih memeriksa")

    checks_pending = wait_for_copyright_checks(
        page,
        timeout_ms=100,
        require_checks=True,
        allow_private_review_while_community_pending=True,
    )

    assert checks_pending is True
    assert any("tanpa menahan antrean" in message for message in logs)


def test_private_review_skips_pending_copyright_check(monkeypatch):
    logs = []
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)
    page = TextPage(
        "Hak cipta Masih memeriksa\n"
        "Pedoman Komunitas Tidak ditemukan masalah\n"
        "Perlu waktu lebih lama untuk menyelesaikan pemeriksaan"
    )

    checks_pending = wait_for_copyright_checks(
        page,
        timeout_ms=100,
        require_checks=True,
        skip_pending_checks_for_private_review=True,
    )

    assert checks_pending is True
    assert any("dilanjutkan sekarang" in message for message in logs)


def test_private_review_fast_paths_are_enabled_by_default(monkeypatch):
    monkeypatch.delenv("YOUTUBE_PRIVATE_FAST_CHECKS", raising=False)
    monkeypatch.delenv("YOUTUBE_PRIVATE_SKIP_PENDING_CHECKS", raising=False)

    assert private_review_check_options("private") == (True, True)
    assert private_review_check_options("public") == (False, False)


def test_private_review_fast_paths_can_be_disabled_explicitly(monkeypatch):
    monkeypatch.setenv("YOUTUBE_PRIVATE_FAST_CHECKS", "false")
    monkeypatch.setenv("YOUTUBE_PRIVATE_SKIP_PENDING_CHECKS", "false")

    assert private_review_check_options("private") == (False, False)


def test_private_review_fast_path_never_bypasses_a_copyright_claim(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = TextPage(
        "Hak cipta Konten yang diklaim ditemukan di video ini\n"
        "Pedoman Komunitas Masih memeriksa"
    )

    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(
            page,
            timeout_ms=100,
            require_checks=True,
            allow_private_review_while_community_pending=True,
            skip_pending_checks_for_private_review=True,
        )


def test_checks_extend_wait_when_youtube_says_it_needs_longer(monkeypatch):
    clock = iter((0.0, 0.0, 1.0))
    logs = []
    monkeypatch.setenv("YOUTUBE_CHECKS_LONG_RUNNING_EXTENSION_SECONDS", "10")
    monkeypatch.setenv("YOUTUBE_CHECKS_PROGRESS_LOG_INTERVAL_SECONDS", "60")
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)
    page = SequenceTextPage(
        [
            (
                "Hak cipta Tidak ditemukan masalah\n"
                "Pedoman Komunitas Masih memeriksa\n"
                "Perlu waktu lebih lama untuk menyelesaikan pemeriksaan"
            ),
            (
                "Hak cipta Tidak ditemukan masalah\n"
                "Pedoman Komunitas Tidak ditemukan masalah"
            ),
        ]
    )

    wait_for_copyright_checks(page, timeout_ms=100, require_checks=True)

    assert any("ditambah" in message for message in logs)
    assert any("sudah centang" in message for message in logs)


def test_checks_block_exact_indonesian_claim_notice_from_studio(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = TextPage(
        "Konten yang diklaim ditemukan di video ini. "
        "Klaim ini tidak memengaruhi visibilitas atau fitur video Anda."
    )

    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(page, timeout_ms=100, require_checks=True)


def test_checks_read_visible_dialog_when_studio_keeps_stale_dialog(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = StaleUploadDialogsPage(
        "Pemeriksaan selesai. Konten yang diklaim ditemukan. "
        "Klaim ini tidak memengaruhi visibilitas atau fitur video Anda."
    )

    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(page, timeout_ms=100, require_checks=True)


def test_checks_reject_exact_two_check_non_blocking_claim_from_studio(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = TextPage(
        "Konten yang dilindungi hak cipta ditemukan di video ini. "
        "Tidak ada dampak pada jangkauan video. Video ini dapat dilihat sesuai dengan setelan Anda. "
        "Tidak ada dampak pada channel. Hal ini bukan teguran hak cipta."
    )

    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(
            page,
            timeout_ms=100,
            require_checks=True,
            content_type="shorts",
            media_duration_seconds=59.8,
        )

    assert copyright_claim_is_explicitly_non_blocking(page.body)
    assert copyright_issue_blocks_upload(
        page.body,
        content_type="shorts",
        media_duration_seconds=0,
    )


def test_checks_still_block_claimed_short_over_one_minute(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    page = TextPage(
        "Konten yang dilindungi hak cipta ditemukan di video ini. "
        "Tidak ada dampak pada jangkauan video. Video ini dapat dilihat sesuai dengan setelan Anda. "
        "Tidak ada dampak pada channel. Hal ini bukan teguran hak cipta."
    )

    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(
            page,
            timeout_ms=100,
            require_checks=True,
            content_type="shorts",
            media_duration_seconds=61.0,
        )


def test_non_blocking_copy_never_overrides_explicit_video_block():
    body = (
        "This video has a Content ID claim. No impact on your video. "
        "No impact on your channel. This is not a copyright strike. "
        "The video is blocked globally."
    )

    assert not copyright_claim_is_explicitly_non_blocking(body)
    assert copyright_issue_blocks_upload(body, content_type="long-form", media_duration_seconds=300)


def test_previously_non_blocking_claim_never_bypasses_zero_claim_policy():
    compact_body = "This video has a Content ID claim"

    assert copyright_issue_blocks_upload(
        compact_body,
        content_type="shorts",
        media_duration_seconds=59.8,
        previously_verified_non_blocking_claim=True,
    )
    assert copyright_issue_blocks_upload(
        f"{compact_body}. Restrictions found",
        content_type="shorts",
        media_duration_seconds=59.8,
        previously_verified_non_blocking_claim=True,
    )
    assert copyright_issue_blocks_upload(
        compact_body,
        content_type="shorts",
        media_duration_seconds=61.0,
        previously_verified_non_blocking_claim=True,
    )


def test_generic_checks_complete_is_not_treated_as_explicitly_safe(monkeypatch):
    clock = iter((0.0, 0.0, 1.0))
    monkeypatch.delenv("YOUTUBE_CONTINUE_WHEN_CHECKS_STUCK", raising=False)
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="Step 3 Checks belum selesai"):
        wait_for_copyright_checks(TextPage("Pemeriksaan selesai."), timeout_ms=100, require_checks=True)


@pytest.mark.parametrize("summary", [
    "Pemeriksaan selesai. Tidak ditemukan masalah.",
    "Checks complete. No issues found.",
])
def test_checks_accept_explicit_safe_visibility_footer(monkeypatch, summary):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    assert wait_for_copyright_checks(TextPage(summary), timeout_ms=100, require_checks=True) is False


def test_safe_footer_never_overrides_active_claim(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    with pytest.raises(UploadError, match="Content ID"):
        wait_for_copyright_checks(TextPage(
            "Pemeriksaan selesai. Tidak ditemukan masalah. Konten yang diklaim ditemukan."
        ), timeout_ms=100, require_checks=True)


def test_safe_footer_never_overrides_pending_check(monkeypatch):
    clock = iter((0.0, 0.0, 1.0))
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda *_: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    monkeypatch.delenv("YOUTUBE_CONTINUE_WHEN_CHECKS_STUCK", raising=False)
    with pytest.raises(UploadError, match="Step 3 Checks belum selesai"):
        wait_for_copyright_checks(TextPage(
            "Pemeriksaan selesai. Tidak ditemukan masalah. Pedoman komunitas masih memeriksa."
        ), timeout_ms=100, require_checks=True)


def test_review_blocks_claim_before_publication(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(youtube_uploader, "visibility_is_selected", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader, "final_action_button_is_ready", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="tidak masuk channel"):
        wait_for_review_checks_safe_before_publish(
            TextPage("Konten yang diklaim ditemukan di video ini"),
            100,
        )


def test_private_review_rechecks_claim_before_save(monkeypatch):
    selected_visibilities = []
    ready_visibilities = []
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(
        youtube_uploader,
        "visibility_is_selected",
        lambda _page, visibility: selected_visibilities.append(visibility) or True,
    )
    monkeypatch.setattr(
        youtube_uploader,
        "final_action_button_is_ready",
        lambda _page, visibility: ready_visibilities.append(visibility) or True,
    )
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="tidak masuk channel"):
        wait_for_review_checks_safe_before_publish(
            TextPage(
                "Konten yang dilindungi hak cipta ditemukan di video ini. "
                "Video diblokir secara global."
            ),
            100,
            visibility="private",
        )

    assert selected_visibilities == []
    assert ready_visibilities == []


def test_exact_global_block_claim_copy_is_never_safe():
    body = (
        "Konten yang dilindungi hak cipta ditemukan di video ini. "
        "Video diblokir secara global. Tidak ada dampak pada channel. "
        "Hal ini bukan teguran hak cipta."
    )

    assert copyright_issue_detected(body)
    assert copyright_issue_blocks_upload(body)
    assert not copyright_claim_is_explicitly_non_blocking(body)


def test_claim_detector_accepts_common_english_content_id_copy():
    assert copyright_issue_detected("Copyright-protected content found during checks")
    assert copyright_issue_detected("This video has a Content ID claim")
    assert not copyright_issue_detected("Copyright: No issues found")


def test_uploader_forces_public_request_to_private_by_default(monkeypatch):
    monkeypatch.delenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", raising=False)
    assert safe_upload_visibility("public") == "private"
    assert safe_upload_visibility("unlisted") == "unlisted"

    monkeypatch.setenv("YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD", "true")
    assert safe_upload_visibility("public") == "public"

    monkeypatch.setenv("YOUTUBE_CHANNEL_RECOVERY_MODE", "true")
    assert safe_upload_visibility("public") == "private"


def test_custom_thumbnail_is_attempted_for_shorts_and_long_form(tmp_path):
    short = tmp_path / "clip_01.mp4"
    highlight = tmp_path / "highlight_5menit_hikmah.mp4"
    resume = tmp_path / "resume_cerita_5menit_hikmah.mp4"

    assert should_upload_custom_thumbnail(short, "shorts")
    assert should_upload_custom_thumbnail(highlight, "long-form")
    assert should_upload_custom_thumbnail(short, "auto")
    assert should_upload_custom_thumbnail(highlight, "auto")
    assert should_upload_custom_thumbnail(resume, "auto")


def test_thumbnail_file_is_submitted_once_while_studio_finishes_transfer(monkeypatch, tmp_path):
    thumbnail = tmp_path / "resume_cerita_thumb.jpg"
    thumbnail.write_bytes(b"thumbnail")
    page = ThumbnailUploadPage()
    logs = []
    monkeypatch.setattr(
        youtube_uploader,
        "validate_thumbnail_file",
        lambda _path, _content_type: (1280, 720),
    )
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    set_thumbnail(page, thumbnail, timeout_ms=5000)

    assert page.set_input_calls == [str(thumbnail)]
    assert any(message.startswith("THUMBNAIL_ATTACHED:") for message in logs)


def test_custom_thumbnail_daily_limit_is_detected_in_indonesian():
    page = TextPage(
        "Batas thumbnail kustom harian tercapai. "
        "Diperlukan waktu hingga 24 jam untuk dapat membuat thumbnail kustom baru."
    )

    assert custom_thumbnail_daily_limit_detected(page) is True


@pytest.mark.parametrize(
    "message",
    [
        "Daily upload limit reached. You can upload more videos in 24 hours.",
        "Batas upload harian tercapai. Anda dapat mengunggah lebih banyak video dalam 24 jam.",
    ],
)
def test_video_daily_upload_limit_is_detected_and_raises_stable_marker(
    monkeypatch,
    message,
):
    page = TextPage(message)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    assert video_daily_upload_limit_detected(page) is True
    with pytest.raises(VideoDailyLimitUploadError, match="YOUTUBE_DAILY_UPLOAD_LIMIT"):
        require_video_daily_upload_slot(page)


def test_thumbnail_daily_limit_stops_waiting_without_resubmitting(monkeypatch, tmp_path):
    thumbnail = tmp_path / "resume_cerita_thumb.jpg"
    thumbnail.write_bytes(b"thumbnail")
    page = ThumbnailUploadPage()
    monkeypatch.setattr(
        youtube_uploader,
        "validate_thumbnail_file",
        lambda _path, _content_type: (1280, 720),
    )
    monkeypatch.setattr(
        youtube_uploader,
        "custom_thumbnail_daily_limit_detected",
        lambda current_page: current_page.upload_started,
    )
    monkeypatch.setattr(youtube_uploader, "dismiss_custom_thumbnail_daily_limit", lambda _page: None)

    with pytest.raises(ThumbnailDailyLimitUploadError, match="Batas harian thumbnail"):
        set_thumbnail(page, thumbnail, timeout_ms=5000)

    assert page.set_input_calls == [str(thumbnail)]


def test_optional_shorts_thumbnail_skips_when_studio_has_no_upload_control(monkeypatch, tmp_path):
    thumbnail = tmp_path / "clip_01_thumb.jpg"
    thumbnail.write_bytes(b"thumbnail")
    page = ThumbnailUploadPage()
    page.frames = []
    logs = []
    monkeypatch.setattr(
        youtube_uploader,
        "validate_thumbnail_file",
        lambda _path, _content_type: (1080, 1920),
    )
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    attached = set_thumbnail(
        page,
        thumbnail,
        timeout_ms=0,
        content_type="shorts",
        required=False,
    )

    assert attached is False
    assert any(message.startswith("THUMBNAIL_SKIPPED:") for message in logs)


def test_thumbnail_validation_accepts_portrait_shorts(monkeypatch, tmp_path):
    thumbnail = tmp_path / "clip_01_thumb.jpg"
    thumbnail.write_bytes(b"thumbnail")
    fake_cv2 = type(
        "FakeCv2",
        (),
        {"imread": staticmethod(lambda _path: type("Image", (), {"shape": (1920, 1080, 3)})())},
    )()
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)

    assert validate_thumbnail_file(thumbnail, "shorts") == (1080, 1920)


def test_review_safe_text_does_not_trigger_false_issue(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(youtube_uploader, "visibility_is_selected", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader, "final_action_button_is_ready", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)

    wait_for_review_checks_safe_before_publish(TextPage("Pemeriksaan selesai. Tidak ditemukan masalah."), 100)


def test_final_confirmation_ignores_published_text_behind_open_dialog(monkeypatch):
    clock = iter((0.0, 0.0, 1.0))
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)

    with pytest.raises(UploadError, match="belum terkonfirmasi selesai"):
        wait_for_final_upload_confirmation(PendingPublishPage(), timeout_ms=100)


def test_final_confirmation_waits_after_modal_closes_while_transfer_is_still_running(monkeypatch):
    clock = iter((0.0, 0.0, 0.1))
    logs = []
    page = ClosedUploadStatusPage(
        [
            "Video lama: Upload selesai. Video saat ini: Mengupload 16%",
            "Upload selesai. Pemrosesan akan segera dimulai",
        ]
    )
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)

    video_url = wait_for_final_upload_confirmation(
        page,
        timeout_ms=1000,
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
    )

    assert video_url == "https://www.youtube.com/watch?v=abcDEF12345"
    assert any("16%" in message for message in logs)
    assert logs[-1] == "Konfirmasi final upload terdeteksi."


def test_final_confirmation_extends_timeout_while_large_file_progress_moves(monkeypatch):
    clock = iter((0.0, 0.0, 0.09, 0.11))
    page = ClosedUploadStatusPage(
        [
            "Mengupload 16%",
            "Mengupload 17%",
            "Upload selesai",
        ]
    )
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    assert wait_for_final_upload_confirmation(
        page,
        timeout_ms=100,
        video_url="https://www.youtube.com/watch?v=abcDEF12345",
    )


def test_final_confirmation_recovers_from_exact_private_content_row(monkeypatch):
    page = ClosedUploadStatusPage([""])
    logs = []
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", logs.append)
    monkeypatch.setattr(
        youtube_uploader,
        "verify_saved_video_in_studio",
        lambda *_args, **_kwargs: "https://www.youtube.com/watch?v=abcDEF12345",
    )

    assert wait_for_final_upload_confirmation(
        page,
        timeout_ms=1000,
        expected_title="Video baru #Shorts",
        visibility="private",
    ) == "https://www.youtube.com/watch?v=abcDEF12345"
    assert "halaman Content" in logs[-1]


def test_final_confirmation_passes_assigned_video_url_to_studio_verification(monkeypatch):
    page = ClosedUploadStatusPage([""])
    calls = []
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    def verify(*_args, **kwargs):
        calls.append(kwargs)
        return kwargs["video_url"]

    monkeypatch.setattr(youtube_uploader, "verify_saved_video_in_studio", verify)

    video_url = "https://www.youtube.com/watch?v=abcDEF12345"
    assert wait_for_final_upload_confirmation(
        page,
        timeout_ms=1000,
        video_url=video_url,
        expected_title="Video baru #Shorts",
        visibility="private",
    ) == video_url
    assert calls == [{"video_url": video_url, "timeout_ms": 1000}]


def test_final_confirmation_verifies_assigned_url_even_when_studio_keeps_modal_open(monkeypatch):
    page = TextPage("")
    calls = []
    monkeypatch.setenv("YOUTUBE_FINAL_VERIFY_IDLE_CHECKS", "2")
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(youtube_uploader, "active_upload_dialog_text", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(youtube_uploader, "log", lambda _message: None)

    def verify(*_args, **kwargs):
        calls.append(kwargs)
        return kwargs["video_url"]

    monkeypatch.setattr(youtube_uploader, "verify_saved_video_in_studio", verify)

    video_url = "https://www.youtube.com/watch?v=abcDEF12345"
    assert wait_for_final_upload_confirmation(
        page,
        timeout_ms=1000,
        video_url=video_url,
        expected_title="Video baru #Shorts",
        visibility="private",
    ) == video_url
    assert calls == [{"video_url": video_url, "timeout_ms": 1000}]


@pytest.mark.parametrize('observed', ['Public', 'Publik'])
@pytest.mark.parametrize('requested', ['private', 'unlisted'])
def test_already_public_video_cannot_be_reopened_as_a_private_draft(monkeypatch, observed, requested):
    from types import SimpleNamespace
    field = SimpleNamespace(inner_text=lambda **kwargs: observed)
    page = SimpleNamespace(goto=lambda *args, **kwargs: None,
        locator=lambda _: SimpleNamespace(first=field))
    monkeypatch.setattr(youtube_uploader, 'ensure_logged_in', lambda _: None)
    monkeypatch.setattr(youtube_uploader, 'get_upload_workflow_step', lambda *args:
        pytest.fail('Published video must not enter draft workflow'))
    with pytest.raises(UploadError, match='sudah Publik.*rekonsiliasi visibilitas'):
        resume_saved_draft_and_finalize(page, 'Reviewed title', requested,
            video_url='https://www.youtube.com/watch?v=abcDEF12345', description='Reviewed description')


def test_missing_draft_dialog_does_not_consume_full_upload_budget(monkeypatch):
    from types import SimpleNamespace
    clock = [0.0]
    routes, messages = [], []
    page = SimpleNamespace(goto=lambda url, **kwargs: routes.append((url, kwargs)))
    monkeypatch.setattr(youtube_uploader.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(youtube_uploader.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0]+seconds))
    monkeypatch.setattr(youtube_uploader, 'ensure_logged_in', lambda _: None)
    monkeypatch.setattr(youtube_uploader, 'restore_saved_draft_dialog_surface', lambda *args: False)
    monkeypatch.setattr(youtube_uploader, 'get_upload_workflow_step', lambda _: '')
    monkeypatch.setattr(youtube_uploader, 'click_text', lambda *args, **kwargs: False)
    monkeypatch.setattr(youtube_uploader, 'effective_channel_id', lambda _: 'UCtest')
    monkeypatch.setattr(youtube_uploader, 'save_debug_artifacts', lambda *args: None)
    monkeypatch.setattr(youtube_uploader, 'log', messages.append)
    monkeypatch.setattr(youtube_uploader, 'ensure_upload_metadata_fields', lambda *args:
        pytest.fail('Missing draft cannot change metadata'))
    monkeypatch.setattr(youtube_uploader, 'click_final_upload_action', lambda *args, **kwargs:
        pytest.fail('Missing draft cannot be published'))
    with pytest.raises(UploadError, match='Dialog draft .* ID yang cocok'):
        resume_saved_draft_and_finalize(page, 'Reviewed title', 'private',
            video_url='https://www.youtube.com/watch?v=abcDEF12345',
            description='Reviewed description', timeout_ms=5400000)
    assert clock[0] == 30
    assert len(routes) == 2 and 'udvid=abcDEF12345' in routes[1][0]
    assert routes[1][1]['timeout'] <= 25000
    assert any('metadata belum diubah' in message for message in messages)


def test_studio_verification_uses_exact_video_edit_page_before_content_list(monkeypatch):
    monkeypatch.setattr(youtube_uploader, 'new_background_page', lambda ctx: ctx.new_page())
    source_page = StudioSourcePage()
    video_url = "https://www.youtube.com/watch?v=abcDEF12345"
    monkeypatch.setattr(youtube_uploader, "install_browser_dialog_guard", lambda _page: None)
    monkeypatch.setattr(
        youtube_uploader,
        "saved_video_edit_snapshot",
        lambda *_args, **_kwargs: {
            "titleOk": "True",
            "visibilityOk": "True",
            "uploadFailed": "False",
            "uploading": "False",
        },
    )

    assert verify_saved_video_in_studio(
        source_page,
        "Video baru #Shorts",
        "private",
        video_url=video_url,
        timeout_ms=1000,
    ) == video_url
    assert source_page.context.page.goto_calls[0][0] == (
        "https://studio.youtube.com/video/abcDEF12345/edit"
    )
    assert source_page.context.page.closed is True


def test_studio_verification_rechecks_browser_compatibility_on_new_tab(monkeypatch):
    monkeypatch.setattr(youtube_uploader, 'new_background_page', lambda ctx: ctx.new_page())
    source_page = StudioSourcePage()
    compatibility_pages = []
    video_url = "https://www.youtube.com/watch?v=abcDEF12345"
    monkeypatch.setattr(youtube_uploader, "install_browser_dialog_guard", lambda _page: None)
    monkeypatch.setattr(
        youtube_uploader,
        "ensure_supported_studio_browser",
        compatibility_pages.append,
    )
    monkeypatch.setattr(youtube_uploader, "ensure_studio_page_healthy", lambda _page: None)
    monkeypatch.setattr(
        youtube_uploader,
        "saved_video_edit_snapshot",
        lambda *_args, **_kwargs: {
            "titleOk": "True",
            "visibilityOk": "True",
            "uploadFailed": "False",
            "uploading": "False",
        },
    )

    assert verify_saved_video_in_studio(
        source_page,
        "Video baru #Shorts",
        "private",
        video_url=video_url,
        timeout_ms=1000,
    ) == video_url
    assert compatibility_pages == [source_page.context.page]


def test_studio_verification_searches_shorts_content_tab_first(monkeypatch):
    monkeypatch.setattr(youtube_uploader, 'new_background_page', lambda ctx: ctx.new_page())
    source_page = StudioSourcePage()
    monkeypatch.setattr(youtube_uploader.time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "install_browser_dialog_guard", lambda _page: None)
    monkeypatch.setattr(youtube_uploader, "ensure_supported_studio_browser", lambda _page: None)
    monkeypatch.setattr(youtube_uploader, "ensure_studio_page_healthy", lambda _page: None)

    def row_snapshot(page, *_args, **_kwargs):
        if page.url.endswith("/videos/short"):
            return {
                "href": "https://studio.youtube.com/video/abcDEF12345/edit",
                "visibilityOk": "True",
                "uploadFailed": "False",
                "uploading": "False",
            }
        return {}

    monkeypatch.setattr(youtube_uploader, "saved_video_row_snapshot", row_snapshot)

    assert verify_saved_video_in_studio(
        source_page,
        "Video baru #Shorts",
        "private",
        timeout_ms=3000,
    ) == "https://www.youtube.com/watch?v=abcDEF12345"
    assert source_page.context.page.goto_calls[0][0].endswith("/videos/short")


def test_normalize_youtube_video_url_accepts_studio_edit_link():
    assert normalize_youtube_video_url(
        "https://studio.youtube.com/video/abcDEF12345/edit"
    ) == "https://www.youtube.com/watch?v=abcDEF12345"


def test_reload_runs_once_after_ten_second_publish_delay(monkeypatch):
    delays = []
    page = ReloadPage()
    monkeypatch.delenv("SOCIAL_BROWSER_SHARED", raising=False)
    monkeypatch.setenv("YOUTUBE_RELOAD_AFTER_PUBLISH", "true")
    monkeypatch.setenv("YOUTUBE_RELOAD_AFTER_PUBLISH_DELAY_SECONDS", "10")
    monkeypatch.setattr(youtube_uploader.time, "sleep", delays.append)

    reload_after_publish(page)

    assert delays == [10]
    assert page.reload_calls == [{"wait_until": "domcontentloaded", "timeout": 30000}]


def test_shared_browser_skips_reload_even_with_legacy_flag(monkeypatch):
    page = ReloadPage()
    monkeypatch.setenv("SOCIAL_BROWSER_SHARED", "true")
    monkeypatch.setenv("YOUTUBE_RELOAD_AFTER_PUBLISH", "true")
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda *_: pytest.fail("must not delay confirmed uploads"))
    reload_after_publish(page)
    assert page.reload_calls == []


def test_reload_is_disabled_by_default(monkeypatch):
    page = ReloadPage()
    monkeypatch.delenv("SOCIAL_BROWSER_SHARED", raising=False)
    monkeypatch.delenv("YOUTUBE_RELOAD_AFTER_PUBLISH", raising=False)
    reload_after_publish(page)
    assert page.reload_calls == []


def test_optional_reload_failure_preserves_confirmed_upload(monkeypatch):
    page = ReloadPage()
    monkeypatch.delenv("SOCIAL_BROWSER_SHARED", raising=False)
    monkeypatch.setenv("YOUTUBE_RELOAD_AFTER_PUBLISH", "true")
    monkeypatch.setenv("YOUTUBE_RELOAD_AFTER_PUBLISH_DELAY_SECONDS", "0")
    monkeypatch.setattr(page, "reload", lambda **_: (_ for _ in ()).throw(TimeoutError("reload failed")))
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_: None)
    reload_after_publish(page)


def test_owned_upload_tab_is_marked_and_force_closed_even_when_setting_is_disabled(monkeypatch):
    page = BrowserPage("https://studio.youtube.com/channel/target")
    monkeypatch.setenv("YOUTUBE_CLOSE_UPLOAD_TAB", "false")

    mark_fendy_clipper_upload_tab(page)
    close_upload_tab(page, force=True)

    assert page.window_name == FENDY_CLIPPER_UPLOAD_PAGE_NAME
    assert page.closed is True


def test_idle_cleanup_only_closes_marked_fendy_clipper_tabs():
    idle_upload = BrowserPage(window_name=FENDY_CLIPPER_UPLOAD_PAGE_NAME)
    user_tab = BrowserPage("https://studio.youtube.com/channel/target")

    closed = close_idle_fendy_clipper_upload_tabs([idle_upload, user_tab])

    assert closed == 1
    assert idle_upload.closed is True
    assert user_tab.closed is False


def test_duplicate_cleanup_preserves_primary_and_unrelated_tabs():
    primary = BrowserPage("https://studio.youtube.com/channel/target")
    duplicate = BrowserPage("https://studio.youtube.com/channel/target/videos", FENDY_CLIPPER_UPLOAD_PAGE_NAME)
    user_duplicate = BrowserPage("https://studio.youtube.com/channel/target/videos")
    other_channel = BrowserPage("https://studio.youtube.com/channel/other")
    unrelated = BrowserPage("https://www.youtube.com/watch?v=demo")

    closed = close_duplicate_target_studio_tabs(
        [primary, duplicate, user_duplicate, other_channel, unrelated],
        primary,
        "target",
    )

    assert closed == 1
    assert primary.closed is False
    assert duplicate.closed is True
    assert user_duplicate.closed is False
    assert other_channel.closed is False
    assert unrelated.closed is False


def test_final_action_requires_visibility_step(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "CHECKS")
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="step Visibilitas benar-benar aktif"):
        click_final_upload_action(object(), "public")


def test_final_action_requires_selected_visibility(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(youtube_uploader, "visibility_is_selected", lambda *_args: False)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="belum benar-benar tercentang"):
        click_final_upload_action(object(), "public")


def test_final_action_rechecks_claim_notice_immediately_before_click(monkeypatch):
    monkeypatch.setattr(youtube_uploader, "get_upload_workflow_step", lambda _page: "REVIEW")
    monkeypatch.setattr(youtube_uploader, "visibility_is_selected", lambda *_args: True)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)

    with pytest.raises(UploadError, match="tepat sebelum aksi final"):
        click_final_upload_action(
            TextPage("Konten yang diklaim ditemukan di video ini"),
            "public",
        )


def test_selected_schedule_panel_is_not_toggled_closed(monkeypatch):
    class SelectedPage:
        def evaluate(self, _script, _payload):
            return {"already": True, "x": 20, "y": 20}
    page = SelectedPage()
    monkeypatch.setattr(youtube_uploader, "dismiss_reload_prompt", lambda *_args, **_kwargs: None)
    youtube_uploader.set_visibility(page, "scheduled")
    # No mouse API: toggling an already-open schedule panel would fail here.
