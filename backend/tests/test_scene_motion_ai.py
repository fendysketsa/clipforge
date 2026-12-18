import json

import scene_motion_ai as sma
import scene_motion_director as smd


def _analysis():
    return smd.analyze_scene(
        metadata={"objects": [
            {"id": "nenek", "kind": "character", "label": "nenek", "identity": "wanita tua berambut putih"},
            {"id": "anak", "kind": "character", "label": "anak", "identity": "gadis kecil dua kuncir"},
        ], "environment": ["water"], "confidence": 0.8},
        narration="Nenek memeluk anak dengan hangat, air mengalir di belakang.",
        scene_id="adegan_ai",
    )


def _keys(values, easing="ease_in_out", source="primary"):
    return [{"time": t, "value": v, "easing": easing, "source": source} for t, v in values]


def _ai_plan():
    return {
        "characters": [
            {"character_id": "nenek", "role": "grandmother", "identity": "wanita tua berambut putih",
             "tracks": [
                 {"channel": "head.nod", "keys": _keys([(0.2, -0.1), (0.6, 1.0), (1.4, 0.0)])},
                 {"channel": "arm_l.reach", "keys": _keys([(0.4, 0.2), (0.9, 0.8), (1.6, 0.6)])},
                 {"channel": "body.breathe", "keys": _keys([(0.0, 0.2), (2.0, 0.6), (4.0, 0.2)], "ease_in_out", "breathing")},
             ],
             "contacts": [{"parties": ["nenek", "anak"], "anchor": "chest", "start": 0.0, "end": 7.5, "tolerance": 0.04}],
             "constraints": ["hand_anchor_preserved", "root_motion_limited"]},
            {"character_id": "anak", "role": "child", "identity": "gadis kecil dua kuncir",
             "tracks": [
                 {"channel": "eyes.blink", "keys": _keys([(0.0, 0.0), (1.2, 1.0), (1.26, 0.0), (3.1, 1.0), (3.16, 0.0)], "ease_in", "blink")},
                 {"channel": "face.smile", "keys": _keys([(0.5, 0.0), (1.1, 0.9), (2.0, 0.7)])},
                 {"channel": "hair.sway", "keys": _keys([(0.6, 0.0), (1.2, 0.3), (2.1, 0.1)], "ease_out", "secondary")},
             ], "contacts": [], "constraints": []},
        ],
        "environment": [{"element_id": "water_1", "kind": "water",
                         "tracks": [{"channel": "water.flow", "keys": _keys([(0.0, 0.4), (2.0, 0.6), (4.0, 0.5)], "linear")}]}],
        "interactions": [{"kind": "hug", "parties": ["nenek", "anak"], "anchor": "chest", "tolerance": 0.04}],
    }


def test_valid_ai_plan_is_used():
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: json.dumps(_ai_plan()))
    assert plan.source.startswith("ai:")
    assert plan.scene_id == "adegan_ai"
    assert plan.duration == 8.0
    assert [c.character_id for c in plan.characters] == ["nenek", "anak"]
    assert smd.validate_plan(plan) == []


def test_model_failure_falls_back():
    def boom(*args, **kwargs):
        raise TimeoutError("model lambat")
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=boom)
    assert not plan.source.startswith("ai:")
    assert smd.validate_plan(plan) == []


def test_invalid_json_falls_back():
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: "maaf saya tidak bisa")
    assert not plan.source.startswith("ai:")


def test_flickering_ai_plan_falls_back():
    data = _ai_plan()
    data["characters"][0]["tracks"][0]["keys"] = _keys([(0.2, 0.0), (0.21, 1.0), (1.0, 0.0)])
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: json.dumps(data))
    assert not plan.source.startswith("ai:")


def test_unknown_character_falls_back():
    data = _ai_plan()
    data["characters"][0]["character_id"] = "orang_asing"
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: json.dumps(data))
    assert not plan.source.startswith("ai:")


def test_missing_engine_chain_is_normalized():
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: json.dumps(_ai_plan()))
    assert plan.engine_chain[-1] == "layer"


def test_no_characters_skips_model():
    called = []
    analysis = smd.analyze_scene(narration="hanya pemandangan gunung")
    plan = sma.plan_motion_ai(analysis, duration=5.0, caller=lambda *a, **k: called.append(1) or "{}")
    assert not called
    assert plan.characters == []


def test_prompt_contains_context():
    prompt = sma.build_prompt(_analysis(), 8.0)
    assert "nenek" in prompt and "anak" in prompt
    assert "8.0" in prompt
    assert "water" in prompt
    assert "eyes.blink" in prompt


def test_extract_json_handles_fences_and_prose():
    assert sma.extract_json('Berikut rencananya:\n```json\n{"a": 1}\n```') == {"a": 1}
    assert sma.extract_json('ok {"a": {"b": 2}} selesai') == {"a": {"b": 2}}


def test_retry_uses_validator_feedback():
    calls = []

    def caller(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            data = _ai_plan()
            # key terlalu rapat -> flicker, tidak bisa diperbaiki lapisan repair
            data["characters"][0]["tracks"][0]["keys"] = _keys([(0.2, 0.0), (0.21, 1.0), (1.0, 0.0)])
            return json.dumps(data)
        return json.dumps(_ai_plan())

    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=caller)
    assert plan.source.startswith("ai:")
    assert len(calls) == 2
    assert "rejected" in calls[1]


def test_repair_deduplicates_identical_tracks():
    data = _ai_plan()
    data["characters"][1]["tracks"] = data["characters"][0]["tracks"]
    plan = sma.plan_motion_ai(_analysis(), duration=8.0, caller=lambda *a, **k: json.dumps(data))
    assert plan.source.startswith("ai:")
    signatures = [tuple(t.channel for t in c.tracks) for c in plan.characters]
    assert len(set(signatures)) == len(signatures)
