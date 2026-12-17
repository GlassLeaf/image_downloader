"""Dependency-free CLI entry and final output failure policy."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from importlib import import_module
from typing import cast

from ._cli_context import output_context

_DEPENDENCIES = {
    "httpx": "httpx",
    "h2": "httpx[http2]",
    "PIL": "Pillow",
    "yaml": "PyYAML",
    "ruamel": "ruamel.yaml",
    "pydantic": "pydantic",
    "platformdirs": "platformdirs",
    "keyring": "keyring",
    "cryptography": "cryptography",
    "packaging": "packaging",
    "publicsuffix2": "publicsuffix2",
    "webencodings": "webencodings",
    "tenacity": "tenacity",
}


def output_failure(status: int = 0) -> int:
    try:
        sys.stderr.write("error [unexpected_runtime_error]: command result could not be written to the output stream\n")
    except Exception:
        pass
    return status or 1


def _startup_failure(error: Exception, source: Sequence[str]) -> int:
    operation, json_output = output_context(source)
    try:
        missing = error.name if isinstance(error, ModuleNotFoundError) else None
    except Exception:
        missing = None
    package = _DEPENDENCIES.get(missing.split(".")[0]) if type(missing) is str else None
    message = (
        f"required package '{package}' is unavailable"
        if package
        else "CLI initialization failed before command execution"
    )
    details = {"kind": "dependency_missing" if package else "initialization_failed"}
    if package:
        details["package"] = package
    failure = {
        "code": "unexpected_runtime_error",
        "reason": "unexpected runtime failure",
        "exception": "UnknownError",
        "message": message,
        "operation": operation,
        "details": details,
    }
    try:
        if json_output:
            print(
                json.dumps(
                    {
                        "operation": operation,
                        "exit_code": 1,
                        "execution": {"status": "failed", "exit_code": 1, "result": None, "error": failure},
                        "shutdown": {"status": "not_required", "exit_code": None, "result": None, "error": None},
                        "notices": [],
                        "notices_omitted_count": 0,
                    }
                ),
                flush=True,
            )
        else:
            print(f"error [unexpected_runtime_error]: {message}", file=sys.stderr)
    except Exception:
        return output_failure(1)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    source = tuple(sys.argv[1:] if argv is None else argv)
    try:
        implementation = import_module(".commands.dispatch", __package__)
    except Exception as error:
        return _startup_failure(error, source)
    cli_logging = ContextVar("cli_httpx_logging", default=False)
    cli_logging.set(True)

    def allow_httpx_record(record: logging.LogRecord) -> bool:
        return not cli_logging.get() or record.levelno >= logging.WARNING

    httpx_logger = logging.getLogger("httpx")
    httpx_logger.addFilter(allow_httpx_record)
    try:
        return cast(Callable[[Sequence[str]], int], implementation._main)(source)
    finally:
        httpx_logger.removeFilter(allow_httpx_record)
