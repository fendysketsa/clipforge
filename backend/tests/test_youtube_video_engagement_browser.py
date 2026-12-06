import types

import pytest

import youtube_video_engagement_browser as browser

TARGET_CHANNEL_ID = 'UCAOZF9Qzj6DYoXKtLnP4UUQ'


class FakePage:
    url = 'https://www.youtube.com/watch?v=UgShort00000000000000'

    def evaluate(self, _script, *_args, **_kwargs):
        return 'UC_wrong'

    def wait_for_function(self, *_args, **_kwargs):
        return True

    def wait_for(self, *_args, **_kwargs):
        return True

    def close(self, *_args, **_kwargs):
        return None


class FakeContext:
    def __enter__(self):
        return FakePage()

    def __exit__(self, *_exc):
        return False

    def new_page(self):
        return FakePage()


class FakeBrowser:
    contexts = [FakeContext()]


class FakeChromium:
    def connect_over_cdp(self, *_args, **_kwargs):
        return FakeBrowser()


class FakePlaywright:
    chromium = FakeChromium()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def test_publish_rejects_invalid_video_identity_before_browser(monkeypatch):
    def action_should_not_run(**_kwargs):
        raise AssertionError('Aksi tidak boleh berjalan untuk video tanpa identitas Short.')

    with pytest.raises(ValueError, match='Identitas video YouTube'):
        browser.publish('not-a-short-id', comment_text='komentar', checkpoint=lambda **changes: None)


def test_short_connection_holds_when_active_channel_is_not_the_creator(monkeypatch):
    monkeypatch.setattr(browser, 'new_background_page', lambda ctx: ctx.new_page())
    monkeypatch.setattr(browser, 'studio_active_channel_id', lambda page: 'UC_other')
    monkeypatch.setattr(browser, 'safe_goto', lambda page, url, **kwargs: None)
    monkeypatch.setattr('browser_page_activity.start_background_page_activity', lambda page: None)
    monkeypatch.setattr('browser_page_activity.stop_background_page_activity', lambda activity: None)
    monkeypatch.setattr('playwright.sync_api.sync_playwright', lambda: FakePlaywright())
    with pytest.raises(RuntimeError, match='Channel aktif berbeda'):
        with browser.connection_for_video('UgShort00000000000000') as page:
            assert page.url.startswith('https://www.youtube.com/watch?v=')


def test_short_connection_holds_when_channel_identity_is_unknown(monkeypatch):
    monkeypatch.setattr(browser, 'new_background_page', lambda ctx: ctx.new_page())
    monkeypatch.setattr(browser, 'studio_active_channel_id', lambda page: '')
    monkeypatch.setattr(browser, 'safe_goto', lambda page, url, **kwargs: None)
    monkeypatch.setattr('browser_page_activity.start_background_page_activity', lambda page: None)
    monkeypatch.setattr('browser_page_activity.stop_background_page_activity', lambda activity: None)
    monkeypatch.setattr('playwright.sync_api.sync_playwright', lambda: FakePlaywright())
    with pytest.raises(RuntimeError, match='Channel aktif berbeda'):
        with browser.connection_for_video('UgShort00000000000000'):
            pass
