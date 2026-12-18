"""Eksekutor deformasi 2D regional untuk Intelligent Scene & Motion Director.

Mengubah satu ilustrasi jadi klip bergerak dengan menggerakkan *region* tubuh
secara terpisah, bukan sekadar zoom:

- kepala: anggukan (translasi vertikal lokal) dan miring (rotasi lokal)
- tangan/bahu: dorongan region dengan falloff Gaussian
- napas: skala halus seluruh frame
- kedipan: kelopak mata digambar dari landmark wajah (bila terdeteksi)
- lingkungan: getaran air/daun/kabut diterapkan pada region lingkungan

Warp memakai displacement field bertopeng Gaussian (``cv2.remap``), sehingga
tidak ada potongan layer yang kasar dan identitas wajah tetap utuh.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

import scene_motion_director as smd
import scene_understanding as su

_EASE = {
    "linear": lambda t: t,
    "ease_in": lambda t: t * t,
    "ease_out": lambda t: 1 - (1 - t) ** 2,
    "ease_in_out": lambda t: 3 * t * t - 2 * t * t * t,
}


def sample_track(track: smd.MotionTrack, time: float) -> float:
    """Nilai track pada waktu tertentu, interpolasi dengan easing key tujuan."""
    keys = sorted(track.keys, key=lambda k: k.time)
    if not keys:
        return 0.0
    if time <= keys[0].time:
        return keys[0].value
    if time >= keys[-1].time:
        return keys[-1].value
    for a, b in zip(keys, keys[1:]):
        if a.time <= time <= b.time:
            span = b.time - a.time
            p = 0.0 if span <= 0 else (time - a.time) / span
            return a.value + (b.value - a.value) * _EASE.get(b.easing, _EASE["ease_in_out"])(p)
    return keys[-1].value


def sample_character(character: smd.CharacterPlan, time: float) -> dict[str, float]:
    return {track.channel: sample_track(track, time) for track in character.tracks}


def pose_at(plan: smd.MotionPlan, time: float) -> dict[str, dict[str, float]]:
    return {c.character_id: sample_character(c, time) for c in plan.characters}


# ---------------------------------------------------------------------------
# Deformasi
# ---------------------------------------------------------------------------

def warp_region(image: np.ndarray, center: tuple[float, float], radius: float,
                offset: tuple[float, float] = (0.0, 0.0), rotation_deg: float = 0.0) -> np.ndarray:
    """Geser/putar region lokal dengan falloff Gaussian; piksel luar tetap.

    Hanya area terdampak (3 sigma) yang dihitung, jadi biayanya proporsional
    terhadap ukuran region, bukan resolusi gambar.
    """
    height, width = image.shape[:2]
    sigma = max(4.0, float(radius))
    margin = int(3 * sigma) + 2
    x0 = max(0, int(center[0]) - margin)
    x1 = min(width, int(center[0]) + margin + 1)
    y0 = max(0, int(center[1]) - margin)
    y1 = min(height, int(center[1]) + margin + 1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return image
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx = xs - center[0]
    dy = ys - center[1]
    weight = np.exp(-(dx * dx + dy * dy) / (2 * sigma * sigma))
    theta = math.radians(rotation_deg)
    rx = (math.cos(theta) - 1) * dx - math.sin(theta) * dy
    ry = math.sin(theta) * dx + (math.cos(theta) - 1) * dy
    map_x = (xs - x0) + weight * (offset[0] + rx)
    map_y = (ys - y0) + weight * (offset[1] + ry)
    output = image.copy()
    output[y0:y1, x0:x1] = cv2.remap(image[y0:y1, x0:x1], map_x, map_y,
                                    interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return output


def _skin_colour(image: np.ndarray, x: int, y: int) -> tuple[int, int, int]:
    height, width = image.shape[:2]
    patch = image[max(0, y - 24):min(height, y + 24), max(0, x - 24):min(width, x + 24)]
    if patch.size == 0:
        return (220, 200, 185)
    return tuple(int(v) for v in np.median(patch.reshape(-1, patch.shape[-1]), axis=0)[:3])


def draw_blink(image: np.ndarray, landmarks: dict, amount: float) -> None:
    """Tutup mata dengan kelopak sewarna kulit + garis bulu mata."""
    if amount <= 0.02:
        return
    for side in ("eye_left", "eye_right"):
        point = landmarks.get(side)
        if not point:
            continue
        x, y = int(point[0]), int(point[1])
        colour = _skin_colour(image, x, y - 6)
        lid = max(1, int(11 * amount))
        cv2.ellipse(image, (x, y), (15, lid), 0, 180, 360, colour, -1, lineType=cv2.LINE_AA)
        if amount > 0.5:
            cv2.ellipse(image, (x, y), (15, lid), 0, 195, 345, (70, 58, 50),
                        max(1, int(2 * amount)), lineType=cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------

def _face_anchors(image: np.ndarray, plan: smd.MotionPlan) -> dict[str, dict]:
    height, width = image.shape[:2]
    faces = su.detect_faces(image)
    anchors: dict[str, dict] = {}
    for index, character in enumerate(plan.characters):
        if faces:
            face = faces[min(index, len(faces) - 1)]
            x, y, w, h = face["bbox"]
            entry = {"center": (x + w / 2, y + h / 2), "radius": max(w, h) * 0.9,
                     "landmarks": face["landmarks"]}
        else:
            entry = {"center": (width / 2, height * 0.38), "radius": height * 0.14, "landmarks": {}}
        # anchor tubuh dari segmentasi lokal (sekali per render, bukan per frame)
        cx, cy = entry["center"]
        radius = entry["radius"]
        x0, y0 = max(1, int(cx - 2.4 * radius)), max(1, int(cy - 1.6 * radius))
        x1, y1 = min(width - 2, int(cx + 2.4 * radius)), min(height - 2, int(cy + 4.2 * radius))
        if x1 - x0 > 16 and y1 - y0 > 16:
            box = (x0, y0, x1 - x0, y1 - y0)
            entry["body"] = su.estimate_body_regions(su.segment_object(image, box, iterations=2), box)
        else:
            entry["body"] = {}
        anchors[character.character_id] = entry
    return anchors


def transform_frame(base: np.ndarray, plan: smd.MotionPlan, time: float, anchors: dict[str, dict]) -> np.ndarray:
    frame = base.copy()
    height, width = frame.shape[:2]
    for character in plan.characters:
        values = sample_character(character, time)
        anchor = anchors[character.character_id]
        centre, radius = anchor["center"], anchor["radius"]
        breath = values.get("body.breathe", 0.0)
        if breath:
            scale = 1 + 0.004 * breath
            matrix = cv2.getRotationMatrix2D(centre, 0.0, scale)
            frame = cv2.warpAffine(frame, matrix, (width, height), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REFLECT)
        nod = values.get("head.nod", 0.0)
        tilt = values.get("head.tilt", 0.0)
        if abs(nod) > 1e-4 or abs(tilt) > 1e-4:
            frame = warp_region(frame, centre, radius, offset=(0.0, 10.0 * nod), rotation_deg=4.0 * tilt)
        reach_l = values.get("arm_l.reach", 0.0)
        reach_r = values.get("arm_r.reach", 0.0)
        body = anchor.get("body") or {}
        for side, reach in (("l", reach_l), ("r", reach_r)):
            if abs(reach) > 1e-4:
                arm_centre = body.get(f"shoulder_{side}") or (
                    centre[0] + width * (0.16 if side == "l" else -0.16), centre[1] + radius * 0.9)
                frame = warp_region(frame, arm_centre, radius * 0.8,
                                    offset=(12.0 * reach * (1 if side == "l" else -1), 0.0))
        for side, channel in (("l", "hand_l.stroke"), ("r", "hand_r.stroke")):
            stroke = values.get(channel, 0.0)
            if abs(stroke) > 1e-4:
                hand = body.get(f"hand_{side}") or (centre[0] + width * 0.2, centre[1] + radius * 0.7)
                frame = warp_region(frame, hand, radius * 0.5, offset=(0.0, -9.0 * stroke))
        draw_blink(frame, anchor.get("landmarks") or {}, values.get("eyes.blink", 0.0))
    # lingkungan: riak halus di bagian bawah
    water = sum(e for env in plan.environment if env.kind == "water"
                for track in env.tracks if track.channel == "water.flow"
                for e in [sample_track(track, time)])
    if water:
        frame = warp_region(frame, (width / 2, height * 0.85), height * 0.12,
                            offset=(0.0, 2.5 * math.sin(time * 2.2) * water))
    return frame


def _fit(image: np.ndarray, max_width: int = 1080, max_height: int = 1920) -> np.ndarray:
    """Batasi resolusi kerja agar warp tetap cepat di gambar besar."""
    height, width = image.shape[:2]
    scale = min(1.0, max_width / width, max_height / height)
    if scale < 1.0:
        image = cv2.resize(image, (max(2, round(width * scale)), max(2, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
    return image


def render_frames(image_path: str | Path, plan: smd.MotionPlan, folder: str | Path,
                  *, fps: int = 30, limit: int | None = None,
                  max_size: tuple[int, int] = (1080, 1920)) -> list[Path]:
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"gambar tidak bisa dibaca: {image_path}")
    image = _fit(image, *max_size)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    anchors = _face_anchors(image, plan)
    total = limit or int(round(plan.duration * fps))
    paths: list[Path] = []
    for index in range(total):
        frame = transform_frame(image, plan, index / fps, anchors)
        path = folder / f"frame_{index:04d}.png"
        cv2.imwrite(str(path), frame)
        paths.append(path)
    return paths


def encode(frames: list[Path], output: str | Path, *, fps: int = 30) -> Path:
    output = Path(output)
    if not frames:
        raise ValueError("tidak ada frame")
    command = ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps),
               "-i", str(frames[0].parent / "frame_%04d.png"),
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(output)]
    subprocess.run(command, check=True)
    return output


def direct_scene(image_path: str | Path, scene_dir: str | Path, *, narration: str = "",
                 duration: float = 6.0, fps: int = 30, use_ai: bool = False,
                 metadata: dict | None = None) -> dict:
    """Pipeline penuh satu adegan: analisis -> plan -> frame -> mp4 + sidecar JSON."""
    scene_dir = Path(scene_dir)
    scene_dir.mkdir(parents=True, exist_ok=True)
    if metadata is None:
        working = _fit(cv2.imread(str(image_path), cv2.IMREAD_COLOR))
        analysis_input = scene_dir / "analysis_input.png"
        cv2.imwrite(str(analysis_input), working)
        understanding = su.analyze_image(analysis_input)
        metadata = understanding.to_metadata()
    analysis = smd.analyze_scene(metadata=metadata, narration=narration, scene_id=scene_dir.name)
    if use_ai:
        from scene_motion_ai import plan_motion_ai
        plan = plan_motion_ai(analysis, duration=duration, fps=fps)
    else:
        plan = smd.plan_motion(analysis, duration=duration, fps=fps)
    errors = smd.validate_plan(plan)
    if errors:
        raise ValueError("motion plan tidak valid: " + "; ".join(errors[:5]))
    plan_path = scene_dir / "motion_plan.json"
    plan_path.write_text(plan.to_json(), encoding="utf-8")
    frames = render_frames(image_path, plan, scene_dir / "frames", fps=fps)
    video = encode(frames, scene_dir / "motion.mp4", fps=fps)
    quality = smd.assess_motion_quality(plan)
    (scene_dir / "motion_qa.json").write_text(json.dumps(quality, indent=2), encoding="utf-8")
    return {"plan": str(plan_path), "video": str(video), "frames": len(frames),
            "qa": quality["overall"], "source": plan.source}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render gerak 2D regional dari satu ilustrasi")
    parser.add_argument("image")
    parser.add_argument("--out", default="motion_director_out")
    parser.add_argument("--narration", default="")
    parser.add_argument("--duration", type=float, default=6.0)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--ai", action="store_true", help="pakai LLM lokal untuk menyusun motion plan")
    args = parser.parse_args(argv)
    result = direct_scene(args.image, args.out, narration=args.narration, duration=args.duration,
                          fps=args.fps, use_ai=args.ai)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
