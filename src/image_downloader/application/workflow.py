"""Workflow coordination, refresh rounds, and invocation-local image retries."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from typing import Literal
from uuid import uuid4

from .._diagnostic import classified
from ..configuration.paths import resolve_paths
from ..exceptions import (
    AuthenticationError,
    ConfigurationError,
    ExistingFileConflictError,
    ImageProcessingError,
    PluginError,
    RequestError,
    StorageError,
    WorkflowRetryTimeoutError,
    error_info_for,
)
from ..models import (
    UpdateChange,
    UpdateResult,
    UpdateSnapshot,
    WorkflowAttemptResult,
    WorkflowItemResult,
    WorkflowResult,
    WorkflowRoundResult,
)
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.events import EventName, EventPayload
from ..observability.scope import OperationDiagnosticsScope
from ..storage.workflow import WorkflowState, finish_transaction
from ..storage.workflow_log_maintenance import WorkflowLogMaintenance
from ..storage.workflow_logging import WorkflowLogWriter, item_summary
from .artifact_recording import recording
from .requests import DownloadRequest, UpdateCheckRequest, WorkflowRequest
from .workflow_finalizer import WorkflowFinalizer
from .workflow_retry import ImageLedger
from .workflow_runtime import SelectedOperation, WorkflowExecutionRuntime, WorkflowRuntime


class _WorkflowExecution:
    def __init__(self, runtime: WorkflowExecutionRuntime, request: WorkflowRequest) -> None:
        self.runtime, self.url, self.scope = runtime, request.url, request.download_scope
        self.overrides = request.plugin_overrides
        self.auth_access = request.plugin_auth_access_overrides
        self.auth_replacements = request.plugin_auth_access_replacements
        self.auth_patches = request.plugin_auth_access_patches
        self.fallback, self.plugin_id, self.force_plugin = (
            request.fallback_override,
            request.plugin_id,
            request.force_plugin,
        )
        self.policies, self.image_format = request.plugin_download_policy_overrides, request.image_format
        self.image_quality = request.image_quality
        self.retries, self.delay = request.workflow_retries, request.workflow_retry_delay
        self.timeout = request.workflow_retry_timeout
        self.state = WorkflowState(runtime.state.filesystem)
        self.snapshot: UpdateSnapshot | None = None
        self.changes: tuple[UpdateChange, ...] = ()
        self.items: dict[str, WorkflowItemResult] = {}
        self.ledgers: dict[str, ImageLedger] = {}
        self.rounds: list[WorkflowRoundResult] = []
        self.reported = False
        self.run_id = str(uuid4())
        self.started_at = datetime.now(UTC)
        self.feed_plugin_id: str | None = None
        self.retry_deadline: asyncio.Timeout | None = None
        self.log = WorkflowLogWriter(
            resolve_paths(runtime.config)["logs"] / "workflow",
            self.run_id,
            self.started_at,
            runtime.config.workflow_logging.progress_enabled
            if request.workflow_progress_log is None
            else request.workflow_progress_log,
        )

    def result(self, error: BaseException | None = None) -> WorkflowResult:
        return WorkflowResult(
            self.url,
            self.scope,
            self.snapshot,
            self.changes,
            tuple(self.items.values()),
            error_info_for(error) if error is not None and not isinstance(error, asyncio.CancelledError) else None,
            isinstance(error, asyncio.CancelledError),
            self.retries,
            self.delay,
            self.timeout,
            tuple(self.rounds),
            isinstance(error, WorkflowRetryTimeoutError),
            run_id=self.run_id,
            workflow_log=self.log.result,
        )

    def pending(self) -> bool:
        return any(
            item.status in {"partial", "failed", "unprocessed"} and self.ledgers[url].needs_retry(item.error)
            for url, item in self.items.items()
        )

    async def run(self) -> WorkflowResult:
        await finish_transaction(
            partial(
                self.log.start,
                {
                    "source_url": self.url,
                    "download_scope": self.scope,
                    "started_at": self.started_at.isoformat(),
                    "workflow_retries": self.retries,
                    "workflow_retry_delay": self.delay,
                    "workflow_retry_timeout": self.timeout,
                },
            )
        )
        async with self.runtime.operations.selection(
            self.url, self.overrides, self.fallback, self.plugin_id, self.force_plugin
        ) as selected:
            self.feed_plugin_id = selected.plugin_id
            return await self._run_selected(selected)

    async def _run_selected(self, selected: SelectedOperation) -> WorkflowResult:
        lock = self.state.feed_lock(selected.plugin_id, self.url)
        await lock.acquire_async()
        try:
            await finish_transaction(self.state.validate)
            await self.round(0, selected)
            if self.pending() and self.retries:
                timeout = asyncio.timeout(self.timeout)
                self.retry_deadline = timeout
                try:
                    async with timeout:
                        for number in range(1, self.retries + 1):
                            if not self.pending():
                                break
                            await finish_transaction(
                                partial(
                                    self.log.event,
                                    "retry_wait",
                                    {
                                        "round_number": number,
                                        "run_number": number + 1,
                                        "delay": self.delay,
                                    },
                                )
                            )
                            await best_effort_diagnostic(
                                self.runtime.logger.core,
                                "workflow_retry_wait",
                                module="workflow",
                                url=self.url,
                                count=number,
                                debug=True,
                            )
                            await asyncio.sleep(self.delay)
                            await self.round(number, selected)
                except TimeoutError as exc:
                    if not timeout.expired():
                        raise
                    error = WorkflowRetryTimeoutError()
                    if self.rounds[-1].round_number == number:
                        self.rounds[-1] = replace(self.rounds[-1], status="stopped", error=error_info_for(error))
                    else:
                        self.rounds.append(
                            WorkflowRoundResult(number, None, status="stopped", error=error_info_for(error))
                        )
                    self.reported = False
                    raise error from exc
        except BaseException as primary:
            # Preparation owns the selected instance until check() opens it.
            # Cleanup must finish before another process can acquire this feed.
            await self.runtime.operations.release_selection(selected, primary)
            raise
        finally:
            lock.release()
        return self.result()

    async def check(self, selected_plugin: SelectedOperation) -> tuple[UpdateResult, UpdateSnapshot]:
        runtime = self.runtime
        async with OperationDiagnosticsScope(
            runtime.logger, lambda: runtime.notifications.flush(source_url=self.url)
        ) as diagnostics:
            await runtime.events.emit(EventName.UPDATE_CHECK_STARTED, EventPayload(url=self.url))
            try:
                self.reported = True
                update, snapshot = await runtime.operations.check(
                    UpdateCheckRequest(
                        url=self.url,
                        plugin_overrides=self.overrides,
                        plugin_auth_access_overrides=self.auth_access,
                        plugin_auth_access_replacements=self.auth_replacements,
                        plugin_auth_access_patches=self.auth_patches,
                        fallback_override=self.fallback,
                        plugin_id=self.plugin_id,
                        force_plugin=self.force_plugin,
                        plugin_download_policy_overrides=self.policies,
                    ),
                    diagnostics,
                    selected_plugin,
                )
            finally:
                await runtime.events.emit(EventName.UPDATE_CHECK_FINISHED, EventPayload(url=self.url))
        self.reported = False
        return update, snapshot

    def prepare(self, plugin_id: str, snapshot: UpdateSnapshot, number: int) -> dict[str, tuple[str, ...]]:
        # Publish the committed preparation even when its awaiter is cancelled.
        history_absent, changes, selected = self.state.prepare_with_history(
            plugin_id, self.url, snapshot, self.scope if number == 0 else "updated"
        )
        retry_urls = {
            url
            for url in selected
            if url in self.items
            and self.items[url].status in {"partial", "failed", "unprocessed"}
            and self.ledgers[url].needs_retry(self.items[url].error)
        }
        if number:
            selected = {
                url: reasons
                for url, reasons in selected.items()
                if reasons != ("unfinished",)
                or url not in self.items
                or self.items[url].status == "removed"
                or self.ledgers[url].needs_retry(self.items[url].error)
            }
        current = {candidate.url for candidate in snapshot.candidates}
        removed = tuple(url for url, item in self.items.items() if url not in current and item.status != "removed")
        for url in removed:
            self.items[url] = replace(self.items[url], status="removed", error=None)
            del self.ledgers[url]
        for url, reasons in selected.items():
            old = self.items.get(url)
            if old is None or old.status == "removed":
                self.ledgers[url] = ImageLedger(url)
                self.items[url] = WorkflowItemResult(url, reasons, "unprocessed", attempts=old.attempts if old else ())
            else:
                self.items[url] = replace(
                    old, status="unprocessed", reasons=tuple(dict.fromkeys((*old.reasons, *reasons)))
                )
        self.snapshot, self.changes = snapshot, changes
        self.rounds.append(WorkflowRoundResult(number, snapshot, changes, tuple(selected), removed))
        self.log.plan(
            number,
            {
                "source_url": self.url,
                "plugin_id": plugin_id,
                "download_scope": self.scope,
                "workflow_history_absent": history_absent,
                "candidates": len(snapshot.candidates),
                "selected_urls": [
                    {"url": url, "reasons": reasons, "retry": bool(number and url in retry_urls)}
                    for url, reasons in selected.items()
                ],
                "selected_url_count": len(selected),
                "changes": [
                    {
                        "kind": change.kind.value,
                        "url": change.url,
                        "content_id": change.content_id,
                        "revision": change.revision,
                    }
                    for change in changes
                ],
            },
        )
        for url in dict.fromkeys((*removed, *(change.url for change in changes if change.kind.value == "removed"))):
            self.log.event("target_removed", {"url": url, "round_number": number, "download_again": False})
        return selected

    async def round(self, number: int, selected_plugin: SelectedOperation) -> None:
        try:
            await finish_transaction(
                partial(
                    self.log.event,
                    "round_started",
                    {
                        "round_number": number,
                        "run_number": number + 1,
                    },
                )
            )
            if number:
                async with self.runtime.operations.selection(
                    self.url, self.overrides, self.fallback, self.plugin_id, self.force_plugin
                ) as fresh:
                    if fresh.plugin_id != selected_plugin.plugin_id:
                        raise classified(
                            ConfigurationError("workflow feed plugin changed while its lock was held"),
                            "core_workflow_feed_plugin_changed_while_its_lock_was_held_03018890",
                            {},
                            phase="workflow",
                        )
                    await best_effort_diagnostic(
                        self.runtime.logger.core,
                        "workflow_retry_started",
                        module="workflow",
                        url=self.url,
                        count=number,
                        debug=True,
                    )
                    await self._execute_round(number, fresh)
            else:
                await self._execute_round(number, selected_plugin)
        except BaseException as exc:
            error = None if isinstance(exc, asyncio.CancelledError) else error_info_for(exc)
            if self.rounds and self.rounds[-1].round_number == number:
                self.rounds[-1] = replace(self.rounds[-1], status="stopped", error=error)
            else:
                self.rounds.append(WorkflowRoundResult(number, None, status="stopped", error=error))
            raise

    async def _execute_round(self, number: int, selected_plugin: SelectedOperation) -> None:
        update, snapshot = await self.check(selected_plugin)
        selected = await finish_transaction(partial(self.prepare, update.plugin_id, snapshot, number))
        for url, reasons in selected.items():
            self.reported = True
            try:
                self.items[url] = await self.download(self.items[url], number, reasons)
                self.reported = False
                if self.items[url].status == "success":
                    await finish_transaction(partial(self.state.complete, update.plugin_id, self.url, url))
            except asyncio.CancelledError:
                if self.retry_deadline is None or not self.retry_deadline.expired():
                    try:
                        await finish_transaction(
                            partial(
                                self.state.set_status,
                                update.plugin_id,
                                self.url,
                                url,
                                "cancelled",
                                only_unfinished=True,
                            )
                        )
                    except asyncio.CancelledError:
                        pass  # A started status write has settled before propagating cancellation.
                raise

    async def download(self, item: WorkflowItemResult, number: int, reasons: tuple[str, ...]) -> WorkflowItemResult:
        runtime = self.runtime
        ledger = self.ledgers[item.url]
        ledger.start_attempt()
        error = None
        fatal: BaseException | None = None
        status: Literal["success", "partial", "failed", "unprocessed"] = "success"
        try:
            await finish_transaction(
                partial(
                    self.log.event,
                    "url_started",
                    {
                        "url": item.url,
                        "round_number": number,
                        "reasons": reasons,
                    },
                )
            )
            async with OperationDiagnosticsScope(
                runtime.logger, lambda: runtime.notifications.flush(source_url=item.url)
            ) as diagnostics:
                with runtime.notifications.defer_download():
                    try:
                        await runtime.events.emit(EventName.BEFORE_DOWNLOAD, EventPayload(url=item.url))
                        await runtime.operations.download(
                            DownloadRequest(
                                url=item.url,
                                plugin_overrides=self.overrides,
                                plugin_auth_access_overrides=self.auth_access,
                                plugin_auth_access_replacements=self.auth_replacements,
                                plugin_auth_access_patches=self.auth_patches,
                                fallback_override=self.fallback,
                                plugin_id=self.plugin_id,
                                force_plugin=self.force_plugin,
                                plugin_download_policy_overrides=self.policies,
                                image_format=self.image_format,
                                image_quality=self.image_quality,
                            ),
                            diagnostics,
                            ledger,
                        )
                    finally:
                        await runtime.events.emit(EventName.AFTER_DOWNLOAD, EventPayload(url=item.url))
        except (
            AuthenticationError,
            PluginError,
            RequestError,
            ImageProcessingError,
            ExistingFileConflictError,
        ) as exc:
            error, status = error_info_for(exc), "failed"
        except BaseException as exc:
            fatal = exc
            error = None if isinstance(exc, asyncio.CancelledError) else error_info_for(exc)
            status = "unprocessed" if isinstance(exc, asyncio.CancelledError) else "failed"
        # Observer finalization can be cancelled after files have already committed.
        # Publish the settled ledger before propagating every operation failure.
        download = ledger.result()
        if status == "success" and download is not None and download.failures:
            status = "partial"
        attempt = WorkflowAttemptResult(number, status, download, error, ledger.images())
        result = replace(item, status=status, download=download, error=error, attempts=(*item.attempts, attempt))
        self.items[item.url] = result
        # Commit the ledger first, then settle recording even during cancellation.
        try:
            await finish_transaction(
                partial(
                    self.log.event,
                    "url_interrupted" if fatal is not None else "url_finished",
                    {
                        "round_number": number,
                        "interrupted": fatal is not None,
                        **item_summary(result),
                        "reasons": reasons,
                    },
                )
            )
        except asyncio.CancelledError:
            if fatal is None:
                raise
        if fatal is not None:
            raise fatal
        return result


async def execute_workflow(runtime: WorkflowExecutionRuntime, request: WorkflowRequest) -> WorkflowResult:
    maintenance = WorkflowLogMaintenance(resolve_paths(runtime.config)["profile"])
    async with maintenance.writer() as owns_finalization:
        execution = _WorkflowExecution(runtime, request)
        failure: BaseException | None = None
        try:
            try:
                with recording(runtime.outputs, runtime.config.output.verification, execution.run_id):
                    await execution.run()
            except Exception as exc:
                if not execution.reported:
                    await _report_workflow_failure(runtime, request.url, exc)
                raise
            finally:
                for item in execution.items.values():
                    await best_effort_diagnostic(runtime.notifications.workflow_item, item)
        except BaseException as exc:
            failure = exc
        return await WorkflowFinalizer(runtime).finish(execution, failure, check_retention=owns_finalization)


async def _report_workflow_failure(runtime: WorkflowExecutionRuntime, url: str, error: Exception) -> None:
    info = error_info_for(error)
    event = (
        EventName.CONFIG_FAILED
        if isinstance(error, ConfigurationError)
        else EventName.AUTH_FAILED
        if isinstance(error, AuthenticationError)
        else EventName.PLUGIN_FAILED
        if isinstance(error, PluginError)
        else EventName.STORAGE_FAILED
        if isinstance(error, StorageError)
        else EventName.RUNTIME_FAILED
    )
    async with OperationDiagnosticsScope(runtime.logger, lambda: runtime.notifications.flush(source_url=url)):
        await runtime.events.emit(
            event,
            EventPayload(
                url=url,
                error_code=info.code,
                error_reason=info.reason,
                error_class=info.exception,
                operation="workflow",
            ),
        )
        await best_effort_diagnostic(runtime.logger.error_detail, error, url=url, module="workflow")


class WorkflowExecutor:
    """Coordinate workflow rounds through explicit application capabilities."""

    def __init__(self, runtime: WorkflowRuntime | WorkflowExecutionRuntime) -> None:
        self.runtime = WorkflowExecutionRuntime.local(runtime) if isinstance(runtime, WorkflowRuntime) else runtime

    async def execute(self, request: WorkflowRequest) -> WorkflowResult:
        return await execute_workflow(self.runtime, request)
