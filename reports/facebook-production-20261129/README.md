# Facebook Studio: automatic semantic production

Implemented in source on 29 November 2026. Deployment is **not activated**.

New topic-series cron reservations select a supported topic automatically and
record `production_version=1`. The planner classifies its purpose, chooses a
story/explanation/tutorial/promotion structure, and produces a bounded four-scene
JSON contract. Character IDs, clothing, hair and accessories remain fixed. Actor
and object positions must connect across scene boundaries; overlapping actors,
unsupported actions and props below hand level are rejected before rendering.

The installed Motlab engine animates actors and objects directly as 2D vectors.
It does not generate raster keyframes, 3D animation or lip synchronization. Topics
requiring an unavailable engine or additional factual source evidence are
excluded from automatic selection. Existing explicitly selected series remain
unchanged.

There is at most one planning correction and one visual repair. When an
executable storyboard is valid but its narration is not, the correction rewrites
only narration using that storyboard. Narration timing comes from actual TTS.
Four scene MP4s are cached with renderer/data/media hashes; an eligible repair
changes only the identified scene cameras or actor motions, preserving narration,
character Bible and boundary states. Upload requires the existing independent
QC decision plus explicit checks of topic, meaning, identity, motion, continuity,
audio/visual synchronization and visual quality. No numeric quality score is
fabricated.

Outputs include MP4, SRT, thumbnail, source plan, measured storyboard JSON, asset
inventory and the hash-bound QC report. An uncertain Story submission retains its
remote identity and holds the Story lane; independent Reel slots may proceed.
Operator settings, publication holds, upload ledger and old checkpoints are not
migrated or reset. The existing schedule remains 13 weekly Reels and seven Stories
in Asia/Jakarta.

Verification evidence:

- `regression.xml`: 326 passing Facebook, QC and deployment regression tests.
- `render-check/verified.json`: actual 12-second, 1080x1920, 30 FPS Motlab visual
  fixture; four scenes rendered, concatenated and decoded successfully. This is
  a silent renderer test, not a publication-approved video.
- `full-example/facebook_original.auto-qc.json`: prototype from real model
  output and real neural narration. Its full MP4 encoded at 26.167 seconds, but
  inspection found overlapping actors and a low prop. The new deterministic
  preflight rejects that plan. This prototype is not approved for publication.
  Its rejected MP4, audio, screenshots and scene caches were removed; the QC
  receipt, source identity and cleanup receipt remain.
- A first independent provider audit exceeded the 240-second test limit; it did
  not grant upload permission. No prototype was submitted to Facebook.
- `live-status.json`: the existing scheduler was enabled and running, while
  `production_engine` was absent from the running API. One existing Story
  remained `needs_review`; no remote state was changed.

The normal image manifest includes the new Python module and changed renderer
files automatically. Startup readiness now requires the production capability
from the Facebook API. No separate installation or activation script is needed.

The required deployment command was attempted and failed because sudo required
an interactive password. Docker access without sudo was also denied. Activation
and end-to-end production/publication of the new cron lane remain unverified.

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

After that standard deployment succeeds, verify service health, the source
manifest, `/api/facebook/config` production capabilities, and
`/api/facebook/autopilot` worker state before claiming activation. A successful
build or these source tests alone is not deployment success.
