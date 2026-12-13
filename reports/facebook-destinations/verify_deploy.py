"""Deployment evidence: never print credentials or mutate publication state."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).parent
BACKEND=ROOT/'backend'
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def call(*args):return subprocess.check_output(args,text=True).strip()
def get(path):
    with urlopen(path,timeout=90) as stream:return json.load(stream)
def snapshot():
    controls={}
    for name,keys in [('youtube_upload_control.json',('paused','automatic_resume','review_on')),
                      ('auto_viral_schedule_control.json',('enabled',)),
                      ('automatic_upload_policy.json',('enabled',)),
                      ('long_production.json',('enabled','auto_qc_private_upload'))]:
        data=read(BACKEND/'data'/name);controls[name]={key:data.get(key) for key in keys}
    facebook=read(BACKEND/'data/facebook_workspace.json')
    examples=['pocong-simpul-terakhir/Simpul-Terakhir-2-menit.mp4']
    return dict(captured_at=datetime.now(timezone.utc).isoformat(),controls=controls,
        facebook_autopilot=facebook.get('autopilot'),
        facebook_identity_sha256=hashlib.sha256(str((facebook.get('session') or {}).get('verified_profile_id')).encode()).hexdigest(),
        persistent_directories={name:(BACKEND/name).stat().st_ino for name in ['data','outputs','uploads']},
        examples={name:dict(exists=(BACKEND/'outputs'/name).exists(),
            sha256=sha(BACKEND/'outputs'/name) if (BACKEND/'outputs'/name).exists() else None) for name in examples},
        calibration=sha(BACKEND/'data/local-video/motion-acceptance.json'))

phase=sys.argv[1]
current=snapshot();(OUT/f'deploy-{phase}.json').write_text(json.dumps(current,indent=2))
if phase=='before':
    print('Before: publication controls, identity, persisted directories and approved artifacts captured.')
    sys.exit(0)
before=read(OUT/'deploy-before.json')
checks={key:before[key]==current[key] for key in ['controls','facebook_autopilot',
    'facebook_identity_sha256','persistent_directories','examples','calibration']}
assert all(checks.values()),checks
containers={};health={}
for service in ['backend','frontend','telegram-bot']:
    name='fendy-clipper-'+service;raw=json.loads(call('docker','inspect',name))[0]
    containers[service]=dict(running=raw['State']['Running'],health=raw['State'].get('Health',{}).get('Status'),
        restarts=raw['RestartCount'],image=raw['Image'])
    assert containers[service]['running'] and containers[service]['health']=='healthy',containers
    if service=='frontend':health[service]=call('docker','exec',name,'node','/app/scripts/deployment-health.cjs','health')
    else:health[service]=json.loads(call('docker','exec',name,'python','/app/deployment_runtime.py','health'))
manifest=json.loads(call('docker','exec','fendy-clipper-backend','cat','/app/deployment-manifest.json'))
assert all(sha(BACKEND/name)==digest for name,digest in manifest['files'].items())
assert health['backend']['release_id']==health['telegram-bot']['release_id']==manifest['release_id']
front_manifest=json.loads(call('docker','exec','fendy-clipper-frontend','cat','/app/deployment-manifest.json'))
assert all(sha(ROOT/'frontend'/name)==digest for name,digest in front_manifest['sources'].items())
front=get('http://127.0.0.1:3000/deployment.json')
assert front['ui_verified'] and front['release_id']==front_manifest['release_id']
workspace=get('http://127.0.0.1:8010/api/facebook/workspace?include_config=true')
lean=get('http://127.0.0.1:8010/api/facebook/workspace')
assert 'config' not in lean and 'session' in lean
assert not {'series_catalog','topic_bank','production_engine','activity','bonus_priority'} & lean['autopilot'].keys()
auto=workspace['autopilot'];assert auto['scheduler_running'] and auto['config']['enabled']
assert workspace['config']['session'].get('account_verified')
schedule=get('http://127.0.0.1:8010/api/automation/viral-cc/schedule');assert schedule['enabled'] is False
native=get('http://127.0.0.1:7860/clipforge/video')
assert native.get('ready') and native.get('motion_verified'),native
cleanup=json.loads(call('docker','inspect','fendy-clipper-deployment-cache-cleanup'))[0]
assert cleanup['State']['Status']=='exited' and cleanup['State']['ExitCode']==0
assert not (ROOT/'.build-cache').exists()
cleanup_result=json.loads(call('docker','logs','fendy-clipper-deployment-cache-cleanup'))
result=dict(verified_at=datetime.now(timezone.utc).isoformat(),protected=checks,containers=containers,
    health=health,backend_release=manifest['release_id'],frontend=front,
    facebook=dict(scheduler_running=auto['scheduler_running'],config=auto['config'],
        queue_jobs=len(workspace['productions']),upload_records=len(workspace['uploads']),
        session_verified=workspace['config']['session'].get('account_verified')),
    youtube_cron_enabled=schedule['enabled'],native_ready=native.get('ready'),motion_verified=native.get('motion_verified'),
    cache_cleanup=cleanup_result)
(OUT/'deployment-verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
