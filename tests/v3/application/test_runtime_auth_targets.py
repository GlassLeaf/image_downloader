from __future__ import annotations

import asyncio
from dataclasses import replace
from itertools import product
from unittest.mock import AsyncMock

import httpx
import pytest
import yaml
from support.vault import MemoryKeys

from image_downloader import (
    AuthLease,
    AuthMode,
    AuthScopeError,
    BaseAuthFlow,
    CredentialAccessDeniedError,
    PermissionApprovalRequiredError,
    RequestSpec,
    compose_runtime,
    load_runtime_configuration,
)
from image_downloader.credentials.keyring import MasterKeyStore
from image_downloader.storage.auth_sessions import AuthSessionStore
from image_downloader.storage.cookies import CookieStore

PLUGIN = "core.generic-html"
ASYNC_CLIENT = httpx.AsyncClient


@pytest.fixture(autouse=True)
def artificial_keys(monkeypatch):
    keys = MemoryKeys()
    monkeypatch.setattr(MasterKeyStore, "get", lambda self, v, k: keys.get(v, k))
    monkeypatch.setattr(MasterKeyStore, "create", lambda self, v, k, value: keys.create(v, k, value))
    monkeypatch.setattr(MasterKeyStore, "delete", lambda self, v, k: keys.delete(v, k))


def configuration(tmp_path, credential="allow", login="allow", use="allow", persistence="persistent", name="main"):
    root = tmp_path / "plugins"
    root.mkdir(exist_ok=True)
    (tmp_path / "app.yaml").write_text(
        yaml.safe_dump(
            {
                "config_version": 2,
                "config_format": "auth-targets",
                "site_plugins": {"order": []},
                "plugins": {"root": str(root)},
                "storage": {"data_root": str(tmp_path / "data")},
                "notification": {"enabled": False},
                "logging": {"console": {"enabled": False}},
                "network": {"max_attempts": 1, "global_request_interval_seconds": 0},
            }
        ),
        encoding="utf-8",
    )
    directory = tmp_path / "plugin-settings"
    directory.mkdir(exist_ok=True)
    (directory / f"{PLUGIN}.yaml").write_text(
        yaml.safe_dump(
            {
                "credentials": {"personal": {"token": "TOKEN"}},
                "auth": {
                    "bindings": {
                        name: {
                            "origins": ["https://a.test"],
                            "credentials": "personal",
                            "access": {"credential_access": credential, "login": login, "auth_use": use},
                            "session": {"persistence": persistence},
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return load_runtime_configuration(tmp_path / "app.yaml")


def service(config, monkeypatch, observed, *, permission_approver=None, credential_allowed=None):
    def handler(request):
        observed.append(request)
        return httpx.Response(
            200, headers={"set-cookie": "session=canary; Secure; Path=/"} if request.url.path == "/login" else {}
        )

    client = ASYNC_CLIENT
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda *a, **kw: client(*a, **{**kw, "transport": httpx.MockTransport(handler)})
    )
    approver = AsyncMock(return_value=True)
    from image_downloader.application.infrastructure import RuntimeInfrastructure

    class Infrastructure(RuntimeInfrastructure):
        def permission_approver(self):
            return permission_approver or super().permission_approver()

    runtime = compose_runtime(config, login_approver=approver, infrastructure=Infrastructure())
    runtime._operations.credentials.set_plugin(PLUGIN, "TOKEN", "secret-canary")

    class Flow(BaseAuthFlow):
        async def initialize(self, context):
            expected = config.binding_for(PLUGIN, "https://a.test").site.provides_credentials
            if credential_allowed if credential_allowed is not None else expected:
                assert context.credentials.get("token") == "secret-canary"
            else:
                with pytest.raises(CredentialAccessDeniedError):
                    context.credentials.get("token")
            return None

        async def login(self, context):
            await context.requests.execute(RequestSpec("https://a.test/login", method="POST"))
            return AuthLease()

        def apply(self, spec):
            return replace(spec, headers={**spec.headers, "Authorization": "Bearer canary"})

    class Plugin:
        def auth_flow(self, context):
            return Flow()

    record = runtime.registry.records[PLUGIN]
    runtime.registry.acquire_site = AsyncMock(side_effect=lambda *a, **kw: (record, Plugin()))
    return runtime, approver


@pytest.mark.parametrize(
    "credential,login,use,persistence",
    [
        (*permissions, persistence)
        for permissions in product(("allow", "deny"), ("allow", "ask", "deny"), ("allow", "deny"))
        for persistence in ("persistent", "ephemeral")
    ],
)
def test_three_permissions_and_persistence_are_independent(tmp_path, monkeypatch, credential, login, use, persistence):
    async def run():
        config = configuration(tmp_path, credential, login, use, persistence)
        observed = []
        monkeypatch.setattr(CookieStore, "load", lambda self: pytest.fail("new runtime read legacy shared cookies"))
        runtime, approver = service(config, monkeypatch, observed)
        async with runtime._operations.open("https://a.test/work") as site:
            await site.gateway.auth.ensure_ready(required=False)
            assert await site.context.auth.request_login("test") is (login != "deny")
            await site.context.requests.execute(RequestSpec("https://a.test/work"))
            request = observed[-1]
            assert bool(request.headers.get("cookie")) is (login != "deny" and use == "allow")
            assert bool(request.headers.get("authorization")) is (login != "deny" and use == "allow")
            assert bool(site.context.get_cookies()) is (login != "deny" and use == "allow")
            if use == "deny":
                with pytest.raises(AuthScopeError):
                    await site.context.requests.execute(RequestSpec("https://a.test/work", auth=AuthMode.REQUIRED))
                preview = await site.gateway.preview(RequestSpec("https://a.test/work"))
                assert not preview.cookies
                assert not any(header.name.lower() == "authorization" for header in preview.headers)
        binding = config.binding_for(PLUGIN, "https://a.test")
        store = AuthSessionStore(runtime._operations.credentials)
        session_id = binding.session_id("default", PLUGIN)
        await runtime.close()
        assert bool(list(store.load(session_id))) is (login != "deny" and persistence == "persistent")
        assert approver.await_count == (1 if login == "ask" else 0)

    asyncio.run(run())


@pytest.mark.parametrize("decisions", list(product(("allow", "deny", "ask_yes", "ask_no"), repeat=3)))
@pytest.mark.parametrize("persistence", ["persistent", "ephemeral"])
def test_all_permission_decisions_and_persistence(tmp_path, monkeypatch, decisions, persistence):
    async def run():
        values = tuple(value.split("_")[0] for value in decisions)
        credential, login, use = (value in {"allow", "ask_yes"} for value in decisions)
        approve = AsyncMock(
            side_effect=lambda request: credential if request.permission == "credential_access" else use
        )
        config = configuration(tmp_path, *values, persistence)
        observed = []
        runtime, login_approver = service(
            config,
            monkeypatch,
            observed,
            permission_approver=approve,
            credential_allowed=credential,
        )
        login_approver.return_value = login
        try:
            async with runtime._operations.open("https://a.test/work") as site:
                assert approve.await_count == int(values[2] == "ask")
                await site.gateway.auth.ensure_ready(required=False)
                assert await site.context.auth.request_login("test") is login
                await site.context.requests.execute(RequestSpec("https://a.test/work"))
                assert bool(observed[-1].headers.get("cookie")) is (login and use)
                assert bool(observed[-1].headers.get("authorization")) is (login and use)
                assert bool(site.context.get_cookies()) is (login and use)
                if not use:
                    with pytest.raises(AuthScopeError):
                        await site.context.requests.execute(RequestSpec("https://a.test/work", auth=AuthMode.REQUIRED))
                assert approve.await_count == sum(value == "ask" for value in (values[0], values[2]))
                assert login_approver.await_count == int(values[1] == "ask")
                if values[1] == "ask":
                    assert login_approver.call_args.args[0].provides_credentials is credential
            binding = config.binding_for(PLUGIN, "https://a.test")
            store = AuthSessionStore(runtime._operations.credentials)
            session_id = binding.session_id("default", PLUGIN)
        finally:
            await runtime.close()
        assert bool(list(store.load(session_id))) is (login and persistence == "persistent")

    asyncio.run(run())


def test_persisted_cookies_are_not_reused_by_another_binding(tmp_path, monkeypatch):
    async def run():
        first = configuration(tmp_path, name="first")
        runtime, _ = service(first, monkeypatch, [])
        async with runtime._operations.open("https://a.test/work") as site:
            await site.context.auth.request_login("first")
        await runtime.close()
        second = configuration(tmp_path, login="deny", name="second")
        observed = []
        runtime, _ = service(second, monkeypatch, observed)
        async with runtime._operations.open("https://a.test/work") as site:
            await site.context.requests.execute(RequestSpec("https://a.test/work"))
            assert not site.context.get_cookies()
        assert "cookie" not in observed[-1].headers
        await runtime.close()

    asyncio.run(run())


def test_inspection_does_not_commit_cookies_or_approval(tmp_path, monkeypatch):
    async def run():
        runtime, approver = service(configuration(tmp_path, login="ask"), monkeypatch, [])
        async with runtime._operations.open("https://a.test/work", detached=True) as preview:
            assert await preview.context.auth.request_login("preview")
            assert preview.context.get_cookies()
        async with runtime._operations.open("https://a.test/work") as execution:
            assert not execution.context.get_cookies()
            assert await execution.context.auth.request_login("execute")
        assert approver.await_count == 2
        await runtime.close()

    asyncio.run(run())


def test_new_service_rejects_legacy_request_authentication_fields(tmp_path, monkeypatch):
    from image_downloader import ConfigurationError, InspectRequest

    async def run():
        runtime, _ = service(configuration(tmp_path), monkeypatch, [])
        try:
            with pytest.raises(ConfigurationError, match="apply_runtime_overrides"):
                await runtime.inspect(
                    InspectRequest(url="https://a.test/work", plugin_auth_access_patches={PLUGIN: {"login": "deny"}})
                )
        finally:
            await runtime.close()

    asyncio.run(run())


def test_auth_use_approval_precedes_context_and_preserves_response_cookie_access(tmp_path, monkeypatch):
    async def run():
        approve = AsyncMock(return_value=False)
        runtime, _ = service(configuration(tmp_path, use="ask"), monkeypatch, [], permission_approver=approve)
        contexts = []

        class Plugin:
            def auth_flow(self, context):
                assert approve.await_count == 1
                assert context.get_cookies() == {}
                contexts.append(context)
                return None

        record = runtime.registry.records[PLUGIN]
        runtime.registry.acquire_site.side_effect = lambda *a, **kw: (record, Plugin())
        try:
            async with runtime._operations.open("https://a.test/work") as site:
                response = await site.context.requests.execute(RequestSpec("https://a.test/login", auth=AuthMode.NONE))
                assert response.set_cookies() == {"session": "canary"}
                assert response.set_cookie_headers == ("session=canary; Secure; Path=/",)
                assert response.headers["set-cookie"]
                assert site.context.get_cookies() == {}
            async with runtime._operations.open("https://a.test/work"):
                pass
            assert len(contexts) == 2 and approve.await_count == 1
        finally:
            await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("permission", ["credential_access", "auth_use"])
def test_noninteractive_approval_stops_before_protected_processing(tmp_path, monkeypatch, permission):
    async def run():
        monkeypatch.setattr("sys.stdin.isatty", lambda: False)
        config = configuration(
            tmp_path,
            credential="ask" if permission == "credential_access" else "allow",
            use="ask" if permission == "auth_use" else "allow",
        )
        runtime, _ = service(config, monkeypatch, [])
        monkeypatch.setattr(runtime._operations.credentials, "get_plugin", lambda *a: pytest.fail("secret read"))
        try:
            with pytest.raises(PermissionApprovalRequiredError):
                async with runtime._operations.open("https://a.test/work") as site:
                    assert permission == "credential_access"
                    await site.gateway.auth.ensure_ready(required=False)
        finally:
            await runtime.close()

    asyncio.run(run())


def test_preview_approvals_are_shared_inside_scope_and_separate_from_execution(tmp_path, monkeypatch):
    async def run():
        approve = AsyncMock(return_value=True)
        runtime, login = service(
            configuration(tmp_path, credential="ask", login="ask", use="ask"),
            monkeypatch,
            [],
            permission_approver=approve,
            credential_allowed=True,
        )
        try:
            with runtime._operations.permission_scope():
                for _ in range(2):
                    async with runtime._operations.open("https://a.test/work", detached=True) as site:
                        await site.context.auth.request_login("preview")
            assert approve.await_count == 2 and login.await_count == 1
            async with runtime._operations.open("https://a.test/work") as site:
                assert site.context.get_cookies() == {}
                await site.context.auth.request_login("execution")
            assert approve.await_count == 4 and login.await_count == 2
        finally:
            await runtime.close()

    asyncio.run(run())


def test_all_async_auth_hooks_use_the_same_secret_approval(tmp_path, monkeypatch):
    from image_downloader import AuthStatus, AuthVerification

    async def run():
        approve = AsyncMock(return_value=True)
        runtime, _ = service(
            configuration(tmp_path, credential="ask"),
            monkeypatch,
            [],
            permission_approver=approve,
        )
        hooks = []

        class Flow(BaseAuthFlow):
            def secret(self, context, hook):
                assert approve.await_count == 1
                assert context.credentials.get("token") == "secret-canary"
                hooks.append(hook)

            async def initialize(self, context):
                self.secret(context, "initialize")
                return AuthLease()

            async def login(self, context):
                self.secret(context, "login")
                return AuthLease()

            async def refresh(self, context):
                self.secret(context, "refresh")
                return AuthLease()

            async def verify(self, context):
                self.secret(context, "verify")
                return AuthVerification(AuthStatus.VALID)

        class Plugin:
            def auth_flow(self, context):
                return Flow()

        record = runtime.registry.records[PLUGIN]
        runtime.registry.acquire_site.side_effect = lambda *a, **kw: (record, Plugin())
        try:
            async with runtime._operations.open("https://a.test/work") as site:
                await site.gateway.auth.ensure_ready(check=True)
                await site.context.auth.request_login("explicit")
                site.gateway.auth._dirty = True
                await site.gateway.auth.ensure_ready()
                assert hooks == ["initialize", "verify", "login", "refresh"]
                assert approve.await_count == 1
        finally:
            await runtime.close()

    asyncio.run(run())
