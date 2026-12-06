# Backend readiness failure — 6 December 2026

The supplied deployment log shows successful backend/frontend image builds,
exports and imports. Compose then stops because the backend is unhealthy.
Frontend and Telegram bot depend on that readiness result.

The actual backend API responds successfully. Its Facebook configuration
returns `activity_version: 2`, as defined by `facebook_activity.VERSION`.
The image's healthcheck still requires version 1, causing the misleading
`Facebook workspace or duration policy is stale` error.

`backend/deployment_runtime.py` now imports the same authoritative version
as the API and reports an explicit activity-contract mismatch. All remaining
readiness checks stay enforced. Regression coverage exercises the actual API
route without opening a Facebook browser and rejects missing, older and newer
incompatible versions.

Validation: 77 deployment/Facebook tests passed. The corrected full backend
contract also passed against the running API without modifying its responses,
settings or health records. See `verification.json` for versions, release IDs
and timestamps. A stale earlier health record does not prove the new release
healthy.

Activation remains pending: the running image still contains the old checker;
the agent cannot authenticate sudo. Dockerfiles and dependency manifests were
not changed by this repair. Keep the working isolated builder and run each
command below in order, proceeding only after success:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
sudo docker-compose --env-file .env ps backend frontend telegram-bot
```

Verify all three running services and matching current release records before
claiming activation. Build caches may be reused where available; elapsed build
time is not guaranteed. Do not delete persistent data, uploads, outputs, browser
profiles, model caches, publication holds or operator settings.
