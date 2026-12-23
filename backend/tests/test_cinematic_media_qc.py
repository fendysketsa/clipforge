"""Decode real synthetic regressions: camera motion cannot certify subject motion."""
import json
import subprocess

import cv2
import numpy as np
import pytest

from cinematic_media_qc import inspect_master, inspect_shot, require_shot, verify_shot


def clip(tmp_path, kind, *, rate=30, frames=60):
    path = tmp_path / (kind + '.mp4')
    rng = np.random.default_rng(7)
    background = rng.integers(70, 180, (144, 256, 3), dtype=np.uint8)
    background = cv2.GaussianBlur(background, (9, 9), 0)
    for x in range(10, 250, 25):
        cv2.rectangle(background, (x, 5), (x+10, 130), (50, 110, 160), 2)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), rate, (256, 144))
    for index in range(frames):
        image = background.copy()
        if kind == 'camera':
            scale = 1 + .07*index/max(1, frames-1)
            matrix = cv2.getRotationMatrix2D((128, 72), 0, scale)
            image = cv2.warpAffine(image, matrix, (256, 144), borderMode=cv2.BORDER_REFLECT)
        elif kind in ('subject', 'frozen_tail', 'flicker'):
            t = min(index, 25) if kind == 'frozen_tail' else index
            x = round(110+50*np.sin(t/rate*4))
            cv2.circle(image, (x, 70), 18, (40, 60, 220), -1)
            if kind == 'flicker' and (index//8) % 2:
                image = np.clip(image.astype(float)+60, 0, 255).astype(np.uint8)
        elif kind == 'black':
            image[:] = 0
        writer.write(image)
    writer.release()
    return path


@pytest.mark.parametrize('kind', ['still', 'camera', 'frozen_tail', 'black', 'flicker'])
def test_bad_real_decoded_shots_are_held(tmp_path, kind):
    path = clip(tmp_path, kind)
    result = inspect_shot(path, expected_frames=60)
    assert result['decoded_frames'] == 60
    assert not result['passed'], result
    from facebook_visual_quality import VisualQualityRejected
    with pytest.raises(VisualQualityRejected):
        require_shot(path, expected_frames=60)


def test_local_object_motion_passes_without_claiming_semantic_identity(tmp_path):
    path = clip(tmp_path, 'subject')
    result = inspect_shot(path, expected_frames=60)
    assert result['passed'], result
    assert result['publication_allowed'] is False
    verify_shot(path, result)
    path.write_bytes(path.read_bytes() + b'changed')
    with pytest.raises(ValueError):
        verify_shot(path, result)


def test_frame_loss_is_detected_even_when_stream_can_play(tmp_path):
    assert not inspect_shot(clip(tmp_path, 'subject'), expected_frames=61)['passed']


def test_duplicate_metrics_measure_a_common_time_distance_at_30_and_60_fps(tmp_path):
    source = clip(tmp_path, 'frozen_tail')
    fast = tmp_path / 'repeat_60fps.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(source), '-vf', 'fps=60', '-c:v', 'libx264',
                    '-crf', '0', '-threads', '1', str(fast)], capture_output=True, check=True)
    baseline = inspect_shot(source, expected_frames=60)
    doubled = inspect_shot(fast, expected_frames=120)
    assert doubled['decoded_frames'] == 120
    assert not doubled['passed']
    assert doubled['duplicate_ratio'] == baseline['duplicate_ratio']
    assert doubled['longest_duplicate_seconds'] == baseline['longest_duplicate_seconds']


@pytest.mark.parametrize('seconds,rate,channels,passed', [(2, 48000, 2, True), (3.2, 24000, 1, False)])
def test_master_stream_durations_cannot_hide_under_container_duration(tmp_path, seconds, rate, channels, passed):
    output = tmp_path / 'master.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=256x144:rate=30:duration=2',
        '-f', 'lavfi', '-i', f'sine=frequency=400:sample_rate={rate}:duration={seconds}',
        '-c:v', 'libx264', '-threads', '1', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_trc', 'bt709',
        '-color_primaries', 'bt709', '-c:a', 'aac', '-ac', str(channels),
        str(output)], capture_output=True, check=True)
    result = inspect_master(output, expected_frames=60, size=(256, 144), film_delivery=True, check_motion=True)
    assert result['passed'] is passed, result
    assert result['decoded_frames'] == 60
    assert result['audio_peak_dbfs'] < 0
    assert -30 <= result['max_audio_dbfs'] <= -.1
    if not passed:
        assert result['av_difference_seconds'] > 1
        assert result['audio_seconds'] >= seconds  # Narration was never truncated.


def test_combined_master_scan_rejects_frozen_video_and_missing_timeline_frames(tmp_path):
    output = tmp_path / 'frozen.mp4'
    subprocess.run([
        'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=red:s=256x144:r=60:d=2',
        '-f', 'lavfi', '-i', 'sine=sample_rate=48000:duration=2',
        '-c:v', 'libx264', '-threads', '1', '-c:a', 'aac', '-ac', '2', str(output),
    ], capture_output=True, check=True)
    result = inspect_master(output, expected_frames=121, expected_fps=60,
                            size=(256, 144), check_motion=True)
    assert result['decoded_frames'] == 120
    assert not result['passed']
    assert any('membeku' in issue for issue in result['issues'])
    assert any('kehilangan frame' in issue for issue in result['issues'])
