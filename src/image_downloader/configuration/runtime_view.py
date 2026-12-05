"""Static, credential-redacted explanation of shared authentication definitions."""

from __future__ import annotations

from typing import Any

from .auth_origins import expand_auth_origins
from .file_origins import referenced_groups, runtime_origin
from .host_groups import normalize_host_groups
from .runtime_configuration import RuntimeConfiguration


def shared_authentication_view(configuration: RuntimeConfiguration) -> dict[str, Any]:
    targets = configuration.shared_auth.get("targets", {})
    groups = normalize_host_groups(configuration.shared_auth.get("auth_host_groups", {}))
    users: dict[str, list[dict[str, str]]] = {}
    referenced: dict[str, list[str]] = {name: [] for name in groups}
    for name, target in targets.items():
        for variable in referenced_groups(target["origins"], "auth"):
            referenced.setdefault(variable, []).append(f"targets.{name}.origins")
    for plugin_id, document in configuration.plugin_documents.items():
        for name, binding in document.get("auth", {}).get("bindings", {}).items():
            if "target" in binding:
                users.setdefault(binding["target"], []).append({"plugin_id": plugin_id, "binding": name})
            else:
                for variable in referenced_groups(binding.get("origins", ()), "auth"):
                    referenced.setdefault(variable, []).append(
                        f"plugin_settings.{plugin_id}.auth.bindings.{name}.origins"
                    )
    return {
        "targets": {
            name: {
                "origins": list(target["origins"]),
                "resolved_origins": list(
                    expand_auth_origins(tuple(runtime_origin(item, "auth") for item in target["origins"]), groups)
                ),
                "source": configuration.origins.get(f"targets.{name}.origins", "schema default"),
                "users": users.get(name, []),
                "unused": not users.get(name),
            }
            for name, target in targets.items()
        },
        "auth_host_groups": {
            name: {
                "values": list(values),
                "source": configuration.origins.get(f"auth_host_groups.{name}", "schema default"),
                "referenced_by": referenced[name],
                "unused": not referenced[name],
            }
            for name, values in groups.items()
        },
        "unused_credential_sets": [
            {"plugin_id": plugin_id, "credential_set": name}
            for plugin_id, document in configuration.plugin_documents.items()
            for name in document.get("credentials", {})
            if not any(
                binding.get("credentials") == name for binding in document.get("auth", {}).get("bindings", {}).values()
            )
        ],
    }
