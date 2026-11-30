# Audit DualStyleGAN issue 106 untuk ClipForge

Diperiksa 30 November 2026, Asia/Jakarta. Audit mencakup issue, jawaban pemilik, README, lisensi kedua proyek, environment, kode inference VToonify, dan jalur visual ClipForge saat ini. Tidak menjalankan inference model atau mengunduh checkpoint.

## Hasil dan koreksi

[Issue 106](https://github.com/williamyang1991/DualStyleGAN/issues/106) menanyakan hasil seperti ToonApp yang mempertahankan pakaian dan lingkungan. Pemilik tidak mengetahui implementasi ToonApp; ia menyarankan VToonify untuk kasus wajah yang tidak di-crop/aligned dan tidak menjamin kesamaan hasil. Status closed bukan bukti masalah tersebut sudah diselesaikan.

[DualStyleGAN](https://github.com/williamyang1991/DualStyleGAN) melakukan transfer gaya portrait berbasis contoh. Ini bukan pembuat gerak tubuh, rig 3D, atau film dari naskah. [VToonify](https://www.mmlab-ntu.com/project/vtoonify/) memperluas stylization ke video portrait dengan kontrol gaya dan konsistensi temporal. Keduanya memerlukan visual sumber; hasil foto tidak membuktikan animasi penuh atau preservasi detail tanpa perubahan.

Untuk mencoba gaya pretrained, training baru tidak selalu diperlukan. Untuk gaya custom, penulis mengarahkan ke pelatihan model terkait. [README VToonify](https://github.com/williamyang1991/VToonify/blob/main/README.md) menjelaskan checkpoint dan opsi tersebut. Tidak ada bukti bahwa semua wajah, seluruh badan, pakaian, latar, dan adegan multi-orang pasti dipertahankan sempurna.

## Kecocokan produksi

| Aspek | Temuan | Keputusan |
| --- | --- | --- |
| Lisensi | [DualStyleGAN](https://github.com/williamyang1991/DualStyleGAN/blob/main/LICENSE.md) dan [VToonify](https://github.com/williamyang1991/VToonify/blob/main/LICENSE.md) memakai S-Lab License 1.0: izin penggunaan nonkomersial; penggunaan komersial diminta menghubungi pemilik. | Bukan dependensi gratis untuk diasumsikan tersedia bagi produksi monetisasi. Tidak memasang atau mengimpor model/kodenya. |
| Kebutuhan ClipForge | Animasi cerita memerlukan blocking, kamera, karakter, properti, suara, dan timeline; portrait toonification hanya mengubah tampilan visual sumber. | Tidak mengganti backend animasi Blender atau renderer motion graphics. |
| Kompatibilitas | [Environment referensi](https://github.com/williamyang1991/VToonify/blob/main/environment/vtoonify_env.yaml) menggunakan Python 3.8, PyTorch 1.7.1, dan CUDA 10.1. Backend ClipForge memakai Python 3.12 dan paket GPU modern. | Kompatibilitas langsung belum terbukti; tidak menurunkan dependensi produksi. Ini hasil pemeriksaan spesifikasi, bukan kegagalan instalasi yang sudah diuji. |
| Crop dan konteks | [Inference](https://github.com/williamyang1991/VToonify/blob/main/style_transfer.py) memakai parameter resize/crop dari frame pertama saat `--scale_image` aktif. | Wajah bergerak jauh atau perubahan shot membutuhkan penanganan tersendiri; jangan mengasumsikan seluruh latar tetap terlihat. |
| Audio | Jalur inference menulis frame lewat OpenCV VideoWriter, tanpa menyalin track audio. | Jika kelak diintegrasikan setelah lisensi diselesaikan, audio sumber harus dipertahankan melalui mux terpisah dan diverifikasi. |
| Konsistensi | Style code dipakai tetap sepanjang video, tetapi bukan sertifikasi identitas atau kualitas setiap frame. | Tetap membutuhkan pemeriksaan identitas, frame, konteks dan audio pada hasil nyata. |

## Prinsip yang relevan sudah tersedia

Pemisahan identitas dari gaya adalah prinsip yang cocok. ClipForge saat ini memiliki `art_bible`, `character_bible`, dan `location_bible` terpisah pada `backend/long_animate.py`. Referensi karakter diteruskan pada shot yang relevan; shot objek saja tidak diberi referensi manusia. Ada pemeriksaan dasar drift gaya/referensi, tetapi metrik histogram bukan verifikasi identitas biometrik atau jaminan kesinambungan video.

Lima tes yang sudah ada dijalankan kembali untuk memeriksa perilaku tersebut: penguncian identitas pada prompt, pengiriman referensi ke Gemini dan endpoint edit lokal, penolakan referensi manusia untuk shot objek, dan penerusan referensi untuk shot satu tokoh. **5 passed, 118 deselected**. Tes berjalan pada environment host, bukan bukti container aktif atau hasil inference GAN.

```bash
PYTHONPATH=/tmp/clipforge-free-animation-python:backend python -m pytest backend/tests/test_long_animate.py -q -k 'named_english_identity_reaches_generation_prompt_before_other_direction or object_only_shot_never_receives_human_character_reference or single_character_shot_receives_character_reference or gemini_receives_previous_character_reference or local_z_image_sends_character_reference_to_edits_endpoint'
```

## Status penerapan

Tidak ditemukan komponen model yang layak langsung ditambahkan ke jalur komersial saat ini. Prinsip yang cocok sudah tercakup dan diuji, sehingga tidak dibuat implementasi duplikat atau filter pengganti yang diklaim sebagai DualStyleGAN/VToonify.

Perubahan pada tugas ini hanya laporan audit. Tidak ada perubahan kode runtime, dependensi, pengaturan operator, gate produksi/publikasi, atau identitas upload. Tidak dilakukan rebuild, inference model, upload, atau publikasi. Tugas audit ini tidak memerlukan rebuild; status perubahan lain yang sudah ada di workspace tetap terpisah.
