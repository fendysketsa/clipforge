# Video 3D lokal (dihapus permanen, catatan pemasangan ulang)

Per 16 Desember 2026 jalur video generatif 3D dihapus dari aplikasi. Film
Facebook, horror cinema, dan long-animate sekarang memakai **jalur 2D**:
gambar ilustrasi anime cel-shaded yang digerakkan kamera (`zoompan`, pan,
push-in) atau canvas 2D.

## Yang dihapus

| Bagian | Lokasi lama |
| --- | --- |
| Modul gerak video | `backend/facebook_3d_motion.py` |
| Sinkronisasi gateway | `backend/local_video_gateway_runtime.py` |
| Endpoint gateway | `GET`/`POST /clipforge/video` di `scripts/local-image-gateway.py` |
| Bobot model (~5,9 GB) | `backend/data/local-video/models/` |
| Tuning | `FACEBOOK_3D_STEPS`, `FACEBOOK_3D_PILOT_STEPS`, `FACEBOOK_3D_CPU_QUOTA_PERCENT` |
| Pemakai | `horror_cinema.render_motion`, cabang `wan_local` di `long_animate.py` |

Yang **tidak** dihapus: runtime `sd-cli`, model gambar Z-Image, dan upscaler
Real-ESRGAN di `backend/data/local-image/`. Itu dipakai produksi gambar 2D.

## Kalau ingin memasang kembali

1. Pulihkan kode dari riwayat git, misalnya dari commit `f8ffab5`:
   `git show f8ffab5:backend/facebook_3d_motion.py > backend/facebook_3d_motion.py`
   (lakukan untuk modul dan test yang dihapus).
2. Unduh bobot ke `backend/data/local-video/models/` (ukuran total ~5,9 GB):
   - `wan2-1-vace-Q4_K_M.gguf` dari `moonbox-dev/Wan2.1-VACE-1.3B-GGUF`
   - `umt5-xxl-encoder-Q3_K_M.gguf` dari `city96/umt5-xxl-encoder-gguf`
   - `wan_2.1_vae.safetensors` dari `Comfy-Org/Wan_2.1_ComfyUI_repackaged`
   SHA-256 dan revisi resminya tercatat di riwayat `facebook_3d_motion.py` (`ASSETS`).
3. Kembalikan endpoint `/clipforge/video` di `scripts/local-image-gateway.py`
   dan env `FACEBOOK_3D_*` di `docker-compose.yml`.
4. Untuk horror/long-animate, kembalikan cabang `wan_local` di
   `long_animate.py` dan `horror_cinema.render_motion`.
5. Deploy ulang dengan perintah Compose standar.

Catatan: video generatif lokal sangat berat di GPU kecil. RTX 3050 Laptop 4 GB
hanya cocok untuk shot pendek resolusi rendah, bukan seluruh film.
