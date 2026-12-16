"""Direct HTTP transport whose TCP connections are limited to public addresses."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncIterator, Iterable
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address

import httpcore
import httpx
from httpx._transports.default import map_httpcore_exceptions
from httpx._utils import URLPattern, get_environment_proxies

from .._diagnostic import classified
from ..configuration.models import Network
from ..exceptions import DestinationPolicyError

# Exclude special-purpose and transition ranges whose classifications changed
# across supported Python releases. IPv6 must be in global unicast space.
_IPV4_EXCLUDED = (IPv4Network("192.0.0.0/24"), IPv4Network("192.88.99.0/24"))
_IPV6_UNICAST = IPv6Network("2000::/3")
_IPV6_EXCLUDED = (IPv6Network("2001::/23"), IPv6Network("2002::/16"), IPv6Network("3fff::/20"))


def _public_address(address: IPv4Address | IPv6Address) -> str | None:
    if isinstance(address, IPv6Address):
        if address.scope_id is not None:
            return None
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
    if not address.is_global or address.is_multicast or address.is_reserved:
        return None
    if isinstance(address, IPv4Address):
        if any(address in network for network in _IPV4_EXCLUDED):
            return None
    elif address not in _IPV6_UNICAST or any(address in network for network in _IPV6_EXCLUDED):
        return None
    return str(address)


async def _resolve(host: str, port: int) -> list[IPv4Address | IPv6Address]:
    try:
        return [ip_address(host)]
    except ValueError:
        pass
    records = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
    )
    return [
        ip_address(sockaddr[0])
        for family, _, _, _, sockaddr in records
        if family in {socket.AF_INET, socket.AF_INET6} and (len(sockaddr) == 2 or not sockaddr[3])
    ]


class _PublicNetworkBackend(httpcore.AnyIOBackend):
    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        loop = asyncio.get_running_loop()
        deadline = None if timeout is None else loop.time() + timeout
        try:
            async with asyncio.timeout_at(deadline):
                candidates = dict.fromkeys(
                    address for result in await _resolve(host, port) if (address := _public_address(result)) is not None
                )
                if not candidates:
                    raise classified(DestinationPolicyError(), "error_destination_policy_error", phase="http_request")
                last_error = None
                for index, address in enumerate(candidates):
                    # Give another eligible address a chance within the same connect deadline.
                    attempt_timeout = None if deadline is None else (deadline - loop.time()) / (len(candidates) - index)
                    try:
                        return await super().connect_tcp(
                            address,
                            port,
                            timeout=attempt_timeout,
                            local_address=local_address,
                            socket_options=socket_options,
                        )
                    except (httpcore.ConnectError, httpcore.ConnectTimeout) as error:
                        last_error = error
                assert last_error is not None
                raise last_error
        except TimeoutError as error:
            raise httpcore.ConnectTimeout() from error
        except OSError as error:
            raise httpcore.ConnectError() from error


class _ResponseStream(httpx.AsyncByteStream):
    def __init__(self, response: httpcore.Response) -> None:
        self._response = response

    async def __aiter__(self) -> AsyncIterator[bytes]:
        with map_httpcore_exceptions():
            async for chunk in self._response.aiter_stream():
                yield chunk

    async def aclose(self) -> None:
        with map_httpcore_exceptions():
            await self._response.aclose()


class PublicHTTPTransport(httpx.AsyncBaseTransport):
    def __init__(self, network: Network) -> None:
        # Use HTTPX's proxy routing rules to identify routes this transport
        # cannot enforce, and keep its CA environment configuration for TLS.
        self._proxy_routes = sorted(
            (URLPattern(pattern), proxy is not None) for pattern, proxy in get_environment_proxies().items()
        )
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(),
            max_connections=network.pool_max_connections,
            max_keepalive_connections=network.pool_max_idle_connections,
            keepalive_expiry=httpx.Limits().keepalive_expiry,
            http2=network.http2,
            network_backend=_PublicNetworkBackend(),
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        for pattern, uses_proxy in self._proxy_routes:
            if pattern.matches(request.url):
                if uses_proxy:
                    raise classified(
                        DestinationPolicyError(),
                        "public_destination_proxy",
                        phase="http_request",
                    )
                break
        assert isinstance(request.stream, httpx.AsyncByteStream)
        # Preserve the URL's host for HTTP and TLS. Only the TCP destination
        # supplied by the network backend is replaced with an approved address.
        core_request = httpcore.Request(
            method=request.method,
            url=httpcore.URL(
                scheme=request.url.raw_scheme,
                host=request.url.raw_host,
                port=request.url.port,
                target=request.url.raw_path,
            ),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        with map_httpcore_exceptions():
            response = await self._pool.handle_async_request(core_request)
        return httpx.Response(
            status_code=response.status,
            headers=response.headers,
            stream=_ResponseStream(response),
            extensions=response.extensions,
        )

    async def aclose(self) -> None:
        await self._pool.aclose()
