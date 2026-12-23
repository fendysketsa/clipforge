"""Turn an abstract source insight into an original treatment and script.

The prompt receives only the dissection (theme, premise, beats, archetypes,
message) - never the source title, channel, transcript, or character names -
so the new work is built from an original Character Bible rather than copied
expression.
"""
from __future__ import annotations

from datetime import datetime, timezone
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
            beats = [re.sub(r"\s+", " ", str(item)).strip() for item in beats if str(item).strip()]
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
    "estimated_seconds (number), moral (string)."
)


def _script_options_text(options: dict[str, Any]) -> str:
    return "\n".join([
        f"Bahasa: {options.get('language') or 'id'}",
        f"Target durasi: {options.get('duration_seconds') or 60} detik",
        f"Gaya visual: {options.get('style') or '2D monokrom'}",
        f"Niche: {options.get('niche') or 'umum'}",
        "Konten Islami: " + ("ya" if options.get("islamic") else "tidak"),
    ])


def normalize_script(payload: Any, *, target_seconds: float | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TreatmentError("Model tidak mengembalikan naskah yang valid.")
    scenes = payload.get("scenes")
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
    payload = _call_json(
        config,
        [
            {"role": "system", "content": SCRIPT_INSTRUCTIONS},
            {
                "role": "user",
                "content": (
                    "TREATMENT ORISINAL:\n"
                    + json_dumps(treatment)
                    + "\n\nPENGATURAN PRODUKSI:\n"
                    + _script_options_text(options)
                ),
            },
        ],
        completion=completion,
    )
    script = normalize_script(payload, target_seconds=options.get("duration_seconds"))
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
