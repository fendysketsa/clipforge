"""Compare a submitted local file to videos displayed by TikTok, read-only."""
from __future__ import annotations

import base64
from hashlib import file_digest
import os
from pathlib import Path
import time

import cv2
import numpy as np

from upload_attention import tiktok_url

SAMPLE_POINTS = (.18, .36, .57, .78)
SIZE = 96


def local_samples(path: Path, expected_sha256: str):
    if not expected_sha256:
        return None
    with path.open('rb') as stream:
        original_stat = os.fstat(stream.fileno())
        if file_digest(stream, 'sha256').hexdigest() != expected_sha256:
            return None
    capture = cv2.VideoCapture(str(path))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not (fps > 0 and frames >= 1 and width > 0 and height > 0):
            return None
        duration = frames / fps
        samples = []
        for point in SAMPLE_POINTS:
            capture.set(cv2.CAP_PROP_POS_MSEC, duration * point * 1000)
            ok, frame = capture.read()
            if not ok:
                return None
            samples.append(cv2.resize(frame, (SIZE, SIZE), interpolation=cv2.INTER_AREA))
        current_stat = path.stat()
        if (current_stat.st_ino, current_stat.st_size, current_stat.st_mtime_ns) != (
                original_stat.st_ino, original_stat.st_size, original_stat.st_mtime_ns):
            return None
        # Static or nearly static slides do not give independent time evidence.
        if sum(cv2.absdiff(a, b).mean() >= 8 for a, b in zip(samples, samples[1:])) < 2:
            return None
        return duration, width / height, samples
    finally:
        capture.release()


def player_samples(page, url: str, target_handle: str, deadline: float):
    from playwright.sync_api import Error

    if time.monotonic() >= deadline:
        return None
    try:
        page.goto(url, wait_until='domcontentloaded', timeout=7000)
        video = page.locator('video:visible')
        video.first.wait_for(timeout=4500)
        if video.count() != 1 or tiktok_url(page.url, target_handle) != url:
            return None
        result = video.evaluate('''async (v, {points, size}) => {
          const waitFor = (event, ready, start) => new Promise((resolve, reject) => {
            if (ready()) return resolve();
            const listener = () => { clearTimeout(timer); resolve(); };
            const timer = setTimeout(() => {
              v.removeEventListener(event, listener);
              reject(new Error(event));
            }, 2200);
            v.addEventListener(event, listener, {once:true});
            start?.();
          });
          await waitFor('loadeddata', () => v.readyState >= 2);
          v.pause();
          const {duration, videoWidth, videoHeight} = v;
          if (!Number.isFinite(duration) || duration <= 0 || !videoWidth || !videoHeight) return null;
          const canvas = document.createElement('canvas');
          canvas.width = canvas.height = size;
          const context = canvas.getContext('2d');
          const frames = [];
          for (const point of points) {
            const target = duration * point;
            await waitFor('seeked', () => !v.seeking && Math.abs(v.currentTime - target) < .02,
              () => { v.currentTime = target; });
            context.drawImage(v, 0, 0, size, size);
            frames.push(canvas.toDataURL('image/png').split(',')[1]);
          }
          return {duration, ratio:videoWidth / videoHeight, frames};
        }''', {'points': SAMPLE_POINTS, 'size': SIZE}, timeout=3500)
        if not result or tiktok_url(page.url, target_handle) != url:
            return None
        frames = [cv2.imdecode(np.frombuffer(base64.b64decode(frame), dtype=np.uint8), cv2.IMREAD_COLOR)
                  for frame in result['frames']]
        if len(frames) != len(SAMPLE_POINTS) or any(frame is None or frame.shape != (SIZE, SIZE, 3) for frame in frames):
            return None
        return result['duration'], result['ratio'], frames
    except (Error, ValueError, cv2.error):
        return None


def media_matches(local, remote) -> bool:
    local_duration, local_ratio, local_frames = local
    remote_duration, remote_ratio, remote_frames = remote
    if (len(local_frames) != len(SAMPLE_POINTS) or len(remote_frames) != len(SAMPLE_POINTS)
            or not local_ratio > 0 or not remote_ratio > 0
            or abs(local_duration - remote_duration) > .65 or abs(local_ratio / remote_ratio - 1) > .02):
        return False
    errors = [cv2.absdiff(a, b) for a, b in zip(local_frames, remote_frames)]
    means = [error.mean() for error in errors]
    outliers = [(error > 24).mean() for error in errors]
    # TikTok's re-encode can shift a decoded frame slightly. Allow a small
    # difference at every timestamp while requiring two very close frames.
    return bool(max(means) <= 9 and max(outliers) <= .10
                and sum(means) / len(means) <= 7
                and sum(mean <= 6 and outlier <= .065 for mean, outlier in zip(means, outliers)) >= 2)


def matching_post(page, candidates: dict, target_handle: str, row: dict, deadline: float) -> str:
    path = row.get('media_path')
    if not path or not 1 <= len(candidates) <= 3:
        return ''
    try:
        local = local_samples(Path(path), row.get('clip_sha256', ''))
    except (OSError, cv2.error):
        return ''
    if local is None:
        return ''
    matches = []
    for url in candidates:
        remote = player_samples(page, url, target_handle, deadline)
        if remote is None:
            return ''  # An unreadable candidate cannot be ruled out.
        if media_matches(local, remote):
            matches.append(url)
    return matches[0] if len(matches) == 1 else ''
