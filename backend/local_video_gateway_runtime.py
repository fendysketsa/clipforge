"""Reconcile the existing host gateway during normal Compose startup.

Only its fixed user unit may be restarted, under the shared idle GPU lease.
No model cache, browser identity, operator settings or acceptance is changed.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlopen


def current():
    from facebook_3d_motion import gateway_url
    with urlopen(gateway_url(), timeout=5) as response:
        return json.load(response)


def synchronized(info):
    from facebook_3d_motion import pipeline_digest
    from facebook_graphics import VERSION
    return (isinstance(info, dict) and info.get('loaded_pipeline_sha256') == pipeline_digest()
            and info.get('graphics_finishing_version') == VERSION)


def synchronize():
    """A busy/unavailable optional provider is held; it cannot stop the backend."""
    try:
        info = current()
        if synchronized(info):
            return dict(state='current', motion_ready=info.get('ready') is True)
    except (OSError, ValueError):
        info = None
    if os.environ.get('CLIPFORGE_SERVICE') != 'backend':
        return dict(state='held', reason='Gateway synchronization runs in normal backend startup.')
    runtime = Path(os.environ.get('YOUTUBE_HOST_RUNTIME_DIR', '/run/fendy-clipper-host-user'))
    bus = runtime/'bus'
    if not bus.is_socket() or not shutil.which('dbus-send') or not shutil.which('setpriv'):
        return dict(state='held', reason='Host user bus or gateway service control unavailable.')
    try:
        from gpu_lease import generation_gpu
        # Never stop a render already accepted by the host. A later provider
        # preflight retries reconciliation after the shared lease becomes free.
        with generation_gpu(timeout=0):
            owner = bus.stat()
            command = ['setpriv', '--reuid', str(owner.st_uid), '--regid', str(owner.st_gid), '--clear-groups',
                       'dbus-send', '--bus=unix:path='+str(bus), '--print-reply', '--reply-timeout=10000',
                       '--dest=org.freedesktop.systemd1', '/org/freedesktop/systemd1',
                       'org.freedesktop.systemd1.Manager.RestartUnit',
                       'string:fendy-clipper-local-image.service', 'string:replace']
            subprocess.run(command, capture_output=True, check=True, timeout=15)
        return dict(state='restart_requested', motion_ready=False)
    except TimeoutError:
        return dict(state='deferred', reason='GPU busy; active render preserved.')
    except (OSError, subprocess.SubprocessError):
        return dict(state='held', reason='Host gateway restart unavailable; motion remains held.')
