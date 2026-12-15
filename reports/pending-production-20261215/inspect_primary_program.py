"""Read native program eligibility on the current primary actor, without switching."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
import facebook_browser as browser
from browser_page_activity import new_background_page, start_background_page_activity, stop_background_page_activity

OUT = Path(__file__).parent
with browser.connection() as context:
    assert browser.active_user(context) == '100000284326847', 'Actor changed; no navigation or writes performed.'
    page = new_background_page(context)
    activity = start_background_page_activity(page)
    pages = []
    try:
        for name, url in [('overview', 'https://www.facebook.com/professional_dashboard/monetization/'),
                ('subscriptions', 'https://www.facebook.com/professional_dashboard/monetization/subscriptions')]:
            page.goto(url, wait_until='domcontentloaded', timeout=45000)
            page.wait_for_timeout(2000)
            assert browser.active_user(context) == '100000284326847'
            text = page.locator('body').inner_text(timeout=10000)
            assert '/login' not in page.url
            record = dict(section=name, url=page.url, text=text[:16000],
                controls=page.get_by_role('button').all_text_contents())
            pages.append(record)
            page.screenshot(path=str(OUT / f'primary-{name}.png'), full_page=True)
        receipt = dict(checked_at=datetime.now(timezone.utc).isoformat(), read_only=True,
            actor_verified=True, actor_switched=False, pages=pages)
        (OUT / 'primary-program-readonly.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
        for item in pages:
            print(item['section'], item['text'][-9000:], flush=True)
    finally:
        stop_background_page_activity(activity)
        page.close()
