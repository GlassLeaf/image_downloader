"""Invocation-scoped CLI defaults, independent of any development tooling."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..application.infrastructure import RuntimeInfrastructure
    from ..configuration.runtime_configuration import RuntimeConfiguration
    from .outcome import CommandOutcome


@dataclass(frozen=True)
class CommandExecutionContext:
    user_config: Path | None = None
    data_root: Path | None = None
    plugin_root: Path | None = None
    infrastructure: RuntimeInfrastructure | None = None
    configure: Callable[[RuntimeConfiguration], RuntimeConfiguration] | None = None
    execution_scope: Callable[[], AbstractContextManager[Any]] = nullcontext
    outcome: Callable[[CommandOutcome], None] | None = None
    error: Callable[[BaseException], None] | None = None

    @property
    def runtime_options(self) -> dict[str, Any]:
        return {} if self.infrastructure is None else {"infrastructure": self.infrastructure}

    @contextmanager
    def activate(self) -> Iterator[None]:
        token = _CURRENT.set(self)
        try:
            yield
        finally:
            _CURRENT.reset(token)


_CURRENT: ContextVar[CommandExecutionContext | None] = ContextVar("image_downloader_command_context", default=None)


def execution_context() -> CommandExecutionContext:
    return _CURRENT.get() or CommandExecutionContext()
