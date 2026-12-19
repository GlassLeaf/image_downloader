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
    effective_verification_mode,
)

from .._diagnostic import DiagnosticSnapshot, RelatedDiagnostic, classified, relate, snapshot_for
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
    _bind_record_sources,
    _record_with_settings,
    bind_plugin_diagnostic,
)
from .plugin_catalog import catalog_path
from .plugin_invoker import PluginInvoker
from .plugin_manifest import read_manifest
from .plugin_verification import _verify_manifest_with_tree
from .selection import SelectionDecision, plan_selection, validate_selection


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
        effective_verification_mode(mode)
        discovery = PluginDiscovery(self.plugin_root, mode=mode).discover()
        catalog = self._current_catalog()
        records = tuple(
            _bind_record_sources(PluginRecord(item.manifest, {}, None), None)
            if mode == "bypass-all"
            else PluginRecord(item.manifest, {}, None)
            for item in discovery.candidates
        )
        self.registry = PluginRegistry(records, catalog=catalog)
        self.diagnostics = list(discovery.diagnostics)
        self._verified: dict[str, PluginRecord] = {}
        self._approval_snapshots: dict[str, object] = {}
        self._verification_observer: Callable[[str, str, object], None] | None = None
        self._active: dict[str, int] = {}
        self._discard_on_release: set[str] = set()
        self.verification_source = "configuration"
        self.selection_diagnostics: tuple[Mapping[str, Any], ...] = ()
        self.loader = loader if loader is not None else PluginClassLoader()
        self._unavailable_diagnostics: dict[str, DiagnosticSnapshot] = {}

    def _current_catalog(self) -> PluginCatalog | None:
        if self.mode == "bypass-all":
            return None
        path = catalog_path(self.plugin_root)
        return PluginCatalog.load(path) if path.exists() else None

    def verified_record(self, record: PluginRecord) -> PluginRecord:
        if record.builtin:
            return record
        catalog = self._current_catalog()
        approval = catalog.find(record.id) if catalog is not None else None
        snapshot = approval.as_json() if approval is not None else None
        if record.id in self._verified and self._approval_snapshots[record.id] != snapshot:
            raise classified(
                PluginError("plugin approval changed; recreate the runtime before continuing"),
                "plugin_policy_0ae3221c2087",
                {},
                phase="plugin_policy",
            )
        manifest = read_manifest(record.manifest.directory, mode=self.mode)
        if manifest != record.manifest:
            raise classified(
                PluginError("plugin manifest changed; recreate the runtime before continuing"),
                "plugin_policy_228e34fc487f",
                {},
                phase="plugin_policy",
            )
        pin, hashes = _verify_manifest_with_tree(manifest, catalog, mode=self.mode)
        if self._verification_observer is not None:
            self._verification_observer(record.id, manifest.digest, snapshot)
        fresh = _bind_record_sources(_record_with_settings(manifest, pin, hashes), hashes)
        self._verified[record.id] = fresh
        self._approval_snapshots[record.id] = snapshot
        self.registry = PluginRegistry({**self.records, record.id: fresh}, catalog=catalog)
        return fresh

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

        An override may change the hosts accepted by ``matches``, so candidate
        validation cannot wait until after a winner has been selected.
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
        return self.loader.site_instance(self.verified_record(record))

    def processor_instance(self, record: PluginRecord) -> ImageProcessor:
        return self.loader.processor_instance(self.verified_record(record))

    def module_namespace(self, record: PluginRecord) -> str | None:
        return self.loader.module_namespace(record)

    def planned_module_namespace(self, record: PluginRecord) -> str | None:
        return self.loader.planned_namespace(record)

    def close(self) -> None:
        """Release all dynamically imported modules owned by this runtime."""
        self.loader.close()

    def _typed_instance(self, record: PluginRecord) -> SitePlugin | ImageProcessor:
        return self.loader.typed_instance(record)

    def prepare(self) -> None:
        """Validate static configuration without importing external code."""
        self.validate_settings()
        validate_selection(self.config)

    def doctor_validate(self, overrides: PluginConfigOverrides | None = None) -> None:
        """Verify installed bytes and core configuration without constructing plugins."""
        self.prepare()
        discovery = PluginDiscovery(self.plugin_root, mode=self.mode).discover()
        verification = PluginManifestVerifier(self.plugin_root, mode=self.mode).verify(discovery)
        builtins = {key: record for key, record in self.records.items() if record.builtin}
        self.registry = PluginRegistry(
            {**{record.id: record for record in verification.records}, **builtins},
            catalog=verification.catalog,
        )
        self.diagnostics.extend(verification.diagnostics)
        for plugin_id in self.config.site_plugins.order:
            record = self.records.get(plugin_id)
            if record is None or record.kind != "site_plugin":
                self.diagnostics.append(
                    bind_plugin_diagnostic(
                        PluginDiagnostic(plugin_id, "configuration", False),
                        self._unavailable(plugin_id),
                        plugin_id,
                    )
                )
        for record in verification.records:
            try:
                self.effective_connections(record, plugin_config=self.effective_config(record, overrides))
            except Exception as exc:
                self.diagnostics.append(
                    bind_plugin_diagnostic(
                        PluginDiagnostic(record.id, str(record.manifest.directory), False),
                        exc,
                        record.id,
                    )
                )

    def plan_selection(
        self,
        url: str,
        *,
        fallback_enabled: bool,
        plugin_id: str | None = None,
        force_plugin: bool = False,
    ) -> SelectionDecision:
        decision = plan_selection(
            self.config,
            url,
            fallback_enabled=fallback_enabled,
            plugin_id=plugin_id,
            force_plugin=force_plugin,
        )
        self.selection_diagnostics = (
            *decision.candidates,
            {"id": decision.plugin_id, "origin": decision.origin, "reason": decision.reason, "matches": "not-executed"},
        )
        return decision

    def verification_policy(self) -> dict[str, object]:
        skipped = {
            "strict": (),
            "bypass-catalog": ("approval-pin",),
            "bypass-signature": ("signature",),
            "bypass-all": ("signature", "tree", "approval-pin", "revocation"),
        }
        return {
            "mode": self.mode,
            "source": self.verification_source,
            "skipped": list(skipped[self.mode]),
            "revocation_checked": self.mode != "bypass-all" and self.catalog is not None,
        }

    def release(self, record: PluginRecord, *, discard: bool = False) -> None:
        """Keep namespaces alive until the last overlapping operation releases them."""
        if discard:
            self._discard_on_release.add(record.id)
        count = self._active.get(record.id, 0)
        if count > 1:
            self._active[record.id] = count - 1
        else:
            self._active.pop(record.id, None)
            should_discard = record.id in self._discard_on_release
            self._discard_on_release.discard(record.id)
            if should_discard and not record.builtin and self.loader.module_namespace(record) is not None:
                self.loader.unload(record)

    async def _failed_acquisition(self, record: PluginRecord, instance: object | None, primary: BaseException) -> None:
        try:
            if instance is not None:
                await PluginInvoker(record.id).cleanup_after_use(instance)
        except BaseException as cleanup_error:
            relate(primary, cleanup_error)
        finally:
            self.release(record, discard=True)

    async def acquire_site(
        self,
        url: str,
        *,
        fallback_enabled: bool,
        overrides: PluginConfigOverrides | None = None,
        plugin_id: str | None = None,
        force_plugin: bool = False,
    ) -> tuple[PluginRecord, SitePlugin]:
        decision = self.plan_selection(
            url,
            fallback_enabled=fallback_enabled,
            plugin_id=plugin_id,
            force_plugin=force_plugin,
        )
        record = self.records.get(decision.plugin_id)
        if record is None or record.kind != "site_plugin" or not self.enabled(record):
            raise self._unavailable(decision.plugin_id)
        record = self.verified_record(record)
        self.validate_operation_overrides(record, overrides)
        self._active[record.id] = self._active.get(record.id, 0) + 1
        instance: object | None = None
        try:
            from .hook_monitor import monitor_hook

            with monitor_hook(record.id, "load_plugin"):
                instance = self.loader.construct(record)
                plugin = self.loader.validate_site_instance(instance, record)
            app_settings = safe_app_settings(self.config)
            config = self.effective_config(record, overrides)
            _validate_plugin_config(record.id, plugin, config, app_settings)
            matched = force_plugin or PluginInvoker(record.id).matches(
                plugin,
                url,
                config=config,
                app_settings=app_settings,
            )
            self.selection_diagnostics = (
                *decision.candidates,
                {
                    "id": record.id,
                    "origin": decision.origin,
                    "reason": decision.reason,
                    "matcher": "forced" if force_plugin else "matches",
                    "matched": matched,
                },
            )
            if not matched:
                raise classified(
                    PluginError("selected plugin did not match URL; no fallback was attempted"),
                    "plugin_policy_82b15df1978a",
                    {},
                    phase="plugin_policy",
                )
            return record, plugin
        except BaseException as primary:
            await self._failed_acquisition(record, instance, primary)
            raise

    async def acquire_processor(
        self,
        plugin_id: str,
        overrides: PluginConfigOverrides | None = None,
    ) -> tuple[PluginRecord, ImageProcessor] | None:
        record = self.records.get(plugin_id)
        if record is None or record.kind != "image_processor_plugin":
            raise ConfigurationError(f"configured image processor is unavailable: {plugin_id}")
        if not self.enabled(record):
            return None
        record = self.verified_record(record)
        self._active[record.id] = self._active.get(record.id, 0) + 1
        instance: object | None = None
        try:
            from .hook_monitor import monitor_hook

            with monitor_hook(record.id, "load_plugin"):
                instance = self.loader.construct(record)
                plugin = self.loader.validate_processor_instance(instance)
            _validate_plugin_config(
                record.id,
                plugin,
                self.effective_config(record, overrides),
                safe_app_settings(self.config),
            )
            return record, plugin
        except BaseException as primary:
            await self._failed_acquisition(record, instance, primary)
            raise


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
