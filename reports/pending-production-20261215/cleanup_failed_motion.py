"""Retire only the two rejected generated motion clips; retain approved artwork."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent
JOB = '3bd4f5d573214d73a39653bfab299b3d'
workspace = json.loads((ROOT / 'backend/data/facebook_workspace.json').read_text())
rows = [row for row in workspace['autopilot_runs'].values() if row.get('job_id') == JOB]
assert len(rows) == 1 and rows[0]['status'] == 'dropped'
assert rows[0]['recovery_action'] == 'visual_repair_exhausted'
assert not any(row.get('job_id') == JOB and (row.get('submission_started') or row.get('upload_confirmed'))
    for row in workspace['uploads'].values())
with urlopen('http://127.0.0.1:8010/api/facebook/workspace', timeout=30) as response:
    live = json.load(response)
job = next(row['job'] for row in live['productions'] if row['job']['id'] == JOB)
assert job['status'] == 'failed' and not job['clips']
project = ROOT / 'backend/outputs/facebook_autopilot' / JOB / 'film_project'
source = project / 'SHOT_001.png'
source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
folder = project / 'SHOT_001.neural.motion'
report = json.loads((OUT / 'radio-motion-rejection.json').read_text())
replacement = folder / '000.mp4'
assert hashlib.sha256(replacement.read_bytes()).hexdigest() == report['sha256']
subprocess.run(['ffmpeg', '-v', 'error', '-i', str(replacement), '-vf',
    r'select=eq(n\,0)+eq(n\,12)+eq(n\,23)', '-vsync', '0', '-threads', '1',
    str(OUT / 'rejected-radio-%02d.png')], check=True)
removed = []
for name in ['000.mp4', '000.rejected.mp4']:
    path = folder / name
    assert path.parent == folder and not path.is_symlink()
    removed.append(dict(file=name, bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    path.unlink()
assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
receipt = dict(completed_at=datetime.now(timezone.utc).isoformat(), job_id=JOB,
    automatic_decision=rows[0]['status'], removed_generated_clips=removed,
    approved_artwork_sha256=source_hash, approved_artwork_preserved=True,
    remote_submission_found=False, backend_state_modified=False)
(OUT / 'failed-motion-cleanup.json').write_text(json.dumps(receipt, indent=2))
print(json.dumps(receipt))
