from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest
from support.plugins import make_plugin, resolve_fixture, routed_config

import image_downloader
from image_downloader.config import AppConfig
from image_downloader.exceptions import PluginError
from image_downloader.plugins.builtin import GenericHtmlPlugin
from image_downloader.plugins.plugin_invoker import PluginInvoker
from image_downloader.ports import SitePlugin
from image_downloader.security import PluginRuntime

PLUGIN_ID = "com.example.matching"


def _runtime(tmp_path: Path, plugin: type, config: AppConfig | None = None) -> PluginRuntime:
    root = tmp_path / "plugins"
    make_plugin(root, plugin_id=PLUGIN_ID)
    runtime = PluginRuntime(config or routed_config(ids=(PLUGIN_ID,)), root, mode="bypass-all")
    runtime.register_builtin(GenericHtmlPlugin)
    runtime.loader.register_class(runtime.records[PLUGIN_ID], plugin)
    return runtime


def test_matching_receives_merged_immutable_settings_and_can_use_app_settings(tmp_path: Path) -> None:
    received = []

    class Plugin(GenericHtmlPlugin):
        def matches(self, url, config, app_settings):
            received.append((config, app_settings))
            assert config["author"] is True
            assert config["nested"] == {"one": 1, "two": 2}
            assert "headers" not in app_settings["network"]
            assert "proxy" not in app_settings["network"]
            assert "credentials" not in app_settings
            with pytest.raises(TypeError):
                config["marker"] = "changed"
            with pytest.raises(TypeError):
                config["nested"]["one"] = 9
            with pytest.raises(TypeError):
                app_settings["download"]["image_concurrency_per_chapter"] = 1
            return config["marker"] == "override" and app_settings["download"]["image_concurrency_per_chapter"] == 3

    config = routed_config(
        {
            "plugin_settings": {PLUGIN_ID: {"config": {"marker": "user", "nested": {"two": 2}}}},
            "network": {"headers": {"Authorization": "private"}, "proxy": "http://proxy.test"},
            "download": {"image_concurrency_per_chapter": 3},
        },
        ids=(PLUGIN_ID,),
    )
    runtime = _runtime(tmp_path, Plugin, config)
    try:
        selected, _ = resolve_fixture(
            runtime,
            "https://example.test/",
            fallback_enabled=False,
            overrides={PLUGIN_ID: {"marker": "override"}},
        )
        assert selected.id == PLUGIN_ID
        assert len(received) == 1
        assert runtime.selection_diagnostics[-1]["matched"] is True
    finally:
        runtime.close()


def _legacy(self, url):
    raise AssertionError("legacy callback must not execute")


async def _async_matches(self, url, config, app_settings):
    raise AssertionError("async callback must not execute")


def _keyword_only(self, url, *, config, app_settings):
    raise AssertionError("keyword-only callback must not execute")


class _ConfiguredOnly:
    def matches_with_config(self, url, config, app_settings):
        raise AssertionError("removed hook must not execute")


@pytest.mark.parametrize(
    "plugin",
    [
        type("Legacy", (GenericHtmlPlugin,), {"matches": _legacy}),
        type("Async", (GenericHtmlPlugin,), {"matches": _async_matches}),
        type("KeywordOnly", (GenericHtmlPlugin,), {"matches": _keyword_only}),
        _ConfiguredOnly,
    ],
)
def test_loader_rejects_old_or_async_matching_before_execution(tmp_path: Path, plugin: type) -> None:
    runtime = _runtime(tmp_path, plugin)
    try:
        with pytest.raises(PluginError, match=r"matches.*\(url, config, app_settings\)"):
            resolve_fixture(runtime, "https://example.test/", fallback_enabled=True)
    finally:
        runtime.close()


def test_internal_type_error_is_not_retried() -> None:
    calls = []

    class Broken(GenericHtmlPlugin):
        def matches(self, url, config, app_settings):
            calls.append(url)
            raise TypeError("implementation bug")

    with pytest.raises(PluginError, match="hook=matches") as failure:
        PluginInvoker(PLUGIN_ID).matches(Broken(), "https://example.test/", config={}, app_settings={})
    assert isinstance(failure.value.__cause__, TypeError)
    assert calls == ["https://example.test/"]


@pytest.mark.parametrize("result", [None, 0, 1, "true", [], object()])
def test_matching_requires_a_bool_result(result: object) -> None:
    class Broken:
        def matches(self, url, config, app_settings):
            return result

    with pytest.raises(PluginError, match="must return bool"):
        PluginInvoker(PLUGIN_ID).matches(
            cast(SitePlugin, Broken()),
            "https://example.test/",
            config={},
            app_settings={},
        )


def test_matching_closes_an_accidentally_returned_coroutine() -> None:
    async def result():
        return True

    value = result()

    class Broken:
        def matches(self, url, config, app_settings):
            return value

    with pytest.raises(PluginError, match="must return bool"):
        PluginInvoker(PLUGIN_ID).matches(
            cast(SitePlugin, Broken()),
            "https://example.test/",
            config={},
            app_settings={},
        )
    assert value.cr_frame is None


def test_selection_only_validates_the_winner_and_preserves_false_fallback(tmp_path: Path) -> None:
    calls = []

    class Plugin(GenericHtmlPlugin):
        def matches(self, url, config, app_settings):
            calls.append("matches")
            hosts = config.get("hosts")
            return isinstance(hosts, tuple) and "example.test" in hosts

        def validate_config(self, config, app_settings):
            calls.append("validate")
            if "required" not in config:
                raise ValueError("missing required setting")

    runtime = _runtime(tmp_path, Plugin)
    try:
        with pytest.raises(PluginError, match="hook=validate_config"):
            resolve_fixture(
                runtime,
                "https://example.test/",
                fallback_enabled=True,
                overrides={PLUGIN_ID: {"hosts": ["example.test"]}},
            )
        assert calls == ["validate"]
        calls.clear()
        with pytest.raises(PluginError, match="no fallback"):
            resolve_fixture(
                runtime, "https://example.test/", fallback_enabled=True, overrides={PLUGIN_ID: {"required": True}}
            )
        assert calls == ["validate", "matches"]
    finally:
        runtime.close()


def test_removed_protocol_is_no_longer_public() -> None:
    assert "ConfigurableSitePlugin" not in image_downloader.__all__
    with pytest.raises(AttributeError):
        _ = image_downloader.ConfigurableSitePlugin
