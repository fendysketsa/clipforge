# Studio Inspirasi

## Video ke 2D dari unggahan

Pilih **Video ke 2D**, unggah MP4 atau MOV yang boleh Anda olah, lalu klik
**Buat pratinjau 2D**. Bandingkan frame asli dan hasil. **Render video 2D**
memproses seluruh durasi di mesin lokal dengan kontur tinta dan warna datar.
Kamera, adegan, urutan gerak, dan waktu frame mengikuti sumber. Audio pertama
ikut dibawa (AAC disalin, format lain dikonversi ke AAC). Video senyap tetap
senyap. Tidak ada naskah baru, suara sintetis, atau antrean publikasi.

Saat render, perubahan fokus dan pencahayaan singkat memperhalus perpindahan
adegan tanpa menumpuk wajah dari dua gambar. Untuk satu frame yang tertahan,
posisi antara dua gerakan dihitung hanya di area dengan arah gerak yang
konsisten. Detail kelopak mata dan bibir dipertahankan mengikuti ekspresi
asli. Video dengan wajah diam tetap diam. Checkpoint QC mencatat waktu
potongan, jumlah frame yang diperhalus, dan jumlah frame dengan area
ekspresi terdeteksi. Angka terakhir tidak menghitung jumlah kedipan.

Batas unggahan 512 MB, 4K, 60 fps, dan `INSPIRATION_MAX_SECONDS` (default
300 detik). Hasil MP4 H.264 hingga 1280×720 atau 720×1280 sesuai orientasi,
tanpa pemotongan gambar. File dan hasil tetap di folder proyek untuk render ulang.
Jika terputus, **Lanjutkan** mengulang tahap yang belum selesai.

## Cerita baru dari link referensi

Link hanya dipakai untuk inspirasi cerita. Proses berhenti bila transkrip
tidak tersedia. Aturan di bawah berlaku untuk jalur cerita baru dari link.

Status: inti pipeline diimplementasikan; tahap produksi setelah accuracy gate
(story bible, storyboard, produksi 2D, QC, packaging, antrean upload Private)
ada di `backend/inspiration_production.py` dan `backend/inspiration_publication.py`.
Fitur tetap mati secara default (`INSPIRATION_ENABLED=false`).
Tujuan: mengubah satu link referensi dari niche apa pun yang cocok dengan RYUUNDY
menjadi video 2D panjang yang **orisinal**, aman hak cipta, akurat untuk konten
Islami, dan bisa dijalankan manual maupun lewat cron.

## Prinsip yang tidak boleh dilanggar

1. Yang diambil hanya **ide, tema, premis, struktur naratif, dan pesan**.
   Ide tidak dilindungi hak cipta; ekspresi dilindungi.
2. Tidak ada aset sumber (footage, gambar, musik, suara) yang masuk ke video hasil.
3. Naskah, dialog, nama, dan desain karakter dibuat ulang dari Character Bible sendiri.
4. Sumber tetap melewati `source_rights` saat analisis. Sumber yang ditandai
   bermasalah hanya dipakai untuk riset insight, bukan bahan visual/audio.
5. Konten Islami wajib melewati `accuracy_gate`: dalil terverifikasi, tanpa
   mengarang hadis, dan review manusia sebelum publikasi.
6. Setiap tahap punya checkpoint, status, log, retry, dan bisa dilanjutkan.

## Alur pipeline

    link sumber
      -> ingest (metadata + subtitle; media tidak disimpan untuk render)
      -> dissect (tema, premis, beat, arketaip tokoh, pesan moral)
      -> originality_guard (cek kemiripan naskah vs sumber, tolak frasa tersalin)
      -> treatment orisinal (cerita baru, inti sama, karakter baru)
      -> script (narasi + dialog + emosi + estimasi durasi)
      -> accuracy_gate (khusus Islami: verifikasi dalil + review)
      -> story bible -> storyboard -> shot plan
      -> produksi 2D (gambar lokal, gerak, suara, lip sync)
      -> QC (visual, continuity, object, audio, cerita)
      -> packaging (judul, deskripsi, thumbnail, subtitle)
      -> upload Private / antrean publikasi

## Modul

- `source_insight.py` - ingest + dissect; menghasilkan record insight
  (source_url, sha256, rights decision, tema, premis, beats, pesan).
- `originality_guard.py` - n-gram overlap, daftar frasa terlarang, dan laporan
  kemiripan. Video ditolak bila melewati ambang.
- `inspiration_treatment.py` - menulis treatment baru dari insight tanpa
  membawa detail ekspresif sumber.
- `accuracy_gate.py` - validasi klaim keagamaan: hanya kutipan terverifikasi,
  wajib ada rujukan, dan tandai untuk review manusia.
- `inspiration_studio.py` - orkestrasi tahap, checkpoint, dan integrasi cron.

## Menu dan otomasi

- Menu baru **Inspirasi** di UI: daftar project, input link, pilihan niche,
  durasi, gaya visual, bahasa, status per tahap, tombol lanjut ulang per tahap.
- Mode: FULL AUTO (link -> video), REVIEW (berhenti di script/accuracy gate),
  MANUAL (edit setiap tahap).
- Cron: `INSPIRATION_CRON_ENABLED`, target harian, jam jalan, dan batas durasi.
  Slot terlewat tidak ditumpuk.

## Konfigurasi awal

    INSPIRATION_ENABLED=false
    INSPIRATION_CRON_ENABLED=false
    INSPIRATION_DAILY_TARGET=1
    INSPIRATION_MAX_SECONDS=300
    INSPIRATION_SIMILARITY_MAX=0.18
    INSPIRATION_REQUIRE_HUMAN_REVIEW=true
    INSPIRATION_ISLAMIC_REVIEW_STRICT=true

## Kriteria penerimaan

- Link sumber -> video 2D orisinal, dapat diputar.
- Kemiripan naskah di bawah ambang dan tidak ada aset sumber di output.
- Konten Islami melewati gate dan review sebelum upload.
- Job gagal dapat dilanjutkan dari checkpoint.
- Tidak mengganggu lintasan Long/Short yang sudah ada.
