# make-disney-animation

An AI coding agent skill that turns stiff, flat procedural 3D/2D animations into **AAA game-level cinematic motion** using **Disney's 12 Principles of Animation**, **Blender EEVEE/Cycles PBR look-dev**, **volumetric lighting & compositor bloom**, and **layered real-SFX + 7-stem stereo sound design** (Blender + Remotion).

![Before and After: Default AI vs make-disney-animation](./assets/before-after.gif)

## Why This Skill Exists

When you ask an AI coding agent to build a 3D animation from scratch, the default result usually looks the same:
- Blocky primitives floating in an empty void
- Linear, weightless robotic motion with zero anticipation or recoil
- Flat opaque spheres pretending to be "energy blasts"
- Generic synthesized bleeps or silent renders

`make-disney-animation` gives your agent a concrete production runbook that upgrades all five layers systematically:

1. **Dense Instanced World & Real PBR Assets:** Imports high-detail CC0 PBR `.glb` / `.fbx` models (base color, metallic/roughness, normal maps) into dense procedurally instanced architectural environments with wet puddle-roughness floor reflections.
2. **Volumetric Fog, Bloom & AgX Grading:** `Principled Volume` scatter haze (`Density: 0.006–0.010`), Blender Compositor `FOG_GLOW` glare, and `AgX - Punchy` filmic color grading.
3. **Disney's 12 Principles & Axis-Safe VFX:** Volume-preserving squash & stretch, breathing idle holds, anticipation crouches with `60–140Hz` micro-tremors, `0.20–0.30s` breathless vacuum pauses, clamped 2-frame impact flashes, camera recoil shake, and exact muzzle-locked plasma beams.
4. **Real Royalty-Free SFX + 7-Stem Psychoacoustic Sound Design (`48kHz` Stereo WAV):** Layers real recorded mechanical servos, explosions, and plasma lasers with a synthesized sub-bass drop, ascending capacitor whine, **true dead-silence vacuum** before detonation, metallic spring resonance tail, and panned wipe whooshes.
5. **Still-First Visual QC & Synchronized Multi-Pass Wipes:** Renders candidate model previews and `1080×1920` key stills (`Before`, `World`, `PBR`, `Peak Blast`) before committing to full multi-pass MP4 renders composited in Remotion.

## Open in Gemini, ChatGPT, or Claude (No Clone Needed)

GitHub `blob` URLs render heavy JavaScript HTML and `github.com/robots.txt` blocks several AI crawlers from `/raw/` and `/tree/` paths. Use these **crawler-friendly, plain-text links** instead:

- **Web Page (1-Click Copy + Full Skill):** https://marcelinobudiman.github.io/make-disney-animation/
- **Direct `SKILL.md` (Plain Text):** https://marcelinobudiman.github.io/make-disney-animation/SKILL.md
- **Raw GitHub `SKILL.md`:** https://raw.githubusercontent.com/MarcelinoBudiman/make-disney-animation/main/SKILL.md
- **AI Discovery Index (`llms.txt`):** https://marcelinobudiman.github.io/make-disney-animation/llms.txt

## Quick Install (No Clone Needed)

### Option 1: Install via `skills` CLI (Claude Code, Codex, Cursor, Antigravity, OpenClaw)

```bash
npx skills add MarcelinoBudiman/make-disney-animation
```

### Option 2: Manual Install

Copy `SKILL.md` into your agent's skills directory:

- **Antigravity / Gemini CLI:** `~/.gemini/config/skills/make-disney-animation/SKILL.md`
- **Claude Code / Universal Agents:** `~/.agents/skills/make-disney-animation/SKILL.md`
- **Project-local:** `.agents/skills/make-disney-animation/SKILL.md`

```bash
mkdir -p ~/.agents/skills/make-disney-animation
curl -fsSL https://raw.githubusercontent.com/MarcelinoBudiman/make-disney-animation/main/SKILL.md \
  -o ~/.agents/skills/make-disney-animation/SKILL.md
```

## Usage

Once installed, prompt your AI agent naturally:

> "Use `make-disney-animation` with Blender EEVEE + Remotion to build a 1080x1920 30fps live before/after breakdown of a high-poly sci-fi mech charging and firing a plasma cannon inside a rain-slicked hangar, complete with volumetric fog, bloom, and layered real SFX."

## What's Included

- [`SKILL.md`](./SKILL.md) - The complete Blender + Remotion procedural animation, look-dev, and psychoacoustic sound design runbook.
- [`assets/before-after.gif`](./assets/before-after.gif) - Intro split-screen comparison (`DEFAULT AI` vs `make-disney-animation`).
- [`LICENSE`](./LICENSE) - MIT License.

## License

MIT. Free to use, modify, and share in personal or commercial projects.
