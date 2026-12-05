import json
from datetime import datetime, timedelta, timezone

import pytest

import three_d_consent


NOW = datetime(2026, 12, 5, 10, tzinfo=timezone.utc)


@pytest.fixture
def consent_path(monkeypatch, tmp_path):
    path = tmp_path / "3d_consent.json"
    monkeypatch.setenv("THREE_D_CONSENT_PATH", str(path))
    monkeypatch.setenv("THREE_D_PROMPT_INTERVAL_HOURS", "3")
    return path


def test_fresh_state_is_due_and_blocks_3d(consent_path):
    status = three_d_consent.status(now=NOW)
    assert status["due"] is True
    assert status["allowed"] is False
    assert status["question"] == "Ingin membuat 3D?"
    assert status["next_prompt_at"] is None


def test_yes_allows_3d_until_the_window_expires(consent_path):
    answered = three_d_consent.answer("yes", now=NOW)
    assert answered["allowed"] is True and answered["due"] is False
    assert answered["next_prompt_at"] == (NOW + timedelta(hours=3)).isoformat(timespec="seconds")

    inside = three_d_consent.status(now=NOW + timedelta(hours=2, minutes=59))
    assert inside["allowed"] is True and inside["due"] is False

    expired = three_d_consent.status(now=NOW + timedelta(hours=3))
    assert expired["due"] is True and expired["allowed"] is False


def test_no_blocks_3d_for_the_window(consent_path):
    three_d_consent.answer("no", now=NOW)
    status = three_d_consent.status(now=NOW + timedelta(minutes=30))
    assert status["answer"] == "no"
    assert status["allowed"] is False
    assert status["due"] is False


def test_invalid_answer_is_rejected(consent_path):
    with pytest.raises(ValueError):
        three_d_consent.answer("maybe", now=NOW)
    assert not consent_path.exists()


def test_corrupt_state_falls_back_to_prompt(consent_path):
    consent_path.write_text("{not json", encoding="utf-8")
    status = three_d_consent.status(now=NOW)
    assert status["due"] is True and status["allowed"] is False


def test_interval_is_clamped(monkeypatch, consent_path):
    monkeypatch.setenv("THREE_D_PROMPT_INTERVAL_HOURS", "999")
    assert three_d_consent.interval_hours() == 24.0
    monkeypatch.setenv("THREE_D_PROMPT_INTERVAL_HOURS", "0")
    assert three_d_consent.interval_hours() == 0.5


def test_state_is_persisted_atomically_as_json(consent_path):
    three_d_consent.answer("yes", now=NOW)
    payload = json.loads(consent_path.read_text(encoding="utf-8"))
    assert payload["answer"] == "yes"
    assert payload["version"] == three_d_consent.VERSION
