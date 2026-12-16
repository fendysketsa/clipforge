# Handoff: motion 2D berlapis untuk film Facebook

Ditulis 16 Desember 2026. Lanjutkan di sesi lain (Codex). Tetap **2D** - jangan
kembali ke render 3D: perangkat 4 GB tidak sanggup.

## Yang sudah ada

- `backend/facebook_2d_motion.py` (baru, belum di-commit):
  - `depth_hint(image)` - bobot kedalaman ringan dari luminance yang diblur.
  - `eased(value)` - smoothstep.
  - `compose(base, variant, frames, parallax=2.5, sway=1.0)` - crossfade dari
    base ke varian sambil varian bergeser mengikuti bobot kedalaman.
  - `write_frames(frames, folder, prefix)` - menyimpan PNG berurutan.
- `backend/tests/test_facebook_2d_motion.py` (baru, belum di-commit):
  - 3 tes lulus, 1 gagal: `test_motion_is_monotonic_and_depth_weighted`.
  - Kegagalan ada di asersi akumulasi gerak (jarak frame ke base), bukan di
    ukuran atau tipe keluaran.

## Langkah berikutnya

1. Perbaiki properti yang diuji pada tes yang gagal (atau perilaku `compose`):
   jarak frame ke base harus naik dari 0 (frame pertama = base) sampai frame
   terakhir. Periksa apakah `np.roll` membungkus tepi atau bobot kedalaman
   terlalu kecil di area yang diuji.
2. Varian shot: hasilkan 2-3 varian per shot dari seed/reference yang sama
   (netral, mata menutup, mulut bicara, rambut bergeser) memakai generator
   gambar yang sudah ada, hanya untuk subjek yang memang bergerak.
3. Sambungkan ke `backend/facebook_film.py` sebagai motion kind 2D (bukan
   `camera_over_still_artwork` murni), tetap lewat QC visual yang sama.
4. Uji satu shot pendek sebelum produksi penuh, lalu bandingkan dengan hasil
   sekarang.

## Konteks penting

- Engine film Facebook saat ini `MOTION_KIND = 'camera_over_still_artwork'`
  (`backend/facebook_film.py`) - gerak hanya kamera di atas gambar diam.
- QC visual ada di `backend/facebook_visual_quality.py`; jangan melemahkan gate.
- Caption publik divalidasi `facebook_strategy.public_caption`: kata seperti
  "ikuti", "like", "share", "follow", "komentar" membuat baris dibuang. Caption
  kosong menggagalkan upload dengan `409: Caption Facebook belum tersedia.`
- `publication_allowed=false` untuk contoh film; hold YouTube aktif sampai
  2027-03-12. Jangan publikasikan apa pun saat menguji.
