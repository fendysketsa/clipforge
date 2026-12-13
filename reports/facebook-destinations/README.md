# Facebook destinations and interrupted-build recovery

Current deployment: rebuilding. Native Page binding succeeded and routing configuration is persisted; activation still awaits the rebuilt runtime.

The primary profile keeps original horror and nostalgia fiction. The owned FND Page is reserved for original digital-life and workplace comedy. Each accepted production saves its destination once, including retries; identical media hashes cannot be cross-posted to another destination. An uncertain submission remains held.

Page registration alone does not prove ownership. Activation requires the native managed-Pages list, the native profile picker, the same logged-in owner, and the exact active Page identity and public URL. The browser returns to the primary profile after the operation. Monetization evidence stays separate for each destination.

Discovery uses dated Indonesian Google search/news feeds, refreshed every six hours. It does not claim measured Facebook popularity or guaranteed monetization. Existing jobs keep their original destination; they are not reassigned when rotation starts.

Validation before deployment: 531 Facebook/deployment/cache tests passed before the final independent-Page QC-hold adjustment; its targeted regressions passed. The subsequent download repair and destination/deployment regression run passed 42 tests. Production frontend build and mocked UI checks passed at 1440, 1280, 1024, 390 and 320 pixels; duplicate submissions and retry destination persistence were checked. These results do not establish live activation or remote publication.

The previous build failed with curl 56 while downloading Blender. Build downloads now retain partial files across transient failures, use bounded retries, and require the pinned Blender SHA-256 before installation. The current build successfully downloaded and verified Blender. The existing BuildKit limit is two CPU cores and 6 GiB RAM, with 8 GiB total memory plus swap. Source and persisted upload identity, publication holds, model caches, and output directories are preserved.

Evidence: `download-repair.json`, `build-observations.jsonl`, `deploy.log`, `ui-checks.json`. Live verification and Page binding receipts will be added only after they succeed.

Native checks: FND actor and owner verified and main profile restored. A nested Playwright client error was reproduced in Page monetization and fixed with a thread-owned reusable connection. The full Facebook/deployment/cache/download suite then passed 538 tests. Real FND monetization collection succeeded with the repaired connection: policy clear, program access unknown, payout readiness unknown. No Page post was published during these checks.

The subsequent rebuild failed after six PyTorch download attempts at 234.4/887.9 MB, with repeated DNS failures. Before the mandatory prune, 74 complete wheels (1,673,959,722 bytes) were copied into .build-cache/wheels only after matching official PyPI SHA-256 metadata. The normal Compose build now stages that optional cache through a restricted root context; empty-cache builds remain supported. Invalid/symlinked/cache-escape payloads fail verification. Temporary staged wheels are removed from the same build layer, and the existing post-health .build-cache cleanup removes the host copy. PyTorch 2.8.0/torchvision 0.23.0 now install from the documented official CUDA 12.8 index, retaining GPU support and installation/readiness checks. The dependency-cache/download/Compose/cleanup regressions passed 36 tests. Runtime activation remains pending.
