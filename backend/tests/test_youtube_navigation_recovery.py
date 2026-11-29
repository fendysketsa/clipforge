"""Post-restart verification must survive transient CDP navigation aborts."""
import time

import pytest

import youtube_uploader as uploader


class NavigatingPage:
    def __init__(self, failures=0, error="Page.goto: net::ERR_ABORTED"):
        self.failures = failures
        self.error = error
        self.calls = 0
        self.waits = []

    def goto(self, url, **_kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError(self.error)
        return None

    def wait_for_load_state(self, *_args, **_kwargs):
        return None

    def wait_for_timeout(self, ms):
        self.waits.append(ms)


def test_safe_goto_retries_only_transient_navigation_aborts():
    page = NavigatingPage(failures=2)
    uploader.safe_goto(page, "https://studio.youtube.com/video/abc123/edit")
    assert page.calls == 3
    assert page.waits == [800, 1600]


def test_safe_goto_does_not_retry_a_permanent_error():
    page = NavigatingPage(failures=1, error="net::ERR_INVALID_URL")
    with pytest.raises(uploader.UploadError, match="Navigasi YouTube gagal"):
        uploader.safe_goto(page, "https://studio.youtube.com/video/abc123/edit")
    assert page.calls == 1


class MarkedTab:
    def __init__(self, marked_at):
        self.marked_at = marked_at
        self.closed = False

    def is_closed(self):
        return False

    def evaluate(self, _script):
        return self.marked_at

    def close(self):
        self.closed = True


def test_idle_tab_cleanup_skips_a_tab_marked_by_a_live_worker(monkeypatch):
    monkeypatch.setattr(uploader, "is_fendy_clipper_upload_tab", lambda _page: True)
    fresh = MarkedTab(time.time() * 1000 - 1000)
    old = MarkedTab(time.time() * 1000 - 300000)
    assert uploader.close_idle_fendy_clipper_upload_tabs([fresh, old]) == 1
    assert fresh.closed is False and old.closed is True
