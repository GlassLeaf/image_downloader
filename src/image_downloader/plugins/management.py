"""Plugin install, trust and revoke transactions."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from image_downloader.plugins.plugin_catalog import PluginCatalog, _catalog_lock, _write_catalog_unlocked, catalog_path
from image_downloader.plugins.plugin_files import _is_link
from image_downloader.plugins.plugin_manifest import (
    CatalogEntry,
    PluginManifest,
    PluginVerificationMode,
    author_config,
    read_manifest,
)
from image_downloader.plugins.plugin_verification import (
    collect_plugin_file_tree,
    plugin_content_digest,
    verify_signed_plugin_source,
)

from .._diagnostic import classified, notice, relate
from ..configuration.models import AppConfig
from ..exceptions import ConfigurationError, PluginError
from ..storage.path_safety import existing_directory
from .install_area import INSTALL_AREA, is_install_area, require_recovered_installs
from .install_transaction import PluginInstallTransaction, warn_install_cleanup
from .lifecycle import PluginRecord, _bind_record_sources
from .runtime import PluginRuntime


@dataclass(frozen=True, slots=True)
class PluginUninstallResult:
    id: str
    removed_directory: bool
    removed_catalog_entry: bool

    def as_json(self) -> dict[str, object]:
        return {
            "id": self.id,
            "removed_directory": self.removed_directory,
            "removed_catalog_entry": self.removed_catalog_entry,
        }


def catalog_entry_for(
    manifest: PluginManifest,
    *,
    selection_priority: int = 0,
    revoked: bool = False,
    content_pinned: bool = False,
) -> CatalogEntry:
    if content_pinned:
        return CatalogEntry(
            manifest.id,
            manifest.kind,
            manifest.digest,
            selection_priority,
            revoked,
            content_digest=plugin_content_digest(manifest.directory),
        )
    return CatalogEntry(
        manifest.id,
        manifest.kind,
        manifest.digest,
        selection_priority,
        revoked,
        str(manifest.value["publisher"]),
        str(manifest.value["version"]),
        str(manifest.value["public_key"]),
        str(manifest.value["key_id"]),
        str(manifest.value["file_tree_sha256"]),
    )


def _validated_catalog_entry(
    catalog: PluginCatalog,
    manifest: PluginManifest,
    *,
    selection_priority: int,
    content_pinned: bool,
) -> CatalogEntry:
    """Build an entry after applying the shared trust/install transition policy."""
    entry = catalog_entry_for(manifest, selection_priority=selection_priority, content_pinned=content_pinned)
    previous = catalog.find(entry.id)
    if previous and previous.kind != entry.kind:
        raise classified(
            ConfigurationError("plugin kind or publisher cannot change"),
            "core_plugin_kind_or_publisher_cannot_change_4456c85f",
            {},
            phase="plugin_management",
        )
    if (
        previous
        and previous.publisher is not None
        and entry.publisher is not None
        and previous.publisher != entry.publisher
    ):
        raise classified(
            ConfigurationError("plugin kind or publisher cannot change"),
            "core_plugin_kind_or_publisher_cannot_change_4456c85f",
            {},
            phase="plugin_management",
        )
    if (
        previous
        and previous.version == entry.version
        and (previous.manifest_digest != entry.manifest_digest or previous.file_tree_sha256 != entry.file_tree_sha256)
    ):
        raise classified(
            ConfigurationError("plugin content cannot change without a version change"),
            "core_plugin_content_cannot_change_without_a_version_change_91f671e3",
            {},
            phase="plugin_management",
        )
    return entry


def _source_requires_signature(mode: PluginVerificationMode) -> bool:
    return mode not in {"bypass-all", "bypass-signature"}


def _content_pinned(mode: PluginVerificationMode) -> bool:
    return mode in {"bypass-all", "bypass-signature"}


def trust_plugin(
    plugin_root: Path,
    directory: Path,
    *,
    selection_priority: int = 0,
    mode: PluginVerificationMode = "strict",
) -> CatalogEntry:
    plugin_root = existing_directory(plugin_root, "plugin root")
    manifest = read_manifest(directory, mode=mode)
    if _source_requires_signature(mode):
        verify_signed_plugin_source(manifest)
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        old = PluginCatalog.load(catalog_path(plugin_root)) if catalog_path(plugin_root).exists() else PluginCatalog(())
        entry = _validated_catalog_entry(
            old,
            manifest,
            selection_priority=selection_priority,
            content_pinned=_content_pinned(mode),
        )
        _write_catalog_unlocked(plugin_root, old.replace(entry))
    return entry


def revoke_plugin(plugin_root: Path, plugin_id: str) -> CatalogEntry:
    plugin_root = existing_directory(plugin_root, "plugin root", required=True)
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        catalog = PluginCatalog.load(catalog_path(plugin_root))
        existing = catalog.find(plugin_id)
        if existing is None:
            raise classified(
                ConfigurationError("plugin ID is not trusted"),
                "core_plugin_id_is_not_trusted_c5e4c3d9",
                {},
                phase="plugin_management",
            )
        entry = CatalogEntry(
            existing.id,
            existing.kind,
            existing.manifest_digest,
            existing.selection_priority,
            True,
            existing.publisher,
            existing.version,
            existing.public_key,
            existing.key_id,
            existing.file_tree_sha256,
            existing.content_digest,
        )
        _write_catalog_unlocked(plugin_root, catalog.replace(entry))
    return entry


def _installed_plugin_target(plugin_root: Path, manifest: PluginManifest, source_name: str) -> Path:
    parent_name = "site_plugins" if manifest.kind == "site_plugin" else "image_processor_plugins"
    parent = plugin_root / parent_name
    matches: list[Path] = []
    if parent.exists():
        if _is_link(parent) or not parent.is_dir():
            raise classified(
                ConfigurationError("plugin install target directory is invalid"),
                "core_plugin_install_target_directory_is_invalid_42e96017",
                {},
                phase="plugin_management",
            )
        for candidate in parent.iterdir():
            if is_install_area(candidate):
                continue
            if _is_link(candidate) or not candidate.is_dir():
                continue
            try:
                installed = read_manifest(candidate, mode="bypass-all")
            except PluginError:
                continue
            if installed.id == manifest.id:
                matches.append(candidate)
    if len(matches) > 1:
        raise classified(
            ConfigurationError("plugin ID is installed in multiple directories"),
            "core_plugin_id_is_installed_in_multiple_directories_d00090b2",
            {},
            phase="plugin_management",
        )
    return matches[0] if matches else parent / source_name


def _commit_staged_plugin(
    plugin_root: Path,
    manifest: PluginManifest,
    transaction: PluginInstallTransaction,
    source_name: str,
    selection_priority: int,
    content_pinned: bool,
) -> CatalogEntry:
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        target = _installed_plugin_target(plugin_root, manifest, source_name)
        old_catalog = (
            PluginCatalog.load(catalog_path(plugin_root)) if catalog_path(plugin_root).exists() else PluginCatalog(())
        )
        entry = _validated_catalog_entry(
            old_catalog,
            manifest,
            selection_priority=selection_priority,
            content_pinned=content_pinned,
        )
        existing_directory(target.parent, "plugin install target directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        existing_directory(target.parent, "plugin install target directory", required=True)
        if target.exists() and read_manifest(target, mode="bypass-all").id != manifest.id:
            raise classified(
                ConfigurationError("plugin target directory is owned by a different ID"),
                "core_plugin_target_directory_is_owned_by_a_different_id_f893c007",
                {},
                phase="plugin_management",
            )
        transaction.publish(target, old_catalog, old_catalog.replace(entry), _write_catalog_unlocked)
        return entry


def install_plugin(
    plugin_root: Path,
    source: Path,
    *,
    selection_priority: int = 0,
    mode: PluginVerificationMode = "strict",
) -> CatalogEntry:
    """Stage, verify, atomically install and trust one absolute source directory."""
    plugin_root = existing_directory(plugin_root, "plugin root")
    source = existing_directory(source, "plugin install source", required=True)
    manifest = read_manifest(source, mode=mode)
    # Validate before copy, then validate the staged snapshot to close the copy boundary.
    if _source_requires_signature(mode):
        verify_signed_plugin_source(manifest)
    plugin_root.mkdir(parents=True, exist_ok=True)
    if source.name == INSTALL_AREA:
        raise classified(
            ConfigurationError("plugin source name is reserved for install transactions"),
            "core_plugin_source_name_is_reserved_for_install_transactions_6d3531d9",
            {},
            phase="plugin_management",
        )
    parent_name = "site_plugins" if manifest.kind == "site_plugin" else "image_processor_plugins"
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        transaction = PluginInstallTransaction(plugin_root, plugin_root / parent_name, manifest.id)
    staged = transaction.staged
    primary: BaseException | None = None
    try:
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        staged_manifest = read_manifest(staged, mode=mode)
        if staged_manifest.id != manifest.id:
            raise classified(
                PluginError("staged plugin ID changed"),
                "core_staged_plugin_id_changed_1439f01a",
                {},
                phase="plugin_management",
            )
        if _source_requires_signature(mode):
            verify_signed_plugin_source(staged_manifest)
        # Validate the class contract before either destination is committed.
        if mode != "bypass-all":
            checker = PluginRuntime(AppConfig(), transaction.root, mode="bypass-all")
            candidate = PluginRecord(staged_manifest, author_config(staged_manifest), None)
            if mode == "bypass-signature":
                _bind_record_sources(candidate, collect_plugin_file_tree(staged))
            try:
                if candidate.kind == "site_plugin":
                    checker.site_instance(candidate)
                else:
                    checker.processor_instance(candidate)
            except BaseException as validation_error:
                try:
                    checker.close()
                except Exception as close_error:
                    relate(validation_error, close_error, "cleanup", phase="plugin_install_validation_close")
                raise
            else:
                checker.close()
        return _commit_staged_plugin(
            plugin_root,
            staged_manifest,
            transaction,
            source.name,
            selection_priority,
            _content_pinned(mode),
        )
    except BaseException as exc:
        primary = exc
        raise
    finally:
        # Discovery of pending transactions and cleanup share the catalog lock.
        # Another mutation must never observe a partially removed journal.
        try:
            with _catalog_lock(plugin_root):
                transaction.close(primary=primary)
        except BaseException as cleanup_error:
            if primary is None:
                raise
            relate(primary, cleanup_error, "cleanup", phase="plugin_install_transaction_close")
            warn_install_cleanup()


def _installed_directories(plugin_root: Path, plugin_id: str) -> list[Path]:
    found: list[Path] = []
    for parent_name in ("site_plugins", "image_processor_plugins"):
        parent = plugin_root / parent_name
        if not parent.exists():
            continue
        if _is_link(parent) or not parent.is_dir():
            raise classified(
                ConfigurationError("plugin install target directory is invalid"),
                "core_plugin_install_target_directory_is_invalid_42e96017",
                {},
                phase="plugin_management",
            )
        for candidate in parent.iterdir():
            if is_install_area(candidate):
                continue
            if _is_link(candidate) or not candidate.is_dir():
                continue
            try:
                manifest = read_manifest(candidate, mode="bypass-all")
            except PluginError:
                continue
            if manifest.id == plugin_id:
                found.append(candidate)
    return found


def uninstall_plugin(plugin_root: Path, plugin_id: str) -> PluginUninstallResult:
    """Remove one installed plugin and/or its stale catalog entry transactionally."""
    plugin_root = existing_directory(plugin_root, "plugin root", required=True)
    temporary_root: Path | None = None
    target: Path | None = None
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        catalog_file = catalog_path(plugin_root)
        catalog = PluginCatalog.load(catalog_file) if catalog_file.exists() else PluginCatalog(())
        matches = _installed_directories(plugin_root, plugin_id)
        if len(matches) > 1:
            raise classified(
                ConfigurationError("plugin ID is installed in multiple directories"),
                "core_plugin_id_is_installed_in_multiple_directories_d00090b2",
                {},
                phase="plugin_management",
            )
        target = matches[0] if matches else None
        existing = catalog.find(plugin_id)
        if target is None and existing is None:
            raise classified(
                ConfigurationError("plugin ID is not installed or trusted"),
                "core_plugin_id_is_not_installed_or_trusted_3c94d5ef",
                {},
                phase="plugin_management",
            )
        try:
            if target is not None:
                temporary_root = Path(tempfile.mkdtemp(prefix=".plugin-uninstall-", dir=target.parent))
                target.replace(temporary_root / "removed")
            if existing is not None:
                _write_catalog_unlocked(plugin_root, catalog.remove(plugin_id))
        except Exception as primary:
            removed = temporary_root / "removed" if temporary_root is not None else None
            if target is not None and removed is not None and removed.exists():
                try:
                    removed.replace(target)
                except Exception as rollback_error:
                    relate(primary, rollback_error, "recovery", phase="plugin_uninstall_rollback")
            raise
    if temporary_root is not None:
        try:
            shutil.rmtree(temporary_root)
        except Exception as cleanup_error:
            notice(cleanup_error, "plugin_uninstall")
    return PluginUninstallResult(plugin_id, target is not None, existing is not None)
