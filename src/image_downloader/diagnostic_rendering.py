"""Explicit safe projections for CLI and history; shared classifications stay stable."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath, PureWindowsPath
from typing import TextIO
from urllib.parse import urlsplit

from ._diagnostic import DiagnosticSnapshot, from_wire, supplementary, to_wire
from .exceptions import _PATH_LENGTH_MESSAGES, ErrorInfo, error_reason_for_code
from .privacy.log_safety import safe_exception_name, safe_log_text, safe_url


def concrete(code: str, diagnostic: DiagnosticSnapshot | None, message: str | None = None) -> dict[str, object]:
    safe = from_wire(to_wire(diagnostic))
    reason = error_reason_for_code(code) or "an unexpected runtime failure occurred"
    if code == "unexpected_runtime_error":
        reason = "an unexpected runtime failure occurred"
    payload: dict[str, object] = {"message": safe.message if safe else reason}
    if safe is not None:
        payload["details"] = safe.details
    elif code == "storage_error" and message in _PATH_LENGTH_MESSAGES.values():
        payload["message"] = message
    return payload


def error_payload(info: ErrorInfo, *, history: bool = False) -> dict[str, object]:
    payload: dict[str, object] = {
        "code": info.code,
        "reason": error_reason_for_code(info.code),
        "exception": safe_exception_name(info.exception),
        "message": error_reason_for_code(info.code) or "an unexpected runtime failure occurred",
        "response_url": safe_url(info.response_url) if info.response_url else None,
        "http_status": info.http_status,
        "output_path": _stored_path(info.output_path) if isinstance(info.output_path, str) else None,
    }
    if history:
        payload["diagnostic"] = to_wire(info.diagnostic)
    else:
        payload.update(concrete(info.code, info.diagnostic, info.message))
    return payload


def print_error(info: ErrorInfo, *, prefix: str = "", stream: TextIO | None = None) -> None:
    payload = concrete(info.code, info.diagnostic, info.message)
    output = stream or sys.stderr
    print(f"{prefix}error [{info.code}]: {payload['message']}", file=output)
    for line in supplementary(info.diagnostic):
        print(f"{prefix}  {line}", file=output)


def print_errors(infos: Iterable[ErrorInfo | None]) -> None:
    seen: set[str] = set()
    for info in infos:
        if info is None:
            continue
        key = json.dumps(concrete(info.code, info.diagnostic, info.message), sort_keys=True)
        if key not in seen:
            seen.add(key)
            print_error(info)


def stored_error(payload: Mapping[str, object]) -> ErrorInfo:
    code = payload.get("code")
    code = code if isinstance(code, str) and error_reason_for_code(code) else "unexpected_runtime_error"
    reason = error_reason_for_code(code) or "an unexpected runtime failure occurred"
    exception = payload.get("exception")
    response_url, http_status, output_path = (
        payload.get("response_url"),
        payload.get("http_status"),
        payload.get("output_path"),
    )
    return ErrorInfo(
        code,
        reason,
        safe_exception_name(exception) if isinstance(exception, str) else "UnknownError",
        reason,
        response_url=_stored_url(response_url),
        http_status=http_status if type(http_status) is int and 100 <= http_status <= 599 else None,
        output_path=_stored_path(output_path) if isinstance(output_path, str) else None,
        diagnostic=from_wire(payload.get("diagnostic")),
    )


def _stored_path(value: str) -> str:
    paths = (PurePosixPath(value), PureWindowsPath(value))
    if any(path.anchor or ".." in path.parts for path in paths):
        return "[REDACTED]"
    return safe_log_text(value)


def _stored_url(value: object) -> str | None:
    if type(value) is not str:
        return None
    rendered = safe_url(value)
    try:
        parsed = urlsplit(rendered.replace("://userinfo=[REDACTED]@", "://userinfo@", 1))
        return rendered if parsed.scheme in {"http", "https"} and parsed.hostname else None
    except ValueError:
        return None


def history_display(value: object) -> object:
    """Re-render stored diagnostic data; persisted free text is never authoritative."""
    if isinstance(value, list):
        return [history_display(item) for item in value]
    if not isinstance(value, dict):
        return value
    if {"code", "reason", "exception", "message"}.issubset(value):
        info = stored_error(value)
        return {**error_payload(info, history=True), **concrete(info.code, info.diagnostic)}
    result = {key: history_display(item) for key, item in value.items() if key != "diagnostic"}
    if "diagnostic" in value:
        safe = from_wire(value["diagnostic"])
        result["diagnostic"] = to_wire(safe)
        if "message" in value:
            result["message"] = safe.message if safe else "diagnostic information is unavailable"
        if "code" in value and isinstance(value["code"], str):
            result.update(concrete(value["code"], safe))
    return result
