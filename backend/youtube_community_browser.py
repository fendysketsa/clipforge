"""Community image posts through the existing YouTube browser session.

Never retries Post. An exact remote post, author, caption and image are required
before the durable scheduler may report publication or advance its calendar.
"""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import re
from urllib.parse import urlparse

from youtube_community import TARGET_ID, TARGET_HANDLE
from youtube_uploader import studio_active_channel_id
from browser_page_activity import new_background_page, start_background_page_activity, stop_background_page_activity

POST_ID = re.compile(r'Ug[A-Za-z0-9_-]{10,200}')
COMPOSER = 'ytd-backstage-post-dialog-renderer'
RENDERERS = 'ytd-backstage-post-renderer, ytd-post-renderer'


def normalized(value):
    return ' '.join(value.split())


def valid_post_url(value):
    try:
        url = urlparse(value)
        return (url.scheme == 'https' and url.hostname == 'www.youtube.com'
                and bool(re.fullmatch('/post/' + POST_ID.pattern, url.path))
                and not url.query and not url.fragment and not url.username and url.port in (None, 443))
    except (ValueError, TypeError):
        return False


def response_post_id(payload):
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key == 'postId' and isinstance(value, str) and POST_ID.fullmatch(value):
                return value
            found = response_post_id(value)
            if found:
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = response_post_id(value)
            if found:
                return found
    return ''


@contextmanager
def connection():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(
            os.environ.get('YOUTUBE_CDP_URL', 'http://127.0.0.1:9333'),
            timeout=15000, no_defaults=True)
        if not browser.contexts:
            raise RuntimeError('Sesi YouTube belum tersedia.')
        page = new_background_page(browser.contexts[0])
        activity = None
        try:
            activity = start_background_page_activity(page)
            # Studio CHANNEL_ID describes the signed-in creator. A public
            # channel URL or a name in somebody else's content proves nothing.
            page.goto(f'https://studio.youtube.com/channel/{TARGET_ID}',
                      wait_until='domcontentloaded', timeout=30000)
            page.wait_for_function("() => !!(window.ytcfg?.get?.('CHANNEL_ID') || window.ytcfg?.data_?.CHANNEL_ID)",
                                   timeout=15000)
            if studio_active_channel_id(page) != TARGET_ID:
                raise RuntimeError('Channel aktif berbeda dari @ryuundy88; Community ditahan.')
            yield page
        finally:
            stop_background_page_activity(activity)
            page.close(run_before_unload=False)
        # Exiting Playwright disconnects this client, never closes shared Chrome.


def author_matches(renderer):
    identity = renderer.evaluate("""el => {
      const d=el.data||{};
      const endpoint=d.authorEndpoint?.browseEndpoint;
      const runs=(d.authorText?.runs||[]).map(r=>r.navigationEndpoint?.browseEndpoint).filter(Boolean);
      const links=[...el.querySelectorAll('#author-text[href], #author-text a[href], #author-endpoint[href]')]
        .map(a=>a.getAttribute('href'));
      return {ids:[endpoint,...runs].filter(Boolean).map(e=>e.browseId).filter(Boolean),links};
    }""")
    if identity['ids']:
        return TARGET_ID in identity['ids']
    allowed = {f'/@{TARGET_HANDLE}', f'/channel/{TARGET_ID}'}
    return any(urlparse(href).path.rstrip('/') in allowed for href in identity['links'])


def open_composer(page):
    page.goto(f'https://www.youtube.com/channel/{TARGET_ID}/posts',
              wait_until='domcontentloaded', timeout=30000)
    page.wait_for_selector(COMPOSER + ', ytd-channel-tagline-renderer, yt-page-header-renderer', timeout=20000)
    box = page.locator(COMPOSER).first
    if not box.count() or not box.is_visible():
        page.get_by_role('button', name=re.compile(r'^(Buat|Create)$', re.I)).first.click(timeout=8000)
        page.get_by_text(re.compile(r'^(Buat postingan|Buat posting|Create post)$', re.I)).first.click(timeout=8000)
    box.wait_for(state='visible', timeout=15000)
    # Some creation renderers omit their own author endpoint. The authenticated
    # Studio identity was verified on this same newly opened page immediately
    # before navigating, and the composer must belong to the requested channel.
    author = box.evaluate("el => el.data?.authorEndpoint?.browseEndpoint?.browseId || ''")
    if author and author != TARGET_ID:
        raise RuntimeError('Penulis Community berbeda dari channel target.')
    return box


def populate(page, image_path: Path, caption: str):
    from PIL import Image
    with Image.open(image_path) as image:
        if image.width < 480 or image.width != image.height:
            raise ValueError('Gambar Community harus persegi dan minimal 480 piksel.')
    if image_path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Gambar Community terlalu besar.')
    box = open_composer(page)
    editor = box.locator('[contenteditable="true"]').first
    if not editor.is_visible():
        placeholder = editor.get_attribute('aria-label')
        if not placeholder:
            raise RuntimeError('Editor Community belum dapat dibuka.')
        box.get_by_text(placeholder, exact=True).first.click(timeout=8000)
    editor.fill(caption, timeout=8000)
    if normalized(editor.inner_text()) != normalized(caption):
        raise RuntimeError('Caption composer berbeda dari caption yang disiapkan.')
    box.get_by_text(re.compile(r'^(Gambar|Image)$', re.I), exact=True).filter(visible=True).first.click(timeout=8000)
    inputs = box.locator('ytd-backstage-multi-image-select-renderer:visible #dropzone input[type="file"]')
    inputs.first.wait_for(state='attached', timeout=10000)
    image_input = next((inputs.nth(i) for i in range(inputs.count())
                        if 'image' in (inputs.nth(i).get_attribute('accept') or '')), None)
    if image_input is None:
        raise RuntimeError('Input gambar Community tidak ditemukan.')
    image_input.set_input_files(str(image_path), timeout=30000)
    # Image preview must be decoded, not merely a selected filename.
    box.locator('#image-in-preview-clipper:visible, #image-preview img:visible, #image-container img:visible').first.wait_for(
        state='visible', timeout=30000)
    box.locator('tp-yt-paper-spinner[active], [role="progressbar"]').first.wait_for(state='hidden', timeout=30000)
    post = box.get_by_role('button', name=re.compile(r'^(Posting|Post)$', re.I)).filter(visible=True)
    post.click(trial=True, timeout=30000)
    if not post.is_enabled() or normalized(editor.inner_text()) != normalized(caption):
        raise RuntimeError('Gambar/caption Community belum siap dikirim.')
    return post


def matching_posts(page, caption):
    renderers = page.locator(RENDERERS)
    expected = normalized(caption)
    for index in range(min(100, renderers.count())):
        row = renderers.nth(index)
        text = row.locator('#content-text').first
        if not text.count() or normalized(text.text_content() or '') != expected or not author_matches(row):
            continue
        if row.locator('ytd-backstage-image-renderer img, ytd-post-multi-image-renderer img').count():
            yield row


def matching_post(page, caption):
    return next(matching_posts(page, caption), None)


def verify_page(page, post_url, caption):
    if not valid_post_url(post_url):
        raise ValueError('URL posting Community tidak valid.')
    page.goto(post_url, wait_until='domcontentloaded', timeout=30000)
    page.wait_for_selector(RENDERERS, timeout=15000)
    observed_ids = {row.evaluate('el => el.data?.postId || ""') for row in matching_posts(page, caption)}
    if not observed_ids:
        raise RuntimeError('Post remote belum cocok dengan penulis, caption, dan gambar target.')
    if urlparse(post_url).path.rsplit('/', 1)[-1] not in observed_ids:
        raise RuntimeError('Identitas post remote berbeda; pengiriman ulang ditahan.')
    return dict(upload_confirmed=True, post_url=post_url, target_channel_id=TARGET_ID)


def verify(post_url, caption):
    with connection() as page:
        return verify_page(page, post_url, caption)


def find_published(caption, known_urls=()):
    with connection() as page:
        page.goto(f'https://www.youtube.com/channel/{TARGET_ID}/posts',
                  wait_until='domcontentloaded', timeout=30000)
        page.wait_for_selector(RENDERERS, timeout=15000)
        urls = {'https://www.youtube.com/post/' + row.evaluate('el => el.data?.postId || ""')
                for row in matching_posts(page, caption)}
        candidates = [url for url in urls if valid_post_url(url) and url not in known_urls]
        return verify_page(page, candidates[0], caption) if len(candidates) == 1 else None


def publish(image_path, caption, *, before_submit, remote_identity):
    with connection() as page:
        post = populate(page, Path(image_path), caption)
        before_submit()
        identifier = ''
        # The checkpoint is durable even if clicking or receiving this response fails.
        with page.expect_response(lambda r: '/backstage/create_post' in r.url, timeout=20000) as pending:
            post.click(timeout=8000)
        response = pending.value
        if response.ok:
            identifier = response_post_id(response.json())
        if not POST_ID.fullmatch(identifier):
            raise RuntimeError('Post mungkin terkirim; identitas remote belum didapat. Jangan kirim ulang.')
        url = 'https://www.youtube.com/post/' + identifier
        remote_identity(url)
        return verify_page(page, url, caption)
