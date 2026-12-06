"""CLI configuration preparation and root setup."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml

from .._diagnostic import classified, current_notices, notice
from ..configuration.models import AppConfig
from ..configuration.paths import default_user_config_path, resolve_paths
from ..configuration.paths import plugin_root as configured_plugin_root
from ..configuration.runtime_configuration import RuntimeConfiguration
from ..configuration.runtime_loading import load_runtime_configuration
from ..diagnostics import argument_error, configuration_error, configuration_source
from ..exceptions import ConfigurationError
from ..storage.path_safety import canonical_path, existing_directory, existing_regular_file
from .context import execution_context
from .prepared import ConfigurationArguments, DoctorArguments, SiteArguments


def _bundled_config_path() -> Path:
    return Path(__file__).parents[1] / "app.yaml"


def _user_config_path() -> Path:
    return execution_context().user_config or default_user_config_path()


def _user_config_payload(data_root: Path | None = None, plugins_root: Path | None = None) -> dict[str, object]:
    """Persist only values explicitly chosen by the user, never a stale default snapshot."""
    payload: dict[str, object] = {"config_version": 2}
    if data_root is not None:
        payload["storage"] = {"data_root": str(data_root.resolve())}
    if plugins_root is not None:
        payload["plugins"] = {"root": str(plugins_root.resolve())}
    return payload


def _user_config_yaml(data_root: Path | None = None, plugins_root: Path | None = None) -> str:
    template = Path(__file__).parents[1] / "config-template.yaml"
    try:
        header = template.read_text(encoding="utf-8")
    except OSError as exc:
        raise classified(
            ConfigurationError(f"could not read configuration template: {template}"),
            "core_could_not_read_configuration_template_56f1544c",
            {},
            phase="command_initialization",
        ) from exc
    values = _user_config_payload(data_root, plugins_root)
    values.pop("config_version")  # The distributable template already declares its required format.
    payload = yaml.safe_dump(values, allow_unicode=True, sort_keys=False) if values else ""
    return header + str(payload)


def _initial_user_config_yaml(config: AppConfig) -> str:
    """First-run persistence has the same sparse form as explicit init."""
    return _user_config_yaml()


def _write_new_user_config(destination: Path, content: str) -> None:
    destination = canonical_path(destination, "configuration path")
    if existing_regular_file(destination, "configuration file", required=False) is not None:
        raise classified(
            ConfigurationError(f"configuration file already exists: {destination}"),
            "core_configuration_file_already_exists_b760eab4",
            {},
            phase="command_initialization",
        )
    existing_directory(destination.parent, "configuration root")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(content)
    except FileExistsError as exc:
        raise classified(
            ConfigurationError(f"configuration file already exists: {destination}"),
            "core_configuration_file_already_exists_b760eab4",
            {},
            phase="command_initialization",
        ) from exc


def _write_user_config(destination: Path, data_root: Path | None, plugins_root: Path | None) -> None:
    """Write the explicit sparse-template form used by ``config init``."""
    _write_new_user_config(destination, _user_config_yaml(data_root, plugins_root))


def _write_initial_user_config(destination: Path, config: AppConfig) -> None:
    _write_new_user_config(destination, _initial_user_config_yaml(config))


def _persist_initial_user_config(source: str) -> None:
    """Persist a sparse template before a state-changing first run.

    The template deliberately excludes every command-line override. A
    concurrent first run may win the create race; its regular file is retained
    without treating that as a failure.  Persistence is advisory once the
    operation's roots have been resolved.
    """
    if source != "defaults":
        return
    destination = _user_config_path()
    try:
        if existing_regular_file(destination, "configuration file", required=False) is not None:
            return
        snapshot = load_runtime_configuration(None, source="defaults").config
        if snapshot.storage.data_root is None or snapshot.plugins.root is None:
            raise classified(
                ConfigurationError("effective configuration has no absolute storage or plugin root"),
                "core_effective_configuration_has_no_absolute_storage_or_plug_9b64dc7d",
                {},
                phase="command_initialization",
            )
        _write_initial_user_config(destination, snapshot)
    except (ConfigurationError, OSError) as exc:
        # Opening with ``x`` is intentionally race-safe.  If another process
        # won after the check above, preserve its configuration.
        try:
            if existing_regular_file(destination, "configuration file", required=False) is not None:
                return
        except ConfigurationError:
            pass
        if not notice(exc, "configuration_persistence"):
            print("warning: could not create initial user configuration", file=sys.stderr)
    else:
        print(f"Created user configuration: {destination}", file=sys.stderr)


def _plugin_root(args: ConfigurationArguments, config: AppConfig) -> Path:
    root = args.plugin_root if args.plugin_root is not None else configured_plugin_root(config)
    return existing_directory(root, "--plugin-root" if args.plugin_root is not None else "plugins.root")


def _output_root(args: ConfigurationArguments) -> Path | None:
    """Return the download-only output root requested for this invocation."""
    output_dir = getattr(args, "output_dir", None)
    if output_dir is None:
        return None
    return existing_directory(output_dir, "--output-dir")


def _bootstrap_override(args: ConfigurationArguments) -> Mapping[str, object]:
    patch: dict[str, object] = {}
    if args.data_root is not None:
        patch["storage"] = {"data_root": str(existing_directory(args.data_root, "--data-root"))}
    if args.plugin_root is not None:
        patch["plugins"] = {"root": str(existing_directory(args.plugin_root, "--plugin-root"))}
    return patch


def _plugin_option_overrides(
    args: argparse.Namespace,
    attribute: str,
    data_field: str,
    *,
    replace_entries: bool = False,
) -> dict[str, Mapping[str, object]]:
    """Read repeated file and inline overrides in their declared precedence order."""
    option = "--" + attribute.replace("_", "-")
    file_option = option + "-file"
    result: dict[str, Mapping[str, object]] = {}
    for path in getattr(args, attribute + "_file", []):
        safe_path = _option_file(path, file_option)
        try:
            raw = json.loads(safe_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise classified(
                argument_error(
                    f"{file_option} must contain valid JSON",
                    "invalid_value",
                    option=file_option,
                ),
                "core_must_contain_valid_json_5b531a26",
                {},
            ) from exc
        if (
            not isinstance(raw, dict)
            or set(raw) != {"plugin_id", data_field}
            or not isinstance(raw["plugin_id"], str)
            or not isinstance(raw[data_field], dict)
        ):
            raise classified(
                argument_error(
                    f"{file_option} requires an object with plugin_id and {data_field}",
                    "invalid_value",
                    option=file_option,
                ),
                "core_requires_an_object_with_plugin_id_and_a3a675b6",
                {},
            )
        plugin_id = raw["plugin_id"]
        result[plugin_id] = (
            {**result.get(plugin_id, {}), **raw[data_field]}
            if replace_entries
            else _deep_merge_json(result.get(plugin_id, {}), raw[data_field])
        )
    for item in getattr(args, attribute, []):
        if "=" not in item:
            raise classified(
                argument_error(f"{option} must have ID=<JSON-object> form", "invalid_value", option=option),
                "core_must_have_id_json_object_form_c4c89ecf",
                {"value0": option},
            )
        plugin_id, text = item.split("=", 1)
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise classified(
                argument_error(f"{option} JSON is invalid", "invalid_value", option=option),
                "core_json_is_invalid_54905511",
                {"value0": option},
            ) from exc
        if not plugin_id or not isinstance(value, dict):
            raise classified(
                argument_error(f"{option} value must be a JSON object", "invalid_value", option=option),
                "core_value_must_be_a_json_object_30ce92e0",
                {"value0": option},
            )
        result[plugin_id] = (
            {**result.get(plugin_id, {}), **value}
            if replace_entries
            else _deep_merge_json(result.get(plugin_id, {}), value)
        )
    return result


def _runtime_overrides(args: argparse.Namespace) -> dict[str, Mapping[str, object]]:
    return _plugin_option_overrides(args, "plugin_config", "config")


def _download_policy_overrides(args: argparse.Namespace) -> dict[str, Mapping[str, object]]:
    return _plugin_option_overrides(args, "plugin_download_policy", "download_policy")


def _option_file(path: Path, option: str) -> Path:
    try:
        resolved = existing_regular_file(path, option, required=True)
        assert resolved is not None
        return resolved
    except ConfigurationError as exc:
        raise classified(
            argument_error(f"{option} requires an absolute existing regular JSON file", "invalid_value", option=option),
            "core_requires_an_absolute_existing_regular_json_file_a6687b97",
            {"value0": option},
        ) from exc


def _deep_merge_json(base: Mapping[str, object], override: Mapping[str, object]) -> dict[str, object]:
    value = dict(base)
    for key, item in override.items():
        current = value.get(key)
        value[key] = (
            _deep_merge_json(current, item) if isinstance(current, Mapping) and isinstance(item, Mapping) else item
        )
    return value


def _app_override(args: ConfigurationArguments) -> Mapping[str, object]:
    patch: dict[str, object] = {}
    existing_file = getattr(args, "existing_file", None)
    if existing_file:
        patch["output"] = {"existing_file": existing_file}
    directory_format = getattr(args, "directory_format", None)
    if (
        directory_format is not None
        and not getattr(args, "inspect_only", False)
        and not getattr(args, "refresh_update_snapshot", False)
    ):
        existing_output = patch.get("output")
        output = dict(existing_output) if isinstance(existing_output, Mapping) else {}
        output["directory_format"] = directory_format
        patch["output"] = output
    if getattr(args, "no_console_log", False) or args.json_output:
        patch["logging"] = {"console": {"enabled": False}}
    return patch


def _fallback(args: SiteArguments | DoctorArguments) -> bool | None:
    return None if args.fallback_generic == "auto" else args.fallback_generic == "enabled"


def _config_for(
    args: ConfigurationArguments,
    site: str | None,
    *,
    rewrite_user_layers: bool = False,
) -> tuple[AppConfig, Path, Path, str]:
    resolved = _resolved_config_for(args, site, rewrite_user_layers=rewrite_user_layers)
    return (
        resolved.config,
        resolved.config_root,
        resolved.main_config_path or _bundled_config_path(),
        resolved.source,
    )


def _resolved_config_for(
    args: ConfigurationArguments,
    site: str | None,
    *,
    rewrite_user_layers: bool = False,
) -> RuntimeConfiguration:
    """Choose the single user config location, then resolve without prompting or writing files."""
    source: Literal["defaults", "user", "explicit"]
    if args.config is not None:
        if not args.config.is_absolute():
            raise classified(
                ConfigurationError("--config must be an absolute path"),
                "core_config_must_be_an_absolute_path_05eea549",
                {},
                phase="command_initialization",
            )
        raw_config_path, source = args.config, "explicit"
        if canonical_path(raw_config_path, "configuration path").is_dir():
            raise classified(
                configuration_error(
                    "--config must point to a configuration file, not a directory",
                    "configuration_not_file",
                    option="--config",
                ),
                "core_config_must_point_to_a_configuration_file_not_a_directo_3f41216e",
                {},
            )
    else:
        user_config = _user_config_path()
        if existing_regular_file(user_config, "configuration file", required=False) is not None:
            raw_config_path, source = user_config, "user"
        else:
            raw_config_path, source = None, "defaults"
    if (
        raw_config_path is not None
        and existing_regular_file(raw_config_path, "configuration file", required=False) is None
    ):
        raise classified(
            configuration_error(
                "configuration file not found; create it with 'config init'",
                "configuration_missing",
                source=configuration_source(raw_config_path, source),
            ),
            "core_configuration_file_not_found_create_it_with_config_init_d1be0f6b",
            {},
            source=configuration_source(raw_config_path, source),
        )
    patch = dict(_bootstrap_override(args))
    patch.update(_app_override(args))
    resolved = load_runtime_configuration(
        raw_config_path,
        args.profile,
        site,
        require_config=raw_config_path is not None,
        runtime_override=patch or None,
        source=source,
    )
    context = execution_context()
    if context.configure is not None:
        resolved = context.configure(resolved)
        if not isinstance(resolved, RuntimeConfiguration):
            raise ConfigurationError(
                "configuration hook must retain RuntimeConfiguration and its authentication policy"
            )
    _bind_configuration_diagnostics(resolved)
    paths = resolve_paths(resolved.config)
    if source == "user":
        assert resolved.main_config_path is not None
        print(f"Using user configuration: {resolved.main_config_path}", file=sys.stderr)
        print(f"Downloads: {paths['downloads']}", file=sys.stderr)
        print(f"Plugin root: {resolved.config.plugins.root}", file=sys.stderr)
        print(f"Plugin verification (configured): {resolved.config.security.plugin_verification}", file=sys.stderr)
        print(f"Plugin verification override: {args.plugin_verification_override or 'none'}", file=sys.stderr)
    return resolved


def _bind_configuration_diagnostics(resolved: RuntimeConfiguration) -> None:
    """Bind public source roles to this invocation's exact config, without retaining input bytes or paths."""
    collector = current_notices.get()
    if collector is None:
        return
    collector.configuration = resolved.config
    collector.configuration_sources = {}
    try:
        layers = {
            str(layer.path): (index, layer) for index, layer in enumerate(resolved.layers) if layer.path is not None
        }
        for plugin_id in resolved.config.plugin_settings:
            prefix = "plugin_settings." + plugin_id
            candidates = [
                (layers[label][0], layers[label][1])
                for field, label in resolved.origins.items()
                if (field == prefix or field.startswith(prefix + ".")) and label in layers
            ]
            if not candidates:
                continue
            _, layer = max(candidates, key=lambda item: item[0])
            if layer.path is None:
                continue
            field = "plugins." + plugin_id if layer.path.name == "auth.yaml" else prefix
            if layer.path.parent.name == "plugin-settings":
                field = "configuration"
            collector.configuration_sources[plugin_id] = {
                "source": configuration_source(layer.path, layer.role),
                "field": field,
            }
    except Exception:
        # Provenance is optional metadata; collecting it must never replace configuration validation.
        collector.configuration_sources = {}
