"""Typed, exception-safe invocation boundary for plugin callbacks."""

from __future__ import annotations

import inspect
import re
from collections.abc import Awaitable, Callable, Mapping
from typing import Literal, TypeVar, cast

from .._diagnostic import classified
from ..exceptions import ImageDownloaderError, PluginError
from ..media.transform_executor import TransformExecutor
from ..models import (
    AdditionalFileHookContext,
    AdditionalFileHookPoint,
    AdditionalFileReceiveResult,
    AdditionalFileSaveResult,
    AuthDecision,
    AuthLease,
    AuthVerification,
    DownloadManifest,
    ImageArtifact,
    ImageFetchRequest,
    ImageResource,
    ImageSaveOptions,
    RequestResponse,
    RequestSpec,
    UpdateSnapshot,
)
from ..observability.logging import DownloadLogger
from ..ports import (
    AuthContext,
    AuthFlow,
    ImageProcessor,
    PluginExecutionContext,
    PluginFormatContext,
    SitePlugin,
    TransformContext,
    UpdateProvider,
    is_auth_flow,
)
from . import plugin_validation as validation
from .hook_monitor import monitor_hook, observer

_T = TypeVar("_T")
_OUTPUT_FORMAT_KEY = re.compile(r"[A-Z][A-Z0-9_]{0,63}\Z")


class PluginInvoker:
    """Own callback exception conversion, result validation, and hook logging."""

    def __init__(self, plugin_id: str, logger: DownloadLogger | None = None) -> None:
        self.plugin_id = plugin_id
        self.logger = logger

    def _error(self, hook: str, message: str) -> PluginError:
        return validation.plugin_error(self.plugin_id, hook, message)

    def _context(self, error: ImageDownloaderError, hook: str) -> None:
        from .._diagnostic import snapshot_for

        value = snapshot_for(error)
        if value is not None:
            classified(error, value.kind, dict(value.parameters), plugin_id=self.plugin_id, hook=hook)

    async def _start(
        self,
        hook: str,
        *,
        module: str = "plugin",
        url: str | None = None,
        chapter_id: str | None = None,
        url_is_locator: bool = False,
    ) -> None:
        if self.logger is not None:
            await self.logger.core(
                "plugin_call_started",
                module=module,
                chapter_id=chapter_id,
                url=url,
                url_is_locator=url_is_locator,
                plugin_id=self.plugin_id,
                action=hook,
                debug=True,
            )

    async def _finish(
        self,
        hook: str,
        *,
        module: str = "plugin",
        url: str | None = None,
        chapter_id: str | None = None,
        bytes_count: int | None = None,
        url_is_locator: bool = False,
    ) -> None:
        if self.logger is not None:
            await self.logger.core(
                "plugin_call_finished",
                module=module,
                chapter_id=chapter_id,
                url=url,
                url_is_locator=url_is_locator,
                bytes_count=bytes_count,
                plugin_id=self.plugin_id,
                action=hook,
                debug=True,
            )

    async def _invoke_async(self, hook: str, callback: Callable[[], Awaitable[_T]]) -> _T:
        try:
            if observer.get() is None:
                return await callback()
            with monitor_hook(self.plugin_id, hook):
                return await callback()
        except ImageDownloaderError as error:
            self._context(error, hook)
            raise
        except Exception as exc:
            raise classified(
                self._error(hook, "plugin hook failed"), "plugin_plugin_hook_failed_bb876a08", {}, phase="plugin_hook"
            ) from exc

    def _invoke_sync(self, hook: str, callback: Callable[[], _T]) -> _T:
        try:
            if observer.get() is None:
                return callback()
            with monitor_hook(self.plugin_id, hook):
                return callback()
        except ImageDownloaderError as error:
            self._context(error, hook)
            raise
        except Exception as exc:
            raise classified(
                self._error(hook, "plugin hook failed"), "plugin_plugin_hook_failed_bb876a08", {}, phase="plugin_hook"
            ) from exc

    async def _required_async(self, hook: str, callback: Callable[[], object]) -> object:
        async def invoke() -> object:
            value = callback()
            if not inspect.isawaitable(value):
                raise classified(
                    self._error(hook, "additional file hook must be async"),
                    "plugin_additional_file_hook_must_be_async_53126cc6",
                    {},
                    phase="plugin_hook",
                )
            result: object = await value
            return result

        await self._start(hook)
        result = await self._invoke_async(hook, invoke)
        await self._finish(hook)
        return result

    def additional_file_hook_points(
        self,
        plugin: object,
        context: PluginExecutionContext,
    ) -> tuple[AdditionalFileHookPoint, ...]:
        hook = "additional_file_hook_points"
        declaration = self._invoke_sync(hook, lambda: getattr(plugin, hook, None))
        provider = self._invoke_sync(hook, lambda: getattr(plugin, "additional_files", None))
        if declaration is None and provider is None:
            return ()
        if not callable(declaration) or not callable(provider):
            raise classified(
                self._error(hook, "additional file methods must be paired callables"),
                "plugin_additional_file_methods_must_be_paired_callables_61d19d96",
                {},
                phase="plugin_hook",
            )
        points = self._invoke_sync(hook, lambda: declaration(context))
        if inspect.isawaitable(points):
            if inspect.iscoroutine(points):
                points.close()
            raise classified(
                self._error(hook, "additional file declaration must be synchronous"),
                "plugin_additional_file_declaration_must_be_synchronous_2cb07fac",
                {},
                phase="plugin_hook",
            )
        if not isinstance(points, tuple) or any(not isinstance(p, AdditionalFileHookPoint) for p in points):
            raise classified(
                self._error(hook, "invalid additional file hook points"),
                "plugin_invalid_additional_file_hook_points_37df2705",
                {},
                phase="plugin_hook",
            )
        if len(set(points)) != len(points):
            raise classified(
                self._error(hook, "duplicate additional file hook points"),
                "plugin_duplicate_additional_file_hook_points_6f5f3b48",
                {},
                phase="plugin_hook",
            )
        return cast(tuple[AdditionalFileHookPoint, ...], points)

    async def additional_files(
        self,
        plugin: object,
        hook: AdditionalFileHookContext,
        context: PluginExecutionContext,
    ) -> tuple[object, ...]:
        name = "additional_files"
        value = await self._required_async(name, lambda: getattr(plugin, name)(hook, context))
        if not isinstance(value, tuple):
            raise classified(
                self._error("additional_files", "additional file hook must return a tuple"),
                "plugin_additional_file_hook_must_return_a_tuple_bc57db5d",
                {},
                phase="plugin_hook",
            )
        return value

    async def additional_file_callback(
        self,
        plugin: object,
        name: Literal["additional_file_received", "additional_file_saved"],
        result: AdditionalFileReceiveResult | AdditionalFileSaveResult,
        context: PluginExecutionContext,
    ) -> bool:
        callback = self._invoke_sync(name, lambda: getattr(plugin, name, None))
        if callback is None:
            return False
        if not callable(callback):
            raise classified(
                self._error(name, "additional file callback must be callable"),
                "plugin_additional_file_callback_must_be_callable_dfbe717d",
                {},
                phase="plugin_hook",
            )
        value = await self._required_async(name, lambda: callback(result, context))
        if value is not None:
            raise classified(
                self._error(name, "additional file callback must return None"),
                "plugin_additional_file_callback_must_return_none_671c74f9",
                {},
                phase="plugin_hook",
            )
        return True

    def validate_config(
        self,
        plugin: SitePlugin | ImageProcessor,
        config: Mapping[str, object],
        app_settings: Mapping[str, object],
    ) -> None:
        result = self._invoke_sync("validate_config", lambda: plugin.validate_config(config, app_settings))
        if result is not None:
            raise classified(
                self._error("validate_config", "validate_config must return None"),
                "plugin_validate_config_must_return_none_554d19bf",
                {},
                phase="plugin_hook",
            )

    def output_format_values(self, plugin: object, context: PluginFormatContext) -> Mapping[str, str]:
        """Invoke an optional stable output-format hook, returning an empty mapping when absent."""
        hook = "output_format_values"
        callback = self._invoke_sync(hook, lambda: getattr(plugin, hook, None))
        if callback is None:
            return {}
        if not callable(callback):
            raise classified(
                self._error(hook, "output_format_values must be callable"),
                "plugin_output_format_values_must_be_callable_5de77428",
                {},
                phase="plugin_hook",
            )
        value = self._invoke_sync(hook, lambda: callback(context))
        if not isinstance(value, Mapping):
            raise classified(
                self._error(hook, "output_format_values must return Mapping[str, str]"),
                "plugin_output_format_values_must_return_mapping_str_str_9bc1b38a",
                {},
                phase="plugin_hook",
            )
        result: dict[str, str] = {}
        for key, item in value.items():
            if not isinstance(key, str) or _OUTPUT_FORMAT_KEY.fullmatch(key) is None:
                raise classified(
                    self._error(hook, "output_format_values returned an invalid key"),
                    "plugin_output_format_values_returned_an_invalid_key_e63f742a",
                    {},
                    phase="plugin_hook",
                )
            if not isinstance(item, str):
                raise classified(
                    self._error(hook, "output_format_values returned a non-string value"),
                    "plugin_output_format_values_returned_a_non_string_value_5416fcf7",
                    {},
                    phase="plugin_hook",
                )
            result[key] = item
        return result

    def matches(
        self,
        plugin: SitePlugin,
        url: str,
        *,
        config: Mapping[str, object],
        app_settings: Mapping[str, object],
    ) -> bool:
        hook = "matches"
        matched = self._invoke_sync(hook, lambda: plugin.matches(url, config, app_settings))
        if not isinstance(matched, bool):
            if inspect.iscoroutine(matched):
                matched.close()
            raise classified(
                self._error(hook, "plugin match hook must return bool"),
                "plugin_plugin_match_hook_must_return_bool_336b77d2",
                {},
                phase="plugin_hook",
            )
        return matched

    async def inspect(
        self,
        plugin: SitePlugin,
        url: str,
        context: PluginExecutionContext,
    ) -> DownloadManifest:
        hook = "inspect"
        await self._start(hook, url=url)
        value = await self._invoke_async(hook, lambda: plugin.inspect(url, context))
        validation.validate_manifest(self.plugin_id, hook, value)
        await self._finish(hook, url=url)
        return value

    async def check_updates(
        self,
        plugin: UpdateProvider,
        url: str,
        context: PluginExecutionContext,
    ) -> UpdateSnapshot:
        hook = "check_updates"
        await self._start(hook, url=url)
        value = await self._invoke_async(hook, lambda: plugin.check_updates(url, context))
        validation.validate_update_snapshot(self.plugin_id, hook, value)
        await self._finish(hook, url=url)
        return value

    def auth_flow(self, plugin: SitePlugin, context: PluginExecutionContext) -> AuthFlow | None:
        hook = "auth_flow"

        def invoke() -> AuthFlow | None:
            value = plugin.auth_flow(context)
            if value is None or is_auth_flow(value):
                return value
            raise classified(
                self._error(
                    hook,
                    "auth_flow must return new AuthFlow or None; "
                    "migrate initialize/apply/classify_response/verify/refresh",
                ),
                "plugin_auth_flow_must_return_new_authflow_or_none_migra_12350baa",
                {},
                phase="plugin_hook",
            )

        return self._invoke_sync(hook, invoke)

    async def create_image_request(
        self,
        plugin: SitePlugin,
        image: ImageResource,
        context: PluginExecutionContext,
    ) -> RequestSpec | ImageFetchRequest:
        hook = "create_image_request"
        await self._start(hook, url=image.url, url_is_locator=True)
        value = await self._invoke_async(hook, lambda: plugin.create_image_request(image, context))
        validation.validate_image_fetch_request(self.plugin_id, hook, value, allow_none=False)
        assert isinstance(value, (RequestSpec, ImageFetchRequest))
        request = value.request if isinstance(value, ImageFetchRequest) else value
        await self._finish(hook, url=request.url)
        return value

    async def recover_image_request(
        self,
        plugin: SitePlugin,
        image: ImageResource,
        failed: RequestSpec,
        response: RequestResponse,
        context: PluginExecutionContext,
    ) -> RequestSpec | ImageFetchRequest | None:
        hook = "recover_image_request"
        await self._start(hook, url=failed.url)
        value = await self._invoke_async(
            hook,
            lambda: plugin.recover_image_request(image, failed, response, context),
        )
        validation.validate_image_fetch_request(self.plugin_id, hook, value, allow_none=True)
        request = value.request if isinstance(value, ImageFetchRequest) else value
        await self._finish(hook, url=request.url if request is not None else failed.url)
        return value

    async def transform_image(
        self,
        plugin: SitePlugin,
        artifact: ImageArtifact,
        context: TransformContext,
        *,
        chapter_id: str,
        executor: TransformExecutor,
    ) -> ImageArtifact:
        hook = "transform_image"
        await self._start(hook, url=artifact.source_url, chapter_id=chapter_id, url_is_locator=True)
        value = await executor.run(
            lambda: self._invoke_transform(hook, lambda: plugin.transform_image(artifact, context))
        )
        validation.validate_artifact(self.plugin_id, hook, value)
        await self._finish(
            hook,
            url=value.source_url,
            chapter_id=chapter_id,
            bytes_count=len(value.data),
            url_is_locator=True,
        )
        return value

    async def transform_processor(
        self,
        processor: ImageProcessor,
        artifact: ImageArtifact,
        context: TransformContext,
        *,
        chapter_id: str,
        executor: TransformExecutor,
    ) -> ImageArtifact:
        hook = "transform"
        await self._start(
            hook,
            module="processor",
            url=artifact.source_url,
            chapter_id=chapter_id,
            url_is_locator=True,
        )
        value = await executor.run(lambda: self._invoke_transform(hook, lambda: processor.transform(artifact, context)))
        validation.validate_artifact(self.plugin_id, hook, value)
        await self._finish(
            hook,
            module="processor",
            url=value.source_url,
            chapter_id=chapter_id,
            bytes_count=len(value.data),
            url_is_locator=True,
        )
        return value

    async def image_save_options(
        self,
        plugin: object,
        artifact: ImageArtifact,
        context: TransformContext,
        *,
        chapter_id: str,
        executor: TransformExecutor,
    ) -> ImageSaveOptions | None:
        hook = "image_save_options"
        callback = self._invoke_sync(hook, lambda: getattr(plugin, hook, None))
        if callback is None:
            return None
        if not callable(callback):
            raise classified(
                self._error(hook, "image_save_options must be callable"),
                "plugin_image_save_options_must_be_callable_cae5e3c2",
                {},
                phase="plugin_hook",
            )
        await self._start(hook, url=artifact.source_url, chapter_id=chapter_id, url_is_locator=True)
        value = await executor.run(lambda: self._invoke_transform(hook, lambda: callback(artifact, context)))
        validation.validate_save_options(self.plugin_id, hook, value)
        await self._finish(hook, url=artifact.source_url, chapter_id=chapter_id, url_is_locator=True)
        return cast(ImageSaveOptions | None, value)

    def _invoke_transform(self, hook: str, callback: Callable[[], _T]) -> _T:
        value = self._invoke_sync(hook, callback)
        if inspect.isawaitable(value):
            if inspect.iscoroutine(value):
                value.close()
            raise classified(
                self._error(hook, "image transforms must be synchronous; replace async def with def"),
                "plugin_image_transforms_must_be_synchronous_replace_asy_dddc5a0d",
                {},
                phase="plugin_hook",
            )
        return value

    async def cleanup_after_use(self, plugin: object) -> None:
        """Run an optional hook after runtime has finished using one plugin instance."""
        with monitor_hook(self.plugin_id, "cleanup_after_use"):
            await self._cleanup_after_use(plugin)

    async def _cleanup_after_use(self, plugin: object) -> None:
        hook = "cleanup_after_use"
        callback = getattr(plugin, hook, None)
        if callback is None:
            return
        if not callable(callback):
            raise classified(
                self._error(hook, "cleanup hook must be callable"),
                "plugin_cleanup_hook_must_be_callable_3f7d9617",
                {},
                phase="plugin_hook",
            )
        try:
            result = callback()
            if inspect.isawaitable(result):
                result = await result
        except ImageDownloaderError as exc:
            raise classified(
                self._error(hook, "plugin hook failed"), "plugin_plugin_hook_failed_bb876a08", {}, phase="plugin_hook"
            ) from exc
        except Exception as exc:
            raise classified(
                self._error(hook, "plugin hook failed"), "plugin_plugin_hook_failed_bb876a08", {}, phase="plugin_hook"
            ) from exc
        if result is not None:
            raise classified(
                self._error(hook, "cleanup hook must return None"),
                "plugin_cleanup_hook_must_return_none_da7bf831",
                {},
                phase="plugin_hook",
            )

    def apply_auth(self, flow: AuthFlow, request: RequestSpec) -> RequestSpec:
        hook = "auth_apply"
        value = self._invoke_sync(hook, lambda: flow.apply(request))
        validation.validate_request(self.plugin_id, hook, value, allow_none=False)
        assert isinstance(value, RequestSpec)
        return value

    async def initialize_auth(self, flow: AuthFlow, context: AuthContext) -> AuthLease | None:
        value = await self._invoke_async("auth_initialize", lambda: flow.initialize(context))
        if value is None:
            return None
        if not isinstance(value, AuthLease):
            raise classified(
                self._error("auth_initialize", "initialize must return AuthLease"),
                "plugin_initialize_must_return_authlease_b9a2daf8",
                {},
                phase="plugin_hook",
            )
        validation.validate_auth_data(self.plugin_id, "auth_initialize", value)
        return value

    async def login_auth(self, flow: AuthFlow, context: AuthContext) -> AuthLease:
        value = await self._invoke_async("auth_login", lambda: flow.login(context))
        if not isinstance(value, AuthLease):
            raise classified(
                self._error("auth_login", "login must return AuthLease"),
                "plugin_login_must_return_authlease_ea24a95d",
                {},
                phase="plugin_hook",
            )
        validation.validate_auth_data(self.plugin_id, "auth_login", value)
        return value

    async def refresh_auth(self, flow: AuthFlow, context: AuthContext) -> AuthLease:
        value = await self._invoke_async("auth_refresh", lambda: flow.refresh(context))
        if not isinstance(value, AuthLease):
            raise classified(
                self._error("auth_refresh", "refresh must return AuthLease; refresh(failed, response) was removed"),
                "plugin_refresh_must_return_authlease_refresh_failed_res_6ef92a63",
                {},
                phase="plugin_hook",
            )
        validation.validate_auth_data(self.plugin_id, "auth_refresh", value)
        return value

    async def verify_auth(self, flow: AuthFlow, context: AuthContext) -> AuthVerification:
        value = await self._invoke_async("auth_verify", lambda: flow.verify(context))
        if not isinstance(value, AuthVerification):
            raise classified(
                self._error("auth_verify", "verify must return AuthVerification"),
                "plugin_verify_must_return_authverification_cbe523cc",
                {},
                phase="plugin_hook",
            )
        if value.lease is not None:
            if not isinstance(value.lease, AuthLease):
                raise classified(
                    self._error("auth_verify", "verification lease must be AuthLease"),
                    "plugin_verification_lease_must_be_authlease_7a4d52c2",
                    {},
                    phase="plugin_hook",
                )
            validation.validate_auth_data(self.plugin_id, "auth_verify", value.lease)
        return value

    def classify_auth(self, flow: AuthFlow, request: RequestSpec, response: RequestResponse) -> AuthDecision:
        value = self._invoke_sync("auth_classify_response", lambda: flow.classify_response(request, response))
        if not isinstance(value, AuthDecision):
            raise classified(
                self._error("auth_classify_response", "classify_response must return AuthDecision"),
                "plugin_classify_response_must_return_authdecision_b0f14c95",
                {},
                phase="plugin_hook",
            )
        return value
