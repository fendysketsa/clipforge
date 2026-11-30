# ClipForge — Local-First Cinematic Animation Engine (30 Nov 2026)

Implemented as an **additive, standalone package** at `backend/cinematic/`.
Nothing in the existing `long_animate` / API / Facebook pipeline was changed, so
the deployed production behaviour is untouched. No new paid API and no new
heavy dependency is required.

## Hardware actually detected

| Item | Value |
|---|---|
| GPU | RTX 3050 Laptop, 4096 MiB VRAM (~3.9 GB free) |
| RAM | 15 GiB total, ~6.4 GiB available |
| Disk | 200 GiB free |
| Ollama | running; `qwen2.5-coder:3b`, `llama3.2-id`, `llama2:7b-chat-q4_0` |
| Blender | **not installed** |
| Local image server | `sd-server` (z_image_turbo Q4 + Qwen3-4B) on port 7861 |
| Python | `backend/.venv`: PIL, numpy, cv2, scipy, edge_tts, requests, torch |

Wan 2.1 T2V 1.3B (~8.19 GB VRAM) and LTX-Video diffusion are **not feasible**
on 4 GB VRAM here. This upgrade therefore uses real procedural articulated 2D
animation, with local AI images as an optional background layer.

## What was implemented (P0)

| Requirement | Implementation | File |
|---|---|---|
| Strict storyboard contract | Pydantic v2 models with all 22 required scene fields plus `action_keyframes`, `props`, character bible and continuity IDs | `cinematic/schema.py` |
| Topic understanding | Ollama `qwen2.5-coder:3b` with `format` JSON schema; deterministic director repairs weak 3B output; canonical beat arc for the "child falls from bicycle" class | `cinematic/director.py` |
| Character consistency | Character bible with stable `identity_seed`, fixed palette, proportions and clothing; every scene references existing IDs | `director.py`, `rig.py` |
| Real animation | FK skeleton with hips/knees/ankles/shoulders/elbows/hands/head; pedal cycle, wobble, ballistic fall arc, kneel→stand, gait, breathing, blink, expression, hand-contact cue, rotating bicycle wheels | `cinematic/rig.py` |
| Cinematic camera | wide/medium/close/extreme-close/over-shoulder framing, dolly-in/out, pan, tracking, tilt, depth-of-field blur, warm grading | `rig.camera_transform`, `rig.grade` |
| Dynamic environment | Procedural parallax environments (street/park/home/school), plus optional locally generated SD backgrounds in balanced/cinematic modes | `cinematic/render.py`, `pipeline._maybe_backgrounds` |
| Audio & emotion | edge-tts Indonesian narration, synthesized bicycle bell/thud/footsteps/chime, ambient pad with speech ducking, timed captions | `cinematic/audio.py` |
| AI QC | 13 measured checks; score capped at 100; critical failures block regardless of score; no fabricated pass | `cinematic/qc.py` |
| Rendering | 1080x1920, 30 fps, H.264 + AAC MP4 via raw RGB ffmpeg pipe | `cinematic/render.py`, `pipeline.py` |
| Job/asset handling | Storyboard cache for resume, per-scene background cache, progress callback, scene-level regenerate by deleting cached storyboard | `cinematic/pipeline.py` |
| Modes | `fast` (procedural), `balanced` (procedural + local SD), `cinematic` (same with highest-grading path) | CLI `--mode` |

## What was NOT implemented (honest limits)

- No Blender, no Rigify/IK constraints, no 3D scene graph.
- No ComfyUI node graph, no Wan / LTX-Video / AnimateDiff diffusion.
- No RIFE interpolation, no Real-ESRGAN upscaling, no Piper TTS, no Whisper alignment, no Redis queue, no Laravel/Filament dashboard.
- Lip sync is approximate mouth openness driven by keyframes, not phoneme-level.
- "Cinematic mode" here means the highest available local path, **not** full AI video diffusion. It must not be mistaken for Wan/LTX output.
- General topics still go through the LLM director; a small 3B model can produce repetitive scene descriptions. The deterministic director guarantees valid camera/action variety, but artistic quality varies by topic.

## Usage

```bash
cd backend
.venv/bin/python -m cinematic.cli generate \
  --topic 'Anak jatuh dari sepeda lalu dibantu orang lain' \
  --out ../reports/cinematic-upgrade-20261130/acceptance \
  --mode fast --no-llm
```

Remove `--no-llm` to let Ollama author the story. Use `--mode balanced` to add
locally generated SD backgrounds (best-effort; falls back to procedural art).

## Final acceptance test

Topic: **"Anak jatuh dari sepeda lalu dibantu orang lain"**

Result: `reports/cinematic-upgrade-20261130/acceptance/final.mp4`

- 5 scenes, 24.6 s, 1080x1920, 30 fps, H.264 + AAC, ~1.27 MB.
- QC: **100/100 passed**, 0 critical failures.
- Verified frames by inspection: child pedalling a bicycle with rotating wheels;
  bicycle wobbling; child falling with a pain expression, visibly separated from
  the bicycle; helper approaching and holding hands while the child rises; final
  scene with both characters and a warm message.
- Narration, foley, ambient music, ducking and timed captions present.

## Tests

`backend/.venv/bin/python -m pytest tests/test_cinematic_engine.py -q` → **6 passed**.
Covers strict schema, semantic action detection, canonical help arc, articulated
FK keyframe interpolation, critical QC gates, and a real rendered frame.

Nothing was published to any platform. No remote state changed.
