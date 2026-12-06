"""Replaceable construction boundaries; operation behavior stays in the service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..configuration.models import AppConfig
from ..credentials.permissions import PermissionApprover, console_permission_approver
from ..credentials.vault import CredentialVault
from ..observability.log_sinks import LogSink
from ..observability.logging import DownloadLogger
from ..plugins.plugin_manifest import PluginVerificationMode
from ..plugins.runtime import PluginRuntime
from ..transport.gateway import RequestGateway


class RuntimeInfrastructure:
    def permission_approver(self) -> PermissionApprover:
        return console_permission_approver

    def vault(self, config: AppConfig) -> CredentialVault:
        return CredentialVault.from_config(config)

    def logger(self, sinks: list[LogSink]) -> DownloadLogger:
        return DownloadLogger(sinks)

    def gateway(self, config: AppConfig, **kwargs: Any) -> RequestGateway:
        return RequestGateway(config, **kwargs)

    def registry(self, config: AppConfig, root: Path, *, mode: PluginVerificationMode) -> PluginRuntime:
        return self.catalog_registry(config, root, mode=mode)

    def catalog_registry(self, config: AppConfig, root: Path, *, mode: PluginVerificationMode) -> PluginRuntime:
        """Inspect installed state independently of any execution-time overlays."""
        return PluginRuntime(config, root, mode=mode)
