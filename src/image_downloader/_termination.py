"""Signal-origin cancellation scoped to an ordinary process-level CLI command."""

from __future__ import annotations

import asyncio
import signal
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from types import FrameType
from typing import Any


class _PromptInterrupted(BaseException):
    """Unblock a synchronous confirmation without accepting its input."""


class _Termination:
    def __init__(self, owner: asyncio.Task[Any]) -> None:
        self.owner = owner
        self.signal_number: int | None = None
        self.delivered = False
        self.active = True
        self.signals: tuple[signal.Signals, ...] = ()
        self.prompt_active = False

    def request(self, signum: int) -> None:
        if not self.active or self.delivered:
            return
        if self.signal_number is None:
            self.signal_number = signum
        self.delivered = True
        self.owner.cancel()

    def interrupt_prompt(self, signum: int, _frame: FrameType | None) -> None:
        if self.signal_number is None:
            self.signal_number = signum
            if self.prompt_active:
                raise _PromptInterrupted

    def settle_prompt(self) -> None:
        assert self.signal_number is not None
        if asyncio.current_task() is self.owner:
            # Raising CancelledError in the owner is sufficient. Queuing an
            # additional task cancellation would interrupt its cleanup.
            self.delivered = True
        else:
            self.request(self.signal_number)


_ACTIVE: ContextVar[_Termination | None] = ContextVar("cli_termination", default=None)
CANCELLED_EXIT_CODES = frozenset({129, 130, 143})


def cancellation_exit_code() -> int:
    state = _ACTIVE.get()
    return 128 + state.signal_number if state is not None and state.signal_number is not None else 130


def cli_termination_active() -> bool:
    return _ACTIVE.get() is not None


@contextmanager
def cli_termination() -> Iterator[None]:
    """Own POSIX handlers only during the supported CLI command."""
    if sys.platform == "win32" or threading.current_thread() is not threading.main_thread():
        yield
        return
    loop = asyncio.get_running_loop()
    owner = asyncio.current_task()
    assert owner is not None
    state = _Termination(owner)
    previous = {}
    token = _ACTIVE.set(state)
    try:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            handler = signal.getsignal(signum)
            # Respect an intentionally ignored signal, e.g. SIGHUP under nohup.
            if handler is None or handler == signal.SIG_IGN:
                continue
            loop.add_signal_handler(signum, state.request, signum)
            previous[signum] = handler
        state.signals = tuple(previous)
        yield
    finally:
        state.active = False
        try:
            for signum, handler in previous.items():
                loop.remove_signal_handler(signum)
                signal.signal(signum, handler)
        finally:
            _ACTIVE.reset(token)


def confirmation_input() -> str:
    """Keep terminal input interruptible even while the event loop is blocked."""
    state = _ACTIVE.get()
    if state is None or threading.current_thread() is not threading.main_thread():
        return input()
    previous = {}
    try:
        try:
            state.prompt_active = True
            for signum in state.signals:
                handler = signal.getsignal(signum)
                assert handler is not None
                previous[signum] = handler
                signal.signal(signum, state.interrupt_prompt)
            if state.signal_number is not None:
                raise _PromptInterrupted
            answer = input()
        finally:
            state.prompt_active = False
            for signum, handler in previous.items():
                signal.signal(signum, handler)
        if state.signal_number is not None:
            raise _PromptInterrupted
        return answer
    except _PromptInterrupted:
        state.settle_prompt()
        raise asyncio.CancelledError from None
