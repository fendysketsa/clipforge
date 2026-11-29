import pytest

import youtube_uploader
from youtube_uploader import UploadError, add_manual_subtitle, click_subtitle_done


class FakeSubtitleButton:
    def __init__(self, page):
        self.page = page
        self.clicks = 0

    def count(self):
        return 1

    def is_visible(self, timeout=0):
        return True

    def is_enabled(self):
        return True

    def get_attribute(self, name):
        return "false" if name == "aria-disabled" else None

    def scroll_into_view_if_needed(self, timeout=0):
        return None

    def click(self, timeout=0):
        self.clicks += 1
        self.page.editor_open = False


class FakeSubtitleLocator:
    def __init__(self, button):
        self.first = button


class FakeSubtitlePage:
    def __init__(self):
        self.editor_open = True
        self.selectors = []
        self.button = FakeSubtitleButton(self)

    def locator(self, selector):
        self.selectors.append(selector)
        return FakeSubtitleLocator(self.button)

    def evaluate(self, _script, *_args):
        return self.editor_open


def configure_required_subtitle(monkeypatch):
    monkeypatch.setenv("YOUTUBE_ADD_MANUAL_SUBTITLE", "true")
    monkeypatch.setenv("YOUTUBE_MANUAL_SUBTITLE_REQUIRED", "true")
    monkeypatch.setenv("YOUTUBE_MANUAL_SUBTITLE_TEXT", "FCN")
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(youtube_uploader, "save_debug_artifacts", lambda *_args: None)
    monkeypatch.setattr(youtube_uploader, "click_add_subtitle", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "click_manual_subtitle_mode", lambda *_args, **_kwargs: True)


def test_required_manual_subtitle_is_filled_and_saved(monkeypatch):
    configure_required_subtitle(monkeypatch)
    monkeypatch.setattr(youtube_uploader, "type_subtitle_text", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "click_subtitle_done", lambda *_args, **_kwargs: True)

    assert add_manual_subtitle(object()) is True


def test_required_manual_subtitle_rejects_unverified_text(monkeypatch):
    configure_required_subtitle(monkeypatch)
    monkeypatch.setattr(youtube_uploader, "type_subtitle_text", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(youtube_uploader, "force_fill_subtitle_textarea", lambda *_args, **_kwargs: False)

    with pytest.raises(UploadError, match="belum berhasil diisi dan diverifikasi"):
        add_manual_subtitle(object())


def test_required_manual_subtitle_uses_verified_force_fill(monkeypatch):
    configure_required_subtitle(monkeypatch)
    filled_text = []
    monkeypatch.setattr(youtube_uploader, "type_subtitle_text", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        youtube_uploader,
        "force_fill_subtitle_textarea",
        lambda _page, text: filled_text.append(text) or True,
    )
    monkeypatch.setattr(youtube_uploader, "click_subtitle_done", lambda *_args, **_kwargs: True)

    assert add_manual_subtitle(object()) is True
    assert filled_text == ["FCN"]


def test_required_manual_subtitle_rejects_missing_done_button(monkeypatch):
    configure_required_subtitle(monkeypatch)
    monkeypatch.setattr(youtube_uploader, "type_subtitle_text", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "click_subtitle_done", lambda *_args, **_kwargs: False)

    with pytest.raises(UploadError, match="Tombol Selesai subtitle tidak berhasil menutup editor"):
        add_manual_subtitle(object())


def test_subtitle_done_targets_header_publish_button_and_waits_until_closed(monkeypatch):
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    page = FakeSubtitlePage()

    assert click_subtitle_done(page, timeout_ms=500) is True

    assert page.button.clicks == 1
    assert page.editor_open is False
    assert page.selectors[0] == "ytve-captions-editor-modal ytcp-button#publish-button button"


class KeyboardRecorder:
    def __init__(self):
        self.events = []

    def press(self, key):
        self.events.append(("press", key))

    def insert_text(self, text):
        self.events.append(("insert", text))


class CommitPage:
    def __init__(self):
        self.keyboard = KeyboardRecorder()

    def evaluate(self, *_args):
        return True


def test_commit_subtitle_segment_uses_real_keyboard_input_and_blur(monkeypatch):
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    page = CommitPage()
    assert youtube_uploader.commit_subtitle_segment(page, "FCN") is True
    assert ("press", "Control+A") in page.keyboard.events
    assert ("press", "Backspace") in page.keyboard.events
    assert ("insert", "FCN") in page.keyboard.events
    assert page.keyboard.events[-1] == ("press", "Tab")


def test_type_subtitle_text_commits_after_fill(monkeypatch):
    committed = []
    monkeypatch.setattr(youtube_uploader, "_type_subtitle_text", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(youtube_uploader, "commit_subtitle_segment",
                        lambda _page, text: committed.append(text) or True)
    assert youtube_uploader.type_subtitle_text(object(), "FCN") is True
    assert committed == ["FCN"]


def test_done_falls_back_to_segment_button_when_header_is_disabled(monkeypatch):
    monkeypatch.setattr(youtube_uploader.time, "sleep", lambda _seconds: None)
    page = FakeSubtitlePage()
    page.button.get_attribute = lambda name: "true" if name == "aria-disabled" else None
    monkeypatch.setattr(youtube_uploader, "commit_segment_done_button", lambda _page: True)
    monkeypatch.setattr(youtube_uploader, "wait_for_subtitle_editor_closed", lambda *_args, **_kwargs: True)
    assert click_subtitle_done(page, timeout_ms=500) is True
    assert page.button.clicks == 0


def test_long_form_done_timeout_is_extended(monkeypatch):
    configure_required_subtitle(monkeypatch)
    monkeypatch.setenv("YOUTUBE_SUBTITLE_DONE_TIMEOUT_MS", "12000")
    monkeypatch.setattr(youtube_uploader, "type_subtitle_text", lambda *_args, **_kwargs: True)
    seen = []
    monkeypatch.setattr(youtube_uploader, "click_subtitle_done",
                        lambda _page, timeout_ms: seen.append(timeout_ms) or True)
    assert add_manual_subtitle(object(), long_form=True) is True
    assert seen and seen[0] >= 30000
