# ClipForge V5 — audit dan hasil implementasi

[Film V5](http://localhost:8010/outputs/kopi-keempat-v5/Kopi-Keempat-v5.mp4) · [Perbandingan V4/V5](http://localhost:8010/outputs/kopi-keempat-v5/Kopi-Keempat-v4-vs-v5.mp4) · [Baseline V4](http://localhost:8010/outputs/kopi-keempat-v5/Kopi-Keempat-v4.mp4) · [QC per shot](http://localhost:8010/outputs/kopi-keempat-v5/qc.json) · [Timeline](http://localhost:8010/outputs/kopi-keempat-v5/timeline-v5.json)

## Audit dan keputusan

| Jalur yang ada | Yang sudah berjalan | Temuan yang ditangani |
| --- | --- | --- |
| Studio Inspirasi / Cinematic | Director Ollama lokal, mode manual/preset, renderer ilustrasi Canvas pada clock pose 60 Hz, Pocket TTS, checkpoint dan QC per shot | Kamera memakai pembagian durasi tetap dan narasi aksi tidak menggerakkan rig. Gestur saling menyapa selalu mengikuti preset. Kedipan bergantung pada periode yang sama; ekspor suara tidak memakai kontak kaki untuk foley. |
| Rig dan renderer yang dipakai proyek lama | [Rig](../backend/animation_rig.py), [film motion](../backend/film_motion.py), [timeline](../backend/facebook_timeline.py), dan [interaksi](../backend/facebook_object_interaction.py) mendukung IK, blok posisi, properti dan kontinuitas | Solver IK terduplikasi dan arah rantai degenerat saat target tepat pada akar. Struktur tulang belum bisa dipakai langsung untuk kalkulasi FK/skin yang sama pada produksi Cairo. |
| Kopi Keempat V4 | Identitas, dialog, meja, genggaman, cutaway Oyen dan koreografi lengkap | Lip sync mengalokasikan huruf rata sepanjang kalimat; kedipan ditentukan daftar waktu; kain dan pelat lingkungan hampir statis; cangkir hanya diangkat sedikit di penutup. Render ulang memakai potongan GOP tetap, belum berbasis receipt shot. |
| Motion Comic, Motlab, Remotion dan pekerja neural | Proyek lama dan mode lain tetap memiliki renderer/kontrak masing-masing | Tidak ada dependensi yang dicopot: HyperFrames/Chromium untuk Studio, Cairo untuk produksi vektor, FFmpeg/OpenCV untuk encode/QC, Torch/Pocket untuk suara. Tidak perlu menggandakan renderer atau memakai model generatif per frame. |

Urutan implementasi: **P0** clock acting, FK/IK dan pose interaksi; **P1** framing, lingkungan, audio, QC dan replay shot; **P2** efisiensi encode dan memori saat membuat perbandingan. V4 tetap baseline; perintah `render.py` tanpa `--v5` masih membuka jalur legacy.

## Yang berubah

- [`backend/cinematic/acting.py`](../backend/cinematic/acting.py) mengevaluasi keadaan bicara, dengar, persiapan dan respons per aktor. Tatapan dan gestur ditambatkan ke beat cerita atau properti; seed hanya mengatur kedipan, napas, dan variasi lingkungan. Viseme memakai energi PCM, perkiraan batas kata/fonem dan koartikulasi.
- [`backend/animation_rig.py`](../backend/animation_rig.py) menyediakan FK terhadap hierarki, batas rotasi, skinning berbobot, dan IK dua tulang dengan batas tekuk opsional. Kopi Keempat memakainya untuk rantai badan–bahu–leher–kepala, kontak lengan dan deformasi kontrol kerudung; bentuk jari tetap memakai pose artistik yang dibaurkan. [`natural.py`](../productions/kopi-keempat/natural.py) mengikat rim cangkir ke mulut dan gagang ke titik genggaman sepanjang gerak menyeruput. HP tetap di posisi yang sama setelah dilepas.
- [`film_motion.py`](../backend/film_motion.py), [`local_film.py`](../backend/cinematic/local_film.py), dan renderer [Canvas](../backend/motlab/film-stage.mjs) memakai acting yang sama pada jalur Studio. Aksi yang dikenali di arahan: lambaian, anggukan, menunjuk, angkat bahu, menyimak, dan jabat tangan sesudah kedua aktor berhenti. Arahan manual dapat memakai `extreme_close`, `pov`, `establishing` dan `rack_focus`; kamera lama tetap berlaku. Pembagian shot non-demo memperhitungkan kepadatan dialog tanpa mengubah durasi total.
- [`film.py`](../productions/kopi-keempat/film.py), [`village.py`](../productions/kopi-keempat/village.py), dan [`insert.py`](../productions/kopi-keempat/insert.py) memisahkan pelat latar, warung, meja, karakter, uap dan partikel. Framing HP, “Aduh, lupa”, dan penutup diperbarui; arah panggung tetap Harun di kiri/Nisa di kanan. Dedaunan, debu, cahaya, uap dan napas Oyen memakai clock deterministik. Foley napas, kain, seruput dan keramik baru memakai waktu aksi serta ducking; rekaman dialog dan naskah tetap sama.
- [`delivery.py`](../productions/kopi-keempat/delivery.py) membuat master, preview perbandingan, data track, SRT dan QC. File sementara dibersihkan oleh scope pekerjaan. Cache shot divalidasi terhadap revisi sumber, clock, encoder, geometri dan receipt QC; regenerate satu shot memakai kembali hasil lain. NVENC diuji sebelum dipakai; libx264 tetap tersedia. Rig dan drawing Cairo berjalan di CPU.

## Build dan run lokal

```bash
python3 productions/kopi-keempat/render.py --v5
```

Python 3.12 dengan Pycairo, NumPy, SciPy, OpenCV, FFmpeg/FFprobe dan font Lato/DejaVu dipakai untuk produksi ini. Sumbernya `story.py` beserta aset tokoh dan warung; clock dialog yang sudah disetujui dipakai bila tersedia. Jika audio turunan belum ada, pipeline mengambil potongan suara lokal dari cache atau checkpoint Pocket TTS yang sudah dipasang, menyusun mix dan timestamp, lalu merender. Tidak ada panggilan API berbayar, download model pada render, atau publikasi otomatis. Untuk perbaikan lokal `--v5 --shot shot-19` hanya merender ulang shot penutup sejak V5.4; jika cache master belum lengkap, shot tetap disimpan dan master lama tetap valid. Hak akses deploy Docker terpisah dari produksi lokal ini; deployment aplikasi mengikuti [AGENTS.md](../AGENTS.md).

## Perbandingan dan batas QC

| Waktu dalam film | V4 | V5 |
| --- | --- | --- |
| 00:18 | HP dipegang pada pose lama, gestur muka memakai durasi huruf. | Gaze mengunci ke layar saat pesan dibaca, tatapan kembali ke lawan bicara, dan pembukaan/pelebaran mulut mengikuti energi rekaman. |
| 00:22 | Kontur leher sudah diperbaiki, tetapi postur dan tatapan lebih seragam. | Kepala dan leher mengikuti bahu, reaksi pendengar menyusul giliran bicara, opening hold mempertahankan tempo komedi. |
| 00:34 | HP berputar dan diparkir pada meja. | Posisi parkir tetap; fokus mendekat ke aksi, lapisan latar terpisah, jari dilepas setelah kontak, kain menyusul perpindahan postur. |
| 00:57–00:59 | Cangkir sedikit diangkat. | Gerak dari meja ke bibir lalu kembali; gagang mengikuti tangan, rim bersentuhan dengan bibir dan bunyi keramik masuk saat cangkir menyentuh meja. |

QC menyimpan 20 receipt shot: batas sendi, kontinuitas pose, jendela bicara, kontak properti, tumpuan, keragaman gerak (indikator pose, bukan penilai akting), coverage kamera serta decode, frame hitam/beku, flicker dan integritas audio master. QC geometris memakai bidang proyeksi dan tidak menyertifikasi semua jenis penetrasi atau kualitas anatomi. Validasi visual memakai potongan komparasi; pembuktian kualitas profesional tetap membutuhkan tinjauan artistik.

### Pengujian

- Suite terarah: **229 lulus, 1 dilewati**. Uji yang dilewati memerlukan executable `espeak-ng` dari image Docker. Tes mencakup jalur Cinematic dan Motion Comic lama, rig, properti, timeline, dan integrasi Studio. Chromium menerima clock pose yang dibake dan merender gestur serta perubahan kamera; file V4, V5, dan komparasi dapat di-seek pada HTTP lokal.
- Kedua master: 1920×1080, 24 FPS, 60 detik, 1.440 frame terdekode. V5 mencatat **829 frame kontak HP**, **60 frame genggaman cangkir yang terangkat**, **10 frame rim di bibir**, 0 frame hitam, dan puncak audio sekitar −2,22 dBFS.
- Host: Ubuntu 24.04, RTX 3050 Laptop 4 GiB, RAM 16 GB. Seluruh master V5 dienkode dengan NVENC. Uji fallback libx264 juga menghasilkan 12 frame pada 1920×1080/24 FPS. Rekonstruksi soundtrack dari 27 potongan cache dan satu sintesis Pocket TTS offline diuji terpisah dari master yang sudah disetujui.
- Render, QC, dan buat komparasi dari awal selesai dalam **107 detik**. `--shot shot-20` selesai dalam **57 detik** termasuk rakit/validasi; 19 shot digunakan kembali dan master identik byte per byte. Receipt menolak salinan cache yang dimodifikasi. Setelah komparasi dipecah per cuplikan, peak RSS yang dilaporkan `/usr/bin/time` turun dari sekitar **6,50 GiB** menjadi **436 MiB**; angka ini bukan total penggunaan RAM seluruh worker.
- 27 subtitle cocok dengan naskah. Manifest memuat 23 track, dengan 10 jejak sampel per frame. Compose config valid; deployment image baru tidak dijalankan dari sesi ini karena sudo dan socket Docker tidak tersedia.

Timing viseme memakai jeda PCM dan batas kata/fonem perkiraan. Compiler tubuh Studio menjalankan aksi dengan pose dan aset yang tersedia; animasi pintu, kursi, cuaca, dan aktivitas baru masih memerlukan rig atau template. Interpolasi frame AI dan upscaling tidak ditambahkan ke jalur master. V5 diverifikasi pada pilot 60 detik. Jalur produksi panjang tetap tersedia; pengujian ini tidak mencakup render panjang end-to-end.
