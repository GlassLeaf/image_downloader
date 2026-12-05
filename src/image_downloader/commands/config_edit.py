"""CLI adapters for configuration editing; never discover or execute plugin code."""

from __future__ import annotations

import json
from typing import Any

from ..configuration.editor import _summary, edit_configuration
from ..configuration.edits import ConfigurationEdit, edit_error
from ..configuration.file_view import configuration_view
from ..credentials.access import compile_auth_access
from ..immutable import thaw_json
from .argument_rules import configuration_host
from .constants import EXIT_SUCCESS
from .outcome import CommandOutcome
from .prepared import ConfigArguments
from .setup import _resolved_config_for, _user_config_path


def configuration_management(args: ConfigArguments, words: list[str], outcome: CommandOutcome) -> int:
    if words[:2] == ["routing", "list"]:
        resolved = _resolved_config_for(args, configuration_host(args.host))
        payload = {**_summary(resolved, None), "plugin_code_executed": False}
    elif words[:3] == ["auth", "binding", "show"]:
        payload = _show_binding(args, words[3], words[4])
    else:
        request = _request(args, words)
        payload = edit_configuration(
            args.config or _user_config_path(),
            request,
            scope=args.scope,
            profile=args.profile,
            site=args.site,
            dry_run=args.dry_run,
        )
    return outcome.set_result(
        payload, EXIT_SUCCESS, text=lambda: print(json.dumps(payload, ensure_ascii=False, indent=2))
    )


def _request(args: ConfigArguments, words: list[str]) -> ConfigurationEdit:
    if words[0] == "routing":
        return ConfigurationEdit(
            "routing", words[1], words[2] if len(words) > 2 else None, before=args.before, after=args.after
        )
    if words[0] == "plugin":
        value = args.origin_values if words[1] == "origins" else len(words) > 4 and words[4] == "true"
        return ConfigurationEdit(words[1], words[2], words[3], value=value)
    if words[0] == "hosts":
        return ConfigurationEdit("hosts", words[1], words[2], words[3], args.host_values, args.purpose)
    return ConfigurationEdit("binding", words[2], words[3], words[4], _binding(args) if words[2] == "set" else None)


def _binding(args: ConfigArguments) -> dict[str, Any]:
    if not args.origin_values or args.credential_access is None or args.login is None:
        edit_error("binding set requires --origin, --credential-access, and --login")
    credentials = {}
    for value in args.credential_values:
        name, separator, reference = value.partition("=")
        if not separator or not name or not reference or name in credentials:
            edit_error("--credential requires unique NAME=REFERENCE pairs, not secret values")
        credentials[name] = reference
    result: dict[str, Any] = {
        "origins": list(args.origin_values),
        "credentials": credentials,
        "credential_access": args.credential_access,
        "login": args.login,
    }
    if args.session_persistence is not None:
        result["session"] = {"persistence": args.session_persistence}
    return result


def _show_binding(args: ConfigArguments, plugin_id: str, name: str) -> dict[str, Any]:
    ConfigurationEdit("binding", "show", plugin_id, name).validate()
    resolved = _resolved_config_for(args, None)
    setting = resolved.config.plugin_settings.get(plugin_id)
    if setting is None or name not in setting.auth_access.sites:
        edit_error("authentication binding is not defined")
    assert setting is not None
    binding = setting.auth_access.sites[name]
    compiled = compile_auth_access(plugin_id, setting.auth_access, setting.host_groups).sites[name]
    expression = (
        configuration_view(resolved)
        .get(plugin_id, {})
        .get("auth", {})
        .get("expressions", {})
        .get(f"bindings.{name}.origins", binding.origins)
    )
    return {
        "plugin_id": plugin_id,
        "binding": name,
        "origins": thaw_json(expression),
        "resolved_origins": list(compiled.origins),
        "credential_access": binding.credential_access,
        "login": binding.login,
        "credentials": {key: "(redacted)" for key in binding.secrets},
        "session": {
            "persistence": "ephemeral"
            if (binding.mode if "mode" in binding.model_fields_set else setting.auth_access.mode) == "anonymous"
            else "persistent"
        },
        "plugin_code_executed": False,
    }
