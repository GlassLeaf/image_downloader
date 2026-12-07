"""Plugin install, trust and revoke transactions."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from packaging.version import Version

from image_downloader.plugins.plugin_catalog import PluginCatalog, _catalog_lock, _write_catalog_unlocked, catalog_path
from image_downloader.plugins.plugin_files import _is_link
from image_downloader.plugins.plugin_manifest import (
    CatalogEntry,
    PluginManifest,
    PluginVerificationMode,
    read_manifest,
)
from image_downloader.plugins.plugin_signatures import SIGNATURE_PROFILES
from image_downloader.plugins.plugin_verification import (
    _content_digest,
    collect_manifest_file_tree,
    verify_signed_plugin_source,
)

from .._diagnostic import classified, notice, relate
from ..exceptions import ConfigurationError, PluginError
from ..immutable import freeze_json
from ..storage.path_safety import existing_directory
from .install_area import INSTALL_AREA, is_install_area, require_recovered_installs
from .install_transaction import PluginInstallTransaction, warn_install_cleanup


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


@dataclass(frozen=True, slots=True)
class UnapprovedInstall:
    id: str
    version: str | None

    def as_json(self) -> dict[str, object]:
        return {"id": self.id, "version": self.version, "approved": False}


@dataclass(frozen=True, slots=True)
class TrustOptions:
    expected_key_id: str | None = None
    allow_key_change: bool = False
    allow_downgrade: bool = False
    restore_trust: bool = False


def catalog_entry_for(
    manifest: PluginManifest,
    *,
    revoked: bool = False,
    content_pinned: bool = False,
) -> CatalogEntry:
    if content_pinned:
        return CatalogEntry(
            manifest.id,
            manifest.kind,
            manifest.digest,
            revoked=revoked,
            content_digest=_content_digest(manifest),
            approval_type="content",
            manifest_format=manifest.content_pin_format,
            canonicalization=manifest.canonicalization,
            signature_algorithm=None,
        )
    return CatalogEntry(
        manifest.id,
        manifest.kind,
        manifest.digest,
        revoked=revoked,
        publisher=str(manifest.value["publisher"]),
        version=str(manifest.value["version"]),
        public_key=manifest.public_key,
        key_id=manifest.key_id,
        file_tree_sha256=str(manifest.tree_digest) if manifest.signing_keys is None else None,
        file_tree_sha512=str(manifest.tree_digest) if manifest.signing_keys is not None else None,
        signing_keys=manifest.signing_keys,
        signature_algorithm="ed25519" if manifest.signing_keys is None else None,
        manifest_format=manifest.signature_format,
        canonicalization=manifest.canonicalization,
        highest_approved_version=str(manifest.value["version"]),
    )


def _check_signature_transition(
    previous: CatalogEntry,
    entry: CatalogEntry,
    options: TrustOptions,
    *,
    highest_version: str,
) -> None:
    old_profile = previous.required_signature_profile
    new_keys = entry.signing_keys
    if old_profile is not None:
        emergency = previous.revoked and options.restore_trust
        if new_keys is None or (
            not emergency and not set(SIGNATURE_PROFILES[old_profile]).issubset(new_keys.algorithms)
        ):
            raise classified(
                ConfigurationError("plugin signature profile would remove a required algorithm"),
                "plugin_policy_signature_profile_downgrade",
                {},
                phase="plugin_policy",
            )
    if new_keys is not None and Version(str(entry.version)) <= Version(highest_version):
        raise classified(
            ConfigurationError("signature key or profile change requires a version above the highest approved version"),
            "plugin_policy_signature_transition_version",
            {},
            phase="plugin_policy",
        )


def _validated_catalog_entry(
    catalog: PluginCatalog,
    manifest: PluginManifest,
    *,
    options: TrustOptions,
    content_digest: str | None = None,
) -> CatalogEntry:
    entry = catalog_entry_for(manifest, content_pinned=content_digest is not None)
    previous = catalog.find(entry.id)
    if previous is not None and previous.kind != entry.kind:
        raise classified(
            ConfigurationError("plugin kind cannot change"), "plugin_policy_489b5d17a7ef", {}, phase="plugin_policy"
        )
    if previous is not None and previous.revoked and not options.restore_trust:
        raise classified(
            ConfigurationError("revoked plugin requires --restore-trust"),
            "plugin_policy_12e008680da7",
            {},
            phase="plugin_policy",
        )
    history = (
        previous.signed_history
        if previous is not None and previous.content_pinned
        else previous.as_json()
        if previous is not None
        else None
    )
    if entry.content_pinned:
        if content_digest != entry.content_digest:
            raise classified(
                ConfigurationError("--content-digest does not match the plugin contents"),
                "plugin_policy_bca8a9d94ae9",
                {},
                phase="plugin_policy",
            )
        return replace(
            entry, signed_history=cast(Mapping[str, Any], freeze_json(history)) if history is not None else None
        )
    if history is None:
        if options.expected_key_id != entry.key_id:
            raise classified(
                ConfigurationError("first signed approval requires --expected-key-id from a trusted source"),
                "plugin_policy_cbc297a4dcf9",
                {},
                phase="plugin_policy",
            )
    else:
        if history["publisher"] != entry.publisher:
            raise classified(
                ConfigurationError("plugin publisher cannot change"),
                "plugin_policy_dc07eef8cf8c",
                {},
                phase="plugin_policy",
            )
        if Version(str(history["version"])) == Version(str(entry.version)) and any(
            history.get(key) != entry.as_json().get(key)
            for key in (
                "manifest_digest",
                "file_tree_sha256",
                "file_tree_sha512",
                "manifest_format",
                "canonicalization",
                "key_id",
            )
        ):
            raise classified(
                ConfigurationError("plugin content cannot change without a version change"),
                "plugin_policy_986c2b74ae0e",
                {},
                phase="plugin_policy",
            )
        highest = str(history["highest_approved_version"])
        if history["key_id"] != entry.key_id or history.get("signature_algorithm") != entry.signature_algorithm:
            assert previous is not None
            _check_signature_transition(previous, entry, options, highest_version=highest)
            if not options.allow_key_change or options.expected_key_id != entry.key_id:
                raise classified(
                    ConfigurationError("key change requires --allow-key-change and --expected-key-id"),
                    "plugin_policy_2ff411e9f4c1",
                    {},
                    phase="plugin_policy",
                )
        if Version(str(entry.version)) < Version(highest) and not options.allow_downgrade:
            raise classified(
                ConfigurationError("downgrade requires --allow-downgrade"),
                "plugin_policy_c480b7d38cf1",
                {},
                phase="plugin_policy",
            )
        entry = replace(entry, highest_approved_version=str(max(Version(highest), Version(str(entry.version)))))
    if options.expected_key_id is not None and options.expected_key_id != entry.key_id:
        raise classified(
            ConfigurationError("--expected-key-id does not match the signing key"),
            "plugin_policy_8dda6ed98be8",
            {},
            phase="plugin_policy",
        )
    return entry


def trust_plugin(
    plugin_root: Path,
    directory: Path,
    *,
    options: TrustOptions | None = None,
    content_digest: str | None = None,
) -> CatalogEntry:
    plugin_root = existing_directory(plugin_root, "plugin root")
    if (
        content_digest is not None
        and options is not None
        and (options.expected_key_id is not None or options.allow_key_change or options.allow_downgrade)
    ):
        raise classified(
            ConfigurationError("content approval cannot authenticate signing-key or version controls"),
            "plugin_policy_71cab07fa9b6",
            {},
            phase="plugin_policy",
        )
    manifest = read_manifest(directory, mode="bypass-signature" if content_digest is not None else "strict")
    if content_digest is None:
        verify_signed_plugin_source(manifest)
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        old = PluginCatalog.load(catalog_path(plugin_root)) if catalog_path(plugin_root).exists() else PluginCatalog(())
        entry = _validated_catalog_entry(
            old,
            manifest,
            options=options or TrustOptions(),
            content_digest=content_digest,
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
                ConfigurationError("plugin ID is not trusted"), "plugin_policy_f42f02cb34b6", {}, phase="plugin_policy"
            )
        entry = replace(existing, revoked=True)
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
    options: TrustOptions,
    allow_unsigned: bool,
    expected_tree: Mapping[str, str],
) -> CatalogEntry | UnapprovedInstall:
    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        current = read_manifest(manifest.directory, mode="bypass-all" if allow_unsigned else "strict")
        if current != manifest or collect_manifest_file_tree(manifest) != expected_tree:
            raise classified(
                PluginError("staged plugin hash changed after verification"),
                "plugin_policy_8f2463376cf7",
                {},
                phase="plugin_policy",
            )
        target = _installed_plugin_target(plugin_root, manifest, source_name)
        old_catalog = (
            PluginCatalog.load(catalog_path(plugin_root)) if catalog_path(plugin_root).exists() else PluginCatalog(())
        )
        entry = None if allow_unsigned else _validated_catalog_entry(old_catalog, manifest, options=options)
        previous = old_catalog.find(manifest.id)
        if previous is not None and previous.kind != manifest.kind:
            raise classified(
                ConfigurationError("plugin kind cannot change"), "plugin_policy_489b5d17a7ef", {}, phase="plugin_policy"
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
        new_catalog = old_catalog if entry is None else old_catalog.replace(entry)
        transaction.publish(target, old_catalog, new_catalog, _write_catalog_unlocked)
        return entry if entry is not None else UnapprovedInstall(manifest.id, manifest.value.get("version"))


def install_plugin(
    plugin_root: Path,
    source: Path,
    *,
    options: TrustOptions | None = None,
    allow_unsigned: bool = False,
) -> CatalogEntry | UnapprovedInstall:
    """Stage, verify, atomically install and trust one absolute source directory."""
    plugin_root = existing_directory(plugin_root, "plugin root")
    if allow_unsigned and options is not None and options != TrustOptions():
        raise classified(
            ConfigurationError("--allow-unsigned cannot be combined with approval controls"),
            "plugin_policy_1be9d9a68f53",
            {},
            phase="plugin_policy",
        )
    source = existing_directory(source, "plugin install source", required=True)
    mode: PluginVerificationMode = "bypass-all" if allow_unsigned else "strict"
    manifest = read_manifest(source, mode=mode)
    # Validate before copy, then validate the staged snapshot to close the copy boundary.
    source_tree = collect_manifest_file_tree(manifest)
    if not allow_unsigned:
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
        if catalog_path(plugin_root).exists():
            PluginCatalog.load(catalog_path(plugin_root))
        transaction = PluginInstallTransaction(plugin_root, plugin_root / parent_name, manifest.id)
    staged = transaction.staged
    primary: BaseException | None = None
    try:
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        staged_manifest = read_manifest(staged, mode=mode)
        if staged_manifest.digest != manifest.digest or collect_manifest_file_tree(staged_manifest) != source_tree:
            raise classified(
                PluginError("staged plugin ID changed"),
                "core_staged_plugin_id_changed_1439f01a",
                {},
                phase="plugin_management",
            )
        if not allow_unsigned:
            verify_signed_plugin_source(staged_manifest)
        return _commit_staged_plugin(
            plugin_root,
            staged_manifest,
            transaction,
            source.name,
            options or TrustOptions(),
            allow_unsigned,
            source_tree,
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


def uninstall_plugin(plugin_root: Path, plugin_id: str, *, forget_trust: bool = False) -> PluginUninstallResult:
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
            if existing is not None and forget_trust:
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
    return PluginUninstallResult(plugin_id, target is not None, existing is not None and forget_trust)
