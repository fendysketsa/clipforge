# Perbaikan Playlist Politik & Niche Presiden–Wakil Presiden (01 Desember 2026)

## Video yang diperiksa

- YouTube Studio: `https://studio.youtube.com/video/Cxm0OUsDgNs/edit`
- YouTube Shorts: `https://youtube.com/shorts/Cxm0OUsDgNs`
- Judul: **Prabowo Gibran Dua Tahun Tidak Baca Panduan Kerja #Shorts**
- Channel: **RYUUNDY** (`@ryuundy88`)
- Sumber: BBC News Indonesia — "Bagaimana pendapatmu tentang kinerja pemerintah Prabowo dalam dua tahun terakhir?"
- Durasi diproses: sekitar 30 detik (Short)

## Akar masalah playlist

- Video diproduksi lewat cron lane **Trend → `domestic_politics`** (slot 214, bulan 2026-11).
- Saat upload, playlist dipilih otomatis lewat `classify_youtube_playlist(..., theme_key=...)` di `backend/youtube_playlists.py`.
- Kunci tema politik (`domestic_politics`, `political_commentary_short`) **belum ada** di `CRON_THEME_PLAYLISTS`, sehingga fast path tema durable tidak pernah terpakai.
- Keyword fallback kemudian menang: kata kunci umum `Panduan` dari judul **"Panduan Kerja"** memetakan ke playlist **"Tips"**.
- Akibatnya playlist tidak sesuai niche, konfirmasi playlist pada `https://studio.youtube.com/video/Cxm0OUsDgNs/edit` gagal lewat recovery (`USER_ERROR: Upload YouTube gagal: Page.goto: net::ERR_ABORTED at https://studio.youtube.com/video/Cxm0OUsDgNs/edit`), dan `playlist_confirmed` pada rekaman upload menjadi `false`.

## Perbaikan

1. `backend/youtube_playlists.py`
   - `domestic_politics`, `political_commentary_short`, dan niche baru `president_vice_president_lineup` kini mempunyai routing playlist **News**.
   - Keyword fallback ditambah rute politik (`presiden`, `kepresidenan`, `wakil presiden`, `kabinet`, `jokowi`, `gibran`, `kekuasaan`) → **News**, sehingga konten kepemimpinan tidak lagi jatuh ke bucket generik seperti `Tips`.

2. `backend/ryuundy_editorial_themes.py`
   - Niche baru **`president_vice_president_lineup`** — "Presiden & Wakil Presiden: Jejak Kekuasaan".
   - Fokus: garis kekuasaan presiden–wakil presiden, dinamika jajaran, keputusan kabinet, dampak masyarakat; termasuk persoalan Jokowi–Gibran dua tahun terakhir.
   - Pola `short_only`, `manual_review_required`, peran editorial pendek/panjang, signal tren, dan hashtag khusus.

3. `backend/cron_long_strategy.py`
   - Niche baru masuk lane **Short** (`SHORT_FIT_THEMES`).

## Niche baru

- Key: `president_vice_president_lineup`
- Label: Presiden & Wakil Presiden: Jejak Kekuasaan
- Format: Short native (20–40 detik, satu momen keputusan presiden/wakil presiden/jajaran)
- Review: wajib manusia (fakta, opini, tuduhan, putusan resmi)
- Auto-upload: dinonaktifkan untuk lane politik
- Query: Jokowi–Gibran, garis kekuasaan presiden–wakil presiden, kabinet & koordinasi wakil presiden, sejarah jajaran kepemimpinan

## Status

- Routing playlist politik sekarang deterministik lewat tema cron dan fallback kata kunci politik.
- Niche presiden–wakil presiden dengan akar Jokowi/Gibran aktif di rotasi editorial RYUUNDY.
- Deployment wajib melalui command standar:
  `sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot`
