# Rebuild cache and backend quality, 2 December 2026

Changes are in source; no new image has been built or activated by this repair.
The backend health endpoint still returns `ok`; the existing frontend answers
with `ui_verified: true`. These checks do not prove that the new source is live.

## Findings and changes

- [Failed GitHub run](https://github.com/fendysketsa/clipforge/actions/runs/46289608134):
  `quality/backend` failed in **Tests**, after dependency installation succeeded.
  It recorded 30 failures and 21 errors, mostly missing FFmpeg/fonts, plus old
  expectations. It was not a Docker image build job. That run tested commit
  `80685b7e`; current remote master before this patch is `7d98bb6f`.
- CPU CI dependencies no longer install approximately 1,387 MB of CUDA wheels.
  Production still installs `requirements-gpu.txt` and the isolated animation
  dependencies. A clean Python 3.12 install resolved 71 distributions, no NVIDIA
  distributions, and passed `pip check`.
- Compose exports local OCI caches outside the build contexts at `.build-cache/`.
  Backend uses `mode=min`; frontend uses `mode=max` to retain its dependency/build
  stages. `reset=true` removes unreferenced prior cache blobs. Docker builder
  prune does not remove this separate directory. The cache stores an additional
  compressed copy on disk; its export/import and actual rebuild time remain
  unverified until a real rebuild succeeds.
- Pip download cache mounts and bounded resume retries apply during image builds.
  Dependency consistency, source fingerprints, artwork and readiness checks stay
  mandatory. Operator data/checkpoints/models remain on the existing data mounts.
- Six required acceptance clips `A.mp4` through `F.mp4` (2,119,902 bytes total)
  were ignored by the backend's broad `*.mp4` rule. A narrow exception now keeps
  them in Git export candidates. A copied-package test verifies all six hashes
  against the packaged manifest; CI checks the same evidence before running the
  suite. The existing visual/publication hold stays in effect.
- Drama translation/source constraints now precede long reference hints, so the
  prompt length cap cannot cut them off. The launcher test uses an empty project
  instead of reading the operator's real `.env`.
- FFmpeg/ffprobe and Community artwork/fonts passed direct verification. All 117
  backend/cinematic Python files compiled. The offline Indonesian voice check
  passed using the official espeak-ng package extracted to `/tmp`, without a
  host install. The clean full suite passed **4,020 tests**, with zero failures
  and one skipped offline-voice check, in 584.59 seconds. That voice check passed
  separately. The packaging suite including the new export test passed 32 tests.
  Details are recorded in `verification.json`.

## Host repair required before rebuilding

No build was running at the last host check. Installed host tools are still
Compose **5.5.0**, Buildx **0.36.1**; the stale mount
`/tmp/containerd-mount1795292620` is still present. Host changes require a sudo
password unavailable in this session. No Docker daemon restart or forced/lazy
unmount was performed.

The official replacement binaries were already downloaded and SHA256-verified;
see `../docker-build-unmount-20261202/staged-tools.json` for provenance/backups.
From the repository root, update those host prerequisites once:

```bash
sudo install -m 0755 /tmp/clipforge-build-tools-jrcqaprr/docker-compose /usr/libexec/docker/cli-plugins/docker-compose &&
sudo install -m 0755 /tmp/clipforge-build-tools-jrcqaprr/docker-buildx /usr/libexec/docker/cli-plugins/docker-buildx &&
sudo umount /tmp/containerd-mount1795292620
```

If normal unmount reports busy, stop and inspect the current owner; do not force
it or start another overlapping build. If the mount was already removed, confirm
that fact before proceeding. Tool updates are host prerequisites, not a separate
feature activation path. The deployment command remains exactly:

```bash
sudo docker builder prune -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker buildx du
```

Run each step only after the previous one succeeds. A cold/changed dependency
still needs downloads; the first successful export seeds the persistent cache.
Assess its additional disk usage with `sudo du -sh .build-cache`; `buildx du`
does not account for that directory. After rebuilding verify backend/bot release
IDs, fresh health/readiness reports and frontend UI verification before claiming
activation. GitHub has not run this local patch yet.

References: [Docker local cache](https://docs.docker.com/build/cache/backends/local/),
[Compose build cache](https://docs.docker.com/reference/compose-file/build/),
[pip download retries](https://pip.pypa.io/en/stable/cli/pip/).
