"""One-shot review of this deployment; feature activation stays in normal startup."""
from datetime import datetime,timezone
import json,os,subprocess,time
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).parent
os.chdir(ROOT)
def api(path,post=False,timeout=90):
    request=Request('http://127.0.0.1:8010/api/facebook/'+path,data=b'{}' if post else None,headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=timeout) as stream:return json.load(stream)
def healthy():
    names=['fendy-clipper-'+name for name in ['backend','frontend','telegram-bot']]
    rows=json.loads(subprocess.check_output(['docker','inspect',*names],text=True))
    return all(row['State'].get('Running') and row['State'].get('Health',{}).get('Status')=='healthy' for row in rows)
def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2))
print('Waiting for all three rebuilt services to be healthy before review/pruning.',flush=True)
started=time.monotonic()
while not healthy():
    log=(OUT/'deploy.log').read_text(errors='replace')
    if 'failed to solve:' in log or 'dependency failed to start:' in log:
        raise RuntimeError('The deployment command failed; no activation success claimed.')
    if time.monotonic()-started>12*3600:raise TimeoutError('Deployment did not become healthy in twelve hours; no success claimed.')
    time.sleep(20)
print('Services healthy; checking persisted state, installed sources, and served frontend.',flush=True)
with (OUT/'verification-output.log').open('w') as log:
    subprocess.run(['python',str(OUT/'verify_deploy.py'),'after'],stdout=log,stderr=subprocess.STDOUT,check=True)
status=api('destinations');targets={row['id']:row for row in status['targets']}
assert status['rotation_enabled'] and targets['main']['verified'] and targets['fnd']['verified']
assert targets['main']['profile_id']=='100000284326847' and targets['fnd']['profile_id']=='100066228805989'
assert set(targets['main']['theme_keys'])=={'horror','nostalgia'} and set(targets['fnd']['theme_keys'])=={'digital_life','comedy'}
assert status['next_destination_id'] in {'main','fnd'}
save('live-routing.json',status)
print('Routing verified. Applying the required post-build dangling-image prune.',flush=True)
for name,args in [('image-prune-final.txt',['sudo','docker','image','prune','-f']),('buildx-du.txt',['sudo','docker','buildx','du'])]:
    result=subprocess.run(args,text=True,capture_output=True,check=True);(OUT/name).write_text(result.stdout+result.stderr)
print('Reading fresh trends and native Page monetization through the shared browser lock.',flush=True)
trends=api('trends/refresh',post=True,timeout=180);save('live-trends.json',trends)
monetization=api('destinations/fnd/monetization/check',post=True,timeout=600)
assert monetization.get('account_verified');save('live-page-monetization.json',monetization)
print('Checking the served UI with all mutations blocked.',flush=True)
with (OUT/'live-ui-output.log').open('w') as log:
    subprocess.run(['backend/.venv/bin/python',str(OUT/'check_live_ui.py')],stdout=log,stderr=subprocess.STDOUT,check=True)
receipt=dict(verified_at=datetime.now(timezone.utc).isoformat(),deployment_verified=True,routing_verified=True,
    native_page_verified=True,page_program=monetization.get('program'),page_policy=monetization.get('policy'),
    trend_state=trends.get('state'),live_ui_verified=True,post_build_prune_done=True)
save('runtime-review.json',receipt)
print(json.dumps(receipt),flush=True)
