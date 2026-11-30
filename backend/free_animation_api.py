"""Operator-facing local animation jobs; no publication or paid provider routing."""
from __future__ import annotations

import json
from pathlib import Path
import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

import free_animation


class AnimationRequest(BaseModel):
    source: str = Field(min_length=1)
    prompt: str = Field(default='', max_length=4000)
    mode: Literal['opencv', 'hybrid'] = 'hybrid'
    seconds: float = Field(default=3, ge=1, le=5)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


def resolve_source(value: str, outputs: Path, uploads: Path) -> Path:
    candidate = Path(value)
    options = [candidate] if candidate.is_absolute() else [uploads / candidate, outputs / candidate]
    for path in options:
        path = path.resolve()
        if any(path.is_relative_to(root.resolve()) for root in (outputs, uploads)) and path.is_file():
            if path.stat().st_size > 1024**3:
                raise ValueError('Source exceeds the 1 GiB experiment limit')
            return path
    raise ValueError('Source must be an existing file inside uploads or outputs')


def create_router(outputs: Path, uploads: Path) -> APIRouter:
    router = APIRouter(prefix='/api/free-animation', tags=['free-animation'])
    def record_path(job_id):
        return free_animation.data_dir() / 'jobs' / f'{job_id}.json'
    def save(job_id, payload):
        from deployment_runtime import write_json
        write_json(record_path(job_id), payload)
    def execute(job_id, source, request):
        save(job_id, {'id': job_id, 'status': 'running', 'publication_allowed': False})
        try:
            receipt = free_animation.run(source, outputs / 'free-animation' / job_id,
                                         prompt=request.prompt, mode=request.mode,
                                         seconds=request.seconds, seed=request.seed)
            save(job_id, {'id': job_id, **receipt, 'output_url': f'/outputs/free-animation/{job_id}/final.mp4'})
        except Exception as exc:
            save(job_id, {'id': job_id, 'status': 'failed', 'error': str(exc), 'publication_allowed': False})

    @router.get('/capabilities')
    def capabilities():
        return free_animation.capabilities()

    @router.post('/jobs', status_code=202)
    def create(request: AnimationRequest, background: BackgroundTasks):
        try:
            source = resolve_source(request.source, outputs, uploads)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if request.mode == 'hybrid':
            if not request.prompt.strip():
                raise HTTPException(400, 'Hybrid animation requires a visual/action prompt')
            ready = free_animation.capabilities()
            if not ready['neural_ready']:
                raise HTTPException(503, ready.get('reason', 'Neural worker not ready'))
        job_id = uuid.uuid4().hex
        payload = {'id': job_id, 'status': 'queued', 'publication_allowed': False,
                   'billing': 'local_only_no_paid_api'}
        save(job_id, payload)
        background.add_task(execute, job_id, source, request)
        return payload

    @router.get('/jobs/{job_id}')
    def get(job_id: str):
        if len(job_id) != 32 or any(c not in '0123456789abcdef' for c in job_id):
            raise HTTPException(404, 'Job not found')
        path = record_path(job_id)
        if not path.is_file():
            raise HTTPException(404, 'Job not found')
        return json.loads(path.read_text())

    return router
