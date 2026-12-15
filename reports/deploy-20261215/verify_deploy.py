"""Deployment evidence for the channel-safety build.

Read-only: inspects containers, compares the built manifest with the host
source, and proves the upload-hold interlock is live. It never prints
credentials and never changes a publication control.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent
BACKEND = ROOT / 'backend'
ENV = dict(os.environ, SUDO_ASKPASS='/tmp/opencode/askpass.sh')
SERVICES = ['backend', 'frontend', 'telegram-bot']
BASELINE = ROOT / 'reports/facebook-destinations/deploy-before.json'


def sh(*args):
    return subprocess.check_output(['sudo', '-A', *args], text=True, env=ENV).strip()


def read(path):
    try:
        return json.loads(Path(path).read_text())
    except PermissionError:
        return json.loads(sh('cat', str(path)))


def sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except PermissionError:
        return hashlib.sha256(subprocess.check_output(['sudo', '-A', 'cat', str(path)], env=ENV)).hexdigest()


def get(url):
    with urlopen(url, timeout=120) as stream:
        return json.load(stream)


def check(name, condition, value=None):
    return dict(name=name, passed=bool(condition), observed=value)


def main():
    baseline = read(BASELINE)
    controls, directories, identity = {}, {}, {}
    for name, keys in [('youtube_upload_control.json', ('paused', 'automatic_resume', 'review_on')),
                       ('auto_viral_schedule_control.json', ('enabled',)),
                       ('automatic_upload_policy.json', ('enabled',)),
                       ('long_production.json', ('enabled', 'auto_qc_private_upload'))]:
        data = read(BACKEND / 'data' / name)
        controls[name] = {key: data.get(key) for key in keys}
    facebook = read(BACKEND / 'data/facebook_workspace.json')
    identity = hashlib.sha256(str((facebook.get('session') or {}).get('verified_profile_id')).encode()).hexdigest()
    directories = {name: (BACKEND / name).stat().st_ino for name in ['data', 'outputs', 'uploads']}

    checks = [
        check('youtube_upload_hold_unchanged', controls == baseline['controls'],
              controls['youtube_upload_control.json']),
        check('facebook_identity_unchanged', identity == baseline['facebook_identity_sha256']),
        check('persistent_directories_unchanged', directories == baseline['persistent_directories'], directories),
        check('motion_calibration_unchanged', sha(BACKEND / 'data/local-video/motion-acceptance.json')
              == baseline['calibration']),
    ]

    containers, health = {}, {}
    for service in SERVICES:
        name = 'fendy-clipper-' + service
        raw = json.loads(sh('docker', 'inspect', name))[0]
        containers[service] = dict(running=raw['State']['Running'],
            health=raw['State'].get('Health', {}).get('Status'), restarts=raw['RestartCount'],
            image=raw['Image'], started_at=raw['State']['StartedAt'])
        checks.append(check(f'{service}_healthy',
            containers[service]['running'] and containers[service]['health'] == 'healthy',
            containers[service]))
        if service == 'frontend':
            health[service] = sh('docker', 'exec', name, 'node', '/app/scripts/deployment-health.cjs', 'health')
        else:
            health[service] = json.loads(sh('docker', 'exec', name, 'python', '/app/deployment_runtime.py', 'health'))

    manifest = json.loads(sh('docker', 'exec', 'fendy-clipper-backend', 'cat', '/app/deployment-manifest.json'))
    source_mismatch = [name for name, digest in manifest['files'].items() if sha(BACKEND / name) != digest]
    checks.append(check('image_matches_host_source', not source_mismatch, source_mismatch[:5]))
    checks.append(check('backend_and_bot_same_release',
        health['backend']['release_id'] == health['telegram-bot']['release_id'] == manifest['release_id'],
        manifest['release_id']))

    front_manifest = json.loads(sh('docker', 'exec', 'fendy-clipper-frontend', 'cat', '/app/deployment-manifest.json'))
    front_mismatch = [name for name, digest in front_manifest['sources'].items()
                      if (ROOT / 'frontend' / name).exists() and sha(ROOT / 'frontend' / name) != digest]
    front = get('http://127.0.0.1:3000/deployment.json')
    checks.append(check('frontend_release_verified',
        front['ui_verified'] and front['release_id'] == front_manifest['release_id']
        and not front_mismatch, dict(release=front['release_id'][:12], mismatched=front_mismatch[:5])))

    safety = get('http://127.0.0.1:8010/api/channel-safety/status')
    checks.append(check('interlock_live_in_image',
        safety.get('risk') == 'contained_by_upload_hold'
        and safety.get('upload_paused') is True
        and bool(safety.get('resume_blocked_reason'))
        and safety.get('upload_hold', {}).get('review_on') == '2027-03-12', dict(
            risk=safety.get('risk'), upload_paused=safety.get('upload_paused'),
            review_on=safety.get('upload_hold', {}).get('review_on'),
            resume_blocked_reason=safety.get('resume_blocked_reason'))))

    workspace = get('http://127.0.0.1:8010/api/facebook/workspace?include_config=true')
    auto = workspace['autopilot']
    checks.append(check('facebook_scheduler_running', auto['scheduler_running'] and auto['config']['enabled'],
                        dict(running=auto['scheduler_running'], enabled=auto['config']['enabled'])))
    checks.append(check('facebook_session_verified',
                        bool(workspace['config']['session'].get('account_verified'))))
    schedule = get('http://127.0.0.1:8010/api/automation/viral-cc/schedule')
    checks.append(check('youtube_cron_still_disabled', schedule['enabled'] is False, schedule.get('enabled')))

    cleanup = json.loads(sh('docker', 'inspect', 'fendy-clipper-deployment-cache-cleanup'))[0]
    checks.append(check('deployment_cache_cleanup',
        cleanup['State']['Status'] == 'exited' and cleanup['State']['ExitCode'] == 0
        and not (ROOT / '.build-cache').exists(), cleanup['State'].get('ExitCode')))

    result = dict(verified_at=datetime.now(timezone.utc).isoformat(),
        commit=subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', '--short', 'HEAD'], text=True).strip(),
        backend_release=manifest['release_id'], containers=containers, health=health,
        checks=checks, failed=[item['name'] for item in checks if not item['passed']],
        publication_allowed=False)
    (OUT / 'deployment-verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(verified_at=result['verified_at'], commit=result['commit'],
        backend_release=result['backend_release'][:12], failed=result['failed'],
        containers={name: value['health'] for name, value in containers.items()}), indent=2))
    raise SystemExit(1 if result['failed'] else 0)


if __name__ == '__main__':
    main()
