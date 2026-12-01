"""Preview and prune only the disposable roots registered by the backend."""

import os
import stat
from errno import EEXIST, ENOTEMPTY
from pathlib import Path
from typing import TypedDict


CACHE_GRACE_SECONDS = 3600


class SweepResult(TypedDict):
    files: int
    bytes: int
    directories: int
    errors: int
    deferred: bool


def sweep(
    root: Path, *, now: float, retention: int, max_bytes: int | None = None, preview: bool = False
) -> SweepResult:
    result: SweepResult = dict(files=0, bytes=0, directories=0, errors=0, deferred=False)
    try:
        if root.absolute() != root.resolve():
            result["errors"] += 1
            return result
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return result
    except (OSError, RuntimeError):
        result["errors"] += 1
        return result
    try:
        _sweep_open_root(fd, now, retention, max_bytes, preview, result)
    finally:
        os.close(fd)
    return result


def _sweep_open_root(
    root_fd: int, now: float, retention: int, max_bytes: int | None, preview: bool, result: SweepResult
) -> None:
    candidates: list[tuple[Path, os.stat_result]] = []
    emptied: set[Path] = set()

    def count_error(error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            result["errors"] += 1

    # fwalk keeps each parent open for stat and unlink and never follows symlinks.
    for directory, subdirs, filenames, fd in os.fwalk(".", dir_fd=root_fd, onerror=count_error):
        folder = Path(directory)
        if not preview and directory != "." and not subdirs and not filenames:
            try:
                if now - os.fstat(fd).st_mtime >= retention:
                    emptied.add(folder)
            except OSError as error:
                count_error(error)
        for name in filenames:
            if name == ".gitignore":
                continue
            try:
                found = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError as error:
                count_error(error)
                continue
            if stat.S_ISREG(found.st_mode) and found.st_nlink == 1:
                candidates.append((folder / name, found))

    remaining = sum(found.st_size for _, found in candidates)
    if max_bytes is not None and remaining > max_bytes:
        candidates.sort(key=lambda item: item[1].st_mtime_ns)

    selected: dict[Path, dict[str, os.stat_result]] = {}
    for path, found in candidates:
        age = now - found.st_mtime
        over_budget = max_bytes is not None and remaining > max_bytes
        if age < CACHE_GRACE_SECONDS or (age < retention and not over_budget):
            continue
        remaining -= found.st_size
        if preview:
            result["files"] += 1
            result["bytes"] += found.st_size
        else:
            selected.setdefault(path.parent, {})[path.name] = found

    if not selected and not emptied:
        return

    for directory, subdirs, _, fd in os.fwalk(".", dir_fd=root_fd, topdown=False, onerror=count_error):
        folder = Path(directory)
        for name, found in selected.get(folder, {}).items():
            try:
                latest = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if (latest.st_dev, latest.st_ino, latest.st_ctime_ns) != (
                    found.st_dev, found.st_ino, found.st_ctime_ns
                ):
                    continue
                os.unlink(name, dir_fd=fd)
            except OSError as error:
                count_error(error)
                continue
            emptied.add(folder)
            result["files"] += 1
            result["bytes"] += found.st_size

        for name in subdirs:
            if folder / name not in emptied:
                continue
            try:
                os.rmdir(name, dir_fd=fd)
            except OSError as error:
                if error.errno not in (ENOTEMPTY, EEXIST):
                    count_error(error)
                continue
            emptied.add(folder)
            result["directories"] += 1
