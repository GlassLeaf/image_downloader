"""Operation-local instrumentation; disabled for ordinary in-process execution."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Protocol


class HookObserver(Protocol):
    def start(self, plugin_id: str, hook: str) -> int: ...
    def finish(self, call_id: int) -> None: ...
    def pause(self, calls: tuple[int, ...], paused: bool) -> None: ...


observer: ContextVar[HookObserver | None] = ContextVar("plugin_hook_observer", default=None)
_active: ContextVar[tuple[int, ...]] = ContextVar("active_plugin_hooks", default=())


@contextmanager
def monitor_hook(plugin_id: str, hook: str) -> Iterator[None]:
    monitor = observer.get()
    if monitor is None:
        yield
        return
    call_id = monitor.start(plugin_id, hook)
    token = _active.set((*_active.get(), call_id))
    try:
        yield
    finally:
        _active.reset(token)
        monitor.finish(call_id)


@contextmanager
def pause_for_approval() -> Iterator[None]:
    monitor, calls = observer.get(), _active.get()
    if monitor is not None:
        monitor.pause(calls, True)
    try:
        yield
    finally:
        if monitor is not None:
            monitor.pause(calls, False)
