import json
from pathlib import Path

import cv2
import numpy as np
import pytest

import scene_motion_director as smd
import scene_motion_executor as sme


def _image(tmp_path, size=(320, 240), name="scene.png"):
    image = np.full((size[1], size[0], 3), 235, np.uint8)
    cv2.rectangle(image, (60, 50), (260, 220), (120, 150, 200), -1)
    cv2.circle(image, (160, 110), 45, (220, 200, 185), -1)
    path = tmp_path / name
    cv2.imwrite(str(path), image)
    return path


def _plan(duration=0.4):
    analysis = smd.analyze_scene(
        metadata={"objects": [
            {"id": "anak", "kind": "character", "label": "anak", "identity": "gadis kecil"},
            {"id": "nenek", "kind": "character", "label": "nenek", "identity": "wanita tua"},
        ], "environment": ["water"], "confidence": 0.8},
        narration="Nenek memeluk anak, air mengalir.", scene_id="uji")
    return smd.plan_motion(analysis, duration=duration, fps=10)


def test_sample_track_interpolates_with_easing():
    track = smd.MotionTrack("head.nod", [smd.TrackKey(0.0, 0.0), smd.TrackKey(1.0, 1.0, "ease_in_out")])
    assert sme.sample_track(track, -1) == 0.0
    assert sme.sample_track(track, 2) == 1.0
    assert sme.sample_track(track, 0.5) == pytest.approx(0.5)
    assert sme.sample_track(track, 0.25) == pytest.approx(3 * .25 ** 2 - 2 * .25 ** 3)


def test_sample_track_empty_is_zero():
    assert sme.sample_track(smd.MotionTrack("x", []), 1.0) == 0.0


def test_pose_at_covers_all_characters():
    plan = _plan()
    pose = sme.pose_at(plan, 0.2)
    assert set(pose) == {"anak", "nenek"}
    assert all(isinstance(v, float) for values in pose.values() for v in values.values())


def test_warp_region_moves_center_only():
    image = np.zeros((200, 200, 3), np.uint8)
    image[80:120, 80:120] = 255
    moved = sme.warp_region(image, (100, 100), 25, offset=(12, 0))
    assert moved.shape == image.shape
    assert not np.array_equal(moved, image)
    # sudut jauh tidak berubah
    assert np.array_equal(moved[:10, :10], image[:10, :10])


def test_warp_region_zero_offset_is_identity():
    image = np.random.default_rng(1).integers(0, 255, (120, 120, 3), dtype=np.uint8)
    same = sme.warp_region(image, (60, 60), 30, offset=(0, 0), rotation_deg=0)
    assert np.array_equal(same, image)


def test_draw_blink_changes_eye_area():
    image = np.full((200, 200, 3), 230, np.uint8)
    before = image.copy()
    sme.draw_blink(image, {"eye_left": [80, 90], "eye_right": [120, 90]}, 1.0)
    assert not np.array_equal(image, before)
    assert np.array_equal(image[:40, :40], before[:40, :40])


def test_transform_frame_is_deterministic():
    image = np.full((240, 320, 3), 220, np.uint8)
    plan = _plan()
    anchors = {c.character_id: {"center": (160.0, 100.0), "radius": 40.0, "landmarks": {}} for c in plan.characters}
    a = sme.transform_frame(image, plan, 0.3, anchors)
    b = sme.transform_frame(image, plan, 0.3, anchors)
    assert np.array_equal(a, b)
    assert a.shape == image.shape


def test_render_and_encode(tmp_path):
    image_path = _image(tmp_path)
    plan = _plan()
    frames = sme.render_frames(image_path, plan, tmp_path / "frames", fps=10)
    assert len(frames) == 4
    video = sme.encode(frames, tmp_path / "out.mp4", fps=10)
    assert video.is_file() and video.stat().st_size > 0


def test_direct_scene_end_to_end(tmp_path):
    image_path = _image(tmp_path)
    result = sme.direct_scene(image_path, tmp_path / "adegan", narration="Anak tersenyum dan berkedip",
                             duration=0.4, fps=10)
    assert (tmp_path / "adegan" / "motion_plan.json").is_file()
    assert (tmp_path / "adegan" / "motion_qa.json").is_file()
    assert Path(result["video"]).is_file()
    assert result["qa"] > 0
    plan = json.loads((tmp_path / "adegan" / "motion_plan.json").read_text())
    assert plan["schema_version"] == smd.SCHEMA_VERSION


def test_direct_scene_rejects_invalid_plan(tmp_path, monkeypatch):
    image_path = _image(tmp_path)
    broken = _plan()
    broken.characters[0].identity = ""
    monkeypatch.setattr(smd, "plan_motion", lambda *a, **k: broken)
    with pytest.raises(ValueError, match="tidak valid"):
        sme.direct_scene(image_path, tmp_path / "rusak", duration=0.4, fps=10)
