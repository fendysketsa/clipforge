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

## Redeploy 15 December 2026 18:30 UTC: eighteen-shot film

The source changed again after the film rework (`pocong_film_worker.py`, the
MakeHuman female target and its provenance), so the standard deployment was run
again. The build itself finished (`4361.5s`, both images built), but the
first `up` aborted while starting the dependencies:

```
✘ Container fendy-clipper-backend  Error dependency backend failed to start
dependency failed to start: container fendy-clipper-backend has no healthcheck configured
```

The freshly created backend container had in fact the healthcheck from
`docker-compose.yml` (`python /app/deployment_runtime.py health`, verified with
`docker inspect`). The failure is the known Compose race where the dependent
services are evaluated while the recreated backend container is still in
`created` state, so its health status does not exist yet. Re-running the same
`up` without `--build` completed the start:

```
sudo docker-compose --env-file .env up -d backend frontend telegram-bot
```

No image needed to be rebuilt for that. `verify_deploy.py` then reported all 15
checks passed (`deployment-verification.json`): three containers healthy with
zero restarts, backend = telegram-bot = `77c3288449a5…`, image matches host
source, frontend `ui_verified`, interlock `contained_by_upload_hold`, YouTube
hold until 2027-03-12, Facebook scheduler running, cron disabled, persisted
directories unchanged, cache cleanup exit 0. `docker buildx du` reports
26.49 GB reclaimable.

Lesson for the runbook: when `up --build --force-recreate` ends with
"no healthcheck configured" right after a recreate, do not rebuild; just repeat
the same `up` once the new container exists.

## Deploy 15 December 2026 20:05 local: Facebook film timeline fix

`backend/facebook_film.py` rejected a plan whose closing beat was rounded up
to a whole second while the narration was 27.976 s long (commit `9db59b4`).
The standard deployment command was run again; `COMPOSE_EXIT=0`,
`RESULT=0` at 20:05 local, cache cleanup exited 0.

Verified over HTTP without root access:

- `/api/health` 200, frontend 200 with `ui_verified=true`.
- Channel safety: `risk=contained_by_upload_hold`, `upload_paused=true`,
  hold review 2027-03-12.

Not verified in this run: `release_id` equality across backend, telegram-bot
and the image manifest, and container restart counts, because those need
`docker exec` as root. `reports/deploy-20261215/verify_deploy.py` repeats all
15 checks when sudo is available.
