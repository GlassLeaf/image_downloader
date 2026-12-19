"""CLI dispatch and process exit boundary."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from typing import cast

from .._termination import cli_termination
from ..bootstrap import main as main
from .config import ConfigCommandHandler
from .context import CommandExecutionContext, execution_context
from .cookie import CookieCommandHandler
from .credentials import CredentialCommandHandler, VaultCommandHandler
from .doctor import DoctorCommandHandler
from .download import DownloadCommandHandler
from .inspect import InspectCommandHandler
from .outcome import CommandOutcome, json_mode
from .parser import _CliArgumentParser, build_parser
from .plugin import PluginCommandHandler
from .prepared import CommandHandler, DownloadArguments, WorkflowArguments
from .state import StateCommandHandler
from .validation import validate_arguments
from .verify import VerifyCommandHandler
from .workflow import WorkflowCommandHandler

_COMMAND_HANDLERS: Mapping[str, CommandHandler] = {
    "credential": CredentialCommandHandler(),
    "vault": VaultCommandHandler(),
    "download": DownloadCommandHandler(),
    "workflow": WorkflowCommandHandler(),
    "state": StateCommandHandler(),
    "verify": VerifyCommandHandler(),
    "inspect": InspectCommandHandler(),
    "cookie": CookieCommandHandler(),
    "doctor": DoctorCommandHandler(),
    "config": ConfigCommandHandler(),
    "plugin": PluginCommandHandler(),
}


async def run(args: argparse.Namespace) -> int:
    outcome = await _execute(args)
    return outcome.finish(propagate=True)


async def _execute(args: argparse.Namespace, *, process_signals: bool = False) -> CommandOutcome:
    context = execution_context()
    outcome = CommandOutcome(
        _operation_name((), args),
        json_output=json_mode(args),
        pretty=not bool(getattr(args, "json_output", False)),
    )
    with context.execution_scope(), outcome.diagnostics(), ExitStack() as resources:
        try:
            command = validate_arguments(args)
            arguments = command.arguments
            if process_signals and (
                (isinstance(arguments, WorkflowArguments) and not arguments.dry_run)
                or (
                    isinstance(arguments, DownloadArguments)
                    and not arguments.inspect_only
                    and not arguments.refresh_update_snapshot
                )
            ):
                resources.enter_context(cli_termination())
            outcome.no_shutdown()
            status = await _COMMAND_HANDLERS[command.name].handle(command, outcome)
            if outcome.execution.result is None and outcome.execution.failure is None:
                outcome.set_result({}, status)
        except BaseException as error:
            if context.error is not None:
                context.error(error)
            outcome.fail(error)
    return outcome


def _operation_name(argv: Sequence[str], parsed: argparse.Namespace | None = None) -> str:
    handler = getattr(parsed, "command_handler", None) if parsed is not None else None
    if handler in _COMMAND_HANDLERS:
        return str(handler)
    return "cli"


def _main(argv: Sequence[str] | None = None, *, context: CommandExecutionContext | None = None) -> int:
    with (context or execution_context()).activate():
        return _main_in_context(argv)


def _main_in_context(argv: Sequence[str] | None = None) -> int:
    from .._cli_context import output_context

    source = tuple(sys.argv[1:] if argv is None else argv)
    context = execution_context()
    parsed: argparse.Namespace | None = None
    initial_operation, json_output = output_context(source)
    parser: _CliArgumentParser | None = None
    try:
        parser = cast(_CliArgumentParser, build_parser())
        parser.structured_errors = True
        parsed = parser.parse_args(source)
        json_output = json_mode(parsed)
        outcome = asyncio.run(_execute(parsed, process_signals=True))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        if context.error is not None:
            context.error(exc)
        outcome = CommandOutcome(
            _operation_name(source, parsed) if parsed is not None else getattr(parser, "operation", initial_operation),
            json_output=json_output or getattr(parser, "json_error_mode", False),
        )
        outcome.fail(exc)
    try:
        if context.outcome is not None:
            context.outcome(outcome)
        return outcome.finish()
    except KeyboardInterrupt:
        return 130
