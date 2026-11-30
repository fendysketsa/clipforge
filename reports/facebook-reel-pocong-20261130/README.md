# Original cartoon Reel — "Dikejar Pocong, Bangun... Ketemu Pak RT" (30 Nov 2026)

## Where the idea came from

Read directly from the account's own **Creator Assistant**
(`professional_dashboard/creator_assistant/`) through the existing logged-in
shared Chrome, using a read-only CDP tab. No account setting was changed and
nothing was published.

The assistant's existing thread *"Ide untuk reel hiburan berikutnya"* offered
three ideas. Idea 1 was chosen because it is anchored to the account's own
earlier post *"Kirain cuma mimpi dikejar pocong, ternyata pas bangun malah makin
horor"*, which the assistant described as **373 views, 62% watched longer than
3 seconds, mostly non-followers**.

**Honesty note:** those figures are the assistant's own estimates. The assistant
itself displays "Beberapa metrik merupakan estimasi. Balasan dari AI mungkin
tidak akurat atau tidak sesuai." They were used only to choose a direction, not
reported as independently verified facts.

The assistant's suggested structure was kept: hook immediately, two fast beats
(chase → wake-up), close-up reaction, vertical cinematic night look, and a
funny ending with Pak RT plus the disclaimer *"Hanya rekaan kartun / hiburan"*.
It was expanded from the original 8-second post to **31.27 s** so the Reel clears
Facebook's 10-second minimum and gives qualified views time to register.

## Production

- Visuals: original flat-vector cartoon drawn with Pillow by `build_reel.py`.
  No source footage, no copied characters, no stock images, no watermark.
- Narration: locally generated with `edge-tts`, voice `id-ID-ArdiNeural`.
- Assembly: ffmpeg, 1080x1920, 30 fps, H.264 + AAC, gentle zoom motion, stable
  bottom caption scrim.
- Four scenes: (1) wet night alley chase with hook text, (2) goofy pocong
  close-up, (3) waking up with Pak RT and his flashlight, (4) dawn at the ronda
  post with a kentongan and the cartoon disclaimer.
- Reproduce with `../../backend/.venv/bin/python build_reel.py` from this folder.

## Files

| File | Purpose |
|---|---|
| `pocong-pak-rt-reel.mp4` | finished Reel, 31.27 s, ~986 KB |
| `thumbnail.png` | vertical cover frame |
| `build_reel.py` | reproducible generator (art, TTS, ffmpeg) |
| `production.json` | narration, timing, captions, originality record |
| `assets/scene-1..4.png` | original scene artwork |
| `build/` | intermediate audio and scene clips |

## Verification performed

- `ffprobe`: H.264 1080x1920 30/1, AAC, 31.271995 s, no stream errors.
- `ffmpeg volumedetect`: mean -18.0 dB, peak -3.5 dB (no clipping).
- Extracted frames at t=2 s and t=12 s and inspected them: titles fit the safe
  area, captions sit in a stable scrim, no overlap with the artwork.

## Publication status

**Not published.** No upload was attempted, no remote state changed. Publishing
still requires the operator's approval and the standard deployment:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

After deployment, verify `/api/facebook/config`, `/api/facebook/autopilot`
(`scheduler_running: true`), and the independent QC decision before this or any
other Reel goes public. Local production is never Facebook approval.

## Suggested public caption (no source lines or URLs)

> Kirain dikejar pocong… eh, bangun malah ketemu Pak RT. 😅
> Hanya rekaan kartun / hiburan, bukan cerita nyata.
> #CeritaKartun #HororKocak #TipsHP
