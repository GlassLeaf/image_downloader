"""Operation-owned optional file acquisition; raw data stays inside plugin callbacks."""

from __future__ import annotations

import re
import tempfile
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any, Literal

from .._diagnostic import classified
from ..diagnostic_rendering import error_payload
from ..exceptions import ErrorInfo, PluginError, StorageSafetyError, error_info_for
from ..models import (
    AdditionalFileHookContext,
    AdditionalFileHookPoint,
    AdditionalFileOutcome,
    AdditionalFileReceiveResult,
    AdditionalFileSaveResult,
    AdditionalFileSpec,
    DownloadManifest,
    DownloadResult,
    PluginDataView,
    RequestSpec,
)
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.logging import DownloadLogger, safe_relative_path, safe_url
from ..output.output_allocator import OutputAllocator, OutputFormatContext
from ..output.output_lock import OutputDirectoryLocks
from ..output.output_writer import OutputWriter, SaveReceipt
from ..plugins.plugin_invoker import PluginInvoker
from ..ports import PluginExecutionContext, SitePlugin

if TYPE_CHECKING:
    from .workflow_retry import ImageLedger

_Phase = Literal["declaration", "hook", "receive", "save", "read", "received_callback", "saved_callback"]
_Status = Literal["received", "saved", "skipped", "failed", "completed", "no_target"]


@dataclass(frozen=True, slots=True)
class _FileTarget:
    file_id: str
    relative_path: str


class AdditionalFiles:
    def __init__(
        self,
        plugin: SitePlugin,
        context: PluginExecutionContext,
        allocator: OutputAllocator,
        plugin_id: str,
        url: str,
        plugin_values: Mapping[str, Mapping[str, str]],
        max_response_bytes: int,
        logger: DownloadLogger,
        output_locks: OutputDirectoryLocks,
        ledger: ImageLedger | None = None,
    ) -> None:
        self.plugin, self.context = plugin, context
        self.invoker = PluginInvoker(plugin_id, logger)
        self.max_response_bytes, self.logger, self.output_locks = max_response_bytes, logger, output_locks
        self.allocator, self.plugin_id = allocator, plugin_id
        self.url, self.plugin_values, self.ledger = url, plugin_values, ledger
        self.operation_id = ledger.operation_id if ledger else uuid.uuid4().hex
        self.attempt_number = ledger.attempt_number if ledger else 1
        self.points: tuple[AdditionalFileHookPoint, ...] = ()
        self.outcomes: list[AdditionalFileOutcome] = []
        self.pending: list[tuple[AdditionalFileHookContext, _FileTarget, Path]] = []
        self.temporary: tempfile.TemporaryDirectory | None = None

    def close(self) -> None:
        if self.temporary is not None:
            self.temporary.cleanup()

    def hook(self, point: AdditionalFileHookPoint, **values: Any) -> AdditionalFileHookContext:
        return AdditionalFileHookContext(
            point, self.operation_id, self.attempt_number, self.url, uuid.uuid4().hex, **values
        )

    async def initialize(self) -> None:
        hook = self.hook(AdditionalFileHookPoint.BEFORE_MANIFEST)
        try:
            self.points = self.invoker.additional_file_hook_points(self.plugin, self.context)
        except Exception as exc:
            await self.record(hook, "", "declaration", "failed", error=exc)

    async def record(
        self,
        hook: AdditionalFileHookContext,
        file_id: str,
        phase: _Phase,
        status: _Status,
        *,
        path: str | None = None,
        error: BaseException | None = None,
    ) -> None:
        self._register(hook, file_id, phase, status, path=path, error=error)
        await self._diagnose(phase, status)

    def _register(
        self,
        hook: AdditionalFileHookContext,
        file_id: str,
        phase: _Phase,
        status: _Status,
        *,
        path: str | None = None,
        error: BaseException | None = None,
    ) -> None:
        info = self.safe_error(error) if error else None
        outcome = AdditionalFileOutcome(
            file_id,
            hook.point,
            hook.operation_id,
            hook.invocation_id,
            hook.attempt_number,
            hook.chapter.number if hook.chapter else None,
            hook.image.index if hook.image else None,
            phase,
            status,
            path,
            info,
        )
        self.outcomes.append(outcome)
        if self.ledger is not None:
            self.ledger.record_additional(outcome, hook)

    async def _diagnose(self, phase: _Phase, status: _Status) -> None:
        await best_effort_diagnostic(
            self.logger.core,
            "additional_file_" + status,
            module="plugin",
            plugin_id=self.plugin_id,
            action=phase,
            debug=True,
        )

    def safe_error(self, exc: BaseException) -> ErrorInfo:
        info = error_info_for(exc)
        return replace(
            info,
            response_url=safe_url(info.response_url) if info.response_url else None,
            output_path=safe_relative_path(info.output_path, self.allocator.filesystem.root)
            if info.output_path
            else None,
        )

    def validate(self, spec: object) -> AdditionalFileSpec:
        if not isinstance(spec, AdditionalFileSpec):
            raise classified(
                PluginError("additional file hook must return AdditionalFileSpec values"),
                "core_additional_file_hook_must_return_additionalfilespec_val_25352efb",
                {},
                phase="download",
            )
        if not isinstance(spec.file_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", spec.file_id):
            raise classified(
                PluginError("additional file ID must be a non-secret identifier"),
                "core_additional_file_id_must_be_a_non_secret_identifier_9078fb39",
                {},
                phase="download",
            )
        if not isinstance(spec.relative_path, str) or not spec.relative_path:
            raise classified(
                StorageSafetyError("additional file path must be relative"),
                "core_additional_file_path_must_be_relative_ce1802b0",
                {},
                phase="download",
            )
        windows = PureWindowsPath(spec.relative_path)
        parts = spec.relative_path.replace("\\", "/").split("/")
        if windows.drive or windows.root or any(p in {"", ".", ".."} for p in parts):
            raise classified(
                StorageSafetyError("additional file path must stay within its chapter"),
                "core_additional_file_path_must_stay_within_its_chapter_edde09a8",
                {},
                phase="download",
            )
        self.allocator.filesystem.path(Path(*parts))
        if (spec.request is None) == (spec.data is None):
            raise classified(
                PluginError("additional file requires exactly one of request or data"),
                "core_additional_file_requires_exactly_one_of_request_or_data_519b74d0",
                {},
                phase="download",
            )
        if spec.request is not None and not isinstance(spec.request, RequestSpec):
            raise classified(
                PluginError("additional file request must be RequestSpec"),
                "core_additional_file_request_must_be_requestspec_e8dc0693",
                {},
                phase="download",
            )
        if spec.data is not None and not isinstance(spec.data, bytes):
            raise classified(
                PluginError("additional file content must be bytes"),
                "core_additional_file_content_must_be_bytes_dff0f341",
                {},
                phase="download",
            )
        return spec

    async def callback(
        self,
        name: Literal["additional_file_received", "additional_file_saved"],
        result: AdditionalFileReceiveResult | AdditionalFileSaveResult,
    ) -> None:
        phase: _Phase = "received_callback" if name.endswith("received") else "saved_callback"
        try:
            called = await self.invoker.additional_file_callback(
                self.plugin, name, result, self._context_for(result.hook)
            )
            if called:
                await self.record(result.hook, result.file_id, phase, "completed")
        except Exception as exc:
            await self.record(result.hook, result.file_id, phase, "failed", error=exc)

    async def run(self, point: AdditionalFileHookPoint, **values: Any) -> None:
        if point not in self.points:
            return
        hook = self.hook(point, **values)
        try:
            specs = await self.invoker.additional_files(self.plugin, hook, self._context_for(hook))
        except Exception as exc:
            await self.record(hook, "", "hook", "failed", error=exc)
            return
        for spec in specs:
            await self.process(hook, spec)

    def _context_for(self, hook: AdditionalFileHookContext) -> PluginExecutionContext:
        return self.context._with_plugin_data(PluginDataView.from_resources(hook.manifest, hook.chapter, hook.image))

    async def process(self, hook: AdditionalFileHookContext, value: object) -> None:
        file_id = ""
        try:
            if isinstance(value, AdditionalFileSpec) and isinstance(value.file_id, str):
                if re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value.file_id):
                    file_id = value.file_id
            spec = self.validate(value)
        except Exception as exc:
            await self.record(hook, file_id, "hook", "failed", error=exc)
            return
        target = _FileTarget(file_id, spec.relative_path)
        response = None
        try:
            response = await self.context.requests.execute(spec.request) if spec.request else None
            data = self.check_size(response.body if response else spec.data)
            result = AdditionalFileReceiveResult(hook, file_id, "received", data, response)
            await self.record(hook, file_id, "receive", "received")
        except Exception as exc:
            result = AdditionalFileReceiveResult(hook, file_id, "failed", error=self.safe_error(exc))
            await self.record(hook, file_id, "receive", "failed", error=exc)
        await self.callback("additional_file_received", result)
        if result.status == "failed":
            return
        assert result.data is not None
        if hook.point == AdditionalFileHookPoint.BEFORE_MANIFEST:
            try:
                if self.temporary is None:
                    self.temporary = tempfile.TemporaryDirectory(prefix="image-downloader-additional-")
                path = Path(self.temporary.name) / uuid.uuid4().hex
                path.write_bytes(result.data)
                self.pending.append((hook, target, path))
            except Exception as exc:
                await self.record(hook, file_id, "save", "failed", error=exc)
                await self.callback(
                    "additional_file_saved",
                    AdditionalFileSaveResult(hook, file_id, "failed", error=self.safe_error(exc)),
                )
        else:
            await self.save(hook, target, result.data)

    def check_size(self, data: bytes | None) -> bytes:
        if not isinstance(data, bytes) or len(data) > self.max_response_bytes:
            raise classified(
                StorageSafetyError("additional file exceeds the configured size limit"),
                "core_additional_file_exceeds_the_configured_size_limit_e3c389fd",
                {},
                phase="download",
            )
        return data

    async def flush_pending(self, manifest: DownloadManifest) -> None:
        for hook, spec, path in self.pending:
            if not manifest.chapters:
                await self.record(hook, spec.file_id, "save", "no_target")
            for chapter in manifest.chapters:
                target = replace(hook, manifest=manifest, chapter=chapter)
                try:
                    data = path.read_bytes()
                except Exception as exc:
                    await self.record(target, spec.file_id, "save", "failed", error=exc)
                    await self.callback(
                        "additional_file_saved",
                        AdditionalFileSaveResult(target, spec.file_id, "failed", error=self.safe_error(exc)),
                    )
                else:
                    await self.save(target, spec, data)
        self.pending.clear()

    def directory(self, hook: AdditionalFileHookContext) -> Path:
        assert hook.manifest is not None and hook.chapter is not None
        return self.allocator.chapter_directory(
            OutputFormatContext(hook.manifest, hook.chapter, self.url, self.plugin_id, plugin_values=self.plugin_values)
        )

    async def write(self, hook: AdditionalFileHookContext, spec: _FileTarget, data: bytes) -> SaveReceipt:
        directory = self.directory(hook)
        relative = directory / Path(*spec.relative_path.replace("\\", "/").split("/"))

        def settled(receipt: SaveReceipt) -> None:
            self._register(
                hook,
                spec.file_id,
                "save",
                receipt.status,
                path=safe_relative_path(
                    str(self.allocator.filesystem.path(receipt.relative_path)), self.allocator.filesystem.root
                ),
            )

        return await OutputWriter(self.allocator, self.output_locks).additional(directory, relative, data, settled)

    async def save(self, hook: AdditionalFileHookContext, spec: _FileTarget, data: bytes) -> None:
        try:
            receipt = await self.write(hook, spec, data)
            path = str(self.allocator.filesystem.path(receipt.relative_path))
            status = receipt.status
            await self._diagnose("save", status)
        except Exception as exc:
            await self.record(hook, spec.file_id, "save", "failed", error=exc)
            await self.callback(
                "additional_file_saved",
                AdditionalFileSaveResult(hook, spec.file_id, "failed", error=self.safe_error(exc)),
            )
            return
        read_error: ErrorInfo | None = None
        stored: bytes | None
        try:
            stored = (
                data
                if receipt.status == "saved"
                else self.allocator.filesystem.read_bytes_bounded(receipt.relative_path, self.max_response_bytes)
            )
            if receipt.status == "skipped":
                await self.record(hook, spec.file_id, "read", "completed")
        except Exception as exc:
            stored, read_error = None, self.safe_error(exc)
            await self.record(hook, spec.file_id, "read", "failed", error=exc)
        await self.callback(
            "additional_file_saved",
            AdditionalFileSaveResult(hook, spec.file_id, status, path, stored, read_error=read_error),
        )


def additional_file_payload(
    result: DownloadResult | None, root: Path, *, history: bool = False
) -> list[dict[str, object]]:
    """Only the sanitized public outcomes, never plugin callback bodies."""
    return (
        [
            {
                "file_id": item.file_id,
                "point": item.point,
                "operation_id": item.operation_id,
                "invocation_id": item.invocation_id,
                "attempt_number": item.attempt_number,
                "chapter_number": item.chapter_number,
                "image_index": item.image_index,
                "phase": item.phase,
                "status": item.status,
                "error": error_payload(item.error, history=history) if item.error else None,
                "path": safe_relative_path(item.path, root) if item.path else None,
            }
            for item in result.additional_files
        ]
        if result
        else []
    )
