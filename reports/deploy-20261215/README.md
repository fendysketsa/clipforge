# Deployment 15 December 2026 — channel hold interlock

## Why this rebuild happened

The image serving the stack was built at 11:49 local from source release `49373b63…`, while the host source fingerprint was `fb502a4e…`. Commit `11c154b` (upload-hold interlock, publication gate, operator status card) existed only in the working tree, so the running stack did not contain it. Rebuild was required, not optional.

## The failure that was fixed along the way

The first two attempts aborted at the cache-export step of the build:

```
ERROR [frontend] exporting cache to client directory
error writing layer blob: failed to lock cache store for export:
open .build-cache/frontend/cache.lock: no such file or directory
COMPOSE_EXIT=1
```

Two `up --build` invocations were running at the same time. Both write the same `.build-cache` directory and both use `reset=true`, so each build deleted the directory the other was exporting into. The images themselves were built and imported successfully; only the cache refresh failed, and Compose treats that as a failed build, so no container was recreated.

Fixes:

- `docker-compose.yml`: both `cache_to` entries now carry `ignore-error=true`, so a lost cache refresh can no longer fail a deployment. Verified against buildx 0.38.0, and the last build shows the cache export error followed by a successful `Built` for both images.
- `AGENTS.md`: one deployment at a time, with the reason spelled out.
- The wrapper used here stopped claiming success regardless of exit code and now writes `COMPOSE_EXIT`/`RESULT`.

## Final run

`sudo docker builder prune -f`, `sudo docker buildx prune --all -f`, then the standard
`sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot`,
then `sudo docker image prune -f` and `sudo docker buildx du` (26.54 GB reclaimable reported).
Started 14:40:34, `COMPOSE_EXIT=0` at 15:30:15 local. The build was cold because the previous attempts left no cache; a normal cached rebuild is much shorter.

## Verification (`deployment-verification.json`)

All 15 checks passed:

| Check | Observed |
|---|---|
| Containers | backend, frontend, telegram-bot all `healthy`, `restarts=0` |
| Image matches host source | no mismatched file in the backend manifest |
| Release id | backend = telegram-bot = `2d5f9f1fee5681d48496b481a2f7ba9a7b40e6fb74a7f6fa9b779558245ac970` |
| Frontend | release verified, `ui_verified=true`, no mismatched source |
| Interlock live | `risk=contained_by_upload_hold`, `upload_paused=true`, hold until `2027-03-12`, `resume_blocked_reason` present ("sisa 82 hari") |
| YouTube hold | `paused=true`, `automatic_resume=false`, unchanged |
| Facebook | scheduler running, session verified, identity hash unchanged |
| YouTube cron | still disabled |
| Persisted state | `data`, `outputs`, `uploads` inodes unchanged, motion calibration unchanged |
| Cache cleanup | `deployment-cache-cleanup` exited `0`, `.build-cache` removed |

The demo delivery is also served correctly by the rebuilt backend:
`GET /outputs/pocong-simpul-terakhir/Simpul-Terakhir-2-menit.mp4` returns 200 with 76,445,670 bytes and SHA-256 `82b8277ef1b4f3348e9243f5cdfbce862f69182eae17582570b868f1d2d5cb67`, identical to the file on disk and to `delivery.json`.

Nothing was published. `publication_allowed=false` stays in force for the demo, the YouTube upload hold remains paused, and no FND publication or monetization approval is claimed.

## Files

- `build.log` — successful run; `build-1.log` — aborted run with the cache race.
- `verify_deploy.py` — read-only verifier (root-owned JSON files are read through `sudo`).
- `deployment-verification.json` — the evidence written by that verifier.
