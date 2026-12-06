"""Configuration discovery, initialization, and effective-value explanation."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from .._diagnostic import classified
from ..configuration.file_view import configuration_view
from ..configuration.hosts import normalize_host
from ..configuration.inventory import validate_tree
from ..configuration.migration import apply_migration, plan_migration
from ..configuration.paths import default_data_root, default_plugin_root, default_user_config_path
from ..configuration.runtime_loading import load_runtime_configuration
from ..configuration.runtime_view import shared_authentication_view
from ..exceptions import ConfigurationError
from ..immutable import thaw_json
from ..plugins.selection import plan_selection
from ..storage.path_safety import canonical_path, existing_directory, existing_regular_file
from . import setup as cli_setup
from .argument_rules import is_http_url
from .constants import EXIT_SUCCESS
from .context import execution_context
from .outcome import CommandOutcome
from .prepared import ConfigArguments, PreparedCommand
from .reporting import _authentication_selection, _doctor_redact
from .setup import (
    _app_override,
    _bootstrap_override,
    _resolved_config_for,
    _write_user_config,
)
from .validation import validate_arguments


class ConfigCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        return _config_command(command, outcome)


def _path_payload() -> dict[str, object]:
    context = execution_context()
    user_config = context.user_config or default_user_config_path()
    return {
        "user_config": str(user_config),
        "user_config_exists": existing_regular_file(user_config, "configuration file", required=False) is not None,
        "package_baseline": str(Path(__file__).parents[1] / "app.yaml"),
        "default_data_root": str(context.data_root or default_data_root()),
        "default_plugin_root": str(context.plugin_root or default_plugin_root()),
    }


def _config_path(args: ConfigArguments, outcome: CommandOutcome) -> int:
    payload = _path_payload()

    def render() -> None:
        print(f"user configuration: {payload['user_config']}")
        print(f"exists: {payload['user_config_exists']}")
        print(f"package baseline: {payload['package_baseline']}")
        print(f"automatic data root: {payload['default_data_root']}")
        print(f"automatic plugin root: {payload['default_plugin_root']}")

    return outcome.set_result(payload, EXIT_SUCCESS, text=render)


def _explain_site(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = urlparse(value)
    if parsed.scheme:
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise classified(
                ConfigurationError("config explain --host must be a bare host or absolute HTTP(S) URL"),
                "core_config_explain_host_must_be_a_bare_host_or_absolute_htt_7a320656",
                {},
                phase="command_initialization",
            )
        return parsed.hostname
    return normalize_host(value)[0]


def _config_explain(args: ConfigArguments, outcome: CommandOutcome) -> int:
    if args.explain_url is not None and not is_http_url(args.explain_url):
        raise ConfigurationError("config explain --url requires an absolute HTTP(S) URL")
    target = args.explain_url or args.host
    site = _explain_site(target)
    resolved = _resolved_config_for(args, site)
    runtime_overrides: dict[str, object] = {
        **_bootstrap_override(args),
        **_app_override(args),
        "plugin_verification_override": args.plugin_verification_override,
    }
    layers: list[dict[str, str | None]] = [
        {"role": layer.role, "path": str(layer.path) if layer.path is not None else None, "status": layer.status}
        for layer in resolved.layers
    ]
    origins = dict(resolved.origins)
    payload = {
        "source": resolved.source,
        "main_config_kind": resolved.main_config_kind,
        "main_config": str(resolved.main_config_path) if resolved.main_config_path is not None else None,
        "config_root": str(resolved.config_root),
        "selected_profile": resolved.selected_profile,
        "target_host": site,
        "layers": layers,
        "effective": _doctor_redact(resolved.config, origins=resolved.origins),
        "origins": origins,
        "file_configuration": thaw_json(configuration_view(resolved)),
        "shared_authentication": shared_authentication_view(resolved),
        "runtime_overrides": _doctor_redact(runtime_overrides),
        "authentication_selection": _authentication_selection(
            resolved,
            target
            if target and "://" in target
            else (f"https://[{site}]/" if site and ":" in site else f"https://{site}/")
            if site
            else None,
        ),
        "config_version": 2,
        "config_format": "auth-targets",
        "completeness": {
            "user_layers": True,
            "author_defaults": False,
            "reason": "Plugin author declarations are composed by doctor and execution.",
        },
    }
    if args.explain_url is not None:
        decision = plan_selection(resolved.config, args.explain_url, fallback_enabled=True)
        fallback_enabled = resolved.config.fallback.generic_html.enabled
        fallback_used = decision.plugin_id == "core.generic-html"
        payload["selection"] = {
            "plugin_id": decision.plugin_id if not fallback_used or fallback_enabled else None,
            "reason": decision.reason if not fallback_used or fallback_enabled else "fallback-disabled",
            "candidates": list(decision.candidates),
            "matches_executed": False,
            "fallback": {"enabled": fallback_enabled, "used": fallback_used and fallback_enabled},
        }

    def render() -> None:
        print(f"source: {payload['source']}")
        print("completeness: user layers only; use doctor to compose plugin author declarations")
        print(f"main configuration kind: {payload['main_config_kind']}")
        print(f"main configuration: {payload['main_config'] or '(none; package defaults only)'}")
        print(f"profile: {payload['selected_profile']}")
        print("layers:")
        for layer in layers:
            print(f"  {layer['status']:14} {layer['role']:16} {layer['path'] or '-'}")
        print("effective configuration:")
        print(json.dumps(payload["effective"], ensure_ascii=False, indent=2))
        if "selection" in payload:
            print("static site plugin selection (matches not executed):")
            print(json.dumps(payload["selection"], ensure_ascii=False, indent=2))
        print("file namespaces and expressions:")
        print(json.dumps(payload["file_configuration"], ensure_ascii=False, indent=2))
        if payload["authentication_selection"]:
            print("authentication selection and inheritance:")
            print(json.dumps(payload["authentication_selection"], ensure_ascii=False, indent=2))
        print("value origins:")
        for key, origin in origins.items():
            print(f"  {key}: {origin}")
        print("CLI runtime overrides:")
        print(json.dumps(payload["runtime_overrides"], ensure_ascii=False, indent=2))

    return outcome.set_result(payload, EXIT_SUCCESS, text=render)


def _init_destination(words: list[str]) -> Path:
    if len(words) == 1:
        return cli_setup._user_config_path()
    if len(words) == 2:
        candidate = Path(words[1])
        if not candidate.is_absolute():
            raise classified(
                ConfigurationError("config init path must be absolute"),
                "core_config_init_path_must_be_absolute_db13736a",
                {},
                phase="command_initialization",
            )
        return canonical_path(candidate, "configuration path")
    raise classified(
        ConfigurationError("config init is 'config init [ABSOLUTE_PATH]'"),
        "core_config_init_is_config_init_absolute_path_047ed6e6",
        {},
        phase="command_initialization",
    )


def _config_init(args: ConfigArguments, words: list[str], outcome: CommandOutcome) -> int:
    destination = _init_destination(words)
    if existing_regular_file(destination, "configuration file", required=False) is not None:
        raise classified(
            ConfigurationError(f"configuration file already exists: {destination}"),
            "core_configuration_file_already_exists_b760eab4",
            {},
            phase="command_initialization",
        )
    bootstrap = _bootstrap_override(args)
    storage = bootstrap.get("storage", {})
    plugins = bootstrap.get("plugins", {})
    data_root = Path(storage["data_root"]) if isinstance(storage, dict) and "data_root" in storage else None
    plugin_root = Path(plugins["root"]) if isinstance(plugins, dict) and "root" in plugins else None
    _write_user_config(destination, data_root, plugin_root)
    return outcome.set_result(
        {"created_config": str(destination)},
        EXIT_SUCCESS,
        text=lambda: print(f"created configuration: {destination}"),
    )


def _profile_init(args: ConfigArguments, words: list[str], outcome: CommandOutcome) -> int:
    if len(words) != 3 or words[:2] != ["profile", "init"]:
        raise classified(
            ConfigurationError("config profile init is 'config profile init NAME'"),
            "core_config_profile_init_is_config_profile_init_name_f799e20d",
            {},
            phase="command_initialization",
        )
    name = words[2]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise classified(
            ConfigurationError("profile name must contain only letters, numbers, '_' or '-'"),
            "core_profile_name_must_contain_only_letters_numbers_or_ce03fa5a",
            {},
            phase="command_initialization",
        )
    if args.config is not None:
        if not args.config.is_absolute():
            raise classified(
                ConfigurationError("--config must be an absolute path"),
                "core_config_must_be_an_absolute_path_05eea549",
                {},
                phase="command_initialization",
            )
        main = canonical_path(args.config, "configuration path")
    else:
        main = cli_setup._user_config_path()
    created_main_config = existing_regular_file(main, "configuration file", required=False) is None
    if created_main_config:
        _write_user_config(main, None, None)
    else:
        load_runtime_configuration(main, require_config=True)
    config_root = existing_directory(main.parent, "configuration root", required=True)
    destination = canonical_path(config_root / "profiles" / name / "app.yaml", "profile configuration path")
    if existing_regular_file(destination, "profile configuration file", required=False) is not None:
        raise classified(
            ConfigurationError(f"profile configuration already exists: {destination}"),
            "core_profile_configuration_already_exists_c985ec78",
            {},
            phase="command_initialization",
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    existing_directory(destination.parent, "profile configuration directory", required=True)
    try:
        with destination.open("x", encoding="utf-8") as stream:
            stream.write("# Profile-specific overrides. profile/storage/plugins are not allowed here.\n{}\n")
    except FileExistsError as exc:
        raise classified(
            ConfigurationError(f"profile configuration already exists: {destination}"),
            "core_profile_configuration_already_exists_c985ec78",
            {},
            phase="command_initialization",
        ) from exc
    payload = {
        "main_config": str(main),
        "created_main_config": created_main_config,
        "profile_config": str(destination),
    }

    def render() -> None:
        if created_main_config:
            print(f"created configuration: {main}")
        print(f"created profile configuration: {destination}")

    return outcome.set_result(payload, EXIT_SUCCESS, text=render)


def config_command(args: argparse.Namespace) -> int:
    outcome = CommandOutcome("config", json_output=args.json_output)
    outcome.no_shutdown()
    with outcome.diagnostics():
        _config_command(validate_arguments(args), outcome)
    return outcome.finish(propagate=True)


def _config_command(command: PreparedCommand, outcome: CommandOutcome) -> int:
    args = command.arguments
    assert isinstance(args, ConfigArguments)
    words = list(args.command_args)
    if words and words[0] in {"routing", "plugin", "hosts", "auth"}:
        from .config_edit import configuration_management

        return configuration_management(args, words, outcome)
    if words == ["path"]:
        return _config_path(args, outcome)
    if words == ["explain"]:
        return _config_explain(args, outcome)
    if words == ["validate"]:
        main = args.config or cli_setup._user_config_path()
        payload = validate_tree(canonical_path(main, "configuration path"))
        return outcome.set_result(payload, EXIT_SUCCESS, text=lambda: print("configuration: valid (user layers)"))
    if words == ["migrate"]:
        if args.config is None or args.destination is None:
            raise classified(
                ConfigurationError("config migrate requires --config and --destination absolute paths"),
                "core_config_migrate_requires_config_and_destination_absolute_af4d388a",
                {},
                phase="command_initialization",
            )
        plan = plan_migration(args.config, args.destination)
        if args.apply:
            apply_migration(plan)
        payload = plan.report(applied=args.apply)
        return outcome.set_result(
            payload, EXIT_SUCCESS, text=lambda: print(json.dumps(payload, ensure_ascii=False, indent=2))
        )
    if words and words[0] == "init":
        return _config_init(args, words, outcome)
    if words[:2] == ["profile", "init"]:
        return _profile_init(args, words, outcome)
    raise classified(
        ConfigurationError(
            "config command is 'config path', 'config explain [--host HOST]', 'config init [ABSOLUTE_PATH]', "
            "or 'config profile init NAME'"
        ),
        "core_config_command_is_config_path_config_explain_host_host__d581c861",
        {},
        phase="command_initialization",
    )
