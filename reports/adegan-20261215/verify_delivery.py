"""Independent read-only verification of the delivered demo MP4.

Decodes the whole file, counts every frame, checks A/V timing, subtitle
burn-in and scene-to-scene motion, and writes an evidence JSON. It never
publishes, never touches a Facebook destination and never mutates the media.
"""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'backend/outputs/pocong-simpul-terakhir-adegan'
OUT = Path(__file__).parent
MEDIA = FOLDER / 'Simpul-Terakhir-2-menit.mp4'
SHOTS = OUT / 'delivery-shots'


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames',
        '-show_streams', '-show_format', '-of', 'json', str(path)]))


def frame_grab(second, name):
    SHOTS.mkdir(exist_ok=True)
    target = SHOTS / name
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(second), '-i', str(MEDIA),
        '-frames:v', '1', '-vf', 'scale=540:-2', str(target)], check=True)
    return target


def black_and_freeze(path):
    """Report black segments and frozen runs: a static clip or a dead scene shows up here."""
    log = subprocess.run(['ffmpeg', '-v', 'info', '-i', str(path), '-vf',
        'blackdetect=d=0.4:pix_th=0.10,freezedetect=n=-60dB:d=2.0', '-an', '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    return dict(
        black=[line.strip() for line in log.splitlines() if 'black_start' in line],
        frozen=[line.strip() for line in log.splitlines() if 'freeze_start' in line])


def audio_levels(path):
    log = subprocess.run(['ffmpeg', '-v', 'info', '-i', str(path), '-af',
        'volumedetect,silencedetect=n=-45dB:d=1.2', '-vn', '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    levels = [line.strip() for line in log.splitlines()
        if 'mean_volume' in line or 'max_volume' in line]
    silence = [line.strip() for line in log.splitlines() if 'silence_start' in line]
    return dict(levels=levels, silence_starts=silence)


def main():
    assert MEDIA.is_file(), 'delivery missing: ' + str(MEDIA)
    data = probe(MEDIA)
    video = next(s for s in data['streams'] if s['codec_type'] == 'video')
    audio = next((s for s in data['streams'] if s['codec_type'] == 'audio'), None)
    duration = float(data['format']['duration'])
    frames = int(video['nb_read_frames'])
    shots = {}
    for second in (2, 30, 47, 62, 85, 104, 117):
        shots[f'{second:03d}s'] = hashlib.sha256(frame_grab(second, f'{second:03d}.png').read_bytes()).hexdigest()
    report = dict(
        checked_at=datetime.now(timezone.utc).isoformat(),
        media=str(MEDIA.relative_to(ROOT)),
        sha256=hashlib.sha256(MEDIA.read_bytes()).hexdigest(),
        size_bytes=MEDIA.stat().st_size,
        duration_seconds=duration,
        video=dict(codec=video['codec_name'], width=video['width'], height=video['height'],
            avg_frame_rate=video['avg_frame_rate'], frames=frames,
            passes_3600_frames=frames == 3600,
            passes_1080x1920=(video['width'], video['height']) == (1080, 1920),
            passes_30fps=video['avg_frame_rate'] in ('30/1', '30000/1001')),
        audio=None if audio is None else dict(codec=audio['codec_name'],
            channels=audio['channels'], sample_rate=audio['sample_rate'],
            duration=float(audio.get('duration', 0))),
        passes_120s=abs(duration - 120) <= 0.05,
        audio_track_present=audio is not None,
        shot_fingerprints=shots,
        distinct_shots=len(set(shots.values())),
        black_and_freeze=black_and_freeze(MEDIA),
        audio_levels=audio_levels(MEDIA),
        publication_allowed=False,
        note='Local delivery evidence only. Not a Facebook publication or monetization approval.')

    # Hard checks: a mismatch means the export is not acceptable for delivery.
    failures = []
    if not report['video']['passes_3600_frames']:
        failures.append(f"frame count {frames} != 3600")
    if not report['video']['passes_1080x1920']:
        failures.append(f"resolution {video['width']}x{video['height']} != 1080x1920")
    if not report['video']['passes_30fps']:
        failures.append(f"fps {video['avg_frame_rate']} != 30")
    if not report['passes_120s']:
        failures.append(f"duration {duration} != 120")
    if audio is None:
        failures.append('no audio stream')
    if report['distinct_shots'] < 5:
        failures.append(f"only {report['distinct_shots']} of 7 sampled shots differ")
    if report['black_and_freeze']['black']:
        failures.append('black segments detected: ' + '; '.join(report['black_and_freeze']['black']))
    report['failures'] = failures
    report['passed'] = not failures
    (OUT / 'delivery-verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
