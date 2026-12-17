from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from ..exceptions import PUBLIC_EXCEPTION_NAMES
from .sensitive_values import is_sensitive_field_name
from .url_safety import MAX_DIAGNOSTIC_TEXT, OMITTED_DIAGNOSTIC_TEXT, _safe_text, safe_url

# The second alternative consumes an entire word even when the URL prefix fails.
# Never restart a field or scheme search inside that word.
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+|[A-Za-z0-9_.+-]+")
_FIELD_TOKEN = re.compile(r"[A-Za-z0-9_.+-]+")
_ASSIGNMENT = re.compile(r"[ \t]*([:=])\s*")
_BARE_VALUE = re.compile(r"[^\s,;&}\])]+").match
_LINE_TAIL = re.compile(r"[^\r\n]*").match
_BEARER_VALUE = re.compile(r"\s+(\S+)")
_CREDENTIAL = re.compile(
    r"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)
_SECRET_FIELDS = frozenset({"code", "headers", "otp", "pass", "phpsessid", "proxy", "sessid", "sid"})
_CLOSING_BRACKETS = {"{": "}", "[": "]", "(": ")"}
_SAFE_EXCEPTION_NAMES = PUBLIC_EXCEPTION_NAMES


def _quoted_end(value: str, start: int) -> int:
    quote = value[start]
    index = start + 1
    while index < len(value):
        character = value[index]
        if character == quote:
            return index + 1
        index += 2 if character == "\\" else 1
    return len(value)


def _value_end(value: str, start: int, *, to_end_of_line: bool) -> int:
    character = value[start]
    if character in "\"'":
        end = _quoted_end(value, start)
    elif character in _CLOSING_BRACKETS:
        closing = [_CLOSING_BRACKETS[character]]
        end = start + 1
        while closing and end < len(value):
            character = value[end]
            if character in "\"'":
                end = _quoted_end(value, end)
                continue
            if character in _CLOSING_BRACKETS:
                closing.append(_CLOSING_BRACKETS[character])
            elif character == closing[-1]:
                closing.pop()
            end += 1
    else:
        bare = _BARE_VALUE(value, start)
        end = bare.end() if bare else start
    if to_end_of_line:
        tail = _LINE_TAIL(value, end)
        assert tail is not None
        return tail.end()
    return end


def mask_log_text(
    value: str,
    *,
    safe_query_parameters: set[str] | None = None,
    safe_fragment_parameters: set[str] | None = None,
) -> str:
    """Mask secrets in arbitrary log text while retaining useful diagnostics."""
    if len(value) > MAX_DIAGNOSTIC_TEXT:
        return OMITTED_DIAGNOSTIC_TEXT

    def render_url(url: str) -> str:
        projected = safe_url(
            url,
            safe_query_parameters=safe_query_parameters,
            safe_fragment_parameters=safe_fragment_parameters,
        )
        # Free text can contain credential assignments inside a URL path as well.
        return _mask_tokens(projected, _FIELD_TOKEN)

    return _mask_tokens(value, _TOKEN, render_url=render_url)


def _mask_tokens(value: str, tokens: re.Pattern[str], *, render_url: Callable[[str], str] | None = None) -> str:
    parts: list[str] = []
    consumed = 0
    for match in tokens.finditer(value):
        start, end = match.span()
        if start < consumed:
            continue
        token = match[0]
        if render_url is not None and "://" in token:
            replacement = render_url(token)
        else:
            key = token.lower()
            quoted = start > 0 and value[start - 1] in "\"'" and value[end : end + 1] == value[start - 1]
            assignment = _ASSIGNMENT.match(value, end + 1 if quoted else end)
            if assignment and assignment.end() < len(value) and (key in _SECRET_FIELDS or is_sensitive_field_name(key)):
                start = assignment.end()
                end = _value_end(value, start, to_end_of_line=not quoted and assignment[1] == ":")
                if end == start:
                    continue
            elif key == "bearer" and (bearer := _BEARER_VALUE.match(value, end)):
                start, end = bearer.span(1)
            elif _CREDENTIAL.fullmatch(token) is None:
                continue
            replacement = "[REDACTED]"
        parts.extend((value[consumed:start], replacement))
        consumed = end
    if not parts:
        return value
    parts.append(value[consumed:])
    return "".join(parts)


def safe_locator(
    value: str,
    *,
    safe_query_parameters: set[str] | None = None,
    safe_fragment_parameters: set[str] | None = None,
) -> str:
    """Render an image locator without treating non-URL values as URLs."""
    try:
        if len(value) > MAX_DIAGNOSTIC_TEXT:
            return "locator:" + OMITTED_DIAGNOSTIC_TEXT
        parsed = urlsplit(value)
        if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
            return safe_url(
                value,
                safe_query_parameters=safe_query_parameters,
                safe_fragment_parameters=safe_fragment_parameters,
            )
        return "locator:" + _safe_text(
            mask_log_text(
                value,
                safe_query_parameters=safe_query_parameters,
                safe_fragment_parameters=safe_fragment_parameters,
            ),
            1024,
        )
    except Exception:
        return "locator:[REDACTED]"


def safe_relative_path(value: str | Path, output_root: Path | None) -> str:
    if output_root is None:
        return "[REDACTED]"
    try:
        relative = Path(value).resolve().relative_to(output_root.resolve())
        return _safe_text(mask_log_text(relative.as_posix()), 1024)
    except (OSError, ValueError):
        return "[REDACTED]"


def safe_exception_name(value: object) -> str:
    name = value if isinstance(value, str) else type(value).__name__
    return name if name in _SAFE_EXCEPTION_NAMES else "UnknownError"


def safe_log_text(value: str, *, maximum: int = 4096) -> str:
    """Mask secrets and collapse control characters for one structured field."""
    return _safe_text(mask_log_text(value), maximum)
