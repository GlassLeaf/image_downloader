"""Lazy compatibility facade; third-party dependencies load only when used."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .commands.config import config_command
    from .commands.constants import (
        EXIT_AUTHENTICATION,
        EXIT_CONFIGURATION,
        EXIT_FAILURE,
        EXIT_PARTIAL,
        EXIT_PLUGIN,
        EXIT_SUCCESS,
    )
    from .commands.dispatch import main, run
    from .commands.doctor import doctor
    from .commands.parser import build_parser
    from .commands.plugin import plugin_command

__all__ = [
    "EXIT_SUCCESS",
    "EXIT_FAILURE",
    "EXIT_CONFIGURATION",
    "EXIT_AUTHENTICATION",
    "EXIT_PLUGIN",
    "EXIT_PARTIAL",
    "build_parser",
    "run",
    "doctor",
    "config_command",
    "plugin_command",
    "main",
]

_EXPORTS = {
    "EXIT_AUTHENTICATION": (".commands.constants", "EXIT_AUTHENTICATION"),
    "EXIT_CONFIGURATION": (".commands.constants", "EXIT_CONFIGURATION"),
    "EXIT_FAILURE": (".commands.constants", "EXIT_FAILURE"),
    "EXIT_PARTIAL": (".commands.constants", "EXIT_PARTIAL"),
    "EXIT_PLUGIN": (".commands.constants", "EXIT_PLUGIN"),
    "EXIT_SUCCESS": (".commands.constants", "EXIT_SUCCESS"),
    "build_parser": (".commands.parser", "build_parser"),
    "config_command": (".commands.config", "config_command"),
    "doctor": (".commands.doctor", "doctor"),
    "main": (".bootstrap", "main"),
    "plugin_command": (".commands.plugin", "plugin_command"),
    "run": (".commands.dispatch", "run"),
}


def __getattr__(name: str) -> Any:
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(name)
    value = getattr(import_module(target[0], __package__), target[1])
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
