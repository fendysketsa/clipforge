"""One-shot post-build housekeeping. Never remove runtime or publication data."""
import json
import os
from pathlib import Path
import subprocess

PROJECT = Path('/www/wwwroot/clipper/clipforge')
# Keep the build cache while the disk has room: a warm cache turns a one-hour
# cold build into minutes. Below this margin the cache is reclaimable space.
MIN_FREE_GB = 60


def free_bytes(path):
    stats = os.statvfs(path)
    return stats.f_bavail * stats.f_frsize


def cache_size(target):
    size = 0
    for directory,_,files in os.walk(target,followlinks=False):
        for name in files:
            path=Path(directory)/name
            if not path.is_symlink():size+=path.stat().st_size
    return size


def cleanup(project=PROJECT, *, min_free_gb=None):
    project=Path(project)
    if not (project/'docker-compose.yml').is_file() or not (project/'AGENTS.md').is_file():
        raise RuntimeError('Refusing cleanup outside the mounted ClipForge deployment.')
    target=project/'.build-cache'
    # Do not traverse a substituted cache directory into models or live data.
    if target.is_symlink():
        raise RuntimeError('Refusing a symlink in place of the build cache.')
    limit = MIN_FREE_GB if min_free_gb is None else min_free_gb
    limit = float(os.environ.get('CLIPFORGE_BUILD_CACHE_MIN_FREE_GB', limit))
    free = free_bytes(project)
    existed=target.exists()
    if existed and limit > 0 and free >= limit * 1024 ** 3:
        # Dockerfile changes still invalidate the matching layers on their own,
        # so a warm cache never blocks a new dependency install.
        return dict(kept=str(target),existed=True,freed_bytes=0,free_bytes=free,
                    min_free_bytes=int(limit * 1024 ** 3),
                    reason='disk still has room; a warm build cache is faster')
    size=cache_size(target) if existed else 0
    subprocess.run(['rm','-rf','--',str(target)],check=True)
    if target.exists() or target.is_symlink():raise RuntimeError('Build cache cleanup did not finish.')
    return dict(removed=str(target),existed=existed,freed_bytes=size,free_bytes=free,
                min_free_bytes=int(limit * 1024 ** 3),
                reason='cache reclaimed' if existed else 'no cache present')


if __name__=='__main__':print(json.dumps(cleanup()),flush=True)
