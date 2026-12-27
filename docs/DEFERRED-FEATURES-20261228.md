# ClipForge — Cleanup & Deferred Features

Tanggal: 28 Desember 2026, Asia/Jakarta.

Dokumen ini mencatat pembersihan yang sudah diverifikasi dan fitur yang
sengaja dipertahankan dalam keadaan nonaktif/dorman agar dapat diaktifkan
kembali dengan cepat. Tidak ada runtime data (`backend/data`,
`backend/outputs`, `backend/uploads`), profil browser, publication hold,
maupun perubahan kerja `backend/cinematic/visual_director/*` yang dihapus.

## 1. Pembersihan yang diterapkan

Semua penghapusan di bawah ini didasarkan pada pencarian referensi statis
lintas source, test, script, dan konfigurasi. Kontrak route backend tidak
dihapus hanya karena belum dipanggil frontend.

### Backend

- **Dihapus:** `backend/local_video_models.py` — adapter GGUF/VACE
  (`adapt_wan`) sudah tidak diimpor sejak commit `e8adc90`; satu-satunya
  referensi tersisa adalah hash di `backend/deployment-manifest.json` yang
  dibuat ulang saat build/deploy. Tidak ada test atau modul aktif yang
  mengimpornya.

### Frontend — API client dan helper

Wrapper yang tidak memiliki pemanggil di repo dihapus dari
`frontend/lib/apiClient.ts`; route backend tetap dipertahankan:

- `uploadCreatorCommentary` (`POST /api/uploads/creator-commentary`)
- `fetchModels` (`POST /api/models`)
- `updateTikTokUploadPerformance`
  (`POST /api/tiktok/uploads/{id}/performance`)
- `refreshYouTubeUploadPerformance`
  (`POST /api/youtube/uploads/{id}/performance/refresh`)
- `updateYouTubeUploadPerformance`
  (`POST /api/youtube/uploads/{id}/performance`)
- `getYouTubeLoginStatus` (`GET /api/youtube/login`)
- `startYouTubeLogin` (`POST /api/youtube/login/start`)
- `refreshYouTubeCdpChrome` (`POST /api/youtube/cdp/refresh`)
- `repairYouTubeCdpSession` (`POST /api/youtube/cdp/repair`)
- `syncYouTubeCdpSession` (`POST /api/youtube/cdp/sync`)
- `startAutoViralCampaign` (`POST /api/automation/viral-cc`)
- `searchViralContentSources` (`POST /api/automation/viral-cc/sources`)
- `getAutoViralCampaign` (`GET /api/automation/viral-cc/{run_id}`)
- `getAutoViralCampaigns` (`GET /api/automation/viral-cc`)

Ekspor/tipe mati lain yang dihapus:

- `frontend/lib/aiOffice.ts`: `officeStateLabel` (tidak dipakai).
- `frontend/lib/constants.ts`: `LOCAL_LLM_PRESETS` frontend (konstanta
  backend dengan nama sama tetap dipakai oleh `/api/models`).
- `frontend/lib/utils.ts`: `handleCopyText`; `clipTitle` dipertahankan
  sebagai helper internal untuk `clipDisplayTitle`.
- `frontend/lib/facebook.ts`: `FacebookMonetization` dan `FacebookBrief`
  (hanya dipakai oleh tipe mati tersebut).
- `frontend/types/clip.type.ts`: `SourceMode` (tidak direferensikan).
- `frontend/public/logo.svg`: tidak direferensikan; `favicon.svg` tetap
  dipakai metadata dan `favicon.ico` dipertahankan sebagai fallback.

### CSS mati

Dihapus hanya selector yang kelasnya terbukti tidak ada di source frontend
(setelah memperhitungkan kelas dinamis seperti `is-${state}`,
`fypScore-${tone}`, `status-${state}`, dan prefix template/concatenation):

| File | Aturan dihapus | Byte dihemat |
| --- | ---: | ---: |
| `frontend/app/component-styles.css` | 387 + 8 `@keyframes` yatim | 44.992 |
| `frontend/app/ai-office.css` | 22 | 1.712 |
| `frontend/app/studio-system.css` | 13 | 1.352 |
| `frontend/app/editorial.css` | 5 | 452 |
| `frontend/app/facebook.css` | 2 | 114 |
| `frontend/app/studio-details.css` | 1 | 80 |

Total sekitar **48,7 KB**. Selector yang memakai `:is()`/`:not()` dengan
kelas hidup tetap dipertahankan secara konservatif. Jangan mengulang
pembersihan CSS hanya dari hitungan token statis tanpa memeriksa pola kelas
dinamis.

### Artefak build lokal

Direktori build lama yang di-ignore Git (`.next-*`) dibersihkan dari
worktree; `.dockerignore` memang sudah mengecualikan `.next*`. Ini tidak
mengubah source atau image sampai rebuild berikutnya.

## 2. Fitur dorman yang sengaja dipertahankan

### Studio Inspirasi

- Gate: `INSPIRATION_ENABLED=true` (default `false`; lihat
  `docs/studio-inspirasi-spec.md`).
- Frontend: `frontend/app/_components/InspirationWorkspace.tsx` beserta
  wiring di `frontend/app/page.tsx` dan CSS-nya.
- Backend: `backend/inspiration_api.py` dan endpoint `/api/inspiration*`.
- Mengaktifkan kembali cukup lewat env dan restart/deploy standar; tidak
  perlu mengubah kode.

### Creator commentary

- Backend masih menerima upload `POST /api/uploads/creator-commentary` dan
  field `creator_commentary_file` pada job (`backend/api.py`,
  `backend/clipper.py`).
- UI upload dan wrapper `uploadCreatorCommentary` sudah tidak dipakai di
  frontend. Untuk mengaktifkan kembali, tambahkan kontrol upload di UI dan
  kembalikan wrapper dari riwayat Git; kontrak backend tidak berubah.

### Metrik performa YouTube/TikTok manual

- Endpoint backend tetap ada:
  - `POST /api/tiktok/uploads/{id}/performance`
  - `GET/POST /api/youtube/uploads/{id}/performance`
  - `POST /api/youtube/uploads/{id}/performance/refresh`
- Wrapper edit/refresh manual frontend dihapus karena tidak ada pemanggil;
  integrasi API/scheduler di backend tidak disentuh.

### Login YouTube dan perbaikan CDP

- Route backend tetap ada: `/api/youtube/login`, `/api/youtube/login/start`,
  `/api/youtube/cdp/refresh`, `/api/youtube/cdp/repair`,
  `/api/youtube/cdp/sync`.
- Frontend masih memakai helper lain untuk alur login yang aktif
  (`captureYouTubeBrowserSession`, `autoLoginYouTubeCdp`,
  `importYouTubeCdpCookies`, `setupYouTubeOneTimeLogin`).
- Wrapper yang dihapus hanya yang tidak dipanggil; dapat dikembalikan dari
  riwayat Git bila panel operator membutuhkannya.

### Auto-viral campaign

- Jadwal cron tetap aktif di UI: `getAutoViralSchedule`,
  `setAutoViralScheduleEnabled`, dan toggle di `frontend/app/page.tsx`.
- Backend tetap menyediakan `/api/automation/viral-cc`,
  `/api/automation/viral-cc/sources`, `/api/automation/viral-cc/{run_id}`,
  dan `/api/automation/viral-cc/schedule`.
- Wrapper pembuatan/pencarian/riwayat campaign dan CSS panel lama dihapus.
  Tipe `AutoViralRequest`, `AutoViralRun`, `AutoViralScheduleStatus`,
  `ViralContentSearchRequest`, `ViralContentSource`, `ViralSearchFilters`,
  dan `IslamicContentNiche` dipertahankan di `frontend/types/clip.type.ts`
  sebagai kontrak API. Untuk mengaktifkan kembali panel campaign, tambahkan
  UI baru dan panggil endpoint backend yang sama (atau kembalikan wrapper
  dari riwayat Git).

### Model/LLM lokal

- Yang aktif: `discoverLocalLlms` di
  `frontend/lib/apiClient.ts` → `GET /api/local-llm/discover`.
- Yang dorman: `POST /api/models` dan `LOCAL_LLM_PRESETS` di
  `backend/api.py` dipertahankan untuk klien API/otomasi; wrapper frontend
  `fetchModels` dihapus karena tidak dipakai.

### Worker animasi bebas

- `backend/free_animation.py` menjalankan `backend/free_animation_worker.py`
  lewat subprocess dinamis. File worker **bukan dead code** meskipun tidak
  muncul di import graph statis; jangan dihapus.

## 3. V6 / Cinematic / fitur opt-in

- Seluruh `backend/cinematic/*` dan `backend/cinematic/visual_director/*`
  dipertahankan, termasuk perubahan kerja yang belum di-commit. Modul
  seperti `acceptance.py`, `blender_worker.py`, `cli.py`, `pocong_demo.py`,
  dan `visual_director/*` tidak dihapus karena merupakan pipeline/CLI/demo
  yang sedang dikembangkan atau diuji, bukan sekadar sisa UI.
- Status V6 ada di `IMPLEMENTATION_STATUS.md` dan `docs/CLIPFORGE-V6.md`:
  fase foundation dan character selesai; fase Performance, Interaction,
  Cinematic, Audio, QC, dan Integration masih belum selesai.
- Fitur opt-in/default-off yang perlu diketahui sebelum mengubah env:
  - `INSPIRATION_ENABLED=true` untuk Studio Inspirasi.
  - `CTA_VOICEOVER_ENABLED` dkk. untuk voice-over Indonesia (default mati;
    detail di `README.md`).
  - `AUTO_VIRAL_SCHEDULE_RETRY_UNTIL_SUCCESS=false` (default mati).
  - `AUTO_VIRAL_SCHEDULE_KOREAN_DRAMA_ENABLED=true` untuk lane
    `korean_drama_story` (default nonaktif).
  - `FREELLMAPI_ENABLED=true` untuk FreeLLMAPI opt-in (default mati).
  - `QURAN_OUTRO_ENABLED=false` untuk mematikan outro Qur'an.

## 4. Route backend yang tidak dipanggil langsung oleh frontend

Audit OpenAPI menunjukkan banyak route backend tidak dipanggil langsung oleh
`frontend/app`/`frontend/lib`. Route tersebut **tidak dihapus** karena dapat
dipakai oleh Telegram bot, AI Office, cron/otomasi, recovery, test, atau
operator via API. Sebelum menghapus route di masa depan, verifikasi pemakaian
runtime (log akses, pemanggil di `backend/telegram_bot.py`, scheduler, dan
kontrak API) — jangan hanya mengandalkan pencarian di frontend.

## 5. Checklist re-enable cepat

1. Untuk fitur yang hanya digate env (Inspiration, voice-over, FreeLLMAPI,
   Korean drama, retry jadwal): ubah env di `.env` lalu deploy standar.
2. Untuk fitur yang UI-nya dihapus (creator commentary, metrik manual,
   wrapper login/CDP, campaign auto-viral): route backend masih tersedia;
   kembalikan wiring UI/wrapper dari riwayat Git atau panggil endpoint
   langsung.
3. Setelah perubahan source, jalankan typecheck/test lalu deploy dengan
   perintah standar dan verifikasi container/health sebelum menyatakan
   sukses.
