import shutil
import subprocess
import wave

import pytest

import api
import short_editorial_followup as followup


SOURCE = "Papan bawah bergerak lalu roda berhenti ketika tuas ditarik, dan muatan turun perlahan."


def plan_payload():
    return {
        "source_quote": "roda berhenti ketika tuas ditarik",
        "panels": [
            {"label": "Tuas dan roda", "narration": "Perhatikan tuas sebagai kendali sebelum muatan diturunkan."},
            {"label": "Urutan kerja", "narration": "Dengan urutan ini kita bisa membedakan pengereman dari penurunan muatan."},
        ],
    }


def test_unsupported_quote_and_duplicated_narration_are_held():
    plan = plan_payload()
    assert followup.validate_plan(plan, SOURCE)["source_quote"] == plan["source_quote"]
    with pytest.raises(ValueError, match="Kutipan"):
        followup.validate_plan({**plan, "source_quote": "Ada tokoh lain yang menarik tuasnya"}, SOURCE)
    plan["panels"][1]["narration"] = plan["panels"][0]["narration"]
    with pytest.raises(ValueError, match="berulang"):
        followup.validate_plan(plan, SOURCE)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg unavailable")
def test_join_uses_measured_speech_and_keeps_subtitles_on_the_final_timeline(tmp_path, monkeypatch):
    media = tmp_path / "test.mp4"
    captions = media.with_suffix(".srt")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=blue:size=360x640:rate=30", "-f", "lavfi", "-i", "sine=frequency=350",
                    "-t", "2", "-c:v", "libx264", "-threads", "1", "-c:a", "aac",
                    str(media)], check=True)
    captions.write_text("1\n00:00:00,000 --> 00:00:01,800\nCuplikan uji\n", encoding="utf-8")
    plan = followup.validate_plan(plan_payload(), SOURCE)

    def fake_voice(text, path):
        with wave.open(str(path), "wb") as voice:
            voice.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            voice.writeframes((b"\x00\x08\x00\xf8" * 12000))

    monkeypatch.setattr(followup, "_local_speech", fake_voice)
    original = media.read_bytes()
    with pytest.raises(ValueError, match="tidak muat"):
        followup.append_explanation(media, captions, plan, source_id="ABCDEFGHIJK", maximum=4)
    assert media.read_bytes() == original
    audit = followup.append_explanation(media, captions, plan, source_id="ABCDEFGHIJK", maximum=12)
    assert audit["status"] == "rendered"
    assert followup.has_rendered_timeline(audit, "ABCDEFGHIJK")
    assert audit["panels"][0]["end_seconds"] == audit["panels"][1]["start_seconds"]
    assert 5.3 <= audit["output_duration_seconds"] <= 5.8
    assert all(beat["narration"] in captions.read_text() for beat in audit["panels"])
    assert not list(tmp_path.glob(".editorial-*"))


def test_short_requested_in_two_parts_must_have_rendered_proof_for_the_same_source(monkeypatch):
    request = api.ClipJobRequest(url="https://www.youtube.com/watch?v=ABCDEFGHIJK", editorial_followup=True)
    job = api.ClipJob(id="job", request=request, status="completed", created_at=api.now_iso(), updated_at=api.now_iso())
    clip = api.ClipFile(name="cut.mp4", url="/outputs/cut.mp4", size_bytes=1)
    proof = {"version": 1, "status": "rendered", "original_visuals": "authored_diagram",
             "voice": "espeak_local_indonesian", "source_end_seconds": 20, "output_duration_seconds": 28,
             "panels": [{"start_seconds": 20, "end_seconds": 24}, {"start_seconds": 24, "end_seconds": 28}]}
    monkeypatch.setattr(api, "clip_sidecar_payload", lambda _: {"editorial_followup": proof})
    assert api.youtube_followup_issue(job, clip)
    proof["source_video_id"] = "ABCDEFGHIJK"
    assert api.youtube_followup_issue(job, clip) is None
    proof["panels"][1]["start_seconds"] = 7
    assert api.youtube_followup_issue(job, clip)
    proof["status"] = "held"
    assert api.youtube_followup_issue(job, clip)
