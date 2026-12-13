import hashlib
from types import SimpleNamespace
import pytest
import build_download as module


def test_connection_reset_resumes_partial_archive_and_requires_checksum(tmp_path,monkeypatch):
    target=tmp_path/'archive';calls=[]
    def run(command,**kwargs):
        calls.append(command)
        if len(calls)==1:target.write_bytes(b'abc');return SimpleNamespace(returncode=56)
        assert target.read_bytes()==b'abc'
        target.write_bytes(b'abcdef');return SimpleNamespace(returncode=0)
    monkeypatch.setattr(module.subprocess,'run',run);monkeypatch.setattr(module.time,'sleep',lambda _:None)
    module.download('https://example.invalid/archive',target,sha256=hashlib.sha256(b'abcdef').hexdigest())
    assert len(calls)==2 and '--continue-at' in calls[1]


def test_corrupt_success_response_never_passes_archive_verification(tmp_path,monkeypatch):
    target=tmp_path/'archive';calls=[]
    def run(command,**kwargs):
        calls.append(command);target.write_bytes(b'wrong');return SimpleNamespace(returncode=0)
    monkeypatch.setattr(module.subprocess,'run',run);monkeypatch.setattr(module.time,'sleep',lambda _:None)
    with pytest.raises(RuntimeError,match='2 bounded attempts'):
        module.download('https://example.invalid/archive',target,sha256='0'*64,attempts=2)
    assert len(calls)==2 and not target.exists()


def test_range_rejection_restarts_from_zero(tmp_path,monkeypatch):
    target=tmp_path/'archive';target.write_bytes(b'partial');calls=[]
    def run(command,**kwargs):
        calls.append(command)
        if len(calls)==1:return SimpleNamespace(returncode=33)
        assert not target.exists();target.write_bytes(b'complete');return SimpleNamespace(returncode=0)
    monkeypatch.setattr(module.subprocess,'run',run);monkeypatch.setattr(module.time,'sleep',lambda _:None)
    module.download('https://example.invalid/archive',target,sha256=hashlib.sha256(b'complete').hexdigest())
    assert len(calls)==2
