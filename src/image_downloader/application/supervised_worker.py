"""Child process for one CLI invocation's plugin and download runtime."""

from __future__ import annotations

import asyncio
import itertools
import logging
import os
import signal
import socket
import sys
import threading
from collections.abc import Iterator
from typing import Any

from .._diagnostic import DiagnosticSnapshot, NoticeCollector, classified, current_notices
from ..credentials.access import LoginApprovalRequest
from ..credentials.permissions import PermissionApprovalRequest
from ..exceptions import PluginError
from ..observability.events import EventName
from ..observability.log_sinks import ConsoleSink, DebugFileSink, LogRecord, LogSink
from ..observability.scope import OperationDiagnosticsScope
from ..plugins.hook_monitor import observer, pause_for_approval
from ..storage.filesystem import FileSystem
from .runtime_configuration import ConfiguredRuntimeComposer
from .site_operation import SiteSelection
from .supervised_wire import Channel, decode_error, encode_error
from .workflow_retry import ImageLedger


class _HookReporter:
    def __init__(self, control: Channel) -> None:
        self.control = control
        self.ids = itertools.count(1)

    def start(self, plugin_id: str, hook: str) -> int:
        import time

        call_id = next(self.ids)
        self.control.send(("start", call_id, plugin_id, hook, time.monotonic()))
        return call_id

    def finish(self, call_id: int) -> None:
        import time

        self.control.send(("finish", call_id, time.monotonic()))

    def pause(self, calls: tuple[int, ...], paused: bool) -> None:
        import time

        self.control.send(("pause", calls, paused, time.monotonic()))


class _RemoteNotices(NoticeCollector):
    def __init__(self, channel: Channel) -> None:
        super().__init__()
        self.channel = channel

    def record(self, value: DiagnosticSnapshot | None) -> bool:
        recorded = super().record(value)
        if recorded and value is not None:
            self.channel.send(("notice", value))
        return recorded


class _RemoteDebugSink(DebugFileSink):
    def __init__(self, channel: Channel) -> None:
        self.channel = channel

    async def write(self, record: LogRecord) -> None:
        self.channel.send(("log", "debug", record))

    async def close(self) -> None:
        pass


class _RemoteConsoleSink(ConsoleSink):
    def __init__(self, channel: Channel) -> None:
        self.channel = channel

    async def write(self, record: LogRecord) -> None:
        self.channel.send(("log", "console", record))

    async def close(self) -> None:
        pass


class _Composer(ConfiguredRuntimeComposer):
    def __init__(self, channel: Channel, **kwargs: Any) -> None:
        self.channel = channel
        super().__init__(**kwargs)

    def _log_sinks(self, logs: FileSystem, inspection: bool) -> Iterator[LogSink]:
        if not inspection:
            yield _RemoteDebugSink(self.channel)
            if self.config.logging.console.enabled:
                yield _RemoteConsoleSink(self.channel)


async def _no_notifications() -> None:
    pass


class _WorkerSession:
    def __init__(self, channel: Channel, options: dict[str, Any]) -> None:
        self.channel = channel
        self.selected: SiteSelection | None = None
        self.service = _Composer(
            channel,
            configuration=options["configuration"],
            config_root=options["configuration"].config_root,
            plugin_root=options["plugin_root"],
            output_root=options["output_root"],
            plugin_verification_override=options["verification"],
            login_approver=self.approve,
        ).compose()
        self.service._persist_cookies_on_close = False
        self.manifests = {key: record.manifest.digest for key, record in self.service.registry.records.items()}
        expected = options["manifests"] if options["manifests"] is not None else self.manifests
        approvals = options["approvals"]

        def verified(plugin_id: str, digest: str, approval: object) -> None:
            if expected.get(plugin_id) != digest:
                raise classified(
                    PluginError("plugin manifest changed; recreate the runtime before continuing"),
                    "plugin_policy_228e34fc487f",
                    {},
                    phase="plugin_policy",
                )
            if plugin_id in approvals and approvals[plugin_id] != approval:
                raise classified(
                    PluginError("plugin approval changed; recreate the runtime before continuing"),
                    "plugin_policy_0ae3221c2087",
                    {},
                    phase="plugin_policy",
                )
            if plugin_id not in approvals:
                approvals[plugin_id] = approval
                channel.send(("verified", plugin_id, approval))

        self.service.registry._verification_observer = verified
        operations = self.service._operations
        operations.permissions.permission_approver = self.approve
        operations.permissions.restore_decisions(options["decisions"])
        operations.permissions._decision_observer = lambda key, decision: channel.send(("decision", key, decision))
        operations.restore_session_checkpoint(options["sessions"])
        self.service.notifications.config = self.service.notifications.config.model_copy(update={"enabled": False})
        from functools import partial

        def forward(event: EventName, payload: Any) -> None:
            channel.send(("event", event, payload))

        if options["forward_events"]:
            for event in EventName:
                self.service.events.on(event, partial(forward, event))

    async def approve(self, request: LoginApprovalRequest | PermissionApprovalRequest) -> bool:
        with pause_for_approval():
            self.channel.send(("approval", request))
            response = await asyncio.to_thread(self.channel.receive)
        if response[0] == "approval_error":
            raise decode_error(response[1])
        if response[0] != "approval_result" or type(response[1]) is not bool:
            raise RuntimeError("invalid execution worker approval response")
        return response[1]

    async def execute(self, command: str, arguments: tuple[Any, ...]) -> Any:
        service = self.service
        if command == "select":
            if self.selected is not None:
                raise RuntimeError("execution worker still owns a selection")
            self.selected = SiteSelection(*await service._operations.select(*arguments))
            return self.selected.record.id
        if command == "release":
            selection, self.selected = self.selected, None
            if selection is not None:
                await service._operations.release_selection(selection)
            return None
        if command == "check":
            selection, self.selected = self.selected, None
            if selection is None:
                raise RuntimeError("execution worker has no feed selection")
            try:
                async with OperationDiagnosticsScope(service.logger, _no_notifications) as diagnostics:
                    return await service._updates.execute(arguments[0], diagnostics, selected_plugin=selection)
            finally:
                if selection.owned:
                    await service._operations.release_selection(selection)
        if command == "download":
            request, checkpoint = arguments
            ledger = ImageLedger(request.url)
            ledger.restore_checkpoint(checkpoint)

            def report(name: str, *args: Any) -> None:
                if name == "record":
                    chapter, image, outcome = args
                    args = (chapter, image, outcome.kind, outcome.path, outcome.failure, outcome.evidence)
                    name = "record_image"
                self.channel.send(("ledger", name, args))

            ledger.on_change = report
            async with OperationDiagnosticsScope(service.logger, _no_notifications) as diagnostics:
                await service._downloads.execute(request, diagnostics, ledger)
            return None
        raise RuntimeError("unknown execution worker command")

    async def close(self) -> None:
        if self.selected is not None:
            await self.service._operations.release_selection(self.selected)
            self.selected = None
        await self.service.close()


def _receive_cancel(
    control: Channel, loop: asyncio.AbstractEventLoop, task: asyncio.Task[Any], stopping: threading.Event
) -> None:
    try:
        if control.receive() != ("cancel",):
            return
    except (EOFError, OSError):
        pass
    stopping.set()
    if not loop.is_closed():
        try:
            loop.call_soon_threadsafe(task.cancel)
        except RuntimeError:
            pass


async def _run(data: Channel, control: Channel) -> None:
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    assert task is not None
    stopping = threading.Event()
    threading.Thread(
        target=_receive_cancel, args=(control, loop, task, stopping), daemon=True, name="supervised-control"
    ).start()
    monitor_token = observer.set(_HookReporter(control))
    notices = _RemoteNotices(data)
    notice_token = current_notices.set(notices)
    session: _WorkerSession | None = None
    try:
        options = await asyncio.to_thread(data.receive)
        notices.configuration = options["configuration"].config
        notices.configuration_sources = options.get("configuration_sources", {})
        if options["json_output"]:
            sys.stdout = sys.stderr
            os.dup2(2, 1)
        session = _WorkerSession(data, options)
        data.send(("ready", session.manifests))
        while not stopping.is_set():
            command, arguments = await asyncio.to_thread(data.receive)
            if command == "close":
                from ..plugins.hook_monitor import monitor_hook

                with monitor_hook("core", "runtime_close"):
                    await session.close()
                control.send(("settled",))
                data.send(("result", None, None))
                session = None
                break
            try:
                result = await session.execute(command, arguments)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                control.send(("settled",))
                data.send(("error", encode_error(error), session.service._operations.session_checkpoint()))
            else:
                control.send(("settled",))
                data.send(("result", result, session.service._operations.session_checkpoint()))
    except BaseException as error:
        try:
            control.send(("settled",))
            data.send(("error", encode_error(error), None))
        except (EOFError, OSError):
            pass
    finally:
        try:
            if session is not None:
                try:
                    await session.close()
                except BaseException as cleanup_error:
                    from .._diagnostic import notice

                    notice(cleanup_error, "shutdown")
        finally:
            observer.reset(monitor_token)
            current_notices.reset(notice_token)


def worker_main(data_socket: socket.socket, control_socket: socket.socket) -> None:
    if sys.platform != "win32":
        os.setsid()
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    data, control = Channel(data_socket), Channel(control_socket)
    httpx_logger = logging.getLogger("httpx")
    httpx_logger.addFilter(lambda record: record.levelno >= logging.WARNING)
    try:
        asyncio.run(_run(data, control))
    finally:
        data.close()
        control.close()
