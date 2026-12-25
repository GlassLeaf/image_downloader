"""Dispatch notification and file callbacks in stage order for one download attempt."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..exceptions import PluginError
from ..models import (
    Chapter,
    ChapterResult,
    DownloadEvent,
    DownloadHook,
    DownloadHookPoint,
    DownloadManifest,
    FailureKind,
    ImageArtifact,
    ImageOutcome,
    ImageOutcomeKind,
    ImageResource,
    ImageTransportMetadata,
    PluginDataView,
    RequestResponse,
)
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.logging import DownloadLogger
from .additional_files import AdditionalFiles
from .site_operation import SiteOperation


@dataclass(slots=True)
class DownloadHookDispatcher:
    site: SiteOperation
    logger: DownloadLogger
    files: AdditionalFiles
    manifest: DownloadManifest | None = None
    subscriptions: dict[DownloadHookPoint, DownloadHook] = field(default_factory=dict)

    async def _has_callback(self, name: str) -> bool:
        try:
            return self.site.invoker.supports_download_callback(self.site.plugin, name)
        except Exception:
            await self._diagnose(name)
            return False

    async def _file_declaration_error(self, point: DownloadHookPoint, error: Exception) -> None:
        await self.files.record(self.files.hook(point), "", "declaration", "failed", error=error)

    async def initialize(self) -> None:
        try:
            hooks = self.site.invoker.download_hooks(self.site.plugin, self.site.context)
        except Exception as exc:
            await self._diagnose("download_hooks")
            if await self._has_callback("additional_files"):
                await self._file_declaration_error(DownloadHookPoint.BEFORE_MANIFEST, exc)
            return
        if not hooks:
            return
        can_notify = await self._has_callback("on_download_event")
        can_provide = await self._has_callback("additional_files")
        for hook in hooks:
            if not isinstance(hook, DownloadHook) or not isinstance(hook.point, DownloadHookPoint):
                await self._diagnose("download_hooks")
                if can_provide:
                    await self._file_declaration_error(
                        DownloadHookPoint.BEFORE_MANIFEST, PluginError("invalid download hook")
                    )
                continue
            notify = hook.notify is True and can_notify
            files = hook.additional_files is True and can_provide
            if hook.notify is True and not can_notify:
                await self._diagnose("on_download_event")
            if hook.additional_files is True and not can_provide:
                await self._file_declaration_error(hook.point, PluginError("missing additional_files"))
            if (
                type(hook.notify) is not bool
                or type(hook.additional_files) is not bool
                or not (hook.notify or hook.additional_files)
            ):
                await self._diagnose(hook.point.value)
            if not (notify or files):
                continue
            prior = self.subscriptions.get(hook.point, DownloadHook(hook.point))
            self.subscriptions[hook.point] = DownloadHook(
                hook.point,
                notify=notify or prior.notify,
                additional_files=files or prior.additional_files,
            )

    async def _diagnose(self, action: str) -> None:
        await best_effort_diagnostic(
            self.logger.core,
            "download_event_failed",
            module="plugin",
            plugin_id=self.site.record.id,
            action=action,
        )

    async def emit(
        self,
        point: DownloadHookPoint,
        chapter: Chapter | None = None,
        image: ImageResource | None = None,
        *,
        status: ImageOutcomeKind | None = None,
        failure_stage: FailureKind | None = None,
        transport: ImageTransportMetadata | None = None,
        result: ChapterResult | None = None,
        response: RequestResponse | None = None,
        artifact: ImageArtifact | None = None,
        image_outcome: ImageOutcome | None = None,
    ) -> None:
        subscription = self.subscriptions.get(point)
        if subscription is None:
            return
        counts = Counter(item.kind for item in result.outcomes) if result else Counter()
        event = DownloadEvent(
            point,
            self.files.operation_id,
            self.files.attempt_number,
            chapter.number if chapter else None,
            chapter.chapter_id if chapter else None,
            image_index=image.index if image else None,
            image_url=image.url if image else None,
            request_url=transport.initial_request.url if transport else None,
            response_url=transport.response_url if transport else None,
            status=status,
            failure_stage=failure_stage,
            saved=counts[ImageOutcomeKind.SAVED],
            skipped=counts[ImageOutcomeKind.SKIPPED],
            failed=counts[ImageOutcomeKind.FAILED],
        )
        files_first = point in (
            DownloadHookPoint.BEFORE_MANIFEST,
            DownloadHookPoint.CHAPTER_READY,
            DownloadHookPoint.BEFORE_IMAGE_FETCH,
            DownloadHookPoint.BEFORE_IMAGE_SAVE,
        )
        if subscription.notify and not files_first:
            await self._notify(event, chapter, image)
        if subscription.additional_files:
            await self.files.run(
                event.point,
                event=event,
                manifest=self.manifest,
                chapter=chapter,
                image=image,
                response=response,
                artifact=artifact,
                image_outcome=image_outcome,
                chapter_result=result,
            )
        if subscription.notify and files_first:
            await self._notify(event, chapter, image)

    async def _notify(self, event: DownloadEvent, chapter: Chapter | None, image: ImageResource | None) -> None:
        try:
            view = PluginDataView.from_resources(self.manifest, chapter, image)
            context = self.site.context._with_plugin_data(view)
            await self.site.invoker.on_download_event(self.site.plugin, event, context)
        except Exception:
            await self._diagnose(event.point.value)
