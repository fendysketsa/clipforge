# Review editorial YouTube

Mulai dari pertanyaan penonton. Tentukan jawaban atau penjelasan yang channel ini bisa berikan. Utamakan naskah, narasi, ilustrasi, dan rekaman sendiri. Jika cuplikan pihak ketiga diperlukan, pilih bagian terkecil yang memperjelas analisis dan cek izin sebelum memakainya.

## Apa yang harus diperiksa

1. **Izin sumber.** Cocokkan pemegang hak, ID video, dan cakupan izin audio serta visual untuk YouTube. Cek juga musik, rekaman tamu, dan materi pihak ketiga yang sudah ada di dalam sumber. Catat bukti izin dan masa berlakunya. Hentikan jika izin meragukan atau dicabut.
2. **Kontribusi asli.** Susun satu sudut pandang yang spesifik. Tunjukkan analisis melalui komentar suara, narasi baru, atau penjelasan visual yang membantu penonton memahami sesuatu. Subtitle, crop, perubahan kecepatan, watermark, dan dua kartu judul saja belum memenuhi pemeriksaan ini.
3. **Konteks dan kualitas.** Bandingkan potongan dengan transkrip sumber. Pertahankan konteks, syarat, dan batas kesimpulan. Untuk unggahan faktual, bedakan fakta, opini, dan dugaan. Cocokkan judul dan thumbnail dengan video. Tonton hasil akhir dengan audio dan periksa awal, bagian inti, jawaban, dan penutup.
4. **Keputusan.** AI Editorial, Direksi AI, dan Presdireksi AI menilai transkrip, sampel audio, frame, dan thumbnail hasil final. Mereka mencatat bukti kapan kontribusi asli dan jawabannya muncul. Hanya rekomendasi sepakat `PASS_UPLOAD` yang mengaktifkan **Ya, upload** di Kantor AI. Pilihan **Tidak** membatalkan kandidat. Bukti izin yang meragukan atau review AI yang gagal menahan upload.

Misalnya, video yang mengulas strategi permainan dapat menunjukkan dua keputusan pemain lalu menjelaskan bagaimana tiap keputusan mengubah hasilnya. Cerita, suara narator, judul, dan kesimpulan perlu membawa analisis tersebut. Klip sumber yang berizin hanya dipakai untuk menunjukkan keputusan yang sedang dibahas.

## Format cuplikan dan penjelasan

Untuk Short YouTube terjadwal yang memenuhi syarat, gunakan satu cuplikan berizin sebagai bukti, lalu alihkan gambar ke diagram asli. AI menyusun pengamatan dan implikasi yang didukung kutipan persis dari transkrip. Durasi diagram dan subtitle mengikuti audio narasi Indonesia yang sudah diukur. Jika kutipan, ruang durasi, atau hasil render belum dapat diperiksa, kandidat ditahan sebelum transfer.

Transisi menandai perpindahan dari bukti ke penjelasan. Izin tetap diperiksa untuk setiap materi pihak ketiga yang dipakai.

## Catatan operator

Simpan bukti di direktori privat `backend/data`. Simpan dokumen izin asli secara terbatas dan gunakan referensi dokumen di catatan.

- `youtube_source_rights.json` memakai `version: 1` dan peta `sources` dengan ID video sumber sebagai kunci. Untuk tiap sumber isi `channel_id`, `basis` (`ownership`, `written_permission`, atau `verified_license`), `evidence_reference`, `audio_visual_commercial: true`, dan `platforms` yang memuat `youtube`. Jika berlaku, isi `expires_at` dengan zona waktu atau set `revoked: true`.

## Eksperimen niche cron

Cron menguji satu Short saat pertama mencoba tema atau mengambil subniche dari radar bulanan. Untuk tema fiksi, Agent mengutamakan naskah, visual, dan audio baru dari jalur Ollama lokal, Motlab, eSpeak NG dan FFmpeg. Kesiapan model dan slot terlihat di `/api/automation/viral-cc/life-stories`. Bukti asal naskah, media dan lisensi komponen disimpan bersama hasil render.

Cuplikan memerlukan catatan izin per video dengan `allow_derivatives: true` dan ID kanal yang cocok dengan metadata. Untuk `verified_license`, isi `license_url` dengan URL CC BY, misalnya `https://creativecommons.org/licenses/by/4.0/`. Catat bukti bahwa lisensi berlaku atas materi audio dan visual yang dipakai. Untuk sumber berlisensi standar, `written_permission` memerlukan izin edit, publikasi ulang, dan monetisasi YouTube dari pemegang hak. Agent menambahkan atribusi CC BY dan merender penjelasan orisinal. Hasil tetap mengikuti QC dan keputusan upload di Kantor AI.

Jika pemegang hak memberikan file asli, simpan sebagai `backend/data/niche_source_media/<ID-video>.mp4` dan catat SHA-256 file pada `local_media_sha256`. Worker mencocokkan hash sebelum memakai file. Pengambilan otomatis lewat jalur YouTube memerlukan `youtube_download_evidence_reference` yang merujuk bukti otorisasi unduhan sesuai ketentuan layanan YouTube.

Saat guard strike aktif, jalur cuplikan eksperimen ditahan. Jika guard mengizinkan pencarian dan bukti belum tersedia, Agent menyimpan draf dan halaman kontak kanal di Aktivitas Cron. Izin tertulis yang diterima dapat dicatat di ledger agar sumber bisa dinilai lagi pada giliran berikutnya.

Keputusan tersimpan di catatan upload. Jika hasil final, thumbnail, metadata, tujuan, atau jadwal berubah, kandidat memerlukan review dan keputusan baru. Pemeriksaan Studio dan kebijakan YouTube tetap berlaku untuk tiap video dan channel.

[Hak Cipta di YouTube](https://support.google.com/youtube/answer/2797466?hl=id) · [Kebijakan monetisasi YouTube](https://support.google.com/youtube/answer/1311392?hl=id)
