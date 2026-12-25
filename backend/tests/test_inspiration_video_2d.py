import subprocess

import av
import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from cinematic import video_2d
from inspiration_api import create_router
from inspiration_production import production_script_text, ProductionError
from inspiration_studio import ProjectStore, _runner_for, StageError


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    return TestClient(app), ProjectStore(tmp_path)


def fixture_video(tmp_path, rotate=False, audio=True, variable=False):
    path = tmp_path / 'test.mp4'
    cmd = ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=180x320:rate=24:duration=1']
    if audio:
        cmd += ['-f', 'lavfi', '-i', 'sine=frequency=450:duration=1', '-c:a', 'aac']
    if variable:
        cmd += ['-vf', 'select=not(eq(n\\,6))', '-fps_mode', 'vfr']
    subprocess.run(cmd + ['-c:v', 'libx264', str(path)], check=True)
    if rotate:
        rotated = tmp_path / 'phone.mov'
        flags = subprocess.check_output(['ffmpeg', '-hide_banner', '-h', 'full'])
        args = (['-display_rotation', '90', '-i', str(path)] if b'-display_rotation' in flags
                else ['-i', str(path), '-metadata:s:v:0', 'rotate=90'])
        subprocess.run(['ffmpeg', '-v', 'error', *args, '-c', 'copy', str(rotated)], check=True)
        path = rotated
    return path


def packets(path):
    with av.open(str(path)) as media:
        return [bytes(packet) for packet in media.demux(audio=0) if packet.size]


@pytest.mark.parametrize('rotate,audio,variable', [(False, True, False), (True, False, True)])
def test_convert_upload_and_resume(studio, tmp_path, rotate, audio, variable):
    client, store = studio
    video_2d.verify_installation()
    source = fixture_video(tmp_path, rotate, audio, variable)
    created = client.post('/api/inspiration/video2d', files={'video': (source.name, source.read_bytes())})
    assert created.status_code == 201, created.text
    row = created.json()
    assert list(row['stages']) == list(video_2d.STAGE_LABELS)
    url = '/api/inspiration/projects/' + row['id']
    original, preview = [client.get(url + '/frame/' + name) for name in ('original', 'cel')]
    assert original.status_code == preview.status_code == 200 and original.content != preview.content
    assert client.get(url + '/video').status_code == 404
    assert client.post(url + '/queue').status_code == 409
    assert client.get(url + '/upload-queue').json()['items'] == []
    assert client.post(url + '/run', json={'mode': 'full_auto'}).status_code == 202
    done = client.get(url).json()
    assert done['status'] == 'completed', done['stages']
    assert done['progress']['percent'] == 100
    result = client.get(url + '/video?download=true')
    assert result.status_code == 200 and 'attachment' in result.headers['content-disposition']
    movie = tmp_path / 'master.mp4'
    movie.write_bytes(result.content)
    with av.open(str(source)) as raw, av.open(str(movie)) as rendered:
        assert bool(rendered.streams.audio) == audio
        frames = list(rendered.decode(video=0))
        reference = list(raw.decode(video=0))
        assert len(frames) == len(reference) == (23 if variable else 24)
        for frame, actual in zip(reference, frames):
            assert frame.time == pytest.approx(actual.time, abs=.001)
            before = np.rot90(frame.to_ndarray(format='bgr24'), 1 if rotate else 0)
            after = actual.to_ndarray(format='bgr24')
            assert after.shape == before.shape
            # Composition follows this exact frame even when the phone was rotated.
            assert 3 < cv2.absdiff(before, after).mean() < 38
    if audio:
        assert packets(movie) == packets(source)
    assert client.post(url + '/run', json={}).status_code == 202
    assert client.get(url).json()['stages']['render']['attempts'] == 1
    folder = store.project_dir(row['id']) / 'video2d'
    (folder / 'film.mp4').write_bytes(b'corrupted')
    assert client.post(url + '/run', json={}).status_code == 202
    assert client.get(url).json()['stages']['render']['attempts'] == 2
    (folder / 'source.mp4').write_bytes(b'changed')
    assert client.post(url + '/run', json={}).status_code == 202
    assert client.get(url).json()['status'] == 'failed'
    assert client.get(url + '/video').status_code == 404


def test_no_url_download_and_no_draft_for_invalid_video(studio, monkeypatch):
    client, store = studio
    endpoint = '/api/inspiration/video2d'
    assert client.post(endpoint, json={'source_url': 'https://example.com/video.mp4'}).status_code == 422
    for name in ('file.mp4', 'file.mp3'):
        assert client.post(endpoint, files={'video': (name, b'invalid')}).status_code == 422
    monkeypatch.setattr(video_2d, 'MAX_BYTES', 2)
    assert client.post(endpoint, files={'video': ('large.mov', b'123')}).status_code == 422
    assert store.list() == []
    monkeypatch.setenv('INSPIRATION_ENABLED', 'false')
    assert client.post(endpoint, files={'video': ('file.mp4', b'')}).status_code == 503


def test_no_metadata_only_story_or_structure_in_subtitles():
    with pytest.raises(StageError, match='tanpa transkrip'):
        _runner_for('dissect')({}, {'ingest': {'title': 'Potong rambut', 'transcript': ''}})
    for value in ("Tokoh 1 menjelaskan: {'beat': 1,", '{"action":"x"}', {'beat': 1}):
        with pytest.raises(ProductionError, match='data teknis'):
            production_script_text({'scenes': [{'dialogue': [{'line': value}]}] * 3})


def test_cut_focus_is_local_and_never_dissolves_the_previous_pose():
    from cinematic.video_motion import Motion, _cut

    before = np.full((144, 192, 3), (125, 133, 43), np.uint8)
    after = np.full_like(before, (32, 58, 132))
    before[:, 25:38] = 190
    after[:, 130:146] = 184
    assert not _cut(before, before + 30)
    frames = [before] * 12 + [after] * 12
    motion = Motion(video_2d.CelShader())
    actual = list(motion.frames((i / 30, frame) for i, frame in enumerate(frames)))
    assert motion.cuts == [.4]
    assert len(actual) == len(frames)
    assert np.array_equal(actual[7], actual[0])
    assert np.array_equal(actual[16], video_2d.CelShader().draw(after))
    assert np.array_equal(actual[12][:, 31], actual[12][:, 75])
    contrasts = [float(frame[:, 131].mean() - frame[:, 115].mean()) for frame in actual[12:16]]
    assert contrasts[0] < contrasts[1] < contrasts[2] <= contrasts[3]


def test_held_frame_moves_only_along_a_verified_track():
    from cinematic.video_motion import Motion

    still = np.zeros((192, 240, 3), np.uint8)
    still[60:120, 65:125] = np.random.default_rng(0).integers(100, 235, (60, 60, 3), dtype=np.uint8)
    shifted = np.roll(still, 8, axis=1)
    motion = Motion(video_2d.CelShader())
    frames = list(motion.frames([(0, still), (.04, still), (.08, shifted)]))
    centers = [np.where(frame.mean(axis=2) > 80)[1].mean() for frame in frames]
    assert motion.steps == 1 and centers[0] + .5 < centers[1] < centers[2] - .5
    assert motion.cuts == []
    slow = Motion(video_2d.CelShader())
    list(slow.frames([(0, still), (.3, still), (.6, shifted)]))
    assert slow.steps == 0


def test_expression_mask_keeps_blinks_and_lips_on_the_source_frame():
    from cinematic.video_motion import ExpressionMask

    class Detector:
        def detect(self, image):
            return 1, np.array([[20, 20, 110, 115, 51, 62, 96, 62, 73, 82, 53, 105, 97, 105, .93]])

    tracker = ExpressionMask()
    tracker.detector = Detector()
    open_pose = np.full((160, 160, 3), 157, np.uint8)
    closed = open_pose.copy()
    for x in (51, 96):
        cv2.circle(open_pose, (x, 62), 6, (24, 24, 24), -1)
        cv2.line(closed, (x-8, 62), (x+8, 62), (24, 24, 24), 1)
    cv2.ellipse(open_pose, (75, 105), (15, 7), 0, 0, 360, (22, 26, 38), -1)
    cv2.line(closed, (62, 105), (88, 105), (22, 26, 38), 1)
    mask = tracker.locate(open_pose)
    assert mask[62, 51] == mask[62, 96] == mask[105, 75] == 255
    assert mask[8, 8] == 0
    shader = video_2d.CelShader()
    for frame in (open_pose, closed, open_pose):
        painted = shader.draw(frame, mask)
        fresh = video_2d.CelShader().draw(frame, mask)
        assert np.array_equal(painted, fresh)
        unprotected = video_2d.CelShader().draw(frame)
        assert cv2.absdiff(painted, frame)[mask > 200].mean() < cv2.absdiff(unprotected, frame)[mask > 200].mean()
