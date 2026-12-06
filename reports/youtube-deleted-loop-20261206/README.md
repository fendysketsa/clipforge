# Repeated deleted YouTube editor — 6 December 2026

The screenshot URL identifies `ooch-kVoZUE`, upload record
`027d49235bee415cbd737a0b7ff6a94a`. The current API record repeatedly alternates
between failed and queued verification. Its log contains repeated
`CRON_SCHEDULE_RECONCILE` entries followed by `VIDEO_STATUS_DELETED`, with
occasional title-field timeouts. The live attention API reported 41 observation
attempts during this inspection. The source file is absent.

The earlier reader pause did not stop the scheduler. The schedule reconciler
selected every failed future public record carrying an old schedule-reconcile
log, then queued it again even when the chosen time had not changed. Each new
attempt changed status/error and sometimes the future schedule, changing the
attention evidence revision and defeating the earlier reader pause.

## Source repair

- Schedule reconciliation excludes archived, claimed, released and
  Studio-deleted-ID records.
- Failed schedule edits receive only one additional automatic recovery. A
  persisted `schedule_recovery_attempted` flag survives restarts, log truncation
  and changed error messages.
- The verification worker refuses an already queued record with retained
  deleted-ID evidence before building or launching a browser command.
- The attention reader holds a record with that response without reopening
  the editor. This is a stop decision, not a new claim of remote deletion or
  permission to resubmit a file.

Validation: 344 backend regressions passed, including repeated scheduling,
durable retry budgets, queued deleted-ID guards, attention-reader holds, existing
YouTube uploads and submission reconciliation. Python compilation and
`git diff --check` passed. Replaying the exact saved live record through the
new reader policy produces `hold`, preserves 41 attempts and sets no next check.

## Live state and approval limit

The full failed record is preserved in `upload-before.json`, with attention
state in `attention-before.json`. The attempted removal of this single terminal
record through the existing DELETE API was rejected by automatic approval
review before execution. The reviewer considered this deletion of persistent
upload data under `backend/data` and required explicit user authorization for
the exact record. No deletion, remote action, or workaround was performed.

The proposed immediate action is only to remove the terminal failed local
record `027d49235bee415cbd737a0b7ff6a94a` from ClipForge's active upload registry,
after rechecking its status and saved identity. Its report archive remains.
No remote video, source file, other job or browser identity would be changed.
This action remains pending explicit approval.

Source changes also require the standard deployment sequence; the current
session cannot authenticate sudo. Run the commands in order, continuing only
after each succeeds:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

Verify service health, source/runtime release fingerprints, a held or explicitly
removed affected record, and no renewed navigation to the deleted editor
across scheduler ticks. This report does not assert that the source repair has
been deployed or that the live loop has stopped. Buildx usage remains unmeasured.
