"""Workflow state administration, history display and retention cleanup."""

from __future__ import annotations

import asyncio
import sys
from dataclasses import asdict
from functools import partial

from .._diagnostic import classified
from ..application.workflow_recording import SIZE_WARNING
from ..application.workflow_state import WorkflowStateService
from ..configuration.paths import resolve_paths
from ..diagnostic_rendering import history_display
from ..exceptions import ConfigurationError
from ..models import WorkflowStateView
from ..storage.transactions import finish_transaction
from ..storage.workflow_history import run_payload as stored_run_payload
from ..storage.workflow_log_maintenance import WorkflowLogMaintenance
from .outcome import CommandOutcome
from .prepared import PreparedCommand, StateArguments
from .setup import _config_for
from .state_formatting import print_state


def run_payload(record) -> dict[str, object]:
    from typing import cast

    return cast(dict[str, object], history_display(stored_run_payload(record)))


def state_payload(view: WorkflowStateView) -> dict[str, object]:
    return {
        "plugin_id": view.plugin_id,
        "feed_key": view.feed_key,
        "source_url": view.source_url,
        "state_available": view.checked_at is not None,
        "checked_at": view.checked_at.isoformat() if view.checked_at else None,
        "items": [{**asdict(i.candidate), "completed": i.completed, "status": i.status} for i in view.items],
        "summary": {
            "candidates": len(view.items),
            "completed": sum(i.completed for i in view.items),
            "unfinished": sum(not i.completed for i in view.items),
            "pending": sum(i.status == "pending" for i in view.items),
            "cancelled": sum(i.status == "cancelled" for i in view.items),
        },
        "latest_run": run_payload(view.latest_run) if view.latest_run else None,
    }


class StateCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        args = command.arguments
        assert isinstance(args, StateArguments)
        tokens = args.command_args
        if not tokens or tokens[0] != "workflow":
            raise classified(
                ConfigurationError("state requires workflow list|show|history|run|prune|targets|set|reset"),
                "core_state_requires_workflow_list_show_history_run_prune_tar_3ed5e89b",
                {},
                phase="command_initialization",
            )
        action = tokens[1] if len(tokens) > 1 else "list"
        if action in {"targets", "set", "reset"}:
            from .workflow_targets import workflow_targets_command

            return await workflow_targets_command(args, outcome)
        if action == "prune-logs":
            return await _prune_logs(args, outcome)
        values = tokens[2:]
        if action not in {"list", "show", "history", "run", "prune"}:
            raise classified(
                ConfigurationError("unknown workflow state action"),
                "core_unknown_workflow_state_action_c96b3743",
                {},
                phase="command_initialization",
            )
        if (
            (action in {"show", "run"} and len(values) != 1)
            or (action == "history" and len(values) > 1)
            or (action in {"list", "prune"} and values)
        ):
            raise classified(
                ConfigurationError("invalid workflow state arguments"),
                "core_invalid_workflow_state_arguments_14d65ffd",
                {},
                phase="command_initialization",
            )
        if args.dry_run and action != "prune":
            raise classified(
                ConfigurationError("--dry-run is only valid for workflow or state workflow prune"),
                "core_dry_run_is_only_valid_for_workflow_or_state_workflow_pr_a37c6467",
                {},
                phase="command_initialization",
            )
        limit = args.limit
        if limit is not None and (action != "history" or limit < 1):
            raise classified(
                ConfigurationError("--limit requires history and a positive integer"),
                "core_limit_requires_history_and_a_positive_integer_bb1bf282",
                {},
                phase="command_initialization",
            )
        if action in {"run", "prune"} and args.plugin_id is not None:
            raise classified(
                ConfigurationError("--plugin is not valid for run or prune"),
                "core_plugin_is_not_valid_for_run_or_prune_bfbc25a6",
                {},
                phase="command_initialization",
            )
        config, _, _, _ = _config_for(args, None, rewrite_user_layers=False)
        payload: dict[str, object] = {"operation": "state", "resource": "workflow", "action": action}
        service = WorkflowStateService(config)
        status = 0
        if action in {"list", "show"}:
            if action == "show":
                views = await asyncio.to_thread(service.get_workflow, values[0], plugin_id=args.plugin_id)
            else:
                views = await asyncio.to_thread(service.list_workflows, plugin_id=args.plugin_id)
            payload["workflows"] = [state_payload(v) for v in views]
            status = 1 if action == "show" and not views else 0
        elif action == "history":
            runs = await asyncio.to_thread(service.list_runs, *values, plugin_id=args.plugin_id, limit=limit or 20)
            payload["runs"] = [run_payload(r) for r in runs]
            if values and not runs:
                found = await asyncio.to_thread(service.get_workflow, values[0], plugin_id=args.plugin_id)
                status = 0 if found else 1
        elif action == "run":
            run = await asyncio.to_thread(service.get_run, values[0])
            payload["run"] = run_payload(run) if run else None
            status = 0 if run else 1
        else:
            # A started atomic cleanup settles before cancellation propagates.
            pruned = await finish_transaction(partial(service.prune_history, dry_run=args.dry_run))
            payload["prune"] = asdict(pruned)
            if pruned.over_limit:
                print(f"warning: {SIZE_WARNING}", file=sys.stderr)
        payload = dict(payload, not_found=True) if status else payload
        return outcome.set_result(payload, status, text=lambda: print_state(payload))


async def _prune_logs(args: StateArguments, outcome: CommandOutcome) -> int:
    config, _, _, _ = _config_for(args, None, rewrite_user_layers=False)
    maintenance = WorkflowLogMaintenance(resolve_paths(config)["profile"])
    result = await finish_transaction(
        partial(maintenance.prune, run_id=args.run_id, before=args.workflow_logs_before, dry_run=args.dry_run)
    )
    payload = {
        "operation": "state",
        "resource": "workflow",
        "action": "prune-logs",
        "prune_logs": {
            **asdict(result),
            "profile": config.profile.default,
            "file_count": len(result.files),
            "total_bytes": sum(item.size_bytes or 0 for item in result.files),
            "deleted_bytes": sum(item.size_bytes or 0 for item in result.files if item.status == "deleted"),
        },
    }
    return outcome.set_result(payload, int(result.busy or result.failed), text=lambda: print_state(payload))
