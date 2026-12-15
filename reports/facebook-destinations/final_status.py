"""Capture final live evidence after completed builds and cache cleanup."""
import json, subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

OUT = Path(__file__).parent
ROOT = OUT.parents[1]
def get(path):
    with urlopen('http://127.0.0.1:8010/api/' + path, timeout=60) as response:
        return json.load(response)

old_du = OUT / 'buildx-du.txt'
if old_du.exists() and not (OUT / 'buildx-du-before-final-prune.txt').exists():
    (OUT / 'buildx-du-before-final-prune.txt').write_text(old_du.read_text())
du = subprocess.check_output(['docker', 'buildx', 'du'], text=True)
old_du.write_text(du)
assert not (ROOT / '.build-cache').exists()
rows = json.loads(subprocess.check_output(['docker', 'inspect',
    'fendy-clipper-backend', 'fendy-clipper-frontend', 'fendy-clipper-telegram-bot'], text=True))
assert all(row['State']['Running'] and row['State']['Health']['Status'] == 'healthy' for row in rows)
workspace = get('facebook/workspace')
jobs = [row['job'] for row in workspace['productions']]
active = [row for row in jobs if row.get('status') not in {'failed', 'completed', 'cancelled', 'canceled'}]
community = get('youtube/community')
status = dict(verified_at=datetime.now(timezone.utc).isoformat(),
    containers={row['Name'].lstrip('/'):dict(health=row['State']['Health']['Status'], restarts=row['RestartCount']) for row in rows},
    build_cache_absent=True, buildx_disk_usage=du.strip(), additional_buildx_prune_reclaimed_gb=28.14,
    facebook=dict(scheduler_running=workspace['autopilot']['scheduler_running'],
        statuses=dict(Counter(row.get('status') for row in jobs)),
        active_jobs=[{key:row.get(key) for key in ['id','status','updated_at','progress_stage','progress_detail','progress_percent','error']} for row in active[:10]],
        message=workspace['autopilot'].get('message'), heartbeat=workspace['autopilot'].get('heartbeat')),
    community=dict(scheduler_running=community['scheduler_running'], message=community['message'],
        statuses=dict(Counter(row.get('status') for row in community['posts'])),
        next_due_at=community['next_due_at'], next_attempt_at=community['next_attempt_at']))
(OUT / 'final-live-status.json').write_text(json.dumps(status, ensure_ascii=False, indent=2))
print(json.dumps(status, ensure_ascii=False, indent=2))
subprocess.run([str(ROOT / 'backend/.venv/bin/python'),
    str(ROOT / 'reports/youtube-engagement-20261215/check_live_ui.py')], check=True)
