"""Real production stages for Studio Inspirasi after the accuracy gate.

The stages reuse the existing ClipForge authorities instead of inventing new
renderers or validators:

* ``story_bible``  - ``facebook_story_bible`` builds a validated bible.
* ``storyboard``   - shot plan checked by ``facebook_story_bible``,
  ``facebook_continuity`` and ``facebook_timeline``.
* ``production_2d``- ``scripted_story_2d.render`` renders the local 2D film.
* ``qc``           - ``cinematic_media_qc`` for visual/audio integrity, the
  continuity manifest for story continuity, and the optional local visual
  quality model when the operator enables it.
* ``packaging``    - title, description, hashtags and subtitles from the script.
* ``upload_queue`` - a Private-only durable queue with a human-review hold for
  Islamic content (see ``inspiration_publication``).

Nothing here is a mock: when a runtime dependency (renderer, voice, local
visual model) is missing, the stage fails with an explicit message instead of
returning a fabricated result.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Any, Callable

VERSION = 1

FRAMINGS = ("wide", "two_shot", "medium", "close", "reaction")
CAMERA_MOVES = ("hold", "push_in", "pull_out", "pan_left", "pan_right")

_LOCATION_HINTS = (
    ("rumah", ("rumah", "teras", "kamar", "dapur", "ruang")),
    ("sekolah", ("sekolah", "kelas", "perpustakaan", "madrasah", "pesantren")),
    ("warung", ("warung", "kantin", "kedai", "pasar", "toko")),
    ("kantor", ("kantor", "kerja", "meja", "studio")),
    ("jalan", ("jalan", "trotoar", "lapangan", "masjid", "halaman")),
)
_TIME_HINTS = (
    ("malam", ("malam", "senja", "gelap", "lampu")),
    ("sore", ("sore", "petang", "senja")),
    ("pagi", ("pagi", "subuh", "fajar")),
)
_PROP_HINTS = ("buku", "telepon", "uang", "cangkir", "kotak", "sapu", "papan", "lampu", "kartu")


class ProductionError(RuntimeError):
    """A production stage cannot continue for a real, explainable reason."""


def _clean(value: Any, limit: int = 2000) -> str:
    return " ".join(str(value or "").split())[:limit]


def _unique(rows: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for row in rows:
        key = row.casefold()
        if not row or key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _file_sha256(path: Path) -> str:
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _write_json(path: Path, payload: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().casefold()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _scene_text(scene: dict[str, Any]) -> str:
    parts = [scene.get("heading"), scene.get("narration"), scene.get("emotion")]
    for turn in scene.get("dialogue") or []:
        parts.extend((turn.get("speaker"), turn.get("line")))
    return _clean(" ".join(str(part) for part in parts if part), 4000)


def _place_and_time(scene: dict[str, Any]) -> tuple[str, str]:
    text = _scene_text(scene).casefold()
    place = next((label for label, words in _LOCATION_HINTS if any(word in text for word in words)), "")
    if not place:
        place = "Ruang utama cerita"
    label = f"Latar {place} tokoh utama"
    clock = next((label for label, words in _TIME_HINTS if any(word in text for word in words)), "siang")
    return label[:300], clock


def _scene_prop(scene: dict[str, Any]) -> str:
    text = _scene_text(scene).casefold()
    for prop in _PROP_HINTS:
        if re.search(r"\b" + re.escape(prop) + r"\b", text):
            return prop
    return "none"


def _stage_tags(scene: dict[str, Any]) -> tuple[str, str, str]:
    place, clock = _place_and_time(scene)
    lowered = place.casefold()
    set_key = next((key for key, _ in _LOCATION_HINTS if key in lowered), "home")
    time_key = {"pagi": "dawn", "sore": "dusk", "malam": "night"}.get(clock, "day")
    setting = {"sekolah": "school", "warung": "canteen", "kantor": "office", "jalan": "street"}
    return setting.get(set_key, "home"), time_key, _scene_prop(scene)


def _genre_for(options: dict[str, Any]) -> str:
    niche = _clean(options.get("niche"), 80).casefold()
    if "horor" in niche or "horror" in niche:
        return "horror"
    if "anak" in niche or "children" in niche:
        return "children"
    if "edukasi" in niche or "education" in niche:
        return "education"
    if "islami" in niche or "motivasi" in niche or "motivation" in niche:
        return "motivation"
    return "drama"


# --------------------------------------------------------------------------
# Story Bible
# --------------------------------------------------------------------------


def _bible_characters(treatment: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in treatment.get("karakter") or []:
        if not isinstance(row, dict):
            continue
        name = _clean(row.get("name"), 80)
        if not name or any(existing["name"].casefold() == name.casefold() for existing in rows):
            continue
        appearance = _clean(
            " ".join(str(row.get(key) or "") for key in ("role", "archetype", "arc")),
            800,
        ) or f"Tokoh orisinal bernama {name}."
        rows.append({"name": name, "appearance": appearance})
        if len(rows) == 4:
            break
    if not rows:
        raise ProductionError("Treatment tidak memuat karakter yang bisa dipakai untuk Story Bible.")
    return [
        {"id": f"CHAR_{index:03}", "name": row["name"], "gender": None,
         "voice": None, "appearance": row["appearance"]}
        for index, row in enumerate(rows, 1)
    ]


def _story_scenes(script: dict[str, Any]) -> list[dict[str, Any]]:
    scenes = [scene for scene in script.get("scenes") or [] if isinstance(scene, dict)]
    if not scenes:
        raise ProductionError("Naskah tidak memuat adegan untuk diproduksi.")
    rows = []
    for index, scene in enumerate(scenes, 1):
        place, clock = _place_and_time(scene)
        rows.append({
            "scene_id": f"SC{index:03}",
            "index": index,
            "title": _clean(scene.get("heading") or f"Adegan {index}", 120),
            "narration": _clean(scene.get("narration"), 5000),
            "emotion": _clean(scene.get("emotion") or "netral", 80),
            "seconds": max(1.0, float(scene.get("seconds") or 1.0)),
            "place": place,
            "time_of_day": clock,
            "dialogue": [
                {"speaker": _clean(turn.get("speaker") or "Narator", 48),
                 "line": _clean(turn.get("line"), 900),
                 "emotion": _clean(turn.get("emotion") or "netral", 40)}
                for turn in scene.get("dialogue") or []
                if isinstance(turn, dict) and _clean(turn.get("line"))
            ],
        })
    return rows


def _plan_for_bible(
    script: dict[str, Any],
    treatment: dict[str, Any],
    options: dict[str, Any],
    scenes: list[dict[str, Any]],
) -> dict[str, Any]:
    characters = _bible_characters(treatment)
    props = _unique([_scene_prop(scene) for scene in script.get("scenes") or [] if isinstance(scene, dict)])
    props = [prop for prop in props if prop != "none"]
    art = _clean(options.get("style") or treatment.get("visual_style") or "Ilustrasi 2D orisinal", 800)
    arcs = [beat for act in treatment.get("struktur") or [] if isinstance(act, dict)
            for beat in act.get("beats") or [] if _clean(beat)]
    moral = _clean(script.get("moral") or "; ".join(treatment.get("pesan") or []), 400)
    logline = _clean(script.get("logline") or treatment.get("logline"), 400)
    return {
        "title": _clean(script.get("title") or treatment.get("title"), 240),
        "custom_topic": _clean(script.get("logline"), 240),
        "editorial": {
            "premise": logline or _clean(treatment.get("title"), 240) or "Kisah orisinal",
            "genre": _genre_for(options),
            "audience": "Penonton umum cerita inspiratif",
        },
        "story": {
            "style": _clean(options.get("style") or "2d", 80),
            "visual_scene": {"mood": _clean(scenes[0]["emotion"], 80), "time_of_day": "day"},
        },
        "production": {
            "characters": [
                {**row, "appearance": row["appearance"]}
                for row in characters
            ],
            "location_bible": scenes[0]["place"],
            "art_bible": art,
            "meaning": moral or "Kebaikan kecil yang tumbuh menjadi harapan.",
            "props": props,
            "narrative": {
                "opening_clue": _clean(scenes[0]["narration"], 300),
                "dramatic_question": logline or "Akankah tokoh utama menemukan jalan keluar?",
                "reveal": _clean(scenes[-2]["narration"] if len(scenes) > 1 else scenes[-1]["narration"], 300),
                "meaningful_payoff": _clean(scenes[-1]["narration"], 300),
                "ending_echo": moral,
            },
            "scenes": [
                {
                    "scene_id": scene["scene_id"],
                    "narration": scene["narration"] or scene["title"],
                    "place": scene["place"],
                    "time_of_day": scene["time_of_day"],
                    "participants": [],
                    "dialogue_turns": [],
                    "shots": [],
                }
                for scene in scenes
            ],
        },
        "stages": [{"text": beat} for beat in arcs],
    }


def build_story_bible(
    script: dict[str, Any],
    treatment: dict[str, Any],
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    import facebook_story_bible

    options = options or {}
    scenes = _story_scenes(script)
    plan = _plan_for_bible(script, treatment, options, scenes)
    try:
        bible = facebook_story_bible.from_plan(plan)
        manifest = facebook_story_bible.manifest(bible)
    except ValueError as exc:
        raise ProductionError(f"Story Bible tidak dapat dibangun: {exc}") from exc
    return {
        "version": VERSION,
        "bible": bible,
        "manifest": manifest,
        "characters": [{"id": row["id"], "name": row["name"]} for row in bible["characters"]],
        "locations": bible["locations"],
        "source_digest": _digest(script),
        "generated_at": _now(),
    }


def _resolve_bible(payload: dict[str, Any]) -> dict[str, Any]:
    import facebook_story_bible

    if isinstance(payload.get("bible"), dict):
        return facebook_story_bible.validate(payload["bible"])
    if isinstance(payload.get("manifest"), dict):
        return facebook_story_bible.restore(payload["manifest"])
    raise ProductionError("Checkpoint Story Bible tidak berisi bible yang valid.")


# --------------------------------------------------------------------------
# Storyboard and shot plan
# --------------------------------------------------------------------------


def _character_id(bible: dict[str, Any], speaker: str) -> str:
    from facebook_screenplay import NARRATOR

    name = _clean(speaker, 48).casefold()
    if name in {"narator", "narrator", "voice over", "voice-over", "vo"}:
        return NARRATOR
    for row in bible.get("characters") or []:
        if row["name"].casefold() == name:
            return row["id"]
    return NARRATOR


def _scene_turns(scene: dict[str, Any], bible: dict[str, Any]) -> list[dict[str, Any]]:
    turns = []
    for turn in scene.get("dialogue") or []:
        turns.append({
            "speaker": _character_id(bible, turn.get("speaker") or ""),
            "text": _clean(turn.get("line"), 900),
        })
    return [turn for turn in turns if turn["text"]]


def _shots_for_scene(
    scene: dict[str, Any], bible: dict[str, Any], *, offset: float = 0.0,
) -> list[dict[str, Any]]:
    character_ids = [row["id"] for row in bible.get("characters") or []]
    turns = _scene_turns(scene, bible)
    speaking = _unique([turn["speaker"] for turn in turns if turn["speaker"] in character_ids])
    visible_cast = speaking or character_ids[:2]
    positions = {actor: ("left", "center", "right")[index % 3] for index, actor in enumerate(visible_cast)}
    count = max(1, min(4, math.ceil(float(scene["seconds"]) / 6.0)))
    span = float(scene["seconds"]) / count
    shots = []
    for index in range(count):
        start = round(offset + index * span, 3)
        end = (round(offset + float(scene["seconds"]), 3) if index == count - 1
               else round(offset + (index + 1) * span, 3))
        chunk = turns[index::count] or turns
        visible = _unique([turn["speaker"] for turn in chunk if turn["speaker"] in character_ids])
        if not visible:
            visible = visible_cast if index == 0 else []
        moment = _clean(
            " ".join(turn["text"] for turn in chunk)
            or scene["narration"]
            or scene["title"],
            600,
        )
        shots.append({
            "shot_id": f"{scene['scene_id']}-SH{index + 1:02}",
            "scene_id": scene["scene_id"],
            "start": start,
            "end": end,
            "duration": round(end - start, 3),
            "framing": FRAMINGS[0] if index == 0 else FRAMINGS[min(index + 1, len(FRAMINGS) - 1)],
            "angle": "eye_level",
            "camera": "hold" if index == 0 else CAMERA_MOVES[1 + (index % (len(CAMERA_MOVES) - 1))],
            "characters": visible,
            "blocking": [
                {"character": actor, "position": positions.get(actor, "center"), "action": "berdiri"}
                for actor in visible
            ],
            "visible_moment": moment,
            "performance": {
                "action": "berbicara" if visible else "mengamati",
                "emotion": scene["emotion"],
                "initial_pose": "berdiri tenang",
                "final_pose": "menghadap depan",
                "lighting": "cahaya lembut sesuai waktu cerita",
            },
        })
    return shots


def _contract_for(
    script: dict[str, Any],
    bible: dict[str, Any],
    scenes: list[dict[str, Any]],
    shots_by_scene: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    contract_scenes = []
    for scene in scenes:
        shots = shots_by_scene.get(scene["scene_id"]) or []
        contract_scenes.append({
            "scene_id": scene["scene_id"],
            "place": scene["place"],
            "time_of_day": scene["time_of_day"],
            "end_state": _clean(scene["narration"] or scene["title"], 800),
            "participants": _unique([actor for shot in shots for actor in shot["characters"]]),
            "dialogue_turns": _scene_turns(scene, bible),
            "shots": shots,
        })
    return {
        "characters": [
            {"id": row["id"], "name": row["name"], "gender": row["gender"],
             "voice": row["voice"], "appearance": row["visual_identity"]}
            for row in bible["characters"]
        ],
        "location_bible": scenes[0]["place"],
        "props": _unique([_scene_prop(scene) for scene in script.get("scenes") or [] if isinstance(scene, dict)]),
        "scenes": contract_scenes,
    }


def _timeline(shots: list[dict[str, Any]], actors: list[str]) -> dict[str, Any]:
    import facebook_timeline as timeline

    duration = round(max((shot["end"] for shot in shots), default=0.0), 3)
    if duration <= 0:
        raise ProductionError("Storyboard tidak punya durasi shot.")
    value = timeline.create(fps=30, duration=duration, actors=actors)
    camera = timeline.add_track(value, "camera")
    for shot in shots:
        timeline.add_event(value, camera["id"], shot["start"], shot["end"], "frame",
                           payload={"shot": shot["shot_id"]})
    for actor in actors:
        track = timeline.add_track(value, "character", actor=actor)
        for shot in shots:
            if actor in shot["characters"]:
                timeline.add_event(value, track["id"], shot["start"], shot["end"], "perform",
                                   payload={"shot": shot["shot_id"]})
    return timeline.validate(value)


def build_storyboard(
    script: dict[str, Any],
    story_bible: dict[str, Any],
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    import facebook_continuity
    import facebook_story_bible
    import facebook_timeline

    bible = _resolve_bible(story_bible or {})
    scenes = _story_scenes(script)
    shots_by_scene: dict[str, list[dict[str, Any]]] = {}
    cursor = 0.0
    for scene in scenes:
        shots_by_scene[scene["scene_id"]] = _shots_for_scene(scene, bible, offset=cursor)
        cursor = round(cursor + float(scene["seconds"]), 3)
    shots = [shot for scene in scenes for shot in shots_by_scene[scene["scene_id"]]]
    contract = _contract_for(script, bible, scenes, shots_by_scene)
    try:
        facebook_story_bible.validate_against_shots(bible, contract)
        records = facebook_continuity.validate_contract(contract)
        continuity_manifest = facebook_continuity.manifest(records)
        timeline = _timeline(shots, [row["id"] for row in bible["characters"]])
        timeline_manifest = facebook_timeline.manifest(timeline)
    except ValueError as exc:
        raise ProductionError(f"Storyboard tidak konsisten: {exc}") from exc
    return {
        "version": VERSION,
        "contract": contract,
        "shots": shots,
        "shot_count": len(shots),
        "total_seconds": round(sum(shot["duration"] for shot in shots), 3),
        "continuity": continuity_manifest,
        "timeline": timeline_manifest,
        "source_digest": _digest(script),
        "generated_at": _now(),
    }


# --------------------------------------------------------------------------
# 2D production
# --------------------------------------------------------------------------


def _check_spoken_text(script):
    # Also check persisted scripts created before beat normalization existed.
    for scene in script.get("scenes") or []:
        lines = [scene.get("narration"), *(turn.get("line") for turn in scene.get("dialogue") or [])]
        if any(line and (not isinstance(line, str) or re.search(r"""\{\s*['"]?\w+['"]?\s*:""", line))
               for line in lines):
            raise ProductionError("Dialog berisi data teknis adegan. Ulangi tahap Naskah baru.")


def production_script_text(script: dict[str, Any], story_bible: dict[str, Any] | None = None) -> str:
    """Format the studio script as the directed Markdown the 2D renderer reads."""
    scenes = [scene for scene in script.get("scenes") or [] if isinstance(scene, dict)]
    if len(scenes) < 3:
        raise ProductionError(
            "Naskah produksi memerlukan minimal tiga adegan. Jalankan ulang tahap naskah "
            "agar cerita tidak dipotong atau dipaksa memanggil model tambahan."
        )
    _check_spoken_text(script)
    gender_by_name: dict[str, str] = {}
    try:
        bible = _resolve_bible(story_bible or {})
        gender_by_name = {row["name"].casefold(): row.get("gender") or "neutral"
                          for row in bible.get("characters") or []}
    except ProductionError:
        bible = {}
    title = _clean(script.get("title"), 100) or "Karya Inspirasi"
    blocks = [f"JUDUL: {title}"]
    for index, scene in enumerate(scenes, 1):
        set_key, time_key, prop = _stage_tags(scene)
        heading = _clean(scene.get("heading") or f"Adegan {index}", 120)
        narration = _clean(scene.get("narration"), 5000)
        visual = _clean(
            f"{heading}. {narration[:400]}", 900,
        )
        turns = []
        speakers = []
        for turn in scene.get("dialogue") or []:
            if not isinstance(turn, dict):
                continue
            line = _clean(turn.get("line"), 900)
            speaker = _clean(turn.get("speaker") or "Narator", 48)
            if not line:
                continue
            if speaker.casefold() not in {"narator", "narrator", "voice over", "voice-over", "vo"}:
                speakers.append(speaker)
            turns.append({
                "speaker": speaker,
                "gender": gender_by_name.get(speaker.casefold(), "neutral"),
                "text": line,
                **{key: turn[key] for key in ("gesture", "delivery") if key in turn},
            })
        named = list(dict.fromkeys(speakers))
        # Keep blocking and action tags aligned with the 2D stage parser.
        moves = ("pan_right", "push_in", "drift_up", "pan_left", "pull_out")
        move = moves[(index - 1) % len(moves)]
        action = ""
        if len(named) == 2 and prop == "none" and re.search(r"\b(berjalan|melangkah|menyusuri)\b", visual, re.I):
            action = "walk_together"
        if len(named) == 2 and prop != "none":
            action = next((key for key, verb in (("give", "menyerahkan"), ("pick_up", "mengambil"),
                                                 ("put_down", "meletakkan")) if verb in narration.casefold()), "")
        actor = next((name for name in named if narration.casefold().startswith(name.casefold()+" ")), "")
        if action and action != "walk_together" and not actor:
            action = ""
        cast = ", ".join(named[:4])
        direction = (
            f"set={set_key}; time={time_key}; move={move}; action={action}; actor={actor}; "
            f"tokoh={cast or 'tokoh utama'}; blocking=dua tokoh saling menghadapi. "
            f"{_clean(scene.get('emotion'), 80)}"
        )
        blocks.append("\n".join((
            f"### ADEGAN {index} — {heading}",
            f"VISUAL: {visual}",
            f"ARAHAN SUTRADARA: {direction}",
            f"PROPERTI ADEGAN: prop={prop}",
            f"NARASI: {narration}",
            "DIALOG JSON: " + json.dumps(turns, ensure_ascii=False, separators=(",", ":")),
            "TEKS LAYAR: ",
        )))
    return "\n\n".join(blocks).strip() + "\n"


def _default_renderer(*args: Any, **kwargs: Any):
    from scripted_story_2d import render

    return render(*args, **kwargs)


def _render_ai_config():
    from llm import AIConfig

    # The script is already fully directed (>= 3 scenes), so the renderer must
    # not expand it through a model. A disabled config makes any accidental
    # model call fail loudly instead of silently using a provider.
    return AIConfig(enabled=False, base_url="", model="")


def render_2d(
    project: dict[str, Any],
    context: dict[str, Any],
    *,
    project_dir: Path,
    renderer: Callable[..., Any] | None = None,
    ai_config: Any = None,
    progress: Callable[[int, str, str], None] | None = None,
) -> dict[str, Any]:
    script = context.get("script") or {}
    text = production_script_text(script, context.get("story_bible"))
    from long_animate import _scene_sections

    sections = _scene_sections(text)
    if len(sections) < 3:
        raise ProductionError("Naskah produksi tidak terbaca sebagai minimal tiga adegan oleh renderer 2D.")
    root = Path(project_dir) / "production"
    root.mkdir(parents=True, exist_ok=True)
    options = project.get("options") or {}
    render = renderer or _default_renderer
    try:
        output, sidecar = render(
            text,
            root,
            ai_config or _render_ai_config(),
            video_quality=_clean(options.get("video_quality") or "high", 20),
            required_hashtags=_hashtags(script, options),
            burn_subtitles=bool(options.get("burn_subtitles", True)),
            progress=progress or (lambda *_: None),
            output_fps=30,
            offline_voice=bool(options.get("local_idea")),
        )
    except ProductionError:
        raise
    except Exception as exc:
        raise ProductionError(f"Render 2D gagal: {exc}") from exc
    video = Path(output)
    if not video.is_file() or video.stat().st_size <= 0:
        raise ProductionError("Renderer 2D tidak menghasilkan file video yang dapat dipakai.")
    sidecar_path = video.with_suffix(".json")
    subtitle_path = video.with_suffix(".srt")
    try:
        relative = video.resolve().relative_to(Path(project_dir).resolve()).as_posix()
    except ValueError as exc:
        raise ProductionError("Hasil render berada di luar folder project inspirasi.") from exc
    return {
        "version": VERSION,
        "video_path": relative,
        "sidecar_path": sidecar_path.relative_to(project_dir).as_posix() if sidecar_path.is_file() else "",
        "subtitle_path": subtitle_path.relative_to(project_dir).as_posix() if subtitle_path.is_file() else "",
        "video_sha256": _file_sha256(video),
        "duration_seconds": sidecar.get("duration") if isinstance(sidecar, dict) else None,
        "title": _clean((sidecar or {}).get("title") if isinstance(sidecar, dict) else script.get("title"), 200),
        "aspect_ratio": (sidecar or {}).get("aspect_ratio") if isinstance(sidecar, dict) else "",
        "render_engine": (sidecar or {}).get("video_generation", {}).get("engine") if isinstance(sidecar, dict) else "",
        "generated_at": _now(),
    }


# --------------------------------------------------------------------------
# QC
# --------------------------------------------------------------------------


def _subtitle_issue(path: Path, duration: float) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "Subtitle hasil render tidak ditemukan."
    stamps = re.findall(r"(\d\d):(\d\d):(\d\d),(\d{3}) --> (\d\d):(\d\d):(\d\d),(\d{3})", text)
    if not stamps:
        return "Subtitle tidak memuat timing SRT yang valid."
    previous_end = 0.0
    for values in stamps:
        values = [int(value) for value in values]
        start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
        end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
        if end <= start or start < previous_end - 0.1 or (duration and end > duration + 0.5):
            return "Subtitle memiliki timing tumpang tindih atau di luar durasi video."
        previous_end = end
    return ""


def run_qc(
    project: dict[str, Any],
    context: dict[str, Any],
    *,
    project_dir: Path,
    master_inspector: Callable[..., dict[str, Any]] | None = None,
    visual_review: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _check_spoken_text(context.get("script") or {})
    production = context.get("production_2d") or {}
    video = Path(project_dir) / str(production.get("video_path") or "")
    if not video.is_file():
        raise ProductionError("File video produksi tidak ditemukan; jalankan ulang tahap produksi 2D.")
    sidecar = {}
    if production.get("sidecar_path"):
        try:
            sidecar = json.loads((Path(project_dir) / production["sidecar_path"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sidecar = {}
    from cinematic_media_qc import inspect_master, probe

    info = probe(video)
    stream = next((row for row in info.get("streams") or [] if row.get("codec_type") == "video"), None)
    if not stream:
        raise ProductionError("Hasil render tidak memiliki stream video.")
    fps = 30
    size = (int(stream["width"]), int(stream["height"]))
    final_qc = sidecar.get("final_qc") if isinstance(sidecar.get("final_qc"), dict) else {}
    expected_frames = int(final_qc.get("decoded_frames") or 0)
    if not expected_frames:
        expected_frames = round(float(stream.get("duration") or 0) * fps)
    if expected_frames <= 0:
        raise ProductionError("Durasi video produksi tidak terbaca untuk QC.")
    inspector = master_inspector or inspect_master
    try:
        master = inspector(
            video, expected_frames=expected_frames, size=size, expected_fps=fps,
            film_delivery=True, check_motion=True,
        )
    except Exception as exc:
        raise ProductionError(f"QC visual/audio tidak dapat dijalankan: {exc}") from exc

    continuity = {"passed": True, "detail": "Tidak ada storyboard untuk diperiksa."}
    storyboard = context.get("storyboard") or {}
    contract = storyboard.get("contract")
    if isinstance(contract, dict):
        import facebook_continuity

        try:
            records = facebook_continuity.validate_contract(contract)
            continuity = {"passed": True, "records": len(records)}
        except ValueError as exc:
            continuity = {"passed": False, "detail": str(exc)}

    duration = float(master.get("video_seconds") or 0)
    subtitle_path = video.with_suffix(".srt")
    subtitle_issue = _subtitle_issue(subtitle_path, duration)
    subtitle = {"passed": not subtitle_issue, "detail": subtitle_issue or "Timing subtitle valid.",
                "path": subtitle_path.name if subtitle_path.is_file() else ""}
    audio = {
        "passed": master.get("passed", False),
        "av_difference_seconds": master.get("av_difference_seconds"),
        "peak_dbfs": master.get("audio_peak_dbfs"),
        "sample_rate": master.get("audio_sample_rate"),
        "channels": master.get("audio_channels"),
    }

    visual_quality: dict[str, Any] = {"checked": False, "detail": "Pemeriksaan model visual tidak diaktifkan."}
    if _env_bool("INSPIRATION_VISUAL_QC") and not (project.get("options") or {}).get("local_idea"):
        from facebook_visual_quality import VisualInspectionUnavailable, VisualQualityRejected, review

        try:
            result = (visual_review or review)(
                video, {"project_id": project.get("id"), "title": production.get("title") or ""}, moving=True,
            )
            visual_quality = {"checked": True, "passed": True, "decision": result.get("result", {}).get("decision")
                              if isinstance(result, dict) else "PASS"}
        except VisualQualityRejected as exc:
            visual_quality = {"checked": True, "passed": False, "detail": f"Kualitas visual ditolak: {exc}"}
        except VisualInspectionUnavailable as exc:
            raise ProductionError(f"Model pemeriksa visual tidak tersedia: {exc}") from exc
        except Exception as exc:
            raise ProductionError(f"Pemeriksaan visual gagal: {exc}") from exc

    issues = list(master.get("issues") or [])
    if not continuity["passed"]:
        issues.append(f"Kesinambungan cerita: {continuity.get('detail')}")
    if not subtitle["passed"]:
        issues.append(subtitle["detail"])
    if visual_quality.get("checked") and not visual_quality.get("passed"):
        issues.append(str(visual_quality.get("detail") or "Kualitas visual ditolak."))
    passed = bool(master.get("passed")) and bool(continuity["passed"]) and bool(subtitle["passed"]) \
        and (not visual_quality.get("checked") or bool(visual_quality.get("passed")))
    report = {
        "version": VERSION,
        "passed": passed,
        "issues": issues,
        "checks": {"visual_audio": master, "continuity": continuity, "subtitle": subtitle,
                   "audio": audio, "visual_quality": visual_quality},
        "video_path": production.get("video_path"),
        "video_sha256": production.get("video_sha256"),
        "generated_at": _now(),
    }
    _write_json(Path(project_dir) / "qc" / "report.json", report)
    if not passed:
        raise ProductionError("QC produksi gagal: " + (", ".join(issues) or "pemeriksaan tidak lolos."))
    return report


# --------------------------------------------------------------------------
# Packaging
# --------------------------------------------------------------------------


def _hashtags(script: dict[str, Any], options: dict[str, Any]) -> list[str]:
    rows = [
        "kisahinspiratif",
        _clean(options.get("niche"), 40).replace(" ", ""),
        "ceritaorisinal",
        "animasi2d",
    ]
    if options.get("islamic"):
        rows.append("islami")
    for theme in script.get("themes") or []:
        rows.append(re.sub(r"[^0-9a-zA-Z]+", "", str(theme))[:40])
    return [row for row in _unique([row.casefold() for row in rows if row])][:10]


def _srt_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, rest = divmod(rest, 60)
    whole = int(rest)
    millis = int(round((rest - whole) * 1000))
    if millis == 1000:
        whole, millis = whole + 1, 0
    return f"{int(hours):02}:{int(minutes):02}:{whole:02},{millis:03}"


def build_subtitles(script: dict[str, Any]) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    cursor = 0.0
    for scene in script.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        seconds = max(1.0, float(scene.get("seconds") or 1.0))
        units: list[str] = []
        narration = _clean(scene.get("narration"), 5000)
        if narration:
            units.extend(part.strip() for part in re.split(r"(?<=[.!?])\s+", narration) if part.strip())
        for turn in scene.get("dialogue") or []:
            line = _clean(turn.get("line"), 900) if isinstance(turn, dict) else ""
            if line:
                speaker = _clean(turn.get("speaker") or "Tokoh", 40)
                units.append(f"{speaker}: {line}")
        if not units:
            units = [_clean(scene.get("heading") or "Adegan", 120)]
        weights = [max(1, len(unit.split())) for unit in units]
        total = sum(weights)
        offset = 0.0
        for unit, weight in zip(units, weights):
            span = seconds * weight / total
            start, end = cursor + offset, cursor + offset + span
            offset += span
            if end - start >= 0.2:
                cues.append({"start": round(start, 3), "end": round(end, 3), "text": unit})
        cursor += seconds
    return cues


def package_project(
    project: dict[str, Any],
    context: dict[str, Any],
    *,
    project_dir: Path,
) -> dict[str, Any]:
    script = context.get("script") or {}
    treatment = context.get("treatment") or {}
    options = project.get("options") or {}
    production = context.get("production_2d") or {}
    title = _clean(script.get("title") or treatment.get("title") or "Karya Inspirasi", 100)
    logline = _clean(script.get("logline") or treatment.get("logline"), 300)
    moral = _clean(script.get("moral") or "; ".join(treatment.get("pesan") or []), 300)
    tags = _hashtags(script, options)
    hashtags = ["#" + tag for tag in tags]
    description_parts = [part for part in (logline, moral) if part]
    if production.get("duration_seconds"):
        description_parts.append(f"Durasi {float(production['duration_seconds']):.0f} detik.")
    description_parts.append("Karya orisinal Studio Inspirasi; bukan salinan sumber.")
    description_parts.append(" ".join(hashtags))
    description = "\n\n".join(description_parts)[:5000]
    cues = build_subtitles(script)
    subtitle_path = Path(project_dir) / "packaging" / "subtitles.srt"
    subtitle_path.parent.mkdir(parents=True, exist_ok=True)
    rendered_subtitle = Path(project_dir) / str(production.get("subtitle_path") or "")
    if production.get("subtitle_path") and rendered_subtitle.is_file():
        # The renderer timed its captions against the measured speech clock;
        # prefer that over the script estimate when it exists.
        subtitle_path.write_bytes(rendered_subtitle.read_bytes())
    else:
        subtitle_path.write_text(
            "\n".join(
                f"{index}\n{_srt_time(cue['start'])} --> {_srt_time(cue['end'])}\n{cue['text']}\n"
                for index, cue in enumerate(cues, 1)
            ),
            encoding="utf-8",
        )
    payload = {
        "version": VERSION,
        "title": title,
        "description": description,
        "tags": tags,
        "hashtags": hashtags,
        "subtitle_path": subtitle_path.relative_to(project_dir).as_posix(),
        "subtitle_cues": subtitle_path.read_text(encoding="utf-8").count("-->"),
        "duration_seconds": round(sum(cue["end"] - cue["start"] for cue in cues), 3),
        "language": _clean(options.get("language") or script.get("language") or "id", 20),
        "islamic": bool(options.get("islamic")),
        "generated_at": _now(),
    }
    _write_json(Path(project_dir) / "packaging" / "packaging.json", payload)
    return payload


# --------------------------------------------------------------------------
# Private upload queue
# --------------------------------------------------------------------------


def enqueue_upload(
    project: dict[str, Any],
    context: dict[str, Any],
    *,
    project_dir: Path,
    queue: Any = None,
) -> dict[str, Any]:
    from inspiration_publication import BLOCKED_STATE, QUEUED_STATE, REVIEW_STATE, UploadQueue

    packaging = context.get("packaging") or {}
    production = context.get("production_2d") or {}
    accuracy = context.get("accuracy") or {}
    options = project.get("options") or {}
    islamic = bool(options.get("islamic"))
    reasons: list[str] = []
    if accuracy.get("blocked"):
        reasons.extend(accuracy.get("reasons") or ["Gate akurasi memblokir klaim keagamaan."])
    elif accuracy.get("review_required"):
        reasons.extend(accuracy.get("reasons") or ["Klaim keagamaan menunggu review manusia."])
    if options.get("local_idea"):
        reasons.append("Produksi lokal wajib diperiksa manusia sebelum upload.")
    if islamic:
        reasons.append("Konten Islami wajib berhenti di review manusia sebelum upload.")
    reasons = _unique([_clean(reason, 500) for reason in reasons if _clean(reason)])
    if accuracy.get("blocked"):
        state = BLOCKED_STATE
    elif reasons:
        state = REVIEW_STATE
    else:
        state = QUEUED_STATE
    item = {
        "project_id": project.get("id"),
        "platform": "youtube",
        "visibility": "private",
        "publication_allowed": False,
        "state": state,
        "upload_allowed": state == QUEUED_STATE,
        "title": packaging.get("title") or "Karya Inspirasi",
        "description": packaging.get("description") or "",
        "tags": packaging.get("tags") or [],
        "video_path": production.get("video_path") or "",
        "video_sha256": production.get("video_sha256") or "",
        "subtitle_path": packaging.get("subtitle_path") or "",
        "duration_seconds": production.get("duration_seconds"),
        "review": {"required": state != QUEUED_STATE, "reasons": reasons,
                   "approved": False, "approved_by": "", "evidence": "", "approved_at": None},
    }
    saved = (queue or UploadQueue(project_dir)).enqueue(item)
    return {
        "version": VERSION,
        "item_id": saved["id"],
        "state": saved["state"],
        "visibility": saved["visibility"],
        "upload_allowed": saved["upload_allowed"],
        "publication_allowed": saved["publication_allowed"],
        "review_required": saved["review"]["required"],
        "review_reasons": saved["review"]["reasons"],
        "queue_file": "upload_queue.json",
        "generated_at": _now(),
    }
