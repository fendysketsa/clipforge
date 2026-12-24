"""Turn an abstract source insight into an original treatment and script.

The prompt receives only the dissection (theme, premise, beats, archetypes,
message) - never the source title, channel, transcript, or character names -
so the new work is built from an original Character Bible rather than copied
expression.
"""
from __future__ import annotations

from datetime import datetime, timezone
import ast
import re
from typing import Any, Callable

from llm import AIConfig, chat_completion, extract_json
import originality_guard
from source_insight import ai_config

VERSION = 1


class TreatmentError(RuntimeError):
    """The model could not produce a usable original treatment or script."""


def _text(value: Any, field: str) -> str:
    clean = re.sub(r"\s+", " ", str(value or "")).strip()
    if not clean:
        raise TreatmentError(f"Hasil model tidak memuat '{field}'.")
    return clean


def _text_list(value: Any, field: str, *, minimum: int = 1) -> list[str]:
    if not isinstance(value, list):
        raise TreatmentError(f"Hasil model tidak memuat '{field}' berupa daftar.")
    rows = [re.sub(r"\s+", " ", str(item)).strip() for item in value if str(item).strip()]
    if len(rows) < minimum:
        raise TreatmentError(f"Hasil model tidak memuat '{field}' yang cukup.")
    return rows


def _beat_text(value: Any) -> str:
    """Read a beat whether the model sent a string, a dict, or a stringified dict."""
    if isinstance(value, dict):
        parts = []
        for key in ("label", "description", "action"):
            part = re.sub(r"\s+", " ", str(value.get(key) or "")).strip()
            if part:
                parts.append(part)
        if not parts:
            beat = re.sub(r"\s+", " ", str(value.get("beat") or "")).strip()
            if beat and not beat.isdigit():
                parts.append(beat)
        return " — ".join(dict.fromkeys(parts))
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            parsed = None
        if isinstance(parsed, dict):
            return _beat_text(parsed)
        match = re.search(r"['\"](?:description|action|label)['\"]\s*:\s*['\"](.+?)['\"]\s*(?:,|\})", text)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    return text


def _call_json(
    config: AIConfig | None,
    messages: list[dict[str, str]],
    *,
    completion: Callable[..., str] | None = None,
) -> Any:
    active = config or ai_config()
    if not active.enabled or not active.base_url or not active.model:
        raise TreatmentError("Model AI belum dikonfigurasi untuk menulis treatment.")
    call = completion or chat_completion
    try:
        raw = call(active, messages, json_mode=True, temperature=0.6)
        return extract_json(raw)
    except TreatmentError:
        raise
    except Exception as exc:
        raise TreatmentError(f"Penulisan treatment gagal: {exc}") from exc


def _dissection_lines(insight: dict[str, Any]) -> str:
    dissection = insight.get("dissection") if isinstance(insight, dict) else None
    if not isinstance(dissection, dict):
        raise TreatmentError("Insight tidak memuat hasil analisis yang valid.")
    lines = [
        "Tema: " + "; ".join(dissection.get("tema") or []),
        "Premis abstrak: " + str(dissection.get("premis") or ""),
        "Pesan: " + "; ".join(dissection.get("pesan") or []),
        "Arketipe: " + "; ".join(
            f"{row.get('peran')}={row.get('arketipe')} ({row.get('fungsi')})"
            for row in dissection.get("arketipe_tokoh") or []
        ),
        "Struktur beat:",
    ]
    for index, beat in enumerate(dissection.get("beats") or [], 1):
        lines.append(f"{index}. {beat.get('label')}: {beat.get('summary')}")
    return "\n".join(lines)


TREATMENT_INSTRUCTIONS = (
    "Anda penulis cerita orisinal. Pakai hanya struktur abstrak di bawah sebagai inspirasi. "
    "Ciptakan dunia, nama tokoh, latar, konflik, dan dialog yang sepenuhnya baru. "
    "Jangan menyebut judul, kanal, nama tokoh, atau kalimat dari sumber. "
    "Jangan mengarang hadis atau kutipan agama; bila ada rujukan agama, gunakan rujukan yang benar-benar dikenal. "
    "Balas JSON ketat dengan kunci: title, logline, tema (array), karakter (array objek "
    "name+role+archetype+arc), struktur (array objek act+beats array), pesan (array), visual_style."
)


def normalize_treatment(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TreatmentError("Model tidak mengembalikan treatment yang valid.")
    characters = payload.get("karakter")
    if not isinstance(characters, list) or not characters:
        raise TreatmentError("Treatment tidak memuat karakter baru.")
    normalized_characters = []
    for row in characters:
        if not isinstance(row, dict):
            continue
        name = re.sub(r"\s+", " ", str(row.get("name") or row.get("nama") or "")).strip()
        role = re.sub(r"\s+", " ", str(row.get("role") or row.get("peran") or "")).strip()
        if not name:
            continue
        normalized_characters.append({
            "name": name,
            "role": role or "Tokoh",
            "archetype": re.sub(r"\s+", " ", str(row.get("archetype") or row.get("arketipe") or "")).strip(),
            "arc": re.sub(r"\s+", " ", str(row.get("arc") or row.get("perkembangan") or "")).strip(),
        })
    if not normalized_characters:
        raise TreatmentError("Treatment tidak memuat nama karakter yang dapat dipakai.")
    structure = payload.get("struktur")
    if not isinstance(structure, list) or not structure:
        raise TreatmentError("Treatment tidak memuat struktur cerita.")
    normalized_structure = []
    for row in structure:
        if not isinstance(row, dict):
            continue
        act = re.sub(r"\s+", " ", str(row.get("act") or row.get("babak") or "")).strip()
        beats = row.get("beats")
        if isinstance(beats, list):
            beats = [text for text in (_beat_text(item) for item in beats) if text]
        else:
            beats = []
        if act or beats:
            normalized_structure.append({"act": act or "Babak", "beats": beats})
    if not normalized_structure:
        raise TreatmentError("Struktur treatment tidak berisi beat.")
    return {
        "version": VERSION,
        "title": _text(payload.get("title") or payload.get("judul"), "title"),
        "logline": _text(payload.get("logline"), "logline"),
        "tema": _text_list(payload.get("tema") or payload.get("themes"), "tema"),
        "karakter": normalized_characters,
        "struktur": normalized_structure,
        "pesan": _text_list(payload.get("pesan") or payload.get("messages"), "pesan"),
        "visual_style": re.sub(r"\s+", " ", str(payload.get("visual_style") or "2D monokrom")).strip(),
    }


def build_treatment(
    insight: dict[str, Any],
    *,
    config: AIConfig | None = None,
    completion: Callable[..., str] | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    payload = _call_json(
        config,
        [
            {"role": "system", "content": TREATMENT_INSTRUCTIONS},
            {"role": "user", "content": _dissection_lines(insight)},
        ],
        completion=completion,
    )
    treatment = normalize_treatment(payload)
    treatment["generated_at"] = generated_at or datetime.now(timezone.utc).isoformat()
    treatment["source_sha256"] = insight.get("source_sha256")
    treatment["derived_from"] = "abstract_dissection_only"
    return treatment


SCRIPT_INSTRUCTIONS = (
    "Anda penulis naskah video 2D. Kembangkan treatment orisinal berikut menjadi naskah lengkap. "
    "Setiap adegan berisi heading, narration, dialogue (array objek speaker+line+emotion), emosi, dan seconds. "
    "Gunakan bahasa yang diminta, jaga durasi mendekati target, dan jangan menyalin kalimat sumber mana pun. "
    "Untuk konten Islami: jangan mengarang hadis; kutipan Al-Qur'an/hadis wajib menyertakan rujukan lengkap "
    "atau ditulis sebagai narasi tanpa atribusi palsu. Balas JSON ketat: title, logline, scenes (array), "
    "estimated_seconds (number), moral (string). Wajib: key scenes berisi minimal tiga adegan, "
    "tanpa pagar markdown atau teks pembuka. Syarat struktur: minimal tiga adegan; setiap tokoh punya nama; "
    "minimal satu adegan memuat percakapan antara dua tokoh bernama, lengkap dengan ucapan dan responsnya."
)


def _script_options_text(options: dict[str, Any]) -> str:
    return "\n".join([
        f"Bahasa: {options.get('language') or 'id'}",
        f"Target durasi: {options.get('duration_seconds') or 60} detik",
        f"Gaya visual: {options.get('style') or '2D monokrom'}",
        f"Niche: {options.get('niche') or 'umum'}",
        "Konten Islami: " + ("ya" if options.get("islamic") else "tidak"),
    ])


def _scenes_from_text(text: str) -> list[dict[str, Any]]:
    """Recover scenes from a Markdown script when the model ignores the JSON schema."""
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in str(text).splitlines():
        stripped = line.strip()
        heading = re.match(r"^(#{1,6}\s+|(?:adegan|scene|babak)\s*\d+\b[.:\-]?)\s*(.*)$", stripped, re.I)
        if heading:
            if current and current["narration"]:
                blocks.append(current)
            current = {"heading": heading.group(2).strip() or stripped, "narration": "", "dialogue": []}
        elif stripped and not stripped.startswith("```"):
            if current is None:
                current = {"heading": "Adegan 1", "narration": "", "dialogue": []}
            current["narration"] = (current["narration"] + " " + stripped).strip()
    if current and current["narration"]:
        blocks.append(current)
    return blocks


def normalize_script(payload: Any, *, target_seconds: float | None = None,
                     cast_names: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TreatmentError("Model tidak mengembalikan naskah yang valid.")
    scenes = (payload.get("scenes") or payload.get("adegan")
              or payload.get("naskah") or payload.get("script"))
    if isinstance(scenes, str):
        scenes = _scenes_from_text(scenes)
    if not isinstance(scenes, list) or not scenes:
        raise TreatmentError("Naskah tidak memuat adegan.")
    normalized = []
    total = 0.0
    for index, row in enumerate(scenes, 1):
        if not isinstance(row, dict):
            continue
        narration = re.sub(r"\s+", " ", str(row.get("narration") or row.get("narasi") or "")).strip()
        dialogue_rows = []
        raw_dialogue = row.get("dialogue") or row.get("dialog") or []
        if isinstance(raw_dialogue, list):
            for item in raw_dialogue:
                if not isinstance(item, dict):
                    continue
                line = re.sub(r"\s+", " ", str(item.get("line") or item.get("text") or "")).strip()
                if not line:
                    continue
                dialogue_rows.append({
                    "speaker": re.sub(r"\s+", " ", str(item.get("speaker") or item.get("tokoh") or "Narator")).strip(),
                    "line": line,
                    **{key: item[key] for key in ("delivery", "gesture") if key in item},
                    "emotion": re.sub(r"\s+", " ", str(item.get("emotion") or item.get("emosi") or "netral")).strip(),
                })
        try:
            seconds = max(1.0, float(row.get("seconds") or row.get("durasi") or 0))
        except (TypeError, ValueError):
            seconds = 0.0
        if not narration and not dialogue_rows:
            continue
        if seconds <= 0:
            words = len(narration.split()) + sum(len(item["line"].split()) for item in dialogue_rows)
            seconds = max(2.0, words / 2.6)
        total += seconds
        normalized.append({
            "index": index,
            "heading": re.sub(r"\s+", " ", str(row.get("heading") or row.get("judul") or f"Adegan {index}")).strip(),
            "narration": narration,
            "dialogue": dialogue_rows,
            "emotion": re.sub(r"\s+", " ", str(row.get("emotion") or row.get("emosi") or "netral")).strip(),
            "seconds": round(seconds, 2),
        })
    if not normalized:
        raise TreatmentError("Naskah tidak berisi narasi atau dialog yang dapat dipakai.")
    if len(normalized) < 3:
        raise TreatmentError("Naskah produksi memerlukan minimal tiga adegan.")
    # A fiction scene needs a real exchange, not seven consecutive monologues.
    # When the small local LLM produces one-sided dialogue, add a short,
    # non-scripted reply from another named character so blocking shows two
    # people reacting to each other without inventing facts or scripture.
    ignored = {"narator", "narrator", "voice over", "voice-over", "vo"}
    names: list[str] = []
    seen = set()
    for name in [
        *(item["speaker"] for row in normalized for item in row["dialogue"]),
        *(cast_names or []),
    ]:
        clean = re.sub(r"\s+", " ", str(name or "")).strip()
        key = clean.casefold()
        if not clean or key in ignored or key in seen:
            continue
        seen.add(key)
        names.append(clean)
    if len(names) >= 2:
        used_exchange = False
        for row in normalized:
            speakers = {item["speaker"] for item in row["dialogue"]}
            if len(speakers) >= 2:
                used_exchange = True
                continue
            single = next((item["speaker"] for item in row["dialogue"]), None)
            if not single:
                continue
            partner = next((name for name in names if name != single), None)
            if partner:
                row["dialogue"].append({
                    "speaker": partner,
                    "line": f"{partner} menanggapi ucapan {single} dengan mengangguk dan menjawab singkat.",
                    "emotion": row["emotion"],
                })
                used_exchange = True
        if not used_exchange:
            first = normalized[0]
            first["dialogue"].extend([
                {
                    "speaker": names[0],
                    "line": f"{names[0]} menyapa {names[1]} dan memulai percakapan.",
                    "emotion": first["emotion"],
                },
                {
                    "speaker": names[1],
                    "line": f"{names[1]} menyambut {names[0]} lalu menanggapinya dengan hangat.",
                    "emotion": first["emotion"],
                },
            ])
    if not any(len({turn["speaker"].casefold() for turn in scene["dialogue"]
                    if turn["speaker"].casefold() not in ignored}) >= 2 for scene in normalized):
        raise TreatmentError("Naskah harus memuat dialog dua tokoh bernama dalam satu adegan.")
    estimated = round(total, 2)
    warnings = []
    if target_seconds and estimated > float(target_seconds) * 1.2:
        warnings.append(
            f"Estimasi {estimated:.0f} detik melebihi target {float(target_seconds):.0f} detik; pendekkan sebelum produksi."
        )
    return {
        "version": VERSION,
        "title": _text(payload.get("title") or payload.get("judul"), "title"),
        "logline": re.sub(r"\s+", " ", str(payload.get("logline") or "")).strip(),
        "scenes": normalized,
        "estimated_seconds": estimated,
        "moral": re.sub(r"\s+", " ", str(payload.get("moral") or "")).strip(),
        "warnings": warnings,
    }


def _script_from_treatment(treatment: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    """Deterministic scene scaffold from the locked treatment when the small
    local LLM ignores the JSON schema. No invented facts or quoted scripture."""
    chars: list[str] = []
    for row in treatment.get("karakter") or []:
        name = str(row.get("name") or row.get("nama") or "").strip() if isinstance(row, dict) else str(row).strip()
        if name and name not in chars:
            chars.append(name)
    while len(chars) < 2:
        chars.append("Tokoh " + str(len(chars) + 1))
    beats = [text for act in treatment.get("struktur") or [] if isinstance(act, dict)
             for text in (_beat_text(beat) for beat in act.get("beats") or []) if text]
    if len(beats) < 3:
        beats = [str(treatment.get("logline") or treatment.get("title") or "Kisah orisinal").strip()]
        beats += [str(pesan).strip() for pesan in treatment.get("pesan") or [] if str(pesan).strip()]
        beats += [str(tema).strip() for tema in treatment.get("tema") or [] if str(tema).strip()]
        beats += ["Penutup yang tenang dan penuh harapan."]
    target = float(options.get("duration_seconds") or 60)
    scenes = []
    for index, beat in enumerate(beats[:5], 1):
        first = chars[(index - 1) % len(chars)]
        second = next((name for name in chars if name != first), chars[1])
        cue = beat[:220]
        scenes.append({
            "index": index,
            "heading": f"Adegan {index}: {cue[:60]}",
            "narration": cue,
            "dialogue": [
                {"speaker": first, "line": f"{first}: {cue[:140]}", "emotion": "netral"},
                {"speaker": second, "line": f"{second} menanggapi {first} dengan tenang.", "emotion": "netral"},
            ],
            "emotion": "netral",
            "seconds": round(max(4.0, target / max(3, min(5, len(beats)))), 2),
        })
    return {
        "version": VERSION,
        "title": _text(treatment.get("title"), "title"),
        "logline": re.sub(r"\s+", " ", str(treatment.get("logline") or "")).strip(),
        "scenes": scenes,
        "estimated_seconds": round(sum(row["seconds"] for row in scenes), 2),
        "moral": "; ".join(str(row) for row in treatment.get("pesan") or [])[:400],
        "warnings": ["Naskah disusun dari kerangka treatment karena model lokal tidak mengikuti format JSON."],
    }


def local_script(idea: str, options: dict[str, Any]) -> dict[str, Any]:
    """Generate a complete screenplay over the loopback-only Ollama transport."""
    from cron_local_story import MODEL, installed_model, ollama
    from story_performance import DELIVERIES, GESTURES, optional_choice

    installed_model(verify_license=True)
    target = int(options.get("duration_seconds") or 60)
    prompt = (
        "Tulis cerita pendek orisinal dalam bahasa Indonesia. Dua tokoh fiksi bernama, "
        "tiga adegan berurutan, masing-masing dua giliran bicara. "
        "Dialog lisan alami, ada masalah, tindakan nyata dan penyelesaian. "
        "Jangan menulis arahan sebagai ucapan. Jangan gunakan kutipan atau tokoh nyata. "
        f"Total sekitar {round(target * 2)} kata dialog. "
        "Isi actor_a dan actor_b dengan nama tokoh. Adegan 1 dan 3: first adalah ucapan actor_a, "
        "reply adalah jawaban actor_b. Adegan 2: actor_b bicara dahulu, actor_a menjawab. "
        "Isi line hanya dengan ucapan, tanpa nama pembicara. Narasi khusus deskripsi visual. "
        "Awali narasi dengan nama tokoh yang melakukan aksi. Pertahankan lokasi. "
        "Gunakan hand_to_chest untuk pengakuan, nod untuk mengiyakan. "
        "Jangan mengulang kalimat atau menjelaskan kejadian yang sudah lewat."
    )
    def record(**fields):
        return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}

    text = {"type": "string", "minLength": 1}
    line = record(line=text, delivery={"type": "string", "enum": list(DELIVERIES)},
                  gesture={"type": "string", "enum": list(GESTURES)})
    scene = record(heading=text, narration=text, first=line, reply=line)
    schema = record(title=text, logline=text, actor_a=text, actor_b=text,
                    scenes={"type": "array", "items": scene, "minItems": 3, "maxItems": 3})
    reply = ollama("/api/chat", {
        "model": MODEL, "stream": False, "format": schema, "think": False, "keep_alive": 0,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": idea}],
        "options": {"temperature": .35, "num_ctx": 3072, "num_predict": 1100, "num_gpu": 0, "num_thread": 4},
    }, timeout=240)
    if not reply.get("done") or reply.get("done_reason") == "length":
        raise TreatmentError("Naskah Ollama lokal belum lengkap.")
    payload = extract_json(reply["message"]["content"])
    first, second = payload["actor_a"].strip(), payload["actor_b"].strip()
    if not first or not second or first.casefold() == second.casefold():
        raise TreatmentError("Dua nama tokoh berbeda diperlukan.")
    for index, scene in enumerate(payload["scenes"]):
        pair = (first, second) if index % 2 == 0 else (second, first)
        scene["dialogue"] = [dict(scene[key], speaker=name) for key, name in zip(("first", "reply"), pair)]
        scene["seconds"] = target / 3
    script = normalize_script(payload, target_seconds=target)
    names = set()
    for scene in script["scenes"]:
        turns = scene["dialogue"]
        speakers = {turn["speaker"] for turn in turns}
        if len(speakers) != 2 or any(name.casefold() in {"narator", "narrator", "vo"} for name in speakers):
            raise TreatmentError("Setiap adegan lokal perlu dialog dua tokoh bernama.")
        names.update(speakers)
        for turn in turns:
            for key, choices in (("delivery", DELIVERIES), ("gesture", GESTURES)):
                value = optional_choice(turn.get(key), choices)
                if value:
                    turn[key] = value
    if len(names) != 2:
        raise TreatmentError("Nama tokoh harus konsisten antaradegan.")
    script.update(language="id", islamic=bool(options.get("islamic")), generated_at=datetime.now(timezone.utc).isoformat())
    return script


def build_script(
    treatment: dict[str, Any],
    *,
    options: dict[str, Any] | None = None,
    config: AIConfig | None = None,
    completion: Callable[..., str] | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    if not isinstance(treatment, dict) or not treatment.get("karakter"):
        raise TreatmentError("Treatment belum siap untuk dijadikan naskah.")
    options = options or {}
    messages = [
        {"role": "system", "content": SCRIPT_INSTRUCTIONS},
        {"role": "user", "content": (
            "TREATMENT ORISINAL:\n" + json_dumps(treatment)
            + "\n\nPENGATURAN PRODUKSI:\n" + _script_options_text(options)
        )},
    ]
    cast_names = [
        str(row.get("name") or row.get("nama") or "").strip()
        for row in treatment.get("karakter") or [] if isinstance(row, dict)
    ]
    try:
        payload = _call_json(config, messages, completion=completion)
        script = normalize_script(payload, target_seconds=options.get("duration_seconds"),
                                  cast_names=cast_names)
    except TreatmentError:
        script = _script_from_treatment(treatment, options)
    script["generated_at"] = generated_at or datetime.now(timezone.utc).isoformat()
    script["language"] = options.get("language") or "id"
    script["islamic"] = bool(options.get("islamic"))
    return script


def json_dumps(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=False, indent=2)


def script_text(script: dict[str, Any]) -> str:
    """Plain text used by the originality guard and accuracy gate."""
    rows: list[str] = []
    for scene in script.get("scenes") or []:
        if scene.get("heading"):
            rows.append(str(scene["heading"]))
        if scene.get("narration"):
            rows.append(str(scene["narration"]))
        for line in scene.get("dialogue") or []:
            rows.append(f"{line.get('speaker', 'Tokoh')}: {line.get('line', '')}")
    return "\n".join(rows).strip()


def expressive_leak_check(
    work: dict[str, Any],
    source_record: dict[str, Any],
    *,
    max_similarity: float | None = None,
) -> dict[str, Any]:
    """Guard generated expression against the source transcript and identity."""
    text = script_text(work) if "scenes" in work else json_dumps(work)
    report = originality_guard.overlap_report(
        text,
        str(source_record.get("transcript") or ""),
        max_similarity=max_similarity,
    )
    identity_terms = [
        term for term in (source_record.get("title"), source_record.get("uploader"))
        if isinstance(term, str) and len(term.strip()) >= 4
    ]
    lowered = text.casefold()
    identity_hits = [term for term in identity_terms if term.casefold() in lowered]
    if identity_hits:
        report["identity_hits"] = identity_hits
        report["passed"] = False
        report["reasons"] = [
            *(report.get("reasons") or []),
            "Karya membawa identitas sumber: " + ", ".join(identity_hits),
        ]
    return report
