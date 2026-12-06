"""Composition entry point which never drops user-file authentication policy."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from ..configuration.runtime_configuration import RuntimeConfiguration
from ..credentials.access import LoginApprover
from ..credentials.permissions import CommandPermissions
from ..plugins.plugin_manifest import PluginVerificationOverride
from ..storage.auth_sessions import AuthSessionStore
from .composer import RuntimeComposer
from .construction import _ConstructionGuard
from .dependencies import _RuntimeDependencies
from .infrastructure import RuntimeInfrastructure
from .service import DownloadService


class ConfiguredRuntimeComposer(RuntimeComposer):
    def _configure_service(self, service: DownloadService) -> None:
        approver = self.infrastructure.permission_approver() if self.infrastructure is not None else None
        service._operations.permissions = CommandPermissions(
            self.configuration.selected_profile, self.login_approver, approver, logger=service.logger
        )

    def __init__(self, configuration: RuntimeConfiguration, **kwargs: Any) -> None:
        self.configuration = configuration
        config_root = kwargs.pop("config_root", configuration.config_root)
        from ..configuration.paths import plugin_root

        root = kwargs.pop("plugin_root", plugin_root(configuration.config))
        super().__init__(
            configuration.config,
            config_root=config_root,
            plugin_root=root,
            **kwargs,
        )

    def _assemble_dependencies(
        self, guard: _ConstructionGuard, *, inspection: bool, planning: bool
    ) -> _RuntimeDependencies:
        dependencies = super()._assemble_dependencies(guard, inspection=inspection, planning=planning)
        # The parent loader is lazy: replace it before any operation can read the
        # legacy profile jar. Binding sessions fork this empty transport owner.
        dependencies.gateway._cookie_loader = None
        dependencies.gateway.cookies_loaded = True
        return replace(
            dependencies,
            runtime_configuration=self.configuration,
            auth_sessions=AuthSessionStore(dependencies.credentials),
        )


def compose_runtime(
    configuration: RuntimeConfiguration,
    *,
    output_root: Path | None = None,
    plugin_verification_override: PluginVerificationOverride | None = None,
    login_approver: LoginApprover | None = None,
    infrastructure: RuntimeInfrastructure | None = None,
) -> DownloadService:
    return ConfiguredRuntimeComposer(
        configuration,
        output_root=output_root,
        plugin_verification_override=plugin_verification_override,
        login_approver=login_approver,
        infrastructure=infrastructure,
    ).compose()
