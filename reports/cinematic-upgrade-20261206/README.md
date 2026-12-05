# Audit dan perbaikan cinematic animation — 6 Desember 2026

Status: source diperbaiki, **310 tes lulus, 1 dilewati** (eSpeak NG tidak
terpasang pada lingkungan tes; instalasi tetap wajib dalam Dockerfile).
Kedua uji gerak selesai, tetapi preview cerita penuh belum diterima secara
artistik. **Deployment belum aktif karena autentikasi sudo.**

## Penyebab yang terbukti

`docs/contoh-3d-smooth-preview.mp4` dibuat oleh script sementara
`/tmp/opencode/3d/assemble_smooth.py`, bukan oleh assembler neural produksi
`facebook_film.render_picture`. Script itu menambahkan gambar diam setelah
klip neural dua detik, lalu memakai crossfade 0,8 detik. Per adegan:
`2 + 3 - 0,8 = 4,2` detik, bukan lima detik. Empat adegan menghasilkan 504
frame/16,8 detik, tetapi mux audio menggunakan target 20 detik.

Tidak ada penambahan FPS yang dapat memperbaiki kesalahan timeline tersebut.
Script sementara juga memakai denoise temporal dan interpolasi pada hasil
yang sudah diduplikasi ke 30 FPS. Menggabungkan pose neural dengan gambar asal
melalui crossfade menimbulkan dua siluet/pose yang bertumpuk.

Jalur produksi sudah memiliki Wan reference-to-video dan concat klip neural.
Masalah tambahannya: finishing mengubah 30→16→30 FPS, referensi gambar pada
film hanya dikirim ke pemeriksa visual dan belum ke generator gambar, serta
QC temporal belum memiliki veto terukur untuk freeze/camera-only motion.

## Perubahan arsitektur dan file

| File | Perubahan |
| --- | --- |
| `backend/cinematic_direction.py` | Kontrak performance per shot: tujuan, emosi, aksi, pose awal/akhir, kontak, lingkungan, cahaya, SFX dan strategi cut. Kamera mengikuti tujuan shot. Lighting harus sama dalam satu scene. |
| `backend/cinematic_identity.py` | Profile karakter/art/lokasi persisten, master bergambar dengan SHA-256, referensi seluruh tokoh yang hadir, multipart image-edit conditioning. Perubahan master/profile menghentikan render. |
| `backend/cinematic_media_qc.py` | Decode berurutan dengan memori terbatas; deteksi freeze, duplikat berlebih, frame hitam dan perubahan exposure/chroma. Kompensasi affine kamera sebelum menilai gerak subjek. Pemeriksaan master membandingkan stream audio/video dan jumlah frame sebenarnya. |
| `backend/cinematic_audio_mix.py` | Narasi utuh, 48 kHz stereo, ambience musik orisinal, ducking berdasarkan RMS ucapan, foley kain/jahit/langkah/angin/hujan/air. Permintaan suara yang tidak didukung dicatat secara eksplisit. |
| `backend/facebook_3d_motion.py` | Frame native langsung ke finishing; verifikasi temporal gabungan segmen; acceptance terikat kode yang dimuat, model, media, QC temporal dan review visual. Bukti boolean lama tidak membuka gate baru. |
| `backend/facebook_graphics.py` | Finishing versi 2; mempertahankan semua frame native, satu konversi FPS, tanpa temporal blending. |
| `backend/facebook_visual_quality.py` | Veto temporal sebelum inspeksi visual; tidak menyimpan seluruh frame 1080p dalam RAM; bukti cache harus cocok dengan policy/media. Batas satu repair yang persisten tetap dipertahankan. |
| `backend/facebook_film.py` | Integrasi director, conditioning karakter, cache berdasarkan hash referensi dan klip neural aktual, audio mix, master QC; tidak memotong narasi memakai `-t`. Subtitle dua baris adaptif, margin bawah/kanan untuk UI platform, larangan cue bertabrakan dan ASS injection. |
| `backend/cinematic/pipeline.py` | Menghapus mux `-shortest`, master stereo 48 kHz, pemeriksaan audio/video sebelum dianggap selesai. Gate artistik Blender tetap berlaku. |
| `backend/cinematic/audio.py` | Durasi audio setiap scene mengikuti batas frame 30 FPS, sehingga pembulatan milidetik tidak menumpuk sepanjang film. Jumlah sampel WAV dicocokkan dengan jumlah frame. |
| `backend/local_video_gateway_runtime.py` | Sinkronisasi gateway host dari startup backend dan preflight. Hanya unit gateway yang tetap; memakai lease GPU idle, menunda jika sibuk. Tidak perlu perintah aktivasi terpisah. |
| `backend/deployment_runtime.py`, `backend/Dockerfile` | Verifikasi kontrak finishing versi 2 dan startup gateway. Dependency OS `dbus-bin` dan `util-linux`; paket Python/model baru tidak ditambahkan. |
| `backend/tests/` | Regresi media nyata sintetis, timeline audio, conditioning tanpa fallback teks, profile/master immutable, shared GPU lease, startup gateway, finishing 16/30 FPS, subtitle, director dan acceptance lama. |

Aliran: cerita → director terstruktur → preflight → narasi terukur → timeline
frame → gambar dengan master referensi → neural motion per segmen → QC
temporal + visual dan satu repair → concat tanpa crossfade karakter → musik/
foley/ducking → subtitle → H.264 → decode master dan sinkronisasi → review
independen. Hasil yang gagal/tidak pasti tetap ditahan.

## Hasil baseline

Lihat [`baseline-qc.json`](baseline-qc.json). Angka freeze berikut adalah
indikator perubahan lokal yang sangat kecil setelah kompensasi kamera, bukan
klaim bahwa seluruh piksel identik.

| Sampel | Frame aktual / rencana | Indikator statis terpanjang | Keputusan mekanis |
| --- | --- | --- | --- |
| Scene lama 1 | 126 / 150 | 2,133 s | Tolak |
| Scene lama 2 | 126 / 150 | 1,467 s | Tolak |
| Scene lama 3 | 126 / 150 | 2,133 s | Tolak |
| Scene lama 4 | 126 / 150 | 1,467 s | Tolak |
| Master lama | 504 / 600 | Visual 16,8 s; audio 20 s | Tolak; selisih 3,2 s |

Analisis warna harus dilakukan pada shot berkelanjutan. Perubahan antar-scene
pada analisis global bukan bukti flicker. Dua klip neural asli dua detik lolos
metrik gerak sederhana; itu tidak menyatakan identitas/anatominya lolos.

## Uji render baru

Uji memakai gambar Raka dari cerita seragam yang sama, tanpa mengubah media
lama. Model yang sudah terpasang: Wan2.1 VACE 1.3B Q4, UMT5 Q3, Wan VAE;
inference lokal dengan offload, shared GPU lease dan batas memori.

- Host terverifikasi: RTX 3050 Laptop, VRAM 4 GiB, RAM sekitar 16 GiB.
  Preflight produksi memeriksa RAM/swap/VRAM, jumlah CPU dan ruang disk kerja/
  temporer, dengan minimum 2 GiB disk bebas sebelum native render.
  Batas sumber saat ini: RAM tersedia ≥3 GiB, RAM tersedia + swap bebas
  ≥9 GiB, VRAM bebas ≥1.800 MiB; scope native dibatasi RAM 6 GiB + swap
  3 GiB dan CPU default 300%. Angka ini adalah guard implementasi untuk
  model/resolusi terpasang, bukan jaminan semua model berjalan pada hardware ini.
- Uji: native 320×576, 16 FPS, 33 frame, 8 sampling steps, seed 11031,
  target dua detik. Delapan steps merupakan pengaturan benchmark ini;
  default produksi tetap 20.
- Log runtime mencatat `generate_video` 511,16 detik; waktu tunggu lease dan
  finishing bukan bagian angka itu.
- [`motion-contact.jpg`](motion-contact.jpg) memuat referensi dan frame
  native 0 / 0,5 / 1 / 1,5 / 2 detik.
- Gerak kain dan penundukan kepala terlihat berkelanjutan tanpa penempelan
  gambar diam. Namun aksi menarik lengan berubah menjadi menarik bawah baju,
  dan deretan kancing pada gambar sumber tidak dipertahankan.
- Keputusan artistik uji: **REPAIR_ONCE / belum diterima**, bukan PASS_UPLOAD.
  Klip uji ini bukan preview cerita lengkap dan tidak boleh menjadi bukti
  bahwa seluruh cerita atau kualitas 9/10 telah dicapai.
- Finishing pertama selesai: [`school-uniform-motion-test.mp4`](school-uniform-motion-test.mp4),
  1080×1920, 30 FPS, tepat 60 frame. QC temporal: nol frame hitam, indikator
  freeze terpanjang 0 detik, exposure step maksimum 1 tingkat. Waktu total
  tercatat 971,36 detik termasuk tunggu resource dan finishing. Bandingkan
  [`final-motion-contact.jpg`](final-motion-contact.jpg) dengan master.
- Satu repair visual dengan seed 115760 dan 20 sampling steps dijalankan;
  anggaran satu repair tidak direset karena retry atau resume. Hasil akhir
  diperiksa terpisah sebelum diterima.

Repair selesai: [`school-uniform-motion-repair.mp4`](school-uniform-motion-repair.mp4),
1080×1920/30 FPS, 60 frame, nol frame hitam, indikator statis maksimum
0,267 detik, tanpa lonjakan exposure. Native generation tercatat 770,54
detik; total termasuk antrean dan finishing 1.326,26 detik. Metrik lengkap:
[`repair-motion-qc.json`](repair-motion-qc.json).

**Keputusan akhir: DROP_SOURCE untuk render ini setelah satu repair.**
Deretan kancing membaik, tetapi mesin jahit/jendela serta blocking master
berubah, dan aksi lengan belum sesuai. Lihat
[`repair-final-contact.jpg`](repair-final-contact.jpg) dan
[`repair-artistic-review.json`](repair-artistic-review.json).
Tidak ada percobaan ketiga. Sumber gambar dan preview lama dipertahankan.
Uji gerak dua detik ini tidak memuat narasi; ia bukan master cerita lengkap
dengan audio. Sistem tidak memberikan acceptance produksi/publikasi dari
hasil uji tersebut.

Pemakaian `-i` sebagai referensi Wan VACE sesuai
[dokumentasi resmi stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/wan.md).
Referensi tersebut tidak membuktikan bahwa detail identitas atau kontak pada
output otomatis benar; hasil aktual tetap harus diperiksa.

## Batas yang masih berlaku

- Multi-scene dengan wajah, seluruh detail pakaian dan kontak benda yang
  benar belum dibuktikan lewat film lengkap. Conditioning referensi dan QC
  membantu membatasi drift; keduanya bukan jaminan identitas sempurna.
- Pixel metrics tidak dapat membuktikan semua kasus ghosting, morphing,
  anatomi, pose dan kontak. Gate visual independen tetap wajib; ketidakpastian
  tidak berubah menjadi persetujuan.
- Subtitle memiliki safe area dan ukuran adaptif; pelacakan wajah dinamis
  untuk seluruh style karakter belum tersedia.
- SFX adalah sintesis lokal sederhana dan musik adalah ambience harmonik
  orisinal, bukan rekaman mesin/piano/string realistis. Loudness dinormalisasi
  pada mux final. Lip-sync belum didukung.
- Output master 1080×1920 berasal dari neural motion resolusi rendah yang
  di-upscale. Ini bukan render neural native 1080p. FPS native tetap 16;
  konversi ke 30 FPS tidak diklaim menciptakan gerak baru.
- Produksi menjaga batas satu repair per aset dan checkpoint resume. Hasil
  uji artistik yang ditolak tidak membuka acceptance produksi atau publikasi.
- Sinkronisasi gateway pada startup diuji dengan unit test, termasuk kasus
  GPU sibuk. Kontrol D-Bus dari image baru belum diverifikasi langsung karena
  build/recreate masih tertahan autentikasi sudo.

## Deployment

Aktivasi hanya sah setelah command standar repository berhasil dan layanan
berjalan terverifikasi. Semua cache model, profil browser, publication hold,
setting operator, output dan upload dipertahankan. Status deployment dan
hasil finishing akhir dicatat pada artefak verifikasi sesi ini.

Percobaan `sudo docker builder prune -f` berhenti sebelum menjalankan Docker:
`sudo` membutuhkan autentikasi interaktif host. Docker socket juga tidak
dapat diakses oleh proses ini. Karena itu cache belum dipangkas, build belum
dimulai, container belum direcreate, dan sisa buildx tidak tersedia. Tidak
ada alternatif deployment atau script aktivasi yang dijalankan.

Command standar tetap:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

Respons live backend `/api/health` masih `status: ok`; respons ini hanya
membuktikan layanan sebelumnya hidup, bukan bahwa source baru sudah aktif.

Ringkasan bukti beserta hash source/media:
[`verification.json`](verification.json). Hasil tes:
[`tests.xml`](tests.xml). `git diff --check` dan kompilasi source yang diubah
lulus. Tidak ada commit atau push yang dilakukan.
