"""Read-only host observations of the current deployment; no application changes."""
from pathlib import Path
from datetime import datetime, timezone
import json,time,subprocess
root=Path(__file__).resolve().parent
for sample in range(1000):
    archives=[];seen=set()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            command=(proc/'comm').read_text().strip()
            if command.startswith(('python','pip')):
                for descriptor in (proc/'fd').iterdir():
                    try:
                        target=str(descriptor.readlink())
                        if '/pip-' in target and '.whl' in target:
                            stat=descriptor.stat();key=(stat.st_dev,stat.st_ino)
                            if key not in seen:
                                seen.add(key);archives.append(dict(name=Path(target).name,downloaded_mb=round(stat.st_size/1e6,1)))
                    except (PermissionError,FileNotFoundError,ProcessLookupError):pass
            if command!='curl':continue
            for name in ['blender.tar.xz','deno.zip']:
                path=proc/'root/tmp'/name
                if path.is_file():archives.append(dict(name=name,downloaded_mb=round(path.stat().st_size/1e6,1)))
        except (PermissionError,FileNotFoundError,ProcessLookupError):pass
    lines=(root/'deploy.log').read_text(errors='replace').splitlines()
    stats=subprocess.run(['docker','stats','--no-stream','--format','{{.CPUPerc}} | {{.MemUsage}}','buildx_buildkit_clipforge-export0'],capture_output=True,text=True,timeout=15)
    row=dict(at=datetime.now(timezone.utc).isoformat(),archives=archives,builder=stats.stdout.strip(),latest_log=next((line.strip() for line in reversed(lines) if line.strip()),'')[:450])
    with (root/'build-observations.jsonl').open('a') as output:output.write(json.dumps(row)+'\n')
    print(json.dumps(row),flush=True)
    if (root/'deployment-verification.json').exists() or 'failed to solve:' in '\n'.join(lines[-40:]):
        break
    time.sleep(45)
