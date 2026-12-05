"""Plan site routing using user configuration only; never inspect plugin packages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .._diagnostic import classified
from ..configuration.endpoint_origins import OriginPattern, expand_origins
from ..configuration.models import AppConfig
from ..exceptions import ConfigurationError, PluginError


@dataclass(frozen=True, slots=True)
class SelectionDecision:
    plugin_id: str
    origin: str
    candidates: tuple[dict[str, Any], ...]
    reason: str


def selection_origins(config: AppConfig, plugin_id: str) -> tuple[str, ...]:
    setting = config.plugin_settings.get(plugin_id)
    if setting is None or not setting.selection.origins:
        raise ConfigurationError(f"selection.origins is required for {plugin_id}")
    try:
        return expand_origins(setting.selection.origins, {}, None, host_groups=setting.host_groups)
    except ValueError as exc:
        raise ConfigurationError(f"invalid selection.origins for {plugin_id}: {exc}") from exc


def validate_selection(config: AppConfig) -> None:
    for plugin_id in config.site_plugins.order:
        selection_origins(config, plugin_id)


def plan_selection(
    config: AppConfig,
    url: str,
    *,
    fallback_enabled: bool,
    plugin_id: str | None = None,
    force_plugin: bool = False,
) -> SelectionDecision:
    if force_plugin and plugin_id is None:
        raise classified(
            ConfigurationError("force_plugin requires plugin_id"),
            "plugin_policy_5692e8dca64a",
            {},
            phase="plugin_policy",
        )
    if plugin_id == "core.generic-html":
        raise classified(
            ConfigurationError("the builtin fallback cannot be explicitly selected"),
            "plugin_policy_c3c768901e2f",
            {},
            phase="plugin_policy",
        )
    validate_selection(config)
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if parsed.scheme not in {"http", "https"} or not host:
            raise ValueError("invalid selection URL")
        host = f"[{host}]" if ":" in host else host
        port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
        target = OriginPattern.parse(f"{parsed.scheme}://{host}:{port}", allow_wildcard=False)
    except ValueError as exc:
        raise classified(
            PluginError("site selection requires an absolute HTTP(S) URL with a valid port"),
            "plugin_policy_54587e5ea833",
            {},
            phase="plugin_policy",
        ) from exc
    ids = (plugin_id,) if plugin_id is not None else config.site_plugins.order
    candidates: list[dict[str, Any]] = []
    winner: str | None = None
    for rank, candidate in enumerate(ids):
        origins = selection_origins(config, candidate)
        setting = config.plugin_settings[candidate]
        matched = any(OriginPattern.parse(origin).matches(target) for origin in origins)
        candidates.append({"id": candidate, "rank": rank, "enabled": setting.enabled, "origin_matched": matched})
        if winner is None and setting.enabled and matched:
            winner = candidate
    if winner is not None:
        reason = "forced" if force_plugin else "explicit" if plugin_id is not None else "config-order"
        return SelectionDecision(winner, target.origin, tuple(candidates), reason)
    if plugin_id is not None:
        raise classified(
            PluginError("requested plugin is disabled or outside selection.origins"),
            "plugin_policy_7eeb810d3fdf",
            {},
            phase="plugin_policy",
        )
    if not fallback_enabled:
        raise classified(
            PluginError("no scoped site candidate and generic fallback is disabled"),
            "plugin_policy_8468dfa93f36",
            {},
            phase="plugin_policy",
        )
    return SelectionDecision("core.generic-html", target.origin, tuple(candidates), "no-scoped-candidate")
