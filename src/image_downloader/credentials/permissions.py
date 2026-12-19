"""Independent command-owned consent for user-file authentication permissions."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from .._diagnostic import classified
from .._termination import confirmation_input
from ..exceptions import PermissionApprovalRequiredError
from ..observability.diagnostic_safety import best_effort_diagnostic
from .access import CommandAuthAccess, LoginApprovalRequest, LoginApprover, ResolvedAuthAccess, console_login_approver

if TYPE_CHECKING:
    from ..configuration.runtime_configuration import RuntimeBinding
    from ..observability.logging import DownloadLogger

Permission = Literal["credential_access", "login", "auth_use"]


@dataclass(frozen=True, slots=True)
class PermissionApprovalRequest:
    """Safe identifiers only; never contains secret values or vault references."""

    permission: Literal["credential_access", "auth_use"]
    profile: str
    plugin_id: str
    binding: str
    origins: tuple[str, ...]
    credential_names: tuple[str, ...]


PermissionApprover = Callable[[PermissionApprovalRequest], Awaitable[bool]]


def approval_required(permission: Permission, plugin_id: str) -> PermissionApprovalRequiredError:
    return classified(
        PermissionApprovalRequiredError(PermissionApprovalRequiredError.reason),
        "permission_approval_required",
        {},
        plugin_id=plugin_id,
        field=permission,
        phase="authentication",
    )


async def console_permission_approver(request: PermissionApprovalRequest) -> bool:
    if not sys.stdin.isatty():
        raise approval_required(request.permission, request.plugin_id)

    def safe(value: str) -> str:
        return "".join(c for c in value if c.isprintable())[:300]

    action = (
        "retrieve configured secrets"
        if request.permission == "credential_access"
        else "use core-managed cookies/tokens"
    )
    print(
        f"Allow {action} for {safe(request.plugin_id)} / {safe(request.binding)}?\n"
        f"Profile: {safe(request.profile)}\n"
        f"Allowed origin patterns: {', '.join(safe(v) for v in request.origins)}\n"
        f"Credential names: {', '.join(safe(v) for v in request.credential_names)}\n"
        "Allow for this command? [y/N] ",
        end="",
        file=sys.stderr,
        flush=True,
    )
    try:
        return confirmation_input().strip().lower() in {"y", "yes"}
    except EOFError as error:
        raise approval_required(request.permission, request.plugin_id) from error


class CommandPermissions:
    """Serialize all permission prompts; cache only completed boolean decisions."""

    def __init__(
        self,
        profile: str,
        login_approver: LoginApprover | None = None,
        permission_approver: PermissionApprover | None = None,
        *,
        logger: DownloadLogger | None = None,
    ) -> None:
        self.profile = profile
        self.login_approver = login_approver if login_approver is not None else console_login_approver
        self.permission_approver = (
            permission_approver if permission_approver is not None else console_permission_approver
        )
        self._logger = logger
        self._decisions: dict[tuple[object, ...], bool] = {}
        self._lock = asyncio.Lock()
        self._decision_observer: Callable[[tuple[object, ...], bool], None] | None = None

    def fork(self) -> CommandPermissions:
        return CommandPermissions(self.profile, self.login_approver, self.permission_approver)

    def clear(self) -> None:
        self._decisions.clear()

    def _key(self, binding: RuntimeBinding, plugin_id: str, permission: Permission) -> tuple[object, ...]:
        policy = binding.permissions
        return (
            self.profile,
            plugin_id,
            binding.name,
            tuple(sorted(binding.site.origins)),
            tuple(sorted(binding.site.secrets.items())),
            binding.site.mode,
            policy.credential_access,
            policy.login,
            policy.auth_use,
            permission,
        )

    def resolved(self, binding: RuntimeBinding, plugin_id: str, permission: Permission) -> bool:
        policy = getattr(binding.permissions, permission)
        if permission == "credential_access" and not binding.site.secrets:
            return False
        if policy != "ask":
            return bool(policy == "allow")
        key = self._key(binding, plugin_id, permission)
        if key not in self._decisions:
            raise approval_required(permission, plugin_id)
        return self._decisions[key]

    async def approve(
        self,
        binding: RuntimeBinding,
        plugin_id: str,
        permission: Permission,
        *,
        access: ResolvedAuthAccess | None = None,
        reason: str = "",
    ) -> bool:
        if getattr(binding.permissions, permission) != "ask" or (
            permission == "credential_access" and not binding.site.secrets
        ):
            return self.resolved(binding, plugin_id, permission)
        key = self._key(binding, plugin_id, permission)
        async with self._lock:
            if key not in self._decisions:
                if permission == "login":
                    assert access is not None
                    decision = await self.login_approver(
                        LoginApprovalRequest(
                            plugin_id,
                            binding.name,
                            binding.site.origins,
                            access.site.provides_credentials,
                            reason,
                        )
                    )
                else:
                    decision = await self.permission_approver(
                        PermissionApprovalRequest(
                            permission,
                            self.profile,
                            plugin_id,
                            binding.name,
                            binding.site.origins,
                            tuple(sorted(binding.site.secrets)),
                        )
                    )
                if type(decision) is not bool:
                    raise classified(
                        TypeError("permission approver must return bool"),
                        "permission_approver_contract",
                        {},
                        plugin_id=plugin_id,
                        field=permission,
                        phase="authentication",
                    )
                if self._logger is not None:
                    await best_effort_diagnostic(
                        self._logger.core,
                        "auth_permission_decided",
                        module="auth",
                        plugin_id=plugin_id,
                        action=f"{permission}_{'approved' if decision else 'denied'}",
                        debug=True,
                    )
                self._decisions[key] = decision
                if self._decision_observer is not None:
                    self._decision_observer(key, decision)
        return self._decisions[key]

    def restore_decisions(self, decisions: dict[tuple[object, ...], bool]) -> None:
        self._decisions.update(decisions)


class BindingConsent(CommandAuthAccess):
    """Adapt the existing login port without extending its public contract."""

    def __init__(self, owner: CommandPermissions, binding: RuntimeBinding, plugin_id: str) -> None:
        super().__init__(owner.login_approver)
        self.owner, self.binding, self.plugin_id = owner, binding, plugin_id

    async def approve(self, access: ResolvedAuthAccess, reason: str) -> bool:
        return await self.owner.approve(self.binding, self.plugin_id, "login", access=access, reason=reason)

    async def credential_access(self) -> bool:
        return await self.owner.approve(self.binding, self.plugin_id, "credential_access")

    @property
    def auth_use(self) -> bool:
        return self.owner.resolved(self.binding, self.plugin_id, "auth_use")
