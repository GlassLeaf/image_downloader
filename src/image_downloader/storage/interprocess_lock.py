"""Portable, timeout-bound inter-process file locking."""

from __future__ import annotations

import asyncio
import builtins
import ctypes
import errno
import importlib
import os
import stat
import sys
import tempfile
import time
from collections.abc import Callable
from ctypes import wintypes
from functools import cache, partial
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Literal, Protocol, cast

from .._diagnostic import classified
from .._numeric import _is_finite
from ..exceptions import InterProcessLockError


class _LockOpenError(Exception):
    """A confirmed sharing violation and its optional identity-checked retry."""

    def __init__(self, cause: OSError, retry: Callable[[], BinaryIO] | None = None) -> None:
        super().__init__("verified lock sharing violation")
        self.cause, self.retry = cause, retry


class LockTimeoutError(InterProcessLockError):
    """A cooperating lock holder prevented acquisition before the deadline."""


def _warn_cleanup_failure(resource: str) -> None:
    try:
        sys.stderr.write(f"warning: inter-process lock cleanup failed ({resource})\n")
    except BaseException:
        pass


def _is_link_or_reparse(state: os.stat_result) -> bool:
    return stat.S_ISLNK(state.st_mode) or bool(
        getattr(state, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _same_file(left: os.stat_result, right: os.stat_result) -> bool:
    return (left.st_dev, left.st_ino) == (right.st_dev, right.st_ino)


def _directory_state(path: Path) -> os.stat_result:
    state = path.lstat()
    if _is_link_or_reparse(state) or not stat.S_ISDIR(state.st_mode):
        raise OSError(errno.EINVAL, "unsafe inter-process lock directory")
    return state


def _check_directory(path: Path, expected: os.stat_result) -> None:
    if not _same_file(_directory_state(path), expected):
        raise OSError(errno.EIO, "inter-process lock directory changed")


def _check_regular(state: os.stat_result) -> None:
    if _is_link_or_reparse(state) or not stat.S_ISREG(state.st_mode) or state.st_nlink != 1:
        raise OSError(errno.EINVAL, "unsafe inter-process lock file")


def _file_state(path: Path) -> os.stat_result | None:
    try:
        state = path.lstat()
    except FileNotFoundError:
        return None
    _check_regular(state)
    return state


def _write_lock_byte(stream: BinaryIO) -> None:
    if stream.write(b"\0") != 1:
        raise OSError(errno.EIO, "incomplete lock initialization write")
    stream.flush()


@cache
def _windows_crt() -> ctypes.CDLL | None:
    if os.name != "nt":
        return None
    try:
        library = ctypes.CDLL("ucrtbase.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        library._get_doserrno.argtypes = [ctypes.POINTER(ctypes.c_ulong)]
        library._get_doserrno.restype = ctypes.c_int
        library._set_doserrno.argtypes = [ctypes.c_ulong]
        library._set_doserrno.restype = ctypes.c_int
    except (OSError, AttributeError):
        return None
    return library


def _windows_open_error(library: ctypes.CDLL) -> int | None:
    code = ctypes.c_ulong()
    if library._get_doserrno(ctypes.byref(code)) != 0:
        return None
    return code.value


def _open_existing_append(path: str, flags: int) -> int:
    # Creation belongs to the completed-file publisher, never to this open.
    flags &= ~os.O_CREAT
    library = _windows_crt()
    if library is not None:
        library._set_doserrno(0)
    try:
        return os.open(path, flags)
    except OSError as error:
        if error.errno == errno.EACCES and library is not None and _windows_open_error(library) == 32:
            raise _LockOpenError(error) from error
        raise


def _remove_owned_temporary(path: Path, parent_state: os.stat_result, owned: os.stat_result | None) -> None:
    try:
        _check_directory(path.parent, parent_state)
        current = _file_state(path)
        if current is None:
            return
        if owned is None or not _same_file(current, owned):
            raise OSError(errno.EIO, "temporary lock file changed")
        path.unlink()
    except BaseException:
        _warn_cleanup_failure("temporary")


def _publish_windows_lock_file(path: Path, parent_state: os.stat_result) -> None:
    # Temporary Windows mitigation: publish a closed, nonempty file before open.
    # Protection-enabled comparisons still stall, including on existing empty files;
    # this cannot guarantee native I/O returns within the lock-wait timeout.
    # See workflow-history-lock-stability-comparison-2026-10-12.md for the limits.
    descriptor: int | None = None
    stream: BinaryIO | None = None
    temporary: Path | None = None
    owned: os.stat_result | None = None
    try:
        descriptor, name = tempfile.mkstemp(prefix=".id-lock-", dir=path.parent)
        temporary = Path(name)
        owned = os.fstat(descriptor)
        stream = os.fdopen(descriptor, "wb", buffering=0)
        descriptor = None
        _write_lock_byte(stream)
        stream.close()
        stream = None
        _check_directory(path.parent, parent_state)
        staged = _file_state(temporary)
        if staged is None or not _same_file(staged, owned):
            raise OSError(errno.EIO, "temporary lock file changed before publication")
        if _file_state(path) is not None:
            return
        try:
            # Windows rename refuses an existing destination. Do not use replace
            # or call this publisher on POSIX, whose rename may overwrite it.
            os.rename(temporary, path)
        except FileExistsError:
            if _file_state(path) is None:
                raise FileNotFoundError(errno.ENOENT, "published lock file disappeared") from None
        else:
            temporary = None
        _check_directory(path.parent, parent_state)
    finally:
        if stream is not None:
            try:
                stream.close()
            except BaseException:
                _warn_cleanup_failure("stream")
        if descriptor is not None:
            try:
                os.close(descriptor)
            except BaseException:
                _warn_cleanup_failure("descriptor")
        if temporary is not None:
            _remove_owned_temporary(temporary, parent_state, owned)


class _LockBackend(Protocol):
    def try_acquire(self, stream: BinaryIO) -> bool: ...

    def release(self, stream: BinaryIO) -> None: ...


class _FcntlModule(Protocol):
    LOCK_EX: int
    LOCK_SH: int
    LOCK_NB: int
    LOCK_UN: int

    def flock(self, file_descriptor: int, operation: int) -> None: ...


class _MsvcrtModule(Protocol):
    LK_NBLCK: int
    LK_UNLCK: int

    def locking(self, file_descriptor: int, operation: int, byte_count: int) -> None: ...


class _WindowsLockBackend:
    def try_acquire(self, stream: BinaryIO) -> bool:
        msvcrt = cast(_MsvcrtModule, importlib.import_module("msvcrt"))

        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                return False
            raise
        return True

    def release(self, stream: BinaryIO) -> None:
        msvcrt = cast(_MsvcrtModule, importlib.import_module("msvcrt"))

        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


if sys.platform == "win32":

    class _Overlapped(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    @cache
    def _windows_lock_api() -> ctypes.WinDLL:
        library = ctypes.WinDLL("kernel32", use_last_error=True)
        library.UnlockFileEx.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(_Overlapped),
        ]
        library.UnlockFileEx.restype = wintypes.BOOL
        library.LockFileEx.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(_Overlapped),
        ]
        library.LockFileEx.restype = wintypes.BOOL
        return library

    class _WindowsRangeLockBackend:
        def __init__(self, shared: bool) -> None:
            self.flags = 1 if shared else 3  # FAIL_IMMEDIATELY, optionally EXCLUSIVE_LOCK

        def try_acquire(self, stream: BinaryIO) -> bool:
            msvcrt = importlib.import_module("msvcrt")
            handle = msvcrt.get_osfhandle(stream.fileno())
            if _windows_lock_api().LockFileEx(handle, self.flags, 0, 1, 0, ctypes.byref(_Overlapped())):
                return True
            error = ctypes.get_last_error()
            if error == 33:  # ERROR_LOCK_VIOLATION
                return False
            raise ctypes.WinError(error)

        def release(self, stream: BinaryIO) -> None:
            msvcrt = importlib.import_module("msvcrt")
            handle = msvcrt.get_osfhandle(stream.fileno())
            if not _windows_lock_api().UnlockFileEx(handle, 0, 1, 0, ctypes.byref(_Overlapped())):
                raise ctypes.WinError(ctypes.get_last_error())


class _PosixLockBackend:
    def __init__(self, shared: bool = False) -> None:
        self.shared = shared

    def try_acquire(self, stream: BinaryIO) -> bool:
        fcntl = cast(_FcntlModule, importlib.import_module("fcntl"))

        try:
            mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
            fcntl.flock(stream.fileno(), mode | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                return False
            raise
        return True

    def release(self, stream: BinaryIO) -> None:
        fcntl = cast(_FcntlModule, importlib.import_module("fcntl"))

        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class InterProcessFileLock:
    """Timeout-bound file lock, with optional shared/exclusive coordination."""

    DEFAULT_TIMEOUT_SECONDS = 30.0
    POLL_INTERVAL_SECONDS = 0.1

    def __init__(
        self,
        path: Path,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        mode: Literal["shared", "exclusive"] | None = None,
    ) -> None:
        if not _is_finite(timeout_seconds) or timeout_seconds < 0:
            raise classified(
                ValueError("lock timeout must be finite and nonnegative"),
                "core_constraint_4b43f5b06775",
                phase="storage",
            )
        self.path = path
        self.timeout_seconds = timeout_seconds
        self._legacy = mode is None
        self._timeout_error = InterProcessLockError if self._legacy else LockTimeoutError
        self._backend: _LockBackend
        if sys.platform == "win32":
            self._backend = _WindowsLockBackend() if self._legacy else _WindowsRangeLockBackend(mode == "shared")
        else:
            self._backend = _PosixLockBackend(mode == "shared")
        self._stream: BinaryIO | None = None

    def acquire(self) -> None:
        if self._stream is not None:
            raise classified(
                InterProcessLockError("inter-process file lock is already acquired"),
                "core_inter_process_file_lock_is_already_acquired_5bbbb80d",
                {},
                phase="storage",
            )
        stream: BinaryIO | None = None
        acquired = False
        try:
            stream = self._open_for_acquisition()
            deadline = time.monotonic() + self.timeout_seconds
            while not self._backend.try_acquire(stream):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise classified(
                        self._timeout_error(f"timed out acquiring inter-process file lock: {self.path}"),
                        "core_timed_out_acquiring_inter_process_file_lock_18cbab79",
                        {},
                        phase="storage",
                    )
                time.sleep(min(self.POLL_INTERVAL_SECONDS, remaining))
            acquired = True
            if self._legacy:
                self._ensure_lock_byte(stream)
            self._stream = stream
        except BaseException as exc:
            if stream is not None:
                self._abort_acquisition(stream, acquired=acquired)
            if isinstance(exc, OSError):
                raise classified(
                    InterProcessLockError(f"cannot acquire inter-process file lock: {self.path}"),
                    "core_cannot_acquire_inter_process_file_lock_99cf1e55",
                    {},
                    phase="storage",
                ) from exc
            raise

    async def acquire_async(self) -> None:
        """Poll a nonblocking OS lock without blocking the event loop."""
        if self._stream is not None:
            raise classified(
                InterProcessLockError("inter-process file lock is already acquired"),
                "core_inter_process_file_lock_is_already_acquired_5bbbb80d",
                {},
                phase="storage",
            )
        stream: BinaryIO | None = None
        acquired = False
        try:
            stream = await self._open_for_acquisition_async()
            deadline = time.monotonic() + self.timeout_seconds
            while not self._backend.try_acquire(stream):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise classified(
                        self._timeout_error(f"timed out acquiring inter-process file lock: {self.path}"),
                        "core_timed_out_acquiring_inter_process_file_lock_18cbab79",
                        {},
                        phase="storage",
                    )
                await asyncio.sleep(min(self.POLL_INTERVAL_SECONDS, remaining))
            acquired = True
            if self._legacy:
                self._ensure_lock_byte(stream)
            self._stream = stream
        except BaseException as exc:
            if stream is not None:
                self._abort_acquisition(stream, acquired=acquired)
            if isinstance(exc, OSError):
                raise classified(
                    InterProcessLockError(f"cannot acquire inter-process file lock: {self.path}"),
                    "core_cannot_acquire_inter_process_file_lock_99cf1e55",
                    {},
                    phase="storage",
                ) from exc
            raise

    def release(self) -> None:
        stream = self._stream
        if stream is None:
            return
        self._stream = None
        try:
            self._backend.release(stream)
        except BaseException as exc:
            try:
                stream.close()
            except BaseException:
                _warn_cleanup_failure("stream")
            if isinstance(exc, OSError):
                raise classified(
                    InterProcessLockError(f"cannot release inter-process file lock: {self.path}"),
                    "core_cannot_release_inter_process_file_lock_0a5d5140",
                    {},
                    phase="storage",
                ) from exc
            raise
        else:
            stream.close()

    def _open_stream(self) -> BinaryIO:
        if os.name == "nt":
            return self._open_windows_stream()
        if not self._legacy:
            path = self.path.absolute()
            parent = _directory_state(path.parent)
            expected = _file_state(path)
            flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            stream = os.fdopen(os.open(path, flags, 0o600), "r+b", buffering=0)
            try:
                opened = os.fstat(stream.fileno())
                _check_regular(opened)
                current = _file_state(path)
                _check_directory(path.parent, parent)
                if (
                    current is None
                    or not _same_file(current, opened)
                    or (expected and not _same_file(expected, opened))
                ):
                    raise OSError(errno.EIO, "inter-process lock file changed during open")
            except BaseException:
                stream.close()
                raise
            return stream
        return self.path.open("a+b", buffering=0)

    def _open_for_acquisition(self) -> BinaryIO:
        # Temporary recovery: retry a returned, verified sharing violation once.
        # A native open that never returns cannot reach this recovery.
        try:
            return self._open_stream()
        except _LockOpenError as failure:
            retry = failure.retry
            primary = failure.cause
        if retry is None:
            raise primary
        time.sleep(self.POLL_INTERVAL_SECONDS)
        try:
            return retry()
        except (OSError, _LockOpenError):
            pass
        raise primary

    async def _open_for_acquisition_async(self) -> BinaryIO:
        # Apply the same bounded sharing recovery as the synchronous path.
        try:
            return self._open_stream()
        except _LockOpenError as failure:
            retry = failure.retry
            primary = failure.cause
        if retry is None:
            raise primary
        await asyncio.sleep(self.POLL_INTERVAL_SECONDS)
        try:
            return retry()
        except (OSError, _LockOpenError):
            pass
        raise primary

    def _open_windows_stream(self) -> BinaryIO:
        path = self.path.absolute()
        parent_state = _directory_state(path.parent)
        expected = _file_state(path)
        if expected is None:
            _publish_windows_lock_file(path, parent_state)
            expected = _file_state(path)
        if expected is None:
            raise FileNotFoundError(errno.ENOENT, "published lock file disappeared")
        return self._open_verified_windows_stream(path, parent_state, expected)

    def _open_verified_windows_stream(
        self, path: Path, parent_state: os.stat_result, expected: os.stat_result
    ) -> BinaryIO:
        _check_directory(path.parent, parent_state)
        current = _file_state(path)
        if current is None:
            raise FileNotFoundError(errno.ENOENT, "published lock file disappeared")
        if not _same_file(current, expected):
            raise OSError(errno.EIO, "inter-process lock file changed before open")
        try:
            stream = builtins.open(path, "a+b", buffering=0, opener=_open_existing_append)
        except _LockOpenError as failure:
            retry = partial(self._open_verified_windows_stream, path, parent_state, expected)
            raise _LockOpenError(failure.cause, retry) from failure.cause
        try:
            opened = os.fstat(stream.fileno())
            _check_regular(opened)
            current = _file_state(path)
            _check_directory(path.parent, parent_state)
            if current is None or not _same_file(current, opened) or not _same_file(expected, opened):
                raise OSError(errno.EIO, "inter-process lock file changed during open")
        except BaseException:
            try:
                stream.close()
            except BaseException:
                _warn_cleanup_failure("stream")
            raise
        return stream

    def _abort_acquisition(self, stream: BinaryIO, *, acquired: bool) -> None:
        if acquired:
            try:
                self._backend.release(stream)
            except BaseException:
                _warn_cleanup_failure("unlock")
        try:
            stream.close()
        except BaseException:
            _warn_cleanup_failure("stream")

    def __enter__(self) -> InterProcessFileLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.release()

    @staticmethod
    def _ensure_lock_byte(stream: BinaryIO) -> None:
        # Initialize under the acquired lock, independently of the Windows mitigation.
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            _write_lock_byte(stream)
        stream.seek(0)
