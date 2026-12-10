"""Keep every backend test session away from the user's study data."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit


_REAL_DATA = (Path(__file__).resolve().parents[2] / "data").resolve()
_test_data: TemporaryDirectory[str] | None = None
_previous_data_dir: str | None = None
_original_os_open = os.open


def _guard_real_data(event: str, args: tuple[object, ...]) -> None:
    if event not in {"open", "sqlite3.connect"} or not args:
        return
    raw = args[0]
    if not isinstance(raw, (str, bytes, os.PathLike)):
        return
    path = os.fsdecode(raw)
    if path == ":memory:":
        return
    if path.startswith("file:"):
        path = unquote(urlsplit(path).path)
    # The audit event for os.open does not include dir_fd. A relative path can
    # belong to another directory, as in pytest's temporary-directory cleanup.
    if event == "open" and not Path(path).is_absolute() and args[1] is None:
        return
    candidate = Path(path).expanduser().resolve()
    if candidate == _REAL_DATA or _REAL_DATA in candidate.parents:
        raise RuntimeError(f"Backend tests must not open the repository data directory: {candidate}")


def _guarded_os_open(
    path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
    flags: int,
    mode: int = 0o777,
    *,
    dir_fd: int | None = None,
) -> int:
    candidate = Path(os.fsdecode(path))
    if dir_fd is not None and not candidate.is_absolute():
        try:
            if hasattr(fcntl, "F_GETPATH"):
                base = fcntl.fcntl(dir_fd, fcntl.F_GETPATH, bytes(1024))
                parent = Path(os.fsdecode(base.split(b"\0", 1)[0]))
            else:
                parent = Path(os.readlink(f"/proc/self/fd/{dir_fd}"))
        except OSError as exc:
            raise RuntimeError("Backend tests could not verify an open directory") from exc
        candidate = parent / candidate
    _guard_real_data("sqlite3.connect", (candidate,))
    return _original_os_open(path, flags, mode, dir_fd=dir_fd)


def pytest_configure() -> None:
    global _test_data, _previous_data_dir
    _test_data = TemporaryDirectory(prefix="book-keeper-backend-test-")
    _previous_data_dir = os.environ.get("DATA_DIR")
    os.environ["DATA_DIR"] = str(Path(_test_data.name) / "data")
    os.open = _guarded_os_open
    sys.addaudithook(_guard_real_data)


def pytest_unconfigure() -> None:
    os.open = _original_os_open
    if _previous_data_dir is None:
        os.environ.pop("DATA_DIR", None)
    else:
        os.environ["DATA_DIR"] = _previous_data_dir
    if _test_data is not None:
        _test_data.cleanup()
