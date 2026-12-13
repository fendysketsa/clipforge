# Facebook creation and upload workspace

The page now has one original-video form, a compact account/schedule strip and a production/upload queue. The own-video clipping form stays collapsed. Earnings, payout, bonus, weekly tasks, old series controls, topic banks and storage counters were removed from this page. Existing posts, operator settings and durable publication evidence remain intact.

Build retries retain the same request identity across transport failures and reloads. Reusing that identity for a different payload is rejected. Uploads are deduplicated by exact file SHA-256 and source identity; legacy duplicate records with prior submission evidence are held before the browser opens. The UI presents the strongest publication evidence once and retains ambiguous Posts for reconciliation.

The page shares one read-only workspace request. Static configuration loads once; polling waits 30 seconds when idle or 5 seconds during work, coalesces overlapping refreshes, and stops when hidden. Other platform background UI polling pauses on the Facebook page. Video preview media loads only when requested.

Validation completed before Docker activation:

- 123 backend workspace, autopilot and story-variety tests.
- 121 backend recovery, cleanup and Compose deployment tests.
- 18 frontend queue/navigation tests.
- Production frontend compilation, TypeScript and built asset verification.
- Browser checks at 1440, 1280, 1024, 390 and 320 CSS pixels: no overflow, expected grid columns, long text, active work, unknown submission, collapsed own-video form and 44 px primary controls.
- Mocked browser mutation checks: synchronous double submission sends once; failed requests keep the same ID after reload; hidden tabs stop polling. No real production or upload was initiated by the browser tests.

Evidence:

- `ui-checks.json`: interaction and adaptive polling checks.
- `production-preview-ui-verification.json`: the compiled production preview and layouts.
- `deploy-before.json` / `deploy-after.json`: persisted control, identity, artifact and calibration comparison.
- `deployment-verification.json`: created only after the real services pass checks.
- `live-ui-verification.json`: created after checking the real served page on port 3000.
- `buildx-du.txt`: remaining builder disk usage after the required post-build image cleanup.

No semantic claim is made that differently encoded or independently generated similar videos share the same file hash. Unconfirmed remote submissions retain their publication holds.

## Follow-up: automatic post-build cache cleanup

The standard three-service deployment now starts the one-shot `deployment-cache-cleanup` dependency after backend/frontend health checks, before telegram-bot. It runs the exact fixed-path removal requested by the operator. The container has no network, credentials or Docker socket, and runtime/source subdirectories are mounted read-only within its deployment mount. Cache removal failure blocks bot startup. The final deployment verification checks exit code zero and absence of `.build-cache`.

The Next.js dependency and compatible transitive dependencies were patched; the resulting production dependency audit reports zero vulnerabilities.

## Prior startup cleanup incident

The first deployment snapshot verified `backend/outputs/pocong-simpul-terakhir/Simpul-Terakhir-2-menit.mp4`. After that initial activation, the pre-existing orphan cleanup removed one output directory (`prior-startup-cleanup.txt`), and the standalone pocong example directory was absent before the new cache cleanup was run. This is distinct from `.build-cache` deletion. The previous routine protected jobs and YouTube records, but did not recognize standalone delivery/review manifests or Facebook upload references. Both protections are now implemented and tested. The missing example has not been restored; the final before/after snapshots explicitly record that it was already absent.
