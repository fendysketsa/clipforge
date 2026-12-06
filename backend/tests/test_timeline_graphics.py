import json
import shutil
import subprocess

import pytest

import clipper
from timeline_graphics import progress_filter, verify_installation


def test_startup_readiness_runs_the_real_graph():
    if not shutil.which('ffmpeg'):
        pytest.skip('FFmpeg unavailable')
    verify_installation()


@pytest.mark.parametrize('width,height,y', [(1080, 1920, 1916), (1920, 1080, 1072)])
def test_progress_bar_grows_on_real_frames_without_truncating_input(tmp_path, width, height, y):
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        pytest.skip('FFmpeg unavailable')
    output = tmp_path / 'progress.mkv'
    subprocess.run([ffmpeg, '-v', 'error', '-y', '-filter_threads', '2',
        '-filter_complex_threads', '2', '-f', 'lavfi', '-i', f'color=black:s={width}x{height}:r=5:d=1.4',
        '-vf', progress_filter(.8, width=width, y=y, height=4, color='red@0.8'),
        '-c:v', 'ffv1', str(output)], capture_output=True, check=True, timeout=20)
    probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_format',
        '-show_streams', '-of', 'json', str(output)], timeout=5))
    assert float(probe['format']['duration']) == pytest.approx(1.4, abs=.02)
    pixels = subprocess.check_output([ffmpeg, '-v', 'error', '-i', str(output),
        '-vf', f'crop={width}:4:0:{y}', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], timeout=10)
    stride = width * 4 * 3
    frames = [pixels[n:n + stride] for n in range(0, len(pixels), stride)]
    assert len(frames) == 7
    red_widths = [sum(frame[x * 3] > 100 for x in range(width)) for frame in frames]
    assert red_widths[0] <= 4
    assert width * .15 < red_widths[1] < width * .4
    assert red_widths[3] > width * .65
    assert red_widths[-1] > width * .98
    assert red_widths == sorted(red_widths)


@pytest.mark.parametrize('kind', ['border', 'particles', 'conversation_pulse', 'civic_context',
    'reverent_reference', 'historical_timeline', 'practical_guidance', 'short', 'long'])
def test_production_graphics_execute_on_native_ffmpeg(kind):
    if not shutil.which('ffmpeg'):
        pytest.skip('FFmpeg unavailable')
    width, height = (1920, 1080) if kind == 'long' else (1080, 1920)
    if kind == 'border': graph = ','.join(clipper.modern_gradient_border_filters('#FF0000', '#00FFFF'))
    elif kind == 'particles': graph = ','.join(clipper.intro_particle_burst_filters('#FF0000', '#00FFFF'))
    elif kind == 'short': graph = clipper.clean_detail_edit_filter(1.4, '', show_text_overlays=False)
    elif kind == 'long': graph = clipper.landscape_compilation_edit_filter(1.4, '', section_number=1,
        section_count=1, show_text_overlays=False)
    else: graph = ','.join(clipper.topic_motion_overlay_filters(1.4, {'motion_style': kind}, [.4]))
    result = subprocess.run(['ffmpeg', '-v', 'error', '-filter_threads', '2', '-filter_complex_threads', '2',
        '-f', 'lavfi', '-i', f'color=black:s={width}x{height}:r=5:d=1.4',
        '-vf', graph, '-f', 'null', '-'], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
