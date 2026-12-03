# Regeneration graphics and 3D motion verification

The film renderer now checks generated artwork before motion inference, using a
local Qwen3-VL 4B model, the full composition and 18 overlapping close-ups.
The confirmed elbow defect is retained as a rejection example with a clean
contrast reference. That check scans any image position; unfamiliar defects
are judged by the vision model. Intended hair, material wear and mechanical
joints are evaluated in their authored context.

An asset gets one persisted repair variant. A model outage retains its image
and checkpoint and queues inspection again. Repeatedly rejected variants are
held/dropped without upload. Earlier approved character artwork becomes an
identity reference for subsequent shots.

Each generated motion segment receives local Real-ESRGAN x4 processing at the
model's native scale, a check of every enhanced frame's layout, restrained
denoising/sharpening, and exact-duration 1080x1920/30 fps encoding. The final
segment is inspected again before its last frame can seed the next segment.
Known rejected patterns are checked in every decoded frame; temporal vision
uses first/middle/last and high-change frames. The existing independent final
story/audio/caption QC remains mandatory. These checks reduce artifacts;
they do not prove the absence of every possible future AI defect.

## Actual evidence

- `final-polished-video.json`: real one-second neural 3D sample, 30 decoded
  frames at 1080x1920, all 18 detail regions and temporal review passed under
  the current policy hash. This is a sample, not a completed two-minute story.
- `../facebook-3d-motion-20261203/elbow-repair/child-elbow-polished-v2-1080p.mp4`:
  the finished sample. Head/expression/hand movement retains the approved 3D
  appearance. The original posted source image remains unchanged.
- `gateway-runtime.json`: the running host generator was reloaded after GPU
  work finished; motion and graphics finishing are ready. An unsupported
  native mask edit returned HTTP 422 and ordinary model listing stayed healthy.
- `verification.json`: source fingerprint, tests, artifact checksum and exact
  activation status. Backend suite: 4,076 passed, one skipped; later focused
  checks: 195 passed, and 70 passed after readiness changes.

The temporary 2B calibration model and completed download logs were removed.
The working 4B vision model and native animation/upscaling weights stay cached
outside image layers. Video evidence and model caches are excluded from Git
and the backend Docker build context. Operator settings, remote upload
identities and publication holds were not changed.

## Backend activation

The frontend responds, but backend port 8010 currently refuses connections.
Docker rebuild was not performed: sudo requires an interactive password.
Run the repository's standard commands from its root:

```bash
sudo docker builder prune -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker buildx du
```

The normal image/startup checks include the new source and reference assets.
Container health and remaining buildx disk usage must still be verified after
that deployment. Neither the sample nor its inspection receipt grants
publication approval.
