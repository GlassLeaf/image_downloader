"""Core-owned CLI diagnostics, independent from shared log/notification errors.

Only explicit core messages and structural metadata enter this channel. Never
attach an exception string, an input value, or an absolute filesystem path.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, UnionType
from typing import Annotated, Union, get_args, get_origin

from pydantic import BaseModel

from ._diagnostic import DiagnosticSnapshot as DiagnosticSnapshot
from ._diagnostic import classified, from_wire, snapshot_for, to_wire
from ._diagnostic_catalog import CONFIGURATION_CONDITIONS
from .exceptions import ArgumentError, AuthScopeError, ConfigurationError


@dataclass(frozen=True)
class Diagnostic:
    message: str
    details: Mapping[str, object]


def diagnostic_for(error: BaseException) -> Diagnostic | None:
    value = getattr(error, "_core_diagnostic", None)
    if isinstance(value, Diagnostic):
        return value
    snapshot = from_wire(to_wire(getattr(error, "_core_snapshot", None)))
    return Diagnostic(snapshot.message, MappingProxyType(snapshot.details)) if snapshot is not None else None


def argument_error(message: str, kind: str, **details: object) -> ArgumentError:
    error = ArgumentError(message)
    error._core_diagnostic = Diagnostic(message, MappingProxyType({"kind": kind, **details}))
    return error


def configuration_error(message: str, kind: str, **details: object) -> ConfigurationError:
    error = ConfigurationError(message)
    error._core_diagnostic = Diagnostic(message, MappingProxyType({"kind": kind, **details}))
    return error


def host_group_diagnostic(
    error: ValueError,
    *,
    plugin_id: str | None = None,
    reference_field: str | None = None,
    source: str | None = None,
    auth_namespace: bool = False,
) -> ConfigurationError:
    from .configuration.host_groups import HostGroupError

    if not isinstance(error, HostGroupError):
        raise TypeError("host group diagnostic requires a host group error")
    prefix = "plugin_settings." + plugin_id + "." if plugin_id is not None else ""
    field = prefix + (
        "allowed_hosts" if error.kind == "legacy" else "auth_access.host_groups" if auth_namespace else "host_groups"
    )
    details: dict[str, object] = {"field": field}
    if error.group is not None:
        details.update(group=error.group, field=field + "." + error.group)
    if plugin_id is not None:
        details["plugin_id"] = plugin_id
    if reference_field is not None:
        details["reference_field"] = prefix + reference_field
    if source is not None:
        details["source"] = source
    return configuration_error(str(error), "host_groups_" + error.kind, **details)


def auth_scope_error(message: str, kind: str, *, plugin_id: str, field: str) -> AuthScopeError:
    error = AuthScopeError(message)
    error._core_diagnostic = Diagnostic(
        message,
        MappingProxyType(
            {
                "kind": kind,
                "plugin_id": plugin_id,
                "field": field,
            }
        ),
    )
    return error


def safe_option(token: str) -> str:
    """Identify an unknown option without publishing its value or control text."""
    name = token.split("=", 1)[0]
    return name if re.fullmatch(r"--?[A-Za-z][A-Za-z0-9-]{0,63}", name) else "(unknown option)"


def configuration_source(path: Path | None, role: str = "configuration") -> str:
    # A filename alone can itself contain secrets. Only conventional YAML names
    # are useful identifiers; arbitrary user filenames are described by role.
    if path is not None and re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.ya?ml", path.name):
        return f"{role}:{path.name}"
    return role


def _unwrapped_annotation(annotation: object) -> object:
    origin = get_origin(annotation)
    if origin is Annotated:
        return _unwrapped_annotation(get_args(annotation)[0])
    if origin in {Union, UnionType}:
        alternatives = tuple(value for value in get_args(annotation) if value is not type(None))
        if len(alternatives) == 1:
            return _unwrapped_annotation(alternatives[0])
    return annotation


def _model_owned_field(model: type[BaseModel], location: object) -> str:
    """Follow schema fields, stopping before any user-owned mapping key."""
    names: list[str] = []
    annotation: object = model
    if isinstance(location, (tuple, list)):
        for part in location:
            annotation = _unwrapped_annotation(annotation)
            if isinstance(part, int) and get_origin(annotation) in {list, tuple}:
                annotation = get_args(annotation)[0]
                continue
            if not isinstance(annotation, type) or not issubclass(annotation, BaseModel):
                break
            field = next(
                (field for name, field in annotation.model_fields.items() if part == (field.alias or name)), None
            )
            if field is None:
                break
            names.append(str(part))
            annotation = field.annotation
    return ".".join(names) or "configuration"


def _allowed_keys(model: type[BaseModel], location: object) -> list[str]:
    annotation: object = model
    for part in location[:-1] if isinstance(location, (tuple, list)) else ():
        annotation = _unwrapped_annotation(annotation)
        if get_origin(annotation) in {dict, Mapping}:
            annotation = get_args(annotation)[1]
        elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
            member = next(
                (info for name, info in annotation.model_fields.items() if part == (info.alias or name)), None
            )
            annotation = member.annotation if member is not None else None
        else:
            return []
    annotation = _unwrapped_annotation(annotation)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return sorted(info.alias or name for name, info in annotation.model_fields.items())
    return []


def validation_diagnostic(
    issue: Mapping[str, object], *, source: str | None = None, model: type[BaseModel] | None = None
) -> ConfigurationError:
    if model is None:
        from .configuration.models import AppConfig

        model = AppConfig
    from .configuration.auth_origins import AuthOriginError
    from .configuration.host_groups import HostGroupError

    context = issue.get("ctx")
    origin_error = context.get("error") if isinstance(context, Mapping) else None
    if isinstance(origin_error, HostGroupError):
        location = issue.get("loc", ())
        plugin_id = (
            location[1]
            if isinstance(location, (tuple, list))
            and len(location) > 1
            and location[0] == "plugin_settings"
            and isinstance(location[1], str)
            and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", location[1])
            else None
        )
        return host_group_diagnostic(origin_error, plugin_id=plugin_id, source=source)
    if isinstance(origin_error, AuthOriginError):
        location = issue.get("loc", ())
        origin_details: dict[str, object] = {"field": "auth_access.sites.<site>.origins"}
        if isinstance(location, (tuple, list)) and len(location) > 1 and location[0] == "plugin_settings":
            plugin_id = location[1]
            if isinstance(plugin_id, str) and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", plugin_id):
                origin_details["plugin_id"] = plugin_id
                origin_details["field"] = "plugin_settings." + plugin_id + ".auth_access.sites.<site>.origins"
        if source is not None:
            origin_details["source"] = source
        return configuration_error(str(origin_error), "auth_origins_" + origin_error.kind, **origin_details)
    field = _model_owned_field(model, issue.get("loc", ()))
    kind = str(issue.get("type", ""))
    ctx = issue.get("ctx")
    constraint = ctx if isinstance(ctx, Mapping) else {}
    conditions = {
        "greater_than_equal": ("ge", "must be greater than or equal to"),
        "greater_than": ("gt", "must be greater than"),
        "less_than_equal": ("le", "must be less than or equal to"),
        "less_than": ("lt", "must be less than"),
    }
    if kind in conditions:
        key, text = conditions[kind]
        bound = constraint.get(key)
        expected = f"{text} {bound}" if isinstance(bound, (int, float)) else text
    elif kind == "value_error":
        safe_conditions = {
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
        }
        safe_conditions.update(CONFIGURATION_CONDITIONS)
        safe_conditions.update(
            f"output format cannot contain {token}; use explicit content, chapter, or image tokens instead"
            for token in ("%NUM%", "%TITLE%", "%SUBTITLE%")
        )
        condition = str(constraint.get("error", ""))
        specific = snapshot_for(origin_error) if isinstance(origin_error, BaseException) else None
        if condition not in safe_conditions and specific is not None:
            return classified(
                configuration_error(specific.message, "configuration_value", field=field),
                specific.kind,
                dict(specific.parameters),
                field=field,
                source=source,
            )
        expected = condition if condition in safe_conditions else "does not satisfy the configuration constraints"
    else:
        expected = {
            "int_type": "must be an integer",
            "bool_type": "must be a boolean",
            "string_type": "must be a string",
            "literal_error": "must use a supported choice",
            "dict_type": "must be a mapping",
            "missing": "is required",
            "extra_forbidden": "contains an unsupported field",
        }.get(kind, "does not satisfy the configuration constraints")
    details: dict[str, object] = {"field": field}
    if kind == "extra_forbidden":
        details["allowed_keys"] = _allowed_keys(model, issue.get("loc", ()))
    if source is not None:
        details["source"] = source
    return configuration_error(f"{field} {expected}", "configuration_value", **details)
