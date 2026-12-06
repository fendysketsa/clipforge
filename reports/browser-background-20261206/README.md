# Repeated Studio error tabs and desktop focus

Activation update: `runtime-verification.json` confirms the deployed backend,
Telegram bot and fresh backend health record match the patched source release
`72bf6c89b7ce6d2f9ec4f0b7e2eb3af4ac59d40a1e66460f93137411f0dc6482`.
The old reader is held with `remote_check_paused: true`, 27 attempts and no next
check scheduled. Chrome has two existing page tabs and no old error tab. The
frontend and all 12 initial JS/CSS assets responded successfully. No tab was
opened during this activation check. This supersedes the pending-activation
status below, which describes the initial source-repair stage.

The screenshot's exact video ID, `ooch-kVoZUE`, matches failed upload
`027d49235bee415cbd737a0b7ff6a94a` from 25 November. The live attention API
reported 27 remote-reader attempts. Its retained uploader log already contains
`VIDEO_STATUS_DELETED`; this task does not independently assert remote deletion.
The attention reader kept navigating to that ID's broken edit page, timing out
on its absent title field and scheduling another attempt indefinitely.

The reader and other automated social tasks used `context.new_page()`. Focus
emulation applied afterward kept pages responsive but could not undo the tab's
initial activation. `new_background_page()` now uses Chromium's
`Target.createTarget` with `background: true`, preserves the authenticated
browser context and matches the exact returned target ID. It never falls back
to foreground creation and never reuses or closes an unrelated operator tab.
Automatic YouTube, TikTok and Facebook paths use this shared helper. Explicit
operator login still permits the existing foreground login interaction.

Three consecutive technical reader failures pause remote observation. Existing
reader-error counters migrate without resetting their history. An explicit
check can resume observation; publication holds, duplicate protection and total
attempt history remain intact. Error pages, timeouts and invalid reader replies
do not become completed unknown observations, archival evidence or permission
to upload again. A changed record revision starts a fresh error streak.

Validation: 633 selected upload, shared-browser, Facebook and deployment tests
passed; 132 backend Python files compiled using the image build's syntax gate.
The shared helper was also exercised against the real authenticated Chrome with
one temporary blank tab: it began hidden, the operator tabs' focus/visibility
did not change before/during/after the test, and only that diagnostic tab was
closed. No remote upload, post, privacy change or publication was performed.
This confirms tab behavior for the diagnostic, not every future upload outcome.

Activation is pending the standard Compose rebuild because sudo requires a
password in this agent session. Source changes are not yet installed in the
running backend/bot image. Preserve the already-working builder and persisted
data; run commands in order, proceeding only after each succeeds:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

Afterward verify matching backend/bot release IDs and a fresh successful backend
health record. The stale attention item should show `held` with
`remote_check_paused: true` if its existing failure receipt still matches the
record revision. Verify runtime behavior before claiming permanent activation.

See `verification.json` for release fingerprints and verification results.
Protocol reference: [Chromium Target.createTarget](https://chromedevtools.github.io/devtools-protocol/tot/Target/#method-createTarget).
