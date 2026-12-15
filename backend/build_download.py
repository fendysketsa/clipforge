"""Bounded, resumable build downloads. Never install an unverified archive."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import time


def download(url,output,*,sha256=None,attempts=10,max_seconds=1200):
    if not url.startswith('https://'):raise ValueError('Build downloads require HTTPS.')
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(1,attempts+1):
        size=output.stat().st_size if output.exists() else 0
        print(f'Build download attempt {attempt}/{attempts}; resume at {size} bytes',flush=True)
        command=['curl','--fail','--location','--silent','--show-error',
            '--connect-timeout','30','--max-time',str(max_seconds),
            '--speed-limit','4096','--speed-time','120',
            '--continue-at','-','--output',str(output),url]
        try:code=subprocess.run(command,timeout=max_seconds+30,check=False).returncode
        except subprocess.TimeoutExpired:code=28
        if code==0 and output.is_file() and output.stat().st_size:
            digest=None
            if sha256:
                with output.open('rb') as archive:
                    digest=hashlib.file_digest(archive,'sha256').hexdigest()
            if not sha256 or digest==sha256:
                print('Build download complete'+('; SHA-256 verified' if sha256 else ''),flush=True)
                return output
            print('Archive checksum mismatch; retrying from zero.',flush=True)
            output.unlink()
        elif code in {22,33,36}:
            # HTTP error/range rejection: the next attempt requests a full file.
            output.unlink(missing_ok=True)
        if attempt<attempts:time.sleep(min(2**attempt,8))
    raise RuntimeError(f'Build download failed after {attempts} bounded attempts.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--sha256')
    parser.add_argument('url');parser.add_argument('output')
    args=parser.parse_args()
    download(args.url,args.output,sha256=args.sha256)
