"""Post-restart verification must survive transient CDP navigation aborts."""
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
    def __init__(self, loading):
        self.loading = loading
        self.closed = False

    def is_closed(self):
        return False

    def evaluate(self, _script):
        return self.loading

    def close(self):
        self.closed = True


def test_idle_tab_cleanup_skips_a_tab_that_is_still_navigating(monkeypatch):
    monkeypatch.setattr(uploader, "is_fendy_clipper_upload_tab", lambda _page: True)
    navigating = MarkedTab(True)
    idle = MarkedTab(False)
    assert uploader.close_idle_fendy_clipper_upload_tabs([navigating, idle]) == 1
    assert navigating.closed is False and idle.closed is True
