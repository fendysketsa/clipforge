"""Real CPU video evidence and fail-closed integration for free neural stages."""
import json
from pathlib import Path
import subprocess

import pytest

import free_animation as animation


@pytest.fixture
def source_video(tmp_path):
    source = tmp_path / 'source.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x96:rate=12',
                    '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000', '-t', '2',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(source)], check=True)
    return source


def test_cpu_finish_decodes_all_frames_preserves_audio_and_source(source_video, tmp_path, monkeypatch):
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path / 'data'))
    before = source_video.read_bytes()
    result = animation.run(source_video, tmp_path / 'output', mode='opencv', seconds=2)
    assert result['status'] == 'completed'
    assert result['publication_allowed'] is False and result['review_required']
    assert [stage['engine'] for stage in result['stages']] == ['opencv']
    evidence = result['stages'][0]['evidence']
    assert evidence['frames'] == evidence['decoded_frames'] == 24
    assert (evidence['width'], evidence['height']) == (160, 96)
    assert evidence['source_audio_present'] is True
    probe = animation._probe(Path(result['output']))
    assert any(stream['codec_type'] == 'audio' for stream in probe['streams'])
    assert source_video.read_bytes() == before
    assert json.loads((tmp_path / 'output/receipt.json').read_text())['status'] == 'completed'


def test_missing_gpu_stops_before_any_model_download_or_render(tmp_path, monkeypatch):
    source = tmp_path / 'source.png'; source.write_bytes(b'not used before preflight')
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.setattr(animation, 'capabilities', lambda: {'neural_ready': False, 'reason': 'CUDA unavailable'})
    monkeypatch.setattr(animation, 'finish_video', lambda *args, **kwargs: pytest.fail('Silently substituted CPU filter'))
    with pytest.raises(RuntimeError, match='CUDA unavailable'):
        animation.run(source, tmp_path / 'output', prompt='Original cartoon', mode='hybrid')
    receipt = json.loads((tmp_path / 'output/receipt.json').read_text())
    assert receipt['status'] == 'failed' and not receipt['stages']
    assert not (tmp_path / 'output/request.json').exists()


def test_hybrid_orders_both_neural_stages_before_opencv(source_video, tmp_path, monkeypatch):
    import shutil
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.setattr(animation, 'capabilities', lambda: {'neural_ready': True})
    actual_run = subprocess.run

    def run(command, **kwargs):
        if '--request' in command:
            request = json.loads(Path(command[-1]).read_text())
            out = Path(request['output_dir'])
            shutil.copy2(source_video, out / 'wan.mp4')
            (out / 'neural-stages.json').write_text(json.dumps([
                {'engine': 'sdxl_controlnet', 'network_inference': False},
                {'engine': 'wan_vace', 'network_inference': False}]))
            return subprocess.CompletedProcess(command, 0)
        return actual_run(command, **kwargs)

    monkeypatch.setattr(animation.subprocess, 'run', run)
    receipt = animation.run(source_video, tmp_path / 'hybrid', prompt='Original cartoon', seconds=2)
    assert [s['engine'] for s in receipt['stages']] == ['sdxl_controlnet', 'wan_vace', 'opencv']
    assert receipt['stages'][-1]['evidence']['source_audio_present'] is True


def test_exclusive_lock_rejects_parallel_render_ownership(tmp_path, monkeypatch):
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path))
    with animation.inference_lock():
        with pytest.raises(RuntimeError, match='owns the GPU'):
            with animation.inference_lock():
                pass


def test_input_and_existing_outputs_are_protected(source_video, tmp_path):
    with pytest.raises(ValueError, match='input media is protected'):
        animation.finish_video(source_video, source_video)
    with pytest.raises(ValueError, match='must not contain'):
        animation.run(source_video, tmp_path, mode='opencv')
    with pytest.raises(ValueError, match='1 to 5'):
        animation.run(source_video, tmp_path / 'new', mode='hybrid', seconds=6)


def test_api_rejects_escapes_and_keeps_jobs_nonpublishing(tmp_path, monkeypatch):
    import asyncio
    import httpx
    from fastapi import FastAPI
    from free_animation_api import create_router
    outputs, uploads = tmp_path / 'outputs', tmp_path / 'uploads'
    outputs.mkdir(); uploads.mkdir()
    (uploads / 'source.mp4').write_bytes(b'fixture')
    secret = tmp_path / 'outside'; secret.write_bytes(b'private')
    (uploads / 'escape').symlink_to(secret)
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path / 'data'))
    app = FastAPI(); app.include_router(create_router(outputs, uploads))
    monkeypatch.setattr(animation, 'run', lambda *args, **kwargs: {'status': 'completed', 'publication_allowed': False})
    monkeypatch.setattr(animation, 'capabilities', lambda: {'neural_ready': False, 'reason': 'Insufficient free RAM'})
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            for value in ('../outside', str(secret), 'escape'):
                response = await client.post('/api/free-animation/jobs', json={'source': value, 'mode': 'opencv'})
                assert response.status_code == 400
            response = await client.post('/api/free-animation/jobs', json={'source': 'source.mp4', 'mode': 'opencv'})
            assert response.status_code == 202
            record = (await client.get('/api/free-animation/jobs/' + response.json()['id'])).json()
            assert record['status'] == 'completed' and record['publication_allowed'] is False
            response = await client.post('/api/free-animation/jobs', json={
                'source': 'source.mp4', 'mode': 'hybrid', 'prompt': 'Original cartoon'})
            assert response.status_code == 503 and 'RAM' in response.json()['detail']
    asyncio.run(exercise())


def test_long_hybrid_splits_scene_with_transition_inside_five_second_limit(monkeypatch):
    import long_animate
    monkeypatch.setenv('LONG_ANIMATE_VIDEO_PROVIDER', 'free_hybrid')
    monkeypatch.setenv('LONG_ANIMATE_TRANSITION_SECONDS', '0.4')
    board = long_animate._fallback_storyboard(
        'Seorang anak mengayuh sepeda menuju taman. Ia bertemu teman yang berjalan di tepi jalan. '
        'Mereka berhenti dan saling menyapa dengan ramah.')
    for scene in board.scenes:
        scene.duration = 14
    shots = long_animate.plan_storyboard_shots(board)
    assert all(1 <= shot.duration <= 5 for shot in shots)
    assert sum(shot.duration for shot in shots) == pytest.approx(14 * len(board.scenes) + .4 * (len(shots) - 1))


def test_long_hybrid_rejects_paid_image_endpoint_before_neural_probe(monkeypatch):
    import long_animate
    monkeypatch.setenv('LONG_ANIMATE_VIDEO_PROVIDER', 'free_hybrid')
    monkeypatch.setenv('LONG_ANIMATE_IMAGE_BASE_URL', 'https://api.openai.com/v1')
    monkeypatch.setattr(animation, 'capabilities', lambda: pytest.fail('Neural preflight ran before billing check'))
    with pytest.raises(long_animate.LongAnimateVideoError, match='remote image APIs are not allowed'):
        long_animate.require_motion_video_provider()


def test_capabilities_does_not_call_insufficient_ram_ready(monkeypatch, tmp_path):
    monkeypatch.setenv('FREE_ANIMATION_DATA_DIR', str(tmp_path))
    def probe(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
            'cuda_available': True, 'dependencies_ready': True, 'resource_ready': False,
            'available_ram_gib': 3.0, 'gpu_total_gib': 4.0}), stderr='')
    monkeypatch.setattr(animation.subprocess, 'run', probe)
    result = animation.capabilities()
    assert result['opencv_ready'] and not result['neural_ready']
    assert 'Insufficient' in result['reason']
    assert not any(result['model_snapshots_present'].values())


def test_long_hybrid_uses_distinct_workspace_for_each_shot(tmp_path, monkeypatch):
    import long_animate
    monkeypatch.setenv('LONG_ANIMATE_VIDEO_PROVIDER', 'free_hybrid')
    source = tmp_path / 'source.png'; source.write_bytes(b'fixture')
    paths = []
    def render(source, directory, **kwargs):
        paths.append(directory)
        return {'output': str(directory / 'final.mp4')}
    monkeypatch.setattr(animation, 'run', render)
    from types import SimpleNamespace
    monkeypatch.setattr(long_animate, '_focused_video_generation_prompt', lambda shot: 'Original cartoon')
    for index in (1, 2):
        shot = SimpleNamespace(index=index, duration=3, motion_provider='')
        long_animate.generate_motion_video(shot, source, tmp_path)
        assert shot.motion_provider == 'local_free_sdxl_controlnet_wan_vace_opencv'
    assert len(set(paths)) == 2
