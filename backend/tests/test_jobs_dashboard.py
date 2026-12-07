import api


def test_dashboard_excludes_facebook_before_job_enrichment(monkeypatch):
    requests = (
        ("short", "standard", "2026-12-07T03:10:00+00:00"),
        ("facebook", "facebook", "2026-12-07T03:20:00+00:00"),
        ("long", "standard", "2026-12-07T03:30:00+00:00"),
    )
    for job_id, platform, created in requests:
        api.jobs[job_id] = api.ClipJob(
            id=job_id, status="queued", created_at=created, updated_at=created,
            request=api.ClipJobRequest(target_platform=platform),
        )
    enriched_ids = []

    def enrich(job):
        enriched_ids.append(job.id)
        return job

    monkeypatch.setattr(api, "enrich_job_for_display", enrich)
    dashboard = api.list_jobs(dashboard=True)
    assert [job.id for job in dashboard] == ["long", "short"]
    assert "facebook" not in enriched_ids

    all_jobs = api.list_jobs()
    assert [job.id for job in all_jobs] == ["long", "facebook", "short"]
