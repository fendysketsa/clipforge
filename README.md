# Fendy Clipper

Local-first tool for turning long YouTube videos into ready-to-post vertical clips with transcription, burned-in subtitles, and smart crop options.

## Overview

![Fendy Clipper overview](image.png)

## Features

- Generated story videos use Motlab 0.3.0 canvas/WebCodecs assembly by default: narration-timed camera motion, settled titles, source-grounded process diagrams, and stable captions drawn outside picture transitions. Existing image/video providers and publication holds remain in place. Node 24 and the pinned renderer install during the normal Docker build; explicit `LONG_ANIMATE_RENDER_ENGINE=remotion` or `ffmpeg` settings are preserved. Read-only readiness: `/api/generation/rendering`. Examples and validation: [Motlab integration](reports/motlab-integration-20261120/README.md).
- Work as a broader **ClipForge Content Studio**, not only a clipper: a Trend → Original Content workspace maps Indonesian search signals into a channel-fit score, an Islamic/editorial angle, title, hook, thumbnail direction, rights/safety guardrail, and a production-ready premise that can be sent directly to the original Long Story generator.
- Keep trend-jacking aligned with the channel: life stories and practical learning can enter directly; horror becomes evidence-led myth-vs-dalil storytelling; interfaith topics are held for stricter review; copyrighted drama/podcast trends contribute structure only, never copied footage or story material.
- Prepare three materially different 16:9 thumbnail variants for newly rendered long-form videos—problem/emotion, answer/evidence, and payoff/curiosity—while keeping variant A as the upload default. All variants appear in the result card for YouTube's native Test & Compare workflow; the experiment optimizes for measured watch-time share, not promised virality.
- Download a single YouTube video with `yt-dlp`.
- Transcribe locally with `faster-whisper`.
- Score transcript windows for clip candidates.
- Smart Split memakai timestamp per kata, akhir kalimat, jeda alami, dan perpindahan topik agar clip tidak dimulai di tengah ucapan atau berakhir sebelum payoff.
- End candidates on complete key-point/payoff boundaries and suppress near-duplicate ideas.
- Detect focused 20–32 second micro-theses that open on a relatable dilemma, add nuance, state a safety or ethical boundary, and close without stigmatizing the viewer. These use a restrained-authority edit with at most two meaningful reframes, no reaction stickers or cinematic smoke, and dialogue-first audio.
- Detect 18–32 second social anecdotes with first-person friction, chronological movement, a concrete comparison, and a self-directed punchline. These use a 1.9-second event card, faster face-safe reframes, authentic source reactions, and no synthetic ridicule, stickers, smoke, SFX, or background music.
- Export vertical 9:16 MP4 clips with SRT files.
- Burn subtitles into clips by default.
- Apply clean context-aware editing by default: a truthful opening hook, sparse transcript-synced camera cuts, two brief edge cues, and a thin progress line. When AI is enabled, a bounded Creative Director reads each selected transcript and chooses its pacing, hook/payoff treatment, camera-cut density, reaction policy, and sound restraint; unsupported or unsafe plans fall back to the deterministic content-aware edit. It can also execute one transcript-grounded surprise beat with a face-safe punch-in, at most one quiet SFX accent, and a brief ducked-music drop—never a random timer, invented reaction, or pile of effects.
- Run every completed clip through a visible four-role **Production Desk**: Researcher/Curator records the source-grounded hook and peak moment, Editor records the executed treatment, Distribution packages the vertical output for Shorts/TikTok/Reels, and QC records rights, context, render, title/thumbnail, and Private-first checks. The desk supports a one-person workflow but never self-approves rights, facts, final playback, or public release.
- Finish Auto FYP Shorts with a restrained cinematic pass by default: frame-sampled exposure and bounded white balance that prefer detected face pixels, gentle highlight roll-off, theme-aware split toning, debanding, a controlled quadratic hook push-in, and fine grain only at high/max quality. The pass avoids heavy blur, black bars, and effects over faces or captions.
- Audit representative final frames for shadow/highlight clipping, median sharpness, face-edge/head-crop risk, and subtitle renderer safe-area. Results and warnings are stored in the clip sidecar without silently discarding a completed export.
- Reframe a single speaker like a restrained virtual multi-camera edit, cutting between face-safe medium and close-up angles on meaningful speech beats.
- Record a monetization-readiness audit beside each render, require substantive editorial signals before YouTube upload, preserve verified CC BY attribution, and disclose realistic backdrop replacement.
- Reject a source before download when its own description explicitly prohibits commercial reposting or monetization; a Creative Commons label, credit, crop, or subtitle cannot override that stated restriction.
- Use one **Auto FYP Viral** visual system for Shorts and long-form: cinematic clean detail is the base, while 3D depth, archival-TV treatment, reframe, and speaker split are selected from the story instead of exposed as separate presets.
- Derive visual variation from the clip hook/POV/transcript so batches stay coherent without becoming near-identical mass-produced templates.
- Keep representational backdrops semantically grounded: automatic mosque replacement/split assets are limited to Islamic transcript matches, while unmatched topics retain their source frame instead of receiving an unrelated decorative image.
- Render two clip-specific editorial windows on Shorts: a mid-story interpretation and a late source-grounded takeaway. Audit v8 requires the interpretation to share a real source concept, add new analytical language, and occupy two rendered windows; crop, blur, speed, watermark, and subtitle-only changes never satisfy this contract.
- Keep the original background by default; optional background cleaning remains available for text-heavy sources.
- Add at most one strong conversation-aware reaction sticker in Clean Detail mode, only for laughter, surprise, prayer, or warnings.
- Mix restrained transcript-synced sound effects under normalized dialogue. Laugh, shock/warning, and light pop accents come from a local, hash-verified CC0 library; render never downloads SFX and falls back to a quiet synthesized accent when no matching local asset is valid.
- For **Clip Pendek** only, select a theme-matched instrumental from a local, hash-verified CC0 library. Three bundled OpenGameArt tracks cover `mystery`, `islamic`, `warning`, `inspiring`, and `knowledge`; license/source evidence stays in `backend/assets/background_music/catalog.json`. Rebuild/setup may fetch a missing pinned asset, but clip rendering never downloads music. Dialogue uses an 80% gain, music is capped at 20%, and sidechain ducking lowers it further during speech.
- If no eligible local track is installed, Islamic clips can still use the quiet, dialogue-ducked CC0 "Cahaya Hikmah" fallback generated locally without third-party recordings or samples.
- Apply loop treatment only when the payoff semantically reconnects to the opening hook.
- Preserve the source footer and face pixels by default; footer cleanup is opt-in for sources where modifying the lower frame is acceptable.
- Enhance voice clarity and generate safe, niche-aware social captions even when the AI service is unavailable.
- Keep captions compact and readable with outline/shadow only, without a gradient band over the source image.
- Turn the fast-scanning reference-card pattern into a content-adaptive opening: the truthful hook stays prominent while the badge, accent color, and layout variation follow each story instead of repeating one fixed template.
- Detect compact question–answer clips with a late self-directed punchline; show a short transcript-quoted payoff teaser only after the opening context card, clear it before the spoken payoff, preserve authentic reactions, and suppress synthetic stickers/SFX or an intrusive end CTA.
- Turn long comparison/explainer Shorts into an adaptive three-beat evidence stage: keep the source video dominant, replace copied logos/patterns/photos with a content-derived context card and progress rail, remove duplicated cold-open excerpts, require a complete fair conclusion, and hold sensitive religious comparisons for manual claim/context review.
- Record a transparent growth experiment: Shorts target 20K views and 20 subscribers per upload, while long-form keeps a 5K/20-subscriber baseline. Stability means at least three of the latest five comparable uploads reach both targets, measured against the rolling median of the last ten uploads in the same format and series. Targets are experiments, not guaranteed distribution.
- Store post-publish performance snapshots on each YouTube upload and diagnose reach, retention, and subscriber conversion against comparable uploads in the same series and cinematic experiment cohort. Each upload keeps the stable render experiment ID, A/B opening-motion variant, exact recipe hash, and render-QC context. YouTube Analytics OAuth provides engaged views, watch metrics, shares, and subscribers; the YouTube Data API remains a public-statistics fallback.
- Compare engaged/public view ratio against the same-series median so a 1K public-view floor is not mistaken for retention after Shorts starts/replays became public views.
- Record an advertiser-suitability text audit beside every render without treating ad eligibility as a Community Guidelines verdict. Direct/protected-group attacks and glorified harm remain blocked; strong profanity or graphic wording stays available for Private human review and may receive limited/no ads, while political allegations, sensitive issues, and religious comparisons require context/title/thumbnail and ad self-certification review.
- Let operators enter Studio-only **Shown in feed** and **Stayed to watch** metrics, preserve them across API refreshes, and diagnose zero-view uploads differently when the Short has never entered the feed versus when viewers were actually offered it.
- Auto-repair a broader shortlist before final selection; when the normal 25–45 second pass finds no complete candidate, automatically retry sentence-aligned windows up to 105 seconds, then render up to three candidates with a clear point, complete sentence boundary, and safe editorial/religious context when only quality predictions such as retention or the five-beat pattern remain below target. These review fallbacks never enter automatic upload.
- Audit first-30-second editorial readiness across five beat windows (0–3, 3–8, 8–15, 15–22, and 22–30 seconds), including context-dependent openings, speech coverage, dead air, and fresh information. Timing-audited Shorts below 58 are held by the selection/upload gate; this score is a diagnostic, not a promise of actual audience retention.
- Place one value-led Subscribe invitation after the payoff: Shorts pair it with the contextual discussion prompt in a shorter 1.85-second window, suppress it for clips up to 40 seconds or earned loops, and long-form shows it once in the final chapter. The reason to subscribe follows the topic and never offers rewards or fake urgency.
- Produce 25–45 second Shorts by default for denser retention; the manual range still supports up to 180 seconds for complete multi-beat stories with sustained information and no filler.
- Generate a 9:16 custom Shorts thumbnail for verified accounts and attempt upload through desktop YouTube Studio; the embedded cover frame remains available as a fallback when the live Studio control or daily custom-thumbnail quota is unavailable.
- Treat external-source monetization as a documented workflow: the dashboard requires a commercial-rights evidence reference (not sensitive document contents) plus at least eight words of human creator perspective. That perspective is rendered as a visible editorial card, while checkbox-only rights claims and AI-only packaging are blocked from YouTube upload.
- Build a separate 5–10 minute **Long Story** with a sentence-complete 10–22 second teaser, then restore source chronology across context, development, explanation, and payoff. The teaser is removed from its original position, and the renderer never adds filler merely to hit the selected duration.
- Keep the production surface focused on two source-video formats only: **Clip Pendek** and **Long Story 5–10 Menit**. Failed or claimed clips never switch into a generative mode automatically.
- Telegram mirrors the two-format web flow: paste one YouTube link, choose **Clip Pendek** or **Long Story**, confirm source rights, and start from one concise review card.
- Search 70+ Creative Commons themes, including Islamic insight, mystery, myth/fact, history, and relevant horror. The current-viral niche defaults to the last seven days and rewards recent 20–120 minute conversations that can support genuinely different viewer questions; other themes keep their broader discovery windows.
- Package same-source Shorts as distinct editorial angles with concrete, truthful tension/outcome titles, while rejecting near-duplicate talking points. Freshness, face crops, captions, and titles are editorial signals only—not proof of reuse rights or monetization eligibility.
- Permanently skip YouTube source URLs that have already completed clipping.
- Crop center or shift crop toward detected faces/people.
- When a three-panel 9:16 layout is selected, keep the current clip in the large panel and feed both smaller panels from two other, timeline-spread clip candidates. Never build the three panels by cropping the same simultaneous source frame; skip the layout when two distinct companion clips are unavailable.
- Use an accuracy-first Indonesian transcription preset (`faster-whisper-medium`,
  beam search, VAD, and word timestamps) and invalidate stale lower-quality transcript caches.
- Manage jobs and generated clips from a Next.js UI.
- Generate a complete, readable description for every Short and long-form output: a content-specific summary, viewer benefits, discussion prompt, natural Like/Share/Subscribe support block, channel handle, editorial-context note, and deduplicated topical hashtags. Long-form keeps richer benefits and valid YouTube chapters while excluding `#Shorts`.
- Start jobs and receive complete results from a private Telegram bot.
- Queue completed clips for YouTube Studio upload through Playwright.
- Run locally with Python/Node or with Docker Compose.
- Produce original faceless animated explainers with `/hypit infographic`: user-supplied points become picture-directed Hypit beats (subject, visible action, metaphor, and motion), then Remotion renders layered 9:16 illustration scenes for people, machines, networks, security, journeys, comparisons, timelines, charts, phones, and quizzes without adding factual claims. Spoken captions stay in one persistent rail between voice cues instead of flashing on and off.

## Requirements

- Python 3.12+
- Node.js 22+
- npm
- Network access for YouTube downloads and model downloads
- Docker builds include Deno and `yt-dlp-ejs` so current YouTube JavaScript challenges can be solved before media download. The downloader uses the maintained yt-dlp client defaults, then bounded muxed, web-embedded/EJS, and HLS compatibility paths; each path has an isolated partial file. Public extraction remains the default; if YouTube asks for login/bot verification, the downloader retries with the saved **Login Sekali** storage-state in memory without creating another cookie file.
- A full FFmpeg build with `drawtext`, `subtitles`/libass, and libx264 (included in the Docker image)
- Enough CPU, disk, and time for transcription and video encoding

Docker users only need Docker and Docker Compose.

The public Whisper model works without an account. Fendy Clipper stores the model
cache under `backend/data/huggingface`, so container rebuilds do not download it
again. For higher Hugging Face download limits, create a read-only access token
and set `HF_TOKEN=hf_...` in the untracked root `.env`; the backend forwards it
automatically and never writes the value to job logs.

Vertical Shorts end with a 2.8-second Qur'an card selected from a locked,
Kemenag-sourced catalogue; long-form uses the card once after its final chapter.
Set `QURAN_OUTRO_ENABLED=false` to disable it. The preceding live payoff may include
a content-theme-derived question without a repeated Subscribe template. Optional
Indonesian voice-over is disabled by default; when explicitly enabled it speaks
that contextual question. Configure it in `.env` with
`CTA_VOICEOVER_ENABLED`, `CTA_VOICEOVER_TEXT`, `CTA_VOICEOVER_VOICE`, and
`CTA_VOICEOVER_RATE`.

## Quick Start With Docker

Copy the Docker env example:

```powershell
Copy-Item .env.docker.example .env
```

For web-only local usage, the first three values are enough. Fill the Telegram
values to enable the private bot:

```env
FRONTEND_PORT=3000
BACKEND_PORT=8010
NEXT_PUBLIC_API_BASE=http://localhost:8010
TELEGRAM_BOT_TOKEN=123456789:replace-with-botfather-token
TELEGRAM_OWNER_ID=123456789
```

Build and run:

```powershell
docker compose --env-file .env up -d --build
```

Open:

```text
frontend: http://localhost:3000
backend:  http://localhost:8010
```

The Telegram bot starts with the same Compose command. Open the bot, send
`/start`, then send a YouTube URL. Only the numeric ID configured in
`TELEGRAM_OWNER_ID` can use it.

Persistent local data:

```text
backend/outputs -> /app/outputs
backend/data -> /app/data
```

Successful source audits keep a compact duplicate-detection index and are also
mirrored into `backend/data/source_usage/YYYY/MM/source_usage.json`. Existing
history is migrated with `scripts/migrate-source-usage-folders.py`; rerunning
the migrator is safe because entries are deduplicated by job ID and clip mode.

### Hypit infographic explainer

In **Generator Cerita**, choose the **Infographic Explainer** example or write a
prompt whose hook and factual points are separated by `|` (new lines also work):

```text
/hypit infographic Kenapa indikator baterai bisa berubah tiba-tiba? |
Persentase baterai adalah perkiraan dari arus dan tegangan |
Chip fuel gauge menghitung arus masuk dan keluar |
Kurva tegangan baterai lithium hampir datar di bagian tengah |
Kuis: Saat baterai hampir habis, tegangannya bagaimana? / DATAR / TURUN TAJAM
```

Use `JUDUL :: narasi lengkap` when a beat needs an explicit short headline.
The renderer keeps the supplied narration as factual source text and selects a
matching local illustration family. Every beat gets a dominant subject, a
visible action, a visual metaphor, and a motion pattern; captions remain steady
until the next spoken cue. Review every factual statement before publishing.

For automatic explanation, provide one visual analogy and the source text:

```text
/hypit infographic auto
Analogi: indikator baterai seperti petugas yang memperkirakan isi tangki.
Teks: Ponsel memperkirakan sisa baterai dari arus yang masuk dan keluar serta
perubahan tegangan. Tegangan baterai lithium berubah relatif landai pada
sebagian besar rentang pemakaian.
```

This mode may use the configured text AI to structure the supplied material,
but it does not depend on a valid model response. Empty or malformed JSON,
fewer than three beats, unsupported numbers, URLs, and weakly grounded
paraphrases are repaired deterministically from literal `Teks:` spans. The Auto
profile produces a 39-second retention experiment with 3-7 beats. Hypit owns
the accepted narration, picture direction, and timing; Remotion renders local
layered illustration scenes without an image-generation call. Views are never
guaranteed.

## Telegram Bot

The private bot uses the same Quick Start concept as the web dashboard: paste a
YouTube link directly into chat, choose **Clip Pendek 9:16** or **Long Story
16:9**, confirm provable commercial source rights, and start from one concise
review card. It checks source history before processing and clearly labels an
intentional reprocess. Live status, cancellation, history, delivery, and YouTube
upload actions remain available after the primary flow. When a job completes,
the bot sends every result followed by its supporting metadata.

Required configuration:

```env
TELEGRAM_BOT_TOKEN=<token from BotFather>
TELEGRAM_OWNER_ID=<your numeric Telegram user ID>
```

Optional configuration:

```env
# Public backend URL used as a download fallback for files over Telegram's limit.
TELEGRAM_PUBLIC_BASE_URL=https://api.example.com
TELEGRAM_MAX_UPLOAD_MB=49
TELEGRAM_AI_BASE_URL=http://127.0.0.1:11434/v1
TELEGRAM_AI_MODEL=llama3.2-id:latest
OPENROUTER_API_KEY=
OPENROUTER_MODEL=openrouter/free
TELEGRAM_BATTERY_ALERT_ENABLED=true
TELEGRAM_BATTERY_ALERT_LEVELS=20,10,5
TELEGRAM_BATTERY_CHECK_INTERVAL_SECONDS=60
```

Bot state is persisted in `backend/data/telegram_bot_state.json`, so completed
jobs can continue being monitored after a bot container restart. Telegram's
hosted Bot API accepts uploads up to 50 MB; oversized clips remain available in
the web dashboard or through `TELEGRAM_PUBLIC_BASE_URL` when configured.

Gunakan `/battery` untuk melihat sisa daya.
Pada Linux, bot juga mengirim satu alert saat baterai yang tidak sedang diisi
melewati ambang 20%, 10%, dan 5%. Docker Compose memasang `/sys` host secara
read-only agar container dapat membaca status baterai; ambang dan interval cek
dapat diubah melalui variabel di atas.

## TikTok Upload

Completed clips can be queued to `@titikbalikislami` from the dashboard. Open the
TikTok connection panel and click **Login TikTok sekali**, finish login/CAPTCHA in
the visible browser, and wait until ClipForge confirms the target profile. TikTok
uses its own Chrome CDP port (`9444` by default), separate from YouTube. A cookie
is never treated as sufficient proof of login: ClipForge validates that the active
browser account owns the configured handle, then atomically saves the complete
Playwright storage-state. Then
use **Kirim TikTok** on one reviewed clip or **TikTok 2 terbaik** for a sequential
batch. The safe default is **Only you**. Public automation requires both
`TIKTOK_DEFAULT_VISIBILITY=public` and `TIKTOK_ALLOW_PUBLIC_AUTO_UPLOAD=true`;
the rights, context, caption, sound, account, and submission checks still apply.
The uploader aborts before selecting a file if it cannot prove that the browser
owns `@titikbalikislami`, and stores its queue in
`backend/data/tiktok_uploads.json`.

For Islamic Shorts, the render and upload pipeline assigns a stable series from
the actual title, hook, and core message: **Tanya Jawab Islam** for explicit
questions, **Panduan Ibadah** for contextual corrections, **Nasihat & Hikmah**
for reflective advice, or **Kajian Islam Ringkas** as the neutral fallback. A
speaker merely being called ustadz does not classify a clip as Q&A. The opening
card carries the series identity, while the hook, restrained visual recipe,
non-coercive CTA, TikTok caption, and experiment ID are saved with the clip.
After a confirmed upload, use **Catat performa TikTok** on the clip card to
record views, full-watch rate, shares, saves, and followers gained so results can
be compared per series. These are measurement tools, not a promise of FYP,
followers, or monetization.

TikTok may keep the Post button disabled while the browser finishes processing
the selected file. `TIKTOK_POST_READY_TIMEOUT_MS` controls how long ClipForge
waits for that asynchronous step (default: `300000`, or five minutes). Progress
changes are written to the upload job log; ClipForge clicks Post only after the
button is visible and enabled.
If Chrome reports a transfer error after the file has already reached TikTok,
ClipForge resumes **Continue editing** and verifies that draft instead of clicking
**Discard** or sending the same file again. A matching post already found in
Studio is treated as recovered confirmation, preventing duplicate retries.

TikTok login defaults to `TIKTOK_LOGIN_METHOD=google`. ClipForge selects
**Continue with Google** in the regular host Google Chrome, then waits for the
user to choose `TIKTOK_TARGET_EMAIL` and finish login. ClipForge saves the
browser session only after the active TikTok profile is verified against
`TIKTOK_TARGET_HANDLE`. `scripts/recreate-compose-up.sh` preserves and reuses
that saved session. When a session is already present it does not start login
again. Normal uploads can reuse a dedicated host-owned Chrome profile over CDP
while its window stays minimized in the background. Set
`SOCIAL_BROWSER_SHARED=true` and point `TIKTOK_CDP_URL` at `YOUTUBE_CDP_URL`
(or forwarding ports for that same browser) to use one Chrome window with a
YouTube Studio tab and a TikTok Studio tab. Keep both platforms' CDP cookie
hydration disabled: shared mode preserves the active browser login, including
when an older deployment still sets the TikTok hydration flag. The dedicated
desktop profile must be owned only by the desktop user; backend Chromium must
never open that same directory with a different user/keyring. The window only
needs user attention for the first login, CAPTCHA, or a genuinely expired
session. Set `TIKTOK_UPLOAD_USE_CDP=false` only to troubleshoot with a copied
headless storage-state; some TikTok sessions reject that separate context.

Clip cleanup is cross-platform safe: the local render is retained until both the
matching YouTube and TikTok uploads are genuinely confirmed. A failed, queued,
cancelled, or dry-run TikTok upload never authorizes automatic deletion.

## YouTube Studio Upload

Fendy Clipper can upload completed clips to YouTube Studio with Playwright. The
uploader uses a saved browser session, so you log in manually once and the
dashboard or Telegram bot can queue uploads afterwards.

Docker login:

```powershell
docker compose exec backend python youtube_uploader.py login
```

On Linux, prepare the desktop bridge before starting/recreating Docker so the
headed login window can use the active `DISPLAY` and Xauthority:

```bash
./scripts/prepare-youtube-gui-runtime.sh
```

`recreate-compose-up.sh` and `run-youtube-cdp-cli.sh` start a small host-side
watcher automatically. It refreshes the bridge when Mutter rotates the
Xauthority cookie (for example after locking, logging out, or restarting the
desktop), so headed YouTube and TikTok login windows do not keep using a stale
cookie. On systemd desktops the watcher runs as the transient user service
`clipforge-gui-bridge.service`; other Linux hosts use a detached process. For a manually started stack, use
`./scripts/prepare-youtube-gui-runtime.sh --start-watcher` once from the active
desktop session.

To restore the Compose stack and the persistent YouTube/TikTok browser profiles
automatically after the first desktop login following a reboot, install the
user service once:

```bash
./scripts/install-autostart.sh
```

The installer enables `clipforge-autostart.service` and
`clipforge-social-browser.service`. Docker's restart policy restores the
containers, while the browser service supervises one persistent, minimized
Chrome profile containing both YouTube Studio and TikTok Studio. If Chrome is
closed or the desktop starts again after a reboot, systemd opens the same
profile automatically. The saved cookies and Playwright storage-state are
reused; another manual login is only needed when Google/TikTok revokes the
session or requires a new CAPTCHA.

Optional blocked-video maintenance runs on the host using
`deploy/clipforge-youtube-blocked-cleanup.timer` and the existing Chrome CDP
session. Set `YOUTUBE_BLOCKED_CLEANUP_ENABLED=true` only when permanent deletion
of fully blocked videos is authorized. The timer checks about every 12 hours,
skips active uploads, and checks Videos, Shorts and Live. It preserves Private,
scheduled and draft videos, partial regional blocks, ordinary copyright claims
and limited monetization. It rechecks each exact video immediately before the
native Studio delete confirmation, deletes at most five per pass, and records
success only after independent, exact-ID uploader-deletion evidence. An
incomplete scan or an unavailable session/API authorizes no deletion. It never
starts a second Chrome profile or imports cookies. Audit reports are in
`backend/data/youtube-blocked-cleanup/`; source media remains untouched.

For a read-only scan, run
`backend/.venv/bin/python backend/youtube_blocked_cleanup.py --force`.
The host virtualenv needs `playwright` and `imageio-ffmpeg`. Link both maintenance
units with `systemctl --user link "$PWD/deploy/clipforge-youtube-blocked-cleanup.service" "$PWD/deploy/clipforge-youtube-blocked-cleanup.timer"`,
then run `systemctl --user daemon-reload` and
`systemctl --user enable --now clipforge-youtube-blocked-cleanup.timer`.
Disable with `systemctl --user disable --now clipforge-youtube-blocked-cleanup.timer`.

Alternatively, reuse a Chromium/Chrome profile that is already logged in to the
target YouTube channel by setting:

```env
YOUTUBE_CHROMIUM_USER_DATA_DIR=/path/inside/container/to/chromium-user-data
YOUTUBE_CHROMIUM_PROFILE_DIRECTORY=Default
YOUTUBE_ALLOW_CHROMIUM_PROFILE_UPLOAD=true
YOUTUBE_CDP_URL=http://127.0.0.1:9222
YOUTUBE_UPLOAD_USE_CDP=false
YOUTUBE_UPLOAD_FORCE_CDP=false
YOUTUBE_UPLOAD_STORAGE_STATE_FIRST=true
YOUTUBE_CDP_MAX_UPLOAD_MB=256
YOUTUBE_TARGET_CHANNEL=ryuundyofficial
YOUTUBE_TARGET_EMAIL=fendysketsa@gmail.com
YOUTUBE_TARGET_CHANNEL_ID=UCAOZF9Qzj6DYoXKtLnP4UUQ
YOUTUBE_STUDIO_URL=https://studio.youtube.com/channel/UCAOZF9Qzj6DYoXKtLnP4UUQ
```

The recommended flow is one-time login, then normal Playwright uploads:

1. Mount or point `YOUTUBE_CHROMIUM_USER_DATA_DIR` to a Chromium/Chrome profile
   that is already logged in, or run the login command once.
2. Click **Login Sekali** in the dashboard/Telegram. The backend validates the
   account/channel and saves `YOUTUBE_PLAYWRIGHT_STATE`.
3. Uploads run with Playwright storage-state first, without supervisor/CDP.

CDP is optional now. Use **Ambil Cookies CDP** only if you intentionally want to
copy cookies from an already-open Chrome remote debugging session. The legacy
`./scripts/recreate-compose-up.sh` and `./scripts/reset-youtube-cdp-profile.sh`
helpers remain available for CDP recovery, but normal uploads no longer depend
on them. Uploads are cancelled before file selection if the session does not
appear to belong to `ryuundyofficial` or `fendysketsa@gmail.com`.

Local login:

```powershell
cd backend
.\.venv\Scripts\python.exe youtube_uploader.py login
```

Enable **Auto Upload YouTube** before starting a clipping job to automatically
queue the highest-scored clips when processing finishes. After a job completes,
you can also use **Upload 2 terbaik** or the per-clip YouTube button in the
dashboard. In Telegram, use **Upload Clip Ini ke YouTube** or **Upload 2
Terbaik ke YouTube**. Batch uploads automatically pick the highest-scored clips,
select the configured playlist, and verify the saved session appears to be the
configured target channel before uploading. Uploads are processed one at a time
and persisted in `backend/data/youtube_uploads.json`.

The dashboard's **Perbarui** action records a post-publish performance snapshot.

Viral CC discovery accepts sources from channels with any view count. Reach and
views/day are recorded as distribution signals, but they do not gate discovery
or stand in for content quality. Ranking is content-first: Islamic information
value, niche relevance, Indonesian-language confidence, and editorial opportunity
dominate; momentum only breaks close scores. Enable
`VIRAL_CC_REQUIRE_MOMENTUM=true` only when an operator deliberately wants the
optional `VIRAL_CC_MIN_VIEWS` and `VIRAL_CC_MIN_VIEWS_PER_DAY` campaign filter.
Source history still stores views, views/day, age, and momentum for later audits.

Auto Viral uses the YouTube Data API route for both dashboard searches and
scheduled campaigns. It reads the regional `mostPopular` chart as a live topic
signal, adds relevant Indonesian topics to the Creative Commons search, then
ranks only sources that still pass Islamic information, niche relevance, language,
HD, and rights preflight checks. Generic horror or podcast entertainment is
excluded unless metadata clearly frames it as Islamic explanation or ethical
reflection. The chart itself is not treated as permission to reuse a video.
The default dashboard preset mixes the full Islamic/religious catalog: politics
and public affairs, podcasts and dialogue, Qur'an/hadith reflection, Muslim
family/lifestyle, interfaith culture, faith stories, practical guidance, mental
health, halal finance, fiqh, and history. A focused theme can still be selected.
It sends a relevance-ordered Creative Commons query with the
YouTube `long` duration filter, then revalidates that every result is over 20
minutes using `videos.list` metadata. Within that pool, ClipForge ranks overall clipping opportunity so a smaller
source with a stronger informative story can beat a higher-view but shallow source.
Rendered Shorts then use a content lane—Qur'an/hadith, politics, podcast, history,
practical guidance, or faith reflection—to select motion, editorial-card labels,
pacing, and restraint.

The optional `News Hot` series adds up to three separate one-Short attempts per
Jakarta date, interleaved with the main cron rotation. Enable
`AUTO_VIRAL_SCHEDULE_NEWS_HOT_ENABLED=true` and set
`AUTO_VIRAL_SCHEDULE_NEWS_HOT_DAILY_LIMIT=3`. Sources must concern Indonesian
politics/public policy and have a known upload date within two days; adaptive
search cannot relax this freshness gate. Upload date does not establish event
date or verify a claim. The RYUUNDY brief requires a complete story, causes,
consequences for people, clear attribution, and a constructive takeaway.
News outputs remain local for human fact/context/rights review before upload;
reviewed uploads route to `News`. Failed or cancelled attempts consume their
daily slot, so the maximum is enforced without forcing weak clips. Main upload
targets and public release limits remain separate. Uploads reuse the matching
playlist in Studio. Cron uploads can also create it once when an exact search confirms it is
missing. Creation must produce the exact playlist row, then its checkbox and
saved selection must be confirmed before the upload advances. An uncertain
Create response stops the upload without repeating Create.
Activate changes with the standard Compose update/rebuild command in the
deployment section below, after current work finishes.

Cron jobs persist their niche as `scheduled_theme_key`; paired Shorts and Longs
share it for playlist routing (for example, Drama China, Drama Korea, Gaming,
Podcast, Sepak Bola, and Sejarah, Geografi & Budaya Nusantara). The history lane
uses documentary questions about places, trade, colonial decisions and cultural
heritage, preserving the source's distinction between facts, interpretation and
myth. It participates in cron rotation; manual discovery keeps its own catalogue.
Playlist creation permission is persisted on cron upload records and passed as
`--create-missing-playlist`; manual uploads do not create missing playlists.
Older/manual jobs retain content-based routing.

Cron-only adaptive discovery is enabled by
`AUTO_VIRAL_SCHEDULE_DYNAMIC_EDITORIAL_ENABLED=true`. It searches across
channels without channel-ID restrictions, rotates 18 Indonesian preacher search
seeds alongside generic discovery, and researches up to 12 actual subniches
each Jakarta calendar month from fresh Studio demand, Google Trends RSS and
YouTube's Indonesia popular chart, plus two bounded current-month searches for
Indonesian kajian and practical knowledge. Monthly subjects must match the title/query;
music-chart entries and active/upcoming broadcasts are excluded. Empty or failed
research retries after six hours while ordinary cron discovery continues.
The editorial calendar prioritizes preparation during the 30 days before
Ramadan (40% of ordinary cron campaigns), Ramadan (75%), its final ten nights,
Lebaran and hajj/kurban. It also covers Independence Day, year-end reflection
and school holidays. Hijri dates use Umm al-Qura estimates for editorial planning;
local official religious dates remain authoritative. These are campaign shares,
not promised upload counts. The monthly plan, retry checkpoint and rotation
counter survive rebuilds in `backend/data/cron_editorial_policy.json`.
`GET /api/automation/viral-cc/editorial-policy` reports the plan and current
season without starting work. Manual generation keeps its selected workflow;
daily quotas, rights checks, political holds and Long QC still apply.

Dashboard polling uses `?dashboard=true` on the YouTube/TikTok upload lists.
This view omits unused performance snapshot arrays and shortens terminal logs
while retaining queue/retry/claim indicators; active upload logs remain complete.
The default list and YouTube detail endpoint retain full evidence, and saved
checkpoints remain complete. Concurrent identical frontend reads share one
request without caching finished responses. Hidden tabs skip frequent status
polling, and the duplicate 250 ms cleanup timer has been removed.
Validated model checkpoints use Pydantic's native JSON serializer; daily quota
snapshots include only the accounting fields. Renderer workers run in owned
process sessions so cancellation/error/finalization also releases encoder
children without signalling shared browser sessions. Standard startup verifies
these capabilities through `GET /api/runtime/optimization`.

When a queue response is lost, the dashboard retries serialized recovery up to
three times, checking persisted upload records between attempts. It preserves
the duplicate guard if recovery remains unavailable and names the affected
platform in its connection message.

Enable the internal cron-style scheduler in `.env` (restart the backend after
changing these values):

```env
YOUTUBE_DATA_API_KEY=your_google_api_key
AUTO_VIRAL_SCHEDULE_ENABLED=true
AUTO_VIRAL_SCHEDULE_RUN_ON_STARTUP=true
AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT=false
AUTO_VIRAL_SCHEDULE_RUN_KEY=trend-expansion-daily-19s1l-v7
AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS=false
AUTO_VIRAL_SCHEDULE_RETRY_DELAY_MINUTES=5
AUTO_VIRAL_DAILY_UPLOAD_LIMIT=20
AUTO_VIRAL_DAILY_SHORT_UPLOAD_TARGET=19
AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET=1
AUTO_VIRAL_BOOT_DELAY_MINUTES=30
AUTO_VIRAL_POST_CLIP_UPLOAD_DELAY_MINUTES=0
AUTO_VIRAL_CYCLE_DELAY_HOURS=24
AUTO_VIRAL_SCHEDULE_NICHE=kindness_social_good
AUTO_VIRAL_SCHEDULE_RANDOMIZE_THEMES=true
AUTO_VIRAL_SCHEDULE_TREND_EXPANSION_ENABLED=true
AUTO_VIRAL_SCHEDULE_TREND_MIN_SCORE=18
AUTO_VIRAL_SCHEDULE_TREND_SEED_LIMIT=5
AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_ENABLED=true
AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_LIMIT=10
AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_CACHE_TTL_SECONDS=900
AUTO_VIRAL_SCHEDULE_GOOGLE_TRENDS_TIMEOUT_SECONDS=8
# Kosong = chart regional lintas kategori khusus cron.
AUTO_VIRAL_SCHEDULE_TREND_VIDEO_CATEGORY_ID=
AUTO_VIRAL_SCHEDULE_TREND_QUERIES=
AUTO_VIRAL_SCHEDULE_HUMOR_ENABLED=true
AUTO_VIRAL_SCHEDULE_HUMOR_EVERY_RUNS=4
AUTO_VIRAL_SCHEDULE_HUMOR_MIN_SCORE=24
AUTO_VIRAL_SCHEDULE_HUMAN_EDITOR_ENABLED=true
AUTO_VIRAL_SCHEDULE_CONTEXTUAL_AUDIO_ENABLED=true
AUTO_VIRAL_SCHEDULE_SOCIAL_CARD_ENABLED=true
AUTO_VIRAL_SCHEDULE_SOCIAL_CARD_PERCENT=30
AUTO_VIRAL_SCHEDULE_REACTION_AVATAR_ENABLED=true
AUTO_VIRAL_SCHEDULE_REACTION_AVATAR_PERCENT=15
AUTO_VIRAL_SCHEDULE_PERFORMANCE_WINNER_ENABLED=true
AUTO_VIRAL_SCHEDULE_PERFORMANCE_WINNER_SHARE_PERCENT=75
AUTO_VIRAL_SCHEDULE_PERFORMANCE_LOOKBACK_DAYS=14
AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_SAMPLES=3
AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_MEDIAN_VIEWS=1000
AUTO_VIRAL_SCHEDULE_PERFORMANCE_MIN_LIFT=1.5
AUTO_VIRAL_SCHEDULE_SUBSCRIBE_PULSE_ENABLED=true
AUTO_VIRAL_SCHEDULE_REQUIRE_CREATIVE_COMMONS=false
AUTO_VIRAL_SCHEDULE_VIDEO_COUNT=19
AUTO_VIRAL_SCHEDULE_CLIPS_PER_VIDEO=1
AUTO_VIRAL_SCHEDULE_PAIRED_LONG_ENABLED=true
AUTO_VIRAL_SCHEDULE_PAIRED_LONG_COUNT=1
AUTO_VIRAL_SCHEDULE_PAIRED_LONG_SECONDS=300
AUTO_VIRAL_SCHEDULE_PAIRED_LONG_AUTO_PUBLIC=true
AUTO_VIRAL_SCHEDULE_MIN_VIEWS=1000
AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_YOUTUBE=true
AUTO_VIRAL_SCHEDULE_AUTO_UPLOAD_TIKTOK=true
AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_CONFIRMED=true
AUTO_VIRAL_SCHEDULE_SOURCE_RIGHTS_EVIDENCE="Referensi izin komersial audio visual dari pemilik sumber"
AUTO_VIRAL_SCHEDULE_CREATOR_PERSPECTIVE="Perspektif manusia yang akan ditanam sebagai kontribusi editorial pada setiap clip"
YOUTUBE_DEFAULT_VISIBILITY=public
YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD=true
TIKTOK_DEFAULT_VISIBILITY=public
TIKTOK_ALLOW_PUBLIC_AUTO_UPLOAD=true
VIRAL_CC_TREND_VIDEO_CATEGORY_ID=25
```

The background lifecycle waits until machine uptime reaches the boot delay, tries
the configured source target, then queues every quality-gated result with the
configured YouTube and TikTok visibility. A non-empty partial result is valid: if
only one strong clip survives the safety, editorial, rights, render, and growth
gates, that one clip is still uploaded. With
`AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT=false`, the next discovery cycle is calculated
from the time the previous run actually finishes. If the laptop is off when a cycle
becomes due, it catches up after the next boot grace period. Active runs never
overlap. Upload checkpoints survive a backend restart or shutdown, so a completed
clip resumes at the upload phase without clipping the same source again or
duplicating a confirmed upload.

`AUTO_VIRAL_SCHEDULE_TREND_EXPANSION_ENABLED` is cron-only. Its dual live-trend
radar reads the official Google Trends RSS feed and the YouTube Data API
`mostPopular` chart for region `ID` without the normal single-category
restriction. It also reads the authenticated YouTube Studio Trends card
**Yang dicari orang-orang** every six hours. Studio ideas are query-only,
low-priority references: they add no ranking points, must match the active
RYUUNDY theme, and protected-film wording is rewritten as discussion/story
intent. The owner-provided 2026-10-30 screenshot is only a 45-day bootstrap and
expires automatically as live Studio data replaces it. Current Indonesian
search/video topics become the first discovery queries on every cycle, while the
built-in safe cross-topic catalogue remains a fallback. Google RSS refreshes
every fifteen minutes, Studio every six hours, channel demand covers the latest
28 days, and all windows follow the server calendar automatically across months
and years. If a live source is unavailable, the remaining sources keep working.
`AUTO_VIRAL_SCHEDULE_TREND_QUERIES` is optional and can stay empty;
there is no need to paste reference topics repeatedly. Dashboard/manual discovery
keeps its existing niche catalogue.
Trend titles are inspiration only: source-rights, language, age, HD, safety,
AI/editorial, platform-check, and upload-confirmation gates still run before a
local file can be deleted.

The cron rotation includes a dedicated `gaming_story` lane for Roblox,
Minecraft, mabar, obby, roleplay, and other gameplay that contains a real player
goal, turn, reaction, and payoff. Every scheduled source has a hard 1,000-view
floor. When at least three recent gaming uploads clear a 1,000-view median and
beat the other lanes by 1.5x, the performance winner owns 75% of cron runs; the
remaining 25% still explores other safe themes. This preference is calculated
from recorded public performance and never changes manual jobs.
`AUTO_VIRAL_SCHEDULE_HUMAN_EDITOR_ENABLED` adds source-grounded human
story judgment to candidate ideas, while
`AUTO_VIRAL_SCHEDULE_CONTEXTUAL_AUDIO_ENABLED` gives only cron-owned Shorts a
quiet, ducked CC0 instrumental and sparse semantic SFX. Manual jobs retain their
normal audio policy, and serious/reverent clips can still suppress music/effects.
`AUTO_VIRAL_SCHEDULE_SOCIAL_CARD_ENABLED` gives a deterministic percentage of
eligible Islamic/football cron Shorts a source-derived portrait/card layout.
It never fabricates comments or social proof, and it never changes manual jobs
or paired Long Stories.
`AUTO_VIRAL_SCHEDULE_REACTION_AVATAR_ENABLED` adds a second cron-only variant
for reaction-friendly, non-reverent topics. A persistent disclosed virtual host
appears above the source video with local blink/head motion and speech-window
mouth animation; it does not replace source audio or claim phoneme-perfect lip sync.
`AUTO_VIRAL_SCHEDULE_SUBSCRIBE_PULSE_ENABLED` adds one silent 1.45-second
subscribe/follow cue after the initial value beat in eligible cron Shorts. It
stays above the subtitle safe area, does not extend the clip, and suppresses the
older end-card CTA so the request is not repeated.
The gaming lane also searches BANGJBLOX through its exact YouTube Channel ID as
an alternative source. This is discovery priority only, never a rights whitelist:
the 1,000-view floor, source-rights and Content ID checks, score floor, editorial
safety, and final QC still apply to every selected video.

Scheduled uploads have a configurable hard per-platform limit capped at twenty
unique clips for each Asia/Jakarta calendar date. The production mix is nineteen
YouTube Shorts plus one paired Long Story. Active uploads reserve their slots, while retries of
the same clip do not consume another slot. When the limit is reached, the durable
batch is held until 00:01 WIB on the next date; if the laptop is off, it resumes
from that checkpoint after the laptop and backend are running again.

YouTube does not publish one guaranteed numeric daily limit for every channel;
the effective limit varies with feature eligibility, region, and channel history.
If Studio reports its own rolling 24-hour upload limit before all twenty uploads
finish, ClipForge preserves the remaining batch and resumes after the platform
window reopens instead of repeatedly submitting duplicate uploads.

`AUTO_VIRAL_SCHEDULE_RUN_KEY` identifies the schedule configuration in durable
history. Change it when schedule semantics change. It also distinguishes boot
attempts when `AUTO_VIRAL_SCHEDULE_ONCE_PER_BOOT=true` is used.

`AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS` is disabled by default. If explicitly
enabled, it may retry campaign-level failures that happen before a platform target
finishes. Once a YouTube or TikTok attempt returns failed, cancelled, or lacks final
platform confirmation, that clip/platform target is held as terminal and is not
queued again automatically. An operator can still retry it manually after checking
the platform for a possible draft or duplicate. The source count remains a quality
target, not a minimum required before upload.

The schedule status and recent logs remain visible in **Radar Viral Otomatis**, but
no headed upload browser is opened when `YOUTUBE_HEADLESS=true` and CDP upload is
disabled. Automatic upload is activated only when the operator explicitly records
source-rights confirmation, a traceable evidence reference, and a human-authored
creator perspective. Disabling `AUTO_VIRAL_SCHEDULE_REQUIRE_CREATIVE_COMMONS`
only removes the CC-label filter; explicit reupload prohibitions and elevated
rights-risk sources remain blocked. Without a complete rights profile, clipping
can continue but the upload phase is held. Public publication occurs only when its
platform-specific visibility and explicit public-auto-upload switch are both enabled.

When `YOUTUBE_DATA_API_KEY` is configured, the backend also starts a lightweight
performance collector. Every six hours it batches up to 200 due uploads into
groups of 50 video IDs, records public views/likes/comments, and updates the
existing series diagnosis. Fields entered manually from Studio—such as shown in
feed, stayed to watch, retention, shares, and subscribers gained—are carried
forward instead of being erased by a public refresh. Configure this with
`YOUTUBE_PERFORMANCE_AUTO_REFRESH`,
`YOUTUBE_PERFORMANCE_AUTO_REFRESH_INTERVAL_SECONDS`, and
`YOUTUBE_PERFORMANCE_AUTO_REFRESH_MAX_UPLOADS`.
Set `YOUTUBE_DATA_API_KEY` for public views/likes/comments. For the complete
20K/20 feedback loop, create an OAuth grant with the read-only YouTube Analytics
scope and configure:

```env
YOUTUBE_ANALYTICS_CLIENT_ID=
YOUTUBE_ANALYTICS_CLIENT_SECRET=
YOUTUBE_ANALYTICS_REFRESH_TOKEN=
```

With OAuth configured, snapshots also include engaged views, average view
duration/percentage, shares, and video-attributed subscriber gains. Secrets are
read only by the backend and are never returned by the API.

For safer reuse, URL jobs require explicit Creative Commons metadata before
download and an explicit confirmation that the user owns or has provable
commercial permission for the complete audio and visual work. A CC label is
license metadata, not proof that the uploader owns every element in a recording.
Viral search rejects live/upcoming, age-restricted, and non-public sources. A
manually selected CC source that looks like a fan/support/reupload/archive account or
TV/film/music recording is treated as a blocking risk signal rather than a Content ID
result. A broadcaster/media/studio word in the channel name alone is only a review
warning and does not block a valid CC source. The web interface exposes both decisions
while the link is being checked and disables only blocked sources before download, so an
obviously rejected source does not consume a render job. A rejected source is not rebuilt
as a whole job: it must be replaced with a
source whose commercial audio and visual rights can be demonstrated. Clip repair is
strictly scoped to one already-rendered clip and never reprocesses the complete source.
Owned broadcaster/media/studio channels can be configured in
`YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS` as a comma-separated exact Channel ID allowlist.
Use it only for channels you own or for which you hold documented commercial audio and
visual reuse rights. It suppresses the name-based heuristic, not YouTube Studio Checks,
and does not clear third-party material that may exist inside a video.
Channels studied only for editorial patterns can be placed in
`YOUTUBE_REFERENCE_ONLY_SOURCE_CHANNEL_IDS` (preferred) or
`YOUTUBE_REFERENCE_ONLY_SOURCE_HANDLES`. ClipForge may learn general hook, pacing,
conversation, and payoff structures from them, but rejects their uploads as production
sources and asks for the original episode plus provable rights. Podcast Ploudrest is
registered this way: its fast setup → contrast → authentic reaction pattern may activate
the restrained `banter_payoff` edit, while its footage, headline bar, wording, branding,
and caption layout are never copied.
CC BY attribution is appended to the YouTube
description, while rendered MP4 files do not inherit source container metadata or
chapters. New renders also carry a monetization-readiness audit; upload is blocked
when source-rights confirmation or minimum substantive-edit evidence is absent.
This is a preflight, not a promise of YPP approval, because YouTube also reviews
the channel as a whole.

During upload, Playwright waits for YouTube Studio Checks and applies a zero-active-
claim policy: every detected Content ID/copyright claim cancels that clip's workflow before
the final Save/Publish action, including claims currently described as having no
impact and claims on Shorts under one minute. Sibling clips from the same source
remain queued and receive their own Studio Checks. No replacement or alternate
production mode is queued automatically for a real Studio claim. A claimed upload is no longer saved
as a Private fallback. Private auto uploads do not hold the whole queue while
Studio still reports Checks as pending: the workflow checks for an explicit claim,
continues as Private, then checks once more immediately before Save. Public and
Unlisted uploads still require completed Checks. Because Content ID can apply a
later claim, review Private uploads before publishing. When Fendy Clipper replaces a realistic backdrop, it also
selects YouTube's altered-content disclosure before continuing. Review the
Restrictions and monetization columns before publishing.
This reduces risk but cannot guarantee a video will never receive a future claim.
The policy snapshot was rechecked on 2026-09-23. YouTube says that starting
2026-09-24 a new Short over one minute with an active Content ID claim will no
longer be automatically blocked and may remain playable. ClipForge deliberately
keeps its stricter zero-active-claim publication workflow because a playable
claimed Short can still carry rights and monetization consequences.

Optional YouTube upload configuration:

```env
YOUTUBE_HEADLESS=true
YOUTUBE_CHROMIUM_USER_DATA_DIR=
YOUTUBE_CHROMIUM_PROFILE_DIRECTORY=Default
YOUTUBE_ALLOW_CHROMIUM_PROFILE_UPLOAD=true
YOUTUBE_CDP_URL=http://127.0.0.1:9222
YOUTUBE_UPLOAD_USE_CDP=false
YOUTUBE_UPLOAD_FORCE_CDP=false
YOUTUBE_UPLOAD_STORAGE_STATE_FIRST=true
YOUTUBE_CDP_MAX_UPLOAD_MB=256
YOUTUBE_DEFAULT_VISIBILITY=private
YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD=false
YOUTUBE_MADE_FOR_KIDS=false
YOUTUBE_DEFAULT_TAGS=viralindonesia,trendingindonesia,kontenpilihan
YOUTUBE_DEFAULT_PLAYLIST=Islam
YOUTUBE_PLAYLIST_SELECT_ATTEMPTS=3
YOUTUBE_POLICY_REVIEW_DATE=2026-09-23
YOUTUBE_GENERATED_CONTENT_MAX_SIMILARITY=0.58
YOUTUBE_POLICY_REVIEW_INTERVAL_DAYS=180
YOUTUBE_TARGET_CHANNEL=ryuundyofficial
YOUTUBE_TARGET_EMAIL=fendysketsa@gmail.com
YOUTUBE_TARGET_CHANNEL_ID=UCAOZF9Qzj6DYoXKtLnP4UUQ
YOUTUBE_STUDIO_URL=https://studio.youtube.com/channel/UCAOZF9Qzj6DYoXKtLnP4UUQ
YOUTUBE_CHANNEL_RECOVERY_MODE=false
YOUTUBE_RECOVERY_SHORT_MAX_SECONDS=60
YOUTUBE_RECOVERY_PUBLIC_MIN_GAP_HOURS=20
YOUTUBE_RECOVERY_NICHE=islamic_practical_life
YOUTUBE_TITLE_BLOCKED_TERMS=ngeruti,turyanya,bintah
YOUTUBE_PUBLIC_PAUSE_UNTIL=
YOUTUBE_AUTO_UPLOAD_COUNT=2
YOUTUBE_PUBLIC_DAILY_LIMIT=2
YOUTUBE_PUBLIC_MIN_GAP_HOURS=6
YOUTUBE_PUBLISH_TIMEZONE=Asia/Jakarta
YOUTUBE_REQUIRE_COPYRIGHT_CHECKS=true
YOUTUBE_PRIVATE_FAST_CHECKS=true
YOUTUBE_PRIVATE_SKIP_PENDING_CHECKS=true
YOUTUBE_COPYRIGHT_HIGH_RISK_TERMS=islam itu indah,transcorp,trans tv,trans7
YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS=
YOUTUBE_CONTINUE_WHEN_CHECKS_STUCK=false
YOUTUBE_CHECKS_TIMEOUT_SECONDS=3600
YOUTUBE_CHECKS_LONG_RUNNING_EXTENSION_SECONDS=1800
YOUTUBE_CHECKS_PROGRESS_LOG_INTERVAL_SECONDS=60
YOUTUBE_PRE_PUBLISH_REVIEW_TIMEOUT_SECONDS=900
YOUTUBE_RELOAD_AFTER_PUBLISH=true
YOUTUBE_RELOAD_AFTER_PUBLISH_DELAY_SECONDS=10
YOUTUBE_MANUAL_SUBTITLE_TEXT=FCN
YOUTUBE_ADD_MANUAL_SUBTITLE=true
YOUTUBE_SUBTITLE_TYPE_DELAY_MS=120
YOUTUBE_SUBTITLE_EDITOR_READY_DELAY_MS=2500
YOUTUBE_SUBTITLE_SEGMENT_READY_DELAY_MS=30000
YOUTUBE_SUBTITLE_AFTER_TYPE_DELAY_MS=2000
YOUTUBE_UPLOAD_TIMEOUT_SECONDS=5400
YOUTUBE_STUDIO_NAV_TIMEOUT_MS=30000
YOUTUBE_DIRECT_UPLOAD_NAV_TIMEOUT_MS=18000
YOUTUBE_DIRECT_UPLOAD_INPUT_TIMEOUT_MS=15000
YOUTUBE_ALLOW_DIRECT_UPLOAD_PAGE_FALLBACK=true
YOUTUBE_DRY_RUN=false
```

Set `YOUTUBE_CHANNEL_RECOVERY_MODE=true` saat reach channel sedang turun. Mode
ini mengunci auto-upload ke satu kandidat, satu niche, maksimal satu publikasi
per hari, jeda sedikitnya `YOUTUBE_RECOVERY_PUBLIC_MIN_GAP_HOURS`, serta menahan
Short yang melewati `YOUTUBE_RECOVERY_SHORT_MAX_SECONDS` atau memiliki judul
rusak. `YOUTUBE_PUBLIC_PAUSE_UNTIL` dapat menahan slot sampai waktu ISO 8601
tertentu. Semua upload tetap Private-first; tindakan Public di YouTube Studio
harus tetap mengikuti pesan slot yang tampil di ClipForge.

Output baru membawa identitas `FENDY AUDIT` pada video, ID audit di sidecar/deskripsi upload, dan blueprint pertumbuhan Codex untuk acquisition, retention, conversion, serta returning viewers. Blueprint adalah rencana eksperimen terukur, bukan jaminan view atau subscriber.

Use `YOUTUBE_DRY_RUN=true` to test the Playwright flow without pressing the
final publish/save button.

## Local Development

Start backend:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8010
```

Start frontend in another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:3000`.

## CLI Usage

The backend can also run without the UI:

```powershell
cd backend
.\.venv\Scripts\python.exe clipper.py "https://www.youtube.com/watch?v=..." --top 5 --min 25 --max 180
```

Quick test on the first 180 seconds:

```powershell
.\.venv\Scripts\python.exe clipper.py "https://www.youtube.com/watch?v=..." --model Systran/faster-whisper-base --analyze-seconds 180 --top 1
```

Create one non-Short cinematic Long Story targeting 5–10 minutes (300–600 seconds):

```powershell
.\.venv\Scripts\python.exe clipper.py "URL" --clip-mode highlight_5m --compilation-target 600 --min 30 --max 90 --visual-mode auto_fyp --ai-enabled
```

Outputs are written under `backend/outputs/`.

## API

```text
GET    /api/health
POST   /api/jobs
GET    /api/jobs
GET    /api/jobs/{job_id}
DELETE /api/jobs
GET    /api/youtube/config
GET    /api/youtube/uploads
POST   /api/jobs/{job_id}/youtube-uploads
POST   /api/jobs/{job_id}/youtube-uploads/batch
GET    /outputs/<generated-file>
```

## Configuration

For Docker/server deployments, `NEXT_PUBLIC_API_BASE` must be the browser-accessible backend URL:

```env
NEXT_PUBLIC_API_BASE=https://api.example.com
```

The frontend also uses `BACKEND_API_BASE` internally for proxying API requests in Docker:

```env
BACKEND_API_BASE=http://backend:8010
```

### Optional FreeLLMAPI fallback

ClipForge can use a separately hosted FreeLLMAPI instance as an opt-in
OpenAI-compatible fallback when the primary LLM is temporarily unavailable.
It is disabled by default and never installs, starts, or sends data to an
external gateway automatically.

```env
FREELLMAPI_ENABLED=true
FREELLMAPI_BASE_URL=http://host.docker.internal:3001/v1
FREELLMAPI_API_KEY=freellmapi-your-unified-key
FREELLMAPI_MODEL=auto:reliable
```

Only transient failures (timeouts, rate limits, and server errors) use the
fallback. Invalid credentials, unsupported requests, and oversized/context
errors stop immediately. Requests above `FREELLMAPI_MAX_REQUEST_CHARS` are not
resent through the gateway, preventing one large prompt from consuming several
provider quotas.

## NVIDIA GPU Deployment

Perintah baku deployment proyek ini tetap:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Perubahan cron Long, profil tema RYUUNDY, dan audit alur ikut di-build ke image
backend yang juga dipakai telegram-bot. Startup memverifikasi source image;
healthcheck memeriksa strategi Long versi 2 dan tema yang diwajibkan. Tidak ada
skrip aktivasi tambahan. Pilihan aktif/nonaktif cron/Long dan checkpoint upload
yang sudah tersimpan tetap dipertahankan.

Long dapat membahas misteri, legenda/cerita rakyat, politik dalam negeri,
review makanan sehat, review makanan enak, dan tema RYUUNDY lainnya. Setiap
tema memiliki peran Short dan Long tersendiri. Politik masuk melalui profil
`domestic_politics`, terpisah dari News Hot pendek, dan hasilnya ditahan untuk
review fakta/konteks manusia. Legenda tidak dikemas sebagai fakta sejarah;
review makanan tidak mengarang angka gizi, harga, atau janji medis. Semua
Long tetap memerlukan sumber berizin dan alur utuh; ribuan views adalah target.

GPU access is enabled directly on the default `backend` service. After NVIDIA
Container Toolkit has been configured once, normal rebuilds need no wrapper or
additional Compose file:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

This is the single update/rebuild command for the complete application. It
replaces running separate feature activation scripts after every code change.
Compose 2.30 or later is required; this host uses `docker-compose` v5.5.0.

| Previously separate activation | Included in this command |
| --- | --- |
| Backend director, cron recovery, source limits, Long QC, thumbnails, upload retry and duplicate guards | All backend modules and Remotion dependencies are built into one image; startup verifies its source hashes and required libraries. |
| History cards, queue positions, upload submission recovery and privacy status UI | A fresh production frontend is built inside Docker; startup and HTTP healthchecks verify its build ID, assets and current UI features. |
| Telegram bot | Uses the exact backend image, waits for healthy backend and frontend, verifies their releases, then starts the bot. Its post-start check also runs for detached `up -d`. |

The mounted source trees are read-only verification inputs; the applications
execute code from the built images. If code changes while a build is running,
startup refuses that stale image: rerun the **same command**. Build manifests
and runtime reports distinguish built source from a verified running release.
Backend and bot reports are written under `backend/data/deployment/`.

Recreation retains persistent jobs, upload IDs, source review/QC, browser
sessions, Long settings and the saved cron ON/OFF selection. It does not retry
uncertain Post results or reset publication/review gates. Because this command
uses `--force-recreate`, an active process may be interrupted; existing startup
recovery uses its durable checkpoint. It does not promise uninterrupted uploads.

Do not run all old `.sh` files in sequence: some are one-time installation,
profile reset, cancellation or repairs for specific old media. Those actions
are separate from rebuilding the application. GPU drivers/toolkit, host Chrome
login and the host Git timer only need their setup commands when being installed
or deliberately changed. Ordinary updates use the single Compose command above.
The dependency and lifecycle behavior follows the official
[Compose startup](https://docs.docker.com/compose/how-tos/startup-order/) and
[lifecycle hook](https://docs.docker.com/compose/how-tos/lifecycle/) documentation.

GPU drivers and NVIDIA Container Toolkit are host prerequisites. Once the host
is configured, use the single standard Compose command above for every normal
deployment. No GPU wrapper, feature activation script or separate force-mode
command is required for application updates.

## Cron Drama China dan Korea

Cron menambahkan `chinese_drama_story` ke rotasi tema RYUUNDY. Lane
`korean_drama_story` disiapkan tetapi **nonaktif secara default**; hanya ikut jika
`AUTO_VIRAL_SCHEDULE_KOREAN_DRAMA_ENABLED=true` diaktifkan secara eksplisit.
Keduanya mempertahankan "satu momen, satu makna": konflik
keluarga/hubungan, pilihan tokoh, konsekuensi, perubahan kepercayaan, atau bangkit.
Penambahan tema tidak mengubah kuota harian maupun prioritas berdasarkan hasil
channel dan cooldown yang sudah ada.

Pencarian mengutamakan ulasan, analisis karakter dan narasi Bahasa Indonesia.
Asal drama serta nilai cerita harus tampak pada metadata; berita selebritas,
kompilasi adegan mentah dan tren di luar lane tidak dipilih. Gerbang bahasa,
sumber/lisensi, HD, preflight, batas dua proses per sumber, QC dan upload tetap
berlaku. Sumber yang gagal tetap mengikuti mekanisme skip/pengganti yang ada.

Short mengambil satu konflik dan payoff yang tuntas. Long memakai sumber serta
anchor Short yang sama untuk melengkapi konteks, motif tokoh dan akibat akhir.
Narasi tidak boleh menebak terjemahan, mengarang dialog/akhir cerita, atau
menyamakan tokoh dengan aktor. Metadata memakai `CeritaFiksi`, bukan `KisahNyata`
atau hashtag agama yang tidak didukung sumber. Jalur manual tetap seperti semula.

Status backend menyediakan `cron_drama_lanes` di
`GET /api/automation/viral-cc/schedule`. Aktifkan perubahan kode memakai perintah
Compose tunggal di bagian deployment; tidak ada skrip aktivasi drama tambahan.

## Automatic Git Commit And Push

Automatic commit/push starts only after **30 minutes without code changes**.
Every new edit, addition, deletion, staging change or manual commit restarts
that countdown. A lightweight timer observes the workspace once a minute;
observation does not stage, commit, fetch or push during the quiet period.
The countdown persists across service restarts. Its first observation begins
a fresh quiet period, including for deletions and files with preserved timestamps.

After the quiet period, additions, modifications and deletions are staged with
`git add -A`. Commit subjects describe the affected code area; the body lists
the actual staged files, line counts, and changed function names when present.
Messages are generated locally from Git's diff. They are not timestamp-only.
A clean tree does not create an empty commit. Network failures retain local
commits for retry after the workspace is still quiet.

Generated reports do not restart the coding countdown or create commits on
their own. Pending reports are included with the next actual code change.

Install for the logged-in desktop user (without sudo):

```bash
bash scripts/install-git-auto-sync.sh
systemctl --user status clipforge-git-auto-sync.timer
```

The job uses the existing Git identity and SSH configuration. It stays pinned
to `master`, waits during merges/rebases and active Git operations, and never
pulls, rebases or force-pushes a diverged branch. Runtime data, uploads, build
directories, login-state files and credentials are excluded. Credential-shaped
content and files over 20 MiB are held, including blobs in unpushed commits.
Existing tracked runtime snapshots are retained locally and are not removed.

Inspect or run the worker manually:

```bash
python3 scripts/git-auto-sync.py --dry-run
python3 scripts/git-auto-sync.py
cat .git/clipforge-auto-sync-status.json
journalctl --user -u clipforge-git-auto-sync.service -n 30 --no-pager
```

Disable future automatic runs with:

```bash
systemctl --user disable --now clipforge-git-auto-sync.timer
```

## Safety And Legal Notes

Fendy Clipper is intended for local workflows and content you are allowed to process. Make sure you have rights or permission to download, transform, and republish source videos. Follow YouTube terms and applicable copyright law.

### Copyright Strike Guard

A live copyright strike is not an editorial preference. Set these values in the
host `.env` (they survive rebuilds and are passed through `docker-compose.yml`):

```bash
CHANNEL_STRIKE_GUARD=true
CHANNEL_STRIKE_COUNT=1
CHANNEL_STRIKE_DATE=2026-12-07
CHANNEL_STRIKE_CLAIMANT=Dunia Farash ROBLOX
CHANNEL_STRIKE_EXPIRES_AT=2027-03-07      # Perkiraan. Cek Studio sebelum mematikan guard.
CHANNEL_STRIKE_GUARD_PRIVATE_FIRST=true
CHANNEL_STRIKE_GUARD_BLOCK_TERMS=roblox,dunia farash
CHANNEL_RECOVERY_EMERGENCY_STOP=false
```

While the guard is active:

- The recovery gate checks URL sources before download and again before sending
  a video to YouTube. A source requires an `ownership` entry for the exact video
  in `backend/data/youtube_source_rights.json` and matching channel metadata.
- `safe_youtube_visibility()` and `safe_upload_visibility()` force Private for
  every requested Public/Unlisted upload, in the API and in the uploader.
- Queued uploads re-check the guard at admission, so a hold added today also
  stops work created yesterday. Existing Public/scheduled records are demoted
  to Private with `publish_at` cleared right before the uploader starts.
  Original-only jobs (`long_animate`, story renders with no source URL) are
  unaffected.
- A saved Studio schedule that already went live is not fixed by admission
  checks. While the guard is active the backend runs a resumable sweep
  (`run_strike_guard_private_demotion_once`) over confirmed uploads whose
  `publish_at` is still ahead of the clock or whose video id is listed in
  `backend/data/copyright_hold_*.json`. Each item is demoted with
  `youtube_uploader.py make-private` on the same video id, verified by reload,
  and only then marked `cancelled` with `publish_at` cleared. It never
  re-uploads, never edits metadata and never deletes a video.
  `GET /api/channel-safety/status` → `scheduled_demotion` shows the current
  batch counters; `YOUTUBE_STRIKE_DEMOTION_BATCH` and
  `YOUTUBE_STRIKE_DEMOTION_INTERVAL_SECONDS` bound the load. Explicit operator
  holds are rechecked after one day to catch later visibility changes.
- `GET /api/channel-safety/status` returns the state (`off`, `active`,
  `awaiting_studio_verification`), remaining days, claimant and policy.
- The recovery cron reserves up to two original Shorts per Jakarta day in the
  Private lane. The original episode library, eSpeak NG, Motlab and FFmpeg run
  offline. Ollama `qwen3-vl:4b-instruct-q4_K_M` can direct fresh topics when there
  is enough memory. Decoded video and prop-contact checks run for every Short.
  Enable `AUTO_VIRAL_CRON_LOCAL_VISION_ENABLED` for an additional local image
  review when memory allows. The normal Compose build installs the renderer and voice.
  Check `/api/automation/viral-cc/life-stories` for its readiness. Each Short must
  pass 26–55 seconds, 1080×1920 at 30 FPS, subject and prop motion, and the existing
  AI Office approval. The operator releases the video after reviewing YouTube Checks.
- A recorded second or third strike, or `CHANNEL_RECOVERY_EMERGENCY_STOP=true`,
  holds YouTube video and Community submissions. The backend records the
  Telegram alert to the configured owner against the incident identity.

Leave `CHANNEL_STRIKE_GUARD=false` on a healthy channel: the normal rights gate
still applies, but own/licensed sources are not blocked.

#### Upload hold versus guard (read this before resuming)

Pausing YouTube uploads for a production pivot is an operator choice, and the
guard flag is a separate decision. They must not drift apart:

- `backend/data/youtube_upload_control.json` (`{"paused": true, ...}`) holds
  every YouTube submission at the upload boundary.
- While a strike is still on record and its window has not closed,
  `upload_resume_block_reason()` makes the combination "guard off + uploads
  running" impossible: both `create_youtube_upload_record()` and the uploader
  refuse with `409` and the exact fix (`CHANNEL_STRIKE_GUARD=true` + recreate).
  Only after `CHANNEL_STRIKE_EXPIRES_AT` may an unguarded resume proceed.
- `GET /api/channel-safety/status` therefore reports `risk`:

| `risk` | Meaning |
|---|---|
| `guarded` | Guard on; third-party reuse blocked and Private-first enforced. |
| `contained_by_upload_hold` | Guard off, but uploads are paused. Safe today, blocked from resuming until the guard returns. |
| `exposed` | Guard off, uploads not paused, strike still on record. Fix immediately. |
| `clear` | Guard off and the strike window has closed. |

`risk=off` is not a problem by itself; `risk=exposed` is. A weekly report that
only looks at `state` will raise false alarms during an intentional hold.

Do not expose the backend publicly without authentication, rate limits, request validation, quotas, and cleanup. The backend accepts URLs and runs expensive jobs.

## Editorial Elevation

Clip presentation has an operator-tunable intensity profile. It controls only
how much of the existing editing vocabulary a clip may use — never the source
clock, captions, audio, or facts.

| Intensity | Camera budget | Cadence | Payoff anchor | Edge beats |
|---|---|---|---|---|
| `calm` | 0.8× requested cuts | slower | off | 2 |
| `standard` | 1.0× | unchanged | on | 2 |
| `expressive` | 1.25× (max 8) | faster | on | 3 |

- **Payoff anchor**: while the profile allows it, the planner reserves one
  camera beat in the final third of the clip so the closing line is not left on
  a static crop. Restrained accents (`restrained_authority`, `reverent_focus`)
  keep their stillness.
- **Zoom scaling** is applied to the existing medium/close cue vocabulary and
  clamped to 16–60 px. No new motion primitives are introduced.
- Everything is bounded and deterministic: an invalid setting falls back to
  `standard` instead of failing a render.

Configure it through the environment or at runtime (persisted in
`backend/data/editorial_profile.json`, so it survives rebuilds):

```bash
curl -s http://127.0.0.1:8010/api/editorial/elevation
curl -s -X POST http://127.0.0.1:8010/api/editorial/elevation \
  -H 'Content-Type: application/json' \
  -d '{"intensity":"expressive"}'
```

## Project Structure

```text
backend/
  api.py                 FastAPI job API
  clipper.py             download/transcribe/score/export pipeline
  telegram_bot.py        owner-only Telegram bot and result delivery
  models/                optional crop detection model
  outputs/               generated local files, ignored by git
frontend/
  app/                   Next.js app router UI
  lib/apiClient.ts       API client helpers
  types/clip.type.ts     shared frontend types
docker-compose.yml       local app and Telegram bot stack
```

## License

MIT. See `LICENSE`.

Third-party notices live in `NOTICE`.

## Author

Created by [mallexibra](https://mallexibra.my.id/).
