import types
from contextlib import nullcontext

import pytest

import youtube_video_engagement_browser as browser

TARGET_CHANNEL_ID = 'UCAOZF9Qzj6DYoXKtLnP4UUQ'


class Surface:
    first=None
    def __init__(self):self.first=self
    def filter(self,**kwargs):return self
    def wait_for(self,**kwargs):pass


def test_real_video_id_and_fresh_pin_evidence_are_used(monkeypatch):
    page=types.SimpleNamespace(locator=lambda selector:Surface())
    monkeypatch.setattr(browser,'connection_for_video',lambda identifier:nullcontext(page))
    original=(object(),dict(id='UgAbc123XYZabcdefghijk',pinned=False))
    confirmed=(original[0],dict(id=original[1]['id'],pinned=True))
    monkeypatch.setattr(browser,'create_comment',lambda *args:original)
    monkeypatch.setattr(browser,'pin_comment',lambda *args:None)
    monkeypatch.setattr(browser,'wait_comment',lambda *args,**kwargs:confirmed)
    proof=browser.publish('AbCdEfGh123',comment_text='Creator note',checkpoint=lambda **kwargs:None)
    assert proof['pinned'] is True and original[1]['pinned'] is False


def test_unknown_prior_submission_is_passed_to_duplicate_guard(monkeypatch):
    page=types.SimpleNamespace(locator=lambda selector:Surface())
    monkeypatch.setattr(browser,'connection_for_video',lambda identifier:nullcontext(page))
    def hold(page,box,row,checkpoint):
        assert row['engagement']['comment_submission_started'] is True
        raise RuntimeError('Unknown prior submission; do not repeat')
    monkeypatch.setattr(browser,'create_comment',hold)
    with pytest.raises(RuntimeError,match='do not repeat'):
        browser.publish('AbCdEfGh123',comment_text='Creator note',checkpoint=lambda **kwargs:None,
            state=dict(video_id='AbCdEfGh123',comment_text='Creator note',comment_submission_started=True))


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


def test_active_creator_cannot_comment_on_an_unverified_video_owner(monkeypatch):
    monkeypatch.setattr(browser,'new_background_page',lambda ctx:ctx.new_page())
    monkeypatch.setattr(browser,'studio_active_channel_id',lambda page:TARGET_CHANNEL_ID)
    monkeypatch.setattr(browser,'safe_goto',lambda *args,**kwargs:None)
    monkeypatch.setattr('browser_page_activity.start_background_page_activity',lambda page:None)
    monkeypatch.setattr('browser_page_activity.stop_background_page_activity',lambda activity:None)
    monkeypatch.setattr('playwright.sync_api.sync_playwright',lambda:FakePlaywright())
    with pytest.raises(RuntimeError,match='Kepemilikan video'):
        with browser.connection_for_video('AbCdEfGh123'):pass
