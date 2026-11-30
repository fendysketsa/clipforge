"""Rendered five-second isolated acceptance clips; no narration/network/publication."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import hashlib
import json
from pathlib import Path

from .evidence import inspect_render
from .production import render_job, source_identity, verify_backend

CASES={
    'A':('walk','wide','Natural walking: world-space stance foot locks'),
    'B':('ride','wide','Bicycle: hands, seat, pedals and rolling wheels'),
    'C':('fall','wide','Ballistic fall, ground contact and impact settling'),
    'D':('help_stand','wide','Paired assisted rise with one shared hand target'),
    'E':('emotional','close','Continuous facial emotion and camera focus'),
    'F':('walk','wide','Layered village environment, lighting and tracking parallax'),
}


def run_acceptance(out: Path, *, fps=12, width=540, height=960, engine='CYCLES', samples=12, cases=None):
    from .director import _characters
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    verify_backend()
    characters=_characters([
        {'name':'Anak','role':'anak','appearance':'rambut pendek, kaos biru'},
        {'name':'Penolong','role':'dewasa','appearance':'rambut gelap, kemeja hijau'}], 'acceptance')
    identity=source_identity()
    def run_case(key):
        action,camera,description=CASES[key]
        work=out/key
        job=dict(characters=[item.model_dump() for item in characters],fps=fps,width=width,height=height,
                 engine=engine,samples=samples,
                 shots=[dict(scene_id=1,action=action,actor='c1',partner='c2',duration=5.,
                             camera=camera,movement='dolly_in' if key=='E' else 'tracking',
                             azimuth=.10 if key=='E' else .65 if key in {'A','B','F'} else .23)])
        print(f'ACCEPTANCE {key}: {description}',flush=True)
        output=render_job(job,work)
        evidence=inspect_render(output,work/'telemetry.json',expected_frames=5*fps,fps=fps,size=(width,height))
        evidence.update(output=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest(),description=description)
        evidence['source_identity']=identity
        (work/'checks.json').write_text(json.dumps(evidence,indent=2))
        return key,evidence
    # Each case owns its Blender process and files; bound concurrency for 4 GB GPUs.
    with ThreadPoolExecutor(max_workers=2) as pool:
        tests=dict(pool.map(run_case,cases or CASES))
    if source_identity()!=identity:
        raise RuntimeError('Source changed during acceptance tests; evidence is stale')
    report=dict(schema=1,source_identity=identity,tests=tests,
                passed=set(tests)==set(CASES) and all(test['passed'] for test in tests.values()),
                scope='mechanical_and_encoded_video_checks',visual_review='pending',production_quality_claim=False)
    (out/'acceptance.json').write_text(json.dumps(report,indent=2))
    return report
