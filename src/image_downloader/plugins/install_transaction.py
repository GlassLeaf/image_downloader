"""Keep an old plugin until publication or rollback has been verified."""

from __future__ import annotations

import base64
import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from .._diagnostic import classified, notice, relate
from ..exceptions import ConfigurationError
from ..storage.filesystem import FileSystem
from ..storage.path_safety import existing_directory
from .install_area import INSTALL_AREA, install_area, transaction_records
from .plugin_catalog import PluginCatalog, catalog_path
from .plugin_files import hash_file_bytes
from .plugin_manifest import read_manifest
from .plugin_verification import _content_digest


def warn_install_cleanup() -> None:
    try:
        sys.stderr.write("warning: plugin install data retained; inspect the install transaction before cleanup\n")
    except BaseException:
        pass


def _same_catalog(left: PluginCatalog, right: PluginCatalog) -> bool:
    return left.schema_version == right.schema_version and {e.id: e for e in left.entries} == {
        e.id: e for e in right.entries
    }


def _installation_digest(directory: Path) -> str:
    manifest = read_manifest(directory, mode="bypass-signature")
    content_digest = _content_digest(manifest)
    if manifest.signing_keys is None:
        return content_digest
    identity = {
        "content_digest": content_digest,
        "manifest_digest": manifest.digest,
        "signatures": [base64.b64encode(signature).decode("ascii") for signature in manifest.signatures],
    }
    return hash_file_bytes(manifest.canonical(identity), manifest.hash_algorithm)


class PluginInstallTransaction:
    def __init__(self, plugin_root: Path, parent: Path, plugin_id: str) -> None:
        parent = existing_directory(parent, "plugin install target directory")
        parent.mkdir(parents=True, exist_ok=True)
        area = install_area(parent, create=True)
        assert area is not None
        self.plugin_root = plugin_root
        self.root = area / uuid4().hex
        self.root.mkdir()
        self.filesystem = FileSystem(self.root)
        self.staged, self.backup = self.root / "candidate", self.root / ".previous"
        self.finished = False
        self.phase = "prepared"
        self.new_digest: str | None = None
        self.old_digest: str | None = None
        self.before: bytes | None = None
        self.record: dict[str, Any] = {
            "schema_version": 1,
            "transaction_id": self.root.name,
            "plugin_id": plugin_id,
            "target_name": None,
            "new_content_digest": None,
            "old_content_digest": None,
            "old_catalog_present": False,
        }
        self._phase("prepared")

    def _phase(self, phase: str) -> None:
        self.phase = phase
        self.record["phase"] = phase
        self.filesystem.write_bytes_atomic(Path("transaction.json"), json.dumps(self.record).encode())

    def _prepare(self, target: Path, new: PluginCatalog) -> None:
        self.new_digest = _installation_digest(self.staged)
        self.old_digest = _installation_digest(target) if target.exists() else None
        catalog = catalog_path(self.plugin_root)
        if catalog.exists():
            filesystem = FileSystem(self.plugin_root)
            self.before = filesystem.read_bytes_bounded(Path("catalog.json"), catalog.stat().st_size)
            self.filesystem.write_bytes_atomic(Path("catalog.before.json"), self.before)
        self.record.update(
            target_name=target.name,
            new_content_digest=self.new_digest,
            old_content_digest=self.old_digest,
            old_catalog_present=self.before is not None,
        )
        self.filesystem.write_bytes_atomic(Path("catalog.expected.json"), new._serialized())
        self._phase("publishing")

    def _committed(self, target: Path, catalog: PluginCatalog) -> bool:
        return (
            target.exists()
            and _installation_digest(target) == self.new_digest
            and _same_catalog(PluginCatalog.load(catalog_path(self.plugin_root)), catalog)
        )

    def _restore_plugin(self, target: Path) -> None:
        if target.exists():
            current = _installation_digest(target)
            if self.old_digest is not None and current == self.old_digest and not self.backup.exists():
                return
            if current != self.new_digest or self.staged.exists():
                raise classified(
                    ConfigurationError("plugin install target changed during rollback"),
                    "core_plugin_install_target_changed_during_rollback_76773ba6",
                    {},
                    phase="plugin_management",
                )
            target.replace(self.staged)
        if self.old_digest is not None:
            if not self.backup.exists() or _installation_digest(self.backup) != self.old_digest:
                raise classified(
                    ConfigurationError("plugin install backup cannot be verified"),
                    "core_plugin_install_backup_cannot_be_verified_6b1d81e0",
                    {},
                    phase="plugin_management",
                )
            self.backup.replace(target)
            if _installation_digest(target) != self.old_digest:
                raise classified(
                    ConfigurationError("plugin rollback could not be verified"),
                    "core_plugin_rollback_could_not_be_verified_b5608480",
                    {},
                    phase="plugin_management",
                )

    def _restore_catalog(self, old: PluginCatalog, new: PluginCatalog) -> None:
        path = catalog_path(self.plugin_root)
        if not path.exists():
            if self.before is not None:
                raise classified(
                    ConfigurationError("plugin catalog disappeared during rollback"),
                    "core_plugin_catalog_disappeared_during_rollback_5bf4e0e1",
                    {},
                    phase="plugin_management",
                )
            return
        current = PluginCatalog.load(path)
        if _same_catalog(current, old):
            return
        if not _same_catalog(current, new):
            raise classified(
                ConfigurationError("plugin catalog changed during rollback"),
                "core_plugin_catalog_changed_during_rollback_1977ade5",
                {},
                phase="plugin_management",
            )
        if self.before is None:
            path.unlink()
        else:
            FileSystem(self.plugin_root).write_bytes_atomic(Path("catalog.json"), self.before)

    def _recover(
        self, target: Path, old: PluginCatalog, new: PluginCatalog, primary: BaseException | None = None
    ) -> bool:
        try:
            if self._committed(target, new):
                self.finished = True
                self._phase("committed")
                return True
        except BaseException as error:
            if primary is not None:
                relate(primary, error, "recovery")
            notice(error, "plugin_install")
            # Unknown state must never authorize removal of the backup.
            if self.finished:
                warn_install_cleanup()
                return True
        try:
            self._restore_plugin(target)
            self._restore_catalog(old, new)
            self._phase("rolled_back")
            self.finished = True
        except BaseException as error:
            if primary is not None:
                relate(primary, error, "recovery")
            notice(error, "plugin_install")
            try:
                self._phase("recovery_required")
            except BaseException:
                pass
            warn_install_cleanup()
        return False

    def publish(
        self,
        target: Path,
        old: PluginCatalog,
        new: PluginCatalog,
        write_catalog: Callable[[Path, PluginCatalog], None],
    ) -> None:
        self._prepare(target, new)
        try:
            if self.old_digest is not None:
                target.replace(self.backup)
            self.staged.replace(target)
            write_catalog(self.plugin_root, new)
            if not self._committed(target, new):
                raise classified(
                    ConfigurationError("plugin install publication could not be verified"),
                    "core_plugin_install_publication_could_not_be_verified_73ab997e",
                    {},
                    phase="plugin_management",
                )
            self._phase("committed")
            self.finished = True
        except BaseException as primary:
            committed = self._recover(target, old, new, primary)
            if not committed or not isinstance(primary, Exception):
                raise
            notice(primary, "plugin_install")

    def close(self, *, primary: BaseException | None = None) -> None:
        if not self.finished and self.phase != "prepared":
            return
        try:
            area = install_area(self.root.parent.parent)
            if area is None or area.name != INSTALL_AREA or self.root.parent != area:
                raise classified(
                    ConfigurationError("plugin install transaction ownership changed"),
                    "core_plugin_install_transaction_ownership_changed_9d8d5b1c",
                    {},
                    phase="plugin_management",
                )
            transaction_records(area)
            existing_directory(self.root, "plugin install transaction", required=True)
            value = json.loads(self.filesystem.read_text(Path("transaction.json")))
            if value.get("transaction_id") != self.root.name or value.get("plugin_id") != self.record["plugin_id"]:
                raise classified(
                    ConfigurationError("plugin install transaction ownership changed"),
                    "core_plugin_install_transaction_ownership_changed_9d8d5b1c",
                    {},
                    phase="plugin_management",
                )
            expected = {"transaction.json", "catalog.before.json", "catalog.expected.json", "candidate", ".previous"}
            if any(path.name not in expected for path in self.root.iterdir()):
                raise classified(
                    ConfigurationError("plugin install transaction contains unknown data"),
                    "core_plugin_install_transaction_contains_unknown_data_71af5180",
                    {},
                    phase="plugin_management",
                )
            # The checked absolute root is one owned transaction under the reserved area.
            shutil.rmtree(self.root)
        except BaseException as exc:
            if primary is not None:
                relate(primary, exc)
            notice(exc, "plugin_install")
            warn_install_cleanup()
            if primary is None and not isinstance(exc, Exception):
                raise
