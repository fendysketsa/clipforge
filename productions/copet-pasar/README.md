# Salah Langkah di Pasar — Produksi Film 2D ClipForge

Film pendek animasi 2D 10 menit dari naskah **Salah Langkah di Pasar** (13 scene,
600 detik, 108 shot). Seluruh gambar, gerak, suara, musik, dan efek dibuat **100% lokal
secara prosedural** di dalam repositori ini: tanpa foto, stok, klip sumber, dan **tanpa
layanan online** (TTS, musik, dan render semuanya berjalan di mesin sendiri).

## Hasil

| Berkas | Keterangan |
| --- | --- |
| `salah-langkah-di-pasar-2d.mp4` | Film jadi: 1920×1080, 16:9, 24 fps, H.264 CRF 15 + AAC stereo 44,1 kHz, 10:00 |
| `naskah.md` | Naskah lengkap, karakter, dan tabel durasi |
| `stills/` | Cuplikan frame untuk pemeriksaan visual |
| `audio/` | Hasil TTS lokal per baris (`lines/*.espeak.wav`), envelope RMS + viseme (`envelopes.npz`, `visemes.npz`), `timeline.json`, `mix.wav` |
| `tools/espeak-ng` | Biner espeak-ng lokal untuk mengambil fonem viseme |
| `tools/tts_piper.py` | Pekerja TTS Piper lokal (model ONNX di `tools/voices/`, diabaikan dari git) |
| `tools/asr_verify.py` | Verifikasi ASR lokal (faster-whisper) atas 129 baris audio final -> `audio/asr-report.json` |

## Gaya visual

Gaya yang dituju adalah **2D cel yang bersih dan jernih** (garis tegas, warna flat,
pencahayaan hangat, komposisi terbaca), bukan fotorealistis. Render memakai
pycairo dengan anti-aliasing penuh dan encode H.264 CRF 15 agar gambar tetap tajam.

Karakter tampil bergaya komik ilustrasi 2D dengan proporsi dewasa (~5,5–6 kepala):
wajah bermata tenang dengan kelopak dan alis meruncing, hidung dan bibir lembut;
rambut, hijab, peci, dan topi bertekstur; pakaian dengan siluet bahu-pinggang,
lipatan kain, kerah, kancing, kantong, dan motif batik teratur; lengan bertaper
dengan shading lembut, tangan berjari, dan sepatu rinci. Pose berdiri memakai
kontraposto (satu kaki tumpuan), lengan belakang dan kaki belakang diberi tint
bayangan, serta gerak diam yang hidup. Latar kampung dilengkapi atap, jendela,
pintu, tenda, pohon; lapisan cahaya pagi, berkas sinar, bayangan lembut, dan
tekstur kertas halus membuat gambar tidak terasa vektor datar.

Judul pembuka hanya menampilkan "SALAH LANGKAH DI PASAR" tanpa label genre.
Istilah Islam dilafalkan benar lewat ejaan fonetik di `audio_build.py`
(`Ya Allah` → "Yaa All-laah", `Astaghfirullah` → "Astaghfirul-laah") sementara
subtitle tetap memakai ejaan asli.

## Pipeline (semua lokal)

- `story.py` — 129 baris dialog per karakter, konfigurasi suara lokal Piper
  (model/speaker, pitch, tempo, dan panjang ucapan berbeda per tokoh), tabel 13 scene, dan **108 shot** (4–8 detik) yang durasinya diskalakan agar
  tiap scene tepat sesuai naskah.
- `audio_build.py` — sintesis **TTS lokal Piper** (`piper-tts` + model Indonesia di
  `tools/voices/`: **Tutur** 4 speaker, **Indo Goreng** pria, & **News TTS** perempuan; 15 tokoh dibedakan lewat
  model/speaker, pitch, dan tempo, tanpa jaringan), penyesuaian tempo maksimum 1,42×
  bila dialog padat (mis. scene 10 & 13),
  penyusunan timeline dialog per shot, envelope RMS **dan jadwal viseme dari fonem
  espeak-ng** (`-q -x`) untuk lip-sync, musik latar orisinal per suasana (pagi, sedih,
  tegang, kejar-kejaran, amuk massa yang mereda saat Pak Slamet datang, renung, harapan),
  ambience pasar, dan SFX (motor, ayam, gerobak, langkah lari, jatuh, peluit, sirine).
- `art.py` — rig karakter sel 2D: tokoh utama + pendukung dengan kostum, tinggi, warna
  kulit/rambut, ekspresi (12 emosi), kedipan, gerak jalan/lari/duduk/jongkok/tersandung,
  serta properti (tas belanja, dompet, karung beras, radio, keranjang, sayur). Latar
  pasar: gapura, lorong pasar, lapak bumbu, pos keamanan, halaman pos + mobil polisi,
  ditambah rumah kampung berjendela/pintu, pohon, dan lampu lapak di sisi warung.
  Animasi hidup: kepala menoleh/menunduk halus saat diam, alis dan tatapan pendengar
  bereaksi, lampu & debu bergerak di lorong, terengah + keringat saat berlari, debu
  kaki di adegan kejar-kejaran, gelombang massa dengan guncangan & guling kamera di
  adegan amuk, siluet over-the-shoulder di latar depan.
- `film.py` — komposisi per shot (kamera wide/medium/close-up/tracking/OTS, push-in,
  pull-back), latar hidup (kerumunan, ayam, motor, gerobak, asap warung), transisi
  dip-to-dark antar scene (0,26 detik), overlay subtitle Indonesia, dan render paralel
  16 worker (FFmpeg per segmen lalu concat + mux).

## Lip-sync dan suara

- **Rahang** digerakkan envelope RMS dari file suara baris itu sendiri
  (`audio/envelopes.npz`, 24 sampel/detik).
- **Bentuk mulut** mengikuti viseme fonem espeak-ng (`audio/visemes.npz`): vokal
  a/e/i/o/u/@ serta konsonan bilabial m/b/p dan labiodental f/v mengubah lebar,
  kebulatan, dan bukaan mulut per frame (`art.SPEECH` diisi `film.py`).
- Tokoh yang tidak berbicara tetap berkedip, bernapas, menoleh, menggeser berat badan,
  dan mengangkat alis. Musik dan ambience di-duck otomatis saat dialog.
- Tidak ada dialog terpotong; build terakhir tanpa peringatan clamp.

## Menjalankan ulang

```bash
cd productions/copet-pasar
python3 audio_build.py        # TTS lokal Piper (cache audio/lines) + timeline + viseme + mix
python3 film.py stills        # cuplikan di stills/
python3 film.py render 16     # render penuh -> salah-langkah-di-pasar-2d.mp4
python3 tools/asr_verify.py   # opsional: verifikasi ASR lokal -> audio/asr-report.json
```

`tools/asr_verify.py` memakai `faster-whisper` dari `backend/data/long_qc_python`
dan model `Systran/faster-whisper-small` di cache Hugging Face lokal (offline).
Nilai `sim` = 1 - jarak edit karakter / panjang teks referensi; laporan diurutkan
dari kemiripan terendah (rata-rata 0,823 pada audio final).

Dependensi: Python 3.12, `pycairo`, `numpy`, `ffmpeg`/`ffprobe`, font Lato, biner
lokal `tools/espeak-ng` (pustaka sistem `libespeak-ng` + data `espeak-ng-data`), serta
pustaka & model TTS lokal (tidak di-commit karena ukurannya):

```bash
python3 -m pip install --target tools/pylibs piper-tts
mkdir -p tools/voices
# Tutur (4 speaker Indonesia, 20 MB)
curl -LO --output-dir tools/voices https://github.com/faisalburhanudin/tutur/releases/download/v1/tutur.onnx
curl -LO --output-dir tools/voices https://github.com/faisalburhanudin/tutur/releases/download/v1/tutur.onnx.json
# News TTS (perempuan Indonesia resmi rhasspy)
curl -L -o tools/voices/news.onnx https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium/id_ID-news_tts-medium.onnx
curl -L -o tools/voices/news.onnx.json https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium/id_ID-news_tts-medium.onnx.json
# Indo Goreng (pria Indonesia)
curl -L -o tools/voices/indo_goreng.onnx https://huggingface.co/psilab/piper-tts-finetune/resolve/main/tts-model/id/indo_goreng.onnx
curl -L -o tools/voices/indo_goreng.onnx.json https://huggingface.co/psilab/piper-tts-finetune/resolve/main/tts-model/id/indo_goreng.onnx.json
```

Setelah model terpasang, `python3 audio_build.py` berjalan sepenuhnya offline. Tidak
perlu koneksi internet maupun paket TTS daring saat produksi/render.

Catatan: form di `http://localhost:3000/#facebook` adalah pemotong video yang sudah ada
(upload/URL) dan antrean otomasi Reels, bukan form naskah → animasi. Produksi naskah
panjang seperti ini dijalankan lewat pipeline sel 2D di folder ini, sama seperti
`productions/seragam`.
