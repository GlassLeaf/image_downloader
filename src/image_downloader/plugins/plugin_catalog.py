"""Trust catalog parsing, locking and atomic persistence."""

from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

from .._diagnostic import classified
from ..exceptions import ConfigurationError, PluginError
from ..storage.interprocess_lock import InterProcessFileLock
from ..storage.path_safety import existing_directory
from .plugin_files import _require_regular, _sha256, canonical_jcs, strict_json_loads
from .plugin_manifest import _ID, _KINDS, _SHA256, _SHA512, CatalogEntry
from .plugin_signatures import SIGNATURE_FORMAT_V2, SigningKeys

_CATALOG_FIELDS = frozenset(("schema_version", "catalog_format", "plugins"))


_CATALOG_ENTRY_FIELDS = frozenset(
    (
        "id",
        "kind",
        "publisher",
        "version",
        "public_key",
        "key_id",
        "manifest_digest",
        "file_tree_sha256",
        "revoked",
        "approval_type",
        "manifest_format",
        "canonicalization",
        "signature_algorithm",
        "highest_approved_version",
    )
)


_CONTENT_PINNED_CATALOG_ENTRY_FIELDS = frozenset(
    (
        "id",
        "kind",
        "manifest_digest",
        "content_digest",
        "revoked",
        "approval_type",
        "manifest_format",
        "canonicalization",
        "signed_history",
    )
)
_CATALOG_ENTRY_FIELDS_V2 = _CATALOG_ENTRY_FIELDS - {"public_key", "file_tree_sha256", "signature_algorithm"} | {
    "keys",
    "file_tree_sha512",
    "signature_profile",
}


def _parse_entry(raw: object, schema_version: int = 1) -> CatalogEntry:
    if not isinstance(raw, dict):
        raise ValueError("entry schema")
    content = raw.get("approval_type") == "content"
    v2 = raw.get("manifest_format") == SIGNATURE_FORMAT_V2
    if v2 and schema_version != 2:
        raise ValueError("signature profile requires catalog schema 2")
    expected = _CATALOG_ENTRY_FIELDS_V2 if v2 else _CATALOG_ENTRY_FIELDS
    if content:
        expected = _CONTENT_PINNED_CATALOG_ENTRY_FIELDS
    if set(raw) != expected or raw["kind"] not in _KINDS or not isinstance(raw["revoked"], bool):
        raise ValueError("entry schema")
    if not isinstance(raw["id"], str) or not _ID.fullmatch(raw["id"]):
        raise ValueError("entry identity")
    form = raw["manifest_format"]
    allowed = {"legacy-relaxed", "jcs-detached"} if content else {"legacy", "jcs-detached"}
    canonicalization = "rfc8785" if v2 or form == "jcs-detached" else "legacy-json-v1"
    if (not v2 and form not in allowed) or raw["canonicalization"] != canonicalization:
        raise ValueError("entry format")
    tree_digest_field = "file_tree_sha512" if v2 else "file_tree_sha256"
    hashes = ("manifest_digest", "content_digest" if content else tree_digest_field)
    pattern = _SHA512 if v2 else _SHA256
    if any(not isinstance(raw[key], str) or not pattern.fullmatch(raw[key]) for key in hashes):
        raise ValueError("entry digest")
    common = {
        "id": raw["id"],
        "kind": raw["kind"],
        "manifest_digest": raw["manifest_digest"],
        "revoked": raw["revoked"],
        "approval_type": raw["approval_type"],
        "manifest_format": form,
        "canonicalization": raw["canonicalization"],
    }
    if content:
        history = raw["signed_history"]
        if history is not None:
            if not isinstance(history, dict) or history.get("approval_type") != "signed":
                raise ValueError("signed history")
            previous = _parse_entry(history, schema_version)
            if (previous.id, previous.kind) != (raw["id"], raw["kind"]):
                raise ValueError("signed history identity")
        return CatalogEntry(
            **common, content_digest=raw["content_digest"], signature_algorithm=None, signed_history=history
        )
    return _parse_signed_entry(raw, common, v2=v2)


def _parse_signed_entry(raw: dict[str, Any], common: dict[str, Any], *, v2: bool) -> CatalogEntry:
    if raw["approval_type"] != "signed" or (not v2 and raw["signature_algorithm"] != "ed25519"):
        raise ValueError("signature algorithm")
    publisher = raw["publisher"]
    if not isinstance(publisher, str) or not _ID.fullmatch(publisher) or not raw["id"].startswith(publisher + "."):
        raise ValueError("publisher")
    if not isinstance(raw["version"], str) or not isinstance(raw["highest_approved_version"], str):
        raise ValueError("version")
    if Version(raw["highest_approved_version"]) < Version(raw["version"]):
        raise ValueError("approval version history")
    if v2:
        keys = SigningKeys.parse(raw["signature_profile"], raw["keys"])
        if keys.fingerprint != raw["key_id"]:
            raise ValueError("key set fingerprint")
        return CatalogEntry(
            **common,
            publisher=publisher,
            version=raw["version"],
            key_id=raw["key_id"],
            file_tree_sha512=raw["file_tree_sha512"],
            signature_algorithm=None,
            highest_approved_version=raw["highest_approved_version"],
            signing_keys=keys,
        )
    public = base64.b64decode(raw["public_key"], validate=True)
    if len(public) != 32 or _sha256(public) != raw["key_id"]:
        raise ValueError("signer")
    return CatalogEntry(
        **common,
        publisher=publisher,
        version=raw["version"],
        public_key=raw["public_key"],
        key_id=raw["key_id"],
        file_tree_sha256=raw["file_tree_sha256"],
        highest_approved_version=raw["highest_approved_version"],
    )


class PluginCatalog:
    def __init__(self, entries: tuple[CatalogEntry, ...], *, schema_version: int = 1) -> None:
        if len({entry.id for entry in entries}) != len(entries):
            raise classified(
                ConfigurationError("plugin catalog contains duplicate IDs"),
                "core_plugin_catalog_contains_duplicate_ids_2a175639",
                {},
                phase="plugin_verification",
            )
        self.entries = entries
        self.schema_version = (
            2
            if any(
                entry.manifest_format == SIGNATURE_FORMAT_V2 or entry.required_signature_profile is not None
                for entry in entries
            )
            else schema_version
        )

    @classmethod
    def load(cls, path: Path) -> PluginCatalog:
        try:
            _require_regular(path, "plugin catalog must be a regular non-link file")
            value = strict_json_loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict) and value.get("catalog_format") is None:
                raise classified(
                    ConfigurationError(
                        "legacy plugin catalog requires manual migration; "
                        "see docs/v3/how-to/plugin-security-migration.md"
                    ),
                    "plugin_policy_030ba08d50a0",
                    {},
                    phase="plugin_policy",
                )
            if (
                not isinstance(value, dict)
                or set(value) != _CATALOG_FIELDS
                or type(value["schema_version"]) is not int
                or value["schema_version"] not in {1, 2}
                or value["catalog_format"] != "trust-pins"
                or not isinstance(value["plugins"], list)
            ):
                raise ValueError("catalog schema/format")
            entries = [_parse_entry(raw, value["schema_version"]) for raw in value["plugins"]]
        except (
            PluginError,
            OSError,
            UnicodeDecodeError,
            TypeError,
            ValueError,
            KeyError,
            json.JSONDecodeError,
            InvalidVersion,
        ) as exc:
            if isinstance(exc, ConfigurationError):
                raise
            raise classified(
                ConfigurationError("plugin catalog is invalid"),
                "core_plugin_catalog_is_invalid_3f3f5f5b",
                {},
                phase="plugin_verification",
            ) from exc
        return cls(tuple(entries), schema_version=value["schema_version"])

    def find(self, plugin_id: str) -> CatalogEntry | None:
        return next((entry for entry in self.entries if entry.id == plugin_id), None)

    def replace(self, entry: CatalogEntry) -> PluginCatalog:
        return PluginCatalog(
            tuple(item for item in self.entries if item.id != entry.id) + (entry,), schema_version=self.schema_version
        )

    def remove(self, plugin_id: str) -> PluginCatalog:
        return PluginCatalog(
            tuple(item for item in self.entries if item.id != plugin_id), schema_version=self.schema_version
        )

    def _serialized(self) -> bytes:
        return canonical_jcs(
            {
                "schema_version": self.schema_version,
                "catalog_format": "trust-pins",
                "plugins": [
                    _parse_entry(entry.as_json(), self.schema_version).as_json()
                    for entry in sorted(self.entries, key=lambda item: item.id)
                ],
            }
        )


def catalog_path(plugin_root: Path) -> Path:
    return plugin_root / "catalog.json"


def _catalog_lock(plugin_root: Path) -> InterProcessFileLock:
    plugin_root = existing_directory(plugin_root, "plugin root")
    plugin_root.mkdir(parents=True, exist_ok=True)
    plugin_root = existing_directory(plugin_root, "plugin root", required=True)
    return InterProcessFileLock(plugin_root / ".catalog.lock")


def _write_catalog_unlocked(plugin_root: Path, catalog: PluginCatalog) -> None:
    plugin_root = existing_directory(plugin_root, "plugin root")
    plugin_root.mkdir(parents=True, exist_ok=True)
    plugin_root = existing_directory(plugin_root, "plugin root", required=True)
    payload = catalog._serialized()
    descriptor, temporary = tempfile.mkstemp(prefix=".catalog-", suffix=".json", dir=plugin_root)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        Path(temporary).replace(catalog_path(plugin_root))
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_catalog(plugin_root: Path, catalog: PluginCatalog) -> None:
    from .install_area import require_recovered_installs

    with _catalog_lock(plugin_root):
        require_recovered_installs(plugin_root)
        _write_catalog_unlocked(plugin_root, catalog)
