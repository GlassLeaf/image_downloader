"""Development infrastructure around the ordinary CLI's composition boundaries."""

from __future__ import annotations

import inspect
import logging
from collections.abc import Iterable
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import Any, cast

import httpx

from ..application.infrastructure import RuntimeInfrastructure
from ..commands.context import CommandExecutionContext
from ..configuration.layers import ResolvedApplicationConfig
from ..configuration.models import AppConfig
from ..configuration.paths import resolve_paths
from ..credentials.vault import CredentialVault
from ..observability.log_sinks import LogSink
from ..observability.logging import DownloadLogger
from ..plugins.lifecycle import PluginRegistry
from ..plugins.plugin_manifest import PluginVerificationMode
from ..plugins.runtime import PluginRuntime
from ..transport.gateway import RequestGateway
from .loading import DevelopmentLoader, resolve_target
from .output import RawOutput, read_document
from .runtime import DevelopmentKeys
from .transport import FixtureTransport, TraceTransport


def _logger_method(name: str, original: Any, output: RawOutput) -> Any:
    def record(args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        if name == "core":
            output.event("runtime_" + str(args[0]), **kwargs)
        else:
            output.event("runtime_" + name, args=args, kwargs=kwargs)

    if inspect.iscoroutinefunction(original):

        @wraps(original)
        async def asynchronous(self: Any, *args: Any, **kwargs: Any) -> Any:
            record(args, kwargs)
            return await original(self, *args, **kwargs)

        return asynchronous

    @wraps(original)
    def synchronous(self: Any, *args: Any, **kwargs: Any) -> Any:
        record(args, kwargs)
        return original(self, *args, **kwargs)

    return synchronous


class RunInfrastructure(RuntimeInfrastructure):
    def __init__(
        self,
        project: Path,
        options: dict[str, Any],
        output: RawOutput,
        *,
        raw_log_handler: logging.Handler | None = None,
        normal_root_level: int = logging.WARNING,
    ) -> None:
        self.project, self.options, self.output = project, options, output
        self.environment = project / ".plugin-dev/env"
        settings_path = project / "plugin-dev.yaml"
        self.settings = read_document(settings_path) if settings_path.is_file() else {}
        if not isinstance(self.settings, dict):
            raise ValueError("plugin-dev.yaml must be a mapping")
        self.fixture = FixtureTransport(Path(options["fixture"])) if options.get("fixture") else None
        self.effective: dict[str, Any] = {}
        self.raw_log_handler, self.normal_root_level = raw_log_handler, normal_root_level
        self._missing_sources_reported = False

    def context(self, execution_scope: Any, outcome: Any, error: Any) -> CommandExecutionContext:
        app_config = self.settings.get("app_config", "conf/app.yaml")
        if not isinstance(app_config, str) or not app_config.strip():
            raise ValueError("app_config must be a nonempty path string")
        self.effective.update(
            default_config=str((self.project / app_config).absolute()),
            default_data_root=str(self.environment / "data"),
            default_plugin_root=str(self.environment / "plugins"),
        )
        return CommandExecutionContext(
            user_config=(self.project / app_config).absolute(),
            data_root=self.environment / "data",
            plugin_root=self.environment / "plugins",
            infrastructure=self,
            configure=self.configure,
            execution_scope=execution_scope,
            outcome=outcome,
            error=error,
        )

    def configure(self, resolved: ResolvedApplicationConfig) -> ResolvedApplicationConfig:
        payload = resolved.config.model_dump(by_alias=True, warnings=False)
        origins = dict(resolved.origins)
        for section, key, path in (
            ("storage", "data_root", self.environment / "data"),
            ("plugins", "root", self.environment / "plugins"),
        ):
            origin = origins.get(section + "." + key, "")
            if payload[section][key] is None or origin.startswith("platform default (automatic "):
                payload[section][key] = str(path)
                origins[section + "." + key] = "development default"
        if not self.options.get("enable_notifications"):
            payload["notification"]["enabled"] = False
            origins["notification.enabled"] = "development override"
        config = AppConfig.model_validate(payload)
        self.effective.update(
            {
                "main_config": str(resolved.main_config_path) if resolved.main_config_path else None,
                "config_root": str(resolved.config_root),
                "profile": config.profile.default,
                "paths": {key: str(value) for key, value in resolve_paths(config).items()},
                "plugin_root": config.plugins.root,
                "notifications_enabled": config.notification.enabled,
            }
        )
        self.output.event("configuration_resolved", **self.effective)
        return replace(resolved, config=config, origins=origins)

    def vault(self, config: AppConfig) -> CredentialVault:
        root = resolve_paths(config)["profile"].parent.parent
        local = root == (self.environment / "data").resolve()
        self.effective["key_store"] = "development files" if local else "OS"
        if local:
            return CredentialVault(root, keys=DevelopmentKeys(self.environment / "keys"))
        return super().vault(config)

    def logger(self, sinks: list[LogSink]) -> DownloadLogger:
        names = (
            "core",
            "log",
            "error_detail",
            "debug",
            "register_chapter",
            "chapter_header",
            "chapter_download",
            "chapter_save",
            "chapter_error_group",
            "chapter_done",
        )
        methods = {name: _logger_method(name, getattr(DownloadLogger, name), self.output) for name in names}
        infrastructure = self

        def normal_level(record: logging.LogRecord) -> bool:
            current = logging.getLogger(record.name)
            while current is not logging.getLogger():
                if current.level:
                    return record.levelno >= current.level
                if current.parent is None:
                    break
                current = current.parent
            return record.levelno >= infrastructure.normal_root_level

        def begin(self: Any, namespaces: Iterable[str]) -> None:
            DownloadLogger.begin_python_log_capture(self, namespaces)
            if self._python_log_handler is not None:
                self._python_log_handler.addFilter(normal_level)
            if infrastructure.raw_log_handler is not None:
                for logger in self._python_loggers:
                    logger.addHandler(infrastructure.raw_log_handler)

        def end(self: Any) -> None:
            if infrastructure.raw_log_handler is not None:
                for logger in self._python_loggers:
                    logger.removeHandler(infrastructure.raw_log_handler)
            DownloadLogger.end_python_log_capture(self)

        methods.update(begin_python_log_capture=begin, end_python_log_capture=end)
        logger_type = type("RecordedDownloadLogger", (DownloadLogger,), methods)
        return cast(DownloadLogger, logger_type(sinks))

    def gateway(self, config: AppConfig, **kwargs: Any) -> RequestGateway:
        def traced(inner: httpx.AsyncBaseTransport) -> TraceTransport:
            return TraceTransport(inner, self.output, record=self.options.get("record", False))

        if self.fixture is not None:
            fixture = self.fixture
            return RequestGateway(config, transport_factory=lambda: traced(fixture), **kwargs)
        gateway = super().gateway(config, **kwargs)
        try:
            gateway._wrap_transports(traced)
        except BaseException:
            # Construction has not made requests. Release every configured pool.
            from ..application.construction import _ConstructionGuard

            with _ConstructionGuard() as guard:
                guard.async_callback("http", gateway.close)
                raise
        return gateway

    def registry(self, config: AppConfig, root: Path, *, mode: PluginVerificationMode) -> PluginRuntime:
        registry = PluginRuntime(config, root, mode=mode, loader=DevelopmentLoader(self.output))
        if self.options.get("installed_only"):
            return registry
        try:
            target = self.project / self.settings.get("target", "plugin")
            sources = ([target] if target.exists() else []) + [Path(path) for path in self.options.get("sources", [])]
            records = [resolve_target(path) for path in sources]
            if len({record.id for record in records}) != len(records):
                raise ValueError("development sources have duplicate plugin IDs")
            merged = dict(registry.records)
            for record in records:
                merged[record.id] = record
            registry.registry = PluginRegistry(merged, catalog=registry.catalog)
            # A selected source replaces the unavailable installed version as well.
            ids = {record.id for record in records}
            registry.diagnostics = [item for item in registry.diagnostics if item.name not in ids]
            self.output.event("development_sources", sources=[str(path) for path in sources], ids=sorted(ids))
            self.effective["sources"] = [str(path) for path in sources]
            if not records and not self._missing_sources_reported:
                self._missing_sources_reported = True
                self.output.event(
                    "development_sources_missing",
                    path=str(target.absolute()),
                    message=(
                        "No development source was found; continuing with normal plugin selection. "
                        "Set target in plugin-dev.yaml or pass --source PATH. "
                        "Use --installed-only to run with installed plugins only."
                    ),
                )
            return registry
        except BaseException:
            registry.close()
            raise
