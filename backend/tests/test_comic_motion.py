import math
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import comic_motion as motion


def test_ease_is_clamped_and_hits_both_ends():
    assert motion.ease(-1) == 0 and motion.ease(0) == 0
    assert motion.ease(.5) == .5
    assert motion.ease(1) == 1 and motion.ease(2) == 1


def test_camera_keeps_scale_when_start_and_end_zoom_match():
    camera = motion.Camera(start_zoom=1.06, end_zoom=1.06,
                           start_center=(.4, .5), end_center=(.6, .5))
    assert camera.at(0)[0] == camera.at(1)[0] == 1.06
    assert camera.at(0)[1] == .4 and camera.at(1)[1] == .6
    assert camera.at(0)[2] == camera.at(1)[2] == .5


def test_warp_regions_leaves_pixels_outside_the_ellipse_untouched():
    base = Image.new('RGB', (120, 120), 'white')
    ImageDraw.Draw(base).ellipse((50, 50, 70, 70), fill='black')
    moved = motion.warp_regions(base, [motion.Region((60, 60), (25, 25), dy=6)])
    assert moved.getpixel((2, 2)) == base.getpixel((2, 2))
    assert moved.getpixel((115, 115)) == base.getpixel((115, 115))
    assert np.asarray(moved).astype(int).sum() != np.asarray(base).astype(int).sum()


def test_warp_regions_identity_returns_the_same_picture():
    base = Image.new('RGB', (80, 80), '#c8b89a')
    assert motion.warp_regions(base, [motion.Region((40, 40), (30, 30))]).tobytes() == base.tobytes()


def test_speech_envelope_tracks_loud_and_quiet_parts():
    rate, fps = 24000, 30
    quiet = np.zeros(rate, dtype=np.float32)
    tone = .5 * np.sin(2 * math.pi * 220 * np.arange(rate) / rate).astype(np.float32)
    envelope = motion.speech_envelope(np.concatenate([quiet, tone]), 60, fps=fps, rate=rate)
    assert len(envelope) == 60
    assert envelope[:20].max() < .05
    assert envelope[40:].min() > .3


def test_caption_position_moves_between_top_and_bottom():
    size = (200, 400)
    top = motion.caption_layer('Halo dunia', size, position='top')
    bottom = motion.caption_layer('Halo dunia', size, position='bottom')
    assert top.getbbox()[1] < 60
    assert bottom.getbbox()[3] > 300


def test_frame_stream_yields_the_requested_count_and_size(tmp_path):
    source = tmp_path / 'panel.png'
    Image.new('RGB', (180, 320), '#e8dcc0').save(source)
    frames = list(motion.frame_stream(source, .5, camera=motion.Camera(), fps=10,
                                     size=(90, 160), caption='Halo'))
    assert len(frames) == 5
    assert all(frame.size == (90, 160) for frame in frames)


def test_animate_encodes_narration_and_returns_metadata(tmp_path):
    source = tmp_path / 'panel.png'
    Image.new('RGB', (180, 320), '#e8dcc0').save(source)
    audio = tmp_path / 'voice.wav'
    rate = 24000
    with wave.open(str(audio), 'wb') as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        samples = (.3 * np.sin(2 * math.pi * 180 * np.arange(rate) / rate) * 32767).astype('<i2')
        stream.writeframes(samples.tobytes())
    out = tmp_path / 'clip.mp4'
    result = motion.animate(source, audio, out, caption='Halo', size=(90, 160), fps=10)
    assert out.is_file() and out.stat().st_size > 0
    assert result['frames'] == round(result['duration'] * 10)
    assert result['size'] == [90, 160]
