"""One-shot post-build housekeeping. Never remove runtime or publication data."""
import json
import os
from pathlib import Path
import subprocess

PROJECT = Path('/www/wwwroot/clipper/clipforge')


def cleanup(project=PROJECT):
    project=Path(project)
    if not (project/'docker-compose.yml').is_file() or not (project/'AGENTS.md').is_file():
        raise RuntimeError('Refusing cleanup outside the mounted ClipForge deployment.')
    target=project/'.build-cache'
    # Do not traverse a substituted cache directory into models or live data.
    if target.is_symlink():
        raise RuntimeError('Refusing a symlink in place of the build cache.')
    existed=target.exists()
    size=0
    if existed:
        for directory,_,files in os.walk(target,followlinks=False):
            for name in files:
                path=Path(directory)/name
                if not path.is_symlink():size+=path.stat().st_size
    subprocess.run(['rm','-rf','--',str(target)],check=True)
    if target.exists() or target.is_symlink():raise RuntimeError('Build cache cleanup did not finish.')
    return dict(removed=str(target),existed=existed,freed_bytes=size)


if __name__=='__main__':print(json.dumps(cleanup()),flush=True)
