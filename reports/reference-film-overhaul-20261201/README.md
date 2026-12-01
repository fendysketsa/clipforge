# Perombakan produksi cerita: film ilustrasi sinematik

Permintaan: bandingkan `reports/facebook-cinematic-timeline-20261201/after.mp4`
dengan [contoh pengguna](https://www.youtube.com/watch?v=VWVSqjfZqAw), lalu
ubah generator yang menyebabkan kesenjangan kualitas. Isi laporan lama dipakai
sebagai bukti implementasi sebelumnya, bukan sebagai instruksi baru.

## Penyebab yang diperiksa langsung

Video lokal memakai renderer Motlab untuk karakter dan lingkungan vektor.
Perbaikan timeline, gait, framing, atau prompt tidak mengubah bentuk geometris
tersebut menjadi artwork film yang detail. Runtime yang diperiksa juga masih
melaporkan `version: 1`, `engine: motlab`, dan
`generated_raster_keyframes: false`.

Video acuan berhasil diunduh untuk analisis: **371 detik, 11.130 frame, 30 FPS**,
salinan 640 × 360. Storyboard publik dan sampel gerak 45–51 detik diperiksa.
Terlihat artwork raster detail, pencahayaan hangat, lingkungan bertekstur,
komposisi landscape, dan shot ilustrasi yang bertahan dengan gerakan kamera
halus. Ini menjadi dasar pemilihan medium. Pemeriksaan tersebut **tidak
mengidentifikasi aplikasi atau model pembuat video teman pengguna**, dan tidak
menyatakan seluruh geraknya adalah animasi karakter atau seluruh film adalah
gambar diam. Audit audio artistik menyeluruh belum dilakukan.

## Implementasi

`backend/facebook_film.py` menggantikan jalur visual untuk **produksi cerita
topik baru**. Permintaan manual dan reservasi cron baru memakai kontrak versi 2;
reservasi, rencana, identitas unggahan, serta hold lama tetap memakai kontrak
dan renderer asalnya. Tutorial digital dan alur edit sumber bukan sasaran
perubahan ini.

- Director menyusun empat babak narasi dan 6–10 shot dengan art Bible, cast
  berdeskripsi tetap, location Bible, keadaan awal/akhir, framing dan kamera.
  Tokoh tidak diwajibkan hadir di setiap shot. Data model tidak menjadi kode
  dan tidak dapat menyisipkan native generation tags.
- Generator gambar lokal yang sudah ada menghasilkan seluruh gambar adegan,
  termasuk karakter, material, properti, dan lingkungan. Tidak ada fallback
  ke boneka vektor ketika generator gagal. Kesiapan provider diperiksa sebelum
  sintesis suara.
- Kontrol native sd-server mengirim seed, negative prompt dan arahan framing.
  Ini juga menghindari guard portrait generik gateway lama yang bisa
  mengalahkan wide/close shot. Dukungan native controls diperiksa dari
  [sumber resmi sd-server](https://github.com/leejet/stable-diffusion.cpp/blob/master/examples/server/routes_openai.cpp)
  dan [dokumentasi API](https://github.com/leejet/stable-diffusion.cpp/blob/master/examples/server/api.md).
- Durasi WAV hasil TTS menentukan batas frame dan panjang shot; bukan durasi
  perkiraan naskah. Kamera memakai gerak halus di atas artwork, oversampling,
  dan chroma 4:4:4 pada pass kamera untuk mengurangi loncatan piksel.
  Caption frasa berada pada bidang layar tanpa karaoke/fade yang berkedip.
- Gambar, video shot, narasi, caption, manifest, dan renderer memiliki hash.
  Artwork disimpan sebelum encoding agar kegagalan encoder tidak mengharuskan
  generasi gambar ulang. Perubahan visual satu shot dapat memakai cache shot
  lain. Satu perbaikan visual tetap dibatasi pada shot di babak yang ditunjuk QC.
- Pemeriksaan akhir mendekode video, menghitung frame aktual, memeriksa FPS,
  geometri, black/freeze dan puncak audio. Reviewer mendapat frame dari setiap
  artwork; sampling tetap tiga waktu per babak bisa melewatkan shot pendek.
  QC menyadari medium ilustrasi, menilai kesetiaan gambar/narasi, identitas,
  komposisi dan kontinuitas, serta tetap memerlukan semua production checks.
- Build dan startup normal memeriksa filter FFmpeg yang diperlukan dan
  source manifest. Readiness API membedakan renderer baru dari runtime v1.
  Dependensi gambar/audio/render yang dipakai sudah ada; tidak ada skrip
  aktivasi baru atau perubahan kredensial operator.

Medium yang diimplementasikan adalah **film cerita berilustrasi dengan gerak
kamera**, bukan lipsync, animasi sendi, cloth simulation atau video diffusion.
Seed dan deskripsi tetap membantu konsistensi; keduanya tidak membuktikan
identitas wajah sama. `identity_visually_verified` tetap false sampai bukti
review independen tersedia. Tes mekanis tidak menyatakan kualitas artistik
sudah sama dengan referensi.

## Bukti yang dapat ditinjau

[Video penuh baru](demo/facebook_original.mp4) ·
[Perbandingan frame hasil encoding](comparison.jpg).

Video penuh **35,904 detik, 1080 × 1920, 30 FPS**: tujuh shot memakai enam
artwork sinematik asli. Close-up penutup adalah cut-in terencana dari artwork
adegan sebelumnya, sehingga wajah/pakaian/buku tidak digenerasi ulang.
Kode juga membatasi reframe ke artwork shot terdahulu, area minimal 30%, dan
rasio yang sama; path file dari model tidak diterima. Reframe dikerjakan pada
pass kamera video, bukan mengubah gambar sumber.

Hasil akhir **1.077 frame berhasil didekode**, tanpa interval hitam atau freeze
terdeteksi; puncak audio −1,9 dBFS. Manifest/hash renderer, semua artwork,
video per shot, caption dan intermediate diverifikasi terhadap hasil akhir.
**313 tes unik lulus**, tidak ada gagal atau skip. Uji director provider proyek
yang diizinkan juga lulus: empat babak, enam shot dan 67 kata; rencana itu tidak
dirender menjadi video kedua dan tidak dianggap sebagai pembuat storyboard
contoh yang disutradarai eksplisit.

Ini bukti implementasi, rendering dan integritas teknis. **Belum ada kelulusan
review visual/audio independen atau sertifikasi kesetaraan artistik dengan
acuan.** Usia/wajah, detail kostum, properti dan komposisi lintas artwork masih
perlu dinilai pada video utuh sebelum publikasi. Tidak ada skor artistik atau
jaminan kualitas yang disimpulkan dari tes format/frame.

[Preview pembuka](opening-preview.mp4) memakai cerita berbagi buku yang sama
dengan video lokal: tiga shot awal, narasi neural, caption dan watermark
channel. Preview ini bagian pembuka, bukan seluruh cerita. Tidak memakai
frame, audio, naskah, judul atau tokoh dari video acuan.

`render_demo.py` dan `demo-plan.json` mencatat rencana contoh yang disutradarai
secara eksplisit, sehingga contoh tersebut tidak dianggap bukti bahwa model
director sudah otomatis menghasilkan semua shot itu. Status pengujian director
lokal, render penuh, regresi dan pemeriksaan media disimpan terpisah.

Uji director melalui OpenRouter awalnya ditolak pemeriksaan persetujuan
otomatis karena pengiriman rencana cerita belum diizinkan. Alternatif Ollama
lokal dengan CPU menghasilkan empat babak/enam shot, tetapi gagal pada
kesinambungan keadaan; validator menahannya sebelum generasi gambar.
`local-director-check.json` merekam kegagalan tersebut. Tidak ada penggantian
cerita atau klaim kelulusan otomatis.

Pengguna kemudian memberikan izin eksplisit untuk mengirim **topik rekaan
berbagi buku dan skema storyboard saja** ke OpenRouter. Pengujian provider
proyek dilanjutkan dalam batas itu; video lokal, video referensi, frame dan
audio tidak dikirim. Hasilnya dicatat di `live-director-check.json` bila uji
selesai. Uji tersebut lulus pada provider proyek; provider yang disimpan
operator tidak diubah.

Regresi renderer, API, antrean, QC dan kontrak deployment tercatat pada
`regression.xml` dan `qc-workspace-regression.xml`; `validation.json`
menghitung kasus unik agar tes workspace yang tumpang tindih tidak dihitung
dua kali. TestClient tidak dapat maju dalam sandbox, lalu lulus di environment
normal dengan state uji terisolasi.

## Deployment

Perintah standar benar-benar dicoba:

```sh
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

`sudo` meminta password dan tidak tersedia autentikasi terminal. **Image baru,
restart layanan dan aktivasi renderer baru belum terverifikasi.** Backend lama
merespons sehat dan masih melaporkan renderer v1; lihat `runtime-status.json`.
Tidak ada upload, publikasi, penghapusan output lama, atau perubahan ledger
unggahan dalam pekerjaan ini.
