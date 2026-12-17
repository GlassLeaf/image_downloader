"""Dependency-free URL projection shared by logs and structured diagnostics."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlsplit

MAX_DIAGNOSTIC_TEXT = 4096
OMITTED_DIAGNOSTIC_TEXT = "[REDACTED: too long]"

_SAFE_PARAMETERS = {
    "page",
    "offset",
    "limit",
    "id",
    "chapter",
    "image",
    "width",
    "height",
    "format",
    "lang",
    "view",
}


def safe_url(
    value: str,
    *,
    safe_query_parameters: set[str] | None = None,
    safe_fragment_parameters: set[str] | None = None,
) -> str:
    """Render a URL without credentials while retaining approved diagnostics."""
    try:
        if len(value) > MAX_DIAGNOSTIC_TEXT or value == OMITTED_DIAGNOSTIC_TEXT:
            return OMITTED_DIAGNOSTIC_TEXT
        # Accept our own redacted userinfo on a second projection (for example,
        # after reading history) without treating its brackets as an IPv6 host.
        parsed = urlsplit(value.replace("://userinfo=[REDACTED]@", "://userinfo@", 1))
        scheme = _safe_text(parsed.scheme, 32)
        host = parsed.hostname or "[REDACTED]"
        if ":" in host:
            host = f"[{host}]"
        try:
            port = f":{parsed.port}" if parsed.port is not None else ""
        except ValueError:
            port = ""
        authority = f"userinfo=[REDACTED]@{host}{port}" if parsed.username is not None else f"{host}{port}"
        rendered = f"{scheme}://{authority}{_safe_text(parsed.path or '/', 1024)}"
        rendered += _safe_parameters(
            parsed.query,
            _SAFE_PARAMETERS | (safe_query_parameters or set()),
            "?",
        )
        if parsed.fragment:
            rendered += _safe_parameters(
                parsed.fragment,
                _SAFE_PARAMETERS | (safe_fragment_parameters or set()),
                "#",
            )
        return rendered if len(rendered) <= MAX_DIAGNOSTIC_TEXT else OMITTED_DIAGNOSTIC_TEXT
    except Exception:
        return "[REDACTED]"


def _safe_parameters(value: str, allowed: set[str], prefix: str) -> str:
    if not value:
        return ""
    if "=" not in value:
        return f"{prefix}fragment=[REDACTED]" if prefix == "#" else f"{prefix}[REDACTED]"
    pairs = parse_qsl(value, keep_blank_values=True)
    if not pairs:
        return f"{prefix}[REDACTED]"
    return prefix + "&".join(
        f"{_safe_text(key, 64)}={_safe_text(item, 256) if key.lower() in allowed else '[REDACTED]'}"
        for key, item in pairs
    )


def _safe_text(value: str, maximum: int) -> str:
    clean = "".join(character for character in str(value) if character >= " " and character != "\x7f")
    return clean[:maximum] + ("…" if len(clean) > maximum else "")
