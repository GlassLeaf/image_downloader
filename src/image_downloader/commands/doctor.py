"""doctor CLI command implementation."""

from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import urlparse

from .._diagnostic import classified
from ..application.runtime_configuration import ConfiguredRuntimeComposer as RuntimeComposer
from ..configuration.documents import document_error
from ..configuration.file_view import diagnosed_view, unused_variables
from ..configuration.hosts import normalize_host
from ..configuration.paths import resolve_paths
from ..configuration.runtime_configuration import apply_runtime_overrides
from ..configuration.runtime_view import shared_authentication_view
from ..exceptions import ConfigurationError, PluginError
from ..plugins.plugin_manifest import effective_verification_mode
from ..plugins.selection import plan_selection
from .constants import EXIT_PLUGIN, EXIT_SUCCESS
from .context import execution_context
from .outcome import CommandOutcome
from .prepared import DoctorArguments, PreparedCommand
from .reporting import (
    _application_version,
    _authentication_selection,
    _doctor_host_connections,
    _doctor_plugin_details,
    _doctor_redact,
    _plugin_diagnostic_payload,
    _print_doctor_report,
    _unused_host_group_warnings,
)
from .setup import (
    _app_override,
    _fallback,
    _plugin_root,
    _resolved_config_for,
)
from .validation import validate_arguments


class DoctorCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        return _doctor(command, outcome)


async def doctor(args: argparse.Namespace, *, raise_errors: bool = False) -> int:
    outcome = CommandOutcome("doctor", json_output=args.json_output)
    outcome.expect_shutdown()
    with outcome.diagnostics():
        try:
            _doctor(validate_arguments(args), outcome)
        except BaseException as error:
            outcome.fail(error)
    return outcome.finish(propagate=raise_errors or not isinstance(outcome.primary, (ConfigurationError, PluginError)))


def _doctor(command: PreparedCommand, outcome: CommandOutcome) -> int:
    args = command.arguments
    assert isinstance(args, DoctorArguments)
    outcome.expect_shutdown()
    target = args.host
    site: str | None = None
    selection_url: str | None = None
    if target:
        parsed = urlparse(target)
        if parsed.scheme:
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise classified(
                    ConfigurationError("doctor --host must be a bare host or absolute HTTP(S) URL"),
                    "core_doctor_host_must_be_a_bare_host_or_absolute_http_s_url_2bf0ba0d",
                    {},
                    phase="command_initialization",
                )
            site, selection_url = parsed.hostname, target
        else:
            site, _ = normalize_host(target)
            selection_url = f"https://{site}/"
    resolved = _resolved_config_for(args, site)
    if command.auth_replacements or command.auth_patches:
        if selection_url is None:
            raise document_error("authentication_override", "doctor authentication changes require --host URL")
        resolved = apply_runtime_overrides(
            resolved, auth_replacements=command.auth_replacements, auth_patches=command.auth_patches
        )
        decision = plan_selection(
            resolved.config, selection_url, fallback_enabled=resolved.config.fallback.generic_html.enabled
        )
        if decision.plugin_id is None:
            raise document_error("authentication_override", "doctor authentication changes require a selected plugin")
        resolved.binding_for(decision.plugin_id, selection_url)
    config = resolved.config
    config_root = resolved.config_root
    paths = resolve_paths(config)
    registry = RuntimeComposer(
        resolved,
        config_root=config_root,
        plugin_root=_plugin_root(args, config),
        plugin_verification_override=args.plugin_verification_override,
        **execution_context().runtime_options,
    ).compose_registry()
    with outcome.closing_sync(registry.close):
        overrides = command.plugin_config
        registry.doctor_validate(overrides)
        if selection_url:
            fallback_override = _fallback(args)
            fallback_enabled = config.fallback.generic_html.enabled if fallback_override is None else fallback_override
            registry.plan_selection(selection_url, fallback_enabled=fallback_enabled)
        connections = _doctor_host_connections(registry, overrides)
        file_view = diagnosed_view(resolved, connections)
        diagnostics = registry.diagnostics
        healthy = not any(not item.loaded and not item.warning for item in diagnostics)
        library_root = Path(__file__).resolve().parents[1]
        version = _application_version()
        payload = {
            "healthy": healthy,
            "plugin_code_executed": False,
            "application": {
                "version": version,
                "root_directory": str(library_root.parent),
            },
            "library": {
                "version": version,
                "root_directory": str(library_root),
            },
            "plugin_root": str(registry.plugin_root),
            "verification": effective_verification_mode(
                config.security.plugin_verification,
                args.plugin_verification_override,
            ),
            "verification_policy": registry.verification_policy(),
            "configuration": {
                "config_file": str(resolved.main_config_path) if resolved.main_config_path is not None else None,
                "source": resolved.source,
                "main_config_kind": resolved.main_config_kind,
                "config_root": str(config_root),
                "selected_profile": config.profile.default,
                "target_host": site,
                "target_has_url_path": selection_url is not None,
                "authentication_selection": _authentication_selection(resolved, selection_url),
                "completeness": {"user_layers": True, "author_defaults": healthy},
                "effective": _doctor_redact(resolved, origins=resolved.origins, connections=connections),
                "file_configuration": file_view,
                "shared_authentication": shared_authentication_view(resolved),
                "warnings": _unused_host_group_warnings(config, connections),
                "file_warnings": unused_variables(file_view),
                "runtime": {
                    "application_overrides": _doctor_redact(_app_override(args)),
                    "plugin_overrides": _doctor_redact(overrides),
                    "fallback_generic": args.fallback_generic,
                    "plugin_verification_override": args.plugin_verification_override,
                },
                "selection": [dict(item) for item in registry.selection_diagnostics],
                "layers": [
                    {
                        "role": layer.role,
                        "path": str(layer.path) if layer.path is not None else None,
                        "status": layer.status,
                    }
                    for layer in resolved.layers
                ],
                "origins": dict(resolved.origins),
            },
            "paths": {name: str(path) for name, path in paths.items()},
            "loaded_plugins": _doctor_plugin_details(registry, overrides, connections),
            "plugins": [_plugin_diagnostic_payload(item) for item in diagnostics],
        }
        outcome.set_result(
            payload, EXIT_SUCCESS if healthy else EXIT_PLUGIN, text=lambda: _print_doctor_report(payload)
        )
    return outcome.exit_code
