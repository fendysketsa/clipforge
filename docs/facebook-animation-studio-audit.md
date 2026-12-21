# Audit Studio Animasi Facebook

Tanggal: 2026-12-22. Fokus: pipeline produksi Facebook milik ClipForge.
Tujuan: memetakan spesifikasi studio animasi kartun ke implementasi nyata
yang sudah ada, lalu menandai celah yang harus diisi bertahap.

## Yang sudah ada (nyata, dipakai produksi)

| Area spesifikasi | Modul |
| --- | --- |
| Story director / storyboard | `facebook_story_editor.py`, `facebook_stories.py`, `facebook_story_catalogue.py` |
| Script & dialog | `facebook_screenplay.py`, `facebook_storytelling.py` |
| Character bible & konsistensi | `facebook_film.py`, `facebook_production.py`, `facebook_visual_quality.py` |
| Image generation & QC visual | `facebook_graphics.py`, `facebook_visual_quality.py` |
| Motion 2D / shot / dialog | `facebook_2d_motion.py`, `facebook_shot_motion.py`, `facebook_dialogue_motion.py` |
| Lip sync & ekspresi | `facebook_lip_contour.py`, `facebook_eye_blink.py`, `facebook_dialogue_motion.py` |
| Motion library (dasar) | `facebook_motion_library.py` (baru, 14 clip + test) |
| Render & encoder | `facebook_film.py`, `facebook_motlab.py` |
| Continuity & recovery | `facebook_production.py`, `facebook_recovery.py`, `facebook_cleanup.py` |
| Job queue & jadwal | `facebook_runner.py`, `facebook_autopilot.py` |
| Upload & akun | `facebook_api.py`, `facebook_browser.py`, `facebook_identity.py`, `facebook_destinations.py` |

Primitif gerak bersama (rig, IK, walk cycle, fisika) ada di
`animation_rig.py` dan `local_character_motion.py`.

## Celah yang belum ada

1. **Story Bible terpusat** sebagai kontrak tunggal lintas tahap.
2. **Viseme mapping eksplisit** (sekarang lip sync berbasis word timing/PCM).
3. **Motion Library terintegrasi** ke timeline renderer Facebook
   (`film_motion.py`) - library sudah ada dan teruji, konsumennya menyusul.
4. **Object Interaction Engine** dengan attachment point & collision.
5. **Continuity Engine antar-shot** yang eksplisit (state akhir shot → shot berikut).
6. **Timeline multi-track** yang dapat diedit per track.

## Prinsip pengerjaan

- Setiap modul baru: fungsi nyata, tervalidasi, dan punya test.
- Tidak merusak jalur produksi yang sudah lolos QC.
- Integrasi ke renderer hanya dilakukan setelah perilaku lama tercakup test.
