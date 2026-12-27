# ClipForge Cinematic Engine

ClipForge memisahkan produksi sinematik lokal dari pengambilan video referensi, scheduler, dan publikasi. Dokumen ini mencatat jalur penggunaan, bukti pengujian, dan batas kemampuan masing-masing jalur.

Lihat [audit V5 dan regresi Kopi Keempat](docs/CLIPFORGE-V5.md) untuk perubahan rig, acting, kamera, serta perbandingan dengan baseline V4.

## Motion Comic · sampai 5 menit

1. Di **Studio Inspirasi → Sumber**, pilih **Naskah lokal · Motion Comic**. Klik **Muat demo · Dua Belas Bungkus Sebelum Hujan**, atau tulis naskah sendiri.
2. Pisahkan 2–36 panel dengan satu baris kosong. Baris pertama setiap panel berisi `adegan | teks kotak kuning`; narasi Indonesia ditulis di bawahnya. Pilihan adegan untuk set warung tercantum di Studio. Untuk tema atau karakter lain, pakai `gambar` dan unggah ilustrasinya setelah membuat proyek. Ilustrasi sendiri juga dapat menggantikan preset mana pun per panel.
3. Klik **Buat project**. Untuk ilustrasi sendiri, pilih nomor panel dan simpan JPEG, PNG, atau WebP statis (maks. 12 MiB/26 megapiksel, dipotong ke 16:9 dari tengah). Klik **Jalankan**, lalu putar atau unduh MP4 setelah QC.

Ekspor 1920×1080, 24 FPS, H.264/AAC. Waktu setiap panel mengikuti narasinya; kolom durasi adalah **batas**, sehingga naskah pendek menghasilkan video lebih pendek. Naskah yang terlalu panjang perlu diringkas. Kamera bergerak pada ilustrasi statis, teks tetap di layar, dan pergantian panel memakai dissolve atau sapuan setengah detik. Narasi disintesis dengan Pocket TTS Indonesia di CPU. Render menggunakan FFmpeg/librsvg dan aset setempat setelah build; tidak membutuhkan server gambar, LLM, atau API render. Tahap narasi dan panel yang berhasil dapat dipakai ulang; perubahan ilustrasi merender ulang panel terkait dan transisi masuknya. Render memakai dua worker bila CPU dan memori mencukupi. Berkas sementara dibersihkan saat tahap selesai, gagal, atau dibatalkan; checkpoint dan MP4 yang sudah lolos disimpan. Ekspor manual tidak menambah antrean publikasi.

### Demo dan bukti

**[Dua Belas Bungkus Sebelum Hujan](backend/outputs/motion-comic-warteg/film.mp4)** — 4:58,833, 24 panel dan 23 transisi. Ilustrasi vektor dan naskah asli. Storyboard publik [referensi Nota Rahasia](https://youtu.be/OFp_XvTSG5s) menunjukkan framing lebar, close-up makanan/benda, dan kotak teks kuning. Video dan audio referensi tidak dapat diakses untuk mengukur tempo atau transisi aslinya.

| Pemeriksaan | Hasil |
| --- | --- |
| [Decode & QC](backend/outputs/motion-comic-warteg/qc.json) | 7.172 frame, tanpa interval hitam/beku terdeteksi, AAC 48 kHz stereo, selisih durasi audio/video 0,33 ms |
| [Panel dan transisi](backend/outputs/motion-comic-warteg/contact-sheet.jpg) | Gerak kamera terdeteksi di seluruh panel; seluruh transisi mencapai panel berikutnya tanpa lompatan gambar yang terukur besar pada sambungan |
| [Sinkron PCM](backend/outputs/motion-comic-warteg/audio-alignment.json) | Jendela narasi dari seluruh 24 panel cocok dengan master; offset terukur 0 ms dan korelasi minimum 0,9995 |
| [Studio & browser](backend/outputs/motion-comic-warteg/playback.json) | Demo dan ekspor Studio diputar serta bisa di-seek di Chromium melalui HTTP 206. Render Studio dengan ilustrasi unggahan lulus; retry memakai ulang kedua panel dan menghasilkan MP4 identik |
| [Frontend dengan proxy lokal](backend/outputs/motion-comic-warteg/studio-browser.json) | Membuat proyek dan unggah ilustrasi lewat Studio, render, putar, seek, unduh, dan ulang render lulus. Antrean publikasi tetap kosong |
| [Waktu host](backend/outputs/motion-comic-warteg/optimized-render.json) | Narasi 2:20; render/rakit/QC dari nol selesai dalam 189,95 detik dengan dua worker (panel 110,53 detik; rakit dan QC 79,43 detik). Cek dan pakai ulang seluruh 24 panel: 0,06 detik, di luar rakit dan QC; hasil rebuild identik per byte dan berkas sementara dibersihkan otomatis |

### Audit library Motion Comic

Tidak ada library baru dan tidak ada yang dicopot pada perubahan ini. Paket yang tidak diperlukan oleh Motion Comic masih dipakai pada jalur berikut:

| Paket | Pemakai yang diverifikasi | Sumber versi/pemulihan |
| --- | --- | --- |
| HyperFrames 0.10.68, GSAP 3.15.0, Chromium | Cinematic Engine dengan rig | `backend/cinematic/hyperframes/package-lock.json` dan instalasi Playwright di `backend/Dockerfile` |
| Motlab 0.3.0; Remotion 4.0.538 dan Hypit 0.3.1 | Film Facebook, Long Animate, validasi dan render `/hypit` | `backend/motlab/package-lock.json` dan `backend/remotion/package-lock.json` |
| Torch 2.8.0, Diffusers 0.35.2 dan dependency worker | ControlNet SDXL, Wan VACE; Torch juga dipakai Pocket TTS | `backend/requirements-free-animation.txt` dan instalasi worker di `backend/Dockerfile` |
| `imageio-ffmpeg` 0.6.0, OpenCV | Clipper, Long, uploader, QC, dan ekspor worker neural | `backend/requirements.txt` dan `backend/requirements-free-animation.txt` |
| Three.js 0.181.2 | Tampilan Kantor AI | `frontend/package-lock.json` |

Pemeriksaan codec/filter dan narasi lokal, 128 tes frontend, serta build dan health check frontend standalone lulus di host. Suite backend dijalankan dalam dua bagian setelah batas waktu tercapai pada 89%: total 4.676 lulus dan 1 dilewati. Sebanyak 336 tes backend terkait juga lulus setelah perubahan terakhir. Setelah penyempurnaan ilustrasi terakhir, 139 tes backend terkait lulus dan 1 dilewati; render ulang demo dari nol dan uji pemutaran Chromium juga diulang. Compose config lulus. Deployment standar berhasil: backend, frontend, dan telegram-bot berstatus `healthy` dengan 0 restart; `/api/health` mengembalikan `ok`, frontend HTTP 200, dan `/api/inspiration` aktif dengan Motion Comic hingga 300 detik. Verifikasi build HyperFrames memakai tmpfs `/dev/shm`; 29 tes terarah pembersihan/deployment lulus setelah folder berpenanda QC dilindungi dari cleanup startup.

## Runtime

| Komponen | Runtime |
| --- | --- |
| Perencanaan cerita | Ollama lokal, dengan JSON terstruktur; demo memakai storyboard yang ditulis khusus |
| Karakter dan gerak | Rig 2D, pose per frame, dan ilustrasi kartun vektor yang mengikuti sendi secara langsung |
| Dialog Bahasa Indonesia | Pocket TTS Indonesian 6L pada CPU, dengan dua suara lokal |
| Compositing lokal | HyperFrames 0.10.68 dan GSAP 3.15.0, dengan komposisi HTML/Canvas dan timeline yang dikendalikan renderer |
| Output dan pemeriksaan | FFmpeg, FFprobe, OpenCV, dan laporan gerak |
| Penyimpanan | Filesystem lokal; artefak proyek dan hasil render disimpan di area data/output ClipForge |

ClipForge juga memiliki engine Motlab untuk alur cerita, audio, dan video 2D yang sudah ada, serta jalur Blender dalam `backend/cinematic/`. Panduan ini bukan instruksi untuk mengganti engine pada alur tersebut.

## Penggunaan

1. Buka **Studio Inspirasi**. Pada **Sumber**, pilih **Ide lokal · Cinematic Engine**.
2. Klik **Muat demo · Pertemuan di Jalan Desa** untuk storyboard asli 15 detik. Untuk proyek baru, tulis ide, pilih genre, durasi 15–60 detik, pencahayaan, rasio, dan FPS (24 atau 30).
3. Pilih profil ekspor: **Draft · 360p** (640×360), **Preview · 720p** (1280×720), atau **Full HD · 1080p** (1920×1080). Format 9:16 menukar lebar dan tinggi. Mulai dari draft, tinjau hasil, lalu buat proyek dengan profil ekspor yang diinginkan.
4. Untuk ide baru, **Ollama lokal** membuat arahan terstruktur; **Preset tanpa model** memakai gerak dan set yang sudah disiapkan; **Manual · JSON** memungkinkan pengeditan arah sebelum render. Dalam mode manual, pilih **Buka arah manual**, edit dan **Simpan arah** sebelum menjalankan.
5. Klik **Buat project** dan **Jalankan**. Setelah QC lulus, putar hasil di halaman proyek atau pilih **Unduh MP4**. **Checkpoint** pada tahap QC menampilkan laporan teknis. **Batalkan** meminta worker berhenti; jika pekerjaan gagal atau terputus, **Lanjutkan** meneruskan dari checkpoint. **Ulang** mengulang tahap yang dipilih beserta tahap setelahnya.

Jalur lokal menyimpan proyek di `backend/data/inspiration/projects/<id>/`. Artefak render berada di subdirektori `cinematic/`, termasuk `shot-*/picture.mp4`, receipt QC per shot, dan `film.mp4` setelah QC akhir. `stages/qc.json` menyimpan checkpoint akhir. Jalur **Link sumber** dan **Ide lokal · Studio Inspirasi** tersedia untuk alur lama.

## Build dan kesiapan

Aktifkan Studio melalui `INSPIRATION_ENABLED=true` pada `.env` bila belum aktif. Untuk Director, `CLIPFORGE_CINEMATIC_OLLAMA` default ke `http://127.0.0.1:11434`; `CLIPFORGE_CINEMATIC_MODEL` opsional untuk memilih model yang sudah terpasang. Pengaturan ini terpisah dari konfigurasi penyedia AI untuk alur link referensi. Jalankan dari direktori ClipForge menggunakan prosedur deployment repositori, satu build pada satu waktu:

```bash
sudo docker builder prune -f
sudo docker buildx prune --all -f
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
sudo docker image prune -f
sudo docker buildx du
```

Jika Compose melaporkan `container fendy-clipper-backend has no healthcheck configured` sesaat setelah recreate, gunakan kembali perintah `up` tanpa `--build`, sesuai [AGENTS.md](AGENTS.md). Verifikasi backend di `http://127.0.0.1:8010/api/health`, frontend pada port operator (default `3000`), dan status ketiga layanan sebelum memakai hasil deployment. Pertahankan `backend/data`, `backend/outputs`, dan `backend/uploads` saat rebuild.

HyperFrames memerlukan Node.js 22.19 atau lebih baru; image backend menggunakan Node 24 untuk mendukung runtime ClipForge yang sudah ada. Chromium, FFmpeg, FFprobe dan OpenCV harus tersedia untuk render dan QC. Node 22 pada host cukup untuk HyperFrames, tetapi tidak memenuhi pemeriksaan Motlab (`>=24`).

## Produksi offline dan aset

- Siapkan dependency, browser, dan model sebelum memutus koneksi. Render lokal menggunakan aset di proyek dan tidak mengandalkan font atau gambar CDN.
- Storyboard demo dapat dibuat tanpa memanggil Ollama. Gunakan Ollama untuk ide baru; server harus tersedia pada alamat loopback. Model hanya dapat digunakan jika sudah terpasang secara lokal.
- ComfyUI memerlukan server, workflow, checkpoint, dan lisensi aset yang sesuai. Keberadaan GPU atau port yang terbuka belum membuktikan kemampuan membuat rig dari gambar.
- Pilihan audio adalah **Tanpa audio** dan **Dialog neural Indonesia · lokal**. Pilihan proyek lama `local_voice` tetap berlaku; saat dirender ulang, Studio menggunakan audio neural. Bentuk mulut memakai energi audio dan perkiraan posisi kata/fonem. Awal lambaian dan anggukan mengikuti onset pada PCM yang masuk ke video.
- Build standar mengunduh checkpoint Pocket TTS Indonesian 6L (~438 MB), tokenizer, konfigurasi, dan dua prompt dari revisi yang dikunci serta memverifikasi SHA-256 setiap aset. Backend melakukan sintesis uji dari berkas lokal saat build dan startup. Proyek tidak memerlukan Hugging Face, kredensial, Ollama, atau GPU untuk sintesis dialog.

HyperFrames menggunakan lisensi Apache-2.0. [Lisensi standar GSAP](https://gsap.com/community/standard-license/) mengizinkan penggunaan komersial dengan pembatasan untuk produk visual tanpa kode yang bersaing dengan kemampuan Webflow. Lisensi model diperiksa terpisah: Ollama melaporkan Apache-2.0 untuk `qwen3-vl:4b-instruct-q4_K_M` yang terpasang pada mesin pengujian. Itu bukan bukti bahwa model tersebut dipakai pada demo. Untuk engine Motlab, lihat [pemberitahuan pihak ketiga](backend/motlab/THIRD_PARTY_NOTICES.md).

Dialog memakai [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) (MIT) dan [Pocket TTS Indonesian 6L oleh anak10thn](https://huggingface.co/anak10thn/pocket-tts-indonesian/tree/382fe85ca848546efb04bf1b7fdba78c6396e2ce) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Kedua prompt suara berasal dari Common Voice 22.0 (CC0) sebagaimana dicatat di [NOTICE](NOTICE). Bobot tidak diubah; konfigurasi diarahkan ke berkas di image.

## Pemeriksaan lingkungan pengujian

| Pemeriksaan | Hasil |
| --- | --- |
| Perangkat | RTX 3050 Laptop, VRAM 4 GiB, driver NVIDIA 580.196.07; 20 CPU logis, RAM sekitar 15,3 GiB |
| Encode perangkat keras | FFmpeg berhasil melakukan encode satu frame H.264 dengan `h264_nvenc` |
| Software host | Node 22.22.3, Python 3.12.3, FFmpeg/FFprobe 6.1.1, OpenCV 4.10.0, Chrome 159 |
| Layanan lokal | Ollama merespons pada `127.0.0.1:11434` (`qwen3.5:4b`, Apache-2.0, completion + vision); ComfyUI lokal di `127.0.0.1:8188` (DreamShaper 8 + IP-Adapter Plus + ControlNet OpenPose/Depth SD1.5) via `scripts/install-comfyui.sh`, `scripts/start-comfyui.sh`, dan unit user `deploy/fendy-clipper-comfyui.service`; HyperFrames + GSAP + Three.js (`backend/cinematic/vendor/three.min.js`, lapisan partikel 3D dan gerak kamera per adegan; matikan dengan `CLIPFORGE_VISUAL_THREE=0`) |
| Pengujian backend | Suite penuh pada revisi sebelumnya: 4.672 lulus, 1 dilewati. Uji terarah untuk revisi dialog dan gerak: 185 lulus, 1 dilewati. Tes eSpeak CLI yang dilewati membutuhkan binary dari image Docker. Tes rig mencakup landscape 24 FPS dan portrait 30 FPS, termasuk kontak kaki, lintasan kaki ayun, panjang tulang, tatapan, lambaian, respons, dan jeda mulut mengikuti audio. |
| Director Ollama | `qwen3-vl:4b-instruct-q4_K_M` mengembalikan JSON valid dalam 38,32 detik pada satu pengujian; lokasi yang dipilih masih perlu ditinjau secara editorial. Trace klien hanya menunjukkan koneksi ke loopback. |
| HyperFrames | `doctor --json` melaporkan `renderReady: true` pada host. |
| TTS pada host | Pocket TTS 3.1.0 dengan Torch 2.11.0 menyintesis dua suara pada CPU dalam 9,46 detik untuk uji kesiapan; RSS puncak proses sekitar 1,48 GiB. `strace` mencatat dua bind ke `::1` dan tidak mencatat koneksi atau pengiriman data keluar dari worker. |
| Frontend | Pemeriksaan TypeScript dan 128 tes lulus. Build Next.js dan uji Chromium pada revisi sebelumnya juga lulus; uji browser mencakup preset demo, editor manual, pemutaran, unduhan, dan checkpoint. |
| Deployment | Deployment standar Docker Compose berhasil pada 25 Desember 2026: `backend`, `frontend`, dan `telegram-bot` berstatus `healthy` dengan 0 restart; `/api/health` mengembalikan `ok`, frontend HTTP 200, dan Motion Comic aktif hingga 300 detik. Verifikasi build image backend mencakup Torch 2.8.0, Chromium/HyperFrames, dan Pocket TTS Indonesia. |

Jika VRAM penuh atau NVENC tidak dapat membuka encoder, gunakan resolusi preview yang lebih kecil dan periksa apakah encoder software tersedia. Keberhasilan NVENC hanya membuktikan kemampuan encode H.264; pemuatan model, pengambilan frame Chromium, dan compositing punya kebutuhan memori tersendiri. Gunakan preview untuk menilai pose, arah tatapan, kontak kaki, kontinuitas, dan framing. Pemeriksaan teknis otomatis tidak menggantikan penilaian visual.

### Troubleshooting

| Gejala | Pemeriksaan |
| --- | --- |
| Pilihan Cinematic tidak muncul | Periksa `INSPIRATION_ENABLED` dan respons `/api/inspiration`. Jika frontend merespons tetapi API tidak, periksa kesehatan backend terlebih dahulu. |
| Director gagal atau hasil tidak sesuai ide | Periksa Ollama loopback dan model lokal yang dipilih. Respons JSON invalid menyebabkan tahap Director gagal setelah percobaan terbatas. Untuk mengontrol pilihan tempat dan kamera, gunakan mode manual. |
| Worker sibuk atau render terputus | Tunggu pekerjaan aktif selesai atau batalkan melalui proyek yang aktif. Gunakan **Lanjutkan** setelah slot tersedia; **Ulang** jika Anda sengaja ingin mengulang tahap. |
| QC menolak master | Buka error pada tahap yang gagal. Jika dialog melebihi durasi shot, persingkat dialog atau tambah durasi proyek, kemudian periksa preview sebelum ekspor Full HD. |

### Demo: Pertemuan di Jalan Desa — dialog dan gerak

- [MP4 Full HD](backend/outputs/cinematic-village-performance/full-hd.mp4) · [lembar pemeriksaan frame](backend/outputs/cinematic-village-performance/frame-review.jpg) · [track dialog WAV](backend/outputs/cinematic-village-performance/dialogue.wav)
- [QC per shot dan master](backend/outputs/cinematic-village-performance/qc.json) · [FFmpeg dan transkripsi lokal](backend/outputs/cinematic-village-performance/verification.json) · [pemutaran Chromium](backend/outputs/cinematic-village-performance/browser-playback.json) · [timeline rig](backend/outputs/cinematic-village-performance/timeline.json) · [penggunaan resource](backend/outputs/cinematic-village-performance/render-resources.txt)

Raka dan Nara memakai desain vektor yang sudah disetujui. Langkah memakai kontak kaki tetap di koordinat panggung, ayunan lengan berlawanan, dan pelambatan sebelum lutut kembali tegak. Saat berhenti, badan dan kepala tetap sedikit menghadap pasangan. Raka menoleh dan mulai mengangkat tangan sebelum kata pertama; Nara mengikuti sapaan dengan pandangan, anggukan, dan gerak kecil setelah balasan. Mulut menutup saat jeda yang terdeteksi pada track.

Preset memakai dua suara neural Indonesia. Tanda baca dan kapitalisasi masukan sintesis sapaan dipilih untuk pengucapan; naskah tetap “Nara! Selamat sore.” dan “Sore, Raka. Hati-hati di jalan.” Kedua kalimat cocok dalam transkripsi Faster Whisper lokal dari track AAC pada MP4, setelah normalisasi tanda baca dan huruf kapital. Klik singkat dari decoder sebelum kata pertama diabaikan dalam penentuan awal dialog. Suara pada master mulai sekitar 7,87 detik untuk Raka dan 11,45 detik untuk Nara; keduanya cocok dengan awal giliran bicara rig dalam satu frame keluaran. Lip-sync mengikuti energi PCM dan perkiraan posisi fonem; waktu per kata dari ASR juga berupa perkiraan.

Master berdurasi **15,000 detik** untuk video dan audio: H.264/yuv420p 1920×1080, 360 frame pada 24 FPS, AAC stereo 48 kHz, nol frame hitam, dan decode penuh lulus. Ditinjau dari sampel frame: urutan melangkah, berhenti, menoleh, lambaian, serta balasan terlihat pada empat shot. Render API Studio terisolasi selesai dalam 70,26 detik dengan `libx264` dan TTS CPU; pemakaian CPU rata-rata 242% dan RSS puncak proses sekitar 1,48 GiB untuk sesi render dan retry. Retry memakai kembali empat shot dalam 3,87 detik dan menghasilkan MP4 yang identik. Chromium memutar dan berpindah waktu via HTTP `206`; unduhan HTTP `200` identik dengan master dan antrean publikasi tetap kosong. Folder demo sebelumnya dipulihkan dengan renderer saat ini; lihat catatan pemulihan di bawah.

### Demo sebelumnya — revisi kartun

- [MP4 Full HD](backend/outputs/cinematic-village-cartoon/full-hd.mp4) dan [lembar pemeriksaan frame](backend/outputs/cinematic-village-cartoon/frame-review.jpg). Folder ini dipulihkan dengan renderer saat ini setelah pembersihan startup; hasilnya identik byte-per-byte dengan Full HD demo utama (SHA-256 `4c157df66712a4a070c2e1df7097948bd82e282508617f704194c488eebaf9b0`).
- [QC revisi](backend/outputs/cinematic-village-cartoon/qc.json) dan [verifikasi](backend/outputs/cinematic-village-cartoon/verification.json): 15 detik, 1920×1080, 360 frame pada 24 FPS, dialog Pocket TTS Indonesia lokal AAC stereo 48 kHz, decode penuh dan pemutaran Chromium lulus; render sekitar 235,90 detik di container uji.

### Demo sebelum revisi visual

- [MP4 draft 360p](backend/outputs/cinematic-village/draft.mp4) — 640×360, tanpa audio; [QC dan data shot](backend/outputs/cinematic-village/draft-evidence.json) lulus, sekitar 51,83 detik di container uji.
- [MP4 preview 720p](backend/outputs/cinematic-village/preview.mp4) — 1280×720, tanpa audio; [QC dan data shot](backend/outputs/cinematic-village/preview-evidence.json) lulus, sekitar 57,74 detik.
- [MP4 Full HD dengan dialog lokal](backend/outputs/cinematic-village/full-hd.mp4) — 1920×1080 dengan AAC stereo 48 kHz; [QC dan data shot](backend/outputs/cinematic-village/full-hd-evidence.json) mencatat durasi video dan audio sama-sama 15,000 detik dan lulus dalam sekitar 131,74 detik.
- [Lembar pemeriksaan frame Full HD](backend/outputs/cinematic-village/full-hd-sheet.jpg) — sampel dari establishing, tracking, medium, dan reaction shot.

Ketiga MP4 berdurasi 15 detik dengan H.264/yuv420p, 360 frame pada 24 FPS, dan nol frame hitam. FFprobe, decode penuh, serta pemutaran Chromium lulus. Retry Full HD memakai kembali keempat shot dalam 6,65 detik dan menghasilkan MP4 identik dengan SHA-256 `4c157df66712a4a070c2e1df7097948bd82e282508617f704194c488eebaf9b0`. Render di container uji memakai encoder software `libx264`. File pada `backend/outputs/` adalah artefak lokal, tidak dilacak Git.

Catatan pemulihan: pada 25 Desember 2026, pembersihan orphan saat startup sempat menghapus artefak demo lama di `backend/outputs/cinematic-village*` karena tidak memiliki record job. Folder dan bukti di atas dipulihkan memakai renderer saat ini; keluaran historis yang berbeda byte-per-byte tidak dapat dikembalikan. Pembersihan startup kini melindungi folder mandiri yang memiliki penanda review/QC seperti `qc.json` dan `verification.json`.

Ringkasan [verifikasi tiga profil](backend/outputs/cinematic-village/verification.json) mencatat hash, decode, pemutaran Chromium, dan retry render terpulihkan. [Uji replay checkpoint](backend/outputs/cinematic-village/current-resume-evidence.json) mencatat retry Full HD yang identik.

## Peta implementasi

| Lokasi | Peran |
| --- | --- |
| `backend/cinematic/local_director.py` | Kontrak pengaturan, arahan dan dialog; transport Ollama loopback, pemilihan model lokal dan percobaan ulang validasi JSON |
| `backend/cinematic/local_film.py`, `backend/cinematic/local_voice.py`, `backend/cinematic/local_capture.py`, `backend/cinematic/hyperframes/` | Rencana shot, dialog lokal, sampling pose 60 Hz, komposisi HyperFrames deterministik, cache per shot, perakitan dan QC |
| `backend/cinematic/local_studio.py`, `backend/inspiration_studio.py`, `backend/inspiration_api.py` | Checkpoint proyek, kunci job, progress, cancel dan resume, pratinjau serta unduhan |
| `backend/film_motion.py`, `backend/scripted_story_2d.py`, `backend/motlab/film-*.mjs` | Rig, blocking, kamera, dan gerak lingkungan. `film-cartoon.mjs` menggambar karakter vektor pada jalur Cinematic. |
| `frontend/app/_components/InspirationWorkspace.tsx` dan CSS terkait | Mode Cinematic di Studio Inspirasi |
| `backend/Dockerfile`, `docker-compose.yml`, `backend/deployment_runtime.py` | Dependency terkunci, pemasangan dan pemeriksaan kesiapan saat build/startup |
| `backend/tests/test_local_cinematic_motion.py`, `backend/tests/test_local_cinematic_studio.py` | Pemeriksaan data gerak demo, kontrak Director, isolasi publikasi, cancel dan resume |

## Cakupan tahap ini

Storyboard mengarahkan dua karakter dan empat beat: pengenalan ruang, mendekat dan berhenti, menyapa, lalu merespons. Kamera dan ekspresi dapat berubah sesuai arahan. Gerak baru yang berada di luar empat beat tersebut memerlukan penambahan motion dan pengujian rig. Generasi karakter melalui ComfyUI, segmentasi otomatis gambar bebas, karakter 3D Three.js, penyunting timeline visual penuh, dan interpolasi RIFE belum menjadi bagian dari jalur ini. Ekspor yang diuji memakai encoder software. NVENC per proyek, profil 480p, 60 FPS, dan penghapusan cache otomatis proyek belum divalidasi untuk engine ini.
