import importlib.util
import signal
import socket
import threading
from pathlib import Path

import pytest


SUPERVISOR_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-image-supervisor.py"
SPEC = importlib.util.spec_from_file_location("local_image_supervisor", SUPERVISOR_PATH)
assert SPEC and SPEC.loader
supervisor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(supervisor)


class FakeProcess:
    pid = 424242
    returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return 0


def test_relay_forwards_bytes_and_half_closes():
    source, source_peer = socket.socketpair()
    target, target_peer = socket.socketpair()
    worker = threading.Thread(
        target=supervisor.Supervisor._relay, args=(source, target), daemon=True
    )
    worker.start()
    source_peer.sendall(b"hello-sd")
    source_peer.close()
    worker.join(2)
    assert target_peer.recv(32) == b"hello-sd"
    assert target_peer.recv(32) == b""
    source.close()
    target.close()
    target_peer.close()


def test_stop_server_terminates_the_process_group(monkeypatch):
    calls = []
    monkeypatch.setattr(supervisor.os, "killpg", lambda pid, sig: calls.append((pid, sig)))
    instance = supervisor.Supervisor(0, 0, ["true"], 900, 60)
    instance._process = FakeProcess()
    instance.stop_server("test")
    assert calls == [(424242, signal.SIGTERM)]
    assert instance._process is None


def test_startup_failure_is_reported(monkeypatch):
    class Dead(FakeProcess):
        returncode = 9

    monkeypatch.setattr(supervisor.subprocess, "Popen", lambda *args, **kwargs: Dead())
    instance = supervisor.Supervisor(0, 0, ["dead"], 900, 60)
    monkeypatch.setattr(instance, "_server_ready", lambda: False)
    with pytest.raises(RuntimeError, match="kode 9"):
        instance.ensure_server()
    assert instance._process is None
