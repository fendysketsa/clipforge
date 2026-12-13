# Deployment

The user requires this exact standard deployment command for this repository:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Before rebuilding, clean leftover build cache:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
```

After rebuilding, remove dangling images and report the remaining buildx disk usage:

```bash
sudo docker image prune -f
sudo docker buildx du
```

The same standard command automatically runs `deployment-cache-cleanup` after
backend and frontend are healthy, before starting telegram-bot. It executes
`rm -rf -- /www/wwwroot/clipper/clipforge/.build-cache` against the mounted
deployment directory. Do not delete this cache while a build/export is running.

Do not run `docker system prune --volumes` or delete `backend/data`,
`backend/outputs`, or `backend/uploads`: browser profiles (remote upload
identity), publication holds, operator settings, and local model caches live
there and must survive a rebuild. Only build cache and dangling images are
safe to reclaim by default.

Integrate feature installation, source verification and readiness checks into
the normal Dockerfiles, Compose configuration and service startup. Do not
require or recommend a separate activation script or a different deployment
command. Preserve persisted operator settings, publication holds and remote
upload identity across rebuilds. Verify the running services before claiming
deployment success; a build or a prepared command alone is not activation.
