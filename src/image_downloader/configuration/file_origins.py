"""Purpose-qualified origin expressions for user files, separate from API inputs."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal

from ..diagnostics import configuration_error
from .endpoint_origins import expand_origins, validate_origin
from .host_groups import HOST_GROUP_NAME, normalize_host_groups

HostPurpose = Literal["selection", "connection", "auth"]
PREFIXES: Mapping[HostPurpose, str] = {
    "selection": "selection.host_groups.",
    "connection": "connections.host_groups.",
    "auth": "auth_host_groups.",
}
MIGRATION_GUIDE = "docs/v3/how-to/plugin-configuration-migration.md"
_TOKEN = re.compile(r"\$\{([^{}]+)\}")


def runtime_origin(value: str, purpose: HostPurpose) -> str:
    """Translate an explicitly scoped file expression without evaluating its values."""
    prefix = PREFIXES[purpose]

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name == "host_groups" or name.startswith("host_groups."):
            raise configuration_error(
                f"unqualified host_groups references require manual migration; see {MIGRATION_GUIDE}",
                "configuration_namespace_migration",
                field="origins",
            )
        if name.startswith(prefix) and HOST_GROUP_NAME.fullmatch(name[len(prefix) :]):
            return "${host_groups." + name[len(prefix) :] + "}"
        if purpose == "connection" and name.startswith(("config.", "operation.")):
            return match.group(0)
        raise configuration_error(
            f"origin variables must use {prefix}<name>"
            + (", config.*, or operation.*" if purpose == "connection" else ""),
            "configuration_origin_namespace",
            field="origins",
        )

    return _TOKEN.sub(replace, value)


def file_origins(value: object, purpose: HostPurpose) -> tuple[str, ...]:
    values = (value,) if isinstance(value, str) else value
    if not isinstance(values, (list, tuple)) or any(not isinstance(item, str) for item in values):
        raise ValueError("origins must contain HTTP(S) origins")
    result: list[str] = []
    for item in values:
        translated = runtime_origin(item, purpose)
        if purpose == "auth":
            from .auth_origins import validate_auth_origin

            checked = validate_auth_origin(translated)
        else:
            checked = validate_origin(translated)
        result.append(item if _TOKEN.search(item) else checked)
    if purpose == "auth" and not result:
        raise ValueError("authentication origins must not be empty")
    return tuple(dict.fromkeys(result))


def runtime_endpoints(endpoints: Mapping[str, Any]) -> dict[str, Any]:
    result = {}
    for name, endpoint in endpoints.items():
        if not isinstance(endpoint, Mapping) or "origin" not in endpoint:
            result[name] = endpoint
            continue
        value = endpoint["origin"]
        file_origins(value, "connection")
        values = (value,) if isinstance(value, str) else value
        translated = tuple(runtime_origin(item, "connection") for item in values)
        result[name] = {**endpoint, "origin": translated[0] if isinstance(value, str) else translated}
    return result


def compile_selections(data: dict[str, Any]) -> None:
    """Consume file-only selection groups after all scopes have been merged."""
    for plugin_id, setting in data.get("plugin_settings", {}).items():
        selection = setting.get("selection")
        if not isinstance(selection, dict):
            continue
        groups = normalize_host_groups(selection.pop("host_groups", {}))
        if "origins" not in selection:
            continue
        try:
            values = tuple(runtime_origin(item, "selection") for item in selection["origins"])
            selection["origins"] = expand_origins(values, {}, None, host_groups=groups)
        except ValueError as exc:
            from ..diagnostics import validation_diagnostic
            from .host_groups import HostGroupError
            from .models import PluginSelection

            if isinstance(exc, HostGroupError):
                field = f"plugin_settings.{plugin_id}.selection.host_groups"
                error = configuration_error(
                    str(exc),
                    "host_groups_" + exc.kind,
                    field=field + ("." + exc.group if exc.group else ""),
                    plugin_id=plugin_id,
                    reference_field=f"plugin_settings.{plugin_id}.selection.origins",
                )
            else:
                error = validation_diagnostic(
                    {"type": "value_error", "loc": ("origins",), "ctx": {"error": exc}}, model=PluginSelection
                )
            error._core_configuration_path = ("plugin_settings", plugin_id, "selection", "origins")
            raise error from exc


def referenced_groups(origins: object, purpose: HostPurpose) -> set[str]:
    values = (origins,) if isinstance(origins, str) else origins
    if not isinstance(values, (list, tuple)):
        return set()
    prefix = PREFIXES[purpose]
    return {
        match.group(1)[len(prefix) :]
        for value in values
        if isinstance(value, str)
        for match in _TOKEN.finditer(value)
        if match.group(1).startswith(prefix)
    }
