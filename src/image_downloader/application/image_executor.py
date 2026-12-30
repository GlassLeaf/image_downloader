"""Fetch, process and save one image with explicit operation inputs."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, NoReturn

from .._diagnostic import classified
from ..configuration.models import AppConfig
from ..exceptions import (
    AuthenticationError,
    ConfigurationError,
    ErrorInfo,
    ExistingFileConflictError,
    ImageDownloaderError,
    ImageFailureContext,
    ImageProcessingError,
    InterProcessLockError,
    PluginError,
    RequestError,
    StorageError,
    StorageSafetyError,
    error_info_for,
)
from ..media.artifact_pipeline import output_facts
from ..models import (
    Chapter,
    DownloadHookPoint,
    FailureKind,
    ImageArtifact,
    ImageFailure,
    ImageOutcome,
    ImageOutcomeKind,
    ImageResource,
    ImageTransportMetadata,
    PluginDataView,
    RequestResponse,
)
from ..observability.chapter_reporter import ChapterReporter
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.events import EventBus, EventName, EventPayload
from ..observability.logging import DownloadLogger
from ..output.original_filename import resolve_original_filename
from ..output.output_allocator import OutputFormatContext
from ..output.output_lock import OutputDirectoryLocks
from ..output.output_writer import OutputWriter, SaveReceipt
from ..storage import FileSystem
from ..transport.metadata import ImageFetchResult
from .artifact_recording import fingerprint, record_image
from .download_context import DownloadContext

_IMAGE_FAILURE_EVENTS = {
    FailureKind.FETCH: EventName.FETCH_FAILED,
    FailureKind.PROCESS: EventName.IMAGE_PROCESS_FAILED,
    FailureKind.SAVE: EventName.SAVE_FAILED,
}
_IMAGE_FAILURE_ACTIONS = {
    FailureKind.FETCH: "image_fetch",
    FailureKind.PROCESS: "image_process",
    FailureKind.SAVE: "image_save",
}
_IMAGE_FAILURE_STAGES = {
    FailureKind.FETCH: "image_fetch",
    FailureKind.PROCESS: "image_processing",
    FailureKind.SAVE: "image_save",
}


class _ImageJobError(Exception):
    def __init__(self, kind: FailureKind, cause: Exception, response: RequestResponse | None = None) -> None:
        classified = _classify_image_error(kind, cause)
        super().__init__(str(classified))
        self.kind, self.cause, self.response = kind, classified, response
        self.original = cause
        self.unexpected = not isinstance(cause, ImageDownloaderError) and not (
            kind is FailureKind.SAVE and isinstance(cause, OSError)
        )


def _classify_image_error(kind: FailureKind, cause: Exception) -> ImageDownloaderError:
    if isinstance(cause, ImageDownloaderError):
        return cause
    error: ImageDownloaderError
    if kind is FailureKind.FETCH:
        error = classified(
            RequestError("unexpected image fetch failure"),
            "core_unexpected_image_fetch_failure_b276d670",
            {},
            phase="download",
        )
    elif kind is FailureKind.PROCESS:
        error = classified(
            ImageProcessingError("unexpected image processing failure"),
            "core_unexpected_image_processing_failure_ac79c646",
            {},
            phase="download",
        )
    else:
        error = classified(
            StorageError("unexpected image save failure"),
            "core_unexpected_image_save_failure_0339e88f",
            {},
            phase="download",
        )
    error.__cause__ = cause
    return error


def _failure_code(error: Exception) -> str:
    return error_info_for(error).code


def _failure_output_path(error: Exception, filesystem: FileSystem) -> Path | None:
    """Return the absolute target path carried by an expected output conflict."""

    if isinstance(error, ExistingFileConflictError):
        return filesystem.path(error.relative_path)
    return None


def _failure_info(
    error: Exception,
    response: RequestResponse | None,
    filesystem: FileSystem,
) -> tuple[ErrorInfo, str | None, int | None, Path | None]:
    info = error_info_for(error)
    response_url = response.url if response is not None else info.response_url
    http_status = response.status if response is not None else info.http_status
    output_path = _failure_output_path(error, filesystem)
    return info, response_url, http_status, output_path


def _failure_transport(kind: FailureKind, error: Exception, response: RequestResponse | None) -> str:
    if response is not None or kind in {FailureKind.PROCESS, FailureKind.SAVE}:
        return "completed"
    code = _failure_code(error)
    return {
        "http_status_error": "response_received",
        "response_size_limit_error": "response_limit_exceeded",
        "redirect_policy_error": "redirect_rejected",
    }.get(code, "failed")


class ImageOperationError(Exception):
    """Internal propagation of an unexpected, already reported workflow image failure."""

    def __init__(self, cause: Exception, context: ImageFailureContext) -> None:
        super().__init__("image operation failed")
        self.cause, self.context = cause, context


def _workflow_image_error(error: _ImageJobError, unexpected_errors_are_fatal: bool) -> Exception:
    return error.original if unexpected_errors_are_fatal and error.unexpected else error.cause


def _raise_image_error(
    error: _ImageJobError, unexpected_errors_are_fatal: bool, context: ImageFailureContext
) -> NoReturn:
    if unexpected_errors_are_fatal and error.unexpected:
        raise ImageOperationError(error.original, context) from None
    error.cause.image_failure = context
    raise error.cause from error.cause.__cause__


def _is_fatal_image_error(
    error: _ImageJobError,
    continue_on_image_error: bool,
    unexpected_errors_are_fatal: bool = False,
) -> bool:
    return (
        (unexpected_errors_are_fatal and error.unexpected)
        or not continue_on_image_error
        or isinstance(
            error.cause,
            (AuthenticationError, PluginError, ConfigurationError, StorageSafetyError, InterProcessLockError),
        )
    )


class ImageExecutor:
    """Run image stages in order and record each settled outcome."""

    def __init__(
        self,
        operation: DownloadContext,
        chapter: Chapter,
        chapter_position: int,
        directory: Path,
        reporter: ChapterReporter,
        config: AppConfig,
        events: EventBus,
        logger: DownloadLogger,
        output_locks: OutputDirectoryLocks,
    ) -> None:
        self.operation, self.chapter, self.chapter_position = operation, chapter, chapter_position
        self.directory, self.reporter = directory, reporter
        self.config, self.events, self.logger, self.output_locks = config, events, logger, output_locks
        self.chapter_id = str(chapter.number)

    async def _dispatch_hooks(
        self,
        point: DownloadHookPoint,
        image: ImageResource,
        *,
        transport: ImageTransportMetadata | None = None,
        status: ImageOutcomeKind | None = None,
        failure_stage: FailureKind | None = None,
        **values: Any,
    ) -> None:
        if self.operation.hooks is not None:
            await self.operation.hooks.emit(
                point, self.chapter, image, transport=transport, status=status, failure_stage=failure_stage, **values
            )

    async def execute(self, position: int, image: ImageResource) -> ImageOutcome:
        sink = self.operation.image_outcomes
        retained = sink.retained_outcome(self.chapter_position, position)
        if retained is not None:
            outcome = retained
            await self.reporter.record(position, outcome)
            return outcome
        sink.mark_attempted(self.chapter_position, position)
        fetched: ImageFetchResult | None = None
        try:
            fetched = await self._fetch(image)
            processed = await self._process(image, fetched.response, fetched.transport_metadata)
            outcome = await self._save(position, image, fetched, processed)
        except asyncio.CancelledError:
            raise
        except _ImageJobError as error:
            return await self._report_failure(position, image, error, fetched.transport_metadata if fetched else None)
        await self.reporter.record(position, outcome)
        return outcome

    def _register_outcome(self, position: int, outcome: ImageOutcome) -> None:
        self.operation.image_outcomes.record(self.chapter_position, position, outcome)
        self.reporter._register(position, outcome)
        record_image(outcome.path, outcome.evidence)

    async def _fetch(self, image: ImageResource) -> ImageFetchResult:
        try:
            await self._dispatch_hooks(DownloadHookPoint.BEFORE_IMAGE_FETCH, image)
            await self.events.emit(EventName.BEFORE_FETCH, EventPayload(url=image.url))
            await best_effort_diagnostic(
                self.logger.core,
                "request_started",
                module="download",
                chapter_id=self.chapter_id,
                url=image.url,
                count=image.index,
                plugin_id=self.operation.site.record.id,
                action="image_fetch",
                url_is_locator=True,
                debug=True,
            )
            fetched = await self.operation.site.gateway.execute_image_with_metadata(
                self.operation.site.plugin,
                image,
                self.operation.site.context._with_plugin_data(
                    PluginDataView.from_resources(self.operation.manifest, self.chapter, image)
                ),
            )
            response = fetched.response
            await best_effort_diagnostic(
                self.logger.core,
                "download_finished",
                module="download",
                chapter_id=self.chapter_id,
                url=response.url,
                bytes_count=len(response.body),
                count=image.index,
                plugin_id=self.operation.site.record.id,
                action="image_fetch",
                debug=True,
            )
            await self.events.emit(EventName.FETCH_SUCCESS, EventPayload(url=image.url))
            await self._dispatch_hooks(
                DownloadHookPoint.IMAGE_FETCH_SUCCEEDED, image, transport=fetched.transport_metadata, response=response
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _ImageJobError(FailureKind.FETCH, exc) from exc

        return fetched

    async def _process(
        self, image: ImageResource, response: RequestResponse, transport_metadata: ImageTransportMetadata
    ) -> ImageArtifact:
        artifact = ImageArtifact(response.body, response.headers.get("content-type", ""), image.url, image.image_id)
        try:
            await self.events.emit(EventName.IMAGE_PROCESS_STARTED, EventPayload(url=image.url))
            processed = await self.operation.pipeline.process(
                self.operation.site.plugin,
                artifact,
                image,
                self.operation.manifest,
                self.chapter,
                transport_metadata=transport_metadata,
                reporter_id=self.reporter.reporter_id,
            )
            await self.events.emit(EventName.IMAGE_PROCESS_SUCCESS, EventPayload(url=image.url))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _ImageJobError(FailureKind.PROCESS, exc, response) from exc

        return processed

    async def _save(
        self,
        position: int,
        image: ImageResource,
        fetched: ImageFetchResult,
        processed: ImageArtifact,
    ) -> ImageOutcome:
        response = fetched.response
        try:
            await self._dispatch_hooks(
                DownloadHookPoint.BEFORE_IMAGE_SAVE,
                image,
                transport=fetched.transport_metadata,
                response=response,
                artifact=processed,
            )
            await self.events.emit(EventName.BEFORE_SAVE, EventPayload(url=image.url))

            async def prepare(path: Path) -> dict:
                return await asyncio.to_thread(
                    fingerprint,
                    path,
                    processed.data,
                    output_facts.get(),
                    self.config.output.verification,
                    self.operation.pipeline.core,
                    self.config.media.max_image_pixels,
                )

            def settled(receipt: SaveReceipt) -> None:
                self._register_outcome(position, self._saved_outcome(image, receipt))

            receipt = await OutputWriter(self.operation.allocator, self.output_locks).image(
                self.directory,
                OutputFormatContext(
                    self.operation.manifest,
                    self.chapter,
                    self.operation.source_url,
                    self.operation.site.record.id,
                    image,
                    processed.extension or ".jpeg",
                    resolve_original_filename(image, response),
                    self.operation.plugin_values,
                ),
                processed.data,
                settled,
                prepare if self.config.output.verification.enabled else None,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _ImageJobError(FailureKind.SAVE, exc, response) from exc
        path = self.operation.allocator.filesystem.path(receipt.relative_path)
        if receipt.status == "saved":
            await self.events.emit(EventName.SAVE_SUCCESS, EventPayload(url=image.url, path=str(path)))
            await best_effort_diagnostic(
                self.logger.core,
                "file_saved",
                module="storage",
                chapter_id=self.chapter_id,
                url=image.url,
                path=path,
                bytes_count=len(processed.data),
                count=image.index,
                plugin_id=self.operation.site.record.id,
                url_is_locator=True,
                debug=True,
            )
        outcome = self._saved_outcome(image, receipt)
        await self._dispatch_hooks(
            DownloadHookPoint.AFTER_IMAGE_SAVE,
            image,
            transport=fetched.transport_metadata,
            status=outcome.kind,
            response=response,
            artifact=processed,
            image_outcome=outcome,
        )

        return outcome

    def _saved_outcome(self, image: ImageResource, receipt: SaveReceipt) -> ImageOutcome:
        return ImageOutcome(
            image,
            ImageOutcomeKind(receipt.status),
            str(self.operation.allocator.filesystem.path(receipt.relative_path)),
            evidence=receipt.evidence if receipt.status == "saved" else {"reason": "skipped"},
        )

    async def _report_failure(
        self, position: int, image: ImageResource, exc: _ImageJobError, fetch_metadata: ImageTransportMetadata | None
    ) -> ImageOutcome:
        info, response_url, http_status, failure_path = _failure_info(
            _workflow_image_error(exc, self.operation.unexpected_errors_are_fatal),
            exc.response,
            self.operation.allocator.filesystem,
        )
        transport = _failure_transport(exc.kind, exc.cause, exc.response)
        await self.events.emit(
            _IMAGE_FAILURE_EVENTS[exc.kind],
            EventPayload(
                url=image.url,
                response_url=response_url,
                path=str(failure_path) if failure_path is not None else None,
                http_status=http_status,
                stage=_IMAGE_FAILURE_STAGES[exc.kind],
                chapter_id=self.chapter_id,
                image_index=image.index,
                error_code=info.code,
                error_reason=info.reason,
                error_class=info.exception,
                operation="download",
                transport=transport,
            ),
        )
        await best_effort_diagnostic(
            self.logger.core,
            "download_failed",
            module="download",
            chapter_id=self.chapter_id,
            url=image.url,
            count=image.index,
            error=exc.cause,
            plugin_id=self.operation.site.record.id,
            action=_IMAGE_FAILURE_ACTIONS[exc.kind],
            url_is_locator=True,
            debug=True,
        )
        await best_effort_diagnostic(
            self.logger.error_detail,
            exc.cause,
            chapter_id=self.chapter_id,
            url=image.url,
            path=failure_path,
            module="image",
            url_is_locator=True,
        )
        outcome = ImageOutcome(
            image,
            ImageOutcomeKind.FAILED,
            path=str(failure_path) if failure_path is not None else None,
            failure=ImageFailure(
                exc.kind,
                info.exception,
                info.message,
                code=info.code,
                reason=info.reason,
                response_url=response_url,
                http_status=http_status,
                output_path=info.output_path,
                transport=transport,
                diagnostic=info.diagnostic,
            ),
        )
        self._register_outcome(position, outcome)
        await self._dispatch_hooks(
            DownloadHookPoint.IMAGE_FAILED,
            image,
            transport=fetch_metadata,
            status=outcome.kind,
            failure_stage=exc.kind,
            image_outcome=outcome,
        )
        await self.reporter.record(position, outcome)
        if _is_fatal_image_error(
            exc, self.config.download.continue_on_image_error, self.operation.unexpected_errors_are_fatal
        ):
            context = ImageFailureContext(
                _IMAGE_FAILURE_STAGES[exc.kind],
                transport,
                image.url,
                response_url,
                http_status,
                info.output_path,
            )
            _raise_image_error(exc, self.operation.unexpected_errors_are_fatal, context)
        return outcome
