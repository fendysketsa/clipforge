---
recorded: 2026-11-24T000000Z
incident_date: 2026-11-24
rule: A skill may read evidence but must never invent QC approval or remote publication.
---

## Rule

A skill may read evidence but must never invent QC approval or remote publication.

## Trigger surface

Implementing or calling any /yt-* content skill.

## Incident

24 Nov 2026 — yt-audit returns hold unless every required proof is supplied by the caller.

## Enforcement

backend/tests/test_yt_skills.py::test_edit_retention_chapters_and_audit_are_bounded_and_do_not_fabricate
