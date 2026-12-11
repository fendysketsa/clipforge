---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Exclude recovery_status=skipped from the story_blocked gate.
---

## Rule

Exclude recovery_status=skipped from the story_blocked gate.

## Trigger surface

Planning a new Story while an expired, never-dispatched Story remains in the ledger.

## Incident

24 Nov 2026 — a skipped terminal Story kept its message, so every later Story slot was blocked.

## Enforcement

backend/tests/test_facebook_recovery.py::test_skipped_expired_story_does_not_block_future_story_slot
