"""Best-effort history recording that never replaces a workflow outcome."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from .._diagnostic import has_notice, notice
from .._termination import cancellation_exit_code
from ..configuration.models import AppConfig
from ..configuration.paths import resolve_paths
from ..exceptions import WorkflowCancelledError
from ..models import WorkflowResult, WorkflowRunRecord
from ..privacy.log_safety import safe_url
from ..storage.filesystem import FileSystem
from ..storage.source_identity import source_key
from ..storage.transactions import settle_operation
from ..storage.workflow_history import RetentionStatus, WorkflowHistoryStore
from ..storage.workflow_log_maintenance import WorkflowLogMaintenance
from .workflow_reporting import history_details

SAVE_WARNING = "workflow history could not be saved; execution result is unchanged"
SIZE_WARNING = "workflow history exceeds its size limit; consider pruning, increasing the limit or archiving history"


def warn_history(message: str) -> None:
    if message == SAVE_WARNING and has_notice("workflow_recording"):
        return
    try:
        print(f"warning: {message}", file=sys.stderr)
    except Exception:
        pass


def _retention_warning(label: str, status: RetentionStatus, command: str) -> str | None:
    reasons = []
    if status.expired:
        reasons.append("records have reached the configured age limit")
    if status.over_limit:
        reasons.append("total size exceeds the configured limit")
    if not reasons:
        return None
    return f"{label}: {' and '.join(reasons)}. Use the same configuration and data root to run {command}"


def _history_advisory(config: AppConfig, status: RetentionStatus) -> str | None:
    return _retention_warning(
        "workflow history",
        status,
        f"image-downloader state workflow prune --profile={config.profile.default} --dry-run",
    )


async def check_workflow_log_retention(config: AppConfig, result: WorkflowResult) -> WorkflowResult:
    try:
        logs = WorkflowLogMaintenance(resolve_paths(config)["profile"])
        status, oldest_run_id = await asyncio.to_thread(
            logs.retention_status, config.workflow_history, now=datetime.now(UTC)
        )
    except Exception as error:
        notice(error, "workflow_log_maintenance")
        return result
    if oldest_run_id is None:
        return result
    command = (
        f"image-downloader state workflow prune-logs --profile={config.profile.default} "
        f"--run-id {oldest_run_id} --dry-run"
    )
    return replace(result, workflow_log_warning=_retention_warning("workflow logs", status, command))


def emit_retention_warnings(result: WorkflowResult) -> None:
    if result.history_saved and result.history_warning:
        warn_history(result.history_warning)
    if result.workflow_log_warning:
        warn_history(result.workflow_log_warning)


async def record_result(
    config: AppConfig,
    result: WorkflowResult,
    plugin_id: str | None,
    started_at: datetime,
    exit_code: int,
    output_root: Path,
) -> WorkflowResult:
    assert result.run_id is not None
    try:
        store = WorkflowHistoryStore(FileSystem(resolve_paths(config)["state"]), config.workflow_history)
        record = WorkflowRunRecord(
            result.run_id,
            plugin_id,
            source_key(result.source_url),
            safe_url(result.source_url),
            started_at,
            max(started_at, datetime.now(UTC)),
            exit_code,
            history_details(result, output_root),
        )
        warning: str | None = None

        def commit() -> None:
            nonlocal warning
            warning = _history_advisory(config, store.save(record))

        cancellation = await _settle(commit)
        if cancellation is not None:
            result = replace(result, cancelled=True, stop_error=None, history_saved=True)

            def finalize_cancel() -> None:
                nonlocal warning
                warning = _history_advisory(
                    config, store.revise(record.run_id, history_details(result, output_root), cancellation_exit_code())
                )

            try:
                await _settle(finalize_cancel)
            except (Exception, asyncio.CancelledError):
                result = replace(result, history_saved=False, history_warning=SAVE_WARNING)
                warn_history(SAVE_WARNING)
            if result.history_saved:
                result = replace(result, history_warning=warning)
            raise WorkflowCancelledError(result) from cancellation
        return replace(result, history_saved=True, history_warning=warning)
    except asyncio.CancelledError as exc:
        if isinstance(exc, WorkflowCancelledError):
            raise
        raise WorkflowCancelledError(
            replace(
                result,
                cancelled=True,
                stop_error=None,
                history_saved=False,
                history_warning=SAVE_WARNING,
            )
        ) from exc
    except Exception as diagnostic_error:
        notice(diagnostic_error, "workflow_recording")
        warn_history(SAVE_WARNING)
        return replace(result, history_saved=False, history_warning=SAVE_WARNING)


async def revise_result(config: AppConfig, result: WorkflowResult, exit_code: int, output_root: Path) -> WorkflowResult:
    if result.run_id is None or not result.history_saved:
        return result
    saved_run_id = result.run_id
    try:
        store = WorkflowHistoryStore(FileSystem(resolve_paths(config)["state"]), config.workflow_history)
        warning: str | None = None

        def commit() -> None:
            nonlocal warning
            warning = _history_advisory(
                config, store.revise(saved_run_id, history_details(result, output_root), exit_code)
            )

        cancellation = await _settle(commit)
        if cancellation is not None:
            result = replace(result, cancelled=True, stop_error=None, history_saved=True)
            run_id = result.run_id
            assert run_id is not None

            def finalize_cancel() -> None:
                nonlocal warning
                warning = _history_advisory(
                    config, store.revise(run_id, history_details(result, output_root), cancellation_exit_code())
                )

            try:
                await _settle(finalize_cancel)
            except (Exception, asyncio.CancelledError):
                result = replace(result, history_saved=False, history_warning=SAVE_WARNING)
                warn_history(SAVE_WARNING)
            if result.history_saved:
                result = replace(result, history_warning=warning)
            raise WorkflowCancelledError(result) from cancellation
        return replace(result, history_saved=True, history_warning=warning)
    except asyncio.CancelledError as exc:
        if isinstance(exc, WorkflowCancelledError):
            raise
        raise WorkflowCancelledError(
            replace(
                result,
                cancelled=True,
                stop_error=None,
                history_saved=False,
                history_warning=SAVE_WARNING,
            )
        ) from exc
    except Exception as diagnostic_error:
        notice(diagnostic_error, "workflow_recording")
        warn_history(SAVE_WARNING)
        return replace(result, history_saved=False, history_warning=SAVE_WARNING)


async def _settle(function: Callable[[], None]) -> asyncio.CancelledError | None:
    """History keeps cancellation primary even when the recording write fails."""
    settled = await settle_operation(asyncio.to_thread(function))
    settled.raise_interruption()
    if settled.error is not None:
        if settled.cancellation is not None and isinstance(settled.error, Exception):
            notice(settled.error, "workflow_recording")
            warn_history(SAVE_WARNING)
            raise settled.cancellation from None
        raise settled.error
    return settled.cancellation
