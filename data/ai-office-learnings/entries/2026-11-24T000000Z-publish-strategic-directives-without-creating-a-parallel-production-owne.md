---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Publish strategic directives without creating a parallel production owner.
---

## Rule

Publish strategic directives without creating a parallel production owner.

## Trigger surface

Extending the digital leader or adding a new coordinator capability.

## Incident

24 Nov 2026 — directives were added as read-only guidance; workers keep QC and publishing ownership.

## Enforcement

backend/tests/test_ai_office_director.py::test_coordinator_publishes_director_without_new_tasks
