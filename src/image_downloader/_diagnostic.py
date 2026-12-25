"""Bounded, core-defined diagnostics. This module has only stdlib dependencies."""

from __future__ import annotations

import errno
import json
import math
import re
import ssl
import sys
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, replace
from threading import RLock
from typing import TypeVar, cast
from urllib.parse import urlsplit

from ._diagnostic_catalog import (
    CONFIGURATION_CONDITIONS,
    CONFIGURATION_KEYS,
    DEFINITIONS,
    PUBLIC_ERROR_CODES,
    PUBLIC_EXCEPTION_NAMES,
)
from .commands import options as option_definitions

OPTIONS = option_definitions.OPTIONS

Scalar = str | int | float | bool | tuple[str, ...] | None
_Error = TypeVar("_Error", bound=BaseException)
_RELATIONS = frozenset({"cause", "peer", "cleanup", "recovery"})
_HOOKS = frozenset(
    {
        "inspect",
        "matches",
        "create_image_request",
        "transform",
        "cleanup",
        "close",
        "auth_flow",
        "image_save_options",
        "output_format_values",
        "check_updates",
        "recover",
        "receive",
        "saved",
        "received",
        "download_hooks",
        "on_download_event",
        "additional_files",
        "validate_config",
        "recover_image_request",
        "transform_image",
        "cleanup_after_use",
        "auth_apply",
        "auth_initialize",
        "auth_login",
        "auth_refresh",
        "auth_verify",
        "auth_classify_response",
        "additional_file_received",
        "additional_file_saved",
    }
)


def _public(value: object, policy: str) -> Scalar:
    if policy == "configuration_keys" and isinstance(value, (tuple, list)):
        return (
            tuple(value)
            if len(value) <= 100 and all(isinstance(item, str) and item in CONFIGURATION_KEYS for item in value)
            else None
        )
    if policy == "number":
        if type(value) is int:
            return value if value.bit_length() <= 128 else None
        return value if type(value) is float and math.isfinite(value) else None
    if policy == "ids" and type(value) in {tuple, list}:
        identifiers = cast(tuple[object, ...], value)
        return (
            tuple(cast(str, item) for item in identifiers)
            if len(identifiers) <= 16 and all(_public(item, "id") for item in identifiers)
            else None
        )
    if policy in {"options", "choices"} and isinstance(value, (tuple, list)):
        items = tuple(item for item in value if isinstance(item, str))
        allowed = (
            all(_public(item, "option") is not None for item in items)
            if policy == "options"
            else all(
                item in _CHOICES or any(item in (spec.choices or ()) for spec in option_definitions.OPTIONS)
                for item in items
            )
        )
        return items if len(items) == len(value) and len(items) <= 100 and allowed else None
    if type(value) is not str or len(value) > 512 or any(ord(c) < 32 or c in "\x7f\x85\u2028\u2029" for c in value):
        return None
    return _public_text(value, policy)


def _public_text(value: str, policy: str) -> str | None:
    if policy == "url":
        return _public_url(value)
    normalized = value.upper() if policy == "format" else value.removeprefix("--") if policy == "option_name" else value
    if normalized in _TEXT_ENUMS.get(policy, set()):
        return value.upper() if policy == "format" else value
    if policy == "option_name" and any(normalized == spec.name for spec in option_definitions.OPTIONS):
        return value
    if policy == "command" and any(value in spec.commands for spec in option_definitions.OPTIONS):
        return value
    if policy in _TEXT_PATTERNS and re.fullmatch(_TEXT_PATTERNS[policy], value):
        return value
    if policy == "option" and value == "(unknown option)":
        return value
    if policy == "condition" and re.fullmatch(
        r"must be (?:greater|less) than(?: or equal to)? -?[0-9]+(?:\.[0-9]+)?", value
    ):
        return value
    if policy in {"options_join", "choices_join"}:
        separated = value.split(" and " if policy == "options_join" else ", ")
        if _public(separated, "options" if policy == "options_join" else "choices") is not None:
            return value
    return None


def _public_url(value: str) -> str | None:
    from .privacy.url_safety import safe_url

    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        # Keep the wire form valid under repeated validation, including IPv6.
        clean = parsed._replace(netloc=parsed.netloc.rsplit("@", 1)[-1])
        rendered = safe_url(clean.geturl())
        if len(rendered) > 512:
            rendered = safe_url(clean._replace(query="", fragment="").geturl())
        return rendered if len(rendered) <= 512 else None
    except ValueError:
        return None


_ARGUMENTS = frozenset(
    {
        "url",
        "target",
        "profile_name",
        "command",
        "positional",
        "cookie_value",
        "destination",
        "credential_kind",
        "credential_action",
        "credential_plugin_id",
        "credential_reference",
        "action",
        "plugin_action",
        "config_action",
        "profile_action",
        "state_resource",
        "workflow_action",
        "vault_action",
        "verify_resource",
    }
)
_CHOICES = frozenset(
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
        "init",
        "profile",
        "explain",
        "path",
        "validate",
        "migrate",
        "list",
        "install",
        "trust",
        "revoke",
        "uninstall",
        "set",
        "delete",
        "smtp",
        "status",
        "backup",
        "restore",
        "rotate-key",
        "show",
        "run",
        "history",
        "prune",
        "targets",
        "reset",
        "logs",
        "all",
        "updated",
        "JPEG",
        "PNG",
        "WEBP",
        "ORIGINAL",
        "strict",
        "warn",
        "off",
        "bypass-all",
        "bypass-catalog",
        "bypass-signature",
        "auto",
        "true",
        "false",
        "url",
        "http",
    }
    | {choice for item in OPTIONS for choice in item.choices or ()}
)


_CONDITIONS = frozenset(
    {
        "must be an integer",
        "must be a boolean",
        "must be a string",
        "must use a supported choice",
        "must be a mapping",
        "is required",
        "contains an unsupported field",
        "does not satisfy the configuration constraints",
        "must be a finite number",
        "must contain only letters, numbers, '_' or '-'",
        "must be null or an absolute path",
        "safe parameter names are invalid",
        "pool_max_idle_connections must not exceed pool_max_connections",
        "origin_request_concurrency must not exceed request_concurrency",
        "registrable_domain_request_concurrency must not exceed request_concurrency",
        "output.directory_format cannot contain image-only tokens",
        "output format contains an invalid %PLUGIN[...]% token",
        "secret names must be lower_snake_case",
        "secret references must be uppercase environment references",
        "image processor IDs are invalid or duplicated",
        "transport metadata access IDs are invalid",
        "transport metadata access site IDs are invalid or duplicated",
        "plugin setting IDs must be reverse-DNS identifiers",
        "output format cannot contain %NUM%; use explicit content, chapter, or image tokens instead",
        "output format cannot contain %TITLE%; use explicit content, chapter, or image tokens instead",
        "output format cannot contain %SUBTITLE%; use explicit content, chapter, or image tokens instead",
    }
)


_TEXT_PATTERNS = {
    "id": r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",
    "field": r"[a-zA-Z_][a-zA-Z_0-9.<>-]{0,255}",
    "source": r"[a-z_-]+(?::[A-Za-z0-9_-]{1,64}\.ya?ml)?",
    "option": r"--?[A-Za-z][A-Za-z0-9-]{0,63}",
    "resource_index": r"chapters\[[0-9]+\](?:\.images\[[0-9]+\])?",
    "host_group": r"[a-z][a-z0-9_]{0,63}",
}

_TEXT_ENUMS = {
    "hook": _HOOKS,
    "argument": _ARGUMENTS,
    "condition": _CONDITIONS | CONFIGURATION_CONDITIONS,
    "path_role": {"file", "directory"},
    "numeric_rule": {"positive", "non-negative"},
    "notification_channel": {"email", "desktop"},
    "contract_type": {
        "RequestSpec",
        "ImageFetchRequest",
        "RequestSpec or ImageFetchRequest",
        "ImageArtifact",
        "DownloadManifest",
        "UpdateSnapshot",
    },
    "save_option": {
        "format",
        "extension",
        "quality",
        "optimize",
        "progressive",
        "lossless",
        "compress_level",
        "exif",
    },
    "command": {scope for item in OPTIONS for scope in item.commands},
    "kind": {item[2] for item in DEFINITIONS.values()},
    "format": {"JPEG", "JPG", "PNG", "WEBP", "GIF", "TIFF", "BMP", "AVIF", "HEIF", "ICO", "PPM", "TGA", "ORIGINAL"},
    # Historical names remain readable in saved diagnostics, never as parser aliases.
    "option_name": {item.name for item in OPTIONS}
    | {
        "export-cookies",
        "import-cookies",
        "import-browser-cookies",
        "plugin-auth-access",
        "plugin-auth-access-replace",
        "plugin-auth-access-replace-file",
        "plugin-auth-access-patch",
        "plugin-auth-access-patch-file",
        "download-scope",
        "all",
        "list-updated-urls",
    },
    "phase": {
        "on_before_auth",
        "on_auth_failed",
        "on_auth_success",
        "on_after_auth",
        "on_cookie_store_access",
        "on_credential_store_access",
        "on_login_success",
        "on_session_refresh_success",
        "on_before_download",
        "on_after_download",
        "on_download_complete",
        "on_download_failed",
        "on_download_success",
        "on_download_partial_success",
        "on_before_fetch",
        "on_fetch_success",
        "on_fetch_failed",
        "on_parse_started",
        "on_parse_success",
        "on_request_started",
        "on_request_success",
        "on_request_failed",
        "on_image_process",
        "on_image_process_started",
        "on_image_process_success",
        "on_image_process_failed",
        "on_before_save",
        "on_save_success",
        "on_save_failed",
        "on_parse_failed",
        "on_plugin_failed",
        "on_config_failed",
        "on_storage_failed",
        "on_runtime_failed",
        "on_update_failed",
        "on_update_check_started",
        "on_updated_url_found",
        "on_update_check_finished",
        "on_notification_sent",
        "on_notification_failed",
        "http_response_close",
        "http_client_initialization",
        "allocation_abort",
        "application",
        "authentication",
        "close",
        "command_initialization",
        "commands",
        "configuration",
        "configuration_migration",
        "contract_validation",
        "cookie_storage",
        "credential_access",
        "credentials",
        "download",
        "http_gateway_close",
        "http_operation_close",
        "http_request",
        "http_redirect",
        "http_response",
        "image_describe",
        "image_dimensions",
        "image_encode",
        "image_inspect",
        "image_options",
        "image_processing",
        "image_save",
        "image_worker_initialization",
        "media",
        "notification_delivery",
        "observability",
        "output",
        "path_validation",
        "plugin_configuration",
        "plugin_contract",
        "plugin_discovery",
        "plugin_hook",
        "plugin_import",
        "plugin_install_transaction_close",
        "plugin_install_validation_close",
        "plugin_management",
        "plugin_selection",
        "plugin_uninstall_rollback",
        "plugin_verification",
        "plugins",
        "shutdown",
        "state_read",
        "storage",
        "transport",
        "validation",
        "workflow",
        "write",
        "jsonl",
        "text",
        "logging",
        "http",
        "image",
    },
    "resource": {
        "auth_session_checkpoint",
        "configuration_persistence",
        "construction",
        "cookies",
        "diagnostics",
        "events",
        "http",
        "image_worker",
        "image_transform",
        "logging",
        "notifications",
        "output_lock",
        "parallel",
        "plugin_install",
        "plugin_uninstall",
        "plugins",
        "processor_chain",
        "transaction",
        "workflow_log_maintenance",
        "workflow_logging",
        "workflow_recording",
    },
}


@dataclass(frozen=True, slots=True)
class RelatedDiagnostic:
    relation: str
    diagnostic: DiagnosticSnapshot
    code: str | None = None
    exception: str | None = None

    def __post_init__(self) -> None:
        if type(self.diagnostic) is not DiagnosticSnapshot:
            object.__setattr__(self, "diagnostic", DiagnosticSnapshot("invalid_diagnostic"))
        for name in ("relation", "code", "exception"):
            if type(getattr(self, name)) is not str:
                object.__setattr__(self, name, "invalid" if name == "relation" else None)


def _immutable_pairs(values: object) -> tuple[tuple[str, Scalar], ...]:
    if type(values) not in {tuple, list}:
        return ()
    result: list[tuple[str, Scalar]] = []
    for pair in cast(tuple[object, ...], values)[:1000]:
        if type(pair) not in {tuple, list} or len(cast(tuple[object, ...], pair)) != 2:
            continue
        name, value = cast(tuple[object, object], pair)
        if type(name) is not str:
            continue
        if value is None or type(value) in {str, bool} or type(value) is int and value.bit_length() <= 128:
            result.append((name, cast(Scalar, value)))
        elif type(value) is float and math.isfinite(value):
            result.append((name, value))
        elif type(value) in {tuple, list} and all(type(item) is str for item in cast(tuple[object, ...], value)):
            result.append((name, tuple(cast(tuple[str, ...], value))))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class DiagnosticSnapshot:
    """Core template identifier plus validated data; never an exception or traceback."""

    kind: str
    parameters: tuple[tuple[str, Scalar], ...] = ()
    context: tuple[tuple[str, Scalar], ...] = ()
    related: tuple[RelatedDiagnostic, ...] = ()
    omitted_count: int = 0

    def __post_init__(self) -> None:
        if type(self.kind) is not str:
            object.__setattr__(self, "kind", "invalid_diagnostic")
        object.__setattr__(self, "parameters", _immutable_pairs(self.parameters))
        object.__setattr__(self, "context", _immutable_pairs(self.context))
        children = self.related if type(self.related) in {list, tuple} else ()
        object.__setattr__(self, "related", tuple(item for item in children if type(item) is RelatedDiagnostic))
        if type(self.omitted_count) is not int or not 0 <= self.omitted_count < 2**128:
            object.__setattr__(self, "omitted_count", 0)

    @property
    def message(self) -> str:
        definition = DEFINITIONS.get(self.kind)
        if definition is None:
            return "operation failed"
        template, fields, _ = definition
        supplied = dict(self.parameters)
        values = {name: _public(supplied.get(name), policy) for name, policy in fields}
        return template.format_map(
            {
                name: ", ".join(value)
                if isinstance(value, tuple)
                else value
                if value is not None
                else "(value withheld)"
                for name, value in values.items()
            }
        )

    @property
    def details(self) -> dict[str, object]:
        definition = DEFINITIONS.get(self.kind)
        if definition is None:
            return {}
        result: dict[str, object] = {"kind": definition[2] or self.kind}
        result.update((name, value) for name, value in self.parameters if not re.fullmatch(r"value[0-9]+", name))
        result.update(self.context)
        public_kind = result.pop("_kind", None)
        if public_kind is not None:
            result["kind"] = public_kind
        if self.related:
            result["related"] = [
                {
                    "relation": item.relation,
                    "code": item.code,
                    "exception": item.exception,
                    "message": item.diagnostic.message,
                    "details": item.diagnostic.details,
                }
                for item in self.related
            ]
        if self.omitted_count:
            result["omitted_count"] = self.omitted_count
        return result


def snapshot(kind: str, values: Mapping[str, object] | None = None, **context: object) -> DiagnosticSnapshot | None:
    definition = DEFINITIONS.get(kind)
    if definition is None:
        return None
    supplied = values or {}
    if any(policy != "withheld" and _public(supplied.get(name), policy) is None for name, policy in definition[1]):
        return None
    parameters = tuple(
        (name, value) for name, policy in definition[1] if (value := _public(supplied.get(name), policy)) is not None
    )
    policies = {
        "plugin_id": "id",
        "hook": "hook",
        "field": "field",
        "source": "source",
        "line": "number",
        "column": "number",
        "phase": "phase",
        "resource": "resource",
        "option": "option",
        "argument": "argument",
        "options": "options",
        "choices": "choices",
        "allowed_keys": "configuration_keys",
        "_kind": "kind",
        "command": "command",
        "group": "host_group",
        "reference_field": "field",
        "sink_index": "number",
        "observer_index": "number",
        "attempt": "number",
        "channel": "notification_channel",
        "limit_bytes": "number",
        "image_format": "format",
        "redirect_url": "url",
        "http_status": "number",
    }
    safe_context = tuple(
        (name, safe)
        for name, value in context.items()
        if name in policies and (safe := _public(value, policies[name])) is not None
    )
    return DiagnosticSnapshot(kind, parameters, safe_context)


def to_wire(value: DiagnosticSnapshot | None) -> dict[str, object] | None:
    """Validate at every boundary, including values obtained from a plugin or file."""
    try:
        nodes = [0]

        def encode(item: DiagnosticSnapshot, depth: int) -> dict[str, object] | None:
            if type(item) is not DiagnosticSnapshot or depth > 4 or nodes[0] >= 32:
                return None
            nodes[0] += 1
            safe = snapshot(item.kind, dict(item.parameters), **dict(item.context))
            if safe is None:
                return None
            # Validate the core template too; a broken definition must not replace the operational error.
            _ = safe.message
            related = []
            omitted = max(0, item.omitted_count) if type(item.omitted_count) is int else 0
            for child in item.related[:32]:
                if type(child) is RelatedDiagnostic and child.relation in _RELATIONS:
                    encoded = encode(child.diagnostic, depth + 1)
                    if encoded is not None:
                        related.append(
                            {
                                "relation": child.relation,
                                "diagnostic": encoded,
                                "code": child.code if child.code in PUBLIC_ERROR_CODES else None,
                                "exception": child.exception if child.exception in PUBLIC_EXCEPTION_NAMES else None,
                            }
                        )
                        continue
                omitted += 1
            omitted += max(0, len(item.related) - 32)
            return {
                "version": 1,
                "kind": safe.kind,
                "parameters": dict(safe.parameters),
                "context": dict(safe.context),
                "related": related,
                "omitted_count": omitted,
            }

        result = encode(value, 1) if value is not None else None
        if result is not None and value is not None and len(json.dumps(result, allow_nan=False).encode()) > 32768:
            result["related"] = []
            result["omitted_count"] = len(value.related) + value.omitted_count
            if len(json.dumps(result, allow_nan=False).encode()) > 32768:
                return None
        return result
    except Exception:
        return None


def from_wire(value: object) -> DiagnosticSnapshot | None:
    try:
        budget = [0]

        def decode(data: object, depth: int) -> DiagnosticSnapshot | None:
            if not isinstance(data, dict) or data.get("version") != 1 or depth > 4 or budget[0] >= 32:
                return None
            budget[0] += 1
            kind, parameters, context = data.get("kind"), data.get("parameters"), data.get("context")
            if not isinstance(kind, str) or not isinstance(parameters, dict) or not isinstance(context, dict):
                return None
            result = snapshot(kind, parameters, **context)
            if result is None:
                return None
            children = data.get("related", [])
            if not isinstance(children, list):
                return None
            related = []
            omitted = data.get("omitted_count", 0)
            omitted = omitted if type(omitted) is int and omitted >= 0 else 0
            for child in children[:32]:
                if isinstance(child, dict) and child.get("relation") in _RELATIONS:
                    nested = decode(child.get("diagnostic"), depth + 1)
                    if nested is not None:
                        code, exception = child.get("code"), child.get("exception")
                        related.append(
                            RelatedDiagnostic(
                                child["relation"],
                                nested,
                                code if isinstance(code, str) and code in PUBLIC_ERROR_CODES else None,
                                exception
                                if isinstance(exception, str) and exception in PUBLIC_EXCEPTION_NAMES
                                else None,
                            )
                        )
                        continue
                omitted += 1
            omitted += max(0, len(children) - 32)
            return replace(result, related=tuple(related), omitted_count=omitted)

        result = decode(value, 1)
        canonical = to_wire(result)
        budget[0] = 0
        return decode(canonical, 1) if canonical is not None else None
    except Exception:
        return None


def classified(error: _Error, kind: str, values: Mapping[str, object] | None = None, **context: object) -> _Error:
    try:
        current = getattr(error, "_core_snapshot", None)
        legacy = getattr(error, "_core_diagnostic", None)
        details = getattr(legacy, "details", {})
        if isinstance(details, Mapping):
            context = {**{k: v for k, v in details.items() if k != "kind"}, **context}
        proposed = snapshot(kind, values, **context)
        if proposed is not None:
            if isinstance(current, DiagnosticSnapshot):
                merged = snapshot(kind, values, **{**dict(current.context), **context})
                proposed = (
                    replace(merged, related=current.related, omitted_count=current.omitted_count)
                    if merged
                    else proposed
                )
            error._core_snapshot = proposed  # type: ignore[attr-defined]
    except Exception:
        pass
    return error


def _attached_snapshot(error: BaseException, value: object) -> DiagnosticSnapshot | None:
    safe = from_wire(to_wire(value)) if isinstance(value, DiagnosticSnapshot) else None
    legacy = getattr(error, "_core_diagnostic", None)
    details = getattr(legacy, "details", {})
    if safe is not None and isinstance(details, Mapping):
        merged = snapshot(
            safe.kind,
            dict(safe.parameters),
            **{**dict(safe.context), **{k: v for k, v in details.items() if k != "kind"}},
        )
        if merged is not None:
            safe = replace(merged, related=safe.related, omitted_count=safe.omitted_count)
    return safe


def _own_snapshot(error: BaseException) -> DiagnosticSnapshot | None:
    try:
        value = getattr(error, "_core_snapshot", None)
        if value is not None:
            return _attached_snapshot(error, value)
        legacy = _legacy_snapshot(getattr(error, "_core_diagnostic", None))
        if legacy is not None:
            return legacy
        if isinstance(error, OSError):
            os_kind = {
                errno.EACCES: "access_denied",
                errno.EPERM: "access_denied",
                errno.ENOSPC: "disk_full",
                errno.ENOENT: "not_found",
                errno.EEXIST: "already_exists",
                errno.ENAMETOOLONG: "name_too_long",
                errno.EISDIR: "is_directory",
                errno.ENOTDIR: "not_directory",
            }.get(error.errno or 0) or {
                "PermissionError": "access_denied",
                "FileNotFoundError": "not_found",
                "FileExistsError": "already_exists",
                "IsADirectoryError": "is_directory",
                "NotADirectoryError": "not_directory",
            }.get(type(error).__name__)
            if os_kind:
                return snapshot("os_" + os_kind)
        if isinstance(error, ssl.SSLError):
            return snapshot("tls_failed")
        name = type(error).__name__
        if isinstance(error, json.JSONDecodeError):
            return snapshot("json_syntax", line=error.lineno, column=error.colno)
        if isinstance(error, ModuleNotFoundError) and isinstance(error.name, str):
            dependency = snapshot("dependency_" + error.name.split(".")[0])
            if dependency is not None:
                return dependency
        if name in _EXTERNAL_FAILURES:
            return snapshot(_EXTERNAL_FAILURES[name])
        failure = getattr(error, "failure", None)
        if name == "ChromeCookieImportError" and isinstance(failure, str):
            return snapshot("chrome_" + failure)
        return _public_error_snapshot(error)
    except Exception:
        pass
    return None


def _public_error_snapshot(error: BaseException) -> DiagnosticSnapshot | None:
    code = getattr(error, "code", None)
    attributes = {
        "response_size_limit_error": ("response_limit", "limit_bytes"),
        "unsupported_image_format": ("unsupported_format", "image_format"),
        "http_status_error": ("http_status", "status"),
    }
    if isinstance(code, str) and code in attributes:
        kind, attribute = attributes[code]
        return snapshot(kind, {attribute: getattr(error, attribute, None)})
    return snapshot("error_" + code) if isinstance(code, str) else None


_EXTERNAL_FAILURES = {
    "ReadTimeout": "http_read_timeout",
    "ConnectTimeout": "http_connect_timeout",
    "WriteTimeout": "http_write_timeout",
    "PoolTimeout": "http_pool_timeout",
    "ConnectError": "http_connect_failed",
    "ReadError": "http_read_failed",
    "WriteError": "http_write_failed",
    "TimeoutError": "operation_timeout",
    "SSLError": "tls_failed",
    "SMTPAuthenticationError": "smtp_auth_failed",
    "ModuleNotFoundError": "plugin_dependency_missing",
    "SyntaxError": "plugin_syntax_error",
    "JSONDecodeError": "json_syntax",
    "UnicodeDecodeError": "text_encoding",
    "ValidationError": "stored_schema_invalid",
    "CancelledError": "operation_cancelled",
    "InvalidURL": "http_url_invalid",
}


def _with_public_attributes(error: BaseException, value: DiagnosticSnapshot | None) -> DiagnosticSnapshot | None:
    if value is None:
        return None
    code = getattr(error, "code", None)
    attributes = (
        {
            "response_size_limit_error": ("limit_bytes",),
            "unsupported_image_format": ("image_format",),
            "redirect_policy_error": ("redirect_url", "http_status"),
            "http_status_error": ("http_status",),
        }.get(code, ())
        if isinstance(code, str)
        else ()
    )
    context = dict(value.context)
    context.update(
        {name: getattr(error, "status" if code == "http_status_error" else name, None) for name in attributes}
    )
    amended = snapshot(value.kind, dict(value.parameters), **context)
    return replace(amended, related=value.related, omitted_count=value.omitted_count) if amended else value


def snapshot_for(error: BaseException, _seen: set[int] | None = None) -> DiagnosticSnapshot | None:
    try:
        seen = _seen if _seen is not None else set()
        if id(error) in seen or len(seen) >= 4:
            return None
        seen.add(id(error))
        own = _with_public_attributes(error, _own_snapshot(error))
        cause = error.__cause__
        truncated = cause is not None and (id(cause) in seen or len(seen) >= 4)
        inner = snapshot_for(cause, seen) if cause is not None else None
        if own is None:
            return inner
        if truncated:
            own = replace(own, omitted_count=own.omitted_count + 1)
        if (
            inner is not None
            and cause is not None
            and all(to_wire(item.diagnostic) != to_wire(inner) for item in own.related)
        ):
            own = replace(own, related=(*own.related, _related("cause", cause, inner)))
        return from_wire(to_wire(own))
    except Exception:
        return None


def _related(relation: str, error: BaseException, value: DiagnosticSnapshot) -> RelatedDiagnostic:
    code = getattr(error, "code", "unexpected_runtime_error")
    name = type(error).__name__
    return RelatedDiagnostic(
        relation,
        value,
        code if isinstance(code, str) and code in PUBLIC_ERROR_CODES else None,
        name if name in PUBLIC_EXCEPTION_NAMES else "UnknownError",
    )


def relate(primary: BaseException, secondary: BaseException, relation: str = "cleanup", **context: object) -> None:
    try:
        current = snapshot_for(primary) or snapshot("operation_failed")
        other = snapshot_for(secondary) or snapshot("operation_failed")
        if current is not None and other is not None and relation in _RELATIONS and primary is not secondary:
            amended = snapshot(other.kind, dict(other.parameters), **{**dict(other.context), **context})
            if amended is not None:
                other = replace(amended, related=other.related, omitted_count=other.omitted_count)
            value = replace(current, related=(*current.related, _related(relation, secondary, other)))
            primary._core_snapshot = from_wire(to_wire(value))  # type: ignore[attr-defined]
    except Exception:
        pass


def supplementary(value: DiagnosticSnapshot | None) -> list[str]:
    safe = from_wire(to_wire(value))
    if safe is None:
        return []
    inline = {"_kind", "option", "argument", "options", "choices", "command"}
    lines: list[str] = []
    pending = [(item, item.relation) for item in reversed(safe.related)]
    omitted = safe.omitted_count
    while pending:
        item, relation = pending.pop()
        context = dict(item.diagnostic.context)
        label = context.get("resource") or context.get("phase")
        suffix = f" ({label})" if label else ""
        lines.append(f"{relation}: {item.diagnostic.message}{suffix}")
        omitted += item.diagnostic.omitted_count
        pending.extend((child, relation + "/" + child.relation) for child in reversed(item.diagnostic.related))
    lines.extend(f"{name}: {item}" for name, item in safe.context if name not in inline)
    omitted += max(0, len(lines) - 3)
    return lines[:3] + ([f"{omitted} additional diagnostic(s) omitted"] if omitted else [])


class NoticeCollector:
    def __init__(self, emit: Callable[[DiagnosticSnapshot], None] | None = None) -> None:
        self.items: dict[str, dict[str, object]] = {}
        self.omitted_count = 0
        self.emit = emit
        self._lock = RLock()
        self.configuration: object | None = None
        self.configuration_sources: dict[str, dict[str, object]] = {}

    def record(self, value: DiagnosticSnapshot | None) -> bool:
        with self._lock:
            return self._record(value)

    def _record(self, value: DiagnosticSnapshot | None) -> bool:
        wire = to_wire(value)
        if wire is None:
            return False
        key = json.dumps(wire, sort_keys=True)
        if key in self.items:
            self.items[key]["count"] = cast(int, self.items[key]["count"]) + 1
            return True
        if len(self.items) >= 100:
            self.omitted_count += 1
            return True
        safe = from_wire(wire)
        self.items[key] = {"diagnostic": wire, "message": safe.message if safe else "operation failed", "count": 1}
        if self.emit is not None and safe is not None:
            try:
                self.emit(safe)
            except Exception:
                try:
                    sys.stderr.write("warning: diagnostic information could not be displayed\n")
                except Exception:
                    pass
        return True


current_notices: ContextVar[NoticeCollector | None] = ContextVar("diagnostic_notices", default=None)


def has_notice(resource: str) -> bool:
    try:
        collector = current_notices.get()
        if collector is None:
            return False
        with collector._lock:
            for item in collector.items.values():
                wire = item.get("diagnostic")
                context = wire.get("context") if isinstance(wire, dict) else None
                if isinstance(context, dict) and context.get("resource") == resource:
                    return True
    except Exception:
        pass
    return False


def configuration_context(config: object, plugin_id: str) -> dict[str, object]:
    collector = current_notices.get()
    if collector is not None and collector.configuration is config:
        return dict(collector.configuration_sources.get(plugin_id, {}))
    return {}


def notice(error: BaseException, resource: str = "diagnostics", **context: object) -> bool:
    try:
        collector = current_notices.get()
        if collector is not None:
            value = snapshot_for(error) or snapshot("operation_failed")
            if value is not None:
                outer = snapshot("notice_" + resource, {}, **context) or snapshot("notice_diagnostics", {}, **context)
                if outer is not None:
                    return collector.record(
                        replace(
                            outer,
                            context=(*outer.context, ("resource", resource)),
                            related=(_related("cause", error, value),),
                        )
                    )
    except Exception:
        pass
    return False


def _legacy_snapshot(legacy: object) -> DiagnosticSnapshot | None:
    if legacy is not None:
        details = getattr(legacy, "details", {})
        message = getattr(legacy, "message", None)
        if isinstance(details, Mapping) and isinstance(message, str):
            field = details.get("field")
            if (
                details.get("kind") == "configuration_value"
                and isinstance(field, str)
                and message.startswith(field + " ")
            ):
                condition = message[len(field) + 1 :]
                if _public(condition, "condition") is not None:
                    return snapshot(
                        "configuration_constraint",
                        {"field": field, "condition": condition},
                        **{k: v for k, v in details.items() if k != "kind"},
                    )
            for kind, (template, fields, legacy_kind) in DEFINITIONS.items():
                if legacy_kind != details.get("kind"):
                    continue
                literal = template.format_map({name: "{" + name + "}" for name, _ in fields})
                pattern = re.escape(literal)
                for name, _ in fields:
                    pattern = pattern.replace(re.escape("{" + name + "}"), "(?P<" + name + ">.*?)")
                match = re.fullmatch(pattern, message)
                if match is not None:
                    return snapshot(kind, match.groupdict(), **{k: v for k, v in details.items() if k != "kind"})
    return None
