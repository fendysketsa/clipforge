"""Creator-only first comment plus pin for an uploaded YouTube Short."""
from __future__ import annotations

from contextlib import contextmanager
import os
import re
import time
from youtube_community_browser import author_matches, studio_active_channel_id
from youtube_community_engagement_browser import (
    create_comment, find_comment, pin_comment, preserve_other_pin, require_complete_comments, wait_comment,
)
from youtube_uploader import safe_goto

COMMENT_ID = re.compile(r'Ug[A-Za-z0-9_-]{10,200}')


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
        page = browser.contexts[0].new_page()
        from browser_page_activity import start_background_page_activity, stop_background_page_activity
        activity = None
        try:
            activity = start_background_page_activity(page)
            safe_goto(page, f'https://www.youtube.com/watch?v={video_id}')
            page.wait_for_function(
                "() => !!(window.ytcfg?.get?.('CHANNEL_ID') || window.ytcfg?.data_?.CHANNEL_ID)", timeout=15000)
            if studio_active_channel_id(page) != 'UCAOZF9Qzj6DYoXKtLnP4UUQ':
                raise RuntimeError('Channel aktif berbeda dari @ryuundy88; komentar Short ditahan.')
            yield page
        finally:
            stop_background_page_activity(activity)
            page.close(run_before_unload=False)


def publish(video_id: str, *, comment_text: str, checkpoint) -> dict:
    """Post one first comment and pin it on the uploaded Short."""
    from youtube_community import TARGET_ID
    if not COMMENT_ID.fullmatch(video_id or ''):
        raise ValueError('Identitas video YouTube tidak valid; komentar Short ditahan.')
    with connection_for_video(video_id) as page:
        comments = page.locator('ytd-comments').filter(visible=True).first
        comments.wait_for(state='visible', timeout=20000)
        box = page.locator('ytd-comment-simplebox-renderer').filter(visible=True).first
        box.wait_for(state='visible', timeout=15000)
        row = {'engagement': {'comment_text': comment_text, 'comment_id': '',
            'comment_submission_started': False, 'comment_confirmed': False,
            'pin_submission_started': False, 'pinned': False}}
        found = create_comment(page, box, row, checkpoint)
        confirmed = wait_comment(page, comment_text, found[1]['id'], pinned=True)
        if not found[1]['pinned']:
            raise RuntimeError('Sematan komentar Short belum terkonfirmasi; bukti dibaca ulang.')
        return dict(video_id=video_id, comment_id=confirmed[1]['id'], pinned=True,
                    comment_confirmed=True, comment_text=comment_text)
