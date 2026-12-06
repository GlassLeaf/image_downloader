"""Resolve auth-targets files without converting or rewriting user files."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from ..exceptions import ConfigurationError
from ..storage.path_safety import canonical_path, existing_directory, existing_regular_file
from .document_layers import INCOMPLETE_MARKER, _read, _reject_old_sites, _source_error, site_directories
from .documents import document_error, validate_app_document, validate_document
from .file_origins import compile_selections, runtime_endpoints
from .models import DEFAULT_CONFIG, _valid_plugin_id
from .provenance import _flatten, _merge_layer
from .resolution import ConfigurationLayer, ResolvedApplicationConfig, _materialize_automatic_roots, validate_config
from .runtime_configuration import (
    RuntimeConfiguration,
    apply_runtime_overrides,
    build_runtime_configuration,
    deepcopy_value,
)
from .runtime_documents import (
    FORMAT,
    GUIDE,
    RuntimePluginDocument,
    RuntimeSharedAuthDocument,
    merge_plugin,
    merge_shared,
)
from .runtime_origins import locate_error, resolve_auth_origins


def _clear_named_sources(origins: dict[str, str], prefix: str, entries: Mapping[str, Any]) -> None:
    for name in entries:
        field = prefix + "." + name
        for key in tuple(origins):
            if key == field or key.startswith(field + "."):
                del origins[key]


def _scope(directory: Path, app: Path, role: str, state: dict[str, Any], *, required: bool = False) -> None:
    root, layers, origins, documents = state["root"], state["layers"], state["origins"], state["documents"]
    raw = _read(app, root, role, layers, required=required, documents=documents)
    if raw is not None:
        try:
            checked = dict(raw)
            if role == "app":
                if checked.pop("config_format", None) != FORMAT:
                    raise document_error("config_format", f"config_format: {FORMAT} is required; see {GUIDE}")
            elif "config_format" in checked:
                raise document_error("config_format", "config_format belongs only in the main application file")
            incoming = validate_app_document(checked, main=role == "app", role=role)
        except ConfigurationError as error:
            _source_error(error, app, role)
            raise
        state["data"] = _merge_layer(state["data"], origins, incoming, str(app))
    _plugin_scope(directory, role, state)
    _shared_scope(directory, role, state)


def _plugin_scope(directory: Path, role: str, state: dict[str, Any]) -> None:
    root, layers, origins, documents = state["root"], state["layers"], state["origins"], state["documents"]
    plugin_dir = existing_directory(directory / "plugin-settings", "plugin settings directory")
    paths = (
        (path for path in documents if path.parent == plugin_dir)
        if documents is not None
        else plugin_dir.iterdir()
        if plugin_dir.exists()
        else ()
    )
    for path in sorted(paths):
        if path.suffix != ".yaml":
            continue
        if not _valid_plugin_id(path.stem):
            raise document_error("plugin-settings", "plugin setting filename must be a reverse-DNS ID")
        raw_plugin = _read(path, root, role + "_plugin", layers, required=True, documents=documents)
        assert raw_plugin is not None
        try:
            if {
                "auth_access",
                "auth_host_groups",
                "host_groups",
                "bindings",
                "authentication",
                "endpoints",
            }.intersection(raw_plugin):
                raise document_error(
                    "plugin-settings", f"legacy plugin configuration requires manual migration; see {GUIDE}"
                )
            value = validate_document(RuntimePluginDocument, raw_plugin)
            if role == "site" and {"auth", "credentials"}.intersection(value):
                raise document_error("auth", "authentication and credential sets are not allowed in site layers")
            if role == "app" and (
                any(item is None for item in value.get("credentials", {}).values())
                or any(item is None for item in value.get("auth", {}).get("bindings", {}).values())
                or any(
                    item is None
                    for purpose in ("selection", "connections")
                    for item in value.get(purpose, {}).get("host_groups", {}).values()
                )
            ):
                raise document_error("auth", "named deletion is allowed only in a profile")
        except ConfigurationError as error:
            _source_error(error, path, role)
            raise
        previous = state["plugins"].get(path.stem, {})
        for member, entries in (
            ("credentials", value.get("credentials", {})),
            ("auth.bindings", value.get("auth", {}).get("bindings", {})),
        ):
            _clear_named_sources(origins, f"plugin_settings.{path.stem}.{member}", entries)
        # Track file locations independently of runtime names and grant objects.
        _merge_layer(
            {"plugin_settings": {path.stem: previous}},
            origins,
            {"plugin_settings": {path.stem: value}},
            str(path),
        )
        state["plugins"][path.stem] = merge_plugin(previous, value)


def _shared_scope(directory: Path, role: str, state: dict[str, Any]) -> None:
    root, layers, origins, documents = state["root"], state["layers"], state["origins"], state["documents"]
    auth_path = directory / "auth.yaml"
    raw_auth = _read(auth_path, root, role + "_auth", layers, documents=documents)
    if raw_auth is not None:
        try:
            if "plugins" in raw_auth:
                raise document_error("plugins", f"plugin authentication moved to plugin-settings; see {GUIDE}")
            incoming_auth = validate_document(RuntimeSharedAuthDocument, raw_auth)
            if role == "site" and set(incoming_auth) - {"execution"}:
                raise document_error("auth", "site auth files allow only execution settings")
            if role == "app" and any(
                value is None
                for member in ("targets", "auth_host_groups")
                for value in incoming_auth.get(member, {}).values()
            ):
                raise document_error("targets", "target deletion is allowed only in a profile")
        except ConfigurationError as error:
            _source_error(error, auth_path, role)
            raise
        _clear_named_sources(origins, "targets", incoming_auth.get("targets", {}))
        _merge_layer(state["shared"], origins, incoming_auth, str(auth_path))
        state["shared"] = merge_shared(state["shared"], incoming_auth)
        common = {}
        if "smtp" in incoming_auth:
            common["notification"] = {"email": incoming_auth["smtp"]}
        if "execution" in incoming_auth:
            common["network"] = incoming_auth["execution"]
        state["data"] = _merge_layer(state["data"], origins, common, str(auth_path))


def resolve_runtime_documents(
    path: Path | None,
    profile: str | None,
    site: str | None,
    *,
    require_config: bool,
    runtime_override: Mapping[str, Any] | None,
    source: Literal["defaults", "user", "explicit"] | None,
    documents: Mapping[Path, dict[str, Any]] | None = None,
) -> RuntimeConfiguration:
    bundled = Path(__file__).parents[1] / "app.yaml"
    layers: list[Any] = [ConfigurationLayer("schema_default", None, "applied")]
    baseline = _read(bundled, bundled.parent, "baseline", layers, required=True)
    assert baseline is not None
    data = DEFAULT_CONFIG.model_dump(by_alias=True, warnings=False)
    origins = {".".join(key): "schema default" for key in _flatten(data) if key}
    data = _merge_layer(data, origins, validate_app_document(baseline, main=True, role="app"), str(bundled))
    main = canonical_path(path, "configuration path") if path is not None else None
    root = main.parent if main is not None else bundled.parent
    existing_directory(root, "configuration root", required=require_config and documents is None)
    if documents is None and existing_regular_file(root / INCOMPLETE_MARKER, "migration marker", required=False):
        raise document_error("configuration", "configuration migration is incomplete")
    state: dict[str, Any] = {
        "root": root,
        "layers": layers,
        "origins": origins,
        "documents": documents,
        "data": data,
        "plugins": {},
        "shared": {},
    }
    if main is not None:
        _reject_old_sites(root)
        _scope(root, main, "app", state, required=require_config)
    selected = state["data"]["profile"]["default"] if profile is None else profile
    if not isinstance(selected, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", selected):
        raise document_error("profile.default", "invalid profile name")
    if main is not None:
        directory = root / "profiles" / selected
        _reject_old_sites(directory)
        _scope(
            directory,
            directory / "app.yaml",
            "profile_app",
            state,
            required=profile is not None and selected != state["data"]["profile"]["default"],
        )
        for directory in site_directories(root, selected, site):
            _scope(directory, directory / "app.yaml", "site", state)
    data = state["data"]
    for plugin_id, document in state["plugins"].items():
        setting = {
            key: deepcopy_value(value)
            for key, value in document.items()
            if key not in {"connections", "auth", "credentials"}
        }
        setting.update(deepcopy_value(document.get("connections", {})))
        if "endpoints" in setting:
            setting["endpoints"] = runtime_endpoints(setting["endpoints"])
        setting["auth_access"] = {"host_groups": {}}
        data["plugin_settings"][plugin_id] = setting
    compile_selections(data)
    data["profile"] = {"default": selected}
    data = _materialize_automatic_roots(data, origins)
    # Validate even unused target definitions, without granting them to any plugin.
    for name, target in state["shared"].get("targets", {}).items():
        field = f"targets.{name}.origins"
        try:
            resolve_auth_origins(target["origins"], state["shared"].get("auth_host_groups", {}), field)
        except ConfigurationError as error:
            locate_error(error, origins, field)
            raise
    resolved = ResolvedApplicationConfig(
        validate_config(data),
        main,
        root,
        source or ("defaults" if main is None else "explicit"),
        selected,
        tuple(layers),
        MappingProxyType(dict(sorted(origins.items()))),
    )
    result = build_runtime_configuration(resolved, state["plugins"], state["shared"])
    return apply_runtime_overrides(result, runtime_override) if runtime_override else result
