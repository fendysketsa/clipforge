import json

import pytest

import animation_rig as rig
import scene_motion_director as smd

NARRATION = (
    "Nenek tersenyum, menganggukkan kepala, dan mempererat pelukan. "
    "Ibu memiringkan kepala dan mengusap rambut anak. "
    "Anak membuka mata, berkedip, tersenyum, dan memeluk nenek lebih erat. "
    "Air sungai mengalir, dedaunan tertiup angin, dan kabut bergerak."
)


def _analysis():
    return smd.analyze_scene(
        metadata={
            "objects": [
                {"id": "nenek", "kind": "character", "label": "nenek", "identity": "wanita tua berambut putih", "expression": "smile", "depth": 0.6},
                {"id": "ibu", "kind": "character", "label": "ibu", "identity": "wanita dewasa berambut hitam", "expression": "neutral", "depth": 0.5},
                {"id": "anak", "kind": "character", "label": "anak", "identity": "gadis kecil dua kuncir", "expression": "smile", "depth": 0.7},
            ],
            "environment": ["water", "foliage", "fog"],
            "confidence": 0.9,
        },
        narration=NARRATION,
        scene_id="adegan_pelukan",
    )


def test_analyze_scene_uses_metadata():
    a = _analysis()
    assert a.source == "vision"
    assert [c.id for c in a.characters()] == ["nenek", "ibu", "anak"]
    assert set(a.environment) == {"water", "foliage", "fog"}
    assert a.interactions and a.interactions[0].kind == "hug"


def test_analyze_scene_falls_back_to_narration():
    a = smd.analyze_scene(narration="Nenek dan anak berjalan di tepi sungai berkabut")
    assert a.source == "narration"
    assert a.confidence < 0.5
    assert {c.role() for c in a.characters()} >= {"grandmother", "child"}
    assert "water" in a.environment and "fog" in a.environment


def test_analyze_scene_without_anything_is_low_confidence():
    a = smd.analyze_scene()
    assert a.source == "fallback"
    assert a.confidence <= 0.2


def test_plan_has_characters_environment_and_fallback_chain():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    assert len(plan.characters) == 3
    assert len(plan.environment) == 3
    assert plan.engine_chain[-1] == "layer"
    assert plan.schema_version == smd.SCHEMA_VERSION


def test_plan_is_valid():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    assert smd.validate_plan(plan) == []


def test_plan_is_valid_with_rigs():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    rigs = {c.character_id: rig.default_rig(c.character_id) for c in plan.characters}
    assert smd.validate_plan(plan, rigs) == []


def test_characters_do_not_share_identical_motion():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    signatures = {c.character_id: tuple(t.signature() for t in c.tracks) for c in plan.characters}
    assert len(set(signatures.values())) == len(signatures)


def test_blink_schedule_is_irregular():
    plan = smd.plan_motion(_analysis(), duration=20.0)
    child = next(c for c in plan.characters if c.character_id == "anak")
    blink = child.channel("eyes.blink")
    assert blink is not None
    peaks = [k.time for k in blink.keys if k.value == 1.0]
    gaps = [b - a for a, b in zip(peaks, peaks[1:])]
    assert len(peaks) >= 3
    assert len(set(round(g, 2) for g in gaps)) > 1


def test_hug_creates_contact_constraints():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    for character in plan.characters:
        if character.contacts:
            assert "hand_anchor_preserved" in character.constraints
            assert "root_motion_limited" in character.constraints


def test_json_round_trip():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    restored = smd.MotionPlan.from_json(plan.to_json())
    assert restored.scene_id == plan.scene_id
    assert len(restored.characters) == len(plan.characters)
    assert smd.validate_plan(restored) == []


def test_validate_rejects_flicker():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    plan.characters[0].tracks[0].keys.insert(1, smd.TrackKey(plan.characters[0].tracks[0].keys[0].time + 0.01, 0.5))
    assert any("flicker" in e for e in smd.validate_plan(plan))


def test_validate_rejects_excessive_root_motion_during_contact():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    target = next(c for c in plan.characters if "root_motion_limited" in c.constraints)
    target.tracks.append(smd.MotionTrack("body.sway", [smd.TrackKey(1.0, 3.0)]))
    assert any("pelukan" in e for e in smd.validate_plan(target and plan))


def test_validate_rejects_missing_identity():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    plan.characters[0].identity = ""
    assert any("identity" in e for e in smd.validate_plan(plan))


def test_engine_chain_prefers_i2v_only_when_available():
    assert smd.engine_chain(None) == ["deform", "layer"]
    assert smd.engine_chain({"i2v": True}, complex_characters=2)[0] == "i2v"
    assert smd.engine_chain({"i2v": True}, complex_characters=0) == ["deform", "layer"]
    assert smd.engine_chain({"i2v": True, "deform": False}) == ["layer"]


def test_quality_assessment_reports_scores():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    qa = smd.assess_motion_quality(plan)
    assert 0 <= qa["overall"] <= 100
    assert set(qa["scores"]) == {"temporal_consistency", "smoothness", "contact", "variation", "coverage"}
    assert qa["overall"] > 40


def test_to_rig_channels_maps_existing_bones():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    rigs = {c.character_id: rig.default_rig(c.character_id) for c in plan.characters}
    channels = smd.to_rig_channels(plan, rigs)
    assert set(channels) == set(rigs)
    all_bones = {b for mapping in channels.values() for b in mapping}
    assert "head" in all_bones
    assert any(b.startswith(("upper_arm", "hand")) for b in all_bones)


def test_summary_is_json_serializable():
    plan = smd.plan_motion(_analysis(), duration=8.0)
    json.dumps(smd.summary(plan))


def test_plan_requires_positive_duration():
    with pytest.raises(ValueError):
        smd.plan_motion(_analysis(), duration=0)
