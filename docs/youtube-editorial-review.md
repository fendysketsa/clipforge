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

Keputusan tersimpan di catatan upload. Jika hasil final, thumbnail, metadata, tujuan, atau jadwal berubah, kandidat memerlukan review dan keputusan baru. Pemeriksaan Studio dan kebijakan YouTube tetap berlaku untuk tiap video dan channel.

[Hak Cipta di YouTube](https://support.google.com/youtube/answer/2797466?hl=id) · [Kebijakan monetisasi YouTube](https://support.google.com/youtube/answer/1311392?hl=id)
