# Storage cleanup — 6 December 2026

Applied cleanup reclaimed approximately **4.20 GB / 3.91 GiB**. The figure
combines allocated bytes reclaimed from Git objects and local artifacts with
the supported runtime cache cleaner's logical-byte total. The whole partition
was measured at 67% before cleanup and 66% afterward; unrelated concurrent
build/job activity also changes filesystem free space.

Applied:

- Git objects: 4,392,361,984 → 476,254,208 bytes. Removed redundant packed/loose
  copies and ran normal GC with explicit 90-day reachable, 30-day unreachable
  reflog and two-week unreferenced-object recovery windows. All refs, branches,
  checkpoints and HEAD remained identical; connectivity checks passed. No
  history rewriting, force-push or immediate-prune policy was used.
- Local generated build/test files: 1,031 files, 50,327,552 allocated bytes.
- Local generated build metadata: three files, 184,320 allocated bytes.
- Old report media: 94 files, 222,244,864 allocated bytes, restricted to four
  standalone December 2–3 prototype report directories. Current production,
  uploads, source and test references were checked. Scripts, plans, transcripts,
  measurements and QC decisions remain, including the horror script used by a
  regression test. Deleted report media hashes are recorded in `cleanup.json`.
- Supported runtime cache cleanup: eight old debug files, 8,889,126 logical
  bytes. The application's existing upload lock deferred staged-file cleanup.

Protected source hashes matched for 403 files. Backend and bot release IDs
still match current source. The complete backend contract passed on the final
check; frontend release verification and all 12 initial JS/CSS requests passed.
Registered cache preview shows zero eligible files. Model caches, active Chrome
profile, upload identity, publication holds, settings and runtime media roots
were preserved. Installed dependencies and the development environment remain.

An existing video job recorded FFmpeg exit code 234 at 16:38:15 WIB, before
direct file cleanup started at 16:39:07. Its own failure handler removed its
workspace. The file-deletion manifest never entered `backend/data`,
`backend/outputs` or `backend/uploads`; the supported debug-cache endpoint was
the only operation within runtime data. That job is not claimed successful.

## Remaining blocked cleanup

The build initially running during the audit finished successfully. Daily Boost
is now absent from the running API (HTTP 404), matching the preceding removal.
No new rebuild is needed for storage cleanup.

The local OCI cache is approximately 7.2 GiB and is owned by `nobody`. All its
blobs are referenced by its latest cache indexes, rather than abandoned cache
generations. It is optional rebuild cache and can be removed after builds stop.
It will need recreating for future cached builds. A historical frontend build
has 176 permission-locked files (~8.3 MB). Thirteen private `backend-build-*`
log directories cannot be fully audited with current access and were retained.

The attempted `sudo -n docker builder prune -f` failed with
`sudo: a password is required`. Docker image/cache usage remains unmeasured
because Docker inspection has the same authentication requirement. No Docker
prune or container/daemon restart was performed by this cleanup.

After confirming no build is running, the operator can finish the proven
cache-only targets below, proceeding after each command succeeds:

```bash
cd /www/wwwroot/clipper/clipforge
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker image prune -f
sudo rm -rf -- .build-cache frontend/.next-before-history-20261109
sudo docker buildx du
sudo docker system df
df -h .
```

Private build-log directories still need a privileged content audit before any
further deletion. Do not delete volumes, active browser storage, model caches,
pending media or Git history to reach a percentage target. The disk-use number
covers the whole filesystem, while this cleanup request covers this repository;
returning to 48% has not been established. **No zero-junk claim is made.**
