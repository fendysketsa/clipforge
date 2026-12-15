"""Review live YouTube controls; never publish comments or change schedules."""
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

OUT = Path(__file__).parent
ROOT = OUT.parents[1]
def read_state():
    with urlopen('http://127.0.0.1:8010/api/youtube/community', timeout=90) as response:
        return json.load(response)

state = read_state()
audit = json.loads((OUT / 'audit.json').read_text())
assert state['config'] == audit['config'], 'Community operator settings changed.'
assert state['config']['auto_engagement'] is False
assert state['engagement_automation']['available'] is False
assert state['engagement_automation']['mode'] == 'draft_only'
original = audit['latest_confirmed']
preserved = next(post for post in state['posts'] if post['id'] == original['id'])
assert preserved['post_url'] == original['post_url']
assert preserved['caption'] == original['caption']
assert preserved['upload_confirmed'] is True
control = json.loads((ROOT / 'backend/data/youtube_upload_control.json').read_text())
assert control['paused'] is True and control['automatic_resume'] is False
containers = json.loads(subprocess.check_output(['docker', 'inspect',
    'fendy-clipper-backend', 'fendy-clipper-frontend', 'fendy-clipper-telegram-bot'], text=True))
assert all(row['State']['Running'] and row['State']['Health']['Status'] == 'healthy' for row in containers)
environment = dict(value.split('=', 1) for value in containers[0]['Config']['Env'] if '=' in value)
assert environment.get('YOUTUBE_SHORTS_AUTO_COMMENT_PIN', '').lower() not in {'1', 'true', 'yes', 'on'}
request = Request('http://127.0.0.1:8010/api/youtube/community/settings',
    data=json.dumps(dict(enabled=state['config']['enabled'], auto_engagement=True)).encode(),
    headers={'Content-Type': 'application/json'})
try:
    urlopen(request, timeout=60)
    raise AssertionError('Unsupported integration was enabled.')
except HTTPError as error:
    assert error.code == 409
    rejected = json.load(error)
assert read_state()['config'] == state['config']
subprocess.run([str(ROOT / 'backend/.venv/bin/python'), str(OUT / 'check_live_ui.py')], check=True)
ui = json.loads((OUT / 'live-ui-verification.json').read_text())
receipt = dict(verified_at=datetime.now(timezone.utc).isoformat(),
    containers={row['Name'].lstrip('/'):row['State']['Health']['Status'] for row in containers},
    config=state['config'], capability=state['engagement_automation'],
    original_publication_preserved=True, youtube_upload_hold_preserved=True,
    native_shorts_automation_enabled=False, unsupported_enable_rejected=rejected,
    served_ui_verified=ui['live'], remote_writes_performed=False)
(OUT / 'live-runtime-verification.json').write_text(json.dumps(receipt, indent=2))
verification = json.loads((OUT / 'verification.json').read_text())
verification.update(deployment_status='activated and live verified', live_runtime=receipt,
    live_ui=dict(layouts=ui['layouts'], clipboard_exact=ui['clipboard_exact'], writes=ui['writes'], errors=ui['errors']))
(OUT / 'verification.json').write_text(json.dumps(verification, indent=2))
print(json.dumps(receipt))
