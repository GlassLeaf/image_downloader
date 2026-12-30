from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NoReturn, cast

from .._cli_context import output_context
from .._cli_help import walk_parsers
from .._diagnostic import classified
from ..diagnostics import argument_error, safe_option
from ..exceptions import ArgumentError
from .argument_rules import _check_conflicts, is_http_url
from .help import format_help as scoped_help
from .options import OPTIONS, OptionDefinition

_COMMAND_NAMES = frozenset(
    (
        "download",
        "workflow",
        "inspect",
        "config",
        "plugin",
        "doctor",
        "cookie",
        "state",
        "verify",
        "credential",
        "vault",
    )
)


def _negative_number(value: str) -> bool:
    return bool(
        re.fullmatch(r"-(?:\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|inf|nan)", value, re.IGNORECASE)
    )


class _CliArgumentParser(argparse.ArgumentParser):
    structured_errors = False
    json_error_mode = False
    operation = "cli"
    _positionals_only = False
    _defer_value_errors = False
    _help_path: tuple[str, ...] = ()
    _help_options: tuple[OptionDefinition, ...] = ()
    _help_prog = ""
    _help_modes: frozenset[str] = frozenset()

    def format_help(self) -> str:
        if not self._help_prog:
            return super().format_help()
        return scoped_help(self, self._help_path, self._help_options, prog=self._help_prog, modes=self._help_modes)

    def _show_help(self, target: argparse.ArgumentParser, explicit: Sequence[str]) -> NoReturn:
        selected = cast(_CliArgumentParser, target)
        selected._help_modes = frozenset(option.removeprefix("--") for option in explicit)
        try:
            selected.print_help()
        finally:
            selected._help_modes = frozenset()
        self.exit(0)

    def _parse_optional(self, arg_string):
        return None if self._positionals_only else super()._parse_optional(arg_string)

    def _invalid_option_value(self, action: argparse.Action) -> ArgumentError:
        option = action.option_strings[0]
        details: dict[str, object] = {"option": option}
        message = f"invalid value for {option}"
        if action.choices is not None:
            details["choices"] = list(action.choices)
            message += "; choose from: " + ", ".join(str(value) for value in action.choices)
        elif action.type in {int, float}:
            message += "; an integer is required" if action.type is int else "; a number is required"
        return argument_error(message, "invalid_value", **details)

    def _get_value(self, action, arg_string):
        try:
            return super()._get_value(action, arg_string)
        except argparse.ArgumentError:
            if not self._defer_value_errors:
                raise
            self._value_errors.append(self._invalid_option_value(action))
            return arg_string

    def _check_value(self, action, value):
        if isinstance(action, argparse._SubParsersAction) and value not in action.choices:
            # Use core-owned grammar, independent of argparse's version and
            # locale-specific rendering of the rejected value and choices.
            choices = list(action.choices)
            raise classified(
                argument_error(
                    "unknown command or subcommand; choose from: " + ", ".join(choices),
                    "unknown_command",
                    argument="command",
                    choices=choices,
                ),
                "argument_unknown_command",
                {"choices": ", ".join(choices)},
            )
        if self._defer_value_errors and action.choices is not None and value not in action.choices:
            self._value_errors.append(self._invalid_option_value(action))
            return
        super()._check_value(action, value)

    def __init__(self, *args, **kwargs):
        kwargs["allow_abbrev"] = False
        super().__init__(*args, **kwargs)

    def _scan(self, source: Sequence[str]) -> tuple[list[str], list[str], list[str], bool]:
        options: list[str] = []
        words: list[str] = []
        explicit: list[str] = []
        index = 0
        while index < len(source):
            token = source[index]
            if token == "--":
                words.extend(source[index + 1 :])
                break
            if token in {"--help", "-h"}:
                return options, words, explicit, True
            name, separator, _ = token.partition("=")
            action = self._option_string_actions.get(name)
            if not token.startswith("-") or token == "-":
                words.append(token)
                index += 1
                continue
            if action is None:
                option = safe_option(token)
                raise classified(
                    argument_error(f"unrecognized option: {option}", "unknown_option", option=option),
                    "core_unrecognized_option_16b1bdc6",
                    {"value0": option},
                )
            explicit.append(action.option_strings[0])
            options.append(token)
            if action.nargs != 0 and not separator:
                if index + 1 == len(source) or (
                    source[index + 1].startswith("-") and not _negative_number(source[index + 1])
                ):
                    raise classified(
                        argument_error(f"{name} requires a value", "missing_value", option=name),
                        "core_requires_a_value_6892b721",
                        {"value0": name},
                    )
                options[-1] = f"{token}={source[index + 1]}"
                index += 1
            index += 1
        return options, words, explicit, False

    def _context(self, source: Sequence[str]) -> None:
        self.operation, self.json_error_mode = output_context(source)

    def _help_target(self, words: Sequence[str], *, strict: bool = True) -> argparse.ArgumentParser:
        target: argparse.ArgumentParser = self
        for word in words:
            sub = next((a for a in target._actions if isinstance(a, argparse._SubParsersAction)), None)
            if sub is None or word not in sub.choices:
                if not strict and target is not self:
                    return target
                choices = sorted(sub.choices) if sub is not None else []
                raise classified(
                    argument_error("unknown or excess help target", "help_target", argument="command", choices=choices),
                    "core_unknown_or_excess_help_target_71369d98",
                    {},
                )
            target = sub.choices[word]
        return target

    def _grammar_parsers(self) -> list[_CliArgumentParser]:
        parsers = [self]
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                for child in action.choices.values():
                    parsers.extend(child._grammar_parsers())
        return parsers

    def parse_args(self, args=None, namespace=None):
        source = list(sys.argv[1:] if args is None else args)
        self.json_error_mode = False
        self.operation = "cli"
        self._context(source)
        try:
            options, words, explicit, help_requested = self._scan(source)
            if words and words[0] == "help":
                target = self._help_target(words[1:])
                # Check option syntax preceding help without executing anything.
                argparse.ArgumentParser.parse_known_args(self, options, namespace)
                self._show_help(target, explicit)
            if help_requested:
                argparse.ArgumentParser.parse_known_args(self, options, namespace)
                help_words = ["download", *words] if words and is_http_url(words[0]) else words
                self._show_help(self._help_target(help_words, strict=False), explicit)
            if words and is_http_url(words[0]):
                words.insert(0, "download")
            # Options are parsed once, independently of the positional hierarchy.
            grammar = self._grammar_parsers()
            for parser in grammar:
                parser._positionals_only = True
            try:
                parsed = super().parse_args(words, namespace)
            finally:
                for parser in grammar:
                    parser._positionals_only = False
            self._value_errors: list[ArgumentError] = []
            self._defer_value_errors = True
            try:
                parsed, _ = argparse.ArgumentParser.parse_known_args(self, options, parsed)
            finally:
                self._defer_value_errors = False
            parsed._value_errors = tuple(self._value_errors)
            parsed._explicit_options = frozenset(explicit)
            parsed._option_order = tuple(explicit)
            empty_values = {token.partition("=")[0]: token.partition("=")[2] == "" for token in options if "=" in token}
            parsed._empty_options = frozenset(name for name, empty in empty_values.items() if empty)
            parsed.config_explicit = "--config" in explicit
            parsed.command_args = _compatibility_command_args(parsed)
            if not self.structured_errors:
                _check_conflicts(parsed, {option.removeprefix("--") for option in explicit}, syntax_only=True)
                if self._value_errors:
                    raise self._value_errors[0]
            return parsed
        except ArgumentError as exc:
            if self.structured_errors:
                raise
            self.exit(2, f"error [argument_error]: {exc}\n")

    def error(self, message: str) -> NoReturn:
        # argparse embeds raw invalid values in its messages. Retain grammar
        # labels and registry choices, never those values.
        if message.startswith("the following arguments are required:"):
            argument = message.split(":", 1)[1].strip()
            raise classified(
                argument_error(f"required argument missing: {argument}", "missing_argument", argument=argument),
                "core_required_argument_missing_1c9c3b93",
                {"value0": argument},
            )
        option = next((name for name in self._option_string_actions if message.startswith(f"argument {name}:")), None)
        if option is not None:
            option_choices = self._option_string_actions[option].choices
            details: dict[str, object] = {"option": option}
            if option_choices is not None:
                details["choices"] = list(option_choices)
            raise classified(
                argument_error(f"invalid value for {option}", "invalid_value", **details),
                "core_invalid_value_for_9a094431",
                {"value0": option},
            )
        raise classified(
            argument_error("unexpected positional argument", "unexpected_argument", argument="positional"),
            "core_unexpected_positional_argument_0ddd9629",
            {},
        )


def _compatibility_command_args(args: argparse.Namespace) -> list[str]:
    command = getattr(args, "command", None)
    action = getattr(args, "action", None)
    if command == "config":
        if getattr(args, "configuration_words", None):
            result = list(args.configuration_words)
            for member in ("configuration_plugin_id", "configuration_name", "configuration_value"):
                if getattr(args, member, None) is not None:
                    result.append(getattr(args, member))
            return result
        result = [action] if action else []
        if action == "profile":
            result.extend([args.profile_action, args.profile_name])
        elif action == "init" and args.destination is not None:
            result.append(args.destination)
        return result
    if command == "verify":
        return [args.verify_resource, args.target]
    if command == "plugin":
        return [action] + ([args.target] if getattr(args, "target", None) is not None else [])
    if command == "state":
        result = ["workflow"]
        workflow_action = getattr(args, "workflow_action", None)
        if workflow_action is not None:
            result.append(workflow_action)
            if getattr(args, "target", None) is not None:
                result.append(args.target)
        return result
    return []


def _management_grammar(command: argparse.ArgumentParser, name: str) -> None:
    if name == "credential":
        kinds = command.add_subparsers(dest="credential_kind", required=True)
        for kind in ("plugin", "smtp"):
            actions = kinds.add_parser(kind).add_subparsers(dest="credential_action", required=True)
            for action in ("set", "list", "delete"):
                operation = actions.add_parser(action)
                if action != "list":
                    if kind == "plugin":
                        operation.add_argument("credential_plugin_id")
                    operation.add_argument("credential_reference")
    else:
        actions = command.add_subparsers(dest="vault_action", required=True)
        for action in ("init", "status", "backup", "restore", "rotate-key"):
            operation = actions.add_parser(action)
            if action in {"backup", "restore"}:
                operation.add_argument("vault_target", type=Path)


def _configuration_grammar(actions: Any) -> None:
    def leaf(parent, path, verbs, *, plugin=False, name=False, enabled=False):
        operations = parent.add_subparsers(required=True)
        for verb in verbs:
            parser = operations.add_parser(verb)
            parser.set_defaults(configuration_words=(*path, verb))
            if plugin:
                parser.add_argument("configuration_plugin_id", metavar="ID")
            if name:
                parser.add_argument("configuration_name", metavar="NAME")
            if enabled and verb == "set":
                parser.add_argument("configuration_value", choices=("true", "false"))

    routing = actions.add_parser("routing").add_subparsers(required=True)
    for verb in ("list", "add", "remove", "move", "clear"):
        operation = routing.add_parser(verb)
        operation.set_defaults(configuration_words=("routing", verb))
        if verb not in {"list", "clear"}:
            operation.add_argument("configuration_plugin_id", metavar="ID")
    leaf(actions.add_parser("hosts"), ("hosts",), ("set", "unset"), plugin=True, name=True)
    plugin = actions.add_parser("plugin").add_subparsers(required=True)
    for member in ("origins", "enabled"):
        leaf(plugin.add_parser(member), ("plugin", member), ("set", "unset"), plugin=True, enabled=member == "enabled")
    leaf(
        plugin.add_parser("credentials"),
        ("plugin", "credentials"),
        ("show", "set", "unset", "remove"),
        plugin=True,
        name=True,
    )
    apply = plugin.add_parser("apply")
    apply.set_defaults(configuration_words=("plugin", "apply"))
    apply.add_argument("configuration_plugin_id", metavar="ID")
    auth = plugin.add_parser("auth").add_subparsers(required=True)
    leaf(
        auth.add_parser("binding"),
        ("plugin", "auth", "binding"),
        ("show", "set", "unset", "remove"),
        plugin=True,
        name=True,
    )
    shared = actions.add_parser("auth").add_subparsers(required=True)
    leaf(shared.add_parser("target"), ("auth", "target"), ("show", "set", "unset", "remove"), name=True)
    leaf(shared.add_parser("hosts"), ("auth", "hosts"), ("set", "unset"), name=True)
    leaf(shared.add_parser("binding"), ("auth", "binding"), ("show", "set", "remove"), plugin=True, name=True)


def _workflow_target_argument(operation: argparse.ArgumentParser, action: str) -> None:
    if action == "history":
        operation.add_argument("target", nargs="?")
        return
    operation.description = (
        "Manage download target URLs returned by a plugin. "
        "--filter-workflow-url filters saved registrations; "
        "--query-targets-from-workflow-url runs the plugin's update check. "
        "Querying alone does not save state; reset changes approved statuses to pending."
    )
    operation.add_argument(
        "target",
        nargs="?",
        metavar="TARGET_URL",
        help="exact download target URL returned by a plugin, rather than the workflow input URL",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = _CliArgumentParser(prog="image-downloader", description="local plugin API v3 image downloader")
    parser.set_defaults(config_explicit=False, command=None)
    for option in OPTIONS:
        option.add_to(parser)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name in (
        "download",
        "workflow",
        "inspect",
        "doctor",
        "cookie",
        "config",
        "plugin",
        "state",
        "verify",
        "credential",
        "vault",
    ):
        command = commands.add_parser(name, help=f"{name} operations")
        command.set_defaults(command_handler=name)
        # Scoped help is rendered separately. Execution options stay registered
        # only at the root, with no competing per-level defaults.
        if name in {"download", "workflow", "inspect"}:
            command.add_argument("url")
        elif name in {"credential", "vault"}:
            _management_grammar(command, name)
        elif name == "verify":
            command.description = "Check logs, workflow results or saved image hashes."
            actions = command.add_subparsers(dest="verify_resource", required=True)
            actions.add_parser("artifacts", help="Check stored image hashes under an absolute directory").add_argument(
                "target"
            )
            actions.add_parser("logs", help="Check all recorded errors, not artifact integrity").add_argument("target")
            actions.add_parser("workflow", help="Check selected URLs and file presence using RUN_ID").add_argument(
                "target"
            )
        elif name == "cookie":
            actions = command.add_subparsers(dest="cookie_action", required=True, metavar=None)
            for action in ("export", "import", "browser-import"):
                actions.add_parser(action).add_argument("cookie_value")
        elif name == "config":
            actions = command.add_subparsers(dest="action", required=True, metavar=None)
            actions.add_parser("path")
            actions.add_parser("explain")
            actions.add_parser("validate")
            actions.add_parser("migrate")
            actions.add_parser("init").add_argument("destination", nargs="?")
            profiles = actions.add_parser("profile").add_subparsers(dest="profile_action", required=True, metavar=None)
            profiles.add_parser("init").add_argument("profile_name")
            _configuration_grammar(actions)
        elif name == "plugin":
            actions = command.add_subparsers(dest="action", required=True, metavar=None)
            actions.add_parser("list")
            for action in ("install", "trust", "revoke", "uninstall"):
                actions.add_parser(action).add_argument("target")
        elif name == "state":
            groups = command.add_subparsers(dest="state_group", required=True, metavar=None)
            actions = groups.add_parser("workflow").add_subparsers(dest="workflow_action", metavar=None)
            for action in ("list", "show", "run", "history", "prune", "prune-logs", "targets", "set", "reset"):
                operation = actions.add_parser(action)
                if action in {"show", "run"}:
                    operation.add_argument("target")
                elif action in {"history", "targets", "set", "reset"}:
                    _workflow_target_argument(operation, action)
    _bind_help(parser)
    return parser


def _bind_help(parser: argparse.ArgumentParser) -> None:
    for path, child in walk_parsers(parser):
        selected = cast(_CliArgumentParser, child)
        selected._help_path = path
        selected._help_options = OPTIONS
        selected._help_prog = parser.prog
