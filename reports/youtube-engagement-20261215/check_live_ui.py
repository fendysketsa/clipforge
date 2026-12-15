"""Verify the served Community UI without platform writes or social profiles."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
with urlopen('http://127.0.0.1:8010/api/youtube/community', timeout=60) as response:
    state = json.load(response)
assert state['config']['auto_engagement'] is False
assert state['engagement_automation']['available'] is False
assert state['engagement_automation']['mode'] == 'draft_only'
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True,
        args=['--no-sandbox', '--disable-dev-shm-usage'])
    context = browser.new_context(permissions=['clipboard-read', 'clipboard-write'])
    writes, errors = [], []
    def intercept(route):
        if route.request.method not in ['GET', 'HEAD', 'OPTIONS']:
            writes.append(route.request.url)
            route.abort()
        else:
            route.continue_()
    context.route('**/api/**', intercept)
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto('http://localhost:3000/#settings')
    panel = page.locator('section[aria-label="Posting Community YouTube"]')
    status = panel.get_by_text('Terpublikasi · interaksi otomatis nonaktif', exact=True)
    status.first.wait_for(state='attached', timeout=60000)
    panel.locator('.communityHistory > summary').click()
    assert panel.get_by_role('checkbox').count() == 0
    entry = panel.locator('.communityHistory li').first
    post_url = entry.locator('a').first.get_attribute('href')
    original = next(post for post in state['posts'] if post['post_url'] == post_url)
    entry.get_by_text('Draf komentar', exact=True).click()
    button = entry.get_by_role('button', name='Salin komentar', exact=True)
    button.click()
    copied = page.evaluate('navigator.clipboard.readText()')
    assert copied and copied == original['engagement']['comment_text']
    layouts = []
    for width in [1440, 1024, 390, 320]:
        page.set_viewport_size({'width': width, 'height': 1000})
        panel.screenshot(path=str(OUT / f'live-{width}.png'))
        metric = page.evaluate('()=>({width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth})')
        assert not metric['overflow'], metric
        layouts.append(metric)
    assert not writes and not errors, (writes, errors)
    receipt = dict(verified_at=datetime.now(timezone.utc).isoformat(), live=True, layouts=layouts,
        clipboard_exact=True, unsupported_checkbox_hidden=True, disabled_status_truthful=True,
        writes=writes, errors=errors, config=state['config'], capability=state['engagement_automation'])
    (OUT / 'live-ui-verification.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    browser.close()
