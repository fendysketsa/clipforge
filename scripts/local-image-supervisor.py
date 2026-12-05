#!/usr/bin/env python3
"""On-demand supervisor for the local Z-Image ``sd-server``.

The supervisor keeps the tiny TCP listener on the upstream port alive, starts
``sd-server`` only when a request actually arrives, and stops it again after a
configurable idle period. This lets the laptop reclaim ~1.6 GB of RAM without
requiring a separate activation command or socket-activation support in
``sd-server``.

All real request traffic is relayed byte-for-byte, so the HTTP gateway at 7860
and direct SD-API clients at 7861 keep working unchanged.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import threading
import time
import urllib.request


def log(message: str) -> None:
    print(f"[local-image-supervisor] {message}", flush=True)


class Supervisor:
    def __init__(
        self,
        listen_port: int,
        server_port: int,
        command: list[str],
        idle_timeout: float,
        start_timeout: float,
    ) -> None:
        self.listen_port = listen_port
        self.server_port = server_port
        self.command = command
        self.idle_timeout = max(30.0, idle_timeout)
        self.start_timeout = max(30.0, start_timeout)
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._active = 0
        self._last_activity = time.monotonic()
        self._stop = threading.Event()
        self._listener: socket.socket | None = None

    def _server_ready(self) -> bool:
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{self.server_port}/v1/models"
            )
            with urllib.request.urlopen(request, timeout=2) as response:
                return 200 <= response.status < 300
        except Exception:
            return False

    def ensure_server(self) -> None:
        """Start sd-server if needed and wait until it answers HTTP."""
        with self._start_lock:
            with self._lock:
                process = self._process
            if process is not None and process.poll() is None and self._server_ready():
                self._touch()
                return
            if process is not None and process.poll() is not None:
                with self._lock:
                    if self._process is process:
                        self._process = None
            log("starting sd-server on demand")
            process = subprocess.Popen(
                self.command,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            with self._lock:
                self._process = process
            deadline = time.monotonic() + self.start_timeout
            while time.monotonic() < deadline and not self._stop.is_set():
                code = process.poll()
                if code is not None:
                    with self._lock:
                        if self._process is process:
                            self._process = None
                    raise RuntimeError(f"sd-server keluar saat start (kode {code})")
                if self._server_ready():
                    self._touch()
                    log("sd-server ready")
                    return
                time.sleep(0.5)
            self.stop_server("startup timeout")
            raise RuntimeError("sd-server tidak siap sebelum batas waktu")

    def stop_server(self, reason: str) -> None:
        with self._lock:
            process = self._process
        if process is None:
            return
        if process.poll() is not None:
            with self._lock:
                if self._process is process:
                    self._process = None
            return
        log(f"stopping sd-server ({reason})")
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            process.wait()
        with self._lock:
            if self._process is process:
                self._process = None

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    def _idle_loop(self) -> None:
        while not self._stop.wait(5.0):
            with self._lock:
                active = self._active
                process = self._process
            if process is None or process.poll() is not None or active:
                continue
            if time.monotonic() - self._last_activity >= self.idle_timeout:
                self.stop_server(f"idle {self.idle_timeout:.0f}s")

    @staticmethod
    def _relay(source: socket.socket, target: socket.socket) -> None:
        try:
            while True:
                chunk = source.recv(65536)
                if not chunk:
                    break
                target.sendall(chunk)
        except OSError:
            pass
        finally:
            try:
                target.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    def _serve_connection(self, client: socket.socket) -> None:
        upstream: socket.socket | None = None
        with self._lock:
            self._active += 1
        self._touch()
        try:
            try:
                self.ensure_server()
                upstream = socket.create_connection(
                    ("127.0.0.1", self.server_port), timeout=self.start_timeout
                )
            except Exception as exc:
                log(f"request ditolak: {exc}")
                body = json.dumps({"error": f"Model gambar lokal belum siap: {exc}"}).encode()
                client.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Type: application/json\r\n"
                    + f"Content-Length: {len(body)}\r\n".encode()
                    + b"Connection: close\r\n\r\n"
                    + body
                )
                return
            upstream.settimeout(None)
            client.settimeout(None)
            worker = threading.Thread(
                target=self._relay, args=(client, upstream), daemon=True
            )
            worker.start()
            self._relay(upstream, client)
            worker.join(timeout=5.0)
        finally:
            for connection in (upstream, client):
                if connection is not None:
                    try:
                        connection.close()
                    except OSError:
                        pass
            with self._lock:
                self._active = max(0, self._active - 1)
            self._touch()

    def stop(self, *_args: object) -> None:
        self._stop.set()
        listener = self._listener
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass

    def run(self) -> int:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", self.listen_port))
        listener.listen(128)
        self._listener = listener
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, self.stop)
            signal.signal(signal.SIGINT, self.stop)
        log(
            f"listening on 127.0.0.1:{self.listen_port} -> "
            f"sd-server 127.0.0.1:{self.server_port}; "
            f"idle timeout {self.idle_timeout:.0f}s"
        )
        threading.Thread(target=self._idle_loop, daemon=True).start()
        try:
            while not self._stop.is_set():
                try:
                    client, _address = listener.accept()
                except OSError:
                    break
                threading.Thread(
                    target=self._serve_connection, args=(client,), daemon=True
                ).start()
        finally:
            self.stop()
            self.stop_server("shutdown")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen-port", type=int, default=7861)
    parser.add_argument("--server-port", type=int, default=7862)
    parser.add_argument(
        "--idle-timeout",
        type=float,
        default=float(os.environ.get("LOCAL_IMAGE_IDLE_TIMEOUT_SECONDS", "900")),
    )
    parser.add_argument(
        "--start-timeout",
        type=float,
        default=float(os.environ.get("LOCAL_IMAGE_START_TIMEOUT_SECONDS", "600")),
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("perintah sd-server wajib diberikan setelah --")
    supervisor = Supervisor(
        listen_port=args.listen_port,
        server_port=args.server_port,
        command=command,
        idle_timeout=args.idle_timeout,
        start_timeout=args.start_timeout,
    )
    return supervisor.run()


if __name__ == "__main__":
    raise SystemExit(main())
