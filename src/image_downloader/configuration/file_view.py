"""Private provenance for file-only namespaces, without changing public models."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, cast

from ..immutable import freeze_json, thaw_json
from .endpoint_origins import referenced_host_groups
from .file_origins import PREFIXES, HostPurpose, referenced_groups
from .models import AppConfig, PluginConnections
from .resolution import ResolvedApplicationConfig

if TYPE_CHECKING:
    from .runtime_configuration import RuntimeConfiguration


def configuration_view(resolved: ResolvedApplicationConfig | RuntimeConfiguration) -> Mapping[str, Any]:
    if not isinstance(resolved, ResolvedApplicationConfig):
        return resolved.file_configuration
    return cast(Mapping[str, Any], getattr(resolved, "_file_configuration", {}))


def diagnosed_view(
    resolved: ResolvedApplicationConfig | RuntimeConfiguration, connections: Mapping[str, PluginConnections]
) -> dict[str, Any]:
    """Complete endpoint usage only after static author declarations were composed."""
    view = cast(dict[str, Any], thaw_json(configuration_view(resolved)))
    for plugin_id, connection in connections.items():
        if plugin_id not in view:
            continue
        for name, variable in view[plugin_id]["connection"]["variables"].items():
            variable["referenced_by"] = sorted(
                f"endpoints.{key}.origin"
                for key, endpoint in connection.endpoints.items()
                if name in referenced_host_groups(endpoint.origin)
            )
            variable["usage_complete"] = True
    return view


def unused_variables(view: Mapping[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "kind": "unused_host_group",
            "plugin_id": plugin_id,
            "field": item["namespace"] + "." + name,
            "message": "host group is not referenced in its purpose namespace",
        }
        for plugin_id, purposes in view.items()
        for item in purposes.values()
        if item.get("scope") != "shared"
        for name, variable in item.get("variables", {}).items()
        if variable["usage_complete"] and not variable["referenced_by"]
    ]


def build_view(
    selections: Mapping[str, Any], auth: Mapping[str, Any], config: AppConfig, origins: Mapping[str, str]
) -> Mapping[str, Any]:
    result: dict[str, Any] = {}
    for plugin_id, setting in config.plugin_settings.items():
        selection = selections.get(plugin_id, {})
        policy = auth.get("plugins", {}).get(plugin_id, {})
        connection = policy.get("connections", {})
        result[plugin_id] = {
            "selection": _purpose_view(
                "selection",
                selection.get("host_groups", {}),
                {"selection.origins": selection.get("origins", ())},
                plugin_id,
                origins,
            ),
            "connection": _purpose_view(
                "connection",
                connection.get("host_groups", {}),
                {
                    f"endpoints.{name}.origin": value.get("origin", ())
                    for name, value in connection.get("endpoints", {}).items()
                },
                plugin_id,
                origins,
            ),
            "auth": _purpose_view(
                "auth",
                policy.get("auth_host_groups", {}),
                {
                    f"bindings.{name}.origins": value.get("origins", ())
                    for name, value in policy.get("bindings", {}).items()
                    if value is not None
                },
                plugin_id,
                origins,
            ),
        }
        result[plugin_id]["selection"]["resolved_origins"] = list(setting.selection.origins)
    return cast(Mapping[str, Any], freeze_json(result))


def _purpose_view(
    purpose: HostPurpose,
    groups: Mapping[str, Any],
    expressions: Mapping[str, Any],
    plugin_id: str,
    origins: Mapping[str, str],
) -> dict[str, Any]:
    runtime_prefix = {
        "selection": f"plugin_settings.{plugin_id}.selection.host_groups.",
        "connection": f"plugin_settings.{plugin_id}.host_groups.",
        "auth": f"plugin_settings.{plugin_id}.auth_access.host_groups.",
    }[purpose]
    expression_prefix = f"plugin_settings.{plugin_id}."

    def expression_field(field: str) -> str:
        return expression_prefix + (
            "auth_access.sites." + field.removeprefix("bindings.") if purpose == "auth" else field
        )

    return {
        "namespace": PREFIXES[purpose].rstrip("."),
        "expressions": dict(expressions),
        "expression_sources": {field: origins.get(expression_field(field), "schema default") for field in expressions},
        "variables": {
            name: {
                "values": list(values),
                "source": origins.get(runtime_prefix + name, "schema default"),
                "referenced_by": sorted(
                    field for field, value in expressions.items() if name in referenced_groups(value, purpose)
                ),
                "usage_complete": purpose != "connection",
            }
            for name, values in groups.items()
        },
    }
