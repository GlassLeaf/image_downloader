"""Plugin selection and per-operation runtime lifecycle."""

from __future__ import annotations

import base64
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError

from image_downloader.configuration.merging import deep_merge
from image_downloader.plugins.plugin_catalog import PluginCatalog
from image_downloader.plugins.plugin_files import _sha256, canonical_jcs
from image_downloader.plugins.plugin_manifest import (
    PluginConfigOverrides,
    PluginDownloadPolicyOverrides,
    PluginManifest,
    PluginVerificationMode,
)

from .._diagnostic import DiagnosticSnapshot, RelatedDiagnostic, classified, configuration_context, snapshot_for
from ..configuration.models import AppConfig, PluginConnections, PluginDownloadPolicy, PluginSettings
from ..credentials.access import compile_auth_access
from ..diagnostics import configuration_error, diagnostic_for, validation_diagnostic
from ..exceptions import ConfigurationError, PluginError
from ..immutable import freeze_json
from ..ports import ImageProcessor, SitePlugin
from ..storage.path_safety import existing_directory
from ..transport.endpoint_rules import expand_connections
from .lifecycle import (
    PluginClassLoader,
    PluginDiagnostic,
    PluginDiscovery,
    PluginManifestVerifier,
    PluginRecord,
    PluginRegistry,
    bind_plugin_diagnostic,
)
from .plugin_invoker import PluginInvoker


def _validate_plugin_config(
    plugin_id: str,
    plugin: SitePlugin | ImageProcessor,
    config: Mapping[str, object],
    app_settings: Mapping[str, object],
) -> None:
    PluginInvoker(plugin_id).validate_config(plugin, config, app_settings)


def _builtin_manifest() -> PluginManifest:
    value = {
        "schema_version": 1,
        "id": "core.generic-html",
        "publisher": "core",
        "version": "3",
        "api_version": "3",
        "kind": "site_plugin",
        "capabilities": [],
        "match_priority": -(2**31),
        "entry": {"file": "builtin", "class": "GenericHtmlPlugin"},
        "config_file": "builtin.yaml",
        "public_key": base64.b64encode(bytes(32)).decode("ascii"),
        "key_id": _sha256(bytes(32)),
        "file_tree": {"builtin.yaml": _sha256(b"config: {}\n")},
        "file_tree_sha256": _sha256(canonical_jcs({"builtin.yaml": _sha256(b"config: {}\n")})),
    }
    return PluginManifest(
        cast(Mapping[str, Any], freeze_json(value)),
        "",
        _sha256(canonical_jcs(value)),
        Path(__file__).resolve().parents[1],
    )


class PluginSelector:
    """Select one enabled site plugin using manifest and catalog priorities."""

    def __init__(self, loader: PluginClassLoader) -> None:
        self.loader = loader

    def select(
        self,
        records: Mapping[str, PluginRecord],
        url: str,
        *,
        fallback_enabled: bool,
        overrides: PluginConfigOverrides | None,
        enabled: Callable[[PluginRecord], bool],
        effective_config: Callable[[PluginRecord, PluginConfigOverrides | None], Mapping[str, Any]],
        app_settings: Mapping[str, Any],
    ) -> tuple[PluginRecord, SitePlugin, tuple[Mapping[str, Any], ...]]:
        matches: list[tuple[PluginRecord, SitePlugin]] = []
        diagnostics: list[Mapping[str, Any]] = []
        for record in records.values():
            if record.kind != "site_plugin" or record.builtin or not enabled(record):
                continue
            instance = self.loader.site_instance(record)
            matched, matcher = PluginInvoker(record.id).matches(
                instance,
                url,
                config=effective_config(record, overrides),
                app_settings=app_settings,
            )
            diagnostics.append({"id": record.id, "matcher": matcher, "matched": matched})
            if matched:
                matches.append((record, instance))
        if matches:
            record, instance = self._winner(matches)
        elif fallback_enabled:
            record = self._fallback(records)
            instance = self.loader.site_instance(record)
            matched, _ = PluginInvoker(record.id).matches(instance, url, config={}, app_settings=app_settings)
            if not matched:
                raise classified(
                    PluginError("no plugin can handle URL"),
                    "core_no_plugin_can_handle_url_acdd5c28",
                    {},
                    phase="plugin_selection",
                )
            diagnostics.append({"id": record.id, "matcher": "builtin", "matched": True})
        else:
            raise classified(
                PluginError("no enabled site plugin matched and generic fallback is disabled"),
                "core_no_enabled_site_plugin_matched_and_generic_fallback_is__b2ca6b1a",
                {},
                phase="plugin_selection",
            )
        return record, instance, tuple(diagnostics)

    @staticmethod
    def _winner(matches: list[tuple[PluginRecord, SitePlugin]]) -> tuple[PluginRecord, SitePlugin]:
        priority = max(int(record.manifest.value["match_priority"]) for record, _ in matches)
        highest = [item for item in matches if item[0].manifest.value["match_priority"] == priority]
        catalog_priority = max(record.catalog.selection_priority if record.catalog else 0 for record, _ in highest)
        winners = [
            item
            for item in highest
            if (item[0].catalog.selection_priority if item[0].catalog else 0) == catalog_priority
        ]
        if len(winners) != 1:
            raise classified(
                PluginError("plugin priority conflict for URL"),
                "plugin_priority_conflict",
                {"plugin_ids": tuple(record.id for record, _ in winners[:16]), "count": len(winners)},
                phase="plugin_selection",
            )
        return winners[0]

    @staticmethod
    def _fallback(records: Mapping[str, PluginRecord]) -> PluginRecord:
        fallback = records.get("core.generic-html")
        if fallback is None:
            raise classified(
                PluginError("generic fallback is unavailable"),
                "core_generic_fallback_is_unavailable_8f3ead7f",
                {},
                phase="plugin_selection",
            )
        return fallback


class PluginRuntime:
    """Coordinate plugin configuration, loading and selection around a record snapshot."""

    def __init__(
        self,
        config: AppConfig,
        plugin_root: Path,
        *,
        mode: PluginVerificationMode,
        loader: PluginClassLoader | None = None,
    ) -> None:
        self.config, self.plugin_root, self.mode = config, existing_directory(plugin_root, "plugin root"), mode
        discovery = PluginDiscovery(self.plugin_root, mode=mode).discover()
        verification = PluginManifestVerifier(self.plugin_root, mode=mode).verify(discovery)
        self.registry = PluginRegistry(verification.records, catalog=verification.catalog)
        self.diagnostics = [*discovery.diagnostics, *verification.diagnostics]
        self.selection_diagnostics: tuple[Mapping[str, Any], ...] = ()
        self.loader = loader if loader is not None else PluginClassLoader()
        self.selector = PluginSelector(self.loader)
        self._unavailable_diagnostics: dict[str, DiagnosticSnapshot] = {
            plugin_id: diagnostic
            for item in verification.diagnostics
            if not item.loaded
            and (plugin_id := getattr(item, "_plugin_id", None)) is not None
            and (diagnostic := getattr(item, "_snapshot", None)) is not None
        }

    @property
    def records(self) -> Mapping[str, PluginRecord]:
        return self.registry.records

    @property
    def catalog(self) -> PluginCatalog | None:
        return self.registry.catalog

    def register_builtin(self, plugin_class: type[object]) -> None:
        manifest = _builtin_manifest()
        record = PluginRecord(
            manifest,
            cast(Mapping[str, Any], freeze_json({})),
            None,
            True,
        )
        self.loader.register_class(record, plugin_class)
        self.registry = PluginRegistry({**self.records, record.id: record}, catalog=self.catalog)
        self.diagnostics.append(PluginDiagnostic(manifest.id, "builtin", True))

    def _setting(self, plugin_id: str) -> PluginSettings | None:
        return self.config.plugin_settings.get(plugin_id)

    def _with_unavailable_diagnostic(self, error: ConfigurationError, plugin_id: str) -> ConfigurationError:
        cause, value = self._unavailable_diagnostics.get(plugin_id), snapshot_for(error)
        if cause is not None and value is not None:
            error._core_snapshot = replace(value, related=(*value.related, RelatedDiagnostic("cause", cause)))
        return error

    def _unavailable(self, plugin_id: str) -> ConfigurationError:
        record = self.records.get(plugin_id)
        kind = "plugin_requested_unavailable"
        if record is not None:
            kind = (
                "plugin_builtin_unavailable"
                if record.builtin
                else "plugin_disabled"
                if not self.enabled(record)
                else "plugin_kind_mismatch"
            )
        error = classified(
            ConfigurationError(f"requested site plugin is unavailable: {plugin_id}"),
            kind,
            {"plugin_id": plugin_id},
            plugin_id=plugin_id,
            phase="plugin_selection",
        )
        cause = self._unavailable_diagnostics.get(plugin_id)
        value = snapshot_for(error)
        if cause is not None and value is not None:
            error._core_snapshot = replace(value, related=(RelatedDiagnostic("cause", cause),))
        return error

    def validate_settings(self) -> None:
        invalid = set(self.config.plugin_settings) - set(self.records)
        if invalid:
            plugin_id = sorted(invalid)[0]
            error = classified(
                ConfigurationError(f"plugin_settings contains unknown plugin ID: {plugin_id}"),
                "plugin_id_unknown",
                {"plugin_id": plugin_id},
                **{
                    "plugin_id": plugin_id,
                    "field": "plugin_settings." + plugin_id,
                    "phase": "plugin_configuration",
                    **configuration_context(self.config, plugin_id),
                },
            )
            cause, value = self._unavailable_diagnostics.get(plugin_id), snapshot_for(error)
            if cause is not None and value is not None:
                error._core_snapshot = replace(value, related=(RelatedDiagnostic("cause", cause),))
            raise error
        generic = self.config.plugin_settings.get("core.generic-html")
        if generic is not None and not generic.model_fields_set.issubset({"auth_access", "host_groups"}):
            raise classified(
                ConfigurationError("core.generic-html accepts only auth_access and host_groups in plugin_settings"),
                "core_core_generic_html_accepts_only_auth_access_and_host_gro_1133f009",
                {},
                phase="plugin_configuration",
            )
        for record in self.records.values():
            settings = self._setting(record.id)
            if (
                settings
                and record.kind != "site_plugin"
                and (
                    settings.auth_access.model_dump(exclude_unset=True, exclude={"host_groups"})
                    or settings.auth_access.host_groups
                    or "host_groups" in settings.model_fields_set
                )
            ):
                raise classified(
                    ConfigurationError(f"image processor {record.id} cannot declare auth_access or host_groups"),
                    "core_image_processor_cannot_declare_auth_access_or_host_grou_25f6d31c",
                    {"plugin_id": record.id},
                    phase="plugin_configuration",
                )
            if settings:
                compile_auth_access(record.id, settings.auth_access, settings.host_groups)
        for plugin_id in self.config.image_processors.chain:
            configured_record = self.records.get(plugin_id)
            if configured_record is None or configured_record.kind != "image_processor_plugin":
                raise self._with_unavailable_diagnostic(
                    classified(
                        ConfigurationError(f"configured image processor is unavailable: {plugin_id}"),
                        "core_configured_image_processor_is_unavailable_1de3996c",
                        {"plugin_id": plugin_id},
                        phase="plugin_configuration",
                    ),
                    plugin_id,
                )
        for processor_id, site_ids in self.config.image_processors.transport_metadata_access.items():
            processor = self.records.get(processor_id)
            if (
                processor_id not in self.config.image_processors.chain
                or processor is None
                or processor.kind != "image_processor_plugin"
                or not self.enabled(processor)
            ):
                raise self._with_unavailable_diagnostic(
                    classified(
                        ConfigurationError(f"transport metadata processor is unavailable: {processor_id}"),
                        "core_transport_metadata_processor_is_unavailable_e648e016",
                        {"plugin_id": processor_id},
                        phase="plugin_configuration",
                    ),
                    processor_id,
                )
            for site_id in site_ids:
                site = self.records.get(site_id)
                if site is None or site.kind != "site_plugin" or site.builtin or not self.enabled(site):
                    raise self._with_unavailable_diagnostic(
                        classified(
                            ConfigurationError(f"transport metadata site plugin is unavailable: {site_id}"),
                            "core_transport_metadata_site_plugin_is_unavailable_5dd0ef5a",
                            {"plugin_id": site_id},
                            phase="plugin_configuration",
                        ),
                        site_id,
                    )

    def enabled(self, record: PluginRecord) -> bool:
        setting = self._setting(record.id)
        return setting is None or setting.enabled

    def effective_config(
        self,
        record: PluginRecord,
        overrides: PluginConfigOverrides | None = None,
    ) -> Mapping[str, Any]:
        setting = self._setting(record.id)
        result = deep_merge(record.author_defaults, setting.config if setting else {})
        if overrides and record.id in overrides:
            incoming = overrides[record.id]
            if not isinstance(incoming, Mapping):
                raise classified(
                    ConfigurationError(f"runtime plugin override for {record.id} must be a mapping"),
                    "core_runtime_plugin_override_for_must_be_a_mapping_c25d4436",
                    {"plugin_id": record.id},
                    phase="plugin_selection",
                )
            result = deep_merge(result, incoming)
        return cast(Mapping[str, Any], freeze_json(result))

    def effective_download_policy(
        self,
        record: PluginRecord,
        overrides: PluginDownloadPolicyOverrides | None = None,
    ) -> PluginDownloadPolicy:
        setting = self._setting(record.id)
        base = setting.download_policy.model_dump() if setting is not None else {}
        if overrides and record.id in overrides:
            incoming = overrides[record.id]
            if not isinstance(incoming, Mapping):
                raise classified(
                    ConfigurationError(f"runtime download policy override for {record.id} must be a mapping"),
                    "core_runtime_download_policy_override_for_must_be_a_mapping_1cbae4de",
                    {"plugin_id": record.id},
                    phase="plugin_selection",
                )
            base = deep_merge(base, incoming)
        try:
            return PluginDownloadPolicy.model_validate(base)
        except ValueError as exc:
            raise classified(
                ConfigurationError(f"runtime download policy override for {record.id} is invalid"),
                "core_runtime_download_policy_override_for_is_invalid_e103ce48",
                {"plugin_id": record.id},
                phase="plugin_selection",
            ) from exc

    def effective_connections(
        self,
        record: PluginRecord,
        *,
        plugin_config: Mapping[str, object] | None = None,
    ) -> PluginConnections:
        setting = self._setting(record.id)
        overrides = setting.model_dump(include={"authentication", "endpoints"}, exclude_unset=True) if setting else {}
        incoming = {key: value for key, value in overrides.items() if key in {"authentication", "endpoints"}}
        try:
            connections = PluginConnections.model_validate(deep_merge(record.connection_defaults, incoming))
            expand_connections(
                connections,
                self.effective_config(record) if plugin_config is None else plugin_config,
                host_groups=setting.host_groups if setting else {},
            )
            return connections
        except ConfigurationError as exc:
            diagnostic = diagnostic_for(exc)
            if diagnostic is not None:
                details = dict(diagnostic.details)
                kind = str(details.pop("kind"))
                details.update(plugin_id=record.id)
                details["field"] = "plugin_settings." + record.id + "." + str(details.get("field", "host_groups"))
                if "reference_field" in details:
                    details["reference_field"] = "plugin_settings." + record.id + "." + str(details["reference_field"])
                raise configuration_error(diagnostic.message, kind, **details) from exc
            raise
        except ValidationError as exc:
            issue = exc.errors(include_input=False, include_url=False)[0]
            issue["loc"] = ("plugin_settings", record.id, *issue["loc"])
            raise validation_diagnostic(issue) from exc
        except ValueError as exc:
            raise classified(
                ConfigurationError(f"authentication/endpoints configuration for {record.id} is invalid"),
                "core_authentication_endpoints_configuration_for_is_invalid_182358fc",
                {"plugin_id": record.id},
                phase="plugin_selection",
            ) from exc

    def validate_download_policy_overrides(
        self,
        site_record: PluginRecord,
        overrides: PluginDownloadPolicyOverrides | None,
    ) -> None:
        if not overrides:
            return
        unexpected = set(overrides) - {site_record.id}
        if unexpected:
            raise classified(
                ConfigurationError(f"runtime download policy targets an unselected plugin: {sorted(unexpected)[0]}"),
                "core_runtime_download_policy_targets_an_unselected_plugin_06d39b20",
                {},
                phase="plugin_configuration",
            )
        if any(not isinstance(value, Mapping) for value in overrides.values()):
            raise classified(
                ConfigurationError("runtime download policy override must be a mapping"),
                "core_runtime_download_policy_override_must_be_a_mapping_032f0128",
                {},
                phase="plugin_configuration",
            )
        self.effective_download_policy(site_record, overrides)

    def validate_operation_overrides(
        self,
        site_record: PluginRecord,
        overrides: PluginConfigOverrides | None,
    ) -> None:
        if not overrides:
            return
        allowed = {site_record.id}
        allowed.update(
            plugin_id
            for plugin_id in self.config.image_processors.chain
            if (record := self.records.get(plugin_id)) is not None and self.enabled(record)
        )
        unexpected = set(overrides) - allowed
        if unexpected:
            raise classified(
                ConfigurationError(f"runtime plugin config targets an unselected plugin: {sorted(unexpected)[0]}"),
                "core_runtime_plugin_config_targets_an_unselected_plugin_9f45d44f",
                {},
                phase="plugin_configuration",
            )
        if any(not isinstance(value, Mapping) for value in overrides.values()):
            raise classified(
                ConfigurationError("runtime plugin override must be a mapping"),
                "core_runtime_plugin_override_must_be_a_mapping_b2ed4aa4",
                {},
                phase="plugin_configuration",
            )

    def validate_candidate_overrides(self, overrides: PluginConfigOverrides | None) -> None:
        """Validate override shape before configuration-aware site matching.

        A configured match may make a plugin eligible for a host that its standard
        ``matches`` hook would reject, so candidate validation cannot wait until
        after a winner has been selected.
        """
        if not overrides:
            return
        allowed = {
            record.id
            for record in self.records.values()
            if (record.kind == "site_plugin" and not record.builtin and self.enabled(record))
        }
        allowed.update(
            plugin_id
            for plugin_id in self.config.image_processors.chain
            if (record := self.records.get(plugin_id)) is not None and self.enabled(record)
        )
        unexpected = set(overrides) - allowed
        if unexpected:
            raise classified(
                ConfigurationError(f"runtime plugin config targets an unavailable plugin: {sorted(unexpected)[0]}"),
                "core_runtime_plugin_config_targets_an_unavailable_plugin_4b5150db",
                {},
                phase="plugin_configuration",
            )
        if any(not isinstance(value, Mapping) for value in overrides.values()):
            raise classified(
                ConfigurationError("runtime plugin override must be a mapping"),
                "core_runtime_plugin_override_must_be_a_mapping_b2ed4aa4",
                {},
                phase="plugin_configuration",
            )

    def site_instance(self, record: PluginRecord) -> SitePlugin:
        return self.loader.site_instance(record)

    def processor_instance(self, record: PluginRecord) -> ImageProcessor:
        return self.loader.processor_instance(record)

    def module_namespace(self, record: PluginRecord) -> str | None:
        return self.loader.module_namespace(record)

    def close(self) -> None:
        """Release all dynamically imported modules owned by this runtime."""
        self.loader.close()

    def _typed_instance(self, record: PluginRecord) -> SitePlugin | ImageProcessor:
        return self.loader.typed_instance(record)

    def prepare(self) -> None:
        self.validate_settings()
        for record in list(self.records.values()):
            if record.builtin:
                continue
            should_import = (record.kind == "site_plugin" and self.enabled(record)) or (
                record.kind == "image_processor_plugin"
                and record.id in self.config.image_processors.chain
                and self.enabled(record)
            )
            if not should_import:
                if record.kind == "image_processor_plugin" and record.id in self.config.image_processors.chain:
                    self.diagnostics.append(
                        PluginDiagnostic(
                            record.id, str(record.manifest.directory), True, "disabled processor skipped", True
                        )
                    )
                continue
            try:
                self._typed_instance(record)
            except Exception as exc:
                self.loader.unload(record)
                diagnostic = snapshot_for(exc)
                if diagnostic is not None:
                    self._unavailable_diagnostics[record.id] = diagnostic
                remaining = {name: item for name, item in self.records.items() if name != record.id}
                self.registry = PluginRegistry(remaining, catalog=self.catalog)
                self.diagnostics.append(
                    bind_plugin_diagnostic(
                        PluginDiagnostic(record.id, str(record.manifest.directory), False, ""),
                        exc,
                        record.id,
                    )
                )

    def doctor_validate(self, overrides: PluginConfigOverrides | None = None) -> None:
        """Import and validate every static plugin, including disabled units."""
        self.validate_settings()
        for record in list(self.records.values()):
            try:
                plugin_config = self.effective_config(record, overrides)
                self.effective_connections(record, plugin_config=plugin_config)
                instance = self._typed_instance(record)
                _validate_plugin_config(
                    record.id,
                    instance,
                    plugin_config,
                    safe_app_settings(self.config),
                )
            except Exception as exc:
                self.diagnostics.append(
                    bind_plugin_diagnostic(
                        PluginDiagnostic(record.id, str(record.manifest.directory), False, ""),
                        exc,
                        record.id,
                    )
                )

    def validate_all(self, overrides: PluginConfigOverrides | None = None) -> None:
        self.validate_settings()
        for record in self.records.values():
            plugin_config = self.effective_config(record, overrides)
            self.effective_connections(record, plugin_config=plugin_config)
            instance = self._typed_instance(record)
            _validate_plugin_config(
                record.id,
                instance,
                plugin_config,
                safe_app_settings(self.config),
            )

    def resolve(
        self,
        url: str,
        *,
        fallback_enabled: bool,
        overrides: PluginConfigOverrides | None = None,
        plugin_id: str | None = None,
        force_plugin: bool = False,
    ) -> tuple[PluginRecord, SitePlugin]:
        if force_plugin and plugin_id is None:
            raise classified(
                ConfigurationError("force_plugin requires plugin_id"),
                "core_force_plugin_requires_plugin_id_fd19a8cd",
                {},
                phase="plugin_selection",
            )
        self.validate_candidate_overrides(overrides)
        app_settings = safe_app_settings(self.config)
        if plugin_id is None:
            record, instance, diagnostics = self.selector.select(
                self.records,
                url,
                fallback_enabled=fallback_enabled,
                overrides=overrides,
                enabled=self.enabled,
                effective_config=self.effective_config,
                app_settings=app_settings,
            )
        else:
            selected_record = self.records.get(plugin_id)
            if (
                selected_record is None
                or selected_record.kind != "site_plugin"
                or selected_record.builtin
                or not self.enabled(selected_record)
            ):
                raise self._unavailable(plugin_id)
            record = selected_record
            instance = self.loader.site_instance(record)
            if force_plugin:
                diagnostics = ({"id": record.id, "matcher": "forced", "matched": True},)
            else:
                matched, matcher = PluginInvoker(record.id).matches(
                    instance,
                    url,
                    config=self.effective_config(record, overrides),
                    app_settings=app_settings,
                )
                diagnostics = ({"id": record.id, "matcher": matcher, "matched": matched},)
                if not matched:
                    self.selection_diagnostics = diagnostics
                    raise classified(
                        PluginError("requested plugin did not match URL"),
                        "core_requested_plugin_did_not_match_url_70063f09",
                        {},
                        phase="plugin_selection",
                    )
        self.selection_diagnostics = diagnostics
        _validate_plugin_config(record.id, instance, self.effective_config(record, overrides), app_settings)
        return record, instance

    def processor(
        self,
        plugin_id: str,
        overrides: PluginConfigOverrides | None = None,
    ) -> tuple[PluginRecord, ImageProcessor] | None:
        record = self.records.get(plugin_id)
        if record is None or record.kind != "image_processor_plugin":
            raise self._with_unavailable_diagnostic(
                classified(
                    ConfigurationError(f"configured image processor is unavailable: {plugin_id}"),
                    "core_configured_image_processor_is_unavailable_1de3996c",
                    {"plugin_id": plugin_id},
                    phase="plugin_selection",
                ),
                plugin_id,
            )
        if not self.enabled(record):
            return None
        instance = self.processor_instance(record)
        _validate_plugin_config(
            record.id,
            instance,
            self.effective_config(record, overrides),
            safe_app_settings(self.config),
        )
        return record, instance


def safe_app_settings(config: AppConfig) -> Mapping[str, Any]:
    """The immutable app view exposed to v3 plugins, with credentials removed."""
    network = config.network.model_dump(warnings=False)
    network.pop("headers", None)
    network.pop("proxy", None)
    return cast(
        Mapping[str, Any],
        freeze_json(
            {
                "output": config.output.model_dump(warnings=False),
                "media": config.media.model_dump(warnings=False),
                "download": config.download.model_dump(warnings=False),
                "network": network,
            }
        ),
    )
