# ClipForge V6 — storyboard, Image View, dan animatik lokal

V6 masuk ke **Studio Inspirasi → Animasi V6 · Storyboard dan animatik**. Studio menghasilkan storyboard yang dapat disunting, jadwal frame, World State, Image View per shot, dan MP4 animatik. Animatik blocking menunjukkan posisi, kepemilikan objek, tatapan, dan dialog tertulis. Dengan kit karakter, pratinjau sinematik merender gambar bersih berisi karakter berlapis, kamera, latar, dan efek yang diarahkan untuk adegan.

## Penggunaan

1. Masukkan naskah, pilih rasio, FPS, dan batas durasi. Isi **Target durasi pasti** jika animatik harus mencapai menit/detik yang ditentukan. Cue dan cut biasanya disesuaikan proporsional; draf otomatis satu adegan yang lebih pendek diperpanjang tanpa menggeser cue. Klik **Cek model dan perangkat lokal** untuk melihat RAM bebas, VRAM aktual, serta model yang lolos pemeriksaan lisensi dan kemampuan.
2. Pilih **Otomatis · Ollama lokal** untuk memproses naskah. **Arahan visual** dapat menyebut motif, sudut kamera, cahaya, dan ritme tanpa mengubah kejadian atau dialog. Untuk bekerja tanpa Ollama, pilih **Manual · JSON storyboard** dan tempel isi `story` dari salah satu contoh. Storyboard yang diberikan pada mode otomatis juga dapat dipakai sebagai fallback; checkpoint `story` mencatat sumber hasilnya.
   Untuk naskah pendek tanpa timestamp cue, pemeran otomatis menggunakan rencana beat ringkas bila adegannya dapat direpresentasikan. Engine menghitung waktu, posisi panggung, arah hadap dan cut reaksi dari beat tersebut. Naskah dengan timestamp rinci atau interaksi lebih kompleks menggunakan perencana storyboard lengkap.
3. Klik **Susun storyboard**. Project otomatis berhenti setelah blocking agar Anda bisa memeriksa **Image View** sebelum membuat MP4. Pilih shot dan gambar awal, tengah, atau akhir. **Detail naskah** menampilkan tujuan, lokasi, pemain, aksi dan dialog bertiming, serta catatan staging, motif, cahaya, suara, dan kontinuitas jika ada.
4. **Pilihkan kit karakter lokal** aktif secara bawaan di form V6. Untuk manusia dewasa dan rubah, Studio memakai template berlapis dan memberi karakter palet stabil. Untuk mengganti desain atau memakai anatomi lain, buka **Kelola kit karakter**, pilih pemeran, lalu unggah kit. Kit unggahan mendapat prioritas. Image View bisa memakai latar ilustrasi dari kategori lokasi yang tersedia atau gambar Anda sendiri (JPEG, PNG, WebP; maksimal 12 MB) dan foreground transparan. Kamera memberi pergeseran berbeda pada latar, karakter, dan foreground.
5. **Buka storyboard V6** untuk mengubah pengarahan. `shot.camera` menerima posisi `center`, `end_center` (0–1), `zoom`, `end_zoom` (1–4×), dan `follow_subject`. `scene.direction` menyimpan catatan adegan; `scene.motes` memberi lapisan titik cahaya bergerak dengan area, warna, jumlah, arah, dan waktu kemunculan yang dapat diatur. Catatan suara masih merupakan arahan tertulis.
6. Klik **Render animatik**. Image View memakai komposisi, pose, dan clock yang sama dengan input encoder. Pilih satu shot atau seluruh video. Buka checkpoint **World State** atau **QC** untuk memeriksa cut, kepemilikan objek, dan cue yang perlu diarahkan manual. Pilih **Lanjutkan** setelah kegagalan, pembatalan, atau restart; shot yang masih valid dipakai kembali.

## Contoh orisinal

| Naskah + storyboard | Fokus pemeriksaan |
| --- | --- |
| [Kursi Kosong](../productions/v6-demos/kursi-kosong.json) | Percakapan duduk dan cut ke reaksi pendengar. |
| [Lentera Ujung Jembatan](../productions/v6-demos/lentera-ujung-jembatan.json) | Ambil, bawa, serahkan, pindah lokasi, dan letakkan objek. Format vertikal. |
| [Pasang Pertama](../productions/v6-demos/pasang-pertama.json) | Cerita hewan tanpa dialog, perubahan keadaan dari tidur ke bangun, dan blocking jalan. |
| [Jejak di Beranda](../productions/v6-demos/jejak-di-beranda.json) | Fantasi pendek: wide → medium → reaksi, dua anatomi rig, latar berlapis, dan cahaya yang muncul saat karakter menunjuk. |

Untuk **Jejak di Beranda**, gunakan [kit Jati](../backend/cinematic/assets/v6-cast/jati.json), [kit Suri](../backend/cinematic/assets/v6-cast/suri.json), [latar beranda](../productions/v6-demos/art/beranda-background.png), dan [foreground](../productions/v6-demos/art/beranda-foreground.png). Naskah, kit, dan gambar demo adalah aset asli yang disertakan di repositori.

[Bisik Cahaya](../productions/v6-demos/bisik-cahaya.json) memakai kit dan gambar yang sama untuk menguji kedipan, tatapan, reaksi pendengar, dan bentuk mulut dari cue dialog. Dalam file kit, `layer.performance` mengaitkan kanal seperti `blink`, `gaze_x`, `brow`, atau `mouth_open` dengan pivot, pergeseran, dan perubahan skala layer. `visible_when` dapat menahan layer, misalnya rongga mulut, sampai kanalnya melewati ambang. Bentuk mulut adalah perkiraan dari teks Indonesia pada clock storyboard; animatik ini tetap tanpa suara.

Untuk memakai suara, buka **Rekaman dialog dan gerak bibir** di Image View. Pilih baris dan unggah WAV PCM 16-bit mono/stereo, 8–96 kHz, maksimal 12 MB dan sepanjang cue atau lebih pendek. Jeda dipertahankan. Saat kit punya kanal mulut, rekaman menggerakkan bentuk mulut dari energi PCM dan perkiraan fonetik teks; Image View memakai input yang sama dengan MP4. Pilih **Seluruh animatik** untuk menonton hasil dengan audio. Baris lain tanpa rekaman dicatat di QC. Mengganti kata-kata atau panjang cue meminta take yang cocok.

`grounding.feet` mengikat rantai kaki dan urutan tumpuan sekali di kit. Panjang langkah, angkatan kaki, dan penyesuaian tubuh dihitung dari ukuran rantai; `gaits` tetap bisa dipakai untuk override terarah. QC memeriksa posisi hasil IK dan menandai tumpuan gagal, gait yang belum terikat, atau latar otomatis yang belum cocok. Template masih berbagi desain dasar; fitur ini tidak membuat anatomi atau artwork baru dari nol.

File contoh dapat dikirim ke API tanpa mengubahnya:

```bash
jq '{animation_v6: .}' productions/v6-demos/lentera-ujung-jembatan.json |
  curl -sS 'http://localhost:8010/api/inspiration/projects?run_now=true' \
    -H 'Content-Type: application/json' --data-binary @-
```

Gunakan `?plan_only=true` saat membuat proyek untuk menahan proses setelah World State. Pada prefiks `/api/inspiration/projects/{id}/animation-v6`: `GET /image-view` memberi detail adegan dan daftar shot, `GET /image-view/{nomor}/{first|middle|last}` memberi PNG, dan `GET /animatic` memberi MP4 setelah QC. `GET`/`PUT /storyboard` membaca atau mengganti storyboard, dan `PUT /scene-art/{adegan}/{background|foreground}` menerima multipart `image`. Proyek V6 tidak masuk antrean publikasi.

## Audit dan pengujian

- [Status implementasi per fase](../IMPLEMENTATION_STATUS.md)
- Dari `backend`: `PYTHONPATH=. python -m pytest -q tests/test_animation_v6.py tests/test_animation_v6_rig.py tests/test_local_cinematic_studio.py tests/test_inspiration_studio.py tests/test_inspiration_video_2d.py tests/test_cinematic_media_qc.py`
- Dari `frontend`: `npm run typecheck`
- Instalasi dan verifikasi renderer terintegrasi dengan build dan startup biasa, mengikuti [AGENTS.md](../AGENTS.md). Mode manual hanya membutuhkan runtime lokal bawaan; planning otomatis menghubungi Ollama loopback, tanpa unduhan di tengah pekerjaan.
