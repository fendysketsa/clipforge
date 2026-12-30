"""Stage only checksum-verified wheels; an empty cache remains a normal build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlparse


TRUSTED_WHEEL_HOSTS = frozenset({
    'files.pythonhosted.org',
    'download.pytorch.org',
    'download-r2.pytorch.org',
})


def stage(source,destination):
    source=Path(source);destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    manifest=source/'manifest.json'
    if not manifest.is_file():
        print('No preserved wheels; downloading dependencies normally.',flush=True)
        return 0
    payload=json.loads(manifest.read_text())
    if payload.get('schema')!=1:raise ValueError('Unsupported preserved-wheel manifest.')
    count=0
    for row in payload.get('wheels',[]):
        name=row['filename'];digest=row['sha256'];url=urlparse(row['source_url'])
        if (Path(name).name!=name or not name.endswith('.whl') or
                not re.fullmatch('[a-f0-9]{64}',digest) or url.scheme!='https' or
                url.hostname not in TRUSTED_WHEEL_HOSTS or url.username or url.password):
            raise ValueError('Invalid preserved-wheel identity.')
        path=source/name
        if path.is_symlink() or not path.is_file():raise ValueError('Preserved wheel missing or symlinked.')
        with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=digest or path.stat().st_size!=row['size']:
            raise ValueError('Preserved wheel checksum mismatch: '+name)
        shutil.copyfile(path,destination/name);count+=1
    print(f'Staged {count} checksum-verified wheels.',flush=True)
    return count


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source');parser.add_argument('destination')
    args=parser.parse_args();stage(args.source,args.destination)
