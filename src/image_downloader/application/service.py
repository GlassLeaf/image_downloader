"""Public operation boundary and ownership of runtime resources."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from functools import partial
from types import TracebackType

from .._diagnostic import classified
from ..configuration.models import AppConfig
from ..credentials.access import LoginApprover
from ..models import (
    DownloadResult,
    ManifestInspectionResult,
    UpdateResult,
    WorkflowPlanResult,
    WorkflowResult,
    WorkflowTargetChangePlan,
    WorkflowTargetSelector,
    WorkflowTargetStatus,
)
from ..observability.events import EventName, EventPayload
from ..observability.scope import OperationDiagnosticsScope
from ..plugins.runtime import PluginRuntime
from ..storage.transactions import finish_transaction, settle_task
from .artifact_recording import recording
from .dependencies import _RuntimeDependencies
from .download_executor import DownloadExecutor
from .inspection import InspectionExecutor
from .requests import (
    DownloadRequest,
    InspectRequest,
    UpdateCheckRequest,
    WorkflowPlanRequest,
    WorkflowRequest,
    resolve_image_output,
)
from .shutdown import close_service, shutdown_resources
from .site_operation import SiteOperationFactory
from .update_executor import UpdateExecutor
from .workflow import WorkflowExecutor
from .workflow_plan import WorkflowPlanner
from .workflow_runtime import WorkflowRuntime


class DownloadService:
    """Serialize public operations and close service-owned resources once."""

    def __init__(
        self,
        config: AppConfig,
        registry: PluginRuntime,
        dependencies: _RuntimeDependencies,
        *,
        login_approver: LoginApprover | None = None,
    ) -> None:
        self.config, self.registry = config, registry
        self.outputs = dependencies.outputs
        self.logs = dependencies.logs
        self.state = dependencies.state
        self.events = dependencies.events
        self.logger = dependencies.logger
        self.notifications = dependencies.notifications
        self.cookie_store = dependencies.cookie_store
        self._cookie_baseline = dependencies.cookie_baseline
        self._persist_cookies_on_close = dependencies.persist_cookies_on_close
        self.gateway = dependencies.gateway
        self.image_processor = dependencies.image_processor
        self.transform_executor = dependencies.transform_executor
        self.output_locks = dependencies.output_locks
        self._operation_lock = asyncio.Lock()
        self._closed = False
        self._close_task: asyncio.Task[BaseException | None] | None = None

        self._operations = SiteOperationFactory(
            config,
            registry,
            self.gateway,
            self.logger,
            dependencies.credentials,
            login_approver,
            runtime_configuration=dependencies.runtime_configuration,
            auth_sessions=dependencies.auth_sessions,
        )
        self._downloads = DownloadExecutor(config, registry, dependencies, self._operations)
        self._inspection = InspectionExecutor(config, self.cookie_store, self.gateway, self._operations)
        self._updates = UpdateExecutor(self.state, self.events, self.logger, self._operations)
        workflow_runtime = WorkflowRuntime(
            config,
            self._operations,
            self._downloads,
            self._updates,
            self.outputs,
            self.state,
            self.events,
            self.logger,
            self.notifications,
            self.cookie_store,
            self.gateway,
        )
        self._workflows = WorkflowExecutor(workflow_runtime)
        self._plans = WorkflowPlanner(workflow_runtime)

    async def __aenter__(self) -> DownloadService:
        return self

    async def __aexit__(
        self,
        _exception_type: type[BaseException] | None,
        exception: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        await close_service(self, primary=exception)

    async def download(self, request: DownloadRequest) -> DownloadResult:
        if not isinstance(request, DownloadRequest):
            raise classified(
                TypeError("request must be DownloadRequest"), "core_constraint_e0903596f217", phase="application"
            )
        async with self._operation_lock:
            self._ensure_open()
            resolve_image_output(self.config, request.image_format, request.image_quality)
            async with OperationDiagnosticsScope(
                self.logger,
                lambda: self.notifications.flush(source_url=request.url),
            ) as diagnostics:
                await self.events.emit(EventName.BEFORE_DOWNLOAD, EventPayload(url=request.url))
                try:
                    async with self._operations.session_boundary():
                        with recording(self.outputs, self.config.output.verification) as run_id:
                            result = await self._downloads.execute(request, diagnostics)
                            return replace(result, artifact_run_id=run_id)
                finally:
                    await self.events.emit(EventName.AFTER_DOWNLOAD, EventPayload(url=request.url))

    def _enable_session_checkpoints(self) -> None:
        self._operations.enable_session_checkpoints()

    async def inspect(self, request: InspectRequest) -> ManifestInspectionResult:
        if not isinstance(request, InspectRequest):
            raise classified(
                TypeError("request must be InspectRequest"), "core_constraint_621ecbd0f1fc", phase="application"
            )
        async with self._operation_lock:
            self._ensure_open()
            with self._operations.permission_scope():
                return await self._inspection.execute(request)

    async def check_updates(self, request: UpdateCheckRequest) -> UpdateResult:
        if not isinstance(request, UpdateCheckRequest):
            raise classified(
                TypeError("request must be UpdateCheckRequest"), "core_constraint_b62a0f0ccc23", phase="application"
            )
        async with self._operation_lock:
            self._ensure_open()
            async with OperationDiagnosticsScope(
                self.logger,
                lambda: self.notifications.flush(source_url=request.url),
            ) as diagnostics:
                await self.events.emit(EventName.UPDATE_CHECK_STARTED, EventPayload(url=request.url))
                try:
                    result, _snapshot = await self._updates.execute(request, diagnostics)
                    return result
                finally:
                    await self.events.emit(EventName.UPDATE_CHECK_FINISHED, EventPayload(url=request.url))

    async def plan_workflow(self, request: WorkflowPlanRequest) -> WorkflowPlanResult:
        if not isinstance(request, WorkflowPlanRequest):
            raise classified(
                TypeError("request must be WorkflowPlanRequest"), "core_constraint_170b66333275", phase="application"
            )
        async with self._operation_lock:
            self._ensure_open()
            with self._operations.permission_scope():
                return await self._plans.execute(request)

    async def workflow(self, request: WorkflowRequest) -> WorkflowResult:
        if not isinstance(request, WorkflowRequest):
            raise classified(
                TypeError("request must be WorkflowRequest"), "core_constraint_f63b5dfb9163", phase="application"
            )
        async with self._operation_lock:
            self._ensure_open()
            resolve_image_output(self.config, request.image_format, request.image_quality)
            return await self._workflows.execute(request)

    async def plan_workflow_targets(
        self, request: WorkflowPlanRequest, selector: WorkflowTargetSelector, status: WorkflowTargetStatus | None = None
    ) -> WorkflowTargetChangePlan:
        if not isinstance(request, WorkflowPlanRequest):
            raise classified(
                TypeError("request must be WorkflowPlanRequest"), "core_constraint_170b66333275", phase="application"
            )
        if selector.source_url != request.url:
            raise classified(
                ValueError("target selector source must match the workflow plan URL"),
                "core_constraint_30de5c0d71f3",
                phase="application",
            )
        async with self._operation_lock:
            self._ensure_open()
            with self._operations.permission_scope():
                return await self._plans.targets(request, selector, status)

    def _ensure_open(self) -> None:
        if self._closed:
            raise classified(
                RuntimeError("DownloadService is closed"), "core_constraint_85a1590d6eb4", phase="application"
            )

    async def close(self) -> None:
        task = self._close_task
        if task is None:
            task = self._close_task = asyncio.create_task(self._close_runtime())
        elif task.done():
            return
        settled = await settle_task(task)
        error = settled.error if settled.error is not None else settled.value
        settled.raise_interruption(error)
        if error is not None:
            raise error
        if settled.cancellation is not None:
            raise settled.cancellation

    async def _close_runtime(self) -> BaseException | None:
        # Hold the operation lock until every resource, including the worker
        # thread, has finished. Cancelling a waiter never cancels this task.
        async with self._operation_lock:
            self._closed = True
            try:
                return await shutdown_resources(
                    persist_cookies=self._persist_cookies if self._persist_cookies_on_close else None,
                    gateway=self.gateway,
                    image_processor=self.image_processor,
                    transform_executor=self.transform_executor,
                    registry=self.registry,
                    logger=self.logger,
                )
            finally:
                self._operations.clear()

    async def _persist_cookies(self) -> None:
        # Persistence can hold the cookie lock; closing the client must wait for it.
        await self.gateway._finish_operations()
        if self._operations.runtime_configuration is not None:
            await finish_transaction(self._operations.persist_sessions)
            return
        if not self.gateway.cookies_loaded:
            return
        await finish_transaction(
            partial(
                self.cookie_store.persist_delta,
                self._cookie_baseline,
                self.gateway.client.cookies.jar,
            )
        )
