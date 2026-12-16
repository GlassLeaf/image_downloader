from __future__ import annotations

import asyncio
import socket
import ssl
from ipaddress import ip_address
from types import SimpleNamespace

import hpack
import httpcore
import httpx
import pytest
from hyperframe.frame import DataFrame, HeadersFrame, SettingsFrame

from image_downloader import AppConfig, AuthMode, RequestSpec
from image_downloader.application.workflow_retry import retryable
from image_downloader.configuration.runtime_loading import load_runtime_configuration
from image_downloader.exceptions import ConfigurationError, DestinationPolicyError, error_info_for
from image_downloader.transport import destination_policy as policy
from image_downloader.transport.gateway import RequestGateway

_OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
_URL = "https://gallery.test/image"


def _config(**network):
    return AppConfig.model_validate({"network": {"destination_policy": "public_only", **network}})


def _request(url=_URL):
    return RequestSpec(url, auth=AuthMode.NONE)


@pytest.fixture
def wire(monkeypatch):
    state = SimpleNamespace(
        answers={"gallery.test": ["93.184.216.34"]},
        resolutions=[],
        dials=[],
        tls=[],
        writes=[],
        refused=set(),
        response=_OK,
        http2=False,
    )

    async def resolve(host, port):
        state.resolutions.append((host, port))
        return [ip_address(value) for value in state.answers[host]]

    class Peer(httpcore.AsyncMockStream):
        async def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            state.tls.append((server_hostname, ssl_context.check_hostname, ssl_context.verify_mode))
            return self

        async def write(self, buffer, timeout=None):
            state.writes.append(buffer)

    async def connect(_backend, host, port, **_kwargs):
        state.dials.append((host, port))
        if host in state.refused:
            raise httpcore.ConnectError("test address unavailable")
        return Peer([state.response], http2=state.http2)

    monkeypatch.setattr(policy, "_resolve", resolve)
    monkeypatch.setattr(policy, "get_environment_proxies", dict)
    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", connect)
    return state


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.1.1",
        "100.64.0.1",
        "224.0.0.1",
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:10.0.0.1",
        "64:ff9b::1",
        "3fff::1",
    ],
)
def test_public_policy_excludes_special_addresses(address):
    assert policy._public_address(ip_address(address)) is None


def test_resolve_uses_numeric_literals_or_system_dns(monkeypatch):
    async def scenario():
        async def resolve(host, port, **options):
            assert (host, port) == ("gallery.test", 443)
            assert options == {"type": socket.SOCK_STREAM, "proto": socket.IPPROTO_TCP}
            return [
                (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port)),
                (socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("fe80::1", port, 0, 1)),
            ]

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
        assert await policy._resolve("gallery.test", 443) == [ip_address("93.184.216.34")]
        assert await policy._resolve("2001:4860::1", 443) == [ip_address("2001:4860::1")]

    asyncio.run(scenario())


def test_cli_configuration_loads_the_explicit_destination_policy(tmp_path):
    path = tmp_path / "app.yaml"
    assert load_runtime_configuration(None, source="defaults").config.network.destination_policy == "unrestricted"
    path.write_text(
        "config_version: 2\nconfig_format: auth-targets\nsite_plugins: {order: []}\n"
        "network: {destination_policy: public_only}\n",
        encoding="utf-8",
    )
    assert load_runtime_configuration(path).config.network.destination_policy == "public_only"


@pytest.mark.parametrize("http2", [False, True])
def test_public_policy_uses_only_approved_connection_addresses_with_original_tls_name(wire, http2):
    wire.answers["gallery.test"] = ["10.0.0.1", "2001:4860::1", "::ffff:93.184.216.34"]
    wire.refused.add("2001:4860::1")
    wire.http2 = http2
    if http2:
        headers = HeadersFrame(1)
        headers.data = hpack.Encoder().encode([(":status", "200"), ("content-length", "2")])
        headers.flags.add("END_HEADERS")
        body = DataFrame(1)
        body.data = b"ok"
        body.flags.add("END_STREAM")
        wire.response = SettingsFrame(0).serialize() + headers.serialize() + body.serialize()

    async def scenario():
        gateway = RequestGateway(_config(http2=http2))
        fork = gateway._fork()
        try:
            response = await fork.execute(_request())
            assert response.status == 200
            assert response.body == b"ok"
        finally:
            await gateway.close()

    asyncio.run(scenario())
    assert wire.resolutions == [("gallery.test", 443)]
    assert wire.dials == [("2001:4860::1", 443), ("93.184.216.34", 443)]
    assert wire.tls == [("gallery.test", True, ssl.CERT_REQUIRED)]
    if not http2:
        assert b"host: gallery.test\r\n" in b"".join(wire.writes).lower()


@pytest.mark.parametrize("redirect", [False, True])
def test_public_policy_rejects_disallowed_destination_without_sending_or_retrying(wire, redirect):
    wire.answers["restricted.test"] = ["10.0.0.1", "::1"]
    if redirect:
        wire.response = b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\nLocation: https://restricted.test/image\r\n\r\n"

    async def scenario():
        gateway = RequestGateway(_config())
        try:
            url = _URL if redirect else "https://restricted.test/image"
            with pytest.raises(DestinationPolicyError) as error:
                await gateway.execute(_request(url))
            code = error_info_for(error.value).code
            assert code == "destination_policy_error"
            assert not retryable(code)
        finally:
            await gateway.close()

    asyncio.run(scenario())
    assert wire.resolutions.count(("restricted.test", 443)) == 1
    assert wire.dials == ([("93.184.216.34", 443)] if redirect else [])


def test_public_policy_respects_direct_proxy_exceptions_and_rejects_proxy_routes(wire, monkeypatch):
    monkeypatch.setattr(
        policy,
        "get_environment_proxies",
        lambda: {
            "https://": "http://proxy.test:8080",
            "all://*gallery.test": None,
        },
    )

    async def scenario():
        gateway = RequestGateway(_config())
        try:
            assert (await gateway.execute(_request())).body == b"ok"
            with pytest.raises(DestinationPolicyError) as error:
                await gateway.execute(_request("https://other.test/image"))
            assert error_info_for(error.value).diagnostic.message == (
                "the public-only destination policy cannot use the selected proxy"
            )
        finally:
            await gateway.close()

    asyncio.run(scenario())
    assert wire.resolutions == [("gallery.test", 443)]
    assert wire.dials == [("93.184.216.34", 443)]


def test_public_policy_requires_the_builtin_direct_transport():
    with pytest.raises(ConfigurationError, match="built-in direct transport"):
        RequestGateway(_config(proxy="http://proxy.test:8080"))
    with pytest.raises(ConfigurationError, match="built-in direct transport"):
        RequestGateway(_config(), transport_factory=lambda: httpx.MockTransport(lambda _: httpx.Response(200)))
