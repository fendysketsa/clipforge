"""Narration selection, full speech timing, and the production render boundary."""
import json
import shutil

import numpy as np
import pytest

from cinematic import audio
from cinematic.director import author_storyboard


def story():
    return author_storyboard('Anak jatuh dari sepeda lalu dibantu orang lain', use_llm=False)[0]


def fake_speech(monkeypatch, seconds):
    monkeypatch.setattr(audio, '_local_speech', lambda *args: None)
    monkeypatch.setattr(audio, '_decode', lambda path: np.full(int(audio.RATE * seconds), 0.1, dtype=np.float32))


def test_offline_voice_never_imports_online_client_and_records_provider(tmp_path, monkeypatch):
    fake_speech(monkeypatch, 7.25)
    monkeypatch.setattr(audio.asyncio, 'run', lambda *args: pytest.fail('Offline voice tried an online client'))
    board = story()
    path, durations = audio.build_audio(board, tmp_path, provider='espeak')
    assert path.is_file() and all(value == 7.25 for value in durations)
    assert all(scene.duration >= 7.75 for scene in board.scenes)
    report = json.loads((tmp_path / 'audio-production.json').read_text())
    assert report['provider'] == 'espeak' and report['network_required'] is False
    assert report['quality'] == 'synthetic_offline'


def test_fractional_scene_durations_cannot_accumulate_audio_video_drift(tmp_path, monkeypatch):
    import wave
    fake_speech(monkeypatch, 2.01)
    board=story()
    for scene in board.scenes:scene.duration=3.015
    path,_=audio.build_audio(board,tmp_path,provider='espeak')
    frame_count=sum(round(scene.duration*30) for scene in board.scenes)
    with wave.open(str(path)) as stream:
        assert stream.getnframes()==frame_count*(audio.RATE//30)
    assert all(scene.duration>=3.015 for scene in board.scenes)


def test_long_speech_is_held_without_truncating_or_mutating_scene_lengths(tmp_path, monkeypatch):
    fake_speech(monkeypatch, 30.1)
    board = story()
    before = [scene.duration for scene in board.scenes]
    with pytest.raises(RuntimeError, match='Speech was not truncated'):
        audio.build_audio(board, tmp_path, provider='espeak')
    assert [scene.duration for scene in board.scenes] == before
    assert not (tmp_path / 'mixed.wav').exists()


@pytest.mark.parametrize('seconds', [0, 1])
def test_empty_or_silent_voice_is_held(tmp_path, monkeypatch, seconds):
    fake_speech(monkeypatch, seconds)
    monkeypatch.setattr(audio, '_decode', lambda path: np.zeros(int(audio.RATE * seconds), dtype=np.float32))
    with pytest.raises(RuntimeError, match='empty or silent'):
        audio.build_audio(story(), tmp_path, provider='espeak')


def test_unknown_provider_and_missing_offline_engine_fail_explicitly(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match='edge or espeak'):
        audio.tts_provider('paid_api')
    monkeypatch.setattr(audio.shutil, 'which', lambda name: None)
    with pytest.raises(RuntimeError, match='standard Docker image'):
        audio._local_speech('Halo Indonesia.', tmp_path / 'voice.wav')


def test_production_compiles_measured_speech_timing_before_render(tmp_path, monkeypatch):
    from cinematic import pipeline, production
    from cinematic.compiler import compile_storyboard
    board = story()
    monkeypatch.setattr(production, 'verify_backend', lambda: {})
    monkeypatch.setattr(production, 'acceptance_gate', lambda path: {})

    def measured(board, work, *, provider=None):
        assert provider == 'espeak'
        for scene in board.scenes:
            scene.duration = 12.75
        return work / 'mixed.wav', [12.25] * len(board.scenes)

    class RenderObserved(Exception):
        pass

    def render(job, work, **kwargs):
        expected = compile_storyboard(board)
        assert job['shots'] == expected
        assert sum(shot['duration'] for shot in job['shots']) == pytest.approx(12.75 * len(board.scenes))
        raise RenderObserved

    monkeypatch.setattr(pipeline, 'build_audio', measured)
    monkeypatch.setattr(production, 'render_job', render)
    with pytest.raises(RenderObserved):
        pipeline.generate_from_storyboard(board, tmp_path, tts='espeak')


@pytest.mark.skipif(not shutil.which('espeak-ng'), reason='Installed in the normal Docker image')
def test_real_indonesian_offline_voice_decodes_to_non_silent_audio():
    assert audio.verify_local_voice()['network_required'] is False
