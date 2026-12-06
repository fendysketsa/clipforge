# Failed History production recovery — 6 December 2026

Activation update, 7 December: `runtime-verification-20261207.json` confirms
backend, bot and fresh health records match current source release
`b1d7c478759c909bdc18aaf118674e646f0224fc1955edf966636628ca0a09a8`.
The served frontend matches source and all 12 initial assets load. All seven
original failed IDs were reserved once; six are waiting and one Long is
rendering part five of eight. Its first four completed parts contain readable
video and audio. No production job is currently failed, but the seven recoveries
are not complete. Cron has been restored to its original enabled state, and a
subsequent scheduler tick has no error. The old YouTube item remains held with
no next check and no deleted-editor tab. TikTok Samsul remains unresolved.
These observations supersede the pending-activation/pause status below.

Seven failed production jobs were audited: four Shorts and three Longs. All
seven have the same native FFmpeg failure, `Parsed_drawbox_*: Position, size or
thickness out of range`. A progress rectangle used `iw*t/duration` in drawbox
geometry. FFmpeg's `t` there is the box thickness, not timeline time; with
`t=fill`, the expression makes the geometry invalid and produces no video.

The same defect also existed in moving border tracers, particles, and several
topic-specific meters. Those time-dependent rectangles now use small generated
RGBA layers, frame-evaluated alpha masks, and native overlay positioning. Actual
FFmpeg tests verify increasing progress width, complete timelines in portrait
and landscape, and the production animation variants.

## Recovery and preservation

The normal backend startup now recognizes this exact legacy failure and
reserves one recovery on each original job. It does not create replacement
history cards. The persisted `render_filter_recovery_attempted` flag prevents
unbounded retries across restarts. Source URLs, cached media and transcripts,
original requests, rights requirements, and all three Long publication-review
holds are preserved. Jobs with upload records, artifacts already registered as
clips, active/completed recovery children, active workers, or unrelated errors
are excluded. Normal worker lanes and resource management still apply.

Four Short workspaces retain their sources and transcripts. The previous
failure cleanup removed the three Long workspaces, so their recovery will need
to retrieve the original sources again. No claim of successful retrieval or
completed production is made in advance. `recovery-plan.json` replays all seven
live failures against the new startup policy without modifying runtime state.

The standard backend readiness check now executes both portrait and landscape
progress graphs and requires complete video frames. No separate activation
script, paid service or changed deployment command is needed.

## Verified work

- 277 focused renderer, startup-recovery, caption, cron and Compose tests pass.
- Native FFmpeg tests cover animated geometry and timeline preservation.
- Python compilation and `git diff --check` pass.
- A full cached-source render produced a readable 1080×1920 H.264/AAC MP4,
  28.64 seconds including its authored extension, with nine dynamic caption
  cues. This is a technical diagnostic artifact in `render-proof`, not an
  adopted production result or upload authorization. Its visual QC remains
  `review_required` for exposure/framing.
- The first diagnostic run accidentally read transcript metadata instead of
  transcript contents. It was replaced by the corrected captioned render.
- A broader api-budget run stalled and was stopped; it is not counted as a
  successful regression run.
- TikTok Samsul upload `7398373fce8944c9b8807bccc92871b8` was explicitly retried
  through its guarded API. It consumed one retry in draft-only mode. The draft
  still could not be matched; no transfer or Post occurred and it remains held.

## Current operational limit

The running backend still has the earlier release, so production render
recovery is not active. Sudo authentication is unavailable to this agent.

While the old worker was running, the seventh identical failure appeared. New
cron intake was then temporarily paused through the normal schedule API, with
its previous enabled state saved in `cron-state-before.json`. Active work was
not cancelled. **Restore cron to enabled only after the repaired release is
verified running.** Daily targets and publication settings were not changed.

The operator was asked to run the standard sequence, proceeding only when each
command succeeds:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

After activation, verify matching source/backend/bot release IDs and fresh
health; confirm that each original failed ID was reserved once, then observe
actual render results and their QC. Restore the saved cron state after readiness
is proven. Queued work is not completed production. Preserve ambiguous TikTok
drafts and prior remote IDs; this repair does not authorize discarding them.

No jobs, upload records, source media, browser profiles, or publication holds
were deleted in this task. Buildx usage has not been measured by this session.
