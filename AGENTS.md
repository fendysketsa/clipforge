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

After the build/export has finished and the services are healthy, reclaim
unused Docker build data and dangling images, then report the remaining
buildx and filesystem usage:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker image prune -f
sudo docker buildx du
df -h .
```

The same standard command automatically runs `deployment-cache-cleanup` after
backend and frontend are healthy, before starting telegram-bot. It reclaims
`.build-cache` from the mounted deployment directory only while disk space is
tight: the cache is kept when at least 60 GB is free
(`CLIPFORGE_BUILD_CACHE_MIN_FREE_GB` overrides that margin) and removed below
it. Keeping it is what makes a rebuild fast; a changed Dockerfile or dependency
still invalidates the matching layers on its own, so a warm cache never blocks a
new install. Do not delete this cache while a build/export is running.

Run one deployment at a time. Two overlapping `up --build` invocations share
`.build-cache` with `reset=true`: each resets the directory the other is
exporting into, which aborts the build with `failed to lock cache store for
export` before any container is recreated. The cache export now carries
`ignore-error=true` so a lost cache refresh never fails a deployment, but the
build itself still must not be run twice in parallel.

If `up` ends with `container fendy-clipper-backend has no healthcheck configured`
right after a recreate, the images are already built and the container does have
its healthcheck; Compose evaluated the dependants while the new container was
still in `created` state. Repeat the same `up` without `--build` instead of
rebuilding.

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

# Housekeeping

After every rebuild and maintenance pass, check for leftover generated files
and empty directories in the ClipForge workspace. Use the runtime cache
preview at `/api/runtime/cache` to identify eligible cache files. Remove only
artifacts with no dependency in current code, jobs, retry/QC state, upload
records, or production deliveries.
Terminal render output can be removed once recovery is exhausted, no job or
platform still needs the files, and there is no publication hold. Keep the
job and upload records. Do not treat a failed status or an old timestamp alone
as proof that an artifact is unused.

Remove empty generated folders with `rmdir` so newly written files cannot be
deleted by the cleanup. Preserve service mount points, shared asset roots,
production trees, and persistent runtime directories even when empty. Never
remove active render assets, browser profiles, model caches, operator settings,
publication holds, or assets for supported features. Apply the Docker cache
rules above and verify what remains before reporting storage reclaimed.
