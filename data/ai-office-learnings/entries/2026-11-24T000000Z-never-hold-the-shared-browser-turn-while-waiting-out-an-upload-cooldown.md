---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Never hold the shared browser turn while waiting out an upload cooldown.
---

## Rule

Never hold the shared browser turn while waiting out an upload cooldown.

## Trigger surface

Changing execute_social_upload cooldown or browser-turn ordering.

## Incident

24 Nov 2026 — the cooldown slept inside the turn, so other platforms could not upload.

## Enforcement

backend/tests/test_social_upload_spacing.py::test_cooldown_wait_releases_the_shared_browser_turn
