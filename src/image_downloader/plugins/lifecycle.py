"""Plugin discovery, immutable records, class caching, and module cleanup."""

from __future__ import annotations

import importlib.util
import inspect
import re
import sys
import types
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock
from types import MappingProxyType
from typing import Any, cast

from image_downloader.plugins.plugin_catalog import PluginCatalog, catalog_path
from image_downloader.plugins.plugin_files import _is_link, _require_regular
from image_downloader.plugins.plugin_manifest import (
    CatalogEntry,
    PluginKind,
    PluginManifest,
    PluginVerificationMode,
    author_settings,
    read_manifest,
)
from image_downloader.plugins.plugin_verification import _verified_plugin_tree, _verify_manifest_with_tree

from .._diagnostic import DiagnosticSnapshot, classified, snapshot_for
from .._diagnostic_catalog import PUBLIC_EXCEPTION_NAMES
from ..exceptions import ConfigurationError, PluginError
from ..immutable import freeze_json
from ..ports import ImageProcessor, SitePlugin, is_image_processor, is_site_plugin
from ..storage.path_safety import existing_directory
from .source_loader import _NAMESPACE_FINDER, _SourceContext, _SourceLoader

_PLUGIN_MODULE_ROOT = "_image_downloader_plugins"
_MODULES_LOCK = RLock()


class _DiagnosticBinding:
    __slots__ = ("_snapshot", "_plugin_id")
    _snapshot: DiagnosticSnapshot | None
    _plugin_id: str | None


@dataclass(frozen=True, slots=True)
class PluginDiagnostic(_DiagnosticBinding):
    name: str
    source: str
    loaded: bool
    detail: str = ""
    warning: bool = False


def bind_plugin_diagnostic(
    item: PluginDiagnostic, error: BaseException, plugin_id: str | None = None
) -> PluginDiagnostic:
    """Keep verified identity separate from an untrusted filename or exception body."""
    value = snapshot_for(error)
    try:
        detail = value.message if value is not None else "plugin operation failed"
    except Exception:
        value, detail = None, "plugin operation failed"
    name = type(error).__name__
    object.__setattr__(item, "detail", (name if name in PUBLIC_EXCEPTION_NAMES else "UnknownError") + ": " + detail)
    object.__setattr__(item, "_snapshot", value)
    object.__setattr__(item, "_plugin_id", plugin_id)
    return item


class _RecordSourceBinding:
    # A non-dataclass slot keeps the public DTO's fields, signature and equality.
    __slots__ = ("_source_hashes",)
    _source_hashes: Mapping[str, str] | None


@dataclass(frozen=True, slots=True)
class PluginRecord(_RecordSourceBinding):
    """Immutable description of a verified plugin.

    Imported classes and module names are deliberately owned by
    :class:`PluginClassLoader`, not by the registry snapshot.
    """

    manifest: PluginManifest
    author_defaults: Mapping[str, Any]
    catalog: CatalogEntry | None
    builtin: bool = False
    connection_defaults: Mapping[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.manifest.id

    @property
    def kind(self) -> PluginKind:
        return self.manifest.kind


def _record_with_settings(manifest: PluginManifest, catalog: CatalogEntry | None) -> PluginRecord:
    settings = author_settings(manifest)
    return PluginRecord(
        manifest,
        settings["config"],
        catalog,
        connection_defaults=cast(
            Mapping[str, Any],
            freeze_json({key: value for key, value in settings.items() if key != "config"}),
        ),
    )


def _bind_record_sources(record: PluginRecord, hashes: Mapping[str, str] | None) -> PluginRecord:
    """Attach detached constraints before publishing the immutable record."""
    object.__setattr__(record, "_source_hashes", MappingProxyType(dict(hashes)) if hashes is not None else None)
    return record


def _record_source_hashes(record: PluginRecord) -> Mapping[str, str] | None:
    if hasattr(record, "_source_hashes"):
        return record._source_hashes
    # Publicly constructed records have no verifier mode attached.
    if record.catalog is not None and record.catalog.content_pinned:
        _, hashes = _verify_manifest_with_tree(
            record.manifest, PluginCatalog((record.catalog,)), mode="bypass-signature"
        )
        return hashes
    if isinstance(record.manifest.value.get("file_tree"), Mapping):
        return _verified_plugin_tree(record.manifest)
    return None


@dataclass(frozen=True, slots=True)
class DiscoveredPlugin:
    kind: PluginKind
    directory: Path
    manifest: PluginManifest


@dataclass(frozen=True, slots=True)
class PluginDiscoveryResult:
    candidates: tuple[DiscoveredPlugin, ...]
    diagnostics: tuple[PluginDiagnostic, ...]


class PluginDiscovery:
    """Discover structurally valid manifests without making trust decisions."""

    def __init__(self, plugin_root: Path, *, mode: PluginVerificationMode = "strict") -> None:
        self.plugin_root = existing_directory(plugin_root, "plugin root")
        self.mode = mode

    def discover(self) -> PluginDiscoveryResult:
        diagnostics: list[PluginDiagnostic] = []
        if not self.plugin_root.exists():
            return PluginDiscoveryResult((), ())
        for item in self.plugin_root.iterdir():
            if item.name not in {"catalog.json", ".catalog.lock", "site_plugins", "image_processor_plugins"}:
                diagnostics.append(PluginDiagnostic(item.name, str(item), True, "unknown plugin-root entry", True))
        candidates: list[DiscoveredPlugin] = []
        for kind, directory in self._directories(diagnostics):
            try:
                manifest = read_manifest(directory, mode=self.mode)
                if manifest.kind != kind:
                    raise classified(
                        PluginError("manifest kind does not match containing directory"),
                        "core_manifest_kind_does_not_match_containing_directory_25d42a32",
                        {},
                        phase="plugin_discovery",
                    )
                candidates.append(DiscoveredPlugin(kind, directory, manifest))
            except Exception as exc:
                diagnostics.append(
                    bind_plugin_diagnostic(PluginDiagnostic(directory.name, str(directory), False, ""), exc)
                )
        ids = [candidate.manifest.id for candidate in candidates]
        if len(ids) != len(set(ids)):
            duplicate = min(plugin_id for plugin_id in ids if ids.count(plugin_id) > 1)
            raise classified(
                ConfigurationError("duplicate plugin manifest ID"),
                "plugin_id_duplicate",
                {"plugin_id": duplicate, "count": ids.count(duplicate)},
                plugin_id=duplicate,
                phase="plugin_discovery",
            )
        return PluginDiscoveryResult(
            tuple(sorted(candidates, key=lambda item: item.manifest.id)),
            tuple(diagnostics),
        )

    def _directories(self, diagnostics: list[PluginDiagnostic]) -> list[tuple[PluginKind, Path]]:
        from .install_area import is_install_area

        found: list[tuple[PluginKind, Path]] = []
        roots: tuple[tuple[str, PluginKind], ...] = (
            ("site_plugins", "site_plugin"),
            ("image_processor_plugins", "image_processor_plugin"),
        )
        for name, kind in roots:
            parent = self.plugin_root / name
            if not parent.exists():
                continue
            if _is_link(parent) or not parent.is_dir():
                diagnostics.append(PluginDiagnostic(name, str(parent), False, "plugin kind directory is invalid"))
                continue
            for item in parent.iterdir():
                if is_install_area(item):
                    continue
                if _is_link(item) or not item.is_dir():
                    diagnostics.append(
                        PluginDiagnostic(item.name, str(item), False, "plugin unit must be a non-link directory")
                    )
                else:
                    found.append((kind, item))
        return found


@dataclass(frozen=True, slots=True)
class PluginVerificationResult:
    records: tuple[PluginRecord, ...]
    catalog: PluginCatalog | None
    diagnostics: tuple[PluginDiagnostic, ...]


class PluginManifestVerifier:
    """Apply strict, warn, or off trust policy to discovered manifests."""

    def __init__(self, plugin_root: Path, *, mode: PluginVerificationMode) -> None:
        self.plugin_root = plugin_root
        self.mode = mode

    def verify(self, discovery: PluginDiscoveryResult) -> PluginVerificationResult:
        diagnostics: list[PluginDiagnostic] = []
        catalog = self._load_catalog(diagnostics)
        records: list[PluginRecord] = []
        for candidate in discovery.candidates:
            manifest = candidate.manifest
            try:
                pin, hashes = _verify_manifest_with_tree(manifest, catalog, mode=self.mode)
                records.append(_bind_record_sources(_record_with_settings(manifest, pin), hashes))
                diagnostics.append(PluginDiagnostic(manifest.id, str(candidate.directory), True))
            except Exception as exc:
                if self.mode == "warn" and isinstance(exc, PluginError):
                    try:
                        hashes = _verified_plugin_tree(manifest)
                        records.append(_bind_record_sources(_record_with_settings(manifest, None), hashes))
                        diagnostics.append(
                            bind_plugin_diagnostic(
                                PluginDiagnostic(manifest.id, str(candidate.directory), True, "", True),
                                exc,
                                manifest.id,
                            )
                        )
                        continue
                    except Exception as nested:
                        exc = nested
                diagnostics.append(
                    bind_plugin_diagnostic(
                        PluginDiagnostic(manifest.id, str(candidate.directory), False, ""),
                        exc,
                        manifest.id,
                    )
                )
        if catalog:
            present = {record.id for record in records}
            for entry in catalog.entries:
                if not entry.revoked and entry.id not in present:
                    diagnostics.append(
                        PluginDiagnostic(
                            entry.id,
                            "catalog",
                            True,
                            "trusted catalog entry is not installed",
                            True,
                        )
                    )
        return PluginVerificationResult(tuple(records), catalog, tuple(diagnostics))

    def _load_catalog(self, diagnostics: list[PluginDiagnostic]) -> PluginCatalog | None:
        if self.mode in {"off", "bypass-all", "bypass-catalog"}:
            return None
        path = catalog_path(self.plugin_root)
        if not path.exists():
            return None
        try:
            return PluginCatalog.load(path)
        except ConfigurationError as exc:
            if self.mode == "strict":
                raise
            diagnostics.append(bind_plugin_diagnostic(PluginDiagnostic("catalog", str(path), True, "", True), exc))
            return None


class PluginRegistry:
    """Read-only snapshot and lookup boundary for verified plugin records."""

    def __init__(
        self,
        records: Mapping[str, PluginRecord] | tuple[PluginRecord, ...] = (),
        *,
        catalog: PluginCatalog | None = None,
    ) -> None:
        snapshot = dict(records) if isinstance(records, Mapping) else {record.id: record for record in records}
        self._records = MappingProxyType(snapshot)
        self.catalog = catalog

    @property
    def records(self) -> Mapping[str, PluginRecord]:
        return self._records

    def get(self, plugin_id: str) -> PluginRecord | None:
        return self._records.get(plugin_id)


@dataclass(frozen=True, slots=True)
class _LoadedPlugin:
    plugin_class: type[object]
    module_namespace: str | None


class PluginClassLoader:
    """Own imported plugin classes and their process-global module entries."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, Path], _LoadedPlugin] = {}
        self._owned_namespaces: set[str] = set()
        self._instance_token = uuid.uuid4().hex[:12]
        self._lock = RLock()
        self._closed = False

    @staticmethod
    def _key(record: PluginRecord) -> tuple[str, str, Path]:
        return record.id, record.manifest.digest, record.manifest.directory.resolve()

    def register_class(self, record: PluginRecord, plugin_class: type[object]) -> None:
        """Register an in-process class, used by the built-in plugin and tests."""
        if not isinstance(plugin_class, type):
            raise classified(
                PluginError("plugin entry class is invalid"),
                "core_plugin_entry_class_is_invalid_a32f2fc5",
                {},
                phase="plugin_discovery",
            )
        with self._lock:
            self._ensure_open()
            self.unload(record)
            self._cache[self._key(record)] = _LoadedPlugin(plugin_class, None)

    def load_class(self, record: PluginRecord) -> type[object]:
        with self._lock:
            self._ensure_open()
            key = self._key(record)
            if loaded := self._cache.get(key):
                return loaded.plugin_class
            plugin_class, namespace = self._import_class(record)
            self._cache[key] = _LoadedPlugin(plugin_class, namespace)
            self._owned_namespaces.add(namespace)
            return plugin_class

    def _import_class(self, record: PluginRecord) -> tuple[type[object], str]:
        with _MODULES_LOCK:
            entry = record.manifest.value["entry"]
            filename = str(entry["file"])
            source = record.manifest.directory / filename
            _require_regular(source, "plugin entry must be a regular non-link file")
            context = _SourceContext(record.manifest.directory, _record_source_hashes(record))
            plugin_name = re.sub(r"[^a-zA-Z0-9_]", "_", record.id)
            namespace = f"{_PLUGIN_MODULE_ROOT}.{plugin_name}_{record.manifest.digest[:12]}_{self._instance_token}"
            self._install_namespace_package(namespace, record.manifest.directory)
            try:
                _NAMESPACE_FINDER.register(namespace, context)
                module_name = f"{namespace}.entry"
                loader = _SourceLoader(module_name, str(source), context)
                spec = importlib.util.spec_from_loader(module_name, loader)
                if spec is None:
                    raise classified(
                        PluginError("plugin entry source cannot be loaded"),
                        "core_plugin_entry_source_cannot_be_loaded_2a5796c6",
                        {},
                        phase="plugin_discovery",
                    )
                module = importlib.util.module_from_spec(spec)
                module.__package__ = namespace
                sys.modules[module_name] = module
                loader.exec_module(module)
                value = getattr(module, str(entry["class"]))
                if not isinstance(value, type):
                    raise classified(
                        PluginError("plugin entry class is invalid"),
                        "core_plugin_entry_class_is_invalid_a32f2fc5",
                        {},
                        phase="plugin_discovery",
                    )
            except PluginError:
                self._remove_namespace(namespace)
                raise
            except Exception as exc:
                self._remove_namespace(namespace)
                raise classified(
                    PluginError("plugin entry import failed"),
                    "core_plugin_entry_import_failed_292d9d28",
                    {},
                    phase="plugin_discovery",
                ) from exc
            except BaseException:
                self._remove_namespace(namespace)
                raise
            return value, namespace

    @staticmethod
    def _install_namespace_package(namespace: str, directory: Path) -> None:
        root = sys.modules.get(_PLUGIN_MODULE_ROOT)
        if root is None:
            root = types.ModuleType(_PLUGIN_MODULE_ROOT)
            root.__path__ = []
            root.__package__ = _PLUGIN_MODULE_ROOT
            root.__dict__["_image_downloader_owned"] = True
            sys.modules[_PLUGIN_MODULE_ROOT] = root
        package = types.ModuleType(namespace)
        package.__path__ = [str(directory)]
        package.__package__ = namespace
        sys.modules[namespace] = package

    @staticmethod
    def _remove_namespace(namespace: str) -> None:
        with _MODULES_LOCK:
            _NAMESPACE_FINDER.unregister(namespace)
            prefix = f"{namespace}."
            for name in tuple(sys.modules):
                if name == namespace or name.startswith(prefix):
                    sys.modules.pop(name, None)
            root = sys.modules.get(_PLUGIN_MODULE_ROOT)
            has_children = any(name.startswith(f"{_PLUGIN_MODULE_ROOT}.") for name in sys.modules)
            if root is not None and getattr(root, "_image_downloader_owned", False) and not has_children:
                sys.modules.pop(_PLUGIN_MODULE_ROOT, None)

    def module_namespace(self, record: PluginRecord) -> str | None:
        with self._lock:
            loaded = self._cache.get(self._key(record))
            return loaded.module_namespace if loaded else None

    def unload(self, record: PluginRecord) -> None:
        with self._lock:
            loaded = self._cache.pop(self._key(record), None)
            if loaded and loaded.module_namespace:
                self._owned_namespaces.discard(loaded.module_namespace)
                self._remove_namespace(loaded.module_namespace)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._cache.clear()
            for namespace in tuple(self._owned_namespaces):
                self._remove_namespace(namespace)
            self._owned_namespaces.clear()

    def _ensure_open(self) -> None:
        if self._closed:
            raise classified(
                PluginError("plugin class loader is closed"),
                "core_plugin_class_loader_is_closed_13c5c4f6",
                {},
                phase="plugin_discovery",
            )

    def construct(self, record: PluginRecord) -> object:
        try:
            return self.load_class(record)()
        except PluginError:
            raise
        except Exception as exc:
            raise classified(
                PluginError("plugin construction failed"),
                "core_plugin_construction_failed_d58c6f5b",
                {},
                phase="plugin_import",
            ) from exc

    def site_instance(self, record: PluginRecord) -> SitePlugin:
        if record.kind != "site_plugin":
            raise classified(
                PluginError("plugin record is not a site plugin"),
                "core_plugin_record_is_not_a_site_plugin_0a98b987",
                {},
                phase="plugin_import",
            )
        value = self.construct(record)
        self._require_matching(value, record.id)
        if not is_site_plugin(value):
            raise classified(
                PluginError("plugin class does not implement the v3 contract"),
                "core_plugin_class_does_not_implement_the_v3_contract_e4f448ac",
                {},
                phase="plugin_import",
            )
        self._require_sync_transform(value, "transform_image")
        self._require_save_options(value)
        return value

    def processor_instance(self, record: PluginRecord) -> ImageProcessor:
        if record.kind != "image_processor_plugin":
            raise classified(
                PluginError("plugin record is not an image processor"),
                "core_plugin_record_is_not_an_image_processor_9f22b879",
                {},
                phase="plugin_import",
            )
        value = self.construct(record)
        if not is_image_processor(value):
            raise classified(
                PluginError("plugin class does not implement the v3 contract"),
                "core_plugin_class_does_not_implement_the_v3_contract_e4f448ac",
                {},
                phase="plugin_import",
            )
        self._require_sync_transform(value, "transform")
        self._require_save_options(value)
        return value

    @staticmethod
    def _require_matching(value: object, plugin_id: str) -> None:
        callback = getattr(value, "matches", None)
        call = inspect.getattr_static(callback, "__call__", None)
        message = (
            "plugin class does not implement revised v3: "
            "matches must be synchronous and accept (url, config, app_settings)"
        )
        try:
            if not callable(callback) or any(
                inspect.iscoroutinefunction(item) or inspect.isasyncgenfunction(item) for item in (callback, call)
            ):
                raise TypeError(message)
            inspect.signature(callback).bind("https://example.test/", {}, {})
        except (TypeError, ValueError) as exc:
            raise classified(
                PluginError(message),
                "plugin_matches_contract",
                {},
                phase="plugin_import",
                plugin_id=plugin_id,
                hook="matches",
            ) from exc

    @classmethod
    def _require_save_options(cls, value: object) -> None:
        callback = getattr(value, "image_save_options", None)
        if callback is not None:
            if not callable(callback):
                raise classified(
                    PluginError("image_save_options must be callable"),
                    "core_image_save_options_must_be_callable_68a9d688",
                    {},
                    phase="plugin_discovery",
                )
            cls._require_sync_transform(value, "image_save_options")

    @staticmethod
    def _require_sync_transform(value: object, hook: str) -> None:
        callback = getattr(value, hook)
        call = inspect.getattr_static(callback, "__call__", None)
        if any(inspect.iscoroutinefunction(item) or inspect.isasyncgenfunction(item) for item in (callback, call)):
            raise classified(
                PluginError(f"{hook} must be synchronous in revised v3; replace async def with def"),
                "core_must_be_synchronous_in_revised_v3_replace_async_def_wit_e5876d0d",
                {"hook": hook},
                phase="plugin_discovery",
            )

    def typed_instance(self, record: PluginRecord) -> SitePlugin | ImageProcessor:
        if record.kind == "site_plugin":
            return self.site_instance(record)
        return self.processor_instance(record)
