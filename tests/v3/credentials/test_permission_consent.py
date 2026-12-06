from __future__ import annotations

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from image_downloader import PermissionApprovalRequest, PermissionApprovalRequiredError
from image_downloader.configuration.models import SiteAuthAccess
from image_downloader.configuration.runtime_configuration import RuntimeBinding
from image_downloader.configuration.runtime_documents import AuthPermissions
from image_downloader.credentials.permissions import CommandPermissions, console_permission_approver
from image_downloader.exceptions import error_info_for


def binding(**policy):
    return RuntimeBinding(
        "main",
        SiteAuthAccess(origins=("https://a.test",), secrets={"token": "PRIVATE_REFERENCE"}),
        "deny",
        configured_permissions=AuthPermissions(
            **{
                "credential_access": "ask",
                "login": "ask",
                "auth_use": "ask",
                **policy,
            }
        ),
    )


def test_purposes_cache_and_parallel_prompts_are_independent():
    async def run():
        approvals = AsyncMock(side_effect=lambda request: request.permission == "credential_access")
        logins = AsyncMock(return_value=True)
        owner = CommandPermissions("default", logins, approvals)
        item = binding()
        assert all(
            await asyncio.gather(*(owner.approve(item, "example.plugin", "credential_access") for _ in range(12)))
        )
        assert not any(await asyncio.gather(*(owner.approve(item, "example.plugin", "auth_use") for _ in range(12))))
        assert await owner.approve(item, "example.plugin", "login", access=item.access("example.plugin"))
        assert approvals.await_count == 2
        assert logins.await_count == 1
        assert "PRIVATE_REFERENCE" not in repr(approvals.call_args_list)
        assert not owner.resolved(item, "example.plugin", "auth_use")
        owner.clear()
        with pytest.raises(PermissionApprovalRequiredError):
            owner.resolved(item, "example.plugin", "credential_access")

    asyncio.run(run())


def test_changed_targets_or_policy_do_not_reuse_approval():
    async def run():
        approve = AsyncMock(return_value=True)
        owner = CommandPermissions("first", permission_approver=approve)
        item = binding()
        await owner.approve(item, "example.plugin", "auth_use")
        variants = [
            replace(item, name="another"),
            replace(item, site=item.site.model_copy(update={"origins": ("https://b.test",)})),
            replace(item, site=item.site.model_copy(update={"secrets": {"token": "OTHER_REFERENCE"}})),
            replace(item, configured_permissions=item.permissions.model_copy(update={"login": "deny"})),
        ]
        for changed in variants:
            with pytest.raises(PermissionApprovalRequiredError):
                owner.resolved(changed, "example.plugin", "auth_use")
        with pytest.raises(PermissionApprovalRequiredError):
            owner.resolved(item, "other.plugin", "auth_use")
        with pytest.raises(PermissionApprovalRequiredError):
            owner.fork().resolved(item, "example.plugin", "auth_use")
        with pytest.raises(PermissionApprovalRequiredError):
            CommandPermissions("second").resolved(item, "example.plugin", "auth_use")
        assert approve.await_count == 1

    asyncio.run(run())


@pytest.mark.parametrize("result", [None, "yes", 1])
def test_invalid_callback_result_is_not_cached(result):
    async def run():
        approve = AsyncMock(side_effect=[result, True])
        owner = CommandPermissions("default", permission_approver=approve)
        with pytest.raises(TypeError, match="permission approver must return bool"):
            await owner.approve(binding(), "example.plugin", "auth_use")
        assert await owner.approve(binding(), "example.plugin", "auth_use")
        assert approve.await_count == 2

    asyncio.run(run())


def test_cancellation_and_callback_errors_never_grant_or_cache():
    async def run():
        started = asyncio.Event()

        async def pending(request):
            started.set()
            await asyncio.Event().wait()

        owner = CommandPermissions("default", permission_approver=pending)
        task = asyncio.create_task(owner.approve(binding(), "example.plugin", "auth_use"))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        with pytest.raises(PermissionApprovalRequiredError):
            owner.resolved(binding(), "example.plugin", "auth_use")
        owner.permission_approver = AsyncMock(side_effect=[RuntimeError("failure"), False])
        with pytest.raises(RuntimeError):
            await owner.approve(binding(), "example.plugin", "auth_use")
        assert not await owner.approve(binding(), "example.plugin", "auth_use")

    asyncio.run(run())


def test_empty_references_do_not_require_secret_approval():
    async def run():
        approve = AsyncMock(side_effect=AssertionError("unexpected prompt"))
        owner = CommandPermissions("default", permission_approver=approve)
        item = replace(binding(), site=SiteAuthAccess(origins=("https://a.test",)))
        assert not await owner.approve(item, "example.plugin", "credential_access")
        approve.assert_not_called()

    asyncio.run(run())


def test_cancelled_diagnostic_does_not_leave_a_cached_grant():
    async def run():
        from types import SimpleNamespace

        async def cancelled(*args, **kwargs):
            raise asyncio.CancelledError

        approve = AsyncMock(return_value=True)
        owner = CommandPermissions("default", permission_approver=approve, logger=SimpleNamespace(core=cancelled))
        with pytest.raises(asyncio.CancelledError):
            await owner.approve(binding(), "example.plugin", "auth_use")
        with pytest.raises(PermissionApprovalRequiredError):
            owner.resolved(binding(), "example.plugin", "auth_use")

    asyncio.run(run())


@pytest.mark.parametrize("permission", ["auth_use", "credential_access"])
def test_console_noninteractive_and_eof_are_approval_errors(monkeypatch, permission):
    request = PermissionApprovalRequest(
        permission, "default", "example.plugin", "main", ("https://a.test",), ("token",)
    )
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(PermissionApprovalRequiredError) as failed:
        asyncio.run(console_permission_approver(request))
    info = error_info_for(failed.value)
    assert info.code == "permission_approval_required"
    assert info.diagnostic.details["field"] == permission
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: (_ for _ in ()).throw(EOFError()))
    with pytest.raises(PermissionApprovalRequiredError):
        asyncio.run(console_permission_approver(request))


def test_console_sanitizes_identifiers_and_accepts_explicit_choices(monkeypatch, capsys):
    request = PermissionApprovalRequest(
        "credential_access",
        "profile\x1b",
        "example.plugin",
        "main\n",
        ("https://a.test",),
        ("token\x1b",),
    )
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert asyncio.run(console_permission_approver(request))
    text = capsys.readouterr().err
    assert "\x1b" not in text
    assert "main\n" not in text
    monkeypatch.setattr("builtins.input", lambda: "")
    assert not asyncio.run(console_permission_approver(request))
