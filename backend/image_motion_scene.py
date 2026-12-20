"""Editable scene geometry and local analysis for Image to Video."""
from __future__ import annotations

import base64
import io
import os
import re
import hashlib
from pathlib import Path
from typing import Annotated, Literal

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError, model_validator

import scene_understanding as vision

Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Point = tuple[Unit, Unit]
Box = tuple[Unit, Unit, Unit, Unit]  # left, top, right, bottom
Anchor = Literal["head", "neck", "torso", "eye_l", "eye_r", "brow_l", "brow_r", "mouth",
                 "shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "hand_l", "hand_r",
                 "finger_l", "finger_r"]
Action = Literal["idle", "nod", "tilt", "smile", "look", "gesture", "point", "type", "touch"]
Camera = Literal["static", "push_in", "pull_out", "pan_left", "pan_right"]
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000
MAX_WORK_SIDE = 960
ANCHORS: tuple[Anchor, ...] = ("head", "neck", "torso", "eye_l", "eye_r", "brow_l", "brow_r", "mouth",
                              "shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "hand_l", "hand_r",
                              "finger_l", "finger_r")


def storyboard_rig_path(root: Path, keyframe: str) -> Path:
    return root / "storyboards" / (hashlib.sha256(keyframe.encode()).hexdigest() + ".json")


class Region(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    label: str = Field(min_length=1, max_length=80)
    bbox: Box
    mask: list[Point] = Field(default_factory=list, max_length=48)
    mask_parts: list[Annotated[list[Point], Field(min_length=3, max_length=48)]] = Field(
        default_factory=list, max_length=4)
    depth: Unit = 0.5

    @model_validator(mode="after")
    def geometry(self):
        x0, y0, x1, y1 = self.bbox
        if min(x1 - x0, y1 - y0) < 0.01:
            raise ValueError("Area minimal 1% dari lebar dan tinggi gambar.")
        polygons = ([self.mask] if self.mask else []) + self.mask_parts
        for polygon in polygons:
            if len(polygon) < 3 or any(not (x0 <= x <= x1 and y0 <= y <= y1) for x, y in polygon):
                raise ValueError("Mask perlu minimal tiga titik di dalam kotak.")
            if abs(cv2.contourArea(np.array(polygon, np.float32))) < 0.00004:
                raise ValueError("Mask terlalu kecil atau garisnya bersilangan.")
        return self


class Actor(Region):
    expression: Literal["neutral", "smile", "alert", "sad"] = "neutral"
    action: Action = "idle"
    anchors: dict[Anchor, Point] = Field(default_factory=dict)
    target: str | None = Field(default=None, max_length=48)
    enabled: bool = True

    @model_validator(mode="after")
    def anchor_geometry(self):
        x0, y0, x1, y1 = self.bbox
        if any(not (x0 <= x <= x1 and y0 <= y <= y1) for x, y in self.anchors.values()):
            raise ValueError("Titik tubuh harus berada di dalam kotak karakter.")
        return self


class Element(Region):
    effect: Literal["static", "light", "water", "foliage", "fog", "move"] = "static"


class Scene(BaseModel):
    actors: list[Actor] = Field(default_factory=list, max_length=8)
    elements: list[Element] = Field(default_factory=list, max_length=8)
    camera: Camera = "static"
    source: Literal["yunet", "local_vision", "manual"] = "manual"
    notes: list[str] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def links(self):
        ids = {item.id for item in [*self.actors, *self.elements]}
        if len(ids) != len(self.actors) + len(self.elements):
            raise ValueError("ID karakter dan objek harus unik.")
        if any(actor.target is not None and (actor.target not in ids or actor.target == actor.id)
               for actor in self.actors):
            raise ValueError("Pilih objek atau karakter lain yang masih ada sebagai target.")
        return self


def open_image(raw: bytes) -> Image.Image:
    """Decode and normalize orientation before measuring any geometry."""
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Ukuran gambar maksimal 16 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in {"PNG", "JPEG", "WEBP"} or getattr(source, "is_animated", False):
                raise ValueError("Gunakan satu gambar PNG, JPG, atau WebP.")
            if source.width * source.height > MAX_IMAGE_PIXELS or min(source.size) < 64:
                raise ValueError("Gunakan gambar minimal 64 px per sisi dan maksimal 24 megapiksel.")
            image = ImageOps.exif_transpose(source)
            image.thumbnail((MAX_WORK_SIDE, MAX_WORK_SIDE), Image.Resampling.LANCZOS)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                background = Image.new("RGBA", image.size, "#202329")
                image = Image.alpha_composite(background, rgba)
            return image.convert("RGB")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("Gambar gagal didekode.") from exc


def pixels(box: Box, image: np.ndarray) -> tuple[int, int, int, int]:
    h, w = image.shape[:2]
    x0, y0, x1, y1 = (round(v * scale) for v, scale in zip(box, (w, h, w, h)))
    return x0, y0, x1 - x0, y1 - y0


def local_vision_model() -> str:
    mode = os.environ.get("IMAGE_MOTION_VISION_MODEL", "").strip()
    return "" if mode.casefold() in {"off", "false", "none"} else mode


def local_vision_base() -> str:
    from urllib.parse import urlsplit

    base = os.environ.get("IMAGE_MOTION_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    endpoint = urlsplit(base)
    if endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Gunakan Ollama lokal pada loopback host.")
    return base


def find_vision_model(client, base: str, mode: str) -> str | None:
    if mode != "auto":
        return mode
    # On the shared 4 GB host, only auto-use an already loaded model. A
    # configured model name explicitly permits a cold load.
    response = client.get(base + "/api/ps", timeout=1.4)
    response.raise_for_status()
    installed = [str(item.get("name", "")) for item in response.json().get("models", [])]
    return next((name for name in installed
                 if name.startswith(("qwen3-vl:4b", "qwen2.5vl:3b", "llava:7b", "moondream:"))), None)


def analyze_with_ollama(image: Image.Image, direction: str) -> Scene:
    """Use the operator's local Ollama host and a bounded thumbnail."""
    import httpx

    thumbnail = image.copy()
    thumbnail.thumbnail((384, 384))
    stream = io.BytesIO()
    thumbnail.save(stream, "JPEG", quality=83)
    prompt = (
        "Output one compact JSON object for visible subjects in this illustration. "
        'Example shape: {"actors":[{"id":"a1","label":"name","bbox":[0.1,0.2,0.6,0.8],'
        '"action":"point","expression":"alert","target":"o1","anchors":{"head":[0.3,0.3]}}],'
        '"elements":[{"id":"o1","label":"monitor","bbox":[0.7,0.6,0.9,0.8],"effect":"static"}]}. '
        "Use decimal image coordinates 0..1. Box order is left, top, right, bottom. "
        "Actions: idle, nod, tilt, smile, look, gesture, point, type, touch. "
        "Expressions: neutral, smile, alert, sad. Effects: static, light, water, foliage, fog, move. "
        "Use only the keys above, never guess concealed parts. Use up to four actors and four elements. "
        f"Anchor names: {', '.join(ANCHORS)}. Direction: {direction[:1200]}"
    )
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(55., connect=2.)) as client:
        base = local_vision_base()
        model = find_vision_model(client, base, local_vision_model())
        if not model:
            raise ValueError("Model visi lokal yang sesuai belum aktif.")
        response = client.post(
            base + "/api/generate",
            json={"model": model, "prompt": prompt, "stream": False, "think": False, "keep_alive": "30s",
                  "format": "json",
                  "images": [base64.b64encode(stream.getvalue()).decode("ascii")],
                  "options": {"temperature": 0, "num_ctx": 3072, "num_predict": 650}},
        )
        response.raise_for_status()
        scene = Scene.model_validate_json(response.json()["response"])
    scene.source = "local_vision"
    scene.notes = []
    return scene


def analyze(image: Image.Image, direction: str = "", *, use_model: bool = True) -> Scene:
    notes = []
    if use_model and local_vision_model():
        import httpx
        try:
            scene = analyze_with_ollama(image, direction)
            if scene.actors or scene.elements:
                return scene
            notes.append("Model visi lokal tidak menemukan area gerak.")
        except (httpx.HTTPError, ValidationError, ValueError, KeyError):
            notes.append("Model visi lokal gagal menjawab. Analisis dilanjutkan dengan YuNet.")

    bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    width, height = image.size
    detections = sorted(vision.detect_faces(bgr), key=lambda item: item["score"], reverse=True)[:8]
    detections.sort(key=lambda item: item["bbox"][0])
    actors = []
    for index, face in enumerate(detections):
        x, y, w, h = face["bbox"]
        if min(w, h) < 12:
            continue
        bbox = (max(0, x - w * .65) / width, max(0, y - h * .28) / height,
                min(width, x + w * 1.65) / width, min(height, y + h * 3.4) / height)
        landmarks = face["landmarks"]
        mouth = np.mean([landmarks["mouth_left"], landmarks["mouth_right"]], axis=0)
        raw_anchors = {"head": (x + w / 2, y + h / 2), "eye_l": landmarks["eye_left"],
                       "eye_r": landmarks["eye_right"], "mouth": mouth}
        anchors = {name: (ax / width, ay / height) for name, (ax, ay) in raw_anchors.items()
                   if bbox[0] <= ax / width <= bbox[2] and bbox[1] <= ay / height <= bbox[3]}
        actors.append(Actor(id=f"actor-{index + 1}", label=f"Karakter {index + 1}", bbox=bbox,
                            anchors=anchors, depth=min(1, (y + h) / height)))
    if actors:
        notes.append("YuNet mendeteksi wajah. Periksa kotak dan titik tubuh sebelum membuat preview.")
    else:
        notes.append("Wajah belum terdeteksi. Tambahkan karakter atau objek lewat editor.")
    return Scene(actors=actors, source="yunet", notes=notes)


def infer_environment(scene: Scene, image: Image.Image, direction: str) -> None:
    hints = {
        "water": ("sungai", "riak", "danau"),
        "foliage": ("dedaunan", "pohon", "ranting"),
        "fog": ("kabut", "embun"),
    }
    wanted = {effect for effect, words in hints.items()
              if any(re.search(rf"\b{word}\b", direction.casefold()) for word in words)}
    if scene.source != "yunet" or not wanted:
        return
    bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    for actor in scene.actors:
        x, y, width, height = pixels(actor.bbox, bgr)
        bgr[y:y + height, x:x + width] = (27, 27, 27)
    width, height = image.size
    for effect, region in vision.detect_environment(bgr).items():
        if effect not in wanted:
            continue
        x, y, w, h = region["bbox"]
        if w / width < .01 or h / height < .01:
            continue
        scene.elements.append(Element(id=f"ambient-{effect}", label={
            "water": "Area air", "foliage": "Dedaunan", "fog": "Area kabut",
        }[effect], bbox=(x / width, y / height, (x + w) / width, (y + h) / height), effect=effect, depth=0))
    if scene.elements:
        scene.notes.append("Area lingkungan diperkirakan dari warna dan arahan. Periksa batasnya sebelum render.")


def direct_detected_actors(scene: Scene, direction: str) -> None:
    """Assign explicit left/right or numbered instructions to detected faces."""
    if scene.source != "yunet" or not scene.actors:
        return
    clauses = re.split(r"[.!?;\n]+", direction.casefold())
    choices = (
        ("type", ("mengetik", "ketik", "typing")), ("point", ("menunjuk", "point")),
        ("touch", ("menyentuh", "touch")), ("gesture", ("memberi isyarat", "gesture")),
        ("look", ("melirik", "menatap", "look")), ("nod", ("mengangguk", "angguk", "nod")),
        ("tilt", ("memiringkan kepala", "tilt")), ("smile", ("tersenyum", "senyum", "smile")),
    )
    for index, actor in enumerate(scene.actors):
        side = "kiri" if index == 0 else "kanan" if index == len(scene.actors) - 1 else "tengah"
        cue = re.compile(rf"\b(?:tokoh|karakter|orang)\s+(?:{index + 1}|{side})\b")
        own = [clause for clause in clauses if len(scene.actors) == 1 or cue.search(clause)]
        for clause in own:
            for action, words in choices:
                if any(word in clause for word in words):
                    actor.action = action
                    break
            if actor.action != "idle":
                break
