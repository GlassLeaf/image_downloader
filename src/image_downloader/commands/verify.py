"""Offline verification CLI; never composes a download runtime."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from ..application.artifact_verification import enhanced, verify_artifacts
from ..application.log_verification import issue, verify_logs
from ..application.workflow_state import WorkflowStateService
from ..application.workflow_verification import verify_workflow
from ..exceptions import UpdateStateError
from .outcome import CommandOutcome
from .prepared import PreparedCommand, VerifyArguments
from .setup import _config_for


class VerifyCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        args = command.arguments
        assert isinstance(args, VerifyArguments)
        resource = args.verify_resource
        if resource == "artifacts":
            assert args.run_id is not None
            config, _, _, _ = _config_for(args, None, rewrite_user_layers=False)
            artifacts = await asyncio.to_thread(verify_artifacts, Path(args.target), args.run_id, args, config)
            result = dict(
                operation="verify",
                resource=resource,
                run_id=args.run_id,
                artifacts=artifacts,
                status=artifacts["status"],
            )
            return outcome.set_result(
                result, {"passed": 0, "failed": 1, "indeterminate": 5}[artifacts["status"]], text=lambda: _print(result)
            )
        target = Path(args.target) if resource == "logs" else args.source_dir
        assert target is not None
        logs = await asyncio.to_thread(verify_logs, target)
        payload: dict[str, Any] = {"operation": "verify", "resource": resource, "logs": logs}
        states = [logs["status"]]
        if resource == "workflow":
            config, _, _, _ = _config_for(args, None, rewrite_user_layers=False)
            try:
                run = await asyncio.to_thread(WorkflowStateService(config).get_run, args.target)
                workflow = await asyncio.to_thread(verify_workflow, run, target)
            except (OSError, UpdateStateError) as error:
                workflow = verify_workflow(None, target)
                workflow["indeterminate"] = [issue("workflow_history_unreadable", error=error)]
            payload.update(run_id=args.target, workflow=workflow)
            states.append(workflow["status"])
            if enhanced(args):
                artifacts = await asyncio.to_thread(verify_artifacts, target, args.target, args, config)
                payload["artifacts"] = artifacts
                states.append(artifacts["status"])
                if (
                    workflow["no_targets"]
                    and not logs["files"]
                    and artifacts["status"] == "passed"
                    and artifacts["summary"]["total"] == 0
                    and [i["code"] for i in logs["indeterminate"]] == ["logs_not_found"]
                ):
                    states[0] = "passed"
                    logs["not_required"] = True
        status = "indeterminate" if "indeterminate" in states else "failed" if "failed" in states else "passed"
        payload["status"] = status
        return outcome.set_result(
            payload, {"passed": 0, "failed": 1, "indeterminate": 5}[status], text=lambda: _print(payload)
        )


def _print(payload: dict[str, Any]) -> None:
    print(f"verify: {payload['status']}")
    if "artifacts" in payload:
        artifacts = payload["artifacts"]
        print(f"artifacts: {payload['run_id']} ({artifacts['status']})")
        print("  " + " ".join(f"{k}={v}" for k, v in artifacts["summary"].items()))
        if "invocation_bytes" in artifacts:
            print(f"  this invocation: {artifacts['invocation_bytes']} bytes, {artifacts['elapsed_seconds']:.3f}s")
        if artifacts["incomplete"]:
            print("  incomplete: continue with --resume and the same selection")
        for finding in artifacts["issues"]:
            print(f"  {finding.get('path') or '-'}: {finding['code']}")
        if "logs" not in payload:
            return
    else:
        print("Checks recorded log errors and current file presence; image contents and integrity are not verified.")
    workflow = payload.get("workflow")
    if workflow is not None:
        print(f"workflow: {payload['run_id']} ({workflow['status']})")
        print("  " + " ".join(f"{key}={value}" for key, value in workflow["summary"].items()))
        if workflow["no_targets"]:
            print("  no download targets selected")
        for item in workflow["items"]:
            print(
                f"  {item['status']}: {item['url'] or item['url_key']} saved={item['saved']} skipped={item['skipped']}"
            )
            _print_issues(item["errors"] + item["indeterminate"])
        _print_issues(workflow["errors"] + workflow["indeterminate"])
        for item in workflow.get("reference", []):
            print(f"  reference only: {item['url']} {item['status']} saved={item['saved']} skipped={item['skipped']}")
    logs = payload["logs"]
    if logs.get("not_required"):
        print("logs: no targets, chapter logs not required")
        return
    print("logs: all history under the supplied target, including other runs")
    print("  " + " ".join(f"{key}={value}" for key, value in logs["summary"].items()))
    if logs["status"] == "passed":
        print("  no recorded log errors")
    for file in logs["files"]:
        _print_issues(file["errors"] + file["indeterminate"])
    _print_issues(logs["indeterminate"])


def _print_issues(issues: list[dict[str, Any]]) -> None:
    for item in issues:
        location = str(item["path"] or "-")
        if item["line"] is not None:
            location += ":" + str(item["line"])
        print(f"    {location}: {item['code']}: {item['message']}")
