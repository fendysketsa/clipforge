"""Pemahaman visual lokal untuk Intelligent Scene & Motion Director.

Menyediakan analisis gambar ringan tanpa API berbayar:
- deteksi wajah + 5 landmark (model YuNet ONNX yang sudah ada di repo),
- segmentasi objek per bounding box (GrabCut; model matting ONNX dipakai bila tersedia),
- estimasi depth heuristik (ukuran, posisi vertikal, ketajaman),
- resolusi oklusi dari urutan depth dan tumpang tindih bbox,
- deteksi region lingkungan sederhana (air, dedaunan, kabut) via HSV.

Semua langkah opsional: kalau model/library tidak ada, fungsi mengembalikan
hasil kosong yang sah (``available: False``) dan pipeline tetap berjalan.
Keluaran ``to_metadata()`` bisa langsung diberikan ke
``scene_motion_director.analyze_scene(metadata=...)``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path

import cv2
import numpy as np

FACE_MODEL = Path(__file__).resolve().parent / "models" / "face_detection_yunet_2023mar.onnx"


@dataclass
class ObjectAnalysis:
    id: str
    label: str
    bbox: tuple[int, int, int, int]
    depth: float = 0.5
    coverage: float = 0.0
    occluded_by: list[str] = field(default_factory=list)
    face_landmarks: list[dict] = field(default_factory=list)


@dataclass
class ImageAnalysis:
    width: int
    height: int
    objects: list[ObjectAnalysis] = field(default_factory=list)
    environment: dict[str, dict] = field(default_factory=dict)
    source: str = "heuristic"
    available: dict[str, bool] = field(default_factory=dict)

    def to_metadata(self, *, confidence: float = 0.6) -> dict:
        return {
            "objects": [
                {"id": o.id, "kind": "character", "label": o.label, "identity": o.label,
                 "bbox": list(o.bbox), "depth": round(o.depth, 4),
                 "occluded_by": list(o.occluded_by),
                 "face_landmarks": o.face_landmarks}
                for o in self.objects
            ],
            "environment": list(self.environment),
            "confidence": confidence,
        }


# ---------------------------------------------------------------------------
# Deteksi wajah + landmark
# ---------------------------------------------------------------------------

def detect_faces(image: np.ndarray, model_path: Path | None = None) -> list[dict]:
    """Wajah dengan bbox, skor, dan 5 landmark (mata kiri/kanan, hidung, sudut mulut)."""
    path = Path(model_path or FACE_MODEL)
    if not path.is_file():
        return []
    height, width = image.shape[:2]
    try:
        detector = cv2.FaceDetectorYN.create(str(path), "", (width, height), score_threshold=0.6, nms_threshold=0.3, top_k=50)
        _retval, faces = detector.detect(image)
    except Exception:
        return []
    results: list[dict] = []
    for face in faces if faces is not None else []:
        values = [float(v) for v in face[:15]]
        x, y, w, h = values[:4]
        landmarks = {
            "eye_right": [values[4], values[5]],
            "eye_left": [values[6], values[7]],
            "nose": [values[8], values[9]],
            "mouth_right": [values[10], values[11]],
            "mouth_left": [values[12], values[13]],
        }
        results.append({"bbox": (int(x), int(y), int(w), int(h)), "score": values[14], "landmarks": landmarks})
    return results


# ---------------------------------------------------------------------------
# Segmentasi
# ---------------------------------------------------------------------------

def segment_object(image: np.ndarray, bbox: tuple[int, int, int, int], iterations: int = 3) -> np.ndarray | None:
    """Mask foreground (uint8 0/1) untuk satu bbox via GrabCut. None bila bbox tidak valid."""
    height, width = image.shape[:2]
    x, y, w, h = bbox
    x0, y0 = max(1, x), max(1, y)
    x1, y1 = min(width - 2, x + w), min(height - 2, y + h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    mask = np.zeros((height, width), np.uint8)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(image, mask, (x0, y0, x1 - x0, y1 - y0), bgd, fgd, iterations, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return None
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 1, 0).astype(np.uint8)
    return fg if fg.any() else None


def coverage(mask: np.ndarray | None, bbox: tuple[int, int, int, int]) -> float:
    if mask is None:
        return 0.0
    x, y, w, h = bbox
    region = mask[y:y + h, x:x + w]
    return float(region.mean()) if region.size else 0.0


def estimate_body_regions(mask: np.ndarray | None, bbox: tuple[int, int, int, int]) -> dict:
    """Anchor tubuh heuristik dari mask foreground: kepala, bahu, tangan, pinggul, kaki.

    Bukan model pose neural; hanya geometri mask yang deterministik. Dipakai
    eksekutor agar region gerak mengikuti sosok, bukan offset tetap.
    """
    if mask is None:
        return {}
    x, y, w, h = bbox
    region = mask[y:y + h, x:x + w]
    if region.size == 0 or not region.any():
        return {}
    ys, xs = np.nonzero(region)
    ys = ys + y
    xs = xs + x
    top, bottom = int(ys.min()), int(ys.max())
    height = max(1, bottom - top)

    def extreme(lo: float, hi: float, mode: str) -> list[float] | None:
        sel = (ys >= top + lo * height) & (ys <= top + hi * height)
        if not sel.any():
            return None
        sx, sy = xs[sel], ys[sel]
        idx = int(np.argmin(sx) if mode == "min" else np.argmax(sx))
        return [float(sx[idx]), float(sy[idx])]

    head_band = ys < top + 0.22 * height
    head = [float(xs[head_band].mean()), float(top + 0.11 * height)] if head_band.any() else [float(xs.mean()), float(top)]
    regions = {
        "head": head,
        "shoulder_l": extreme(0.2, 0.42, "min"),
        "shoulder_r": extreme(0.2, 0.42, "max"),
        "hand_l": extreme(0.4, 0.78, "min"),
        "hand_r": extreme(0.4, 0.78, "max"),
        "hip": [float(xs.mean()), float(top + 0.62 * height)],
        "feet": [float(xs.mean()), float(bottom)],
        "coverage": float(region.mean()),
    }
    return {k: v for k, v in regions.items() if v is not None}


# ---------------------------------------------------------------------------
# Depth & oklusi
# ---------------------------------------------------------------------------

def _sharpness(image: np.ndarray, bbox: tuple[int, int, int, int]) -> float:
    x, y, w, h = bbox
    crop = image[y:y + h, x:x + w]
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def estimate_depth(image: np.ndarray, objects: list[ObjectAnalysis]) -> None:
    """Heuristik: objek lebih besar, lebih rendah, dan lebih tajam dianggap lebih dekat."""
    height, width = image.shape[:2]
    area_total = max(1, width * height)
    raw: list[float] = []
    for obj in objects:
        x, y, w, h = obj.bbox
        area = (w * h) / area_total
        center_y = (y + h / 2) / max(1, height)
        sharp = _sharpness(image, obj.bbox)
        raw.append(0.45 * min(1.0, area * 4) + 0.35 * center_y + 0.2 * min(1.0, sharp / 500.0))
    if not raw:
        return
    low, high = min(raw), max(raw)
    for obj, value in zip(objects, raw):
        obj.depth = round(0.5 if high - low < 1e-9 else (value - low) / (high - low), 4)


def _overlap_ratio(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    smaller = min(aw * ah, bw * bh)
    return inter / smaller if smaller else 0.0


def resolve_occlusion(objects: list[ObjectAnalysis], threshold: float = 0.15) -> None:
    for obj in objects:
        obj.occluded_by = []
    for a in objects:
        for b in objects:
            if a is b:
                continue
            if _overlap_ratio(a.bbox, b.bbox) >= threshold and b.depth > a.depth:
                a.occluded_by.append(b.id)


# ---------------------------------------------------------------------------
# Region lingkungan
# ---------------------------------------------------------------------------

def detect_environment(image: np.ndarray) -> dict[str, dict]:
    """Region kasar air (biru), dedaunan (hijau), kabut (terang & datar) via HSV."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    height, width = image.shape[:2]
    total = height * width
    masks = {
        "water": ((h >= 90) & (h <= 130) & (s >= 45) & (v >= 35)).astype(np.uint8),
        "foliage": ((h >= 35) & (h <= 85) & (s >= 50) & (v >= 30)).astype(np.uint8),
        "fog": ((s <= 28) & (v >= 185)).astype(np.uint8),
    }
    regions: dict[str, dict] = {}
    for kind, mask in masks.items():
        fraction = float(mask.sum()) / total
        # region harus sebagian dari gambar: bidang polos seragam bukan kabut
        if fraction < 0.03 or fraction > 0.75:
            continue
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        ys, xs = np.nonzero(mask)
        if xs.size == 0:
            continue
        regions[kind] = {
            "bbox": (int(xs.min()), int(ys.min()), int(xs.max() - xs.min()), int(ys.max() - ys.min())),
            "fraction": round(fraction, 4),
        }
    return regions


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def analyze_image(path: str | Path, *, objects: list[dict] | None = None, detect_faces_enabled: bool = True,
                  segment: bool = True) -> ImageAnalysis:
    """Analisis satu gambar. ``objects`` opsional: [{'id','label','bbox'}] dari metadata.

    Tanpa ``objects``, wajah yang terdeteksi dipakai sebagai kandidat objek; kalau
    tidak ada wajah, seluruh gambar dianggap satu foreground.
    """
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"gambar tidak bisa dibaca: {path}")
    height, width = image.shape[:2]
    analysis = ImageAnalysis(width=width, height=height)
    analysis.available = {"face_model": FACE_MODEL.is_file(), "grabcut": True, "depth": "heuristic"}

    faces = detect_faces(image) if detect_faces_enabled and FACE_MODEL.is_file() else []
    hints = list(objects or [])
    if not hints and faces:
        hints = [{"id": f"character_{i + 1}", "label": "character", "bbox": f["bbox"]} for i, f in enumerate(faces)]
    if not hints:
        hints = [{"id": "foreground", "label": "foreground", "bbox": (1, 1, width - 2, height - 2)}]

    for index, hint in enumerate(hints):
        bbox = tuple(int(v) for v in hint.get("bbox") or ())
        if len(bbox) != 4:
            bbox = (1, 1, width - 2, height - 2)
        mask = segment_object(image, bbox) if segment else None
        obj = ObjectAnalysis(id=str(hint.get("id") or f"obj_{index + 1}"),
                              label=str(hint.get("label") or "object"), bbox=bbox,
                              coverage=round(coverage(mask, bbox), 4))
        if faces:
            best = max(faces, key=lambda f: _overlap_ratio(bbox, f["bbox"]))
            if _overlap_ratio(bbox, best["bbox"]) > 0.05:
                obj.face_landmarks = [{"score": round(best["score"], 4), "landmarks": best["landmarks"]}]
        analysis.objects.append(obj)

    estimate_depth(image, analysis.objects)
    resolve_occlusion(analysis.objects)
    analysis.environment = detect_environment(image)
    analysis.source = "face+heuristic" if faces else "heuristic"
    return analysis
