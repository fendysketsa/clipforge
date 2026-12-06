# Docker image-export failure — 6 December 2026

Update at 14:38 WIB: the operator's latest build log confirms both images
were exported and loaded successfully with the isolated builder. The export
failure is superseded by a separate backend readiness failure: Facebook
activity API version 2 was checked against a hard-coded version 1. The source
fix and 77 regression tests pass; activation still requires the standard
rebuild. See [readiness verification](../backend-health-facebook-v2-20261206/verification.json).
Sudo authentication remains unavailable to this agent.

The diagnosis and builder setup below document the earlier export incident;
do not recreate a working builder to resolve the new readiness failure.

## Evidence

The supplied build passed its Dockerfile RUN checks through stage 21/21.
The failed operation was image export, not one of those application checks.
Host Docker journal at 11:02:19 WIB records:

1. `failed to remove mount temp dir` for
   `/tmp/containerd-mount1028566163`, `device or resource busy`.
2. The overlay differ could not finish/unmount the compressed diff.
3. At 11:02:20, fallback export failed with the supplied ingest-writer ref
   `moby/1/k1mbi1k19rlt8j4zmzo07u5c8` locked for approximately 4m23s.

The later journal at 11:25:35 records `context canceled` while exporting a
CUDA library layer. That is not evidence of a successful retry.

Versions read from installed executables:

- Docker Engine executable: 29.7.2.
- containerd executable: 2.3.4.
- Compose: 5.7.0.
- Buildx plugin: 0.38.0.
- `.env` already has `COMPOSE_PARALLEL_LIMIT=1`.
- Backend and frontend each have a readable local OCI cache index. The
  Telegram bot already shares the backend image without a duplicate build.
- Disk had approximately 162 GiB available and RAM approximately 4.2 GiB
  available at inspection. Disk exhaustion was not observed.

The installed version findings supersede older December 2 notes that still
described Compose 5.5 / Buildx 0.36 as installed. Updating those plugins alone
is not a demonstrated repair for this incident.

No live compose/buildx build client was observed at the process inspection.
BuildKit daemon state could not be queried because sudo required a password.
No mount unmount, daemon restart, cache prune or application restart was run.

## Prepared recovery

Use a dedicated `docker-container` builder to avoid the failing embedded
Docker builder's overlay-diff/export path. This is a supported alternative
BuildKit backend, not a guarantee that all host export problems are repaired.
`default-load=true` is necessary so the built image reaches the Docker image
store used by the existing Compose services.

The checked-in `deploy/buildkitd.toml` enables only the OCI worker and limits
its execution parallelism to one. It does not enable insecure entitlements,
change the host kernel or Docker storage driver, or touch application data.

Run the following **once**, from the repository root and after the current
build has exited. First inspect the current builder selection so it can be
restored if needed:

```bash
sudo docker buildx ls
sudo docker buildx create \
  --name clipforge-export \
  --driver docker-container \
  --driver-opt default-load=true,memory=6g,memory-swap=8g,cpu-period=100000,cpu-quota=200000 \
  --buildkitd-config "$PWD/deploy/buildkitd.toml" \
  --use --bootstrap
sudo docker buildx inspect clipforge-export
```

If the builder name already exists, inspect it first. Reuse it with
`sudo docker buildx use clipforge-export` only after confirming that its
driver/options/configuration match; do not delete an existing builder's state
to resolve a name collision. Do not start overlapping builds.

This is host builder configuration, not an application activation script.
Selection is made under sudo because the deployment command also runs under
sudo. It affects subsequent Buildx/Bake builds for that root Docker context.
`memory-swap=8g` with `memory=6g` means up to 8 GiB total memory plus swap,
not an additional 8 GiB of swap. CPU quota limits the builder to two cores.

Then use the required deployment sequence, proceeding only after each command
succeeds:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

The separate OCI caches remain referenced by Compose and can seed the new
builder. Do not promise a fully cached first build: builder-local stages may
need rebuilding. Inspect startup health and release fingerprints after export
and recreation before claiming the new application is active.

No Docker daemon restart is part of this proposal. Do not forcibly/lazily
unmount containerd paths or delete `/var/lib/docker`, `/var/lib/containerd`,
application data, output, upload, model, or browser-profile directories.

## Rollback and validation limits

To restore builder selection, use `sudo docker buildx use <previous-builder>`
with the selection recorded by the first `buildx ls`. If it was `default`,
`sudo docker buildx use default` restores that selection. This does not remove
the isolated builder's cache or volumes. No automatic rollback/deletion is run.

Local validation covers TOML syntax, installed Buildx command options and
Compose configuration parsing. An actual build/export/load and service-health
verification remain pending host sudo authentication.

## Primary references

- [Docker container driver and default-load/resource options](https://docs.docker.com/build/builders/drivers/docker-container/)
- [BuildKit daemon configuration](https://docs.docker.com/build/buildkit/toml-configuration/)
- [Builder selection](https://docs.docker.com/build/builders/)
- [Upstream report with the overlay differ / locked writer failure](https://github.com/moby/buildkit/issues/7166)
- [Compose 5.7 Bake execution](https://github.com/docker/compose/blob/v5.7.0/pkg/compose/build_bake.go)
