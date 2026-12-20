import io
from pathlib import Path
import time
import wave

import cv2
from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from image_motion_api import create_router
from image_motion_render import camera_frame, frame_for, prepare_layers
from image_motion_scene import Actor, Scene, analyze, open_image
from image_motion_timeline import Shot, Timeline, as_motion, compile_timeline


def synthetic(position=42):
    image = np.full((240, 150, 3), (36, 51, 68), np.uint8)
    cv2.rectangle(image, (0, 15), (149, 28), (239, 206, 151), -1)
    cv2.circle(image, (position, 77), 23, (180, 206, 234), -1)
    cv2.rectangle(image, (position - 24, 102), (position + 23, 188), (178, 93, 94), -1)
    cv2.circle(image, (position - 7, 76), 3, (24, 28, 33), -1)
    cv2.circle(image, (position + 7, 76), 3, (24, 28, 33), -1)
    cv2.line(image, (position - 5, 89), (position + 5, 89), (50, 39, 70), 2)
    return image


def png_bytes(image):
    stream = io.BytesIO()
    Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).save(stream, "PNG")
    return stream.getvalue()


def actor_at(position):
    px = position / 150
    return Actor(id="actor", label="Tokoh", bbox=(px - .19, .20, px + .19, .83), action="nod",
                 mask=[(px - .15, .23), (px + .14, .23), (px + .17, .80), (px - .17, .80)],
                 anchors={"head": (px, .31), "eye_l": (px + .05, .317), "eye_r": (px - .05, .317),
                          "mouth": (px, .37), "torso": (px, .52)})


@pytest.mark.parametrize("position", [42, 106])
def test_independent_motion_keeps_the_shelf_and_other_side_fixed(position):
    image = synthetic(position)
    scene = Scene(actors=[actor_at(position)])
    base, layers, _notes = prepare_layers(image, scene)
    timeline = Timeline.model_validate({"tracks": [
        {"subject": "actor", "channel": "head.nod", "keys": [{"time": 0, "value": 0}, {"time": 1, "value": 1}]},
    ]})
    tracks = {"actor": [as_motion(timeline.tracks[0])]}
    still = frame_for(base, layers, tracks, 0, 1)
    moved = frame_for(base, layers, tracks, 1, 1)
    assert np.array_equal(still, image)
    assert np.array_equal(still[10:35], moved[10:35])
    far = slice(85, 140) if position < 75 else slice(0, 65)
    assert np.array_equal(still[:, far], moved[:, far])
    assert np.any(still[45:105] != moved[45:105])


def test_timeline_has_independent_tracks_and_validates_object_links():
    a = actor_at(42).model_copy(update={"action": "type", "anchors": {"hand_r": (.3, .6)}})
    b = actor_at(106).model_copy(update={"id": "other", "action": "type", "anchors": {"hand_r": (.7, .6)}})
    scene = Scene(actors=[a, b])
    timeline = compile_timeline(scene, 4, Timeline(), 23)
    taps = [track for track in timeline.tracks if track.channel == "hand.tap"]
    assert taps[0].keys != taps[1].keys
    assert {event.time for event in timeline.sounds} == {key.time for track in taps for key in track.keys if key.value == 1}
    with pytest.raises(ValueError, match="aktif"):
        timeline.check(Scene(actors=[a]), 4)
    with pytest.raises(ValueError, match="berurutan"):
        Timeline.model_validate({"tracks": [
            {"subject": "actor", "channel": "head.nod", "keys": [{"time": .2, "value": 1}, {"time": .1, "value": 0}]},
        ]})


def test_camera_cuts_on_the_frame_boundary():
    image = synthetic()
    shots = [Shot(start=0), Shot(start=1.8, zoom=1.8, center=(.36, .43))]
    assert np.array_equal(camera_frame(image, shots, 53 / 30, 4), image)
    assert not np.array_equal(camera_frame(image, shots, 54 / 30, 4), image)


def test_missing_face_does_not_create_a_fake_actor(monkeypatch):
    monkeypatch.setattr("scene_understanding.detect_faces", lambda image: [])
    scene = analyze(open_image(png_bytes(synthetic())), use_model=False)
    assert not scene.actors
    assert scene.notes


def test_analysis_mask_cache_is_reused_when_only_the_action_changes(tmp_path, monkeypatch):
    from image_motion_render import cached_actor_masks
    actor = actor_at(42).model_copy(update={"mask": []})
    calls = []
    def detect(image, subject):
        calls.append(subject.id)
        return np.ones(image.shape[:2], np.uint8)
    monkeypatch.setattr("image_motion_render.actor_mask", detect)
    cache = tmp_path / "masks.npz"
    image = synthetic(42)
    cached_actor_masks(image, [actor], cache)
    reused = cached_actor_masks(image, [actor.model_copy(update={"action": "tilt"})], cache)
    assert calls == [actor.id]
    assert reused[actor.id].all()
    cached_actor_masks(synthetic(106), [actor], cache)
    assert calls == [actor.id, actor.id]


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.delenv("IMAGE_MOTION_VISION_MODEL", raising=False)
    app = FastAPI()
    app.include_router(create_router(tmp_path / "data", tmp_path / "outputs"))
    with TestClient(app) as client:
        yield client


def await_job(api, url):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        job = api.get(url).json()
        if job["status"] not in {"running", "queued"}:
            return job
        time.sleep(.06)
    pytest.fail("Render timed out")


def test_project_revision_queue_cancel_preview_export_and_range(api, tmp_path):
    route = "/api/image-motion/projects"
    source = png_bytes(synthetic(106))
    storyboard = "storyboards/1234567890abcdef/scene_02.png"
    storyboard_file = tmp_path / "outputs" / storyboard
    storyboard_file.parent.mkdir(parents=True)
    storyboard_file.write_bytes(source)
    response = api.post(route, data={"storyboard_keyframe": storyboard, "aspect": "16:9"})
    assert response.status_code == 201, response.text
    state = response.json()
    url = f"{route}/{state['id']}"
    edited = state["draft"]
    edited["seconds"] = 1.2
    edited["scene"]["actors"] = [actor_at(106).model_dump(mode="json")]
    state = api.patch(url, json={**edited, "revision": 1}).json()
    assert state["revision"] == 2
    assert api.patch(url, json={**edited, "revision": 1}).status_code == 409
    assert api.get(url).json()["draft"]["scene"]["actors"][0]["anchors"]["head"][0] > .5
    assert api.post(f"{url}/renders", json={"mode": "final", "revision": 2}).status_code == 409
    long_edit = api.patch(url, json={**edited, "revision": 2, "seconds": 30}).json()
    queued = api.post(f"{url}/renders", json={"mode": "preview", "revision": long_edit["revision"]}).json()
    running_url = f"{url}/renders/{queued['id']}"
    assert api.delete(running_url).status_code == 200
    assert await_job(api, running_url)["status"] == "cancelled"
    project_directory = tmp_path / "data/projects" / state["id"]
    assert not list(project_directory.glob("renders/*/.render-*"))

    state = api.patch(url, json={**edited, "revision": long_edit["revision"]}).json()
    queued = api.post(f"{url}/renders", json={"mode": "preview", "revision": state["revision"]}).json()
    preview = await_job(api, f"{url}/renders/{queued['id']}")
    assert preview["status"] == "completed", preview
    assert preview["qc"]["decoded_frames"] == 36
    assert preview["qc"]["audio"] == "silent"
    assert (preview["qc"]["width"], preview["qc"]["height"]) == (960, 540)
    assert api.get(preview["video_url"], headers={"Range": "bytes=0-1023"}).status_code == 206
    assert api.post(f"{url}/storyboard/{preview['id']}").json()["applied"]
    storyboard_file.write_bytes(png_bytes(synthetic(42)))
    assert api.post(f"{url}/storyboard/{preview['id']}").status_code == 409
    queued = api.post(f"{url}/renders", json={
        "mode": "final", "revision": state["revision"], "preview_id": preview["id"],
    }).json()
    final = await_job(api, f"{url}/renders/{queued['id']}")
    assert final["status"] == "completed", final
    assert (final["qc"]["width"], final["qc"]["height"]) == (1920, 1080)
    assert final["publication_allowed"] is False
    assert api.get(url).json()["latest_preview"] == preview["id"]
    assert api.post(f"{url}/renders", json={
        "mode": "final", "revision": state["revision"], "preview_id": preview["id"],
    }).json()["id"] == final["id"]


def test_storyboard_renderer_uses_the_confirmed_rig_only_for_matching_keyframe(tmp_path, monkeypatch):
    import hashlib
    import long_animate
    from deployment_runtime import write_json
    from image_motion_scene import storyboard_rig_path

    monkeypatch.setattr(long_animate, "__file__", str(tmp_path / "long_animate.py"))
    monkeypatch.setattr(long_animate, "_output_geometry", lambda: ("9:16", 180, 320))
    relative = "storyboards/1234567890abcdef/scene_02.png"
    image = tmp_path / "frame.png"
    raw = png_bytes(synthetic(42))
    image.write_bytes(raw)
    scene = Scene(actors=[actor_at(42)])
    binding = storyboard_rig_path(tmp_path / "data/image-motion", relative)
    write_json(binding, {"version": 1, "image_sha256": hashlib.sha256(raw).hexdigest(),
                         "source_seconds": 2, "scene": scene.model_dump(mode="json"),
                         "timeline": Timeline().model_dump(mode="json"), "seed": 42, "intensity": 1})
    shot = long_animate.AnimateShot(
        1, 2, 1, 1, "Judul", "Narasi", "Adegan", "", "static", "neutral",
        duration=1.1, keyframe_file=relative)
    rendered = long_animate._render_storyboard_character_motion(shot, image, tmp_path)
    assert rendered.is_file()
    assert shot.motion_provider == "local_character_cutout"
    image.write_bytes(png_bytes(synthetic(106)))
    assert long_animate._render_storyboard_character_motion(shot, image, tmp_path) is None
    assert any("keyframe lama" in note for note in shot.qa_reasons)


def test_voice_extends_scene_and_timeline_only_names_the_active_speaker(api):
    root = "/api/image-motion/projects"
    project = api.post(root, files={"file": ("source.png", png_bytes(synthetic()))}).json()
    url = f"{root}/{project['id']}"
    voice = io.BytesIO()
    rate = 24000
    with wave.open(voice, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        timebase = np.arange(rate * 3 // 2) / rate
        stream.writeframes(np.int16(np.sin(2 * np.pi * 220 * timebase) * 3500).tobytes())
    audio = api.post(f"{url}/audio", data={"revision": 1}, files={"file": ("voice.wav", voice.getvalue())})
    assert audio.status_code == 200, audio.text
    project = audio.json()
    draft = project["draft"]
    draft["seconds"] = 1
    draft["scene"]["actors"] = [actor_at(42).model_dump(mode="json")]
    draft["timeline"] = {"dialogue": [{"actor": "actor", "start": 0, "end": 1.5}],
                         "captions": [{"text": "Contoh narasi", "start": 0, "end": 1.5}]}
    saved = api.patch(url, json={**draft, "revision": project["revision"]})
    assert saved.status_code == 200, saved.text
    job = api.post(f"{url}/renders", json={"mode": "preview", "revision": saved.json()["revision"]}).json()
    exported = await_job(api, f"{url}/renders/{job['id']}")
    assert exported["status"] == "completed", exported
    assert exported["qc"]["decoded_frames"] == 45
    assert exported["qc"]["audio"] == "speech"
