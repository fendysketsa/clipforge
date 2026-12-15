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

## Status

- Preview 18 shot diperiksa sebagai contact sheet sebelum render penuh
  (`preview-review.json`).
- Render penuh 24 chunk berjalan di latar belakang
  (`reports/adegan-20261215/render-driver.log`), lalu ekspor
  `backend/outputs/pocong-simpul-terakhir-adegan/Simpul-Terakhir-2-menit.mp4`.
- `publication_allowed=false`. Contoh ini tidak dikirim ke FND atau tujuan
  Facebook mana pun, dan bukan klaim publikasi atau monetisasi.
