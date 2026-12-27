"""A shared local GPU lease for image and video generators."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import time

LOCK_PATH = Path(__file__).resolve().parent/'data/generation-gpu.lock'


class GenerationBusyError(TimeoutError):
    """Busy hardware must queue/hold, never trigger a competing fallback."""


@contextmanager
def generation_gpu(timeout=2400, path=None, *, check_cancel=lambda: None):
    path = Path(path) if path is not None else LOCK_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # Linux flock works on a read-only descriptor. Both the host user and the
    # container may therefore lock the same 0644 file regardless of its owner.
    descriptor=os.open(path,os.O_CREAT|os.O_RDONLY,0o644)
    deadline=time.monotonic()+timeout
    try:
        while True:
            check_cancel()
            try:
                fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    raise GenerationBusyError('GPU lokal sedang dipakai generator lain; pekerjaan tetap ditahan.')
                time.sleep(.1)
        yield
    finally:
        fcntl.flock(descriptor,fcntl.LOCK_UN)
        os.close(descriptor)
