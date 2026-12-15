# Channel hold interlock and operator status — 15 December 2026

## What was incomplete

The previous session left an unfinished change in the working tree: `channel_safety` gained an upload-hold reader and a resume interlock, `api.py` called it at the two upload-admission boundaries, and `tests/test_channel_strike_guard.py` described the behaviour. Nothing was committed, the image was never rebuilt, and two gaps were still open:

1. `youtube_private_publication.gate_reason()` still let the private-first publication worker start while the guard was off and a live strike was recorded — the same bypass the interlock exists to prevent.
2. The operator UI (`ChannelRecoveryStatus`) only knew `active`/`state`, so the new `risk`, `upload_paused`, `upload_hold` and `resume_blocked_reason` fields were invisible.

## What was finished here

- `youtube_private_publication.gate_reason()` now returns `channel_safety.upload_resume_block_reason()` after the operator pause check, so the automatic private publication path cannot resume without the strike guard.
- `frontend/app/_components/ChannelRecoveryStatus.tsx` shows the operator hold (paused until `review_on`, automatic-resume state) and the resume block reason, and names the exposed state instead of reporting "perlindungan tidak aktif".
- Three tests were added for the publication gate: the hold wins, an unguarded resume is refused with the exact fix text, and the block clears once the 90-day window closes.

Semantics kept unchanged on purpose: the persisted hold still fails closed in `youtube_upload_pause_reason()` (unreadable file blocks uploads), while the new `upload_hold()` reader only reports state. The hold pauses video uploads; community posts use their own gate (`strike_guard_active`/`emergency_stop_active`) and were left alone — that remains an operator decision, not a silent behaviour change.

## Verification

- `backend/.venv/bin/python -m pytest tests/test_channel_strike_guard.py tests/test_youtube_private_publication.py -q` → 39 passed.
- `frontend && npm run typecheck` → clean.
- No new dependency, model, service or activation script: the change is plain Python plus a React status card, so it flows through the existing Dockerfile, Compose and startup verification.

## Still required

The rebuild (`sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot`) must run before any of this is live; the running image is release `49373b63…` while the host source fingerprints `fb502a4e…`. Nothing here publishes to YouTube or Facebook: the hold stays paused and `publication_allowed=false` everywhere.
