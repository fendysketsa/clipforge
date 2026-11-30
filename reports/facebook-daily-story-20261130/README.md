# Facebook: second daily Story lane + honest 5X analysis — 30 November 2026

Implemented in source on 30 November 2026. Deployment is **not activated**: Docker
requires the operator's sudo password and Docker access without sudo is denied on
this host.

## Why the "5X income" claim was rejected as a premise

The circulating claim ("Peningkatan pendapatan cerita hingga 5X", "bagikan Story
setiap hari", "3–5 Story original sehari") comes from creator posts and groups,
not from a general Meta policy page. Verified sources:

- Meta Help Center (`id-id.facebook.com/business/help/1049081556813520`): Reels
  must be at least 10 seconds, Stories at least 5 seconds, and watch time under
  5 seconds does not qualify.
- Meta, *Rewarding Original Creators on Facebook* (13 March 2026): original work
  gets more reach and monetization; minor edits, re-uploads, captions, borders or
  speed changes are deprioritized and can lead to demonetization.
- The audited account (`reports/facebook-monetization-20261115/`): estimated
  earnings US$0.00, 0 qualified views, 98% of views rejected for short watch
  duration, 91 total views over 28 days (-79%). A 5X multiplier on zero
  qualified views is still zero.

Conclusion: a limited Story bonus may exist for some accounts, but daily
uploading alone does not produce 5X income. No income is promised by this change.
The lane exists to improve consistent, original output; qualified views and
payout remain Facebook's decision.

## What changed

`backend/facebook_autopilot.py`:

- Added a second, optional daily Story slot at 21:30 WIB alongside the existing
  15:00 Story. Cadence is now 13 Reels + 14 Stories per week (27 unique slot
  keys). Monday–Sunday only; missed days never catch up.
- Configuration validation now carries `story_time`, `extra_story_enabled` and
  `extra_story_time` instead of discarding them. Invalid clocks and a gap under
  three hours raise `ValueError`, which holds publication rather than guessing.
- `weekly_stories` is derived from the toggle (14 on, 7 off), so the UI and
  `plan_note` never misreport the plan.
- `VERSION` stays at 1, so the existing deployment readiness gate is unchanged.
- Bonus-Reel priority still suppresses *both* Story lanes.

`backend/facebook_api.py`: `POST /api/facebook/autopilot` accepts
`extra_story_enabled` and `extra_story_time`; no new endpoint was added.

`backend/yt_skills.py`: removed the `slots[:20]` slice so the 21st daily slot is
visible, and populated `at` from `due_at`.

`docker-compose.yml` and all three env templates: added
`FACEBOOK_EXTRA_DAILY_STORY_ENABLED` and `FACEBOOK_EXTRA_DAILY_STORY_TIME` as
defaults only. Operator choices persisted in `backend/data/facebook_workspace.json`
still win across `--force-recreate`.

Frontend: `FacebookAutopilotPanel` exposes a "Cerita kedua harian" checkbox and
shows the derived weekly count.

## Why two slots, not more

The scheduler enforces three hours between any two uploads and one active run
globally. Reels are due at 11:30 and 18:30, Stories at 15:00 and 21:30, so each
publication clears the spacing window before the next one. More slots per day
would only queue up and publish late. A held `qc_wait`/`needs_review` Story still
holds the Story kind; unresolved Story submissions are never replayed.

## Verification performed

- `backend/.venv/bin/python -m pytest -q`: **3825 passed**, 51 warnings.
- `frontend`: `npm run typecheck` passed; `npm run build` passed (Next.js 16.2.9).
- Source diff reviewed; no version/capability bump, no ledger migration.

## Required activation (operator)

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Then verify, not just build:

1. `curl -s localhost/api/facebook/config` — `autopilot_version: 1`,
   `production_engine.version: 1`.
2. `curl -s localhost/api/facebook/autopilot` — `scheduler_running: true`,
   `config.extra_story_enabled: true`, `config.weekly_stories: 14`.
3. Confirm `next_slot` alternates reel/story across the day in Asia/Jakarta.
4. Keep the existing QC gate: no Story is published until independent QC passes.
