# Intelligent Scene & Motion Director

Perencanaan gerak karakter dan lingkungan yang independen, natural, dan sinematik
untuk pipeline 2D ClipForge. Dokumen ini adalah hasil audit arsitektur + rencana
implementasi bertahap.

## 1. Audit arsitektur yang sudah ada

| Modul | Sudah mencakup | Bisa dipakai ulang untuk |
|---|---|---|
| `backend/animation_rig.py` | Model rig humanoid/hewan, attachment slot, scene graph, IK dua-tulang, walk cycle, spring-damper, secondary motion, camera director, quality checks | Fondasi rig & evaluator gerak |
| `backend/facebook_2d_motion.py` | Transisi keyframe raster berbobot depth, parallax, patch variant | Layer-based 2D motion |
| `backend/facebook_eye_blink.py` | Kedipan mata sadar-gambar (pupil & sudut mata dipertahankan) | Track wajah/kedipan |
| `backend/facebook_lip_contour.py` | Bentuk mulut per fonem | Sinkron mulut |
| `backend/facebook_dialogue_motion.py` | Animasi wajah dari teks Indonesia + timing kata + PCM | Wajah saat narasi |
| `backend/local_2d_assets.py` | Aset karakter/scene lokal lewat sd.cpp | Keyframe karakter konsisten |
| `backend/long_animate.py` | Storyboard, prompt adegan, TTS, subtitle, kamera, render | Titik integrasi pipeline |
| `backend/motlab_story_renderer.py` | Render canvas/WebCodecs (Motlab) | Eksekusi plan |
| `backend/remotion_story_renderer.py` | Render Remotion | Eksekusi plan alternatif |
| `backend/facebook_film.py` | Film 2D Facebook | Konsumen plan lain |

**Kesimpulan audit:** fondasi rig, kedipan, lip-sync, dan renderer sudah ada. Yang
belum ada adalah *lapisan perencanaan* yang menyatukan semuanya: analisis adegan,
motion plan terstruktur, penjaga kontak/anatomi, dan QA konsistensi temporal.
Karena itu modul baru dibuat sebagai planner, bukan renderer duplikat.

## 2. Modul baru: `backend/scene_motion_director.py` (tahap 1, selesai)

- `analyze_scene()` → `SceneAnalysis`: objek, peran, ekspresi, interaksi, lingkungan,
  confidence dan sumber analisis (`vision` / `metadata` / `narration` / `fallback`).
- `plan_motion()` → `MotionPlan` JSON: track per channel terpisah
  (`face.*`, `eyes.*`, `head.*`, `arm_*`, `hand_*`, `body.*`, `hair.*`, `cloth.*`,
  `water.*`, `foliage.*`, `fog.*`), keyframe dengan easing, anticipation,
  follow-through, overlap, dan breathing.
- `validate_plan()`: anti-flicker, batas durasi, kontak pelukan, rubber-hand,
  identitas karakter, anti-seragam, urutan key.
- `assess_motion_quality()`: skor konsistensi temporal, kehalusan, kontak,
  variasi, cakupan.
- `engine_chain()`: pemilihan hybrid i2v → deform → layer dengan fallback.
- `to_rig_channels()`: integrasi langsung ke rig `animation_rig.default_rig`.

Deterministik, tanpa jaringan, tanpa model besar; seed dari hash identitas
karakter sehingga tiap karakter punya ritme berbeda.

## 2b. Modul baru: `backend/scene_understanding.py` (tahap 2, selesai)

Analisis gambar lokal dengan fallback berlapis:

- `detect_faces()`: wajah + 5 landmark (mata, hidung, sudut mulut) memakai model
  YuNet ONNX yang sudah ada di `backend/models`.
- `segment_object()`: mask foreground per bbox via GrabCut (model matting ONNX
  bisa ditambahkan nanti).
- `estimate_depth()`: depth heuristik dari luas objek, posisi vertikal, dan
  ketajaman; dapat diganti model monocular depth bila tersedia.
- `resolve_occlusion()`: siapa menutupi siapa dari urutan depth + overlap bbox.
- `detect_environment()`: region air/daun/kabut via HSV dengan ambang minimal.
- `to_metadata()`: keluaran langsung diterima `scene_motion_director.analyze_scene`.

Tanpa model/library, fungsi mengembalikan hasil kosong yang sah dan pipeline
tetap jalan.

## 2c. Modul baru: `backend/scene_motion_ai.py` (tahap 3, selesai)

AI Motion Planner memakai LLM lokal (Ollama, OpenAI-compatible):

- `build_prompt()`: konteks adegan, peran, interaksi, lingkungan, narasi, channel
  yang diizinkan, aturan timing/easing, dan skema JSON.
- `plan_motion_ai()`: minta rencana → parse → normalisasi → validasi dengan
  `validate_plan` → **retry dengan umpan-balik error validator** → perbaikan
  otomatis (track duplikat, anchor kontak) → fallback deterministik bila tetap
  gagal.
- `extract_json()`: toleran terhadap markdown fence dan teks pembungkus.
- Diuji dengan model lokal nyata (`qwen2.5-coder:3b`): rencana diterima,
  `source: ai:vision`, QA 100, tanpa error validasi.

## 2d. Modul baru: `backend/scene_motion_executor.py` (tahap 4, selesai)

Eksekutor deformasi regional 2D pada satu ilustrasi:

- `sample_track()` / `pose_at()`: evaluasi keyframe dengan easing.
- `warp_region()`: displacement field bertopeng Gaussian, hanya menghitung area
  terdampak (3σ) → ~44 ms per region di 1080×1920 (75× lebih cepat dari versi
  full-frame).
- `transform_frame()`: kepala mengangguk/miring, lengan mendorong, tangan
  mengusap, napas, kedipan (kelopak digambar dari landmark wajah), riak air.
- `render_frames()` + `encode()`: PNG sequence → MP4, resolusi kerja dibatasi
  1080×1920.
- `direct_scene()`: analisis → plan → validasi → frame → MP4 + `motion_plan.json`
  + `motion_qa.json`.
- Integrasi pipeline: `long_animate` menulis rencana gerak per scene ke
  `motion_director/` bila `LONG_ANIMATE_MOTION_DIRECTOR=1` (default mati, tidak
  mengubah render).

## 3. Pemetaan requirement → status

| # | Requirement | Status |
|---|---|---|
| 1 | Analisis otomatis karakter/objek/lingkungan | Tahap 1: dari metadata visi atau narasi (fallback jelas) |
| 2 | Segmentation mask independen | **Selesai**: GrabCut per objek (model matting opsional menyusul) |
| 3 | Facial landmark, pose, depth, occlusion | Landmark wajah (YuNet), depth heuristik, oklusi **selesai**; body pose menunggu model |
| 4 | AI Motion Planner JSON | **Selesai**: LLM lokal + validator + retry + fallback |
| 5 | Timing, intensity, easing, keyframe, constraint | **Selesai** |
| 6 | Pemisahan wajah/mata/kepala/tangan/bahu/tubuh/rambut/kain/lingkungan | **Selesai** di level channel |
| 7 | Secondary motion, breathing, blink, anticipation, follow-through, overlap | **Selesai** |
| 8 | Kontak fisik & batas anatomi | Kontak + validasi root motion + warp terbatas region (identitas wajah tetap) |
| 9 | Hindari repetitif/kaku/rubber hand/flicker/identitas berubah | Validator, kedipan tidak seragam, warp tanpa potongan layer |
| 10 | Hybrid engine (layer, deform, i2v) | **Layer + deform selesai**; i2v menunggu backend GPU |
| 11 | Temporal consistency & motion QA | **Selesai** (QA heuristik + QA sidecar per render) |
| 12 | Optimasi GPU/VRAM/RAM/cache | Parsial: warp area terbatas + batas resolusi; cache GPU belum |
| 13 | Fallback otomatis | **Selesai** untuk pemilihan engine, analisis, dan AI planner |
| 14 | Integrasi storyboard/image/narasi/render/export | Hook `LONG_ANIMATE_MOTION_DIRECTOR` + executor CLI; wiring visual penuh menyusul |
| 15 | E2E multikarakter & tidak merusak fitur | 50 unit test baru + 180 test regresi lulus; E2E pada frame nyata |

## 4. Rencana tahap berikutnya

1. ~~**Tahap 2 - pemahaman visual lokal**~~ selesai (lihat 2b).
2. ~~**Tahap 3 - planner berbasis AI**~~ selesai (lihat 2c).
3. ~~**Tahap 4 - eksekutor**~~ selesai (lihat 2d); i2v tetap menunggu backend GPU.
4. **Tahap 5 - QA & E2E**: adegan 3 karakter (nenek/ibu/anak), cek kontak pelukan,
   perbandingan frame, dan regression suite penuh.

## 5. Batas sumber daya mesin ini

GPU 4 GB VRAM. Model segmentasi/depth/pose kecil (CPU/RAM) masih realistis;
image-to-video 14B tidak. Karena itu engine chain selalu berakhir di `layer`.

## 6. Disimpan untuk perangkat lain (tidak dipaksakan di sini)

Jalur i2v tetap ada di kode dan otomatis aktif kalau backend tersedia. Untuk
menyalakannya nanti di mesin dengan GPU lebih besar:

- `plan_motion(..., availability={"i2v": True})` atau
  `engine_chain({"i2v": True}, complex_characters=n)` akan menaruh `i2v` di depan
  rantai, dengan `deform` dan `layer` tetap sebagai fallback.
- Backend video lokal yang kompatibel: ComfyUI + Wan/LTX (butuh VRAM besar),
  diaktifkan lewat konfigurasi provider yang sudah ada.
- Tidak ada unduhan model, instalasi, atau biaya yang dilakukan di mesin ini.

Semua bagian lain (planner, vision, AI planner, executor deformasi, QA) berjalan
penuh tanpa GPU.

