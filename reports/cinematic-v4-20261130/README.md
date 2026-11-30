# ClipForge V4: visual renderer overhaul, 30 November 2026

This work addresses the supplied review of `final(1).mp4`. The attached MP4 itself was not supplied in this turn. The audit used the pasted review, actual source, saved storyboard/receipt and new encoded Blender renders. Existing uncommitted V3 changes and old render artifacts were preserved.

A full decode of the previous local MP4 confirmed **738 frames / 24.6 seconds / 1080 × 1920 / 30 FPS**, with four nearly black frames at indices **141, 255, 384, 567**. Evidence: `previous-render-audit.json`. This confirms that its old storyboard score did not detect the encoded transition failures.

## Confirmed causes in the previous implementation

- `rig.draw_character` constructs characters using ellipses, polygons and lines on each frame. A new prompt or higher FPS cannot turn those debug shapes into detailed character artwork.
- `render.render_frame` places a bicycle based on the **scene index**, even for unrelated stories, and draws the helper only for a small set of action names. This explains disappearing companions and irrelevant/misplaced props.
- `pose_at` switches action controllers at the midpoint between keyframes, resamples a separate fall simulation against the whole scene phase, and does not maintain world state between shots.
- Limb target clamping could look like successful IK even when a hand did not reach the object.
- `render_scenes` deliberately dimmed scene boundaries, creating dark transitions.
- Captions were transformed with the picture camera.
- `qc.validate` evaluates storyboard metadata; its old 100/100 is **not rendered image, physics, continuity or artistic acceptance**.
- The director could substitute an unrecognized opening action with `ride`, and replace an unrelated topic with a generic bicycle/fall/help story.

## Implemented production path

One primary backend: **Blender 4.2.3 LTS / Cycles**, with CPU support and optional CUDA rendering/OptiX denoising. Official archive SHA-256 is pinned and was checked against the official checksum file. No diffusion provider or paid generation API is required.

- Original versioned mesh profiles, subdivision surfaces, armature deformers, clothing materials, hair, eyes, brows, mouth and two reusable character designs. Source: `backend/cinematic/assets/studio.json` and `blender_worker.py`. Blender scenes are saved with the renders for inspection/reuse.
- A style bible fixes palette, materials, lighting, silhouette, camera and review policy; every render records the bible and cast before rendering.
- Strict semantic compiler: structured actor/action/partner/target/constraints. Arbitrary LLM joint/camera coordinates and unsupported actions/object attachments are rejected.
- Shared world-space motion library with analytic IK, explicit reach-error reporting, root motion, planted stance feet, separate foot bones for level soles, wheel/pedal synchronization, ballistic descent, paired assisted standing and continuous emotion transitions.
- Persistent bicycle state and companion presence across compiled shots, independent of scene index.
- Detailed authored village street and park packs with multiple depth layers, shutters, roofs, stone edging, trees, benches, cloth/stone texture, area lights and contact shadows.
- Wide/medium/close framing, tracking, pan, dolly, tilt and paired over-shoulder placement. Production captions are a separate screen-space ASS pass.
- Production gating: all six current rendered acceptance artifacts, their hashes and a separate visual review must pass before a full video is allowed. A changed visual dependency or missing/modified artifact invalidates the evidence. A visual-source change during rendering aborts the receipt. Application/orchestration changes remain covered by the full image manifest; they do not force rendering identical pixels again.
- Decoded video QC checks every frame for black frames, frame count, resolution, frame rate and static output. Motion QC checks actual Blender bone endpoints and foot-bone orientation as well as contact reach, foot sliding, ground penetration, shared hand contact, root separation and rolling-wheel travel. These are mechanical checks, not an artistic rating.
- Legacy `fast` is explicitly a preview backend and produces `preview.mp4`; production does not silently fall back to it. Black scene-boundary fades were removed, and its captions now remain outside camera transforms.
- Topic cache mismatch is rejected; Ollama/model failure no longer invents an unrelated story.

## Scope and limits

The new package remains additive to the application's existing API/long-video/Facebook workflows. No scheduler settings, upload records, publication holds or remote IDs were changed. Nothing was uploaded or published.

The installed art direction is one original stylized 3D cartoon style, not four styles and not a promise of feature-film quality. The rig currently has two human designs. Object interaction is implemented for the bicycle and paired hand support. Carrying, arbitrary prop attachment, cooking, jumping, cloth simulation, phoneme lip-sync and general collision dynamics are **not implemented**. Unsupported object/action combinations are held rather than silently represented by another action. The production environment packs are street/park; other locations and scene-to-scene environment-pack changes are explicitly rejected.

The fall uses a bounded analytic ballistic trajectory and a supported seated recovery; it is not a full ragdoll simulation. Paired standing is a controlled two-person clip, not a general physics solver. Visual review must still assess limb/mesh intersections, expression, continuity and artistic quality; the deterministic checks cannot certify all those properties.

## Acceptance evidence

Six isolated five-second clips are rendered at 540 × 960, 12 FPS for inspection. They are preview-resolution acceptance evidence, **not** a completed 1080 × 1920 / 30 FPS film. The production path targets 1080 × 1920 / 30 FPS and remains held until visual acceptance succeeds.

- A: walking with planted foot contacts.
- B: cycling with hand/pedal/seat/rolling-wheel relationships.
- C: falling and settling into ground support.
- D: two-character assisted standing with shared hand contact.
- E: close-up emotion transition.
- F: environment, tracking and depth/parallax.

Final decoded/telemetry results and visual-review notes are recorded in `acceptance-grounded/acceptance.json` and the per-case `checks.json`. Do not infer visual acceptance from a storyboard score.

## Verified results

- **56 focused regression tests passed.**
- **A–F: all six deterministic video/motion checks passed**; six actual five-second H.264 clips, 540 × 960, 12 FPS, 360 decoded frames, **zero black frames**.
- Actual Blender rig endpoint error is below **0.001 mm** in the sampled clips; contact/foot-lock checks remain within their thresholds. These measurements validate the rig targets, not artistic realism.
- Foreground screen travel is approximately **1.21×** the background travel under tracking, confirming real depth/parallax rather than unrelated background scrolling.
- Legacy transition regression: 60 decoded frames at 1080 × 1920 / 30 FPS, zero black frames. The old saved final had four nearly black boundary frames.
- Caption composition: a real five-second encoded preview passed decode/frame/resolution checks after the separate ASS pass.
- **Visual review remains held.** Rounded hands, limited facial performance, the controlled seated fall, repeated environment detail and cinematic composition still need artistic work to meet the supplied film target. This is a substantial engine replacement and working test bed, not a certified finished cartoon film.

[Walking preview](walking-caption-preview.mp4) · [Cycling](acceptance-grounded/B/silent.mp4) · [Assisted standing](acceptance-grounded/D/silent.mp4) · [Overview](overview.jpg).

The last render session ended after E had 59 frames and F had 58. Recovery retained every existing PNG byte-for-byte, rendered the missing three frames, reconstructed telemetry through the same frozen motion/rig, then re-encoded and decoded both complete clips. `recovery-preserved-frames.json` records the retained hashes. `render-source-manifest.json` proves that the Blender worker, motion library and style bible did not change between rendering and packaging.

The compact verified evidence ships at `backend/cinematic/assets/acceptance/`. Its manifest uses relative paths so it is portable inside the image. Build/startup verifies those hashes and the visual source identity. The runtime prefers any persisted operator report over bundled defaults, including a failed/held report. The bundled visual hold is deliberate; no activation script or manual host-path copy is needed.

Existing runtime was checked read-only: backend `/api/health` returned `status: ok`, frontend returned HTTP 200. This establishes availability of the existing deployment, not activation of the new code.

## Validation and deployment

Focused tests run from `backend` using `.venv/bin/python -m pytest tests/test_cinematic_engine.py tests/test_cinematic_production.py tests/test_compose_deployment.py -q`.

Blender installation, asset/source fingerprinting, nested Python compilation, and Blender startup readiness are integrated into `backend/Dockerfile` and `deployment_runtime.py`. No separate activation script was introduced. The standard deployment command remains:

```sh
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Deployment was **not performed or verified**: direct Docker access was denied and `sudo -n` required a password in this session. Local Blender render success and passing tests do not establish container activation.

Blender background rendering and GPU denoising choices were checked against the [official command-line rendering manual](https://docs.blender.org/manual/en/3.6/advanced/command_line/render.html) and the [Cycles source properties](https://github.com/blender/blender/blob/main/intern/cycles/blender/addon/properties.py), then verified with the shipped 4.2.3 source and actual local renders. The available local GPU was confirmed live as an RTX 3050 Laptop GPU; the suite uses bounded concurrency of two processes.
