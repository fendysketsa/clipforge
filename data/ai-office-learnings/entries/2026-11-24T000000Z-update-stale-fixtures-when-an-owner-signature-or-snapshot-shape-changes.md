---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Update stale fixtures when an owner signature or snapshot shape changes.
---

## Rule

Update stale fixtures when an owner signature or snapshot shape changes.

## Trigger surface

Changing request_original, office_snapshot keys, module lists or rendered UI text.

## Incident

24 Nov 2026 — 13 full-suite failures came from fixtures, not production behaviour.

## Enforcement

backend/.venv/bin/python -m pytest tests -q (full suite must stay green)
