---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: Fingerprint every runtime scene module before calling an image source-verified.
---

## Rule

Fingerprint every runtime scene module before calling an image source-verified.

## Trigger surface

Adding a Motlab .mjs used by render or startup verification.

## Incident

24 Nov 2026 — story-scene.mjs affected rendering but was absent from the deployment manifest.

## Enforcement

backend/tests/test_compose_deployment.py::test_image_manifest_covers_bot_backend_and_renderer
