"""Process ownership and independent deadline monitoring for CLI execution."""

from __future__ import annotations

import asyncio
import ctypes
import multiprocessing
import os
import select
import signal
import socket
import sys
import threading
import time
from multiprocessing.process import BaseProcess
from typing import Any

from .._diagnostic import classified
from ..exceptions import PluginError
from .supervised_wire import AsyncChannel, Channel
from .supervised_worker import worker_main

GRACE_SECONDS = 5.0
STARTUP_SECONDS = 120.0


if sys.platform == "win32":

    class _WindowsJob:
        """Own the worker and its image subprocess, including on abrupt termination."""

        def __init__(self, pid: int) -> None:
            from ctypes import wintypes

            class BasicLimits(ctypes.Structure):
                _fields_ = [
                    ("per_process_time", ctypes.c_int64),
                    ("per_job_time", ctypes.c_int64),
                    ("flags", wintypes.DWORD),
                    ("min_working_set", ctypes.c_size_t),
                    ("max_working_set", ctypes.c_size_t),
                    ("active_process_limit", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t),
                    ("priority_class", wintypes.DWORD),
                    ("scheduling_class", wintypes.DWORD),
                ]

            class ExtendedLimits(ctypes.Structure):
                _fields_ = [("basic", BasicLimits), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

            kernel = self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel.CreateJobObjectW.restype = wintypes.HANDLE
            kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.handle = kernel.CreateJobObjectW(None, None)
            if not self.handle:
                raise OSError(ctypes.get_last_error(), "cannot create execution worker job")
            try:
                limits = ExtendedLimits()
                limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                if not kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                    raise OSError(ctypes.get_last_error(), "cannot configure execution worker job")
                process = kernel.OpenProcess(0x101, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
                if not process:
                    raise OSError(ctypes.get_last_error(), "cannot open execution worker")
                try:
                    if not kernel.AssignProcessToJobObject(self.handle, process):
                        raise OSError(ctypes.get_last_error(), "cannot assign execution worker to job")
                finally:
                    kernel.CloseHandle(process)
            except BaseException:
                self.close()
                raise

        def kill(self) -> None:
            if self.handle and not self.kernel.TerminateJobObject(self.handle, 1):
                raise OSError(ctypes.get_last_error(), "cannot terminate execution worker job")

        def close(self) -> None:
            if self.handle:
                self.kernel.CloseHandle(self.handle)
                self.handle = None


class _ProcessTree:
    def __init__(self, process: BaseProcess) -> None:
        self.process = process
        assert process.pid is not None
        self.pid = process.pid
        if sys.platform == "win32":
            self.job = _WindowsJob(self.pid)
        else:
            self.job = None
        self._lock = threading.Lock()
        self._killed = False

    def kill(self) -> None:
        with self._lock:
            if self._killed:
                return
            if self.job is not None:
                self.job.kill()
            elif sys.platform != "win32":
                try:
                    os.killpg(self.pid, signal.SIGKILL)
                except ProcessLookupError:
                    if self.process.is_alive():
                        self.process.kill()
            self._killed = True

    def close(self) -> None:
        with self._lock:
            if self.job is not None:
                self.job.close()


class ExecutionGeneration:
    def __init__(self, hook_timeout: float | None, transform_timeout: float | None) -> None:
        data, child_data = socket.socketpair()
        control, child_control = socket.socketpair()
        for endpoint in (data, child_data, control, child_control):
            if endpoint.family in (socket.AF_INET, socket.AF_INET6):
                endpoint.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.data, self.control = AsyncChannel(data), Channel(control)
        self.process = multiprocessing.get_context("spawn").Process(
            target=worker_main,
            args=(child_data, child_control),
            name="plugin-execution-worker",
            daemon=False,
        )
        self._stopped = threading.Event()
        self.settled = threading.Event()
        self.fault: tuple[str, str] | None = None
        self._hook_timeout, self._transform_timeout = hook_timeout, transform_timeout
        self._active: dict[int, tuple[str, str, float | None]] = {}
        self._paused: dict[int, float] = {}
        try:
            self.process.start()
            self.tree = _ProcessTree(self.process)
        except BaseException:
            self.data.close()
            self.control.close()
            if self.process.pid is not None:
                self.process.kill()
                self.process.join()
            self.process.close()
            raise
        finally:
            child_data.close()
            child_control.close()
        self._monitor = threading.Thread(target=self._watch, name="plugin-execution-monitor", daemon=True)
        self._monitor.start()

    def _deadline(self, hook: str, started: float) -> float | None:
        timeout = (
            self._transform_timeout
            if hook in {"transform_image", "transform", "image_save_options"}
            else self._hook_timeout
        )
        return None if timeout is None else started + timeout

    def _observe(self, message: tuple[Any, ...]) -> None:
        if message[0] == "start":
            _, call, plugin, hook, started = message
            self._active[call] = (plugin, hook, self._deadline(hook, started))
        elif message[0] == "finish":
            active = self._active.pop(message[1], None)
            if (
                active is not None
                and active[2] is not None
                and message[2] > active[2]
                and message[1] not in self._paused
            ):
                self.fault = active[:2]
            self._paused.pop(message[1], None)
        elif message[0] == "pause":
            now = message[3]
            for call in message[1]:
                if call not in self._active:
                    continue
                if message[2]:
                    self._paused.setdefault(call, now)
                elif call in self._paused:
                    plugin, hook, deadline = self._active[call]
                    elapsed = now - self._paused.pop(call)
                    self._active[call] = (plugin, hook, None if deadline is None else deadline + elapsed)
        elif message[0] == "settled":
            self.settled.set()

    def _watch(self) -> None:
        try:
            while not self._stopped.is_set():
                # Prefer completed notifications already waiting on the socket.
                for _ in range(64):
                    if not select.select([self.control.connection], [], [], 0)[0]:
                        break
                    self._observe(self.control.receive())
                    if self.fault is not None:
                        break
                now = time.monotonic()
                deadlines = [
                    (d, p, h) for call, (p, h, d) in self._active.items() if d is not None and call not in self._paused
                ]
                nearest = min(deadlines, default=None)
                if nearest is not None and nearest[0] <= now:
                    self.fault = nearest[1:]
                if self.fault is not None:
                    self.cancel()
                    self.settled.set()
                    if not self._stopped.wait(GRACE_SECONDS):
                        try:
                            self.tree.kill()
                        finally:
                            self.data.abort()
                    return
                delay = 0.1 if nearest is None else min(0.1, max(0, nearest[0] - now))
                if select.select([self.control.connection], [], [], delay)[0]:
                    self._observe(self.control.receive())
        except (EOFError, OSError, ValueError):
            if not self._stopped.is_set() and not self.settled.is_set():
                try:
                    self.tree.kill()
                finally:
                    self.data.abort()

    def cancel(self) -> None:
        try:
            self.control.send(("cancel",))
        except OSError:
            pass

    def available(self) -> bool:
        return self.process.is_alive() and self._monitor.is_alive() and self.fault is None

    def failure(self) -> PluginError:
        if self.fault is not None:
            plugin_id, hook = self.fault
            return classified(
                PluginError("plugin hook timed out"),
                "plugin_hook_timeout",
                {},
                plugin_id=plugin_id,
                hook=hook,
                phase="plugin_hook",
            )
        return classified(
            PluginError("plugin execution worker exited"), "plugin_execution_worker_exited", {}, phase="plugin_hook"
        )

    async def retire(self, *, graceful: bool = False) -> None:
        try:
            if graceful:
                await asyncio.to_thread(self.process.join, GRACE_SECONDS)
            # A process that exited abruptly can still have a live descendant.
            self.tree.kill()
        finally:
            self._stopped.set()
            self.data.close()
            self.control.close()
            await asyncio.to_thread(self._monitor.join, GRACE_SECONDS)
            self.tree.close()
            if self.process.is_alive():
                self.process.kill()
            await asyncio.to_thread(self.process.join, GRACE_SECONDS)
            if self.process.is_alive():
                raise RuntimeError("execution worker could not be reaped")
            self.process.close()
