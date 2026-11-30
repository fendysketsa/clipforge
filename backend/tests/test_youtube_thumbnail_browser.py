"""Studio DOM regressions taken from the observed thumbnail timeout markup."""
import shutil

import pytest

import youtube_uploader as uploader


@pytest.fixture
def studio_page():
    from playwright.sync_api import sync_playwright
    executable = shutil.which('google-chrome') or shutil.which('chromium')
    if not executable:
        pytest.skip('Native Chromium is unavailable')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True, args=['--no-sandbox'])
        page = browser.new_page()
        page.route('**/*', lambda route: route.abort())
        page.set_content('''
          <style>ytcp-uploads-dialog,ytcp-thumbnail-uploader{display:block;width:400px;height:240px}
          .preview{width:120px;height:70px} [hidden]{display:none!important}</style>
          <ytcp-uploads-dialog><tp-yt-paper-dialog id="dialog">
            <ytcp-video-thumbnail-editor><ytcp-video-custom-still-editor>
              <ytcp-thumbnail-uploader class="ytcpThumbnailUploaderHost ytcpThumbnailUploaderHostSelected">
                <ytcp-thumbnail-editor><div class="preview"><button id="preview-button">Thumbnail yang diupload</button></div></ytcp-thumbnail-editor>
                <input type="file" accept="image/jpeg">
              </ytcp-thumbnail-uploader>
            </ytcp-video-custom-still-editor></ytcp-video-thumbnail-editor>
          </tp-yt-paper-dialog></ytcp-uploads-dialog>
        ''')
        yield page
        browser.close()


def test_new_studio_selected_class_is_a_completed_thumbnail(studio_page):
    assert studio_page.locator('ytcp-thumbnail-uploader').get_attribute('selected') is None
    assert uploader.thumbnail_upload_state(studio_page) == dict(found=True, selected=True, uploading=False, error='')


@pytest.mark.parametrize('change,selected,uploading,error', [
    ("u.classList.remove('ytcpThumbnailUploaderHostSelected')", False, False, ''),
    ("u.setAttribute('is-ongoing-transfer','')", True, True, ''),
    ("u.querySelector('.preview').hidden=true", False, False, ''),
    ("u.setAttribute('selected','');u.classList.remove('ytcpThumbnailUploaderHostSelected')", True, False, ''),
    ("u.insertAdjacentHTML('beforeend','<div role=\"alert\">File too large</div>')", True, False, 'File too large'),
])
def test_thumbnail_requires_selected_visible_preview_without_transfer_or_errors(studio_page, change, selected, uploading, error):
    studio_page.evaluate("() => {const u=document.querySelector('ytcp-thumbnail-uploader');" + change + "}")
    state = uploader.thumbnail_upload_state(studio_page)
    assert (state['selected'], state['uploading'], state['error']) == (selected, uploading, error)


def test_uploaded_thumbnail_finishes_without_resubmitting_the_file(studio_page, monkeypatch, tmp_path):
    from PIL import Image
    thumbnail = tmp_path / 'thumbnail.jpg'
    Image.new('RGB', (1280, 720), '#123456').save(thumbnail)
    studio_page.evaluate("""() => {window.transfers=0;document.querySelector('input').addEventListener('change',()=>window.transfers++)}""")
    monkeypatch.setattr(uploader, 'save_debug_artifacts', lambda *_: pytest.fail('Uploaded thumbnail timed out'))
    assert uploader.set_thumbnail(studio_page, thumbnail, timeout_ms=3000)
    assert studio_page.evaluate('window.transfers') == 1


def test_owned_navigation_passes_beforeunload_without_duplicate_handlers(studio_page):
    studio_page.route('https://studio.fixture/**', lambda route: route.fulfill(
        body='<button>Activate</button><script>onbeforeunload=()=>true</script>', content_type='text/html'))
    studio_page.goto('https://studio.fixture/start')
    studio_page.get_by_role('button', name='Activate').click()
    uploader.install_browser_dialog_guard(studio_page)
    uploader.install_browser_dialog_guard(studio_page)
    uploader.safe_goto(studio_page, 'https://studio.fixture/verified', timeout=3000)
    assert studio_page.url == 'https://studio.fixture/verified'
    assert studio_page._clipforge_allow_beforeunload is False
