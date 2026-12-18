from __future__ import annotations

import asyncio
import hashlib
import io
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from PIL import Image
from support.auth import approved_operation
from support.operations import build_site

from image_downloader import (
    AuthContext,
    AuthLease,
    AuthMode,
    BaseAuthFlow,
    DownloadRequest,
    UpdateCheckRequest,
)
from image_downloader.application.concurrency import bounded
from image_downloader.application.site_operation import _effective_download_policy
from image_downloader.config import AppConfig, PluginDownloadPolicy
from image_downloader.configuration.models import PluginSettings
from image_downloader.exceptions import (
    AuthenticationError,
    AuthScopeError,
    ImageDecodeError,
    ImageDimensionLimitError,
    ImageProcessorClosedError,
    ImageWorkerError,
    PluginError,
    ResponseSizeLimitError,
    UpdateStateError,
)
from image_downloader.media import ImageProcessor
from image_downloader.models import (
    Chapter,
    DownloadManifest,
    RequestResponse,
    RequestSpec,
    UpdateCandidate,
    UpdateChangeKind,
    UpdateSnapshot,
)
from image_downloader.observability.events import EventName
from image_downloader.observability.logging import safe_log_text
from image_downloader.runtime import (
    OutputAllocator,
    OutputFormatContext,
    RequestGateway,
    RuntimeComposer,
    UpdateState,
)
from image_downloader.storage import FileSystem, safe_component


def _config(**network: object) -> AppConfig:
    return AppConfig.model_validate({"network": network})


def test_plugin_download_policy_only_lowers_global_limits_and_can_preserve_order() -> None:
    config = AppConfig.model_validate(
        {
            "network": {"request_concurrency": 4},
            "download": {"chapter_concurrency": 3, "image_concurrency_per_chapter": 2},
        }
    )
    effective = _effective_download_policy(
        config,
        PluginDownloadPolicy(
            request_concurrency=9,
            chapter_concurrency=1,
            image_concurrency_per_chapter=9,
        ),
    )
    assert (effective.request_concurrency, effective.chapter_concurrency, effective.image_concurrency_per_chapter) == (
        4,
        1,
        2,
    )
    ordered = _effective_download_policy(config, PluginDownloadPolicy(preserve_image_start_order=True))
    assert (ordered.chapter_concurrency, ordered.image_concurrency_per_chapter) == (1, 1)


def _png(width: int, height: int) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="PNG")
    return output.getvalue()


def test_response_byte_limit_checks_declared_and_streamed_lengths() -> None:
    async def scenario() -> None:
        config = _config(max_response_bytes=4)
        gateway = RequestGateway(config)
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"12345", request=request))
        )
        try:
            with pytest.raises(ResponseSizeLimitError, match="byte limit"):
                await gateway.execute(RequestSpec("https://example.test/image.png", auth=AuthMode.NONE))
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_non_idempotent_requests_retry_only_when_explicitly_enabled() -> None:
    async def scenario() -> None:
        gateway = RequestGateway(_config(max_attempts=3, retry_max_delay_seconds=0.001))
        calls = 0

        async def unavailable(
            spec: RequestSpec, *, allowed_redirect_origins: frozenset[str] | None = None
        ) -> RequestResponse:
            assert allowed_redirect_origins is None
            nonlocal calls
            calls += 1
            return RequestResponse(spec.url, 503, {}, b"")

        gateway._once = unavailable  # type: ignore[method-assign]
        response = await gateway._transport(
            RequestSpec("https://example.test/action", method="POST", auth=AuthMode.NONE)
        )
        assert response.status == 503
        assert calls == 1

        calls = 0
        response = await gateway._transport(
            RequestSpec(
                "https://example.test/action",
                method="POST",
                auth=AuthMode.NONE,
                retry_non_idempotent=True,
            )
        )
        assert response.status == 503
        assert calls == 3
        await gateway.close()

    asyncio.run(scenario())


def test_authentication_is_scoped_to_the_operation_origin() -> None:
    class Flow(BaseAuthFlow):
        async def initialize(self, auth_context: AuthContext) -> AuthLease:
            return AuthLease()

        def apply(self, request: RequestSpec) -> RequestSpec:
            return request

        async def refresh(self, auth_context: AuthContext) -> AuthLease:

            return AuthLease()

    async def scenario() -> None:
        gateway = RequestGateway(AppConfig())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"ok", request=request))
        )
        flow = Flow()
        session = approved_operation(
            gateway,
            plugin_id="com.example.gallery",
            operation_url="https://example.test/gallery",
            auth_flow_factory=lambda _: flow,
            settings=PluginSettings.model_validate(
                {"endpoints": {"assets": {"origin": "https://cdn.example.test", "auth": "session"}}}
            ),
        )
        try:
            assert (await session.execute(RequestSpec("https://cdn.example.test/image.png"))).body == b"ok"
            with pytest.raises(AuthScopeError, match="undeclared"):
                await session.execute(RequestSpec("https://attacker.test/image.png"))
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_base_auth_flow_uses_implicit_operation_origin() -> None:
    class Flow(BaseAuthFlow):
        async def initialize(self, auth_context: AuthContext) -> AuthLease:
            return AuthLease()

        def apply(self, request: RequestSpec) -> RequestSpec:
            return request

        async def refresh(self, auth_context: AuthContext) -> AuthLease:

            return AuthLease()

    async def scenario() -> None:
        gateway = RequestGateway(AppConfig())
        flow = Flow()
        approved_operation(
            gateway,
            plugin_id="com.example.gallery",
            operation_url="https://example.test/gallery",
            auth_flow_factory=lambda _: flow,
        )
        await gateway.close()

    asyncio.run(scenario())


def test_auth_flow_boundary_rejects_an_incomplete_implementation() -> None:
    async def scenario() -> None:
        gateway = RequestGateway(AppConfig())
        try:
            with pytest.raises(PluginError, match="AuthFlow"):
                approved_operation(
                    gateway,
                    plugin_id="com.example.gallery",
                    operation_url="https://example.test/gallery",
                    auth_flow_factory=lambda _: object(),
                )
        finally:
            await gateway.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("limit", [None, 8])
def test_redundant_network_limiters_are_not_created(limit: int | None, monkeypatch) -> None:
    def unexpected_domain_lookup(_host):
        pytest.fail("registrable domain must not be computed when the site limiter is disabled")

    monkeypatch.setattr("image_downloader.transport.gateway.registrable_domain", unexpected_domain_lookup)

    async def scenario() -> None:
        gateway = RequestGateway(
            AppConfig.model_validate(
                {
                    "network": {
                        "origin_request_concurrency": limit,
                        "registrable_domain_request_concurrency": limit,
                    }
                }
            )
        )
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"ok", request=request))
        )
        try:
            await gateway.execute(RequestSpec("https://a.example.com/one", auth=AuthMode.NONE))
            await gateway.execute(RequestSpec("https://b.example.com/two", auth=AuthMode.NONE))
            assert gateway._origin_limits is None
            assert gateway._site_limits is None
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_image_pixel_limit_is_disabled_by_default_and_opt_in() -> None:
    data = _png(20, 20)
    original_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = 1
    try:
        with ImageProcessor() as processor:
            assert processor.inspect(data) == "image/png"
            assert Image.MAX_IMAGE_PIXELS == 1
            with pytest.raises(ImageDimensionLimitError, match="pixel limit"):
                processor.inspect(data, max_pixels=399)
            assert Image.MAX_IMAGE_PIXELS == 1
    finally:
        Image.MAX_IMAGE_PIXELS = original_limit


def test_image_processor_close_is_idempotent_and_rejects_new_work() -> None:
    processor = ImageProcessor()
    assert processor.inspect(_png(1, 1)) == "image/png"
    processor.close()
    processor.close()
    with pytest.raises(ImageProcessorClosedError, match="image processor is closed"):
        processor.inspect(_png(1, 1))


def test_broken_idle_image_worker_is_replaced_on_submit() -> None:
    with ImageProcessor() as processor:
        assert processor.inspect(_png(1, 1)) == "image/png"
        previous = processor._worker_manager._worker
        assert previous is not None
        previous.process.kill()
        previous.process.join(10)
        assert processor.inspect(_png(1, 1)) == "image/png"
        assert processor._worker_manager._worker is not previous
        replacement = processor._worker_manager._worker
        with pytest.raises(ImageDecodeError):
            processor.inspect(b"invalid image")
        assert processor._worker_manager._worker is replacement


def _block_image_worker(started: Path) -> None:
    started.touch()
    time.sleep(60)


def _wait_for_worker_marker(path: Path) -> None:
    deadline = time.monotonic() + 10
    while not path.exists():
        assert time.monotonic() < deadline
        time.sleep(0.01)


@pytest.mark.parametrize("closing", [False, True])
def test_image_worker_failure_settles_current_image_and_releases_waiters(monkeypatch, closing, tmp_path):
    submitted = tmp_path / "started"
    waiting = threading.Event()
    data = _png(1, 1)
    with ImageProcessor() as processor, ThreadPoolExecutor(max_workers=3) as callers:
        manager = processor._worker_manager
        processor.inspect(data)
        previous = manager._worker
        assert previous is not None
        wait_for = manager._condition.wait_for

        def observe_wait(predicate, timeout=None):
            if not predicate():
                waiting.set()
            return wait_for(predicate, timeout)

        monkeypatch.setattr(manager._condition, "wait_for", observe_wait)
        failing = callers.submit(processor._submit, _block_image_worker, submitted)
        cleanup = None
        try:
            _wait_for_worker_marker(submitted)
            following = callers.submit(processor.describe, data)
            assert waiting.wait(timeout=5)
            if closing:
                cleanup = callers.submit(processor.close)
                with manager._condition:
                    assert wait_for(lambda: manager._closed, timeout=5)
        finally:
            previous.process.kill()
        with pytest.raises(ImageWorkerError, match="image worker process failed"):
            failing.result(timeout=10)
        if cleanup is None:
            assert following.result(timeout=10).format == "PNG"
            assert manager._worker is not previous
        else:
            with pytest.raises(ImageProcessorClosedError):
                following.result(timeout=10)
            cleanup.result(timeout=10)
            assert manager._worker is None


def test_legacy_shortening_is_opt_in_but_native_overflow_is_always_fitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import image_downloader.output.output_allocator as module
    from image_downloader.storage._path_limits import _ComponentLimit

    monkeypatch.setattr(module, "_component_limit", lambda parent: _ComponentLimit(255, False))
    title = "a" * 300
    assert safe_component(title) == title
    chapter = Chapter(1, title)
    context = OutputFormatContext(
        DownloadManifest("content", (chapter,)), chapter, "https://example.test/content", "com.example.site"
    )

    unlimited = OutputAllocator(FileSystem(tmp_path.resolve()), AppConfig())
    original = "0001_content_" + title
    assert unlimited.chapter_directory(context).name == (
        original[:246] + "_" + hashlib.sha256(original.encode()).hexdigest()[:8]
    )
    short_chapter = Chapter(1, "short title")
    short_context = OutputFormatContext(
        DownloadManifest("content", (short_chapter,)), short_chapter, "https://example.test/content", "com.example.site"
    )
    assert unlimited.chapter_directory(short_context).name == "0001_content_short title"

    limited_config = AppConfig.model_validate(
        {"output": {"directory_format": "%CHAPTER_TITLE%", "max_component_length": 16}}
    )
    limited = OutputAllocator(FileSystem(tmp_path.resolve()), limited_config).chapter_directory(context).name
    assert len(limited) == 16
    assert limited == safe_component(title, max_length=16)


def test_corrupt_update_state_is_not_silently_discarded(tmp_path: Path) -> None:
    filesystem = FileSystem(tmp_path.resolve())
    filesystem.write_bytes_atomic(Path("updates.json"), b"not-json")
    with pytest.raises(UpdateStateError, match="cannot be read"):
        UpdateState(filesystem).records()


def test_bounded_scheduler_does_not_create_all_queued_jobs_after_failure() -> None:
    async def scenario() -> None:
        started: list[int] = []

        async def job(index: int) -> int:
            started.append(index)
            if index == 0:
                raise RuntimeError("stop")
            await asyncio.sleep(0)
            return index

        factories = [lambda index=index: job(index) for index in range(20)]
        with pytest.raises(RuntimeError, match="stop"):
            await bounded(factories, 2)  # type: ignore[arg-type]
        assert len(started) <= 2

    asyncio.run(scenario())


def test_structured_log_text_removes_control_characters() -> None:
    rendered = safe_log_text("title\nerror: forged\r\nAuthorization: secret")
    assert "\n" not in rendered
    assert "\r" not in rendered
    assert "secret" not in rendered


def test_complete_builtin_download_exercises_streaming_pipeline_and_skip(tmp_path: Path) -> None:
    async def scenario() -> None:
        data_root = (tmp_path / "data").resolve()
        plugin_root = (tmp_path / "plugins").resolve()
        config = AppConfig.model_validate(
            {
                "storage": {"data_root": str(data_root)},
                "plugins": {"root": str(plugin_root)},
                "security": {"plugin_verification": "bypass-all"},
                "output": {"existing_file": "skip"},
                "logging": {"console": {"enabled": False}},
                "notification": {"enabled": False},
            }
        )
        service = RuntimeComposer(config, config_root=tmp_path.resolve(), plugin_root=plugin_root).compose()
        await service.gateway.client.aclose()
        image_data = _png(12, 8)

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/gallery":
                return httpx.Response(
                    200,
                    headers={"content-type": "text/html"},
                    content=b"<title>Gallery</title><img src='/one.png'>",
                    request=request,
                )
            return httpx.Response(200, headers={"content-type": "image/png"}, content=image_data, request=request)

        service.gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            first = await service.download(DownloadRequest(url="https://example.test/gallery"))
            second = await service.download(DownloadRequest(url="https://example.test/gallery"))
            assert len(first.saved_files) == 1
            assert len(second.skipped_files) == 1
            saved = data_root / "profiles" / "default" / "downloads" / "0001_Gallery_Gallery" / "0001.png"
            assert saved.is_file()
            assert "save:" in saved.with_name("log.log").read_text(encoding="utf-8")
        finally:
            await service.close()

    asyncio.run(scenario())


def test_update_snapshots_report_added_changed_and_removed_entries(tmp_path: Path) -> None:
    class UpdatePlugin:
        def __init__(self) -> None:
            self.snapshots = [
                UpdateSnapshot(
                    "https://example.test/gallery",
                    (
                        UpdateCandidate("https://example.test/a", "a", "1"),
                        UpdateCandidate("https://example.test/b", "b", "1"),
                    ),
                    datetime.now(UTC),
                ),
                UpdateSnapshot(
                    "https://example.test/gallery",
                    (
                        UpdateCandidate("https://example.test/a", "a", "2"),
                        UpdateCandidate("https://example.test/c", "c", "1"),
                    ),
                    datetime.now(UTC),
                ),
            ]

        def auth_flow(self, _context: object) -> None:
            return None

        async def check_updates(self, _url: str, _context: object) -> UpdateSnapshot:
            return self.snapshots.pop(0)

    async def scenario() -> None:
        data_root = (tmp_path / "data").resolve()
        plugin_root = (tmp_path / "plugins").resolve()
        config = AppConfig.model_validate(
            {
                "storage": {"data_root": str(data_root)},
                "plugins": {"root": str(plugin_root)},
                "security": {"plugin_verification": "bypass-all"},
                "logging": {"console": {"enabled": False}},
                "notification": {"enabled": False},
            }
        )
        service = RuntimeComposer(config, config_root=tmp_path.resolve(), plugin_root=plugin_root).compose()
        record = service.registry.records["core.generic-html"]
        plugin = UpdatePlugin()
        service.registry.acquire_site = AsyncMock(side_effect=lambda *_args, **_kwargs: (record, plugin))  # type: ignore[method-assign]
        observed: list[EventName] = []
        for event in (EventName.UPDATE_CHECK_STARTED, EventName.UPDATED_URL_FOUND, EventName.UPDATE_CHECK_FINISHED):
            service.events.on(event, lambda _payload, event=event: observed.append(event))
        try:
            first = await service.check_updates(UpdateCheckRequest(url="https://example.test/gallery"))
            second = await service.check_updates(UpdateCheckRequest(url="https://example.test/gallery"))
            assert [change.kind for change in first.changes] == [UpdateChangeKind.ADDED, UpdateChangeKind.ADDED]
            assert {change.kind for change in second.changes} == {
                UpdateChangeKind.CHANGED,
                UpdateChangeKind.ADDED,
                UpdateChangeKind.REMOVED,
            }
            assert observed == [
                EventName.UPDATE_CHECK_STARTED,
                EventName.UPDATED_URL_FOUND,
                EventName.UPDATED_URL_FOUND,
                EventName.UPDATE_CHECK_FINISHED,
                EventName.UPDATE_CHECK_STARTED,
                EventName.UPDATED_URL_FOUND,
                EventName.UPDATED_URL_FOUND,
                EventName.UPDATE_CHECK_FINISHED,
            ]
        finally:
            await service.close()

    asyncio.run(scenario())


def test_concurrent_auth_refresh_applies_credentials_once_per_retry() -> None:
    class Flow(BaseAuthFlow):
        async def initialize(self, auth_context: AuthContext) -> AuthLease:
            return AuthLease()

        def __init__(self) -> None:
            self.token = 0
            self.apply_calls = 0
            self.refresh_calls = 0

        def apply(self, request: RequestSpec) -> RequestSpec:
            self.apply_calls += 1
            return replace(request, headers={**request.headers, "Authorization": f"Bearer {self.token}"})

        async def refresh(self, auth_context: AuthContext) -> AuthLease:
            self.refresh_calls += 1
            self.token += 1
            return AuthLease()

    async def scenario() -> None:
        gateway = RequestGateway(AppConfig())
        flow = Flow()
        session = approved_operation(
            gateway,
            plugin_id="com.example.gallery",
            operation_url="https://example.test/gallery",
            auth_flow_factory=lambda _: flow,
        )
        initial_requests = 0

        async def transport(
            request: RequestSpec,
            *,
            plugin_id: str | None = None,
            allowed_redirect_origins: Callable[[str], bool] | None = None,
        ) -> RequestResponse:
            assert plugin_id == "com.example.gallery"
            assert allowed_redirect_origins is not None
            assert allowed_redirect_origins("https://example.test:443")
            with pytest.raises(AuthScopeError, match="undeclared"):
                allowed_redirect_origins("https://other.test:443")
            nonlocal initial_requests
            if request.headers.get("Authorization") == "Bearer 0":
                initial_requests += 1
                while initial_requests < 2:
                    await asyncio.sleep(0)
                return RequestResponse(request.url, 401, {}, b"")
            return RequestResponse(request.url, 200, {}, b"ok")

        gateway._transport = transport  # type: ignore[method-assign]
        try:
            await asyncio.gather(
                session.execute(RequestSpec("https://example.test/a")),
                session.execute(RequestSpec("https://example.test/b")),
            )
            assert flow.refresh_calls == 1
            assert flow.apply_calls == 4
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_concurrent_operation_sessions_do_not_share_auth_or_plugin_identity() -> None:
    class Flow(BaseAuthFlow):
        async def initialize(self, auth_context: AuthContext) -> AuthLease:
            return AuthLease()

        def __init__(self, token: str) -> None:
            self.token = token

        def apply(self, request: RequestSpec) -> RequestSpec:
            return replace(request, headers={**request.headers, "Authorization": self.token})

        async def refresh(self, auth_context: AuthContext) -> AuthLease:

            return AuthLease()

    async def scenario() -> None:
        gateway = RequestGateway(AppConfig())
        observed: list[tuple[str | None, str | None]] = []

        async def transport(
            request: RequestSpec,
            *,
            plugin_id: str | None = None,
            allowed_redirect_origins: Callable[[str], bool] | None = None,
        ) -> RequestResponse:
            assert allowed_redirect_origins is not None
            assert allowed_redirect_origins("https://example.test:443")
            with pytest.raises(AuthScopeError, match="undeclared"):
                allowed_redirect_origins("https://other.test:443")
            await asyncio.sleep(0)
            token = request.headers.get("Authorization")
            observed.append((plugin_id, token))
            return RequestResponse(request.url, 200, {}, (token or "").encode())

        gateway._transport = transport  # type: ignore[method-assign]
        first = approved_operation(
            gateway,
            plugin_id="com.example.first",
            operation_url="https://example.test/first",
            auth_flow_factory=lambda _: Flow("first-token"),
        )
        second = approved_operation(
            gateway,
            plugin_id="com.example.second",
            operation_url="https://example.test/second",
            auth_flow_factory=lambda _: Flow("second-token"),
        )
        try:
            responses = await asyncio.gather(
                first.execute(RequestSpec("https://example.test/a")),
                second.execute(RequestSpec("https://example.test/b")),
            )
            assert [response.body for response in responses] == [b"first-token", b"second-token"]
            assert set(observed) == {
                ("com.example.first", "first-token"),
                ("com.example.second", "second-token"),
            }
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_download_service_creates_a_distinct_request_session_for_each_operation(tmp_path: Path) -> None:
    async def scenario() -> None:
        data_root = (tmp_path / "data").resolve()
        plugin_root = (tmp_path / "plugins").resolve()
        config = AppConfig.model_validate(
            {
                "storage": {"data_root": str(data_root)},
                "plugins": {"root": str(plugin_root)},
                "security": {"plugin_verification": "bypass-all"},
            }
        )
        service = RuntimeComposer(config, config_root=tmp_path.resolve(), plugin_root=plugin_root).compose()
        try:
            first = await build_site(service, "https://example.test/first")
            second = await build_site(service, "https://example.test/second")
            assert first.gateway is not second.gateway
            assert first.context.requests is not second.context.requests
            assert first.gateway._shared is service.gateway
            assert second.gateway._shared is service.gateway
        finally:
            await service.close()

    asyncio.run(scenario())


def test_close_releases_gateway_and_logger_when_cookie_delta_persistence_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        data_root = (tmp_path / "data").resolve()
        plugin_root = (tmp_path / "plugins").resolve()
        config = AppConfig.model_validate(
            {
                "storage": {"data_root": str(data_root)},
                "plugins": {"root": str(plugin_root)},
                "security": {"plugin_verification": "bypass-all"},
            }
        )
        service = RuntimeComposer(config, config_root=tmp_path.resolve(), plugin_root=plugin_root).compose()
        service.gateway._ensure_cookies()
        service.gateway.client.cookies.set("session", "secret", domain="example.test")
        closed: list[str] = []

        def fail_save(_baseline: object, _jar: object) -> None:
            raise AuthenticationError("save failed")

        async def close_gateway() -> None:
            closed.append("gateway")
            await service.gateway.client.aclose()

        async def close_logger() -> None:
            closed.append("logger")

        def close_image_processor() -> None:
            closed.append("image")

        monkeypatch.setattr(service.cookie_store, "persist_delta", fail_save)
        monkeypatch.setattr(service.gateway, "close", close_gateway)
        monkeypatch.setattr(service.image_processor, "close", close_image_processor)
        monkeypatch.setattr(service.logger, "close", close_logger)
        with pytest.raises(AuthenticationError, match="save failed"):
            await service.close()
        assert closed == ["gateway", "image", "logger"]

    asyncio.run(scenario())
