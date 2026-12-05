"""Shared runtime validation, YAML reading and provenance value types."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import yaml
from pydantic import ValidationError

from image_downloader.configuration.merging import deep_merge
from image_downloader.configuration.normalization import (
    _LayerCleanup,
    _sanitize_user_layer,
)

from .._diagnostic import classified
from ..diagnostics import Diagnostic, configuration_error, configuration_source, diagnostic_for, validation_diagnostic
from ..exceptions import ConfigurationError
from ..storage.path_safety import existing_directory, existing_regular_file
from .hosts import normalize_host, registrable_domain, site_file_name
from .models import DEFAULT_CONFIG, AppConfig
from .paths import default_data_root, default_plugin_root
from .plugin_layers import partial_plugin_layer
from .yaml_input import DuplicateYamlKeyError, safe_load_unique

LayerStatus = Literal["applied", "missing", "not_applicable"]


@dataclass(frozen=True)
class ConfigurationLayer:
    """One candidate configuration layer considered by the resolver."""

    role: str
    path: Path | None
    status: LayerStatus


@dataclass(frozen=True)
class ResolvedApplicationConfig:
    """An effective configuration plus the facts needed to explain it."""

    config: AppConfig
    main_config_path: Path | None
    config_root: Path
    source: Literal["defaults", "user", "explicit"]
    selected_profile: str
    layers: tuple[ConfigurationLayer, ...]
    origins: Mapping[str, str]

    @property
    def main_config_kind(self) -> Literal["package_defaults", "fixed_user", "explicit"]:
        """Classify main-config selection independently from its filesystem path."""
        kinds: Mapping[str, Literal["package_defaults", "fixed_user", "explicit"]] = {
            "defaults": "package_defaults",
            "user": "fixed_user",
            "explicit": "explicit",
        }
        return kinds[self.source]


def validate_config(value: Mapping[str, Any] | AppConfig) -> AppConfig:
    if isinstance(value, AppConfig):
        return value
    try:
        return AppConfig.model_validate(value)
    except ValidationError as exc:
        issue = exc.errors()[0]
        raise validation_diagnostic(issue, model=AppConfig) from exc


def _read_yaml_document(resolved: Path, original: Path) -> tuple[dict[str, Any], bytes]:
    try:
        source = resolved.read_bytes()
        decoded = safe_load_unique(source.decode("utf-8"))
        result = {} if decoded is None else decoded
    except DuplicateYamlKeyError as exc:
        raise classified(
            configuration_error(
                "configuration YAML contains a duplicate explicit key",
                "configuration_duplicate_key",
                source=configuration_source(original),
                line=exc.problem_mark.line + 1,
                column=exc.problem_mark.column + 1,
            ),
            "core_configuration_yaml_contains_a_duplicate_explicit_key_cb9aa175",
            {},
            source=configuration_source(original),
            line=exc.problem_mark.line + 1,
            column=exc.problem_mark.column + 1,
        ) from exc
    except yaml.YAMLError as exc:
        details: dict[str, object] = {"source": configuration_source(original)}
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            details.update(line=mark.line + 1, column=mark.column + 1)
        raise classified(
            configuration_error("configuration YAML syntax is invalid", "configuration_syntax", **details),
            "core_configuration_yaml_syntax_is_invalid_6ea84bea",
            {},
        ) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise classified(
            configuration_error(
                "configuration file cannot be read as UTF-8",
                "configuration_read",
                source=configuration_source(original),
            ),
            "core_configuration_file_cannot_be_read_as_utf_8_095c1b97",
            {},
            source=configuration_source(original),
        ) from exc
    if not isinstance(result, dict):
        raise classified(
            configuration_error(
                "configuration root must be a mapping",
                "configuration_value",
                field="configuration",
                source=configuration_source(original),
            ),
            "core_configuration_root_must_be_a_mapping_4504f713",
            {},
            field="configuration",
            source=configuration_source(original),
        )
    return result, source


def _read_yaml(resolved: Path, original: Path) -> dict[str, Any]:
    return _read_yaml_document(resolved, original)[0]


def _resolved_yaml_path(path: Path, *, required: bool, config_root: Path | None) -> Path | None:
    try:
        resolved = existing_regular_file(path, "configuration file", required=False)
    except ConfigurationError as exc:
        exc._core_diagnostic = diagnostic_for(
            classified(
                configuration_error(
                    "configuration file requires an absolute safe regular file path",
                    "configuration_read",
                    source=configuration_source(path),
                ),
                "core_configuration_file_requires_an_absolute_safe_regular_fi_c5a6b0a3",
                {},
                source=configuration_source(path),
            )
        )
        raise
    if resolved is None and required:
        raise classified(
            configuration_error(
                "configuration file not found", "configuration_missing", source=configuration_source(path)
            ),
            "core_configuration_file_not_found_5fbfa006",
            {},
            source=configuration_source(path),
        )
    if resolved is None:
        return None
    if config_root is not None:
        root = existing_directory(config_root, "configuration root", required=True)
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise classified(
                ConfigurationError(f"configuration file escapes configuration root: {path}"),
                "core_configuration_file_escapes_configuration_root_732fbc3a",
                {},
                phase="configuration",
            ) from exc
    return resolved


def load_yaml(path: Path, *, required: bool = False, config_root: Path | None = None) -> dict[str, Any]:
    """Load an optional YAML layer without following untrusted path redirects."""
    resolved = _resolved_yaml_path(path, required=required, config_root=config_root)
    return {} if resolved is None else _read_yaml(resolved, path)


def _site_layers(root: Path, profile: str, host: str | None) -> tuple[Path, ...]:
    layers: list[Path] = [root / "sites" / "global.yaml", root / "profiles" / profile / "sites" / "global.yaml"]
    if not host:
        return tuple(layers)
    normalized, is_ip = normalize_host(host)
    if is_ip:
        names: tuple[str, ...] = (normalized,)
    else:
        labels, parent = normalized.split("."), registrable_domain(normalized)
        start = len(labels) - len(parent.split("."))
        names = tuple(".".join(labels[index:]) for index in range(start, -1, -1))
    for name in names:
        filename = site_file_name(name)
        layers.extend((root / "sites" / filename, root / "profiles" / profile / "sites" / filename))
    return tuple(layers)


def _validate_layer_role(raw: Mapping[str, Any], path: Path, role: str) -> None:
    if role not in {"app", "baseline"} and "profile" in raw:
        raise classified(
            configuration_error(
                "profile is only allowed in the main app.yaml",
                "configuration_layer",
                field="profile",
                source=configuration_source(path, role),
            ),
            "core_profile_is_only_allowed_in_the_main_app_yaml_8afbc8bc",
            {},
            field="profile",
            source=configuration_source(path, role),
        )
    if role in {"profile_app", "site"}:
        forbidden_keys = {"storage", "plugins"}
        if role == "site":
            forbidden_keys.add("security")
        forbidden = sorted(forbidden_keys.intersection(raw))
        if forbidden:
            raise classified(
                configuration_error(
                    f"bootstrap settings ({', '.join(forbidden)}) are not allowed in this configuration layer",
                    "configuration_layer",
                    field=", ".join(forbidden),
                    source=configuration_source(path, role),
                ),
                "core_bootstrap_settings_are_not_allowed_in_this_configuratio_3672e42c",
                {},
                field=", ".join(forbidden),
                source=configuration_source(path, role),
            )


def _validate_layer_values(raw: Mapping[str, Any], path: Path, role: str) -> None:
    _validate_layer_role(raw, path, role)
    if role == "runtime":
        from .documents import validate_partial_runtime

        try:
            validate_partial_runtime(partial_plugin_layer(raw))
        except ConfigurationError as error:
            diagnostic = diagnostic_for(error)
            if diagnostic is not None:
                details = dict(diagnostic.details)
                details["source"] = configuration_source(path, role)
                error._core_diagnostic = Diagnostic(diagnostic.message, MappingProxyType(details))
            raise
        return
    try:
        AppConfig.model_validate(
            deep_merge(DEFAULT_CONFIG.model_dump(by_alias=True, warnings=False), partial_plugin_layer(raw))
        )
    except ValidationError as exc:
        issue = exc.errors()[0]
        converted = validation_diagnostic(issue, source=configuration_source(path, role), model=AppConfig)
        converted.args = (f"invalid configuration in {role} layer {configuration_source(path)}: {converted}",)
        raise converted from exc


def _reject_profile_override(override: Mapping[str, Any], source: str) -> None:
    """Keep profile selection ahead of every profile-dependent configuration layer."""
    settings = override.get("plugin_settings", {})
    if "site_plugins" in override or (
        isinstance(settings, Mapping)
        and any(isinstance(value, Mapping) and "selection" in value for value in settings.values())
    ):
        raise ConfigurationError("site plugin routing must be configured in user files, not operation overrides")
    if "profile" in override:
        raise classified(
            ConfigurationError(
                f"profile cannot be overridden by {source}; select it with main app.yaml "
                "or load_application_config(profile=...)"
            ),
            "core_profile_cannot_be_overridden_by_select_it_with_main_app_af9a0399",
            {},
            phase="configuration",
        )


def _reject_selection_host_overrides(config: Mapping[str, Any], override: Mapping[str, Any]) -> None:
    """Keep origin-template dependencies as stable as the selection declaration."""
    from .endpoint_origins import referenced_host_groups

    settings, incoming = config.get("plugin_settings", {}), override.get("plugin_settings", {})
    if not isinstance(incoming, Mapping):
        return
    for plugin_id, values in incoming.items():
        if not isinstance(values, Mapping) or not isinstance(values.get("host_groups"), Mapping):
            continue
        origins = settings.get(plugin_id, {}).get("selection", {}).get("origins", ())
        references = referenced_host_groups(origins if isinstance(origins, str) else tuple(origins))
        if references.intersection(values["host_groups"]):
            raise ConfigurationError("site plugin routing host groups must be configured in user files")


def _read_layer(
    path: Path,
    *,
    role: str,
    config_root: Path | None,
    cleanups: list[_LayerCleanup] | None = None,
    locations: dict[str, tuple[str, bytes]] | None = None,
    required: bool = False,
) -> tuple[dict[str, Any], ConfigurationLayer]:
    source: bytes | None = None
    try:
        resolved = _resolved_yaml_path(path, required=required, config_root=config_root)
        if resolved is None:
            return {}, ConfigurationLayer(role, path, "missing")
        raw, source = _read_yaml_document(resolved, path)
        if locations is not None:
            locations[str(resolved)] = (configuration_source(path, role), source)
        if role in {"app", "profile_app", "site"}:
            raw, removals = _sanitize_user_layer(raw)
            if cleanups is not None and removals:
                cleanups.append(_LayerCleanup(resolved, source, removals))
        _validate_layer_values(raw, path, role)
        return raw, ConfigurationLayer(role, resolved, "applied")
    except ConfigurationError as exc:
        diagnostic = diagnostic_for(exc)
        if diagnostic is not None:
            details = dict(diagnostic.details)
            details["source"] = configuration_source(path, role)
            field = details.get("field")
            if source is not None and isinstance(field, str):
                details.update(_field_mark(source, field))
            exc._core_diagnostic = Diagnostic(diagnostic.message, MappingProxyType(details))
        raise


def _field_mark(source: bytes, field: str) -> dict[str, int]:
    """Retain a field's location, never its value or YAML excerpt."""
    node = yaml.compose(source.decode("utf-8"))
    while field and isinstance(node, yaml.MappingNode):
        matches = [
            (key.value, value) for key, value in node.value if field == key.value or field.startswith(key.value + ".")
        ]
        if not matches:
            break
        name, node = max(matches, key=lambda pair: len(pair[0]))
        field = field[len(name) :].lstrip(".")
    if node is None:
        return {}
    return {"line": node.start_mark.line + 1, "column": node.start_mark.column + 1}


def _locate_effective_error(
    error: ConfigurationError, origins: Mapping[str, str], locations: Mapping[str, tuple[str, bytes]]
) -> None:
    """Locate merged-policy failures using retained input, without exposing mapping keys."""
    diagnostic = diagnostic_for(error)
    if diagnostic is None:
        return
    details = dict(diagnostic.details)
    fields = [details.get("field")]
    path = getattr(error, "_core_configuration_path", ())
    if isinstance(path, tuple) and all(isinstance(part, str) for part in path):
        fields.append(".".join(path))
    for field in fields:
        if not isinstance(field, str):
            continue
        location = locations.get(origins.get(field, ""))
        if location is not None:
            label, source = location
            details.update(source=label, **_field_mark(source, field))
            error._core_diagnostic = Diagnostic(diagnostic.message, MappingProxyType(details))
            return


def _materialize_automatic_roots(data: dict[str, Any], origins: dict[str, str]) -> dict[str, Any]:
    storage = dict(data["storage"])
    plugins = dict(data["plugins"])
    if storage["data_root"] is None:
        storage["data_root"] = str(default_data_root())
        origins["storage.data_root"] = "platform default (automatic data root)"
    if plugins["root"] is None:
        plugins["root"] = str(default_plugin_root())
        origins["plugins.root"] = "platform default (automatic plugin root)"
    data["storage"] = storage
    data["plugins"] = plugins
    return data


def _validate_effective_auth_access(config: AppConfig) -> AppConfig:
    from ..credentials.access import compile_auth_access
    from ..diagnostics import host_group_diagnostic
    from .endpoint_origins import expand_origins, referenced_host_groups
    from .host_groups import HostGroupError, resolve_host_group

    for plugin_id, setting in config.plugin_settings.items():
        compile_auth_access(plugin_id, setting.auth_access, setting.host_groups)
        for endpoint_name, endpoint in setting.endpoints.items():
            origins = endpoint.get("origin", ())
            if not isinstance(origins, (str, list, tuple)):
                continue
            try:
                for group in referenced_host_groups(origins if isinstance(origins, str) else tuple(origins)):
                    resolve_host_group(group, setting.host_groups)
                expand_origins(
                    origins if isinstance(origins, str) else tuple(origins),
                    setting.config,
                    None,
                    host_groups=setting.host_groups,
                )
            except HostGroupError as exc:
                error = host_group_diagnostic(exc, plugin_id=plugin_id, reference_field="endpoints.<endpoint>.origin")
                error._core_configuration_path = ("plugin_settings", plugin_id, "endpoints", endpoint_name, "origin")
                raise error from exc
            except ValueError:
                # Author config and operation variables may not yet be available.
                # Their final expansion is validated before opening a session.
                pass
    return config


def apply_overrides(config: AppConfig, override: Mapping[str, Any]) -> AppConfig:
    _reject_profile_override(override, "apply_overrides()")
    _validate_layer_values(override, Path("<runtime override>"), "runtime")
    base = config.model_dump(by_alias=True, warnings=False)
    # Pydantic's Python serializer preserves models inside immutable mappings.
    # Merge their explicit fields so a partial override retains existing sites
    # and does not turn inherited site defaults into explicit permissions.
    base["plugin_settings"] = {
        plugin_id: setting.model_dump(exclude_unset=True, warnings=False)
        for plugin_id, setting in config.plugin_settings.items()
    }
    _reject_selection_host_overrides(base, override)
    return _validate_effective_auth_access(validate_config(deep_merge(base, override)))
