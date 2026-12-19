from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from support.vault import MemoryKeys

import image_downloader.application.composer as composer_module
from image_downloader.config import AppConfig, resolve_paths
from image_downloader.configuration.runtime_loading import load_runtime_configuration
from image_downloader.credentials.keyring import MasterKeyStore
from image_downloader.credentials.vault import CredentialVault
from image_downloader.exceptions import ConfigurationError
from image_downloader.runtime import DownloadService, RuntimeComposer, _RuntimeDependencies
from image_downloader.storage.auth_sessions import AuthSessionStore


def _composer(tmp_path: Path) -> RuntimeComposer:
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
    return RuntimeComposer(config, config_root=tmp_path.resolve(), plugin_root=plugin_root)


def _dependencies() -> _RuntimeDependencies:
    return _RuntimeDependencies(
        outputs=MagicMock(),
        logs=MagicMock(),
        state=MagicMock(),
        events=MagicMock(),
        logger=MagicMock(),
        notifications=MagicMock(),
        cookie_store=MagicMock(),
        credentials=MagicMock(),
        cookie_baseline={},
        gateway=MagicMock(),
        image_processor=MagicMock(),
        transform_executor=MagicMock(close=AsyncMock()),
        output_locks=MagicMock(),
    )


def test_download_service_uses_injected_dependencies_without_constructing_defaults(
    tmp_path: Path,
    monkeypatch,
) -> None:
    composer = _composer(tmp_path)
    registry = composer.compose_registry()
    dependencies = _dependencies()

    def unexpected_construction(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("DownloadService must not construct infrastructure")

    for name in (
        "FileSystem",
        "UpdateState",
        "EventBus",
        "DownloadLogger",
        "NotificationService",
        "CookieStore",
        "RequestGateway",
        "ImageProcessor",
    ):
        monkeypatch.setattr(composer_module, name, unexpected_construction)

    service = DownloadService(composer.config, registry, dependencies)

    assert service.outputs is dependencies.outputs
    assert service.logs is dependencies.logs
    assert service.state is dependencies.state
    assert service.events is dependencies.events
    assert service.logger is dependencies.logger
    assert service.notifications is dependencies.notifications
    assert service.cookie_store is dependencies.cookie_store
    assert service.gateway is dependencies.gateway
    assert service.image_processor is dependencies.image_processor
    assert service.output_locks is dependencies.output_locks


@pytest.mark.parametrize("mismatch", ["configuration", "sessions", "profile", "root", "credentials"])
def test_download_service_rejects_incomplete_or_mismatched_auth_dependencies(tmp_path, mismatch):
    composer = _composer(tmp_path)
    config = composer.config
    runtime = replace(load_runtime_configuration(None, source="defaults"), config=config)
    credentials = CredentialVault.from_config(config).profile("default")
    sessions = AuthSessionStore(credentials)
    if mismatch == "configuration":
        runtime = None
    elif mismatch == "sessions":
        sessions = None
    elif mismatch == "profile":
        sessions = AuthSessionStore(credentials.vault.profile("other"))
    elif mismatch == "root":
        sessions = AuthSessionStore(CredentialVault(tmp_path / "other").profile("default"))
    else:
        credentials = credentials.vault.profile("other")
    dependencies = replace(
        _dependencies(), credentials=credentials, runtime_configuration=runtime, auth_sessions=sessions
    )
    with pytest.raises(ConfigurationError, match="authentication"):
        DownloadService(config, MagicMock(), dependencies)


def test_runtime_composer_builds_all_default_dependencies(tmp_path: Path) -> None:
    async def scenario() -> None:
        composer = _composer(tmp_path)
        service = composer.compose()
        paths = resolve_paths(composer.config)
        try:
            assert service.outputs.root == paths["downloads"]
            assert service.logs.root == paths["logs"]
            assert service.state.filesystem.root == paths["state"]
            assert service.events is service.notifications.events
            assert service.logger is service.notifications.logger
            assert service.logger is service.gateway._logger
            assert service.cookie_store.filesystem.root == paths["cookie"]
            assert service.output_locks.state.root == paths["state"]
        finally:
            await service.close()

    asyncio.run(scenario())


def test_runtime_composer_uses_an_output_root_without_moving_profile_resources(tmp_path: Path) -> None:
    async def scenario() -> None:
        default_composer = _composer(tmp_path)
        output_root = (tmp_path / "custom-output").resolve()
        composer = RuntimeComposer(
            default_composer.config,
            config_root=default_composer.config_root,
            plugin_root=default_composer.plugin_root,
            output_root=output_root,
        )
        service = composer.compose()
        paths = resolve_paths(composer.config)
        try:
            assert service.outputs.root == output_root
            assert service.logs.root == paths["logs"]
            assert service.state.filesystem.root == paths["state"]
            assert service.cookie_store.filesystem.root == paths["cookie"]
        finally:
            await service.close()

    asyncio.run(scenario())


def test_runtime_composer_rejects_a_relative_output_root(tmp_path: Path) -> None:
    composer = _composer(tmp_path)

    with pytest.raises(ConfigurationError, match="output_root must be an absolute path"):
        RuntimeComposer(
            composer.config,
            config_root=composer.config_root,
            plugin_root=composer.plugin_root,
            output_root=Path("relative-output"),
        )


def test_two_services_preserve_each_others_cookie_changes(tmp_path: Path, monkeypatch) -> None:
    keys = MemoryKeys()
    monkeypatch.setattr(MasterKeyStore, "get", lambda self, v, k: keys.get(v, k))
    monkeypatch.setattr(MasterKeyStore, "create", lambda self, v, k, value: keys.create(v, k, value))

    async def scenario() -> None:
        composer = _composer(tmp_path)
        first = composer.compose()
        second = composer.compose()
        # Select both persistent sessions before directly modifying their jars.
        first.gateway._ensure_cookies()
        second.gateway._ensure_cookies()
        first.gateway.client.cookies.set("first", "one", domain="example.test")
        second.gateway.client.cookies.set("second", "two", domain="example.test")
        await first.close()
        await second.close()
        assert {cookie.name: cookie.value for cookie in first.cookie_store.load()} == {"first": "one", "second": "two"}

    asyncio.run(scenario())


def test_compose_keeps_the_public_call_and_injects_factory_result(
    tmp_path: Path,
    monkeypatch,
) -> None:
    composer = _composer(tmp_path)
    dependencies = _dependencies()
    monkeypatch.setattr(composer, "_build_dependencies", lambda: dependencies)

    service = composer.compose()

    assert service.outputs is dependencies.outputs
    assert service.gateway is dependencies.gateway
    assert service.image_processor is dependencies.image_processor
    assert service.output_locks is dependencies.output_locks
