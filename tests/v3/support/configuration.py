"""Build v2 file fixtures from runtime API values used by unrelated CLI tests."""

from copy import deepcopy
from pathlib import Path

import yaml

from image_downloader.configuration.endpoint_origins import referenced_host_groups
from image_downloader.configuration.models import SiteAuthAccess


def write_config(path: Path, value: dict) -> None:
    app = deepcopy(value)
    auth = {}
    if "auth_refresh_attempts" in app.get("network", {}):
        auth["execution"] = {"auth_refresh_attempts": app["network"].pop("auth_refresh_attempts")}
    email = app.get("notification", {}).get("email", {})
    if "credential_reference" in email:
        auth["smtp"] = {"credential_reference": email.pop("credential_reference")}
    email.pop("username", None)
    email.pop("credential_service", None)
    for plugin_id, settings in app.pop("plugin_settings", {}).items():
        private = {
            key: item for key, item in settings.items() if key in {"enabled", "config", "download_policy", "selection"}
        }
        if "selection" in private:
            selection = private["selection"]
            values = selection.get("origins", ())
            values = (values,) if isinstance(values, str) else values
            used = referenced_host_groups(tuple(values))
            if used:
                selection["host_groups"] = {
                    name: settings.get("host_groups", {})[name]
                    for name in used
                    if name in settings.get("host_groups", {})
                }
            selection["origins"] = [item.replace("${host_groups.", "${selection.host_groups.") for item in values]
        _write(path.parent / "plugin-settings" / (plugin_id + ".yaml"), private)
        policy = {}
        connections = {
            key: item for key, item in settings.items() if key in {"host_groups", "authentication", "endpoints"}
        }
        if connections:
            for endpoint in connections.get("endpoints", {}).values():
                if "origin" in endpoint:
                    source = endpoint["origin"]
                    values = (source,) if isinstance(source, str) else source
                    converted = [item.replace("${host_groups.", "${connections.host_groups.") for item in values]
                    endpoint["origin"] = converted[0] if isinstance(source, str) else converted
            policy["connections"] = connections
        access = settings.get("auth_access", {})
        if "mode" in access:
            policy["defaults"] = {
                "session": {"persistence": "ephemeral" if access["mode"] == "anonymous" else "persistent"}
            }
        if access.get("sites"):
            policy["auth_host_groups"] = deepcopy(access.get("host_groups", settings.get("host_groups", {})))
            policy["bindings"] = {}
            for name, raw in access["sites"].items():
                binding = SiteAuthAccess.model_validate(raw)
                data = {
                    "origins": [item.replace("${host_groups.", "${auth_host_groups.") for item in binding.origins],
                    "credentials": dict(binding.secrets),
                    "credential_access": "allow" if binding.provides_credentials else "deny",
                    "login": binding.login_policy,
                }
                if "mode" in raw:
                    data["session"] = {"persistence": "ephemeral" if binding.mode == "anonymous" else "persistent"}
                policy["bindings"][name] = data
        if policy:
            auth.setdefault("plugins", {})[plugin_id] = policy
    _write(path, {"config_version": 2, "site_plugins": {"order": []}, **app})
    if auth:
        _write(path.with_name("auth.yaml"), auth)


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def write_runtime_config(path: Path, value: dict) -> None:
    """Build auth-targets CLI fixtures from test-owned runtime API values."""
    app = deepcopy(value)
    shared = {}
    if "auth_refresh_attempts" in app.get("network", {}):
        shared["execution"] = {"auth_refresh_attempts": app["network"].pop("auth_refresh_attempts")}
    email = app.get("notification", {}).get("email", {})
    if "credential_reference" in email:
        shared["smtp"] = {"credential_reference": email.pop("credential_reference")}
    email.pop("username", None)
    email.pop("credential_service", None)
    for plugin_id, settings in app.pop("plugin_settings", {}).items():
        private = {
            key: item for key, item in settings.items() if key in {"enabled", "config", "download_policy", "selection"}
        }
        if "selection" in private:
            selection = private["selection"]
            values = selection.get("origins", ())
            values = (values,) if isinstance(values, str) else values
            used = referenced_host_groups(tuple(values))
            if used:
                selection["host_groups"] = {
                    name: settings.get("host_groups", {})[name]
                    for name in used
                    if name in settings.get("host_groups", {})
                }
            selection["origins"] = [item.replace("${host_groups.", "${selection.host_groups.") for item in values]
        connections = {
            key: item for key, item in settings.items() if key in {"host_groups", "authentication", "endpoints"}
        }
        for endpoint in connections.get("endpoints", {}).values():
            if "origin" in endpoint:
                source = endpoint["origin"]
                values = (source,) if isinstance(source, str) else source
                converted = [item.replace("${host_groups.", "${connections.host_groups.") for item in values]
                endpoint["origin"] = converted[0] if isinstance(source, str) else converted
        if connections:
            private["connections"] = connections
        _runtime_auth(private, settings, shared)
        _write(path.parent / "plugin-settings" / (plugin_id + ".yaml"), private)
    _write(path, {"config_version": 2, "config_format": "auth-targets", "site_plugins": {"order": []}, **app})
    if shared:
        _write(path.with_name("auth.yaml"), shared)


def _runtime_auth(private, settings, shared):
    access = settings.get("auth_access", {})
    auth = {}
    if "mode" in access:
        auth["defaults"] = {"session": {"persistence": "ephemeral" if access["mode"] == "anonymous" else "persistent"}}
    groups = access.get("host_groups", settings.get("host_groups", {}))
    for name, raw in access.get("sites", {}).items():
        binding = SiteAuthAccess.model_validate(raw)
        origins = []
        for expression in binding.origins:
            for variable in referenced_host_groups((expression,)):
                shared.setdefault("auth_host_groups", {})[variable] = deepcopy(groups[variable])
            origins.append(expression.replace("${host_groups.", "${auth_host_groups."))
        item = {
            "origins": origins,
            "access": {
                "credential_access": "allow" if binding.provides_credentials else "deny",
                "login": binding.login_policy,
                "auth_use": "allow",
            },
        }
        if binding.secrets:
            private.setdefault("credentials", {})[name] = dict(binding.secrets)
            item["credentials"] = name
        if "mode" in raw:
            item["session"] = {"persistence": "ephemeral" if binding.mode == "anonymous" else "persistent"}
        auth.setdefault("bindings", {})[name] = item
    if auth:
        private["auth"] = auth


def runtime_configuration_fixture(config, root, *_unused):
    from dataclasses import replace

    from image_downloader.config import load_runtime_configuration

    return replace(
        load_runtime_configuration(None),
        config=config,
        config_root=root,
        source=_unused[-1] if _unused and _unused[-1] in {"defaults", "user", "explicit"} else "explicit",
    )


def runtime_configuration_mock(function):
    def wrapped(*args, **kwargs):
        value = function(*args, **kwargs)
        return runtime_configuration_fixture(*value)

    return wrapped


def cookie_configuration_fixture(config, root):
    from dataclasses import replace

    from image_downloader import SiteAuthAccess
    from image_downloader.configuration.runtime_configuration import RuntimeBinding

    return replace(
        runtime_configuration_fixture(config, root),
        bindings={
            "com.example.gallery": {
                "main": RuntimeBinding("main", SiteAuthAccess(origins=("https://example.test",)), "allow")
            }
        },
    )
