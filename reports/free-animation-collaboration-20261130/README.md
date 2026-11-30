# Kolaborasi animasi lokal gratis

30 November 2026, Asia/Jakarta. Permintaan pengguna: gratis dan usable, tanpa API berbayar, kredit, trial, langganan, atau perpindahan tersembunyi ke provider berbayar. Preferensi tersebut juga sudah dicatat di memory.

## Yang diimplementasikan

1. **SDXL + ControlNet Canny img2img** mengolah gambar sumber menjadi referensi gaya, dengan kontrol struktur dan intensitas perubahan yang dibatasi.
2. **Wan2.1 VACE 1.3B** menerima referensi hasil SDXL. Untuk sumber video, gerak tepi gambar sumber menjadi kontrol tambahan; sumber gambar memakai reference-to-video. Model tetap generatif, sehingga kemiripan identitas dan geraknya harus dinilai pada hasil nyata.
3. **OpenCV** melakukan finishing ringan yang mempertahankan tepi, tanpa warp, quantization agresif, atau pencampuran frame. Ini bukan pengganti neural toonification dan tidak diklaim memberi hasil seperti ToonApp.

Mode `hybrid` mewajibkan ketiga tahap. Jika tahap neural tidak siap/gagal, proses berhenti; tidak diam-diam menjadi filter CPU atau memanggil provider berbayar. Mode `opencv` secara eksplisit hanya melakukan tahap finishing.

Model gambar dilepas sebelum model video dimuat. Worker menggunakan CPU offload, termasuk sequential offload pada GPU kecil, dan satu file lock mencegah dua job fitur ini berebut GPU. Parameter, model/revisi snapshot, tahap yang benar-benar berjalan, hash sumber/output, dan keputusan review dicatat dalam receipt. Sumber tidak ditimpa. Audio video sumber disalin kembali melalui mux, bukan hilang bersama frame hasil generasi.

Kode utama: `backend/free_animation.py`, `free_animation_worker.py`, dan `free_animation_api.py`. Dependensi worker dipisah di `/opt/free-animation` melalui `requirements-free-animation.txt`, tanpa menurunkan paket backend/transkripsi.

## Gratis yang dimaksud

Inference dilakukan di mesin lokal. Worker hanya mengunduh aset model publik dari daftar tetap melalui Hugging Face, dengan implicit token dinonaktifkan. Tidak ada endpoint inference eksternal, kunci API generasi, kredit, atau penyedia berbayar dalam worker ini. Checkpoint tersimpan di volume `/app/data/free-animation/models` saat penggunaan neural pertama yang lolos preflight.

- [SDXL base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md) dan [ControlNet Canny SDXL](https://huggingface.co/diffusers/controlnet-canny-sdxl-1.0): OpenRAIL++ dengan ketentuan penggunaannya, bukan izin tanpa batas.
- [Wan VACE 1.3B](https://huggingface.co/Wan-AI/Wan2.1-VACE-1.3B): metadata/lisensi Apache-2.0 dan paragraf penggunaan pada README. Konversi Diffusers mengikuti model sumber tersebut. Pipeline memakai [API Diffusers 0.35.2](https://github.com/huggingface/diffusers/blob/v0.35.2/src/diffusers/pipelines/wan/pipeline_wan_vace.py).
- [OpenCV](https://opencv.org/license/): Apache-2.0 untuk versi terpasang. Tidak membutuhkan model unduhan atau GPU.

## Pemakaian setelah rebuild

Tidak ada UI baru pada tugas ini. Fitur tersedia lewat API dan CLI backend:

- `GET /api/free-animation/capabilities`: kesiapan paket, GPU, RAM, dan keberadaan metadata snapshot. Pemeriksaan ini bukan sertifikasi hasil render.
- `POST /api/free-animation/jobs`: job eksplisit dengan sumber yang sudah berada di folder uploads/outputs. Traversal dan symlink yang keluar folder ditolak.
- `GET /api/free-animation/jobs/{id}`: status serta URL output setelah selesai.

Contoh request finishing CPU:

```json
{"source":"source.mp4","mode":"opencv","seconds":3}
```

Contoh request kolaborasi, hanya bila sumber daya siap:

```json
{"source":"source.mp4","mode":"hybrid","seconds":3,"prompt":"Original warm cartoon illustration. Preserve the subject, clothing and setting. The child pedals slowly along the road."}
```

Klip eksperimen dibatasi 1–5 detik per request. Wan memakai timeline frame `4n+1` pada 16 FPS; durasi native dapat sedikit lebih panjang daripada permintaan. Long Animate menormalisasi hasil ke durasi shot editorial.

Untuk Long Animate tersedia provider `free_hybrid`. Planner membagi scene panjang agar setiap shot beserta handle transisinya muat dalam batas lima detik. Mode ini menolak endpoint gambar jarak jauh dan perencanaan LLM jarak jauh. Konfigurasi `.env` dan pilihan operator yang sudah ada tidak diubah otomatis, karena worker neural belum siap pada kondisi sumber daya yang terukur.

## Hasil yang benar-benar diverifikasi

- **196 tes lulus**: video CPU dengan decode/audio nyata, urutan orchestration tiga tahap dengan worker tiruan, penolakan fallback saat neural tidak siap, path confinement API, job nonpublishing, lock, batas shot/transisi, pembatasan endpoint berbayar, serta regresi Long/cinematic/deployment. Tes orchestration bukan hasil inference SDXL/Wan. Tes dijalankan pada environment host terisolasi, bukan image produksi baru.
- Impor pipeline SDXL ControlNet dan Wan VACE dari Diffusers yang dipilih berhasil. Pemeriksaan signature mengonfirmasi dukungan reference image. Paket uji ada di `/tmp`; paket produksi dipasang oleh Dockerfile pada rebuild normal.
- [Preview OpenCV nyata](opencv-preview/final.mp4): **360 × 640, 30 FPS, 3 detik, 90 frame**, semuanya berhasil didekode dan audio sumber tetap tersedia. [Perbandingan frame](opencv-comparison.jpg) sudah diperiksa. Sumber adalah preview kartun milik proyek yang sudah ada; ini bukti finishing, bukan demo neural baru.
- GPU host berhasil dibaca setelah pemeriksaan di luar sandbox: RTX 3050 Laptop, 4096 MiB VRAM. Probe worker terakhir melihat sekitar **1,63 GiB RAM tersedia dan 1,23 GiB VRAM tersedia**; angka berubah mengikuti workload. Status neural tetap **belum siap**.
- Guard awal mensyaratkan 12 GiB RAM tersedia dan 2 GiB VRAM bebas sebelum pemuatan. Ini kebijakan konservatif implementasi, **bukan minimum resmi atau jaminan render**. Checkpoint besar belum diunduh dan **inference SDXL/Wan belum dijalankan/diverifikasi**. Tidak dilakukan penggusuran job/model milik proses lain untuk memaksakan pengujian.
- Compile Python dan `git diff --check` lulus.

Detail bukti ada di [validation.json](validation.json) dan [receipt CPU](opencv-preview/receipt.json).

## Aktivasi dan batas publikasi

Instalasi worker, fingerprint sumber/dependensi, serta pemeriksaan impor dan filter CPU masuk Docker build/startup biasa. Cache model memakai volume data yang sudah dipersistenkan. Tidak ada activation script terpisah. Semua output fitur ini tetap memerlukan review dan tidak membawa izin publikasi.

Perintah deployment standar sudah dicoba:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Sudo meminta password, sehingga build/restart tidak berjalan. **Integrasi sumber selesai dan OpenCV diuji; image baru, API pada layanan produksi, dan kolaborasi neural belum aktif/terverifikasi.** Tidak ada upload atau publikasi, dan gate visual Blender yang sebelumnya menahan produksi tetap dipertahankan.
