"""Explicit capabilities used by workflow execution and planning."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from ..configuration.models import AppConfig
from ..models import DownloadResult, UpdateResult, UpdateSnapshot
from ..observability.events import EventBus
from ..observability.logging import DownloadLogger
from ..observability.notifications import NotificationService
from ..observability.scope import OperationDiagnosticsScope
from ..storage.cookies import CookieStore
from ..storage.filesystem import FileSystem
from ..storage.state import UpdateState
from ..transport.gateway import RequestGateway
from .download_executor import DownloadExecutor
from .requests import DownloadRequest, UpdateCheckRequest
from .site_operation import SiteOperationFactory
from .update_executor import UpdateExecutor
from .workflow_retry import ImageLedger


@dataclass(frozen=True, slots=True)
class WorkflowRuntime:
    """Workflow capabilities, independent of the public service and its lock."""

    config: AppConfig
    operations: SiteOperationFactory
    download: DownloadExecutor
    updates: UpdateExecutor
    outputs: FileSystem
    state: UpdateState
    events: EventBus
    logger: DownloadLogger
    notifications: NotificationService
    cookie_store: CookieStore
    gateway: RequestGateway


@dataclass(frozen=True, slots=True)
class SelectedOperation:
    plugin_id: str
    handle: Any


class WorkflowOperations(Protocol):
    def selection(
        self, url: str, overrides: Any, fallback: bool | None, plugin_id: str | None, force_plugin: bool
    ) -> AbstractAsyncContextManager[SelectedOperation]: ...
    async def release_selection(self, selected: SelectedOperation, primary: BaseException | None = None) -> None: ...
    async def check(
        self, request: UpdateCheckRequest, diagnostics: OperationDiagnosticsScope, selected: SelectedOperation
    ) -> tuple[UpdateResult, UpdateSnapshot]: ...
    async def download(
        self, request: DownloadRequest, diagnostics: OperationDiagnosticsScope, ledger: ImageLedger
    ) -> DownloadResult: ...


class LocalWorkflowOperations:
    def __init__(self, runtime: WorkflowRuntime) -> None:
        self.runtime = runtime

    @asynccontextmanager
    async def selection(
        self, url: str, overrides: Any, fallback: bool | None, plugin_id: str | None, force_plugin: bool
    ) -> AsyncIterator[SelectedOperation]:
        async with self.runtime.operations.selection(url, overrides, fallback, plugin_id, force_plugin) as selected:
            yield SelectedOperation(selected.record.id, selected)

    async def release_selection(self, selected: SelectedOperation, primary: BaseException | None = None) -> None:
        await self.runtime.operations.release_selection(selected.handle, primary)

    async def check(
        self, request: UpdateCheckRequest, diagnostics: OperationDiagnosticsScope, selected: SelectedOperation
    ) -> tuple[UpdateResult, UpdateSnapshot]:
        async with self.runtime.operations.session_boundary():
            return await self.runtime.updates.execute(request, diagnostics, selected_plugin=selected.handle)

    async def download(
        self, request: DownloadRequest, diagnostics: OperationDiagnosticsScope, ledger: ImageLedger
    ) -> DownloadResult:
        async with self.runtime.operations.session_boundary():
            return await self.runtime.download.execute(request, diagnostics, ledger)


@dataclass(frozen=True, slots=True)
class WorkflowExecutionRuntime:
    config: AppConfig
    operations: WorkflowOperations
    outputs: FileSystem
    state: UpdateState
    events: EventBus
    logger: DownloadLogger
    notifications: NotificationService

    @classmethod
    def local(cls, runtime: WorkflowRuntime) -> WorkflowExecutionRuntime:
        return cls(
            runtime.config,
            LocalWorkflowOperations(runtime),
            runtime.outputs,
            runtime.state,
            runtime.events,
            runtime.logger,
            runtime.notifications,
        )
