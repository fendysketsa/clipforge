# Audit alat animasi gratis dan penerapan ClipForge

Diperiksa 30 November 2026, Asia/Jakarta. Harga, kuota, dan syarat layanan dapat berubah. Fokusnya kemampuan produksi lokal tanpa menambah API berbayar, bukan memasang semua produk yang disebut.

## Koreksi daftar

| Alat / kelompok | Koreksi dan keputusan |
| --- | --- |
| ChatGPT / Claude | Cocok untuk naskah dan breakdown; akun chat gratis tidak membuktikan adanya API gratis untuk server. ClipForge sudah memiliki director Ollama lokal yang menghasilkan storyboard terstruktur. Model dan lisensinya tetap harus diperiksa menurut model yang dipakai. |
| LTX Studio | [Free/Lite untuk penggunaan pribadi](https://help.ltx.io/hc/en-us/articles/32046651702290-Which-LTX-Studio-plans-include-a-commercial-use-license). Bukan dasar produksi komersial gratis. Tidak dipasang. |
| Morphic | [Free terbatas kredit dan model](https://morphic.com/pricing). Bukan layanan lokal atau kuota produksi tanpa batas. Tidak dipasang. |
| Adobe Firefly | [Free menyediakan generasi terbatas](https://www.adobe.com/products/firefly/plans.html). [Animasi 2D/3D merujuk gaya visual](https://www.adobe.com/products/firefly/features/ai-animation-generator.html); halaman tersebut tidak membuktikan ekspor rig, mesh, atau scene 3D yang bisa diedit di Blender. Tidak dipasang. |
| DomoAI | [Trial dengan kredit terbatas](https://help.domoai.app/en/articles/12959293-plans-pricing). Tidak dipasang sebagai ketergantungan produksi gratis. |
| Renderforest | [Free memiliki watermark dan fitur terbatas](https://www.renderforest.com/subscription/). Template, generasi video, dan fitur paket harus dibedakan; jangan menjanjikan semua gaya dan voiceover di Free. Tidak dipasang. |
| Kling | URL blog yang diberikan tidak berhasil diverifikasi. Klaim pengeditan ekspresi dan gerakan pada timeline, akses API gratis, dan hak komersial tidak dibuktikan oleh referensi yang dapat diperiksa. Tidak dipasang. |
| OpenCode / Claude Code | Agent penulis kode, bukan mesin render. [OpenCode](https://opencode.ai/docs/) bersifat open-source, tetapi biaya model/provider terpisah. Menambahkan agent kedua ke server tidak diperlukan untuk memakai renderer yang sudah ada. |
| Remotion | [Gratis bersyarat](https://www.remotion.dev/docs/license/pricing), termasuk individu/perusahaan kecil sampai tiga orang menurut halaman saat audit. Paket terpasang 4.0.538 juga mencantumkan kelayakan tersendiri di LICENSE.md. Jangan menyebutnya MIT atau gratis untuk semua perusahaan. Jalur lama tetap tersedia; tidak ditambah ketergantungan baru. |
| Manim Community | [MIT](https://docs.manim.community/en/stable/), relevan untuk diagram/matematika. Belum ditambahkan karena jalur diagram/motion graphics sudah ada dan belum ada kebutuhan khusus Manim. |
| Blender | [Gratis, termasuk penggunaan komersial](https://www.blender.org/about/). Sudah ada backend Blender 4.2.3/Cycles, scene compiler, rig, kamera, dan verifikasi sumber. Tidak memerlukan plugin AI untuk mengendalikan scene lewat Python. |
| Animatica | Link yang diberikan hanya halaman GitHub Topics, bukan repositori plugin tertentu. Identitas, lisensi, dan kompatibilitas belum terbukti; tidak dipasang. |
| ArcReel | [Repositori nyata](https://github.com/ArcReel/ArcReel/blob/main/README.en.md) memakai provider generasi yang biayanya terpisah; [AGPL dan NOTICE](https://github.com/ArcReel/ArcReel/blob/main/NOTICE) perlu dipahami jika mengintegrasikan kode. Open-source tidak membuktikan seluruh pipeline gratis/offline. Tidak diimpor. |
| Stickman-Studio | [README](https://github.com/saiedpod-bot/Stickman-Studio) menyebut Gemini, Imagen, dan Veo dengan biaya provider. Klaim mode slideshow nol biaya tidak mencakup semua tahap generasi. edge-tts tetap membutuhkan jaringan meskipun tanpa API key. Tidak diimpor. |
| ElevenLabs | [Free terbatas; lisensi komersial tercantum mulai Starter](https://elevenlabs.io/pricing). Tidak dipakai untuk menggantikan narasi lokal atau untuk menjanjikan monetisasi gratis. |
| Canva / CapCut | Editor eksternal opsional. Daftar tautan fitur tidak membuktikan API server gratis, akses offline, atau seluruh aset/suara gratis untuk semua penggunaan. Tidak menjadi dependensi backend. |

## Jalur yang digunakan

- Naskah/storyboard: director terstruktur yang sudah ada; Ollama/model lokal bila tersedia. Keluaran model berupa data adegan, bukan Python/JavaScript bebas yang dieksekusi.
- Kartun karakter 3D: Blender yang sudah terpasang melalui Dockerfile. Gate penerimaan visual tetap berlaku; audit ini tidak meluluskan kualitas artistik yang sebelumnya ditahan.
- Motion graphics/eksplainer: renderer Motlab yang sudah ada, paket lokal `@motlab/cli` 0.3.0 berlisensi MIT; tidak mengubah pilihan renderer operator. Manim belum diperlukan.
- Narasi: tambahan pilihan **eSpeak NG Indonesia offline**. [eSpeak NG](https://github.com/espeak-ng/espeak-ng) GPL-3.0-or-later; suara sintetis, tidak setara suara neural. Memakai executable yang sudah masuk image, tanpa model unduhan, token, atau layanan generasi berbayar.
- Efek suara dan musik cinematic: sintesis lokal yang sudah ada. Perakitan H.264/AAC dan decoding pemeriksaan memakai FFmpeg terpasang. Biaya mesin, listrik, dan waktu render tetap ada.

## Perubahan implementasi

`backend/cinematic/audio.py` menerima `edge` atau `espeak`. Pilihan default tetap suara neural online yang sebelumnya dipakai; tidak ada perpindahan kualitas tersembunyi. Mode `espeak` menggunakan stdin untuk teks Indonesia dan tidak mengimpor/memanggil edge-tts. Audio kosong/senyap ditolak. `work/audio-production.json` dan receipt produksi mencatat provider, voice, kebutuhan jaringan, kualitas, serta durasi aktual. Provider yang gagal menghentikan pekerjaan, tanpa diam-diam berganti suara.

Sebelumnya produksi Blender mengompilasi dan merender gambar **sebelum** mengetahui panjang suara. Sekarang validasi semantik dan gate produksi dilakukan dahulu, lalu sintesis suara, pembaruan durasi, kompilasi ulang timeline, render, subtitle, dan mux. Narasi lebih dari kapasitas 30 detik per adegan ditolak untuk diringkas/dipecah, tidak dipotong diam-diam.

`--tts-provider espeak` tersedia pada CLI cinematic. `CINEMATIC_TTS_PROVIDER=espeak` dapat dipilih di konfigurasi Compose. `.env.example` mendokumentasikan pilihan tersebut; `.env` operator tidak diubah. Ini berlaku untuk modul cinematic; bukan perubahan global semua alur Long/Facebook/Artikel.

Pemeriksaan sintesis Indonesia nyata dan decode audio ditambahkan ke Docker build serta readiness startup normal. Tidak ada skrip aktivasi terpisah. Pengaturan operator, gate publikasi, checkpoint, dan identitas upload tidak diedit.

Deployment tetap menggunakan satu perintah standar:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Status pengujian dan aktivasi dicatat di `validation.json`. Lulus tes sumber/preview tidak berarti container produksi sudah memakai perubahan ini dan tidak menghapus gate visual Blender.

## Hasil verifikasi

- **63 tes lulus**, tanpa gagal atau skip: audio cinematic, engine, production gate/compiler, dan kontrak deployment Compose. Tes dijalankan pada environment host terisolasi karena Docker tidak dapat diakses; OpenCV dan executable eSpeak disiapkan di `/tmp`, bukan dipasang ke sistem atau container produksi.
- [Preview dua adegan dengan narasi offline](offline-preview/preview.mp4): **1080 × 1920, 30 FPS, 7,23 detik, 217 frame** berhasil didekode; tidak ditemukan frame dengan rerata luminansi di bawah ambang 5; audio terisi. [Frame sampel](offline-preview/frames.jpg) sudah diperiksa. Visual memakai renderer preview lama dengan bentuk sederhana; hasil ini membuktikan alur audio/render, bukan penerimaan artistik Blender atau film selesai.
- Panjang ucapan terukur **2,97 dan 3,26 detik**; adegan menjadi **3,48 dan 3,76 detik** sebelum render. Detail provider dan pengukuran ada di [validation.json](validation.json).
- Kompilasi Python dan `git diff --check` lulus.
- Gate produksi Blender tetap menolak dengan alasan `rendered art and motion review has not passed`.
- Perintah deployment standar sudah dicoba, tetapi sudo meminta password; akses langsung socket Docker juga ditolak. Endpoint localhost tidak dapat dijangkau dari sesi ini. **Image baru, restart, serta aktivasi layanan belum terverifikasi.** Tidak ada upload/publikasi.
