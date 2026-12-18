import json

import long_animate as la


class _Logger:
    def __init__(self):
        self.messages = []

    def info(self, *args):
        self.messages.append(("info", args))

    def warning(self, *args):
        self.messages.append(("warning", args))


def _storyboard():
    scenes = [
        la.AnimateScene(index=1, title="Gunung", narration="Nenek tersenyum dan mengangguk.",
                        visual_prompt="", on_screen_text="", camera_motion="", color_mood="", narrative_role="", duration=4.0),
        la.AnimateScene(index=2, title="Sungai", narration="Air sungai mengalir, daun tertiup angin.",
                        visual_prompt="", on_screen_text="", camera_motion="", color_mood="", narrative_role="", duration_hint=3.0),
    ]
    return la.AnimateStoryboard(title="Uji", hook="", core_message="", art_bible="", character_bible="", scenes=scenes)


def test_motion_director_hook_writes_plans(tmp_path):
    logger = _Logger()
    la._write_motion_director_plans(_storyboard(), tmp_path, logger)
    files = sorted((tmp_path / "motion_director").glob("*.motion.json"))
    assert [f.name for f in files] == ["scene_01.motion.json", "scene_02.motion.json"]
    plan = json.loads(files[0].read_text())
    assert plan["scene_id"] == "scene_01"
    assert plan["duration"] == 4.0
    assert plan["engine_chain"][-1] == "layer"
    assert any(level == "info" for level, _ in logger.messages)


def test_motion_director_hook_never_breaks_render(tmp_path, monkeypatch):
    import scene_motion_director as smd
    logger = _Logger()

    def boom(*args, **kwargs):
        raise RuntimeError("planner rusak")

    monkeypatch.setattr(smd, "plan_motion", boom)
    la._write_motion_director_plans(_storyboard(), tmp_path, logger)  # tidak boleh raise
    assert any(level == "warning" for level, _ in logger.messages)
    assert not list((tmp_path / "motion_director").glob("*.motion.json"))


def _shot(duration=2.0):
    return la.AnimateShot(index=1, scene_index=1, shot_index=1, shot_count=1, title="Uji",
                          narration="Anak tersenyum", visual_prompt="", on_screen_text="",
                          camera_motion="", color_mood="", duration=duration)


def test_generate_motion_video_uses_director(monkeypatch, tmp_path):
    import scene_motion_executor as sme
    monkeypatch.setenv("LONG_ANIMATE_VIDEO_PROVIDER", "local_free")
    monkeypatch.setenv("LONG_ANIMATE_MOTION_DIRECTOR_VIDEO", "1")
    image = tmp_path / "frame.png"
    image.write_bytes(b"x")
    monkeypatch.setattr(sme, "direct_scene", lambda *a, **k: {"video": str(tmp_path / "gerak.mp4")})
    shot = _shot()
    result = la.generate_motion_video(shot, image, tmp_path)
    assert result == tmp_path / "gerak.mp4"
    assert shot.motion_provider == "local_motion_director"


def test_generate_motion_video_falls_back_when_director_fails(monkeypatch, tmp_path):
    import scene_motion_executor as sme
    monkeypatch.setenv("LONG_ANIMATE_VIDEO_PROVIDER", "local_free")
    monkeypatch.setenv("LONG_ANIMATE_MOTION_DIRECTOR_VIDEO", "1")
    monkeypatch.setenv("LONG_ANIMATE_FREE_STOCK_ENABLED", "0")
    image = tmp_path / "frame.png"
    image.write_bytes(b"x")

    def boom(*args, **kwargs):
        raise RuntimeError("render gagal")

    monkeypatch.setattr(sme, "direct_scene", boom)
    shot = _shot()
    assert la.generate_motion_video(shot, image, tmp_path) is None
    assert shot.motion_provider == "local_z_image_cinematic"
