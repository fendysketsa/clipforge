"""Creator-only Community actions through the already authenticated browser."""
from __future__ import annotations

import re
import time
from urllib.parse import urlparse

from youtube_community import TARGET_ID, TARGET_HANDLE
from youtube_community_browser import connection, matching_post, normalized, verify_page

COMMENT_ID = re.compile(r'Ug[A-Za-z0-9_-]{10,200}')
THREADS = 'ytd-comment-thread-renderer'
PIN_BADGE = 'ytd-pinned-comment-badge-renderer, #pinned-comment-badge, #pinned-comment-badge-container'


def comment_info(thread):
    return thread.evaluate('''el => {
      const row=el.querySelector('ytd-comment-view-model, ytd-comment-renderer') || el;
      const data=row.data||{};
      const author=row.querySelector('#author-text');
      const badge=row.querySelector('ytd-pinned-comment-badge-renderer, #pinned-comment-badge, #pinned-comment-badge-container');
      const visible=e=>!!e&&!!e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
      return {id:data.commentId||'', authorId:data.authorEndpoint?.browseEndpoint?.browseId||'',
        authorUrl:author?.getAttribute('href')||'', text:row.querySelector('#content-text')?.textContent||'',
        pinned:visible(badge)&&/disematkan|pinned/i.test(badge.textContent||'')};
    }''')


def owns_comment(info):
    if info.get('authorId'):
        return info['authorId'] == TARGET_ID
    url = urlparse(info.get('authorUrl', ''))
    return (not url.netloc or url.hostname == 'www.youtube.com') and url.path.rstrip('/') in {
        f'/@{TARGET_HANDLE}', f'/channel/{TARGET_ID}'}


def comments_surface(page):
    # Community comments are lazy-loaded below the image. Hidden skeletons
    # are not proof that comments are off or that no comment was submitted.
    page.evaluate('window.scrollBy(0,900)')
    box = page.locator('ytd-comments-header-renderer ytd-comment-simplebox-renderer').filter(visible=True).first
    box.wait_for(state='visible', timeout=15000)
    return box


def find_comment(page, text, expected_id=''):
    rows = page.locator(THREADS)
    matches = []
    for index in range(min(rows.count(), 100)):
        row = rows.nth(index)
        info = comment_info(row)
        if owns_comment(info) and normalized(info['text']) == normalized(text) and not COMMENT_ID.fullmatch(info['id']):
            raise RuntimeError('Komentar channel cocok tetapi ID belum terbaca; komentar baru ditahan.')
        if (owns_comment(info) and normalized(info['text']) == normalized(text)
                and COMMENT_ID.fullmatch(info['id']) and (not expected_id or info['id'] == expected_id)):
            matches.append((row, info))
    if len(matches) > 1:
        raise RuntimeError('Beberapa komentar channel cocok; identitas perlu diperiksa tanpa komentar baru.')
    return matches[0] if matches else None


def require_complete_comments(page):
    section = page.locator('ytd-comments').filter(visible=True).first
    if (page.locator(THREADS).count() >= 100 or not section.count()
            or section.locator('ytd-continuation-item-renderer').evaluate_all('''rows=>rows.some(
                row=>!!row.data?.continuationEndpoint && !!row.getClientRects().length)''')):
        raise RuntimeError('Daftar komentar belum lengkap; pembuatan komentar ditahan.')


def preserve_other_pin(page, own_id=''):
    rows = page.locator(THREADS)
    for index in range(min(rows.count(), 100)):
        info = comment_info(rows.nth(index))
        if info['pinned'] and info['id'] != own_id:
            raise RuntimeError('Komentar lain sudah disematkan; sematan yang ada dipertahankan.')


def wait_comment(page, text, identifier='', *, pinned=False):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        found = find_comment(page, text, identifier)
        if found and (not pinned or found[1]['pinned']):
            return found
        page.wait_for_timeout(400)
    raise RuntimeError('Identitas atau sematan komentar belum terkonfirmasi; komentar tidak dikirim ulang.')


def like_post(page, row, checkpoint):
    post = matching_post(page, row['caption'])
    if post is None:
        raise RuntimeError('Posting yang akan disukai belum cocok.')
    button = post.locator('#like-button button').filter(visible=True)
    if button.count() != 1 or button.get_attribute('aria-pressed') not in {'true', 'false'}:
        raise RuntimeError('Status tombol like posting belum dapat dipastikan.')
    if button.get_attribute('aria-pressed') == 'false':
        checkpoint(like_submission_started=True)
        button.click(timeout=5000)
        deadline = time.monotonic() + 5
        while button.get_attribute('aria-pressed') != 'true' and time.monotonic() < deadline:
            page.wait_for_timeout(200)
    if button.get_attribute('aria-pressed') != 'true':
        raise RuntimeError('Like posting belum terkonfirmasi.')
    checkpoint(like_observed=True)


def create_comment(page, box, row, checkpoint):
    state = row['engagement']
    found = find_comment(page, state['comment_text'], state.get('comment_id', ''))
    if found:
        checkpoint(comment_id=found[1]['id'], comment_observed=True)
        return found
    if state.get('comment_submission_started') or state.get('comment_id'):
        raise RuntimeError('Komentar pernah dikirim tetapi ID belum terbukti; pengiriman ulang ditahan.')
    require_complete_comments(page)
    preserve_other_pin(page)
    editor = box.locator('[contenteditable="true"]').filter(visible=True)
    if not editor.count():
        placeholder = box.locator('#placeholder-area').filter(visible=True)
        if placeholder.count() != 1:
            raise RuntimeError('Kolom komentar Community belum tersedia.')
        placeholder.click(timeout=5000)
        editor = box.locator('[contenteditable="true"]').filter(visible=True)
    if editor.count() != 1:
        raise RuntimeError('Kolom komentar tidak unik; publikasi komentar ditahan.')
    editor.fill(state['comment_text'], timeout=5000)
    submit = box.get_by_role('button', name=re.compile(r'^(Komentar|Beri komentar|Comment)$', re.I)).filter(visible=True)
    if (normalized(editor.inner_text()) != normalized(state['comment_text'])
            or submit.count() != 1 or not submit.is_enabled()):
        raise RuntimeError('Isi atau tombol komentar belum siap.')
    checkpoint(comment_submission_started=True)
    submit.click(timeout=5000)
    found = wait_comment(page, state['comment_text'])
    checkpoint(comment_id=found[1]['id'], comment_observed=True)
    return found


def pin_comment(page, row, found, checkpoint):
    comment, info = found
    preserve_other_pin(page, info['id'])
    if info['pinned']:
        checkpoint(pin_observed=True)
        return
    require_complete_comments(page)
    menu = comment.locator('ytd-menu-renderer button, #action-menu button').filter(visible=True)
    if menu.count() != 1:
        raise RuntimeError('Menu komentar channel belum unik; sematan ditahan.')
    menu.click(timeout=5000)
    popup = page.locator('ytd-menu-popup-renderer').filter(visible=True)
    popup.first.wait_for(state='visible', timeout=5000)
    unpin = popup.get_by_text(re.compile(r'^(Lepas sematan|Lepaskan sematan|Unpin)$', re.I))
    if unpin.count():
        page.keyboard.press('Escape')
        checkpoint(pin_observed=True)
        return
    pin = popup.get_by_text(re.compile(r'^(Sematkan|Pin)$', re.I))
    if pin.count() != 1:
        page.keyboard.press('Escape')
        raise RuntimeError('Opsi Sematkan belum tersedia pada komentar channel.')
    checkpoint(pin_submission_started=True)
    pin.click(timeout=5000)
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if comment_info(comment)['pinned'] or page.locator('yt-confirm-dialog-renderer, tp-yt-paper-dialog').filter(visible=True).count():
            break
        page.wait_for_timeout(100)
    dialog = page.locator('yt-confirm-dialog-renderer, tp-yt-paper-dialog').filter(visible=True)
    # The native confirmation is scoped to its dialog; never select an
    # unrelated Post/Save/Delete control or overwrite an observed manual pin.
    for index in range(dialog.count()):
        confirm = dialog.nth(index).get_by_role('button', name=re.compile(r'^(Sematkan|Pin)$', re.I)).filter(visible=True)
        if confirm.count() == 1:
            preserve_other_pin(page, info['id'])
            confirm.click(timeout=5000)
            break
    wait_comment(page, row['engagement']['comment_text'], info['id'], pinned=True)
    checkpoint(pin_observed=True)


def engage_page(page, row, *, checkpoint):
    verify_page(page, row['post_url'], row['caption'])
    box = comments_surface(page)
    state = row['engagement']
    existing = find_comment(page, state['comment_text'], state.get('comment_id', ''))
    preserve_other_pin(page, existing[1]['id'] if existing else state.get('comment_id', ''))
    if state.get('verify_only'):
        post = matching_post(page, row['caption'])
        like = post.locator('#like-button button').filter(visible=True)
        if (not existing or not existing[1]['pinned'] or like.count() != 1
                or like.get_attribute('aria-pressed') != 'true'):
            raise RuntimeError('Batas pemulihan tercapai; hanya mencocokkan bukti, tanpa aksi baru.')
        return dict(post_url=row['post_url'], target_channel_id=TARGET_ID, liked=True,
            comment_text=state['comment_text'], comment_id=existing[1]['id'], comment_confirmed=True, pinned=True)
    like_post(page, row, checkpoint)
    found = create_comment(page, box, row, checkpoint)
    pin_comment(page, row, found, checkpoint)
    # Re-read persisted controls after navigating back to this exact post.
    verify_page(page, row['post_url'], row['caption'])
    comments_surface(page)
    confirmed = wait_comment(page, state['comment_text'], found[1]['id'], pinned=True)
    post = matching_post(page, row['caption'])
    like = post.locator('#like-button button').filter(visible=True)
    if like.count() != 1 or like.get_attribute('aria-pressed') != 'true':
        raise RuntimeError('Like belum tersimpan setelah verifikasi ulang.')
    return dict(post_url=row['post_url'], target_channel_id=TARGET_ID, liked=True,
        comment_text=state['comment_text'], comment_id=confirmed[1]['id'], comment_confirmed=True, pinned=True)


def engage_like_page(page, row, *, checkpoint):
    verify_page(page, row['post_url'], row['caption'])
    like_post(page, row, checkpoint)
    post = matching_post(page, row['caption'])
    like = post.locator('#like-button button').filter(visible=True)
    if like.count() != 1 or like.get_attribute('aria-pressed') != 'true':
        raise RuntimeError('Like posting belum terkonfirmasi.')
    state = row['engagement']
    return dict(post_url=row['post_url'], target_channel_id=TARGET_ID, liked=True,
        comment_text=state['comment_text'], comment_id=state.get('comment_id', ''),
        comment_confirmed=bool(state.get('comment_confirmed')), pinned=bool(state.get('pinned')))


def engage(row, *, checkpoint, phase='full'):
    with connection() as page:
        if phase == 'like':
            return engage_like_page(page, row, checkpoint=checkpoint)
        return engage_page(page, row, checkpoint=checkpoint)
