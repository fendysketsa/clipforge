---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Pass an ordered recent-style sequence to choose_topic, never a set.
---

## Rule

Pass an ordered recent-style sequence to choose_topic, never a set.

## Trigger surface

Scheduling Facebook topic stories or requesting series=topik without a topic.

## Incident

24 Nov 2026 — a set reached recent_styles[-3:], raising TypeError; topic stories never ran and /api/facebook/originals returned 500.

## Enforcement

backend/tests/test_facebook_recovery.py::test_topic_series_request_accepts_recent_styles_without_type_error
