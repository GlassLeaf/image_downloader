"""Shared CLI command protocol and option validation."""

from __future__ import annotations

import argparse
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from .._diagnostic import classified
from .._numeric import numeric_value_error
from ..configuration.hosts import normalize_host
from ..configuration.models import Output, PluginDownloadPolicy
from ..diagnostics import argument_error, diagnostic_for, validation_diagnostic
from ..exceptions import ConfigurationError
from ..plugins.plugin_manifest import PluginConfigOverrides, PluginDownloadPolicyOverrides
from ..storage.path_safety import canonical_path, existing_directory
from .argument_rules import _check_conflicts, is_http_url
from .options import _CONFIG_EDITS, _CONFIG_READS, _TARGETS, OPTIONS
from .prepared import PreparedCommand, command_arguments

_OPTION_DEFAULTS: Mapping[str, object] = {
    option.attribute: [] if option.repeat else None if option.default == argparse.SUPPRESS else option.default
    for option in OPTIONS
}


_OPTION_NAMES = tuple(option.name for option in OPTIONS)
_OPTIONS_BY_NAME = {option.name: option for option in OPTIONS}


def _command_path(args: argparse.Namespace) -> str:
    command = getattr(args, "command_handler", None)
    if command is None:
        return "cli"
    words: Sequence[str] = getattr(args, "command_args", [])
    if command == "credential":
        return f"credential {args.credential_kind} {args.credential_action}"
    if command == "vault":
        return f"vault {args.vault_action}"
    if command == "verify":
        return "verify " + str(args.verify_resource)
    if command in {"config", "plugin"}:
        if command == "config":
            for path in sorted(_CONFIG_EDITS | _CONFIG_READS, key=len, reverse=True):
                parts = path.split()[1:]
                if list(words[: len(parts)]) == parts:
                    return path
        return " ".join([command, *words[: 2 if words and words[0] == "profile" else 1]])
    if command == "state":
        return "state workflow " + (words[1] if len(words) > 1 else "list")
    return str(command)


def _allowed_options(args: argparse.Namespace, command: str) -> set[str]:
    scope = "download --inspect-only" if command == "download" and getattr(args, "inspect_only", False) else command
    return {option.name for option in OPTIONS if scope in option.commands}


def _explicit_options(args: argparse.Namespace) -> set[str]:
    explicit = getattr(args, "_explicit_options", None)
    if explicit is not None:
        return {name.removeprefix("--") for name in explicit}
    # Public run() still accepts manually constructed legacy Namespaces.
    return {
        option.name
        for option in OPTIONS
        if getattr(args, option.attribute, _OPTION_DEFAULTS[option.attribute]) != _OPTION_DEFAULTS[option.attribute]
    }


def _check_target_query_options(args: argparse.Namespace, command: str, explicit: set[str]) -> None:
    if command not in _TARGETS or getattr(args, "query_targets_from_workflow_url", None) is not None:
        return
    for name in ("plugin-root", "plugin-verification-override", "candidate-scope"):
        if name in explicit:
            option = "--" + name
            raise classified(
                argument_error(
                    f"{option} requires --query-targets-from-workflow-url for {command}",
                    "option_scope",
                    option=option,
                    command=command,
                ),
                "core_requires_query_targets_from_workflow_url_for_51cae979",
                {"value0": option, "value1": command},
            )


def _check_paths(args: argparse.Namespace, command: str) -> None:
    ignored_output = not _option_has_effect("output-dir", args, command)
    for option in ("config", "data_root", "plugin_root", "output_dir"):
        value = getattr(args, option, None)
        if value is None or (option == "output_dir" and ignored_output):
            continue
        name = "--" + option.replace("_", "-")
        try:
            if option == "config":
                canonical_path(value, name)
            else:
                existing_directory(value, name)
        except ConfigurationError as exc:
            raise classified(
                argument_error(
                    f"{name} requires an absolute safe {'file' if option == 'config' else 'directory'} path",
                    "invalid_value",
                    option=name,
                ),
                "core_requires_an_absolute_safe_path_5420ebf6",
                {"value0": name, "value1": "file" if option == "config" else "directory"},
            ) from exc
    destination = getattr(args, "destination", None)
    target = getattr(args, "target", None)
    if command == "config init" and destination is not None:
        _check_positional_path(destination, command, "path", directory=False)
    if command in {"plugin install", "plugin trust"}:
        assert target is not None
        _check_positional_path(target, command, "source", directory=True)


def _check_positional_path(value: str, command: str, argument: str, *, directory: bool) -> None:
    try:
        if directory:
            existing_directory(Path(value), argument)
        else:
            canonical_path(Path(value), argument)
    except ConfigurationError as exc:
        raise classified(
            argument_error(
                f"{command} requires an absolute safe {argument} path",
                "invalid_value",
                argument=argument,
                command=command,
            ),
            "core_requires_an_absolute_safe_path_5420ebf6",
            {"value0": command, "value1": argument},
        ) from exc


def _check_empty_values(args: argparse.Namespace, command: str) -> None:
    chrome_source = getattr(args, "chrome_user_data_dir", None)
    if chrome_source is not None:
        if command != "cookie" or getattr(args, "cookie_action", None) != "browser-import":
            raise classified(
                argument_error(
                    "--chrome-user-data-dir requires cookie browser-import",
                    "option_not_allowed",
                    option="--chrome-user-data-dir",
                ),
                "core_chrome_user_data_dir_requires_cookie_browser_import_00100aee",
                {},
            )
        try:
            existing_directory(chrome_source, "Chrome source", required=True)
        except ConfigurationError:
            raise classified(
                argument_error(
                    "--chrome-user-data-dir requires an existing absolute safe directory",
                    "invalid_value",
                    option="--chrome-user-data-dir",
                ),
                "core_chrome_user_data_dir_requires_an_existing_absolute_safe_69981ced",
                {},
            ) from None
    for name in ("plugin", "force-plugin"):
        option = _OPTIONS_BY_NAME.get(name)
        if option is None:
            continue
        value = getattr(args, option.attribute, None)
        if value is not None and (value == "" or "--" + name in getattr(args, "_empty_options", ())):
            raise classified(
                argument_error(f"--{name} requires a non-empty value", "invalid_value", option="--" + name),
                "core_requires_a_non_empty_value_ff68c8af",
                {"value0": name},
            )
    if command == "cookie" and getattr(args, "cookie_action", None) is not None and not args.cookie_value:
        raise classified(
            argument_error("Cookie action requires a non-empty value", "invalid_value", argument="cookie_value"),
            "core_cookie_action_requires_a_non_empty_value_d2f3ca48",
            {},
        )
    if command in {"plugin revoke", "plugin uninstall"} and not getattr(args, "target", None):
        raise classified(
            argument_error(f"{command} requires a non-empty ID", "invalid_value", command=command, argument="target"),
            "core_requires_a_non_empty_id_404bda2b",
            {"value0": command},
        )


def _check_artifact_options(args: argparse.Namespace) -> None:
    for name in ("bytes", "width", "height", "frames"):
        low, high = getattr(args, "min_" + name), getattr(args, "max_" + name)
        minimum = 0 if name == "bytes" else 1
        if (low is not None and low < minimum) or (high is not None and high < max(minimum, low or 0)):
            raise argument_error("invalid verification range", "invalid_value", option="--min-" + name)
    if any(v is not None and v <= 0 for v in (args.max_seconds, args.max_read_bytes)):
        raise argument_error("verification limits must be positive", "invalid_value", option="--max-seconds")
    if args.decode in ("all", "unverified") and args.level in ("size", "presence"):
        raise argument_error("decoding requires hash verification", "invalid_value", option="--decode")
    if args.input_file is not None and (
        args.input_file.anchor or not args.input_file.parts or ".." in args.input_file.parts
    ):
        raise argument_error("use an output-relative path", "invalid_value", option="--file")


def _check_verification_values(args: argparse.Namespace, command: str) -> None:
    if command in {"verify artifacts", "verify workflow"}:
        _check_artifact_options(args)
    if command in {"verify logs", "verify artifacts"}:
        _check_verification_path(Path(args.target), "path")
    if command == "verify artifacts":
        if not args.run_id:
            raise argument_error("verify artifacts requires --run-id", "missing_value", option="--run-id")
        try:
            if str(UUID(args.run_id)) != args.run_id:
                raise ValueError
        except ValueError as exc:
            raise argument_error("invalid run ID", "invalid_value", option="--run-id") from exc
    if command == "verify workflow":
        try:
            if str(UUID(args.target)) != args.target:
                raise ValueError
        except ValueError as exc:
            raise classified(
                argument_error("RUN_ID must be a canonical UUID", "invalid_value", argument="target"),
                "core_run_id_must_be_a_canonical_uuid_bbfbca0b",
                {},
            ) from exc
        if args.source_dir is None:
            raise classified(
                argument_error("verify workflow requires --source-dir", "missing_value", option="--source-dir"),
                "cli_verify_workflow_requires_source_dir",
                {},
            )
        _check_verification_path(args.source_dir, "--source-dir")


def _check_prune_logs_values(args: argparse.Namespace, command: str) -> None:
    if command != "state workflow prune-logs":
        return
    if args.run_id is None and args.before is None:
        raise classified(
            argument_error("prune-logs requires --run-id or --before", "missing_value"),
            "cli_workflow_log_selector_required",
            {},
        )
    if args.run_id is not None:
        try:
            if str(UUID(args.run_id)) != args.run_id:
                raise ValueError
        except ValueError as exc:
            raise classified(
                argument_error("RUN_ID must be a canonical UUID", "invalid_value", option="--run-id"),
                "core_run_id_must_be_a_canonical_uuid_bbfbca0b",
                {},
            ) from exc
    if args.before is not None:
        try:
            before = datetime.fromisoformat(args.before)
            if before.tzinfo is None:
                raise ValueError
            args.workflow_logs_before = before.astimezone(UTC)
        except (ValueError, OverflowError) as exc:
            raise classified(
                argument_error(
                    "--before requires an ISO 8601 datetime with an offset", "invalid_value", option="--before"
                ),
                "cli_workflow_log_before_datetime",
                {},
            ) from exc


def _check_verification_path(path: Path, argument: str) -> None:
    # Unsafe existing nodes are findings (exit 5), rather than syntax errors (exit 2).
    if not path.is_absolute() or ".." in path.parts:
        raise classified(
            argument_error("verification requires an absolute path without ..", "invalid_value", argument=argument),
            "core_verification_requires_an_absolute_path_without_31bb9c76",
            {},
        )


def _check_workflow_target_values(args: argparse.Namespace, command: str) -> None:
    if command not in {"state workflow targets", "state workflow set", "state workflow reset"}:
        return
    selected = sum((args.target is not None, args.url_regex is not None, args.all_targets))
    if selected > 1:
        raise classified(
            argument_error("choose TARGET_URL, --url-regex or --all-matching-targets", "option_conflict"),
            "cli_choose_workflow_target_selector",
            {},
        )
    if command != "state workflow targets" and selected == 0:
        raise classified(
            argument_error("state changes require TARGET_URL, --url-regex or --all-matching-targets", "missing_value"),
            "cli_workflow_target_selector_required",
            {},
        )
    if command == "state workflow set" and args.status is None:
        raise classified(
            argument_error("set requires --status", "missing_value", option="--status"),
            "core_set_requires_status_13101f3a",
            {},
        )
    for kind, name, value in (
        ("argument", "target", args.target),
        ("option", "--filter-workflow-url", args.filter_workflow_url),
        ("option", "--query-targets-from-workflow-url", args.query_targets_from_workflow_url),
    ):
        if value is not None and not is_http_url(value):
            raise classified(
                argument_error(f"{name} requires an absolute HTTP(S) URL", "invalid_value", **{kind: name}),
                "core_requires_an_absolute_http_s_url_06c8292f",
                {"value0": name},
            )
    if args.url_regex is not None:
        try:
            re.compile(args.url_regex)
        except re.error:
            raise classified(
                argument_error("invalid URL regular expression", "invalid_value", option="--url-regex"),
                "core_invalid_url_regular_expression_cafd68c8",
                {},
            ) from None


def _check_image_output(args: argparse.Namespace) -> None:
    quality = getattr(args, "image_quality", None)
    if quality is not None:
        if type(quality) is not int or not 0 <= quality <= 100:
            raise classified(
                argument_error("--image-quality must be between 0 and 100", "invalid_value", option="--image-quality"),
                "core_image_quality_must_be_between_0_and_100_c35ea9e7",
                {},
            )
        if getattr(args, "image_format", None) == "ORIGINAL":
            raise classified(
                argument_error(
                    "--image-quality cannot be combined with --image-format ORIGINAL",
                    "option_conflict",
                    options=["--image-format", "--image-quality"],
                ),
                "core_image_quality_cannot_be_combined_with_image_format_orig_220ca8a8",
                {},
            )


def _check_values(
    args: argparse.Namespace, command: str
) -> tuple[PluginConfigOverrides, PluginDownloadPolicyOverrides]:
    _check_verification_values(args, command)
    _check_prune_logs_values(args, command)
    _check_workflow_target_values(args, command)
    if hasattr(args, "url") and not is_http_url(args.url):
        raise classified(
            argument_error("URL must be an absolute HTTP(S) URL with a host", "invalid_value", argument="url"),
            "core_url_must_be_an_absolute_http_s_url_with_a_host_419d8d10",
            {},
        )
    _check_empty_values(args, command)
    for name, positive in (
        ("limit", True),
        ("workflow_retries", False),
        ("workflow_retry_delay", False),
        ("workflow_retry_timeout", True),
    ):
        value = getattr(args, name, None)
        if value is not None and numeric_value_error(
            value, positive=positive, integer=name in {"limit", "workflow_retries"}
        ):
            option = "--" + name.replace("_", "-")
            condition = "positive" if positive else "non-negative"
            raise classified(
                argument_error(f"{option} must be {condition} and finite", "invalid_value", option=option),
                "core_must_be_and_finite_c3dce883",
                {"value0": option, "value1": condition},
            )
    for name in ("profile", "profile_name"):
        value = getattr(args, name, None)
        if value is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise classified(
                argument_error(
                    "profile name must contain only letters, numbers, '_' or '-'",
                    "invalid_value",
                    **({"argument": "profile_name"} if name == "profile_name" else {"option": "--profile"}),
                ),
                "core_profile_name_must_contain_only_letters_numbers_or_9aff1ae4",
                {},
            )
    host = getattr(args, "host", None)
    if host is not None:
        try:
            if "://" in host:
                if not is_http_url(host):
                    raise ValueError
            else:
                normalize_host(host)
        except (ConfigurationError, ValueError) as exc:
            raise classified(
                argument_error("--host requires a bare host or absolute HTTP(S) URL", "invalid_value", option="--host"),
                "core_host_requires_a_bare_host_or_absolute_http_s_url_044a9b94",
                {},
            ) from exc
    _check_paths(args, command)
    if getattr(args, "directory_format", None) is not None and _option_has_effect("directory-format", args, command):
        try:
            Output(directory_format=args.directory_format)
        except ValidationError as exc:
            raise classified(
                argument_error(
                    "--directory-format contains unsupported or image-only format tokens",
                    "invalid_value",
                    option="--directory-format",
                ),
                "core_directory_format_contains_unsupported_or_image_only_for_f596b97a",
                {},
            ) from exc
    _check_image_output(args)
    from .setup import _download_policy_overrides, _runtime_overrides

    plugin_config = _runtime_overrides(args)
    policies = _download_policy_overrides(args)
    for policy in policies.values():
        try:
            PluginDownloadPolicy.model_validate(policy)
        except ValidationError as exc:
            diagnostic = diagnostic_for(validation_diagnostic(exc.errors()[0], model=PluginDownloadPolicy))
            assert diagnostic is not None
            options = [
                "--" + name
                for name in _OPTION_NAMES
                if name in {"plugin-download-policy", "plugin-download-policy-file"}
                and getattr(args, name.replace("-", "_"), [])
            ]
            raise argument_error(
                "plugin download policy: " + diagnostic.message,
                "invalid_value",
                options=options,
                field=diagnostic.details["field"],
            ) from exc
    return plugin_config, policies


def _option_has_effect(name: str, args: argparse.Namespace, command: str) -> bool:
    option = _OPTIONS_BY_NAME.get(name)
    if option is None:
        return False
    scope = command
    if command == "download":
        if getattr(args, "inspect_only", False):
            scope = "download --inspect-only"
        elif getattr(args, "refresh_update_snapshot", False):
            scope = "download --refresh-update-snapshot"
    return scope not in option.no_effect


def validate_arguments(args: argparse.Namespace) -> PreparedCommand:
    """Validate before configuration resolution or any execution side effect."""
    command = _command_path(args)
    if command == "cli":
        raise classified(
            argument_error("a command or absolute HTTP(S) URL is required", "missing_command", argument="command"),
            "core_a_command_or_absolute_http_s_url_is_required_37d665f7",
            {},
        )
    explicit = _explicit_options(args)
    allowed = _allowed_options(args, command)
    for name in _OPTION_NAMES:
        if name in explicit and name not in allowed:
            option = "--" + name
            displayed_command = (
                "download --inspect-only (inspect)"
                if command == "download" and getattr(args, "inspect_only", False)
                else command
            )
            raise classified(
                argument_error(
                    f"{option} is not valid for {displayed_command}",
                    "option_scope",
                    option=option,
                    command=displayed_command,
                ),
                "core_is_not_valid_for_cd21ef55",
                {"value0": option, "value1": displayed_command},
            )
    _check_target_query_options(args, command, explicit)
    _check_conflicts(args, explicit)
    value_errors = getattr(args, "_value_errors", ())
    if value_errors:

        def priority(error: BaseException) -> int:
            diagnostic = diagnostic_for(error)
            option = str(diagnostic.details.get("option", "")) if diagnostic is not None else ""
            return _OPTION_NAMES.index(option.removeprefix("--"))

        raise min(value_errors, key=priority)
    plugin_config, policies = _check_values(args, command)
    name = command.split(" ", 1)[0]
    from ..configuration.runtime_configuration import validate_runtime_auth_changes
    from .setup import _plugin_option_overrides

    replacements = _plugin_option_overrides(args, "auth_binding_replace", "bindings", replace_entries=True)
    patches = _plugin_option_overrides(args, "auth_policy_patch", "patch")
    validate_runtime_auth_changes(replacements, patches)
    return PreparedCommand(name, command_arguments(name, args), plugin_config, policies, replacements, patches)
