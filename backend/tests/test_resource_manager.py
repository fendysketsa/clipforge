import json

import resource_manager


def configure(monkeypatch, tmp_path, **settings):
    monkeypatch.setenv("FENDY_CLIPPER_RM_SETTINGS_PATH", str(tmp_path / "resource-manager.json"))
    base = dict(enabled=True, cpu_soft_percent=70, pressure_percent=85,
                min_available_mb=3072, max_heavy_jobs=1, poll_seconds=1,
                max_wait_seconds=1800)
    base.update(settings)
    return resource_manager.save_settings(base)


def snapshot(**updates):
    values = dict(at="2026-12-05T13:00:00+0700", cpu_percent=10.0, cpu_pressure=0.0,
                  memory_pressure=0.0, available_mb=8000.0, load1=0.5,
                  active_heavy_jobs=0)
    values.update(updates)
    return resource_manager.Snapshot(**values)


def test_persisted_settings_survive_reload_and_clamp(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=True)
    reloaded = resource_manager.load_settings()
    assert reloaded.enabled is True
    assert reloaded.cpu_soft_percent == 70

    resource_manager.save_settings({"cpu_soft_percent": 500, "pressure_percent": -5,
                                    "min_available_mb": 1, "max_heavy_jobs": 99})
    clamped = resource_manager.load_settings()
    assert clamped.cpu_soft_percent == 99.0
    assert clamped.pressure_percent == 5.0
    assert clamped.min_available_mb == 256
    assert clamped.max_heavy_jobs == 8
    saved = json.loads((tmp_path / "resource-manager.json").read_text())
    assert saved["enabled"] is True and saved["updated_at"]


def test_disabled_governor_does_not_block(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=False)
    blocked = snapshot(cpu_percent=99.0, memory_pressure=95.0,
                       available_mb=128.0, active_heavy_jobs=4)
    allowed, reasons, _current, _settings = resource_manager.can_start_heavy(snapshot=blocked)
    assert allowed is True and reasons == []


def test_admission_reports_every_soft_limit(monkeypatch, tmp_path):
    settings = configure(monkeypatch, tmp_path, enabled=True)
    blocked = snapshot(cpu_percent=88.0, cpu_pressure=90.0, memory_pressure=10.0,
                       available_mb=1024.0, active_heavy_jobs=1)
    reasons = resource_manager.admission_reasons(blocked, settings)
    joined = " | ".join(reasons)
    assert "heavy limit" in joined
    assert "CPU 88%" in joined
    assert "pressure 90%" in joined
    assert "RAM available 1024 MB" in joined

    healthy = snapshot(cpu_percent=20.0, available_mb=6000.0)
    assert resource_manager.admission_reasons(healthy, settings) == []


def test_wait_records_and_releases_active_job(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=True)
    monkeypatch.setattr(resource_manager, "sample", lambda: snapshot())
    assert resource_manager.wait_for_capacity("job-a") is True
    assert resource_manager.active_heavy_jobs() == 1
    resource_manager.release_capacity("job-a")
    assert resource_manager.active_heavy_jobs() == 0


def test_wait_resumes_as_soon_as_pressure_clears(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=True)
    samples = iter([snapshot(available_mb=512.0), snapshot(available_mb=6000.0)])
    monkeypatch.setattr(resource_manager, "sample", lambda: next(samples))
    monkeypatch.setattr(resource_manager.time, "sleep", lambda _seconds: None)
    waits = []
    assert resource_manager.wait_for_capacity(
        "job-b", on_wait=lambda snap, reasons, waited: waits.append(list(reasons))
    ) is True
    assert waits and "RAM available" in waits[0][0]
    resource_manager.release_capacity("job-b")


def test_wait_returns_false_when_job_is_cancelled(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=True)
    monkeypatch.setattr(resource_manager, "sample", lambda: snapshot(available_mb=256.0))
    assert resource_manager.wait_for_capacity("job-c", is_cancelled=lambda: True) is False
    assert resource_manager.active_heavy_jobs() == 0


def test_status_exposes_soft_contract(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path, enabled=True)
    monkeypatch.setattr(resource_manager, "sample", lambda: snapshot(available_mb=4000.0))
    payload = resource_manager.status()
    assert payload["version"] == 1
    assert payload["enabled"] is True
    assert payload["admission"]["soft"] is True
    assert payload["admission"]["never_terminates_active_jobs"] is True
    assert payload["limits"]["min_available_mb"] == 3072
