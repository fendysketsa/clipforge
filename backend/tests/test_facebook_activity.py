from datetime import datetime, timezone

import pytest

import facebook_activity as activity
from test_facebook_autopilot import runner


def test_multiline_and_english_cards_require_agreeing_targets():
    text = ('Week of Nov 15 - Nov 21\n6% complete\nCreate 7 new public posts\n0 / 7 completed\n'
            'Create 2 new public reels\n1 / 2 completed\nGet 10 new followers\n0/10\n'
            'Get 900 more views on your content\n58/900 completed')
    result = activity.parse(text, account_verified=True)
    assert result['percent'] == 6 and result['period_label'] == 'Nov 15 - Nov 21'
    assert {row['key'] for row in result['tasks']} == {'public_posts', 'reels', 'followers', 'views'}
    assert next(row for row in result['tasks'] if row['key'] == 'reels')['completed'] == 1
    assert result['version'] == activity.VERSION


def test_story_progress_and_guidance_are_optional_and_never_inferred():
    text = 'Minggu pada 15 Nov - 21 Nov\n12/16\nCerita\nPanduan pembuat konten\nLevel 3 dari 5 · Monetisasi\n'
    result = activity.parse(text, account_verified=True)
    assert result['stories'] == {'completed': 12, 'target': 16}
    assert result['guidance']['level'] == 3 and result['guidance']['max_level'] == 5
    assert result['guidance']['label'].startswith('Monetisasi')
    assert activity.parse(text)['guidance'] is None


def test_unverified_or_unreadable_text_stays_empty():
    text = 'Buat 3 reel publik baru\n0/3 selesai'
    assert activity.parse(text)['tasks'] == []
    assert activity.parse(text, account_verified=True)['tasks'][0]['target'] == 3
    assert activity.parse('Buat 3 reel publik baru\n1/13 selesai', account_verified=True)['tasks'] == []


def test_studio_refresh_is_throttled_and_only_runs_while_idle(runner, monkeypatch):
    worker, store, key, _ = runner
    calls = []
    monkeypatch.setattr(worker, 'refresh_activity', lambda: calls.append('activity'))
    worker.refresh_monetization = lambda: calls.append('monetization')
    # No verified session: never open the shared browser.
    worker.studio_refresh()
    assert calls == []
    store.data['session'] = {'account_verified': True}
    store.data['autopilot_runs'][key]['status'] = 'rendering'
    worker.studio_refresh()
    assert calls == []
    store.data['autopilot_runs'][key]['status'] = 'dropped'
    worker.studio_refresh()
    assert calls == ['activity', 'monetization']
    assert store.data['activity_attempt_at'] and store.data['monetization_attempt_at']
    # A recent attempt is durable; the next loop iteration does no browser IO.
    worker.studio_refresh()
    assert calls == ['activity', 'monetization']


def test_studio_refresh_never_opens_while_paused(runner, monkeypatch):
    worker, store, _, _ = runner
    store.data['autopilot']['enabled'] = False
    store.data['session'] = {'account_verified': True}
    monkeypatch.setattr(worker, 'refresh_activity', lambda: pytest.fail('Paused Studio refresh'))
    worker.studio_refresh()
