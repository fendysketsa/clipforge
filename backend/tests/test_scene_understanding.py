import cv2
import numpy as np
import pytest

import scene_motion_director as smd
import scene_understanding as su


def _image(tmp_path, size=(640, 480), draw=None, name="scene.png"):
    image = np.full((size[1], size[0], 3), 245, np.uint8)
    if draw:
        draw(image)
    path = tmp_path / name
    cv2.imwrite(str(path), image)
    return path


def _two_objects(image):
    cv2.rectangle(image, (120, 120), (380, 420), (40, 40, 190), -1)   # besar, bawah
    cv2.rectangle(image, (150, 80), (260, 190), (40, 170, 40), -1)    # kecil, atas, menumpuk


def test_analyze_image_with_object_hints(tmp_path):
    path = _image(tmp_path, draw=_two_objects)
    result = su.analyze_image(path, objects=[
        {"id": "besar", "label": "nenek", "bbox": (120, 120, 260, 300)},
        {"id": "kecil", "label": "anak", "bbox": (150, 80, 110, 110)},
    ])
    assert result.width == 640 and result.height == 480
    assert [o.id for o in result.objects] == ["besar", "kecil"]
    assert all(0 <= o.depth <= 1 for o in result.objects)
    depths = {o.id: o.depth for o in result.objects}
    assert depths["besar"] > depths["kecil"]
    assert "besar" in next(o for o in result.objects if o.id == "kecil").occluded_by


def test_analyze_image_without_hints_uses_foreground(tmp_path):
    path = _image(tmp_path, draw=_two_objects)
    result = su.analyze_image(path)
    assert len(result.objects) == 1
    assert result.objects[0].id == "foreground"


def test_to_metadata_feeds_motion_director(tmp_path):
    path = _image(tmp_path, draw=_two_objects)
    result = su.analyze_image(path, objects=[{"id": "nenek", "label": "nenek", "bbox": (120, 120, 260, 300)},
                                            {"id": "anak", "label": "anak", "bbox": (150, 80, 110, 110)}])
    metadata = result.to_metadata()
    analysis = smd.analyze_scene(metadata=metadata, narration="Nenek memeluk anak dengan hangat", scene_id="uji")
    assert analysis.source == "vision"
    plan = smd.plan_motion(analysis, duration=6.0)
    assert smd.validate_plan(plan) == []
    assert plan.characters


def test_environment_regions(tmp_path):
    def draw(image):
        image[240:, :, :] = (180, 90, 40)          # biru (BGR) di bawah -> air
        cv2.circle(image, (90, 90), 70, (40, 160, 40), -1)  # hijau -> dedaunan
    path = _image(tmp_path, draw=draw)
    regions = su.detect_environment(cv2.imread(str(path)))
    assert "water" in regions
    assert "foliage" in regions
    assert regions["water"]["fraction"] > 0.2


def test_environment_ignores_plain_image(tmp_path):
    path = _image(tmp_path)
    assert su.detect_environment(cv2.imread(str(path))) == {}


def test_face_detection_without_model_is_graceful(tmp_path):
    path = _image(tmp_path)
    image = cv2.imread(str(path))
    assert su.detect_faces(image, model_path=tmp_path / "tidak_ada.onnx") == []


def test_segment_rejects_tiny_bbox(tmp_path):
    image = cv2.imread(str(_image(tmp_path)))
    assert su.segment_object(image, (10, 10, 4, 4)) is None


def test_resolve_occlusion_orders_by_depth():
    objects = [
        su.ObjectAnalysis("depan", "a", (0, 0, 100, 100), depth=0.9),
        su.ObjectAnalysis("belakang", "b", (20, 20, 100, 100), depth=0.2),
    ]
    su.resolve_occlusion(objects)
    assert objects[1].occluded_by == ["depan"]
    assert objects[0].occluded_by == []


def test_missing_image_raises(tmp_path):
    with pytest.raises(ValueError):
        su.analyze_image(tmp_path / "tidak_ada.png")


def test_estimate_body_regions_orders_anchors():
    mask = np.zeros((200, 120), np.uint8)
    mask[10:60, 45:75] = 1     # kepala
    mask[60:140, 30:90] = 1    # badan
    mask[140:190, 40:55] = 1   # kaki kiri
    mask[140:190, 65:80] = 1   # kaki kanan
    regions = su.estimate_body_regions(mask, (0, 0, 120, 200))
    assert regions["head"][1] < regions["hip"][1] < regions["feet"][1]
    assert regions["shoulder_l"][0] <= regions["shoulder_r"][0]
    assert regions["hand_l"][0] <= regions["hand_r"][0]
    assert 0 < regions["coverage"] <= 1


def test_estimate_body_regions_without_mask():
    assert su.estimate_body_regions(None, (0, 0, 10, 10)) == {}
    assert su.estimate_body_regions(np.zeros((10, 10), np.uint8), (0, 0, 10, 10)) == {}
