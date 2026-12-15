# Pending production recovery — 15 December 2026

The application source is unchanged from the verified deployment. No rebuild is needed for this artifact recovery. YouTube video upload hold, operator settings, Facebook target identities and rotation remain intact.

The interrupted primary-profile production `3bd4f5d573214d73a39653bfab299b3d` exhausted its one motion repair and was automatically dropped by visual QC. Independent video inspection also found the visible character replaced by curtains and a deforming radio. Two rejected generated MP4 fragments were removed after confirming terminal dropped/failed state and no submission. The accepted source raster remains byte-identical. See `radio-motion-rejection.json`, three retained PNG observations and `failed-motion-cleanup.json`.

The scheduler has started a new, different FND production: `52dbbbbdc8f34bae95a5c08ff52bbe37`, “Rina Salah Kirim Pesan Maaf ke Grup Keluarga”. This is a production record, not a confirmed Page publication. Its QC and rendering share the same GPU lease with the requested demo.

Native read-only inspection verified the primary actor and its monetization dashboard: Content Monetization is in its programs, the status says the profile is earning, estimated earnings show US$0. Subscriptions show 2 of 3 criteria, with 2,370 followers toward the displayed 5,000-follower requirement. The application cache separately confirms program active, policy clear and payout readiness unknown. No enrollment, payout change or actor switch was performed. FND program/payout readiness remain separately unknown.

The lost requested demo is being restored at `backend/outputs/pocong-simpul-terakhir/`. Its complete authored screenplay, 15 measured neural utterances, 53 subtitle cues and exact 120-second stereo soundtrack are restored. Narrator uses ArdiNeural, Mira uses GadisNeural and father uses DimasNeural. No eSpeak fallback or truncated speech was used. Last speech ends before the final audio fade. See `audio-check.json` and the restored screenplay beside the media.

Three actual Blender/OptiX key-scene previews at 30, 85 and 115 seconds were inspected before full rendering. This static review only authorizes full rendering; it is not final temporal QC or publication approval. Native render is 720×1280 at 12 fps with 24 five-second resumable chunks, followed by motion-compensated finishing to 1080×1920 at 30 fps. Existing authored geometry, mesh provenance and source identities are retained.

The demo releases the shared GPU lease after each two-chunk group, so production/QC callers can continue. Each task scope is limited to two CPU cores, 4 GiB RAM and 2 GiB swap. A render-complete handler checks GPU temperature every 24 frames and pauses at 86 C until 80 C. Completed chunk frames are deleted only after that chunk is encoded, limiting disposable PNG storage.

Active sessions at this checkpoint: demo worker 52926; read-only monitor 43764. These are execution sessions, not activation scripts. The worker uses `restore_pocong.py render` and the normal installed Blender/FFmpeg runtime. `render-observations.jsonl` records live progress and stops after delivery or worker exit. Preserve existing chunks on interruption; do not start a duplicate renderer.

## Resume 15 December 2026 06:22 UTC

Both previous sessions ended while the renderer was between batches; the worker and monitor were gone at 05:47 UTC with `render-progress.json` still at 8/24 and a 64 C idle GPU. No chunk was lost and no duplicate renderer was started: the existing eight chunks were re-probed (720x1280, 12 fps, 60 frames, 5.00 s each) and frame samples from chunks 000 and 007 show the authored 3D graveyard scene and the intact pocong character, so the checkpoint was resumed rather than restarted.

The worker was restarted detached with `setsid` (PID 384369) using the same `restore_pocong.py render`, which skips the eight finished chunks and continues at chunk 8 in two-chunk lease turns. The read-only monitor runs again beside it (its worker detection now matches the script by file name). Chunk boundaries are verified afterwards with `check_chunk_continuity.py` and the delivered file with `verify_delivery.py`.

Remaining: finish all 24 chunks and export; independently inspect real motion across scene changes and the final delivery; decode/count all 3,600 delivery frames; check A/V duration, subtitle layout and audio levels; verify the served MP4. The example keeps `publication_allowed=false` and must not be silently sent to either Facebook destination. Do not claim a successful FND publication or monetization approval without remote evidence.

## Completed 15 December 2026 14:36 UTC

The resumed worker finished chunks 8 to 23 and the export without a second interruption. `delivery.json` records 120.0 s, 1080x1920, 3,600 frames at 30 fps, native animation 12 fps, motion-compensated interpolation, `publication_allowed=false`, SHA-256 `82b8277ef1b4f3348e9243f5cdfbce862f69182eae17582570b868f1d2d5cb67`.

Independent checks run here, not taken from the worker's own receipt:

- `check_chunk_continuity.py`: 24 chunks joined end to end, worst mean absolute difference 6.42/255, no missing chunk, `passes=true`. This covers the 007 to 008 join where the previous session died.
- `verify_delivery.py`: decodes the delivered file frame by frame and reports 3,600 frames, 1080x1920, 30 fps, 120.0 s, stereo AAC 48 kHz of 120.0 s, seven sampled shots all distinct, `blackdetect` and `freezedetect` both empty, mean volume -19.7 dB and peak -1.5 dB with no long silence.
- Frame inspection at 2, 47, 85 and 117 s: title card plus "Cerita fiksi" disclosure stay at the top, subtitles stay in the lower safe area without colliding with the title, the pocong character keeps its authored face and shroud through the close-ups, and the ending returns to the SUDARYO gravestone with the porch light on.

The demo remains an example artifact. It was not sent to FND or any other Facebook destination, and `publication_allowed` stays false.

