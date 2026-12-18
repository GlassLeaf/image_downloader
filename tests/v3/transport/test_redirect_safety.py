from __future__ import annotations

import asyncio
from dataclasses import replace

import httpx
import pytest
from support.auth import approved_operation

from image_downloader import AuthContext, AuthLease, AuthMode, BaseAuthFlow
from image_downloader.config import AppConfig
from image_downloader.configuration.models import PluginSettings
from image_downloader.exceptions import AuthScopeError, RedirectPolicyError, ResponseSizeLimitError
from image_downloader.models import RequestSpec
from image_downloader.transport.gateway import RequestGateway


class _HeaderFlow(BaseAuthFlow):
    async def initialize(self, auth_context: AuthContext) -> AuthLease:
        return AuthLease()

    def apply(self, request: RequestSpec) -> RequestSpec:
        return replace(request, headers={**request.headers, "X-Secret": "credential"})

    async def refresh(self, auth_context: AuthContext) -> AuthLease:

        return AuthLease()


async def _gateway(config: AppConfig, handler) -> RequestGateway:
    gateway = RequestGateway(config)
    await gateway.client.aclose()
    gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
    return gateway


def test_authenticated_redirect_to_unlisted_origin_never_sends_secret() -> None:
    async def scenario() -> None:
        seen: list[tuple[str, str | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((str(request.url), request.headers.get("X-Secret")))
            return httpx.Response(302, headers={"Location": "https://other.test/target"}, request=request)

        gateway = await _gateway(AppConfig(), handler)
        session = approved_operation(
            gateway,
            origins=(),
            plugin_id="com.example.site",
            operation_url="https://origin.test/gallery",
            auth_flow_factory=lambda _: _HeaderFlow(),
        )
        try:
            with pytest.raises(AuthScopeError, match="undeclared"):
                await session.execute(RequestSpec("https://origin.test/start"))
            assert seen == [("https://origin.test/start", "credential")]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_allowlisted_authenticated_redirect_and_same_origin_hops_keep_auth() -> None:
    async def scenario() -> None:
        seen: list[tuple[str, str | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((str(request.url), request.headers.get("X-Secret")))
            if request.url.path == "/start":
                return httpx.Response(302, headers={"Location": "/middle"}, request=request)
            if request.url.path == "/middle":
                return httpx.Response(302, headers={"Location": "https://cdn.test/image"}, request=request)
            return httpx.Response(200, content=b"image", request=request)

        gateway = await _gateway(AppConfig(), handler)
        session = approved_operation(
            gateway,
            origins=(),
            plugin_id="com.example.site",
            operation_url="https://origin.test/gallery",
            auth_flow_factory=lambda _: _HeaderFlow(),
            settings=PluginSettings.model_validate(
                {"endpoints": {"assets": {"origin": "https://cdn.test", "auth": "session"}}}
            ),
        )
        try:
            response = await session.execute(RequestSpec("https://origin.test/start"))
            assert response.body == b"image"
            assert seen == [
                ("https://origin.test/start", "credential"),
                ("https://origin.test/middle", "credential"),
                ("https://cdn.test/image", "credential"),
            ]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_authenticated_https_to_http_downgrade_is_rejected_even_if_allowlisted() -> None:
    async def scenario() -> None:
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return httpx.Response(302, headers={"Location": "http://cdn.test/image"}, request=request)

        gateway = await _gateway(AppConfig(), handler)
        session = approved_operation(
            gateway,
            origins=(),
            plugin_id="com.example.site",
            operation_url="https://origin.test/gallery",
            auth_flow_factory=lambda _: _HeaderFlow(),
            settings=PluginSettings.model_validate(
                {"endpoints": {"assets": {"origin": "http://cdn.test", "auth": "session"}}}
            ),
        )
        try:
            with pytest.raises(AuthScopeError, match="downgrade"):
                await session.execute(RequestSpec("https://origin.test/start"))
            assert seen == ["https://origin.test/start"]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_anonymous_cross_origin_redirect_strips_all_caller_and_client_headers() -> None:
    async def scenario() -> None:
        seen: list[tuple[str, dict[str, str]]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((str(request.url), dict(request.headers)))
            if request.url.host == "origin.test":
                return httpx.Response(302, headers={"Location": "https://cdn.test/image"}, request=request)
            return httpx.Response(200, content=b"image", request=request)

        config = AppConfig.model_validate({"network": {"headers": {"X-Global-Secret": "global"}}})
        gateway = await _gateway(config, handler)
        gateway.client.headers["X-Global-Secret"] = "global"
        try:
            response = await gateway.execute(
                RequestSpec(
                    "https://origin.test/start",
                    headers={"X-Secret": "manual"},
                    cookies={"session": "cookie-secret"},
                    referer="https://origin.test/private?token=secret",
                    auth=AuthMode.NONE,
                )
            )
            assert response.body == b"image"
            assert seen[0][1]["x-secret"] == "manual"
            assert seen[1][0] == "https://cdn.test/image"
            assert set(seen[1][1]) == {"host", "accept"}
            assert seen[1][1]["accept"] == "*/*"
        finally:
            await gateway.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status", "expected_method"),
    [(301, "GET"), (302, "GET"), (303, "GET"), (307, "POST"), (308, "POST")],
)
def test_same_origin_redirect_keeps_httpx_method_semantics(status: int, expected_method: str) -> None:
    async def scenario() -> None:
        methods: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            methods.append(request.method)
            if request.url.path == "/start":
                return httpx.Response(status, headers={"Location": "/done"}, request=request)
            return httpx.Response(200, content=b"ok", request=request)

        gateway = await _gateway(AppConfig(), handler)
        try:
            result = await gateway.execute(RequestSpec("https://origin.test/start", method="POST", form={"a": "b"}))
            assert result.body == b"ok"
            assert methods == ["POST", expected_method]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_anonymous_cross_origin_redirect_cannot_forward_post_body() -> None:
    async def scenario() -> None:
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return httpx.Response(307, headers={"Location": "https://cdn.test/target"}, request=request)

        gateway = await _gateway(AppConfig(), handler)
        try:
            with pytest.raises(RedirectPolicyError, match="request body") as raised:
                await gateway.execute(RequestSpec("https://origin.test/start", method="POST", form={"token": "secret"}))
            assert seen == ["https://origin.test/start"]
            assert raised.value.request_url == "https://origin.test/start"
            assert raised.value.redirect_url == "https://cdn.test/target"
            assert raised.value.http_status == 307
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_follow_redirects_false_returns_initial_response() -> None:
    async def scenario() -> None:
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return httpx.Response(302, headers={"Location": "https://cdn.test/target"}, request=request)

        gateway = await _gateway(AppConfig.model_validate({"network": {"follow_redirects": False}}), handler)
        try:
            response = await gateway.execute(RequestSpec("https://origin.test/start", auth=AuthMode.NONE))
            assert response.status == 302
            assert seen == ["https://origin.test/start"]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_redirect_loop_stops_at_configured_client_limit() -> None:
    async def scenario() -> None:
        seen = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal seen
            seen += 1
            return httpx.Response(302, headers={"Location": "/again"}, request=request)

        gateway = await _gateway(AppConfig(), handler)
        try:
            with pytest.raises(RedirectPolicyError, match="redirect limit"):
                await gateway.execute(RequestSpec("https://origin.test/start"))
            assert seen == gateway.client.max_redirects + 1
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_each_redirect_hop_checks_the_auth_origin() -> None:
    async def scenario() -> None:
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            target = "https://cdn.test/middle" if request.url.host == "origin.test" else "https://other.test/end"
            return httpx.Response(302, headers={"Location": target}, request=request)

        gateway = await _gateway(AppConfig(), handler)
        session = approved_operation(
            gateway,
            origins=(),
            plugin_id="com.example.site",
            operation_url="https://origin.test/gallery",
            auth_flow_factory=lambda _: _HeaderFlow(),
            settings=PluginSettings.model_validate(
                {"endpoints": {"assets": {"origin": "https://cdn.test", "auth": "session"}}}
            ),
        )
        try:
            with pytest.raises(AuthScopeError, match="undeclared"):
                await session.execute(RequestSpec("https://origin.test/start"))
            assert seen == ["https://origin.test/start", "https://cdn.test/middle"]
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_redirected_response_still_obeys_the_byte_limit() -> None:
    async def scenario() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "origin.test":
                return httpx.Response(302, headers={"Location": "https://cdn.test/image"}, request=request)
            return httpx.Response(200, content=b"12345", request=request)

        gateway = await _gateway(AppConfig.model_validate({"network": {"max_response_bytes": 4}}), handler)
        try:
            with pytest.raises(ResponseSizeLimitError, match="byte limit") as raised:
                await gateway.execute(RequestSpec("https://origin.test/start", auth=AuthMode.NONE))
            assert raised.value.response_url == "https://cdn.test/image"
            assert raised.value.http_status == 200
            assert raised.value.limit_bytes == 4
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_redirected_host_uses_its_own_concurrency_limit() -> None:
    async def scenario() -> None:
        entered = asyncio.Event()
        release = asyncio.Event()
        target_calls = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal target_calls
            if request.url.host == "origin.test":
                return httpx.Response(302, headers={"Location": "https://cdn.test/image"}, request=request)
            target_calls += 1
            if target_calls == 1:
                entered.set()
                await release.wait()
            return httpx.Response(200, content=b"ok", request=request)

        config = AppConfig.model_validate({"network": {"origin_request_concurrency": 1, "request_concurrency": 4}})
        gateway = await _gateway(config, handler)
        first = asyncio.create_task(gateway.execute(RequestSpec("https://origin.test/one", auth=AuthMode.NONE)))
        second = asyncio.create_task(gateway.execute(RequestSpec("https://origin.test/two", auth=AuthMode.NONE)))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            await asyncio.sleep(0.05)
            assert target_calls == 1
        finally:
            release.set()
            await asyncio.gather(first, second)
            await gateway.close()
        assert target_calls == 2

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("scope", "first_host", "second_host", "key"),
    [
        ("origin", "a.example.com", "a.example.com", "https://a.example.com:443"),
        ("site", "a.example.com", "b.example.com", "example.com"),
        ("site", "a.tenant.pages.dev", "b.tenant.pages.dev", "tenant.pages.dev"),
    ],
)
def test_shared_destination_limit_releases_active_and_waiting_requests(scope, first_host, second_host, key):
    first_url = f"https://{first_host}/first"
    second_url = f"https://{second_host}/second"
    field = "origin_request_concurrency" if scope == "origin" else "registrable_domain_request_concurrency"
    config = AppConfig.model_validate({"network": {"request_concurrency": 3, field: 1}})

    async def scenario():
        reading = asyncio.Event()
        closed = asyncio.Event()
        sent = []

        class BlockingBody(httpx.AsyncByteStream):
            async def __aiter__(self):
                reading.set()
                await asyncio.Future()
                yield b""

            async def aclose(self):
                closed.set()

        async def handle(request):
            sent.append(str(request.url))
            if str(request.url) == first_url:
                return httpx.Response(200, stream=BlockingBody())
            return httpx.Response(200, content=b"ok")

        gateway = RequestGateway(config, transport_factory=lambda: httpx.MockTransport(handle))
        fork = RequestGateway(AppConfig(), transport_factory=gateway.transport_factory, limit_parent=gateway)
        limiter = gateway._origin_limits if scope == "origin" else gateway._site_limits
        assert limiter is not None
        first = asyncio.create_task(gateway.execute(RequestSpec(first_url, auth=AuthMode.NONE)))
        waiting = None
        try:
            await asyncio.wait_for(reading.wait(), 5)
            waiting = asyncio.create_task(fork.execute(RequestSpec(second_url, auth=AuthMode.NONE)))
            async with asyncio.timeout(5):
                while limiter._entries[key].users != 2:
                    await asyncio.sleep(0)
            assert sent == [first_url]
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
            await fork.close()
            assert limiter._entries[key].users == 1
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            assert closed.is_set()
            assert (await gateway.execute(RequestSpec(second_url, auth=AuthMode.NONE))).body == b"ok"
            for index in range(12):
                await gateway.execute(RequestSpec(f"https://example{index}.test/image", auth=AuthMode.NONE))
            assert not limiter._entries
        finally:
            tasks = [first] if waiting is None else [first, waiting]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await gateway.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("first_host", "second_host"),
    [("alice.pages.dev", "bob.pages.dev"), ("a.example.test", "b.example.test")],
)
def test_independent_sites_do_not_share_destination_limit(first_host, second_host):
    async def scenario():
        started = asyncio.Event()
        release = asyncio.Event()

        async def handle(request):
            if request.url.host == first_host:
                started.set()
                await release.wait()
            return httpx.Response(200, content=b"ok")

        config = AppConfig.model_validate(
            {"network": {"request_concurrency": 2, "registrable_domain_request_concurrency": 1}}
        )
        gateway = RequestGateway(config, transport_factory=lambda: httpx.MockTransport(handle))
        first = asyncio.create_task(gateway.execute(RequestSpec(f"https://{first_host}/", auth=AuthMode.NONE)))
        try:
            await asyncio.wait_for(started.wait(), 5)
            other = await asyncio.wait_for(
                gateway.execute(RequestSpec(f"https://{second_host}/", auth=AuthMode.NONE)), 5
            )
            assert other.body == b"ok"
            assert not first.done()
        finally:
            release.set()
            await asyncio.gather(first, return_exceptions=True)
            await gateway.close()
        assert gateway._site_limits is not None and not gateway._site_limits._entries

    asyncio.run(scenario())
