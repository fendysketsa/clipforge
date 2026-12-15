"""Creator-only first comment plus pin for an uploaded YouTube Short."""
from __future__ import annotations

from contextlib import contextmanager
import os
import re

from youtube_community_engagement_browser import (
    create_comment, pin_comment, wait_comment,
)
from youtube_uploader import safe_goto, studio_active_channel_id
from browser_page_activity import new_background_page

VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
TARGET_CHANNEL_ID = 'UCAOZF9Qzj6DYoXKtLnP4UUQ'


@contextmanager
def connection_for_video(video_id: str):
    """Reuse the authenticated YouTube CDP context and target one uploaded video."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(
            os.environ.get('YOUTUBE_CDP_URL', 'http://127.0.0.1:9333'),
            timeout=15000, no_defaults=True)
        if not browser.contexts:
            raise RuntimeError('Sesi YouTube belum tersedia.')
        page = new_background_page(browser.contexts[0])
        from browser_page_activity import start_background_page_activity, stop_background_page_activity
        activity = None
        try:
            activity = start_background_page_activity(page)
            safe_goto(page, f'https://www.youtube.com/watch?v={video_id}')
            page.wait_for_function(
                "() => !!(window.ytcfg?.get?.('CHANNEL_ID') || window.ytcfg?.data_?.CHANNEL_ID)", timeout=15000)
            if studio_active_channel_id(page) != TARGET_CHANNEL_ID:
                raise RuntimeError('Channel aktif berbeda dari @ryuundy88; komentar Short ditahan.')
            details=page.evaluate('''() => {
                document.querySelectorAll('video').forEach(video=>video.pause());
                return (window.ytInitialPlayerResponse || document.querySelector('ytd-watch-flexy')?.playerData)?.videoDetails || {};
            }''')
            if (not isinstance(details,dict) or details.get('videoId')!=video_id
                    or details.get('channelId')!=TARGET_CHANNEL_ID):
                raise RuntimeError('Kepemilikan video oleh channel target belum terverifikasi; komentar ditahan.')
            yield page
        finally:
            stop_background_page_activity(activity)
            page.close(run_before_unload=False)


def publish(video_id: str, *, comment_text: str, checkpoint, state=None) -> dict:
    """Post one first comment and pin it on the uploaded Short."""
    if not VIDEO_ID.fullmatch(video_id or ''):
        raise ValueError('Identitas video YouTube tidak valid; komentar Short ditahan.')
    if state and (state.get('video_id')!=video_id or state.get('comment_text')!=comment_text):
        raise ValueError('Identitas komentar Short tersimpan tidak cocok.')
    with connection_for_video(video_id) as page:
        comments = page.locator('ytd-comments').filter(visible=True).first
        comments.wait_for(state='visible', timeout=20000)
        box = page.locator('ytd-comment-simplebox-renderer').filter(visible=True).first
        box.wait_for(state='visible', timeout=15000)
        row = {'engagement': {'comment_text': comment_text, 'comment_id': '',
            'comment_submission_started': False, 'comment_confirmed': False,
            'pin_submission_started': False, 'pinned': False,**(state or {})}}
        if row['engagement'].get('verify_only'):
            confirmed=wait_comment(page,comment_text,row['engagement'].get('comment_id',''),pinned=True)
            return dict(video_id=video_id,comment_id=confirmed[1]['id'],pinned=True,
                comment_confirmed=True,comment_text=comment_text)
        found = create_comment(page, box, row, checkpoint)
        pin_comment(page, row, found, checkpoint)
        confirmed = wait_comment(page, comment_text, found[1]['id'], pinned=True)
        if not confirmed[1]['pinned']:
            raise RuntimeError('Sematan komentar Short belum terkonfirmasi; bukti dibaca ulang.')
        return dict(video_id=video_id, comment_id=confirmed[1]['id'], pinned=True,
                    comment_confirmed=True, comment_text=comment_text)
