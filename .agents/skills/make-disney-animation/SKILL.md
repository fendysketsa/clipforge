---
name: make-disney-animation
description: >-
  End-to-end procedural animation, Blender EEVEE/Cycles AAA look-dev, and
  psychoacoustic sound engineering workflow applying Disney's 12 Principles of
  Animation, natural motion physics, non-slop art direction, and multi-stem
  stereo sound design in Blender + Remotion (Three.js / SVG). Use when asked to
  create high-FPS animations, creature/mech motion, explosive VFX sequences, or
  synced cinematic soundscapes.
---

# Make Disney Animation & AAA Look-Dev Runbook

Use this runbook when building cinematic procedural animations — either in **Blender 5.x (EEVEE / Cycles Metal)** composited into Remotion for AAA game-level fidelity, or in **2D SVG / 3D Three.js WebGL** inside Remotion.

## 1. Worldbuilding, Real Assets & Art Direction (Zero AI Slop)
- **Never fake AAA mechs/creatures with raw primitives:** Do not assemble hero sci-fi characters purely from untextured `BoxGeometry`/`SphereGeometry` when high-detail CC0 assets exist. Import a real PBR `.glb`/`.fbx` (with BaseColor, Metallic/Roughness, and Normal maps) and boost clearcoat (`Coat Weight: 0.72`) for wet cinematic specular sheen.
- **Dense Instanced Environments (Zero Empty Voids):** Replace flat gradient backdrops with procedural instanced architecture receding deep into the frame (e.g., 10+ steel hangar arches, catwalks, warning bollards, cargo crates, overhead light bars, glowing portal bulkhead).
- **Procedural Wet Floor Reflections:** Drive `Principled BSDF` roughness with a Noise + ColorRamp puddle mask (`0.025` mirror puddles mixed with `0.36` wet asphalt) plus `Coat Weight: 0.85` so overhead lights, mech silhouettes, and energy blasts reflect sharply.
- **Volumetric Fog + Compositor Bloom + AgX Grading:**
  - Fill the scene with a soft `Principled Volume` scatter box (`Density: 0.006–0.010`, `Anisotropy: 0.70`) so lights cast cinematic god-rays without washing out dark shadows.
  - Enable Blender Compositor `Glare` (`FOG_GLOW`, threshold `1.05`, mix `0.18–0.22`).
  - Use **`AgX - Punchy`** color management with slightly moody exposure (`-0.35` to `-0.45`) so emissive VFX pop cleanly.

## 2. Pacing, Breathing Room & The 12 Disney Principles
Never rush from state to state. Structure sequences into distinct acts with **breathing idle holds (`1.0–2.0s`)** and **dramatic pauses**:
- **Squash & Stretch:** Preserve volume (`scaleX = scaleY = 1 / sqrt(scaleZ)` in Blender Z-up) on breathing, anticipation crouches, and recoil recovery.
- **Anticipation + Trembling + Vacuum Pause:** Escalate tension with `60–140Hz` micro-tremors and inward particle suction, then hold a **`0.20–0.30s` breathless vacuum pause** right before release (compress energy core tightly).
- **Axis-Safe Beam VFX & Muzzle Lock:** Measure exact world-space cannon/emitter vertices before placing VFX. Rotate the VFX pivot matching character yaw, and **never scale a rotated cylinder's length axis** (`scale = (r, r, 1.0)` when `rotation_euler.x = pi/2`) so energy beams start flush inside the barrel with zero backward overhang.
- **Timing, Impact Flash & Camera Recoil:**
  - Use **2-frame clamped impact flashes** on major detonations (`[t0-0.01, t0, t0+0.05, t0+0.22] -> [0, 0.65, 0.30, 0]`).
  - Layer damped spring camera recoil shake and a subtle `4–5%` punch-zoom on climax blasts.
- **Seamless Looping:** Match final frame camera orbit, subject pose, and lighting back to Frame 0 when building loops.

## 3. Real-SFX + 7-Stem Psychoacoustic Sound Engineering (`48kHz` Stereo WAV)
Do not rely solely on plain sine waves or white noise. **Layer real recorded royalty-free SFX** (CC0 / Mixkit explosions, plasma blasts, hydraulic robot servos) with synthesized psychoacoustic stems synced to exact timestamps:
1. **Ambient Bed & Pulse:** Low tonal drone (`40–65Hz`) + subtle rhythmic pulse ducked cleanly under voiceover.
2. **Real Mechanical Micro-Foley:** Recorded hydraulic/servo whirs & metallic clicks timed to armor reveals and limb arcs.
3. **Organic Tension Riser:** Ascending capacitor whine (`420Hz -> 2400Hz`) + real beam spool-up leading into peaks.
4. **True Dead Silence Vacuum (`0.20–0.35s`):** Hard-gate ALL ambient beds and foley to zero right before climax detonation.
5. **5-Layer Detonation Hit:** Sub-bass drop (`155Hz -> 26Hz`) + real sub-boom WAV + real plasma explosion WAV + sharp laser snap + Skywalker-style metallic spring resonance ring tail.
6. **Motion-Synced Wipe Whooshes:** Panned aerodynamic sweeps timed to every live wipe transition.
7. **Resolution Seal:** Warm consonant chord chime on final end-card settle.
- Master with soft-clip limiting (`tanh`) and clean headroom so spoken voiceover stays razor clear.

## 4. Still-First Visual Gate & Fast Multi-Pass Workflow
1. **Model Lineup Gate:** When sourcing 3D assets, render fast `640×640` EEVEE thumbnails of candidates side-by-side and visually pick the strongest silhouette and PBR texture detail.
2. **Still-First Visual QC (Mandatory):** Before rendering animated sequences, render full `1080×1920` key stills covering `Before`, `World`, `PBR`, and `Peak Blast`. Inspect pixel-by-pixel for barrel/muzzle alignment, fog washout, exposure contrast, and camera framing.
3. **Synchronized Multi-Pass Wipe:** Render identical camera orbits & timings across `before`, `world`, `pbr`, and `final` passes as H.264 MP4s (`-g 15 -movflags +faststart`), then composite live vertical wipe sliders, word-level kinetic captions, and SFX in Remotion.
4. **Final Verification:** Verify rendered MP4 with `ffprobe` (`width`, `height`, `r_frame_rate`, `nb_frames`, `duration`) and inspect keyframes.
