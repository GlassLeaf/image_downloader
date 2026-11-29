"""Output mode recovery shared by bootstrap and the full parser (stdlib only)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

from .commands import options as option_definitions

_COMMANDS = frozenset(
    {
        "download",
        "workflow",
        "inspect",
        "config",
        "plugin",
        "doctor",
        "cookie",
        "state",
        "verify",
        "credential",
        "vault",
    }
)


def output_context(source: Sequence[str]) -> tuple[str, bool]:
    options = {"--" + option.name: option for option in option_definitions.OPTIONS}
    operation, json_output, command_seen, inspect_only = "cli", False, False, False
    index = 0
    while index < len(source):
        token = source[index]
        if token == "--":
            break
        name, separator, _ = token.partition("=")
        option = options.get(name)
        if option is not None and option.flag and not separator:
            json_output |= option.attribute == "json_output"
            inspect_only |= option.attribute == "inspect_only"
        if token.startswith("-") and option is None:
            command_seen = True
        if option is not None and not option.flag and not separator:
            next_is_option = (
                index + 1 < len(source)
                and source[index + 1].startswith("-")
                and not re.fullmatch(
                    r"-(?:\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|inf|nan)",
                    source[index + 1],
                    re.IGNORECASE,
                )
            )
            if next_is_option or index + 1 == len(source):
                command_seen = True
            index += 1 if next_is_option else 2
            continue
        if not token.startswith("-") and not command_seen:
            command_seen = True
            if token in _COMMANDS:
                operation = token
            else:
                try:
                    value = urlsplit(token)
                    if value.scheme in {"http", "https"} and value.hostname:
                        operation = "download"
                except ValueError:
                    pass
        index += 1
    return operation, json_output or operation == "inspect" or (operation == "download" and inspect_only)
