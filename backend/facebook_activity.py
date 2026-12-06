"""Read Facebook's current weekly tasks without treating local uploads as credit.

The Professional Dashboard renders the same cards with different line breaks,
languages and A/B labels. Matching is done on whitespace-normalised text and
every number still has to agree with the target Facebook itself displays; a
mismatch is reported as unreadable instead of being guessed.
"""
from datetime import datetime, timezone
import re

import facebook_browser as browser
from browser_page_activity import new_background_page, start_background_page_activity, stop_background_page_activity

VERSION = 2
URL = 'https://www.facebook.com/professional_dashboard/status/'
TASK_LABELS = {
    'public_posts': 'Postingan publik',
    'reels': 'Reel publik',
    'followers': 'Pengikut baru',
    'views': 'Tayangan',
}
# Indonesian first, then English. Each pattern captures declared target,
# completed, and the target repeated by the progress row.
TASK_PATTERNS = {
    'public_posts': (
        r'Buat\s+(\d+)\s+postingan publik baru\s+(\d+)\s*/\s*(\d+)\s+selesai',
        r'Create\s+(\d+)\s+new public posts?\s+(\d+)\s*/\s*(\d+)\s+completed',
    ),
    'reels': (
        r'Buat\s+(\d+)\s+reel publik baru\s+(\d+)\s*/\s*(\d+)\s+selesai',
        r'Create\s+(\d+)\s+new public reels?\s+(\d+)\s*/\s*(\d+)\s+completed',
    ),
    'followers': (
        r'Dapatkan\s+(\d+)\s+pengikut baru\s+(\d+)\s*/\s*(\d+)\s+pengikut',
        r'Get\s+(\d+)\s+new followers?\s+(\d+)\s*/\s*(\d+)',
    ),
    'views': (
        r'Dapatkan\s+(\d+)\s+tayangan lagi pada konten Anda\s+(\d+)\s*/\s*(\d+)\s+selesai',
        r'Get\s+(\d+)\s+more views on your content\s+(\d+)\s*/\s*(\d+)\s+completed',
    ),
}


def flat(text: str) -> str:
    return re.sub(r'\s+', ' ', text or '')


def task(key: str, text: str) -> dict | None:
    for pattern in TASK_PATTERNS[key]:
        match = re.search(pattern, text, re.I)
        # The card repeats its target in the progress row. Only trust the row
        # when both numbers agree, so a layout change cannot invent progress.
        if match and int(match[1]) == int(match[3]):
            return dict(key=key, label=TASK_LABELS[key],
                        completed=int(match[2]), target=int(match[3]))
    return None


def guidance(text: str) -> dict | None:
    """Read a creator guidance/level card when Facebook explicitly shows one.

    Unknown labels stay null. This is a reminder from Facebook, not proof of
    monetization eligibility or a promise that a level unlocks earnings.
    """
    section = re.search(
        r'(?:Panduan (?:pembuat|kreator)|Creator guidance|Level (?:pembuat|kreator)|Creator level)'
        r'(.{0,500})', text, re.I)
    if not section:
        return None
    level = re.search(r'(?:Level|Tingkat)\s*(\d+)(?:\s*(?:dari|of)\s*(\d+))?', section[1], re.I)
    if not level:
        return None
    label = re.search(r'(?:Level|Tingkat)\s*\d+(?:\s*(?:dari|of)\s*\d+)?\s*[·:–-]\s*([^·|]{3,60})', section[1], re.I)
    return dict(level=int(level[1]), max_level=int(level[2]) if level[2] else None,
                label=label[1].strip() if label else None)


def parse(text: str, *, account_verified=False, checked_at=None) -> dict:
    text = text or ''
    line = flat(text)
    rows = [row for key in TASK_PATTERNS if account_verified and (row := task(key, line))]
    period = re.search(r'(?:Minggu pada|Week of)\s+([^\n]+)', text, re.I)
    percent = re.search(r'(\d+)\s*%\s*(?:selesai|complete)', line, re.I)
    stories = re.search(r'(\d+)\s*/\s*(\d+)\s+(?:Cerita|Stories)\b', line, re.I)
    return dict(version=VERSION, account_verified=account_verified,
                checked_at=checked_at or datetime.now(timezone.utc).isoformat(),
                period_label=period[1].strip() if period and account_verified else None,
                percent=int(percent[1]) if percent and account_verified else None,
                tasks=rows, stories=({'completed':int(stories[1]), 'target':int(stories[2])}
                    if stories and account_verified else None),
                guidance=guidance(line) if account_verified else None,
                source='facebook_live', href=URL,
                note='Facebook menentukan progres tugas. Unggahan lokal tidak dihitung sebagai kredit tugas atau bonus.')


def collect(expected_profile: str) -> dict:
    if not expected_profile:
        raise ValueError('Akun target belum terikat.')
    with browser.connection() as context:
        if browser.active_user(context) != expected_profile or browser.logged_user(context) != expected_profile:
            raise ValueError('Profil Facebook berubah.')
        page = new_background_page(context)
        activity = start_background_page_activity(page)
        try:
            page.goto(URL, wait_until='domcontentloaded', timeout=45000)
            page.wait_for_timeout(2500)
            main = page.get_by_role('main').first
            text = main.inner_text(timeout=10000)
            if browser.active_user(context) != expected_profile:
                raise ValueError('Profil berubah saat membaca tugas.')
            result = parse(text, account_verified=True)
            if not result['tasks']:
                raise ValueError('Tugas mingguan belum dapat dibaca; bukti sebelumnya dipertahankan.')
            return result
        finally:
            stop_background_page_activity(activity)
            page.close()
