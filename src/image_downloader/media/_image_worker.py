"""Private transport, admission and interruption for the single image worker."""

from __future__ import annotations

import asyncio
import multiprocessing
import pickle
import socket
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from typing import Any, TypeVar, cast

from .._diagnostic import classified, relate
from ..exceptions import ImageProcessorClosedError, ImageWorkerError
from ..storage.transactions import TaskSettlement, settle_operation

_T = TypeVar("_T")
_INLINE_BYTES = 16 * 1024
_JOIN_SECONDS = 2.0


class _CancelledWorkerCallError(Exception):
    """Internal result for a synchronous call whose async owner was cancelled."""


class _Cancellation:
    def __init__(self) -> None:
        self.cancelled = threading.Event()
        self._lock = threading.Lock()
        self._wake: Callable[[], None] | None = None

    def bind(self, wake: Callable[[], None] | None) -> None:
        with self._lock:
            self._wake = wake

    def cancel(self) -> None:
        self.cancelled.set()
        with self._lock:
            wake = self._wake
        if wake is not None:
            wake()


_CANCELLATION: ContextVar[_Cancellation | None] = ContextVar("image_worker_cancellation", default=None)


def _capture_call(function: Callable[..., _T], args: tuple[Any, ...], kwargs: dict[str, Any]) -> TaskSettlement[_T]:
    try:
        return TaskSettlement(function(*args, **kwargs), None, None)
    except BaseException as error:
        return TaskSettlement(None, error, None)


async def run_worker_call(function: Callable[..., _T], *args: Any, **kwargs: Any) -> _T:
    """Cancel only the worker call belonging to this async invocation."""
    cancellation = _Cancellation()
    context = copy_context()
    context.run(_CANCELLATION.set, cancellation)
    future: asyncio.Future[TaskSettlement[_T]] = asyncio.get_running_loop().run_in_executor(
        None, context.run, _capture_call, function, args, kwargs
    )
    try:
        outcome = await asyncio.shield(future)
    except asyncio.CancelledError as error:
        cancellation.cancel()
        settled = await settle_operation(future)
        settled.raise_interruption(error)
        failure = settled.error or (settled.value.error if settled.value is not None else None)
        if failure is not None and not isinstance(failure, (Exception, asyncio.CancelledError)):
            raise failure from error
        if failure is not None and not isinstance(failure, _CancelledWorkerCallError):
            relate(error, failure, phase="image_processing")
        raise
    if outcome.error is not None:
        raise outcome.error
    return cast(_T, outcome.value)


def _send(connection: socket.socket, value: object) -> None:
    payload = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
    header = len(payload).to_bytes(8, "big")
    if len(payload) <= _INLINE_BYTES:
        connection.sendall(header + payload)
    else:
        connection.sendall(header)
        connection.sendall(payload)


def _read_exact(connection: socket.socket, size: int) -> bytearray:
    payload = bytearray(size)
    offset = 0
    with memoryview(payload) as view:
        while offset < size:
            count = connection.recv_into(view[offset:])
            if count == 0:
                raise EOFError
            offset += count
    return payload


def _receive(connection: socket.socket) -> Any:
    size = int.from_bytes(_read_exact(connection, 8), "big")
    return pickle.loads(_read_exact(connection, size))


def _worker_main(connection: socket.socket, handler: Callable[..., object]) -> None:
    with connection:
        while True:
            try:
                operation, args = _receive(connection)
            except EOFError:
                return
            _send(connection, handler(operation, args))


class _Worker:
    def __init__(self, handler: Callable[..., object]) -> None:
        # Do not fork an already multithreaded application.
        context = multiprocessing.get_context("spawn")
        # Use blocking sockets so interruption does not depend on the Windows
        # named-pipe overlapped I/O path.
        parent, child = socket.socketpair()
        self.connection = parent
        self.process = context.Process(target=_worker_main, args=(child, handler), name="image-worker", daemon=True)
        self.retired = False
        self._stopped = False
        try:
            for endpoint in (parent, child):
                if endpoint.family in (socket.AF_INET, socket.AF_INET6):
                    endpoint.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.process.start()
        except BaseException:
            parent.close()
            if self.process.pid is not None:
                self.stop(force=True)
            else:
                self.process.close()
            raise
        finally:
            child.close()

    def exchange(self, operation: Callable[..., object], args: tuple[object, ...]) -> object:
        _send(self.connection, (operation, args))
        return _receive(self.connection)

    def interrupt(self) -> None:
        # Called by the monitor while the owner may be blocked in socket I/O.
        try:
            self.process.kill()
        except ProcessLookupError:
            pass
        except OSError:
            self.process.terminate()
        finally:
            # Explicitly wake a blocked send or receive even if the platform
            # delays reporting closure of the killed peer.
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def stop(self, *, force: bool) -> None:
        if self._stopped:
            return
        self.retired = True
        try:
            self.connection.close()
        finally:
            if force and self.process.is_alive():
                self.interrupt()
            self.process.join(_JOIN_SECONDS)
            if self.process.is_alive():
                self.interrupt()
                self.process.join(_JOIN_SECONDS)
            if self.process.is_alive():
                raise RuntimeError("image worker process could not be stopped")
            self.process.close()
            self._stopped = True


@dataclass(slots=True)
class _Job:
    cancellation: _Cancellation
    deadline: float | None
    worker: _Worker | None = None
    reason: str | None = None
    interrupting: bool = False
    settled: bool = False
    monitor_error: BaseException | None = None


class WorkerManager:
    """Own one worker generation and a single admitted request at a time."""

    def __init__(self, handler: Callable[..., object], timeout: float | None) -> None:
        self._handler = handler
        self._timeout = timeout
        self._condition = threading.Condition()
        self._closed = False
        self._active: _Job | None = None
        self._worker: _Worker | None = None
        self._monitor: threading.Thread | None = None

    def _wake(self) -> None:
        with self._condition:
            self._condition.notify_all()

    def _admit(self, cancellation: _Cancellation) -> _Job:
        with self._condition:
            self._condition.wait_for(lambda: self._closed or cancellation.cancelled.is_set() or self._active is None)
            if cancellation.cancelled.is_set():
                raise _CancelledWorkerCallError()
            if self._closed:
                raise classified(
                    ImageProcessorClosedError("image processor is closed"),
                    "core_image_processor_is_closed_3203c68a",
                    {},
                    phase="image_processing",
                )
            if self._monitor is None:
                self._monitor = threading.Thread(target=self._watch, name="image-worker-monitor", daemon=True)
                self._monitor.start()
            deadline = None if self._timeout is None else time.monotonic() + self._timeout
            job = self._active = _Job(cancellation, deadline)
            self._condition.notify_all()
            return job

    def call(self, operation: Callable[..., _T], args: tuple[object, ...]) -> _T:
        cancellation = _CANCELLATION.get() or _Cancellation()
        cancellation.bind(self._wake)
        try:
            job = self._admit(cancellation)
            try:
                return cast(_T, self._exchange(job, operation, args))
            finally:
                with self._condition:
                    self._active = None
                    self._condition.notify_all()
        finally:
            cancellation.bind(None)

    @staticmethod
    def _reason(job: _Job) -> str | None:
        if job.cancellation.cancelled.is_set():
            return "cancelled"
        if job.deadline is not None and time.monotonic() >= job.deadline:
            return "timeout"
        return None

    def _watch(self) -> None:
        while True:
            with self._condition:
                job = self._active
                if job is None and self._closed:
                    return
                if job is None or job.settled or job.reason is not None:
                    self._condition.wait()
                    continue
                reason = self._reason(job)
                if reason is None:
                    remaining = None if job.deadline is None else max(0, job.deadline - time.monotonic())
                    self._condition.wait(min(remaining, threading.TIMEOUT_MAX) if remaining is not None else None)
                    continue
                job.reason = reason
                worker = job.worker
                if worker is None:
                    continue  # The owner will observe the reason before sending.
                job.interrupting = True
            try:
                worker.interrupt()
            except BaseException as error:
                job.monitor_error = error
            finally:
                with self._condition:
                    job.interrupting = False
                    self._condition.notify_all()

    def _prepare(self, job: _Job) -> _Worker:
        worker = self._worker
        if worker is not None and (worker.retired or not worker.process.is_alive()):
            worker.stop(force=worker.retired)
            worker = self._worker = None
        if worker is None:
            worker = self._worker = _Worker(self._handler)
        with self._condition:
            job.worker = worker
            job.reason = job.reason or self._reason(job)
        return worker

    def _settle(self, job: _Job) -> str | None:
        with self._condition:
            job.reason = job.reason or self._reason(job)
            job.settled = True
            self._condition.wait_for(lambda: not job.interrupting)
            return job.reason

    def _exchange(self, job: _Job, operation: Callable[..., object], args: tuple[object, ...]) -> object:
        result: object = None
        failure: BaseException | None = None
        try:
            worker = self._prepare(job)
            if job.reason is None:
                result = worker.exchange(operation, args)
        except BaseException as error:
            failure = error
        reason = self._settle(job)
        if reason is None and failure is None:
            return result
        if failure is not None and not isinstance(failure, Exception):
            primary = failure
        elif reason == "cancelled":
            primary = _CancelledWorkerCallError()
        elif reason == "timeout":
            primary = classified(
                ImageWorkerError("image worker processing timed out"),
                "image_worker_timeout",
                {},
                phase="image_processing",
            )
        else:
            primary = classified(
                ImageWorkerError("image worker process failed"),
                "core_image_worker_process_failed_1fcdbe35",
                {},
                phase="image_processing",
            )
        discarded = self._worker
        if discarded is not None:
            try:
                discarded.stop(force=True)
            except Exception as error:
                relate(primary, error, phase="image_processing")
            else:
                self._worker = None
        if job.monitor_error is not None:
            relate(primary, job.monitor_error, phase="image_processing")
        if primary is failure:
            raise primary
        raise primary from failure

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._condition.notify_all()
            self._condition.wait_for(lambda: self._active is None)
            worker, self._worker = self._worker, None
        try:
            if worker is not None:
                worker.stop(force=False)
        finally:
            if self._monitor is not None:
                self._monitor.join()
