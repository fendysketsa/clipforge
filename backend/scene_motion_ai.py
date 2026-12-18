"""AI Motion Planner untuk Intelligent Scene & Motion Director.

Meminta model teks lokal (Ollama, OpenAI-compatible) menyusun motion plan
terstruktur dari analisis adegan + narasi, lalu memvalidasinya dengan
``scene_motion_director.validate_plan``. Bila model tidak tersedia, JSON tidak
valid, atau rencana melanggar constraint, planner deterministik dipakai sebagai
fallback. Tidak pernah memakai API berbayar.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

import scene_motion_director as smd

DEFAULT_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
DEFAULT_MODEL = os.environ.get("CLIPFORGE_MOTION_MODEL", "llama3.2:latest")
ALLOWED_CHANNELS = (
    "face.smile", "face.brow", "face.mouth", "eyes.blink", "eyes.open",
    "head.nod", "head.tilt", "head.turn",
    "arm_l.reach", "arm_r.reach", "hand_l.stroke", "hand_r.stroke",
    "body.breathe", "body.sway", "body.lean",
    "hair.sway", "cloth.sway",
)


def build_prompt(analysis: smd.SceneAnalysis, duration: float) -> str:
    characters = [
        {"id": c.id, "role": c.role(), "identity": c.identity or c.role(), "expression": c.expression}
        for c in analysis.characters()
    ]
    interactions = [{"kind": i.kind, "parties": i.parties, "anchor": i.anchor} for i in analysis.interactions]
    schema = {
        "characters": [{
            "character_id": "id dari daftar", "role": "role", "identity": "identitas visual stabil",
            "tracks": [{"channel": "head.nod", "keys": [
                {"time": 0.2, "value": -0.1, "easing": "ease_in", "source": "anticipation"},
                {"time": 0.6, "value": 1.0, "easing": "ease_out", "source": "primary"},
            ]}],
            "contacts": [{"parties": ["id1", "id2"], "anchor": "chest", "start": 0.0, "end": duration, "tolerance": 0.04}],
            "constraints": ["hand_anchor_preserved"],
        }],
        "environment": [{"element_id": "water_1", "kind": "water", "tracks": [{"channel": "water.flow", "keys": [{"time": 0, "value": 0.5, "easing": "linear", "source": "primary"}]}]}],
        "interactions": interactions,
    }
    return (
        "You are a 2D motion director. Design an independent, natural, cinematic motion plan.\n"
        f"Duration: {duration:.1f} seconds.\n"
        f"Characters: {json.dumps(characters, ensure_ascii=False)}\n"
        f"Interactions: {json.dumps(interactions, ensure_ascii=False)}\n"
        f"Environment: {json.dumps(analysis.environment)}\n"
        f"Narration: {analysis.narration!r}\n"
        f"Allowed channels: {json.dumps(list(ALLOWED_CHANNELS))}\n"
        "Rules:\n"
        "- Every character gets its own tracks; never copy the same track sequence to everyone.\n"
        "- Separate face, eyes, head, arms, hands, body, hair, cloth, and environment.\n"
        "- Add breathing on every character, irregular blinks, anticipation before big moves and follow-through after.\n"
        "- If characters hug or touch, keep contact: add 'hand_anchor_preserved' and 'root_motion_limited' constraints.\n"
        "- Keys must be sorted, inside [0, duration], and at least 0.05s apart.\n"
        "- Values are normalized: rotations about -1..1 (90 degrees = 1), face 0..1.\n"
        "- Easing is one of: linear, ease_in, ease_out, ease_in_out.\n"
        f"Reply with ONLY this JSON shape (no markdown): {json.dumps(schema, ensure_ascii=False)}"
    )


def _call_ollama(prompt: str, *, model: str = DEFAULT_MODEL, url: str = DEFAULT_URL, timeout: float = 120.0) -> str:
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a motion director. Reply with JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
        "stream": False,
    }).encode("utf-8")
    request = urllib.request.Request(f"{url}/chat/completions", data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return str(data["choices"][0]["message"]["content"])


def extract_json(text: str) -> dict:
    """Ambil objek JSON pertama dari balasan model (boleh dibungkus teks/markdown)."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start = text.find("{")
        if start < 0:
            raise ValueError("balasan tidak berisi JSON")
        depth = 0
        for index in range(start, len(text)):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start:index + 1]
                    break
        if candidate is None:
            raise ValueError("JSON tidak lengkap")
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("JSON bukan objek")
    return parsed


def _normalize(plan: smd.MotionPlan, analysis: smd.SceneAnalysis, duration: float, fps: int) -> smd.MotionPlan:
    plan.schema_version = smd.SCHEMA_VERSION
    plan.scene_id = analysis.scene_id
    plan.duration = duration
    plan.fps = fps
    if not plan.engine_chain or plan.engine_chain[-1] != "layer":
        plan.engine_chain = smd.engine_chain(None)
    plan.source = f"ai:{analysis.source}"
    plan.confidence = max(0.5, analysis.confidence)
    return plan


def _repair(plan: smd.MotionPlan, fallback: smd.MotionPlan) -> smd.MotionPlan:
    """Perbaiki pola yang sering salah pada model kecil tanpa menghapus niat AI-nya.

    - Track yang identik antar karakter diganti versi deterministik karakter itu.
    - Kontak tanpa track lengan/tangan dilengkapi dari rencana deterministik.
    """
    deterministic = {c.character_id: c for c in fallback.characters}
    seen: set[tuple[str, ...]] = set()
    for character in plan.characters:
        signature = tuple(t.channel for t in character.tracks)
        twin = deterministic.get(character.character_id)
        if signature in seen and twin is not None:
            character.tracks = list(twin.tracks)
        seen.add(tuple(t.channel for t in character.tracks))
        if "hand_anchor_preserved" in character.constraints and not any(
                t.channel.startswith(("arm_", "hand_")) for t in character.tracks):
            extra = [t for t in (twin.tracks if twin else []) if t.channel.startswith(("arm_", "hand_"))]
            if extra:
                character.tracks.extend(extra)
            else:
                character.constraints.remove("hand_anchor_preserved")
    return plan


def plan_motion_ai(analysis: smd.SceneAnalysis, *, duration: float = 8.0, fps: int = 30, seed: int = 0,
                   availability: dict | None = None, model: str = DEFAULT_MODEL,
                   url: str = DEFAULT_URL, timeout: float = 120.0, attempts: int = 2,
                   caller=None) -> smd.MotionPlan:
    """Motion plan dari LLM lokal; fallback deterministik bila gagal atau tidak valid.

    Percobaan kedua menyertakan alasan penolakan validator agar model memperbaiki
    rencananya sendiri (mis. gerakan yang seragam antar karakter).
    """
    fallback = smd.plan_motion(analysis, duration=duration, fps=fps, seed=seed, availability=availability)
    if not analysis.characters():
        return fallback
    prompt = build_prompt(analysis, duration)
    rejection: list[str] = []
    for _attempt in range(max(1, attempts)):
        request = prompt if not rejection else (
            prompt + "\n\nThe previous answer was rejected by the validator for: "
            + "; ".join(rejection[:6])
            + "\nFix these problems and reply with corrected JSON only."
        )
        try:
            text = (caller or _call_ollama)(request, model=model, url=url, timeout=timeout)
            plan = smd.MotionPlan.from_json(extract_json(text))
            plan = _normalize(plan, analysis, duration, fps)
            known = {c.id for c in analysis.characters()}
            if not plan.characters:
                rejection = ["no characters in plan"]
                continue
            if any(c.character_id not in known for c in plan.characters):
                rejection = ["unknown character id"]
                continue
            errors = smd.validate_plan(plan)
            if errors:
                repaired = _repair(plan, fallback)
                errors = smd.validate_plan(repaired)
                if not errors:
                    return repaired
                rejection = errors
                continue
            return plan
        except Exception as exc:
            rejection = [f"{type(exc).__name__}: {exc}"[:160]]
    return fallback
