"""Read-only progress evidence; automatically stops after delivery or worker exit."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.request import urlopen
import psutil

OUT = Path(__file__).parent
FOLDER = OUT.parents[1] / 'backend/outputs/pocong-simpul-terakhir'
for _ in range(240):
    worker = any(len(command := process.info['cmdline'] or []) == 3
        and Path(command[1]).name == 'restore_pocong.py'
        and command[2] == 'render' for process in psutil.process_iter(['cmdline']))
    record = dict(checked_at=datetime.now(timezone.utc).isoformat(), worker_alive=worker)
    for name in ['render-progress.json', 'thermal-progress.json', 'export-progress.json']:
        path = FOLDER / name
        if path.is_file():
            try:record[name] = json.loads(path.read_text())
            except ValueError:pass
    try:
        with urlopen('http://127.0.0.1:8010/api/facebook/workspace', timeout=15) as response:
            workspace = json.load(response)
        auto = workspace['autopilot']
        record['facebook'] = dict(scheduler_running=auto['scheduler_running'],
            active={key:(auto.get('active') or {}).get(key) for key in ['job_id','destination_id','status','message']})
    except Exception as error:
        record['facebook_error'] = type(error).__name__
    with (OUT / 'render-observations.jsonl').open('a') as stream:
        stream.write(json.dumps(record,ensure_ascii=False) + '\n')
    print(json.dumps(record,ensure_ascii=False),flush=True)
    if not worker or (FOLDER / 'delivery.json').exists():
        break
    time.sleep(45)
