"""CLI-only coordinator using a replaceable resident execution worker."""

from __future__ import annotations

import asyncio
import signal
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from .._diagnostic import current_notices, relate
from .._termination import cli_termination_active
from ..configuration.paths import resolve_paths
from ..configuration.runtime_configuration import RuntimeConfiguration
from ..credentials.access import LoginApprovalRequest, console_login_approver
from ..credentials.permissions import console_permission_approver
from ..credentials.vault import CredentialVault
from ..exceptions import ConfigurationError
from ..models import DownloadResult, ImageOutcome, UpdateResult, UpdateSnapshot, WorkflowResult
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.events import EventBus, EventName, EventPayload
from ..observability.log_sinks import ConsoleSink, DebugFileSink, LogSink
from ..observability.logging import DownloadLogger
from ..observability.notification_delivery import default_notification_senders, validate_notification_delivery
from ..observability.notifications import NotificationService
from ..observability.scope import OperationDiagnosticsScope
from ..storage.auth_sessions import AuthSessionStore
from ..storage.cookies import _deserialize
from ..storage.filesystem import FileSystem
from ..storage.state import UpdateState
from ..storage.transactions import capture_result, finish_task, finish_transaction, settle_operation
from .artifact_recording import record_image, recording
from .construction import _ConstructionGuard
from .requests import DownloadRequest, UpdateCheckRequest, WorkflowRequest, resolve_image_output
from .session_persistence import SessionCheckpoint, SessionPersistence, SessionToSave, persist_checkpoint
from .shutdown import _close_logger
from .supervised_process import GRACE_SECONDS, STARTUP_SECONDS, ExecutionGeneration
from .supervised_wire import decode_error, encode_error
from .workflow import WorkflowExecutor
from .workflow_retry import ImageLedger
from .workflow_runtime import SelectedOperation, WorkflowExecutionRuntime


class SupervisedOperations:
    def __init__(
        self,
        configuration: RuntimeConfiguration,
        plugin_root: Path,
        output_root: Path | None,
        verification: str | None,
        json_output: bool,
        events: EventBus,
        sinks: dict[str, LogSink],
        logger: DownloadLogger,
        session_store: AuthSessionStore,
    ) -> None:
        self.options = {
            "configuration": configuration,
            "plugin_root": plugin_root,
            "output_root": output_root,
            "verification": verification,
            "json_output": json_output,
            "forward_events": configuration.config.notification.enabled,
        }
        if (notices := current_notices.get()) is not None:
            self.options["configuration_sources"] = notices.configuration_sources
        self.config = configuration.config
        self.events, self.sinks, self.logger = events, sinks, logger
        self.generation: ExecutionGeneration | None = None
        self.sessions: SessionCheckpoint = {}
        self.session_store = session_store
        self._session_persistence = (
            SessionPersistence(session_store)
            if self.config.storage.auth_session_save_timing == "operation_boundary"
            else None
        )
        self.decisions: dict[tuple[object, ...], bool] = {}
        self.manifests: dict[str, str] | None = None
        self.approvals: dict[str, object] = {}

    async def _message(
        self, generation: ExecutionGeneration, message: tuple[Any, ...], ledger: ImageLedger | None
    ) -> None:
        kind, *args = message
        if kind == "log":
            sink = self.sinks.get(args[0])
            if sink is not None:
                await DownloadLogger._deliver(sink.write(args[1]))
        elif kind == "event":
            await self.events._emit_safe(args[0], args[1])
        elif kind == "notice":
            if (notices := current_notices.get()) is not None:
                notices.record(args[0])
        elif kind == "decision":
            self.decisions[args[0]] = args[1]
        elif kind == "verified":
            self.approvals[args[0]] = args[1]
        elif kind == "approval":
            await self._approve(generation, args[0])
        elif kind == "ledger" and ledger is not None:
            name, values = args
            if name == "begin":
                ledger.adopt_begin(*values)
            elif name == "record_image" and ledger.manifest is not None:
                chapter, image, outcome_kind, path, failure, evidence = values
                record_image(path, evidence)
                ledger.record(
                    chapter,
                    image,
                    ImageOutcome(
                        ledger.manifest.chapters[chapter].images[image], outcome_kind, path, failure, evidence
                    ),
                )
            elif name in {"mark_attempted", "record_associated"}:
                getattr(ledger, name)(*values)
            else:
                raise RuntimeError("unknown execution worker ledger event")
        else:
            raise RuntimeError("unknown execution worker message")

    async def _approve(self, generation: ExecutionGeneration, request: Any) -> None:
        # input() is deliberately owned by the CLI. The separate watchdog
        # remains active even while this thread waits for a human response.
        main = threading.current_thread() is threading.main_thread() and not cli_termination_active()
        previous = signal.getsignal(signal.SIGINT) if main else None
        try:
            if main:
                signal.signal(signal.SIGINT, signal.default_int_handler)
            try:
                decision = await (
                    console_login_approver(request)
                    if isinstance(request, LoginApprovalRequest)
                    else console_permission_approver(request)
                )
            except KeyboardInterrupt:
                raise asyncio.CancelledError from None
            except Exception as error:
                await generation.data.send(("approval_error", encode_error(error)))
            else:
                await generation.data.send(("approval_result", decision))
        finally:
            if main and previous is not None:
                signal.signal(signal.SIGINT, previous)

    async def _start(self) -> ExecutionGeneration:
        settings = self.config.plugins
        generation = self.generation = ExecutionGeneration(
            settings.hook_timeout_seconds, settings.transform_timeout_seconds
        )
        try:
            async with asyncio.timeout(STARTUP_SECONDS):
                await generation.data.send(
                    {
                        **self.options,
                        "sessions": self.sessions,
                        "decisions": self.decisions,
                        "manifests": self.manifests,
                        "approvals": self.approvals,
                    }
                )
                while True:
                    message = await generation.data.receive()
                    if message[0] == "ready":
                        if self.manifests is None:
                            self.manifests = message[1]
                        await best_effort_diagnostic(
                            self.logger.core, "plugin_worker_started", module="runtime", debug=True
                        )
                        return generation
                    if message[0] == "error":
                        raise decode_error(message[1])
                    await self._message(generation, message, None)
        except BaseException as primary:
            self.generation = None
            retired = await settle_operation(generation.retire())
            retired.raise_interruption(primary)
            if retired.error is not None:
                relate(primary, retired.error)
            raise

    async def _exchange(
        self, generation: ExecutionGeneration, command: str, arguments: tuple[Any, ...], ledger: ImageLedger | None
    ) -> Any:
        await generation.data.send((command, arguments))
        while True:
            message = await generation.data.receive()
            if message[0] in {"result", "error"}:
                return message
            await self._message(generation, message, ledger)

    async def _retire(self, generation: ExecutionGeneration, *, graceful: bool = False) -> None:
        if self.generation is generation:
            self.generation = None
        settled = await settle_operation(generation.retire(graceful=graceful))
        settled.raise_interruption()
        if settled.error is not None:
            raise settled.error
        if settled.cancellation is not None:
            raise settled.cancellation

    async def _request(self, command: str, *arguments: Any, ledger: ImageLedger | None = None) -> Any:
        if self.generation is not None and not self.generation.available():
            await self._retire(self.generation)
        generation = self.generation or await self._start()
        generation.settled.clear()
        task = asyncio.create_task(capture_result(lambda: self._exchange(generation, command, arguments, ledger)))
        try:
            outcome = await asyncio.shield(task)
            if outcome.error is not None:
                raise outcome.error
            message = outcome.value
            assert message is not None
            if not generation.settled.is_set() and not await asyncio.to_thread(generation.settled.wait, GRACE_SECONDS):
                raise EOFError("execution worker completion was not acknowledged")
        except asyncio.CancelledError as error:
            generation.cancel()
            try:
                async with asyncio.timeout(GRACE_SECONDS):
                    await asyncio.shield(task)
            except (Exception, asyncio.CancelledError):
                pass
            # Unregister the pending socket I/O before closing its descriptor.
            # Selector loops cannot reliably wake an awaiter after close().
            task.cancel()
            try:
                await asyncio.gather(task, return_exceptions=True)
            finally:
                await self._retire(generation)
            raise error
        except (EOFError, OSError):
            failure = generation.failure()
            await self._retire(generation)
            await self._report_failure(command, arguments, failure)
            raise failure from None
        except BaseException:
            await self._retire(generation)
            raise
        if generation.fault is not None:
            failure = generation.failure()
            await self._retire(generation, graceful=True)
            await self._report_failure(command, arguments, failure)
            raise failure
        kind, payload, checkpoint = message
        if checkpoint is not None:
            self.sessions = checkpoint
            if (
                command in {"check", "download"}
                and self._session_persistence is not None
                and any(mode == "standard" for _, _, mode, _ in self.sessions.values())
            ):
                await persist_checkpoint(self.persist_sessions)
        if kind == "error":
            if checkpoint is None:
                await self._retire(generation, graceful=True)
            raise decode_error(payload)
        return payload

    def _persistent_jars(self) -> Iterator[SessionToSave]:
        for key, (baseline, payload, mode, _) in self.sessions.items():
            if mode == "standard":
                yield key, baseline, _deserialize(payload)

    def persist_sessions(self) -> None:
        if self._session_persistence is not None:
            self._session_persistence.persist(self._persistent_jars())
        else:
            for key, baseline, jar in self._persistent_jars():
                self.session_store.persist_delta(key, baseline, jar)

    async def _report_failure(self, command: str, arguments: tuple[Any, ...], failure: Exception) -> None:
        from ..exceptions import error_info_for

        url = arguments[0].url if command in {"download", "check"} else None
        info = error_info_for(failure)
        await best_effort_diagnostic(
            self.logger.core, "plugin_worker_failed", module="runtime", url=url, error=failure, debug=True
        )
        await best_effort_diagnostic(self.logger.error_detail, failure, url=url, module="runtime")
        if command in {"download", "check"}:
            payload = EventPayload(
                url=url,
                error_code=info.code,
                error_reason=info.reason,
                error_class=info.exception,
                operation="download" if command == "download" else "update",
            )
            await self.events.emit(
                EventName.PLUGIN_FAILED if command == "download" else EventName.UPDATE_FAILED, payload
            )
            if command == "download":
                await self.events.emit(EventName.DOWNLOAD_FAILED, payload)

    @asynccontextmanager
    async def selection(
        self, url: str, overrides: Any, fallback: bool | None, plugin_id: str | None, force_plugin: bool
    ) -> AsyncIterator[SelectedOperation]:
        selected_id = await self._request("select", url, overrides, fallback, plugin_id, force_plugin)
        selection = SelectedOperation(selected_id, self.generation)
        try:
            yield selection
        except BaseException as primary:
            await self.release_selection(selection, primary)
            raise
        else:
            await self.release_selection(selection)

    async def release_selection(self, selected: SelectedOperation, primary: BaseException | None = None) -> None:
        if selected.handle is not self.generation or self.generation is None:
            return
        try:
            await self._request("release")
        except BaseException as error:
            if primary is None:
                raise
            relate(primary, error)

    async def check(
        self, request: UpdateCheckRequest, diagnostics: OperationDiagnosticsScope, selected: SelectedOperation
    ) -> tuple[UpdateResult, UpdateSnapshot]:
        if selected.handle is not self.generation:
            raise RuntimeError("stale execution worker selection")
        return cast(tuple[UpdateResult, UpdateSnapshot], await self._request("check", request))

    async def download(
        self, request: DownloadRequest, diagnostics: OperationDiagnosticsScope, ledger: ImageLedger
    ) -> DownloadResult:
        await self._request("download", request, ledger.checkpoint(), ledger=ledger)
        result = ledger.result()
        if result is None:
            raise RuntimeError("execution worker returned no manifest")
        return result

    async def close(self) -> None:
        if self.generation is not None:
            generation = self.generation
            try:
                if generation.available():
                    async with asyncio.timeout(self.config.plugins.hook_timeout_seconds):
                        await self._request("close")
            finally:
                if self.generation is generation:
                    await self._retire(generation, graceful=True)


class SupervisedService:
    """Lightweight parent runtime. The worker owns all plugin and HTTP resources."""

    def __init__(
        self,
        configuration: RuntimeConfiguration,
        *,
        plugin_root: Path,
        output_root: Path | None,
        plugin_verification_override: str | None,
        json_output: bool,
    ) -> None:
        self.config = configuration.config
        validate_notification_delivery(self.config.notification)
        paths = resolve_paths(self.config)
        self.outputs = outputs = FileSystem(output_root or paths["downloads"])
        self.credentials = CredentialVault.from_config(self.config).profile(self.config.profile.default)
        with _ConstructionGuard() as guard:
            self.sinks: dict[str, LogSink] = {
                "debug": DebugFileSink(filesystem=FileSystem(paths["logs"]), relative_path=Path("debug.log"))
            }
            cleanups = [guard.async_callback("logging", self.sinks["debug"].close)]
            if self.config.logging.console.enabled:
                self.sinks["console"] = ConsoleSink()
                cleanups.append(guard.async_callback("logging", self.sinks["console"].close))
            self.logger = DownloadLogger(list(self.sinks.values()))
            guard.async_callback("logging", self.logger.close)
            for cleanup in cleanups:
                guard.discard(cleanup)
            self.logger.set_chapter_summary_console(self.config.logging.console.enabled)
            self.events = EventBus(self.logger)
            logging = self.config.model_dump(by_alias=True, warnings=False)["logging"]
            self.logger.configure_safety(logging, outputs.root)
            self.events.configure_safety(logging, str(outputs.root))
            self.notifications = NotificationService(
                self.config.notification,
                self.logger,
                self.events,
                default_notification_senders(self.config.notification, self.credentials),
            )
            self.operations = SupervisedOperations(
                configuration,
                plugin_root,
                output_root,
                plugin_verification_override,
                json_output,
                self.events,
                self.sinks,
                self.logger,
                AuthSessionStore(self.credentials),
            )
            self.workflows = WorkflowExecutor(
                WorkflowExecutionRuntime(
                    self.config,
                    self.operations,
                    outputs,
                    UpdateState(FileSystem(paths["state"])),
                    self.events,
                    self.logger,
                    self.notifications,
                )
            )
            guard.release()
        self._closed = False

    async def workflow(self, request: WorkflowRequest) -> WorkflowResult:
        resolve_image_output(self.config, request.image_format, request.image_quality)
        return await self.workflows.execute(request)

    async def download(self, request: DownloadRequest) -> DownloadResult:
        resolve_image_output(self.config, request.image_format, request.image_quality)
        ledger = ImageLedger(request.url)
        ledger.start_attempt()
        async with OperationDiagnosticsScope(
            self.logger, lambda: self.notifications.flush(source_url=request.url)
        ) as diagnostics:
            await self.events.emit(EventName.BEFORE_DOWNLOAD, EventPayload(url=request.url))
            try:
                with recording(self.outputs, self.config.output.verification) as run_id:
                    result = await self.operations.download(request, diagnostics, ledger)
                    return replace(result, artifact_run_id=run_id)
            finally:
                await self.events.emit(EventName.AFTER_DOWNLOAD, EventPayload(url=request.url))

    def _persist_sessions(self) -> None:
        self.operations.persist_sessions()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        failures: list[BaseException] = []
        for close in (
            self.operations.close,
            lambda: finish_transaction(self._persist_sessions),
            lambda: finish_task(_close_logger(self.logger)),
        ):
            try:
                await close()
            except BaseException as error:
                failures.append(error)
        if failures:
            primary = next((error for error in failures if not isinstance(error, Exception)), failures[0])
            for secondary in failures:
                if secondary is not primary:
                    relate(primary, secondary)
            raise primary


def compose_cli_service(composer: Any, *, json_output: bool, eligible: bool = True) -> Any:
    if not eligible or composer.config.plugins.execution_mode != "supervised":
        return composer.compose()
    if composer.infrastructure is not None:
        raise ConfigurationError("supervised execution requires the ordinary CLI runtime")
    return SupervisedService(
        composer.configuration,
        plugin_root=composer.plugin_root,
        output_root=composer.output_root,
        plugin_verification_override=composer.plugin_verification_override,
        json_output=json_output,
    )
