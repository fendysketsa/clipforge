# TikTok draft identity recovery — 6 December 2026

The screenshot matches upload `7398373fce8944c9b8807bccc92871b8`, a reviewed
Short from job `72135acc332447f98004fb1b75a7c847`. The live API confirms its
failure: Studio restored a draft whose filename could not be matched to this
job. The UI offered retry, but the backend classified this failure as ineligible
and returned the generic recovery rejection shown in the screenshot.

The source file still exists and its SHA-256 matches the upload record. There
are no related attempts in the live TikTok records and this attempt has neither
submission-started nor submission-accepted evidence. These are local record
checks, not independent proof of remote absence. See `evidence.json`.

## Repair

File identity now also checks the native input's complete filename and exact
visible filename attributes, accommodating truncated display names. A selected
different file overrides matching text. Partial filename prefixes do not match.
This display truncation is a tested failure mode, not an independently observed
explanation for the particular restored remote draft.

The retry endpoint handles this exact failure with one explicit draft-only
recovery, using the same record, approved caption, privacy, account and source
digest. It consumes one remaining retry and preserves review, rights, archive,
session, duplicate and possible-Post gates. The worker must verify the same file
before proceeding. It cannot transfer a fresh file or discard another draft.
This recovery is restricted to Shorts.

If recovery still cannot match the draft, the results card directs the operator
to the TikTok editor and disables further upload retries. A ready editor alone
does not authorize using that editor's file.

## Validation and activation

- 233 backend regression tests passed, including draft-only recovery, duplicate
  attempts, retry budgets, review, rights, source integrity and session guards.
- 43 native Chromium browser tests passed, including truncated filenames,
  conflicting selected files, exact visible labels, privacy and Post checks.
- Frontend retry tests, TypeScript checking and `git diff --check` passed.
- Two pre-existing cron test fixtures were updated to mock the background-tab
  factory now used by the worker, while prohibiting foreground page creation.
- Live backend `/api/health` returned `ok`; the affected upload remains failed.
- No runtime records, remote drafts, posts or privacy settings were changed.

Activation is pending. Docker access is denied for this user and elevated
`sudo -n docker ps` returns `sudo: a password is required`. No build-cache prune,
rebuild or image cleanup was performed. Tests do not prove runtime activation
or successful upload recovery.

Run the prescribed deployment sequence in an authenticated operator terminal,
proceeding only after each command succeeds:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

Afterward verify service health, matching source/runtime release fingerprints,
frontend asset readiness and the affected upload record. Its explicit recovery
button can then request the bounded draft-only attempt. Successful recovery
requires a verified remote result; queuing an attempt alone is insufficient.
Remaining buildx usage has not been measured because Docker access is blocked.
