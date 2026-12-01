# Upload backlog recovery — 1 December 2026

The operator explicitly requested repair and automatic upload of the accumulated
queue. Existing Private intake was expanded only to the identified completed
Short jobs, the already active Short, and four native one-shot repair jobs.
`follow_completed_jobs` remains false. Publication review holds and operator
settings were preserved. Existing upload records are reconciled before submission.

## Cover repair

Screenshot job: `4a5abe8d40c44676b4a9d083f23a4795`.

The legacy sidecar described a rendered-frame fallback, but frame QC requested
exposure review. Therefore the old cover preflight rejected it. The repair embeds
the existing selected artwork in the first second of the actual MP4. It does not
invent a QC pass or change the human review checkbox. Video frame count is 1145,
duration is 38.166667 seconds, and decoded audio is identical to the original.
Full FFmpeg decode passed. The source job URL remains unchanged.

`cover-repair.json` records SHA-256 hashes and the unchanged original backup
directory. The original directory remains in `backend/outputs/.cover-original-*`.
Both upload platforms read the repaired file's actual hash before reservation.
The normal renderer now installs a real embedded cover after thumbnail generation
when it would otherwise emit this legacy fallback. That source change requires a
normal rebuild; repairing this existing completed output did not require a restart.

## Upload and repair evidence

- `automatic-upload-policy-before.json` and `automatic-upload-policy-after.json`:
  bounded Private intake scope, with original settings retained.
- `target-upload-submissions.json`: same-identity reconciliation results for the
  screenshot clip, YouTube Private and TikTok Only you.
- `repair-requests.json`: four native bounded repairs using only each rendered
  clip. Original files were backed up locally; public review requirements remain.
- `verification.json`: latest confirmed remote IDs and current pending states.

The screenshot's old social copy included an unsupported assertion. The TikTok
request supplies a source-grounded description. YouTube regenerates its own
metadata; its resulting description was checked against the exact transcript.

## Validation and deployment

153 focused tests passed: 30 cover/thumbnail/operator tests, 38 YouTube gate
regressions, and all 85 TikTok upload tests. Python compilation and diff whitespace
checks passed. Audio identity, actual poster frames, duration, full decoding, and
unchanged independent review fields were checked on the real screenshot output.

The required deployment command was attempted:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

It could not start because sudo requires the server password. The running upload
services and existing durable operator continue processing the submitted files.
Do not report the renderer source change as deployed until a standard rebuild
and running-release verification succeed.
