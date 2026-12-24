"""Check the authored demo against the same baked poses used by the renderer."""

from math import dist

import numpy as np
import pytest

from cinematic import local_voice
from cinematic.local_director import IDEA, Settings, preset
from cinematic.local_film import performance, scene_plan
from film_motion import ACTOR_GAP, ARM, FOREARM, GROUND, SHIN, THIGH
from local_character_motion import ANIMATION_FPS


@pytest.fixture(scope="module", params=[("16:9", 24), ("9:16", 30)])
def demo(request):
    aspect, fps = request.param
    options = Settings(idea=IDEA, demo=True, profile="low", aspect=aspect, fps=fps)
    direction = preset(options)
    plan = scene_plan(options, direction)
    frames, _, report, _ = performance(options, direction, plan)
    stages = [frame["production_scene"] for frame in frames]
    return options, plan, stages, report


def test_demo_clock_and_actor_continuity(demo):
    options, plan, stages, report = demo
    assert report["samples"] == len(stages) == 15 * ANIMATION_FPS
    assert report["actor_ids"] == ["CHAR_001", "CHAR_002"]
    assert plan["expected_frames"] == 15 * options.fps
    assert sum(shot["count"] for shot in plan["shots"]) == plan["expected_frames"]
    assert plan["size"] == ([640, 360] if options.aspect == "16:9" else [360, 640])
    assert [shot["camera"] for shot in plan["shots"]] == ["wide", "tracking", "medium", "reaction"]

    cursor = 0
    for shot in plan["shots"]:
        assert shot["start"] == cursor
        frame = stages[shot["source_start"]]["direction_frame"]
        assert frame["camera"] == shot["camera"]
        assert frame["lead"] == report["actor_ids"][shot["lead"] - 1]
        cursor += shot["count"]

    identities = [(actor["id"], actor["portrait"], actor["shirt"]) for actor in stages[0]["actors"]]
    assert identities[0][1:] != identities[1][1:]
    for stage in stages:
        first, second = stage["actors"]
        assert [(actor["id"], actor["portrait"], actor["shirt"]) for actor in (first, second)] == identities
        assert second["x"] - first["x"] >= ACTOR_GAP


def test_demo_walk_has_fixed_bones_and_world_space_foot_contact(demo):
    _, _, stages, _ = demo
    for actor_index in (0, 1):
        series = [stage["actors"][actor_index] for stage in stages]
        assert abs(series[0]["x"] - series[7 * ANIMATION_FPS]["x"]) > 60
        assert all(actor["x"] == series[-1]["x"] for actor in series[8 * ANIMATION_FPS:])

        previous_legs = None
        swing_sides = set()
        passing_sides = set()
        for actor in series:
            pose = actor["body_pose"]
            legs = pose["legs"]
            assert any(leg["planted"] for leg in legs)
            for limbs, lengths in ((legs, (THIGH, SHIN)), (pose["arms"], (ARM, FOREARM))):
                for limb in limbs:
                    assert dist(limb["root"], limb["joint"]) == pytest.approx(lengths[0])
                    assert dist(limb["joint"], limb["end"]) == pytest.approx(lengths[1])
            for leg in legs:
                assert leg["end"][1] <= GROUND
                if not leg["planted"]:
                    swing_sides.add(leg["side"])
                    other = legs[1] if leg["side"] < 0 else legs[0]
                    if pose["facing"]*(leg["end"][0]-other["end"][0]) > 8:
                        passing_sides.add(leg["side"])
            if previous_legs:
                for previous, current in zip(previous_legs, legs, strict=True):
                    if previous["planted"] and current["planted"]:
                        assert dist(previous["end"], current["end"]) < 0.1
            previous_legs = legs
        assert swing_sides == {-1, 1}
        assert passing_sides == swing_sides


def test_demo_wave_and_reaction_have_independent_timing(demo):
    _, _, stages, _ = demo
    first, second = ([stage["actors"][index]["body_pose"] for stage in stages] for index in (0, 1))

    def at(series, seconds):
        return series[round(seconds * ANIMATION_FPS)]

    def hand_height(pose):
        return min(arm["end"][1] for arm in pose["arms"])

    assert at(first, 8)["attention"] - at(first, 7)["attention"] > 0.5
    assert at(second, 10)["attention"] - at(second, 8)["attention"] > 0.5
    for series in (first, second):
        assert at(series, 7)["head_turn"] > .35
        assert at(series, 7)["torso_turn"] > .25
    assert hand_height(at(first, 9)) < hand_height(at(first, 7)) - 100
    assert hand_height(at(first, 11)) == pytest.approx(hand_height(at(first, 7)), abs=10)
    assert hand_height(at(second, 9)) == pytest.approx(hand_height(at(second, 7)), abs=10)
    assert at(first, 9)["tension"] < 0 and at(second, 10)["tension"] < 0
    assert at(second, 11)["tilt"] - at(second, 11.78)["tilt"] > 4
    wave = at(first, 9)["arms"][1]
    assert wave["joint"][0] > wave["root"][0] + 52
    assert wave["end"][1] < wave["root"][1] < wave["joint"][1]

    first_blinks, second_blinks = (
        {index for index, pose in enumerate(poses) if pose["blink"] < 0.5}
        for poses in (first, second)
    )
    assert first_blinks and second_blinks and first_blinks != second_blinks


def test_demo_standing_pose_keeps_legs_near_extension(demo):
    _, _, stages, _ = demo
    for stage in stages[8 * ANIMATION_FPS:]:
        for actor in stage["actors"]:
            for leg in actor["body_pose"]["legs"]:
                assert leg["planted"]
                assert dist(leg["root"], leg["end"]) > .975 * (THIGH + SHIN)


def test_wave_and_reply_follow_the_measured_pcm(monkeypatch):
    voice_class = local_voice.PocketFilmSpeech

    def prepared_voice(lines, *_args, **_kwargs):
        voice = object.__new__(voice_class)
        voice.samples = {}
        for speaker, text in lines:
            pcm = np.zeros(local_voice.RATE*2, dtype=np.float32)
            pcm[:10] = .1
            for start, stop in ((.25, .70), (.93, 1.55)):
                begin, end = round(start*local_voice.RATE), round(stop*local_voice.RATE)
                pcm[begin:end] = .15*np.sin(np.arange(end-begin)*.09)
            voice.samples[speaker, text] = pcm
        return voice

    monkeypatch.setattr(local_voice, "PocketFilmSpeech", prepared_voice)
    options = Settings(idea=IDEA, demo=True, audio="local_voice")
    direction = preset(options)
    frames, _, report, cues = performance(options, direction, scene_plan(options, direction))
    assert [cue["text"] for cue in cues] == ["Nara! Selamat sore.", "Sore, Raka. Hati-hati di jalan."]
    actors = [frame["production_scene"]["actors"] for frame in frames]
    onsets = [next(i for i, pair in enumerate(actors) if pair[actor]["body_pose"]["speaking"])
              for actor in (0, 1)]
    assert report["speaker_frames"] > ANIMATION_FPS
    assert abs(cues[0]["start"]*ANIMATION_FPS-onsets[0]) <= 1
    assert onsets[0]/ANIMATION_FPS == pytest.approx(7.87, abs=.04)
    assert not actors[onsets[0]+30][0]["body_pose"]["speaking"]
    assert actors[onsets[0]+30][0]["body_pose"]["mouth"] == [0, 0, 0]
    arm = actors[onsets[0]+6][0]["body_pose"]["arms"][1]
    assert arm["end"][1] < arm["root"][1] < arm["joint"][1]
    before_nod = actors[onsets[1]-14][1]["body_pose"]["tilt"]
    stressed = actors[onsets[1]+14][1]["body_pose"]["tilt"]
    assert before_nod-stressed > 4
