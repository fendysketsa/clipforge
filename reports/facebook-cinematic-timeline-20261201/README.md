# Facebook Reels: timeline dan motion berbasis adegan

## Temuan audit

Jalur Facebook sudah punya storyboard JSON, MotLab Canvas, narasi Microsoft Edge TTS, dan encoding FFmpeg. Masalah ada di antara storyboard dan compositor: semua aksi lama memakai 70% tengah durasi adegan, kaki melangkah menurut waktu global, dan kamera hanya memakai satu skala per adegan. Sound design juga mengambil bunyi antarmuka dari timeline panel meskipun yang tampak adalah tokoh berjalan atau menyerahkan properti.

## Perubahan

- Permintaan Reel dari topik dan cron seri cerita memilih kontrak produksi yang sama. Sutradara bisa menandai frasa aksi dan ekspresi per adegan. Posisi tokoh dan properti tetap diperiksa antaradegan, termasuk jangkauan tangan saat properti berpindah.
- Director memakai provider proyek secara default. Untuk Ollama atau gateway yang kompatibel dengan OpenAI, set `FACEBOOK_DIRECTOR_BASE_URL` (misalnya `http://127.0.0.1:11434/v1`), `FACEBOOK_DIRECTOR_MODEL`, dan `FACEBOOK_DIRECTOR_API_KEY` jika diperlukan. Provider review independen punya konfigurasi sendiri.
- Timeline menggunakan durasi WAV dan cue Microsoft TTS yang benar-benar dihasilkan. Tracking mengikuti posisi tokoh; insert mengikuti properti; close-up menekankan reaksi. Gait mengikuti jarak yang ditempuh, latar dan foreground bergerak dengan kedalaman berbeda, dan caption tetap di bidang layar. `storyboard.json` menyimpan batas shot, keyframe tokoh/properti, narasi, caption, dan efek suara.
- MotLab merender empat bagian yang bisa di-cache terpisah. Cache TTS menyimpan hash audio dan subtitle, sehingga perbaikan visual tidak perlu melafalkan ulang adegan. FFmpeg memeriksa black frame, freeze, dan level puncak audio hasil encoding. Review visual/naratif independen tetap menjadi gerbang publikasi.
- Default menggunakan aset lokal. `FACEBOOK_CINEMATIC_IMAGE_PROVIDER=cloudflare_flux` dengan `CLOUDFLARE_ACCOUNT_ID` dan `CLOUDFLARE_API_TOKEN` memakai Workers AI FLUX sebagai pelat latar yang digunakan bersama antar-shot. Tokoh tetap berupa rig 2D agar identitasnya konsisten. Jalur FLUX bersifat opsional; sesi ini tidak memiliki kredensial untuk memanggil provider sungguhan.

## Cakupan

Ini upgrade produksi 2D/2.5D Facebook. Untuk aksi kompleks di luar rig yang tersedia (misalnya jatuh dari sepeda), jalur Facebook masih menahan topik tersebut. Segmentasi, depth estimation, lip-sync, dan routing ke rig Blender belum ditambahkan ke jalur ini.

## Perbandingan visual

[Empat frame pembanding](comparison.jpg), dari storyboard dan narasi yang sama: pembuka, tokoh berjalan, perpindahan buku, lalu reaksi tokoh yang disebut narator. Baris atas memakai compositor lama, baris bawah memakai timeline baru. Ini bukti framing dan blocking, belum penilaian kualitas artistik atau izin tayang.

[Cuplikan aksi sebelum](before-action.mp4) · [Cuplikan aksi sesudah](after-action.mp4). Keduanya 78 frame / 2,6 detik, 1080 × 1920 / 30 fps. Gambar dirender lewat MotLab dan dibandingkan dengan bagian narasi Microsoft TTS yang sama. Pemeriksaan decode tidak menemukan black frame atau freeze di kedua cuplikan; puncak audio −2,1 dBFS.

[Video penuh sebelum](before.mp4) · [Video penuh sesudah](after.mp4) · [Timeline terukur](storyboard.json). Keduanya 33,17 detik, 1080 × 1920 / 30 fps. Render akhir menghasilkan 995 frame H.264 dan audio AAC, tanpa black frame atau freeze terdeteksi, dengan puncak audio −2,0 dBFS. Close-up penutup mengikuti Siti saat narator menyebutnya.

## Deployment

Tes Facebook, Cinematic, image-build, dan Compose: **429 lulus**. Dockerfile yang ada memeriksa sintaks renderer dan memasukkan sumber baru dalam manifest. Healthcheck memerlukan versi motion direction yang baru.

Perintah standar sudah dicoba; `sudo` meminta password operator. Backend, frontend, dan scheduler lama merespons, tetapi perubahan ini belum berjalan di deployment.

```sh
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```
