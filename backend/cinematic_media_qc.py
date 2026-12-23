"""Decoded, bounded-memory animation checks. Pixel metrics never certify identity.

Run on each continuous shot, before subtitles. Cuts are evaluated as boundaries,
not as motion. A local visual review must still check anatomy, identity, contacts,
ghosting and morphing; these cannot be established by a frame difference score.
"""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

VERSION = 1
FPS = 30
MOTION_FILTER = 'scale=270:480,blackdetect=d=0.025:pix_th=0.08:pic_th=0.98,freezedetect=n=-55dB:d=1.5'
PEAK_FILTER = 'astats=measure_perchannel=none:measure_overall=Peak_level'
MOTION_METRICS = ('black_intervals', 'frozen_intervals', 'max_audio_dbfs')


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)
    ], timeout=60))


def _duration(stream):
    value = stream.get('duration')
    if value is None and stream.get('duration_ts') is not None:
        value = int(stream['duration_ts']) * Fraction(stream['time_base'])
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError('Durasi stream belum terbukti.')
    return result


def _subject_change(previous, current):
    """Remove robust camera translation/rotation/zoom, then measure local change."""
    import cv2
    import numpy as np
    matrix = np.array([[1., 0., 0.], [0., 1., 0.]], dtype=np.float32)
    points = cv2.goodFeaturesToTrack(previous, 120, .02, 5)
    if points is not None and len(points) >= 8:
        following, status, _ = cv2.calcOpticalFlowPyrLK(previous, current, points, None)
        if following is not None and status is not None:
            good = status.ravel() == 1
            if good.sum() >= 8:
                fit, inliers = cv2.estimateAffinePartial2D(
                    points[good], following[good], method=cv2.RANSAC,
                    ransacReprojThreshold=1.25, maxIters=200)
                if fit is not None and inliers.sum() >= 6 and np.isfinite(fit).all():
                    matrix = fit.astype(np.float32)
    height, width = current.shape
    aligned = cv2.warpAffine(previous, matrix, (width, height))
    mask = cv2.warpAffine(np.full_like(previous, 255), matrix, (width, height))
    mask = cv2.erode(mask, np.ones((7, 7), np.uint8)) > 250
    mask[:5] = False; mask[-5:] = False; mask[:, :5] = False; mask[:, -5:] = False
    if mask.sum() < width * height * .4:
        return 0., 0.
    a = cv2.GaussianBlur(aligned, (5, 5), 0).astype(np.float32)
    b = cv2.GaussianBlur(current, (5, 5), 0).astype(np.float32)
    exposure = float(np.median((b-a)[mask]))
    residual = np.abs(b-a-exposure)
    return float((residual[mask] > 7).mean()), exposure


def inspect_shot(path, *, expected_frames=None, require_motion=True, cut_frames=(),
                 static_limit=.8, motion_floor=.003):
    """Stream all decoded frames; retain only small adjacent analysis frames."""
    import cv2
    import numpy as np
    path = Path(path)
    info = probe(path)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    if video is None:
        raise ValueError('Stream video tidak ditemukan.')
    fps = float(Fraction(video['avg_frame_rate']))
    if not math.isfinite(fps) or not 1 <= fps <= 60:
        raise ValueError('FPS video tidak valid.')
    capture = cv2.VideoCapture(str(path))
    count = duplicate = black = max_black = black_run = 0
    duplicate_run = longest_duplicate = comparisons = 0
    boundaries = set(cut_frames)
    previous = sampled = None
    sampling = max(1, round(fps / 8))
    # Compare at a common time distance so 60 FPS holds the same motion to the
    # same standard as 30 FPS. Every decoded frame still contributes to tests
    # for black frames, decoded length and stream integrity.
    duplicate_stride = max(1, round(fps / FPS))
    static_seconds = longest_static = 0.
    changes = []; exposures = []; color_jumps = []; previous_color = None
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if count in boundaries:
                previous = sampled = previous_color = None
                duplicate_run = 0
                static_seconds = 0.
            width = 192 if frame.shape[1] >= frame.shape[0] else 108
            height = round(frame.shape[0] * width / frame.shape[1])
            small = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            is_black = float((gray < 12).mean()) > .99
            black += int(is_black); black_run = black_run + 1 if is_black else 0
            max_black = max(max_black, black_run)
            if count % duplicate_stride == 0:
                if previous is not None:
                    comparisons += 1
                    same = float(cv2.absdiff(gray, previous).mean()) < .12
                    duplicate += int(same)
                    duplicate_run = duplicate_run+1 if same else 0
                    longest_duplicate = max(longest_duplicate, duplicate_run)
                previous = gray
            if sampled is None or count % sampling == 0:
                color = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32).mean(axis=(0, 1))
                if sampled is not None:
                    change, exposure = _subject_change(sampled, gray)
                    changes.append(change); exposures.append(exposure)
                    color_jumps.append(float(np.linalg.norm(color[1:] - previous_color[1:])))
                    static_seconds = static_seconds + sampling/fps if change < motion_floor else 0.
                    longest_static = max(longest_static, static_seconds)
                sampled = gray; previous_color = color
            count += 1
    finally:
        capture.release()
    issues = []
    if count < 2:
        issues.append('Video tidak dapat didecode lengkap.')
    if expected_frames is not None and count != expected_frames:
        issues.append(f'Jumlah frame {count} berbeda dari timeline {expected_frames}.')
    if count and abs(count/fps - _duration(video)) > 1/fps + .01:
        issues.append('Durasi stream tidak cocok dengan frame yang didecode.')
    if max_black >= max(2, round(fps * .1)):
        issues.append('Terdapat frame hitam dalam shot.')
    duplicate_ratio = duplicate / max(1, comparisons)
    if require_motion and (longest_static >= static_limit or not changes or max(changes) < motion_floor):
        issues.append('Gerak subjek tidak cukup atau membeku; gerak kamera tidak dihitung sebagai animasi.')
    # 16 -> 30 fps legitimately repeats roughly 47% of frames. It cannot justify
    # a still ending, or a stream whose vast majority of frames are duplicates.
    if require_motion and duplicate_ratio > .7:
        issues.append('Terlalu banyak frame duplikat.')
    if any(abs(v) > 20 for v in exposures) or any(v > 14 for v in color_jumps):
        issues.append('Perubahan exposure atau warna mendadak; periksa flicker/pencahayaan.')
    return dict(version=VERSION, policy_sha256=digest(__file__), media_sha256=digest(path),
                passed=not issues, issues=issues, decoded_frames=count, fps=fps,
                width=video['width'], height=video['height'], duration_seconds=count/fps,
                duplicate_ratio=round(duplicate_ratio, 6), black_frames=black,
                longest_duplicate_seconds=round(longest_duplicate*duplicate_stride/fps, 3),
                longest_static_seconds=round(longest_static, 3),
                maximum_subject_change=round(max(changes, default=0.), 6),
                maximum_exposure_step=round(max(map(abs, exposures), default=0.), 3),
                maximum_chroma_step=round(max(color_jumps, default=0.), 3),
                semantic_checks='requires_independent_visual_review', publication_allowed=False)


def require_shot(path, *, expected_frames=None):
    report = inspect_shot(path, expected_frames=expected_frames)
    if not report['passed']:
        # The existing bounded visual repair state machine handles this too.
        from facebook_visual_quality import VisualQualityRejected, CHECKS
        raise VisualQualityRejected(dict(decision='REPAIR', confidence=1.,
            checks={k:k != 'temporal_coherence' for k in CHECKS},
            defects=report['issues'], evidence=['Decoded temporal metrics failed.'], metrics=report))
    return report


def verify_shot(path, report):
    if (not isinstance(report, dict) or report.get('version') != VERSION
            or report.get('policy_sha256') != digest(__file__)
            or report.get('media_sha256') != digest(path) or report.get('passed') is not True):
        raise ValueError('Bukti QC temporal berubah atau belum lolos.')


def directed_media_metrics(log):
    peaks = re.findall(r'max_volume:\s*(-?[\d.]+)\s*dB', log)
    peak = float(peaks[-1]) if peaks else None
    if 'black_start:' in log or 'freeze_start:' in log:
        raise ValueError('QC menemukan frame gelap atau gambar membeku pada hasil render.')
    if peak is None or not -30 <= peak <= -.1:
        raise ValueError('QC menemukan audio terlalu pelan atau mendekati clipping pada hasil render.')
    return dict(black_intervals=0, frozen_intervals=0, max_audio_dbfs=peak)


def inspect_master(path, *, expected_frames, size=(1080, 1920), expected_fps=FPS,
                   film_delivery=False, check_motion=False):
    """Check real stream durations, not container duration or an encoder exit code."""
    info = probe(path)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    audio = next((s for s in info['streams'] if s['codec_type'] == 'audio'), None)
    issues = []
    if not video or not audio:
        raise ValueError('Master harus mempunyai video dan audio.')
    if ((video['width'], video['height']) != size or video['codec_name'] != 'h264'
            or Fraction(video['avg_frame_rate']) != expected_fps or Fraction(video['r_frame_rate']) != expected_fps):
        issues.append('Format video master tidak sesuai target.')
    visual_seconds, audio_seconds = _duration(video), _duration(audio)
    if abs(visual_seconds - expected_frames/expected_fps) > .001:
        issues.append('Durasi video berbeda dari timeline.')
    audio_start, video_start = float(audio.get('start_time', 0)), float(video.get('start_time', 0))
    if (abs(audio_seconds - visual_seconds) > 1/expected_fps + .03
            or abs(audio_start-video_start) > 1/expected_fps):
        issues.append('Durasi atau titik mulai audio dan visual tidak sinkron.')
    if int(audio.get('sample_rate', 0)) != 48000 or audio.get('channels') != 2:
        issues.append('Master audio harus 48 kHz stereo.')
    # Passthrough counts decoded frames without CFR inserting or dropping any.
    # Run picture, audio and decode checks on the same decoded streams.
    audio_filters = [PEAK_FILTER] if film_delivery else []
    if check_motion:
        audio_filters.append('volumedetect')
    scan = subprocess.run([
        'ffmpeg', '-hide_banner', '-nostats', '-v', 'info' if audio_filters else 'error',
        '-xerror', '-threads', '1', '-filter_threads', '1', '-i', str(path),
        '-map', f"0:{video['index']}", '-map', f"0:{audio['index']}",
        *(['-vf', MOTION_FILTER] if check_motion else []),
        *(['-af', ','.join(audio_filters)] if audio_filters else []),
        '-fps_mode', 'passthrough', '-progress', 'pipe:1', '-f', 'null', '-',
    ], capture_output=True, text=True, check=True, timeout=300)
    counts = re.findall(r'^frame=\s*(\d+)$', scan.stdout, re.M)
    decoded_frames = int(counts[-1]) if counts and scan.stdout.rstrip().endswith('progress=end') else 0
    if decoded_frames != expected_frames:
        issues.append('Master kehilangan frame timeline.')
    delivery = {}
    if film_delivery:
        if video.get('pix_fmt') != 'yuv420p' or any(video.get(field) != 'bt709' for field in (
                'color_space', 'color_transfer', 'color_primaries')) or audio.get('codec_name') != 'aac':
            issues.append('Master film harus memakai YUV420P BT.709 dan audio AAC.')
        peak = re.search(r'Peak level dB:\s*(-?inf|[+-]?\d+(?:\.\d+)?)', scan.stderr)
        if peak is None or float(peak[1]) >= 0:
            issues.append('Puncak audio tidak terukur atau mencapai clipping.')
        delivery['audio_peak_dbfs'] = float(peak[1]) if peak and math.isfinite(float(peak[1])) else None
    if check_motion:
        try:
            delivery.update(directed_media_metrics(scan.stderr))
        except ValueError as exc:
            issues.append(str(exc))
    return dict(version=VERSION, policy_sha256=digest(__file__), media_sha256=digest(path),
                passed=not issues, issues=issues, decoded_frames=decoded_frames,
                video_seconds=visual_seconds, audio_seconds=audio_seconds,
                av_difference_seconds=round(abs(audio_seconds-visual_seconds), 6),
                audio_sample_rate=int(audio.get('sample_rate', 0)), audio_channels=audio.get('channels'),
                full_decode_passed=True, publication_allowed=False, **delivery)
