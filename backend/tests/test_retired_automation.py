"""Retired controls cannot start additional production outside the cron plan."""
from fastapi.testclient import TestClient
import pytest

import api


@pytest.mark.parametrize('method,path', [
    ('GET', '/api/youtube/daily-boost'),
    ('GET', '/api/youtube/daily-boost?refresh=true'),
    ('POST', '/api/youtube/daily-boost/run'),
    ('POST', '/api/youtube/daily-boost/run?force=true'),
])
def test_retired_daily_boost_routes_cannot_start_jobs_even_with_stale_config(monkeypatch,method,path):
    monkeypatch.setenv('DAILY_BOOST_ENABLED','true')
    monkeypatch.setattr(api,'queue_auto_viral_clip_job',lambda *_:pytest.fail('Retired route queued production'))
    monkeypatch.setattr(api,'youtube_data_api_get',lambda *_:pytest.fail('Retired route requested analytics'))
    response=TestClient(api.app).request(method,path)
    assert response.status_code==404
