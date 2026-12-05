"""Operation-scoped image processor instances and cleanup."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Literal

from .._diagnostic import classified, relate
from ..exceptions import ConfigurationError
from ..observability.logging import DownloadLogger
from ..plugins.lifecycle import PluginRecord
from ..plugins.plugin_invoker import PluginInvoker
from ..plugins.plugin_manifest import PluginConfigOverrides
from ..plugins.runtime import PluginRuntime, safe_app_settings
from ..ports import ImageProcessor
from .pipeline_binding import snapshot


@dataclass(frozen=True, slots=True)
class PreparedProcessor:
    plugin_id: str
    record: PluginRecord
    instance: ImageProcessor
    config: Mapping[str, Any]
    app_settings: Mapping[str, Any]
    plugin_manifest: Mapping[str, object] = field(init=False)
    catalog: Mapping[str, object] | None = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "config", snapshot(self.config))
        object.__setattr__(self, "app_settings", snapshot(self.app_settings))
        object.__setattr__(self, "plugin_manifest", snapshot(self.record.manifest.value))
        catalog = self.record.catalog.as_json() if self.record.catalog else None
        object.__setattr__(self, "catalog", snapshot(catalog) if catalog is not None else None)


class OperationProcessorChain:
    """Prepare once per download, then clean up every constructed processor."""

    def __init__(
        self,
        registry: PluginRuntime,
        plugin_ids: Sequence[str],
        overrides: PluginConfigOverrides | None,
        logger: DownloadLogger,
    ) -> None:
        self.registry = registry
        self.plugin_ids = plugin_ids
        self.overrides = overrides
        self.logger = logger
        self.bindings: tuple[PreparedProcessor | str, ...] = ()
        self._constructed: list[PreparedProcessor] = []

    async def __aenter__(self) -> OperationProcessorChain:
        bindings: list[PreparedProcessor | str] = []
        app_settings = safe_app_settings(self.registry.config)
        try:
            for plugin_id in self.plugin_ids:
                record = self.registry.records.get(plugin_id)
                if record is None or record.kind != "image_processor_plugin":
                    raise classified(
                        ConfigurationError(f"configured image processor is unavailable: {plugin_id}"),
                        "core_configured_image_processor_is_unavailable_1de3996c",
                        {"plugin_id": plugin_id},
                        phase="image_processing",
                    )
                if not self.registry.enabled(record):
                    bindings.append(plugin_id)
                    continue
                acquired = await self.registry.acquire_processor(plugin_id, self.overrides)
                assert acquired is not None
                record, instance = acquired
                config = self.registry.effective_config(record, self.overrides)
                binding = PreparedProcessor(
                    plugin_id,
                    record,
                    instance,
                    config,
                    app_settings,
                )
                self._constructed.append(binding)
                bindings.append(binding)
        except BaseException as exc:
            await self._close(primary=exc)
            raise
        self.bindings = tuple(bindings)
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> Literal[False]:
        await self._close(primary=exc)
        return False

    async def _close(self, *, primary: BaseException | None) -> None:
        constructed, self._constructed = self._constructed, []
        first_error: BaseException | None = None
        for binding in reversed(constructed):
            try:
                await PluginInvoker(binding.plugin_id, self.logger).cleanup_after_use(binding.instance)
            except BaseException as exc:
                if primary is not None:
                    relate(primary, exc)
                elif first_error is not None:
                    relate(first_error, exc)
                if first_error is None:
                    first_error = exc
                if primary is not None and isinstance(exc, Exception):
                    try:
                        await self.logger.core(
                            "processor_close_failed",
                            module="processor",
                            plugin_id=binding.plugin_id,
                            error=exc,
                            debug=True,
                        )
                    except BaseException:
                        pass
            finally:
                self.registry.release(binding.record)
        if first_error is not None and primary is None:
            raise first_error
