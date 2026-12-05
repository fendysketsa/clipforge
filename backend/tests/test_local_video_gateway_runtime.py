from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

import local_video_gateway_runtime as runtime
import facebook_3d_motion as motion
import facebook_graphics as graphics


def test_current_gateway_never_restarts_and_reports_artistic_hold(monkeypatch):
    monkeypatch.setattr(runtime, 'current', lambda:dict(loaded_pipeline_sha256=motion.pipeline_digest(),
        graphics_finishing_version=graphics.VERSION,ready=False))
    monkeypatch.setattr(runtime.subprocess, 'run', lambda *a,**k:pytest.fail('restart current gateway'))
    assert runtime.synchronize()==dict(state='current',motion_ready=False)


def setup_host(monkeypatch):
    monkeypatch.setenv('CLIPFORGE_SERVICE','backend')
    monkeypatch.setattr(runtime,'current',lambda:dict(graphics_finishing_version=1))
    monkeypatch.setattr(Path,'is_socket',lambda _:True)
    original=Path.stat
    monkeypatch.setattr(Path,'stat',lambda path,*a,**k:SimpleNamespace(st_uid=1000,st_gid=1000)
        if path.name=='bus' else original(path,*a,**k))
    monkeypatch.setattr(runtime.shutil,'which',lambda name:'/usr/bin/'+name)


def test_startup_restart_is_scoped_to_fixed_gateway_unit_and_idle_gpu(monkeypatch):
    setup_host(monkeypatch)
    monkeypatch.setattr('gpu_lease.generation_gpu',lambda **k:nullcontext())
    calls=[]
    monkeypatch.setattr(runtime.subprocess,'run',lambda args,**k:calls.append(args))
    assert runtime.synchronize()['state']=='restart_requested'
    assert calls[0][-2:]==['string:fendy-clipper-local-image.service','string:replace']
    assert calls[0][:7]==['setpriv','--reuid','1000','--regid','1000','--clear-groups','dbus-send']


def test_busy_render_is_never_interrupted_by_startup(monkeypatch):
    setup_host(monkeypatch)
    @contextmanager
    def busy(**kwargs):
        raise TimeoutError('busy')
        yield
    monkeypatch.setattr('gpu_lease.generation_gpu',busy)
    monkeypatch.setattr(runtime.subprocess,'run',lambda *a,**k:pytest.fail('stopped active render'))
    assert runtime.synchronize()['state']=='deferred'


def test_unavailable_optional_gateway_does_not_break_backend_startup(monkeypatch):
    monkeypatch.setenv('CLIPFORGE_SERVICE','backend')
    monkeypatch.setattr(runtime,'current',lambda:(_ for _ in ()).throw(ConnectionError('offline')))
    monkeypatch.setattr(Path,'is_socket',lambda _:False)
    assert runtime.synchronize()['state']=='held'
