"""CLI edits of shared targets and plugin-owned authentication configuration."""

from __future__ import annotations

import json
from typing import Any, cast

from ..configuration.documents import document_error
from ..configuration.editor import _summary, edit_configuration
from ..configuration.edits import ConfigurationEdit, edit_error
from ..configuration.resolution import _read_yaml_document
from ..configuration.runtime_configuration import RuntimeConfiguration
from ..immutable import thaw_json
from ..storage.path_safety import canonical_path
from .argument_rules import configuration_host
from .constants import EXIT_SUCCESS
from .outcome import CommandOutcome
from .prepared import ConfigArguments
from .setup import _resolved_config_for, _user_config_path


def _credentials(args: ConfigArguments) -> dict[str, str]:
    result = {}
    for value in args.credential_values:
        name, separator, reference = value.partition("=")
        if not separator or not name or not reference or name in result:
            edit_error("--credential requires unique NAME=REFERENCE pairs, not secret values")
        result[name] = reference
    if not result:
        edit_error("credential set requires at least one --credential NAME=REFERENCE")
    return result


def _binding(args: ConfigArguments) -> dict[str, Any]:
    if (args.target is None) == (not args.origin_values):
        edit_error("binding set requires exactly one of --target or --origin")
    if args.credential_access is None or args.login is None or args.auth_use is None:
        edit_error("binding set requires --credential-access, --login, and --auth-use")
    result: dict[str, Any] = {
        "access": {"credential_access": args.credential_access, "login": args.login, "auth_use": args.auth_use}
    }
    if args.target is not None:
        result["target"] = args.target
    else:
        result["origins"] = list(args.origin_values)
    if args.credentials is not None:
        result["credentials"] = args.credentials
    if args.session_persistence is not None:
        result["session"] = {"persistence": args.session_persistence}
    return result


def _request(args: ConfigArguments, words: list[str]) -> ConfigurationEdit:
    value: Any
    if words[0] == "routing":
        return ConfigurationEdit(
            "routing", words[1], words[2] if len(words) > 2 else None, before=args.before, after=args.after
        )
    if words[0] == "hosts":
        return ConfigurationEdit("hosts", words[1], words[2], words[3], args.host_values, args.purpose)
    if words[:2] == ["auth", "hosts"]:
        return ConfigurationEdit("auth_hosts", words[2], name=words[3], value=args.host_values, purpose="auth")
    if words[:2] == ["auth", "target"]:
        return ConfigurationEdit("target", words[2], name=words[3], value={"origins": list(args.origin_values)})
    if words[:2] == ["plugin", "apply"]:
        if args.input_file is None:
            edit_error("config plugin apply requires --file PATH")
        assert args.input_file is not None
        path = canonical_path(args.input_file.absolute(), "configuration edit input")
        value, source = _read_yaml_document(path, path)
        return ConfigurationEdit("apply", "set", words[2], value=value, input_source=(path, source))
    if words[:3] == ["plugin", "auth", "binding"]:
        return ConfigurationEdit("binding", words[3], words[4], words[5], _binding(args) if words[3] == "set" else None)
    if words[:2] == ["plugin", "credentials"]:
        return ConfigurationEdit(
            "credentials", words[2], words[3], words[4], _credentials(args) if words[2] == "set" else None
        )
    value = args.origin_values if words[1] == "origins" else len(words) > 4 and words[4] == "true"
    return ConfigurationEdit(words[1], words[2], words[3], value=value)


def _show(resolved: RuntimeConfiguration, request: ConfigurationEdit) -> dict[str, Any]:
    name = str(request.name)
    if request.family == "target":
        value = resolved.shared_auth.get("targets", {}).get(name)
        if value is None:
            edit_error("authentication target is not defined")
        return {"target": name, "definition": thaw_json(value), "users": _users(resolved).get(name, [])}
    plugin_id = str(request.plugin_id)
    if request.family == "credentials":
        value = resolved.plugin_documents.get(plugin_id, {}).get("credentials", {}).get(name)
        if value is None:
            edit_error("credential set is not defined")
        return {"plugin_id": plugin_id, "credential_set": name, "credentials": {key: "(redacted)" for key in value}}
    item = resolved.file_configuration.get(plugin_id, {}).get("authentication", {}).get(name)
    if item is None:
        edit_error("authentication binding is not defined")
    return {"plugin_id": plugin_id, "binding": name, **cast(dict[str, Any], thaw_json(item))}


def _users(resolved: RuntimeConfiguration) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = {}
    for plugin_id, bindings in resolved.bindings.items():
        for name, binding in bindings.items():
            if binding.target is not None:
                result.setdefault(binding.target, []).append({"plugin_id": plugin_id, "binding": name})
    return result


def configuration_management(args: ConfigArguments, words: list[str], outcome: CommandOutcome) -> int:
    if words[:2] == ["auth", "binding"]:
        raise document_error("command", "use config plugin auth binding show/set/unset/remove ID NAME")
    if words[:2] == ["routing", "list"]:
        resolved = _resolved_config_for(args, configuration_host(args.host))
        payload = _summary(resolved, None)
    else:
        request = _request(args, words)
        request.validate()
        if request.action == "show":
            payload = _show(_resolved_config_for(args, None), request)
        else:
            payload = edit_configuration(
                args.config or _user_config_path(),
                request,
                scope=args.scope,
                profile=args.profile,
                site=args.site,
                dry_run=args.dry_run,
            )
    payload["plugin_code_executed"] = False
    return outcome.set_result(
        payload, EXIT_SUCCESS, text=lambda: print(json.dumps(payload, ensure_ascii=False, indent=2))
    )
