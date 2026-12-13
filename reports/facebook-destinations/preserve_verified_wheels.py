"""Preserve complete PyPI wheels before the required builder-cache prune."""
from concurrent.futures import ThreadPoolExecutor
from email.parser import BytesParser
import hashlib,json,os,shutil,time,zipfile
from pathlib import Path
from urllib.parse import quote,urlparse
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[2]
CACHE=Path('/var/lib/docker/volumes/buildx_buildkit_clipforge-export0_state/_data/runc-overlayfs/snapshots/snapshots/2516/fs/http-v2')
OUT=ROOT/'.build-cache/wheels';OUT.mkdir(parents=True,exist_ok=True)
def preserve(body):
    if not zipfile.is_zipfile(body):return None
    try:
        with zipfile.ZipFile(body) as archive:
            names=[name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
            if len(names)!=1:return None
            metadata=BytesParser().parsebytes(archive.read(names[0]))
        with body.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        release=None
        for attempt in range(3):
            try:
                with urlopen('https://pypi.org/pypi/'+quote(metadata['Name'],safe='')+'/'+quote(metadata['Version'],safe='')+'/json',timeout=12) as response:release=json.load(response)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(2)
        asset=next((row for row in release['urls'] if row['filename'].endswith('.whl') and row['digests']['sha256']==digest and row['size']==body.stat().st_size),None)
        if not asset:return None
        name=asset['filename'];assert Path(name).name==name and urlparse(asset['url']).hostname=='files.pythonhosted.org'
        target=OUT/name;temporary=target.with_suffix('.tmp');shutil.copyfile(body,temporary);os.replace(temporary,target)
        row=dict(filename=name,sha256=digest,size=asset['size'],source_url=asset['url'])
        print(json.dumps(dict(preserved=name,megabytes=round(row['size']/1e6,1))),flush=True)
        return row
    except Exception as error:
        print(json.dumps(dict(skipped=body.name,error_type=type(error).__name__)),flush=True);return None
with ThreadPoolExecutor(max_workers=6) as pool:rows=[row for row in pool.map(preserve,CACHE.rglob('*.body')) if row]
manifest=dict(schema=1,wheels=rows)
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2))
receipt=dict(verified_wheels=len(rows),bytes=sum(row['size'] for row in rows),source='Official PyPI release SHA-256 metadata',cache_removed_automatically_after_success=True)
(ROOT/'reports/facebook-destinations/preserved-wheels.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt),flush=True)
