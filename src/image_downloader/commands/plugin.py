"""plugin CLI command implementation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import cast

from image_downloader.plugins.plugin_catalog import PluginCatalog
from image_downloader.plugins.plugin_manifest import PluginVerificationMode, effective_verification_mode, read_manifest

from .._diagnostic import classified
from ..diagnostic_rendering import concrete
from ..exceptions import ConfigurationError, error_info_for
from ..plugins.management import install_plugin, revoke_plugin, trust_plugin, uninstall_plugin
from ..plugins.runtime import PluginRuntime
from .constants import EXIT_SUCCESS
from .context import execution_context
from .outcome import CommandOutcome
from .prepared import PluginArguments, PreparedCommand
from .reporting import _plugin_diagnostic_payload
from .setup import (
    _config_for,
    _persist_initial_user_config,
    _plugin_root,
)
from .validation import validate_arguments


class PluginCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        return _plugin_command(command, outcome)


def _confirm(args: PluginArguments, description: str) -> None:
    if args.yes:
        return
    if not sys.stdin.isatty() or input(f"{description}. Continue? [y/N] ").strip().lower() not in {"y", "yes"}:
        raise classified(
            ConfigurationError("plugin change was not confirmed (pass --yes for non-interactive use)"),
            "core_plugin_change_was_not_confirmed_pass_yes_for_non_intera_b5245036",
            {},
            phase="command_initialization",
        )


def _plugin_root_for_mutation(args: PluginArguments) -> Path:
    config, _, _, configuration_source = _config_for(
        args,
        None,
        rewrite_user_layers=True,
    )
    root = _plugin_root(args, config)
    _persist_initial_user_config(configuration_source)
    return root


def _plugin_list(args: PluginArguments, words: list[str], outcome: CommandOutcome) -> int:
    if words:
        raise classified(
            ConfigurationError("plugin list takes no arguments"),
            "core_plugin_list_takes_no_arguments_ecacfdb8",
            {},
            phase="command_initialization",
        )
    outcome.expect_shutdown()
    config, _, _, _ = _config_for(args, None)
    root = _plugin_root(args, config)
    try:
        catalog = PluginCatalog.load(root / "catalog.json") if (root / "catalog.json").exists() else PluginCatalog(())
        catalog_warning = None
    except ConfigurationError as exc:
        info = error_info_for(exc)
        catalog, catalog_warning = PluginCatalog(()), concrete(info.code, info.diagnostic)["message"]
    mode = effective_verification_mode(config.security.plugin_verification, args.plugin_verification_override)
    infrastructure = execution_context().infrastructure
    registry = (
        infrastructure.catalog_registry(config, root, mode=mode)
        if infrastructure
        else PluginRuntime(config, root, mode=mode)
    )
    with outcome.closing_sync(registry.close):
        payload = {
            "plugin_root": str(root),
            "plugins": [entry.as_json() for entry in catalog.entries],
            "diagnostics": [_plugin_diagnostic_payload(item) for item in registry.diagnostics],
            "catalog_warning": catalog_warning,
        }
        outcome.set_result(
            payload,
            EXIT_SUCCESS,
            text=lambda: print(
                "\n".join(
                    f"{entry.id} {entry.version} {'revoked' if entry.revoked else 'trusted'}"
                    for entry in catalog.entries
                )
            ),
        )
    return outcome.exit_code


def _plugin_source_mutation(args: PluginArguments, command: str, words: list[str], outcome: CommandOutcome) -> int:
    if len(words) != 1:
        raise classified(
            ConfigurationError(f"plugin {command} requires one absolute plugin directory"),
            "core_plugin_requires_one_absolute_plugin_directory_c767a54e",
            {"value0": command},
            phase="command_initialization",
        )
    plugin_source = Path(words[0])
    if not plugin_source.is_absolute():
        raise classified(
            ConfigurationError(f"plugin {command} source must be an absolute directory"),
            "core_plugin_source_must_be_an_absolute_directory_29a2cf75",
            {"value0": command},
            phase="command_initialization",
        )
    management_mode = cast(PluginVerificationMode, args.plugin_verification_override or "strict")
    manifest = (
        read_manifest(plugin_source, mode=management_mode)
        if args.plugin_verification_override is not None
        else read_manifest(plugin_source)
    )
    summary_fields = [f"{command} {manifest.id}", f"kind={manifest.kind}"]
    for key, label in (
        ("publisher", "publisher"),
        ("version", "version"),
        ("key_id", "key"),
        ("file_tree_sha256", "tree"),
    ):
        if key in manifest.value:
            summary_fields.append(f"{label}={manifest.value[key]}")
    if not args.yes:
        _confirm(args, " ".join(summary_fields))
    root = _plugin_root_for_mutation(args)
    entry = (
        install_plugin(root, plugin_source, selection_priority=args.selection_priority, mode=management_mode)
        if command == "install"
        else trust_plugin(root, plugin_source, selection_priority=args.selection_priority, mode=management_mode)
    )
    return outcome.set_result(
        entry.as_json(), EXIT_SUCCESS, text=lambda: print(f"{command}ed {entry.id} ({entry.version})")
    )


def _plugin_id_mutation(args: PluginArguments, command: str, words: list[str], outcome: CommandOutcome) -> int:
    if len(words) != 1:
        raise classified(
            ConfigurationError(f"plugin {command} requires an ID"),
            "core_plugin_requires_an_id_c31093d4",
            {"value0": command},
            phase="command_initialization",
        )
    plugin_id = words[0]
    if not args.yes:
        _confirm(args, f"{command} plugin {plugin_id}")
    root = _plugin_root_for_mutation(args)
    if command == "revoke":
        entry = revoke_plugin(root, plugin_id)
        return outcome.set_result(entry.as_json(), EXIT_SUCCESS, text=lambda: print(f"revoked {entry.id}"))
    else:
        result = uninstall_plugin(root, plugin_id)
        return outcome.set_result(result.as_json(), EXIT_SUCCESS, text=lambda: print(f"uninstalled {result.id}"))


def plugin_command(args: argparse.Namespace) -> int:
    outcome = CommandOutcome("plugin", json_output=args.json_output)
    outcome.no_shutdown()
    with outcome.diagnostics():
        _plugin_command(validate_arguments(args), outcome)
    return outcome.finish(propagate=True)


def _plugin_command(command: PreparedCommand, outcome: CommandOutcome) -> int:
    args = command.arguments
    assert isinstance(args, PluginArguments)
    words = list(args.command_args)
    if not words:
        raise classified(
            ConfigurationError("plugin command is required: install, trust, revoke, uninstall, or list"),
            "core_plugin_command_is_required_install_trust_revoke_uninsta_d4c6ae2a",
            {},
            phase="command_initialization",
        )
    action = words.pop(0)
    if action == "list":
        return _plugin_list(args, words, outcome)
    if action in {"install", "trust"}:
        return _plugin_source_mutation(args, action, words, outcome)
    if action in {"revoke", "uninstall"}:
        return _plugin_id_mutation(args, action, words, outcome)
    raise classified(
        ConfigurationError("unknown plugin command"),
        "core_unknown_plugin_command_ca9de6aa",
        {},
        phase="command_initialization",
    )
