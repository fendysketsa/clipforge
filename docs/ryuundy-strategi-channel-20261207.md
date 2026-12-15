# Strategi Channel RYUUNDY — 7 Desember 2026 s/d 7 Maret 2027

Dokumen kerja operator. Bukan nasihat hukum; ini urutan operasi yang membuat
channel tetap tumbuh **tanpa** menambah strike kedua.

## Diagnosis

- 1 copyright strike aktif (7 Des 2026), pelapor Dunia Farash ROBLOX, 2 video.
- 13 video sudah dipaksa Private pada 7 Des 2026
  (`backend/data/copyright_hold_20261207.json`) — ini benar, jangan dihapus.
- Risiko utama bukan video baru, tetapi **video lama** yang masih publik dan
  memakai rekaman orang lain. Strike kedua paling sering datang dari katalog,
  bukan dari upload hari ini.
- Aset yang sudah aman dan bisa dipakai sekarang: generator Long Story/Motlab,
  narasi sendiri, musik CC0 lokal, thumbnail A/B, review kantor AI, bot Telegram.

## Aturan yang tidak boleh dilanggar sampai 7 Maret 2027

1. Tidak ada piksel atau audio pihak ketiga tanpa bukti izin tertulis.
2. Semua upload Private minimal 24 jam; publikasi hanya setelah Studio Checks
   bersih dan operator menekan publish.
3. Satu strike lagi = 2/3; tiga strike = channel berisiko dihapus.
4. Jangan hapus video bermasalah — Private-kan, simpan bukti.
5. Jangan ajukan banding tanpa dasar kepemilikan/izin.

Semua ini ditegakkan mesin oleh `CHANNEL_STRIKE_GUARD` (lihat README
"Copyright Strike Guard"), bukan hanya oleh niat.

## Tiga fase

### Fase 0 — Stabilkan (7–10 Des 2026)

- Selesaikan **Copyright School**. Tanpa ini strike tidak hilang pada 7 Mar 2027.
- Audit katalog: bagi semua video jadi `milik sendiri` / `lisensi jelas` /
  `tidak jelas`. Yang tidak jelas → Private.
- Buka Studio → Content → filter **Scheduled**. Sejak 8 Des 2026 backend juga
  menjalankan penyapu guard: setiap jadwal publik yang tersimpan otomatis
  dipaksa Private lewat video-id yang sama (tanpa upload ulang, tanpa hapus),
  lalu diverifikasi dengan reload. Operator tetap mengecek
  `GET /api/channel-safety/status` → `scheduled_demotion`.
- Pastikan `YOUTUBE_ALLOW_PUBLIC_AUTO_UPLOAD=false` selama masa ini. Guard sudah
  memaksa Private, tetapi dua lapis lebih aman.
- Catat hasil audit di `backend/data/` supaya tidak hilang saat rebuild.

### Fase 1 — Reboot original (11 Des 2026 – 10 Jan 2027)

Tujuan: membuktikan ke YouTube dan ke audiens bahwa channel ini memproduksi
konten sendiri, konsisten, tanpa jeda.

**Tiga pilar konten** (semua dari pipeline sendiri):

| Pilar | Format | Sumber produksi | Frekuensi |
|---|---|---|---|
| Cerita panjang | 3–8 menit, 16:9 | `long_animate` + naskah sendiri | 1×/minggu |
| Dilema relatable | 20–32 detik, 9:16 | Short orisinal, narasi sendiri | 5×/minggu |
| Mitos vs dalil / pelajaran praktis | 30–60 detik, 9:16 | Short orisinal, satu ide per video | 3×/minggu |

Aturan produksi:

- Naskah ditulis dulu, visual menyusul. Jangan sebaliknya.
- Musik hanya dari pustaka CC0 lokal yang hash-nya terverifikasi.
- Tidak ada "reaction" ke video orang, tidak ada kompilasi, tidak ada potongan
  podcast/TV/streamer, tidak ada gameplay orang lain.
- Judul harus selesai dan spesifik; hindari clickbait yang tidak dibayar isi.
- Atur intensitas editorial lewat `POST /api/editorial/elevation`. Default
  `standard`; pakai `expressive` untuk cerita bertenaga, `calm` untuk nasihat
  reflektif. Nilai ini tersimpan di `backend/data/` dan tidak hilang saat
  rebuild. Jangan mengubahnya per video sebelum 3 video pembanding selesai.

**Ritme harian operator (15–25 menit):**

1. Buka `/api/channel-safety/status` — pastikan `state: active`.
2. Pilih 1 naskah dari antrean, render 1–2 Short.
3. Cek hasil render (wajah, subjudul, audio), lalu upload Private.
4. Besoknya: cek Checks bersih → publish 1 video saja per hari.
5. Catat retensi 24 jam pertama; simpan yang menang, buang yang tidak.

### Fase 2 — Kompon (11 Jan – 7 Mar 2027)

Tujuan: pertumbuhan dari mesin konten, bukan dari volume upload.

- Ubah Short yang menang menjadi **seri** bernama (3–5 episode). Seri menaikkan
  subscriber per view karena orang kembali untuk episode berikutnya.
- Setiap Long wajib punya 2–3 Short pendamping dari ide yang sama; satu ide,
  banyak pintu masuk.
- Uji thumbnail A/B resmi YouTube (3 varian sudah disiapkan pipeline). Ganti
  hanya setelah 7 hari data.
- Evaluasi mingguan: 3 Short teratas vs 3 terbawah. Tulis satu hipotesis, uji
  minggu depan. Jangan ganti tema karena satu video gagal.
- Balas komentar 20 menit setelah publish; ini sinyal engagement yang murah.

### Fase 3 — Buka kunci (setelah 7 Mar 2027)

- Cek status strike di Studio. Target: 0.
- Baru setelah 0: ajukan review monetisasi/YPP bila terdampak.
- `CHANNEL_STRIKE_GUARD=false` hanya setelah strike terbukti 0.
- Tetap pertahankan aturan sumber. Guard boleh mati, kebiasaan tidak.
- Kalau upload YouTube sedang dijeda
  (`backend/data/youtube_upload_control.json`), guard boleh `false` selama jeda.
  Sistem menolak resume upload tanpa guard sampai strike kedaluwarsa, jadi jeda
  produksi tidak bisa berubah menjadi celah.

## Target terukur (realistis, bukan janji)

| Metrik | Fase 1 | Fase 2 |
|---|---|---|
| Upload | 8–9/minggu, 0 gagal | 10–12/minggu, 0 gagal |
| Retensi Short | > 45% | > 55% |
| CTR Long | 3–4% | 4–6% |
| Subscriber | +150/bulan | +400/bulan |
| Strike baru | 0 | 0 |

Kalau salah satu target meleset, perbaiki hook dan 3 detik pertama — bukan
menambah jumlah upload.

## Kalau ada klaim baru

1. Jangan panik dan jangan hapus. Private-kan video yang diklaim.
2. Cek apakah itu **klaim** (Content ID) atau **strike** (removal request).
   Klaim tidak menambah strike; strike menambah.
3. Kalau strike: perbarui `.env` (`CHANNEL_STRIKE_COUNT`, `CHANNEL_STRIKE_DATE`,
   `CHANNEL_STRIKE_EXPIRES_AT`) lalu recreate service. Guard akan menahan semua
   sumber pihak ketiga otomatis.
4. Jalankan ulang audit katalog. Strike kedua hampir selalu berasal dari materi
   yang sudah tayang sebelumnya.

## Yang otomatis vs yang tetap manual

| Kebutuhan | Status | Mekanisme |
|---|---|---|
| Menolak sumber pihak ketiga | **Otomatis** | `source_rights_risk_reasons` + guard |
| Memaksa upload Private | **Otomatis** | `safe_youtube_visibility`, `safe_upload_visibility`, dan demosi upload yang sudah antre |
| Membatalkan jadwal publik yang sudah tersimpan | **Otomatis** | `run_strike_guard_private_demotion_once` → `youtube_uploader.py make-private` (Private + verifikasi reload) |
| Menjeda cron sourcing | **Otomatis** | Scheduler berhenti membuat kampanye sumber selama guard aktif |
| Mencatat strike & tanggalnya | **Otomatis** | `.env` + `GET /api/channel-safety/status` |
| Laporan mingguan status guard | **Otomatis** | Automation "Laporan mingguan Channel Safety RYUUNDY (hold-aware)" (Senin 09.00 WIB) — membedakan `guarded`, `contained_by_upload_hold`, `exposed`, `clear` |
| Menolak resume upload tanpa guard | **Otomatis** | `upload_resume_block_reason()` → `409` di pembuatan record dan di uploader selama strike masih tercatat |
| Publish video setelah Checks bersih | **Manual** | Tidak boleh diotomatiskan selama strike; itu keputusan operator |
| Copyright School & banding | **Manual** | Hanya bisa dilakukan pemilik akun |
| Audit katalog (Private/hapus) | **Manual** | Butuh penilaian hak per video |

Menekan tombol publish adalah satu-satunya langkah berisiko yang sengaja
dibiarkan manual. Itu bukan kekurangan implementasi, melainkan pengaman.

## Peta implementasi di repo

| Kebutuhan | Lokasi |
|---|---|
| Guard status | `GET /api/channel-safety/status` |
| Aturan guard | `backend/channel_safety.py` |
| Gate sumber | `backend/source_rights.py` (`strike_guard_active`) |
| Paksa Private | `backend/api.py:safe_youtube_visibility`, `backend/youtube_uploader.py:safe_upload_visibility` |
| Paksa Private + batal jadwal tersimpan | `backend/api.py:run_strike_guard_private_demotion_once`, `backend/youtube_uploader.py:make_existing_video_private` |
| Cek saat admission upload | `backend/api.py:youtube_job_source_rights_issue` |
| Konfigurasi | `.env`, `docker-compose.yml` |
| Test | `backend/tests/test_channel_strike_guard.py`, `backend/tests/test_strike_guard_schedule_demotion.py` |
