# Adegan Simpul Terakhir: dari tiga shot statis ke delapan belas shot

## Kenapa videonya terasa cuma tiga adegan

Naskahnya punya delapan adegan, tetapi sinematografi lama memakai delapan posisi
kamera yang hampir identik (42-58 mm, tinggi sekitar 2 m, semuanya menghadap
kuburan). Selain itu:

- **Mira tidak ada di film.** Yang terlihat hanya lentera statis di tanah, jadi
  semua aksi "Mira berhenti", "Mira mundur sampai pagar", "Mira menyentuh benang",
  "Mira mengetuk nisan" tidak punya pelaku.
- **Surat ditempel ke kamera** sebagai papan besar yang melayang di depan dada
  pocong, bukan benda yang dipegang.

## Perubahan

`backend/cinematic/pocong_film_worker.py`:

1. **Mira sebagai karakter 3D sungguhan.** Tubuh, wajah, rambut, pakaian, dan
   sepatu memakai topologi MakeHuman CC0 dengan morph `asian-female-young`,
   di-skin ke armature 17 tulang yang diturunkan dari penanda `joint-*` asli.
   Mata dan sepatu diikat kaku ke tulang kepala dan kaki. Syal rajutan merah
   adalah torus mesh di leher.
2. **Delapan belas shot terpisah**, masing-masing dengan lensa, f-stop, dan posisi
   yang berbeda:

   | Shot | Adegan | Jenis |
   |---|---|---|
   | knocks | 1 | close-up rendah, tanah berketuk |
   | establish | 1 | wide perkuburan |
   | ots_headstone | 2 | over-the-shoulder ke nisan |
   | hands_letter | 2 | insert surat di tangan |
   | mound_break | 3 | low angle, tanah menggembung |
   | rise | 3 | pocong bangkit, Mira mundur |
   | face | 4 | close-up wajah ayah |
   | red_thread | 4 | extreme close-up benang merah |
   | resolve | 5 | Mira memutuskan |
   | letter_insert | 5 | isi surat terbaca |
   | remember | 5 | Mira mengingat panggilan terakhir |
   | approach | 5 | Mira berjalan ke pocong |
   | reach | 6 | ujung surat menyentuh simpul |
   | knot_release | 6 | simpul melonggar |
   | head_bow | 6 | kepala pocong menunduk |
   | return | 7 | pocong turun kembali |
   | aftermath | 7 | Mira bertahan sampai makam rata |
   | dawn | 8 | subuh, Mira mengetuk nisan tiga kali |

3. **Aksi yang mengikuti naskah**: Mira berjalan, mundur, membaca surat,
   menjinjit dan menyentuh benang, lalu berlutut mengetuk nisan. Kaki memakai
   siklus langkah dengan tumpuan tetap, tangan memegang lentera dan surat.
4. **Lampu per shot**: exposure dan porsi lampu bulan/isi/rim berbeda untuk shot
   malam yang sempit, plus lampu praktis lentera yang bergerak bersama tangan.

## Hasil render dan QC

- Preview 18 shot diperiksa sebagai contact sheet sebelum render penuh
  (`preview-review.json`), lalu render 24 chunk dan ekspor selesai.
- Delivery: `backend/outputs/pocong-simpul-terakhir-adegan/Simpul-Terakhir-2-menit.mp4`,
  120,0 s, 1080x1920, 3600 frame, 30 fps (animasi native 12 fps),
  SHA-256 `8b940cb9bd59ecc1bce4285a6bf23f3c57103957ad9511576defb61cf23ee528`.
- `verify_delivery.py` (`delivery-verification.json`): 3600 frame, 1080x1920,
  30 fps, 120,0 s, audio AAC stereo 48 kHz 120,0 s, tujuh sampel shot berbeda,
  `blackdetect` dan `freezedetect` kosong, mean -19,7 dB / peak -1,5 dB,
  `failures: []`, `passed: true`.
- Deteksi pergantian adegan pada file final menemukan 12 cut keras
  (1,23 s yang merupakan flash-forward pembuka, lalu 4,63; 41,73; 50,97; 58,8;
  64,47; 71,9; 77,97; 83,97; 87,97; 93,23; 97,73 s), belum termasuk cut yang
  gradasinya mirip.
- `check_chunk_continuity.py`: dua sambungan menonjol (006->007 = 12,8;
  015->016 = 15,2) sehingga skrip menandai `passes=false`. Diukur ulang
  terhadap tetangganya, nilai itu sama dengan gerakan normal di dalam chunk yang
  sama (join 7,4 vs baseline 7,8; join 11,3 vs baseline 11,5), jadi itu gerakan
  kamera/pocong yang cepat, bukan lompatan frame. Tidak ada chunk yang hilang.
- Backend yang sedang berjalan menyajikan file yang sama:
  `GET /outputs/pocong-simpul-terakhir-adegan/Simpul-Terakhir-2-menit.mp4`
  mengembalikan 200, 81.930.982 byte, SHA-256 identik.
- `publication_allowed=false`. Contoh ini tidak dikirim ke FND atau tujuan
  Facebook mana pun, dan bukan klaim publikasi atau monetisasi.
