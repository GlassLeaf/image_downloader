"""Plugin manifest, signature, and trust-catalog boundaries."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast

import yaml
from packaging.version import InvalidVersion, Version

from image_downloader.plugins.plugin_files import _read_json, _require_regular, _sha256, canonical_jcs

from .._diagnostic import classified
from ..exceptions import ConfigurationError, PluginError
from ..immutable import freeze_json
from ..storage.path_safety import existing_directory

PluginKind = Literal["site_plugin", "image_processor_plugin"]
PluginConfigOverrides = Mapping[str, Mapping[str, Any]]
PluginDownloadPolicyOverrides = Mapping[str, Mapping[str, Any]]
PluginAuthAccessOverrides = Mapping[str, Mapping[str, Any]]
PluginVerificationMode = Literal[
    "strict",
    "warn",
    "off",
    "bypass-all",
    "bypass-catalog",
    "bypass-signature",
]
PluginVerificationOverride = Literal["bypass-all", "bypass-catalog", "bypass-signature"]
_KINDS: frozenset[str] = frozenset(("site_plugin", "image_processor_plugin"))
_MANIFEST_FIELDS = frozenset(
    (
        "schema_version",
        "id",
        "publisher",
        "version",
        "api_version",
        "kind",
        "capabilities",
        "match_priority",
        "entry",
        "config_file",
        "public_key",
        "key_id",
        "file_tree",
        "file_tree_sha256",
    )
)
_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_SHA256 = re.compile(r"[0-9a-f]{64}$")


def effective_verification_mode(
    configured: Literal["strict", "warn", "off"],
    override: PluginVerificationOverride | None = None,
) -> PluginVerificationMode:
    """Resolve persisted verification policy and one-shot CLI override."""
    if override is not None:
        return override
    # ``off`` is intentionally the broad, explicitly configured escape hatch.
    return "bypass-all" if configured == "off" else configured


def _relative_path(value: object, *, suffix: str | None = None) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise classified(
            PluginError("manifest path is invalid"),
            "core_manifest_path_is_invalid_ac7a3378",
            {},
            phase="plugin_management",
        )
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise classified(
            PluginError("manifest path escapes plugin directory"),
            "core_manifest_path_escapes_plugin_directory_333d7331",
            {},
            phase="plugin_management",
        )
    if suffix and not value.endswith(suffix):
        raise classified(
            PluginError(f"manifest path must end in {suffix}"),
            "core_manifest_path_must_end_in_db2fa350",
            {},
            phase="plugin_management",
        )
    return value


@dataclass(frozen=True, slots=True)
class PluginManifest:
    value: Mapping[str, Any]
    signature: str | None
    digest: str
    directory: Path

    @property
    def id(self) -> str:
        return str(self.value["id"])

    @property
    def kind(self) -> PluginKind:
        return cast(PluginKind, self.value["kind"])


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    id: str
    kind: PluginKind
    manifest_digest: str
    selection_priority: int
    revoked: bool
    publisher: str | None = None
    version: str | None = None
    public_key: str | None = None
    key_id: str | None = None
    file_tree_sha256: str | None = None
    content_digest: str | None = None

    @property
    def content_pinned(self) -> bool:
        return self.content_digest is not None

    def as_json(self) -> dict[str, object]:
        if self.content_pinned:
            return {
                "id": self.id,
                "kind": self.kind,
                "manifest_digest": self.manifest_digest,
                "content_digest": self.content_digest,
                "selection_priority": self.selection_priority,
                "revoked": self.revoked,
            }
        return {
            "id": self.id,
            "kind": self.kind,
            "publisher": self.publisher,
            "version": self.version,
            "public_key": self.public_key,
            "key_id": self.key_id,
            "manifest_digest": self.manifest_digest,
            "file_tree_sha256": self.file_tree_sha256,
            "selection_priority": self.selection_priority,
            "revoked": self.revoked,
        }


def _manifest_file_tree(manifest: dict[str, Any], entry: dict[str, Any]) -> dict[str, str]:
    config_file = _relative_path(manifest["config_file"], suffix=".yaml")
    if not isinstance(manifest["file_tree"], dict) or not _SHA256.fullmatch(str(manifest["file_tree_sha256"])):
        raise classified(
            PluginError("manifest file tree is invalid"),
            "core_manifest_file_tree_is_invalid_0633082d",
            {},
            phase="plugin_management",
        )
    tree: dict[str, str] = {}
    for name, digest in manifest["file_tree"].items():
        key = _relative_path(name)
        if not _SHA256.fullmatch(str(digest)):
            raise classified(
                PluginError("manifest file tree hash is invalid"),
                "core_manifest_file_tree_hash_is_invalid_13746988",
                {},
                phase="plugin_management",
            )
        tree[key] = str(digest)
    if entry["file"] not in tree or config_file not in tree:
        raise classified(
            PluginError("entry and author config must be included in file tree"),
            "core_entry_and_author_config_must_be_included_in_file_tree_3a321998",
            {},
            phase="plugin_management",
        )
    if _sha256(canonical_jcs(tree)) != manifest["file_tree_sha256"]:
        raise classified(
            PluginError("manifest file tree digest is invalid"),
            "core_manifest_file_tree_digest_is_invalid_d7ae374b",
            {},
            phase="plugin_management",
        )
    return tree


def _validate_manifest(value: object, directory: Path) -> PluginManifest:
    if (
        not isinstance(value, dict)
        or set(value) != {"manifest", "signature"}
        or not isinstance(value["manifest"], dict)
        or not isinstance(value["signature"], str)
    ):
        raise classified(
            PluginError("manifest wrapper is invalid"),
            "core_manifest_wrapper_is_invalid_78f45bc9",
            {},
            phase="plugin_management",
        )
    manifest = value["manifest"]
    if set(manifest) != _MANIFEST_FIELDS or manifest.get("schema_version") != 1 or manifest.get("api_version") != "3":
        raise classified(
            PluginError("manifest schema/API is unsupported"),
            "core_manifest_schema_api_is_unsupported_67a94b48",
            {},
            phase="plugin_management",
        )
    plugin_id, publisher, kind = manifest["id"], manifest["publisher"], manifest["kind"]
    if (
        not isinstance(plugin_id, str)
        or not isinstance(publisher, str)
        or not _ID.fullmatch(plugin_id)
        or not _ID.fullmatch(publisher)
        or not plugin_id.startswith(publisher + ".")
        or kind not in _KINDS
    ):
        raise classified(
            PluginError("manifest identity is invalid"),
            "core_manifest_identity_is_invalid_385af5df",
            {},
            phase="plugin_management",
        )
    try:
        Version(str(manifest["version"]))
    except InvalidVersion as exc:
        raise classified(
            PluginError("manifest version is not PEP 440"),
            "core_manifest_version_is_not_pep_440_f5c87286",
            {},
            phase="plugin_management",
        ) from exc
    if (
        not isinstance(manifest["capabilities"], list)
        or any(not isinstance(item, str) for item in manifest["capabilities"])
        or type(manifest["match_priority"]) is not int
    ):
        raise classified(
            PluginError("manifest capabilities or priority is invalid"),
            "core_manifest_capabilities_or_priority_is_invalid_419856f0",
            {},
            phase="plugin_management",
        )
    entry = manifest["entry"]
    if (
        not isinstance(entry, dict)
        or set(entry) != {"file", "class"}
        or not isinstance(entry.get("class"), str)
        or not entry["class"]
    ):
        raise classified(
            PluginError("manifest entry is invalid"),
            "core_manifest_entry_is_invalid_b92bbf92",
            {},
            phase="plugin_management",
        )
    _relative_path(entry["file"])
    _manifest_file_tree(manifest, entry)
    try:
        public = base64.b64decode(str(manifest["public_key"]), validate=True)
    except (TypeError, ValueError) as exc:
        raise classified(
            PluginError("manifest public key is invalid"),
            "core_manifest_public_key_is_invalid_e9c69a99",
            {},
            phase="plugin_management",
        ) from exc
    if len(public) != 32 or _sha256(public) != manifest["key_id"] or not _SHA256.fullmatch(str(manifest["key_id"])):
        raise classified(
            PluginError("manifest key ID is invalid"),
            "core_manifest_key_id_is_invalid_14fb688d",
            {},
            phase="plugin_management",
        )
    try:
        signature = base64.b64decode(value["signature"], validate=True)
    except (TypeError, ValueError) as exc:
        raise classified(
            PluginError("manifest signature is invalid"),
            "core_manifest_signature_is_invalid_f0eef7bb",
            {},
            phase="plugin_management",
        ) from exc
    if len(signature) != 64:
        raise classified(
            PluginError("manifest signature is invalid"),
            "core_manifest_signature_is_invalid_f0eef7bb",
            {},
            phase="plugin_management",
        )
    return PluginManifest(
        cast(Mapping[str, Any], freeze_json(manifest)),
        value["signature"],
        _sha256(canonical_jcs(manifest)),
        directory,
    )


def _validate_relaxed_manifest(value: object, directory: Path) -> PluginManifest:
    """Read the minimum safe wrapper used by explicit bypass modes.

    Relaxed manifests are still data, not executable metadata: identity, entry
    path containment, and every on-disk file check remain enforced elsewhere.
    """
    if (
        not isinstance(value, dict)
        or "manifest" not in value
        or not set(value).issubset({"manifest", "signature"})
        or not isinstance(value["manifest"], dict)
    ):
        raise classified(
            PluginError("manifest wrapper is invalid"),
            "core_manifest_wrapper_is_invalid_78f45bc9",
            {},
            phase="plugin_management",
        )
    signature = value.get("signature")
    if signature is not None and not isinstance(signature, str):
        raise classified(
            PluginError("manifest signature is invalid"),
            "core_manifest_signature_is_invalid_f0eef7bb",
            {},
            phase="plugin_management",
        )
    manifest = dict(value["manifest"])
    plugin_id, kind = manifest.get("id"), manifest.get("kind")
    if not isinstance(plugin_id, str) or not _ID.fullmatch(plugin_id) or kind not in _KINDS:
        raise classified(
            PluginError("manifest identity is invalid"),
            "core_manifest_identity_is_invalid_385af5df",
            {},
            phase="plugin_management",
        )
    entry = manifest.get("entry")
    if (
        not isinstance(entry, dict)
        or set(entry) != {"file", "class"}
        or not isinstance(entry.get("class"), str)
        or not entry["class"]
    ):
        raise classified(
            PluginError("manifest entry is invalid"),
            "core_manifest_entry_is_invalid_b92bbf92",
            {},
            phase="plugin_management",
        )
    _relative_path(entry["file"])
    if "match_priority" not in manifest:
        manifest["match_priority"] = 0
    elif type(manifest["match_priority"]) is not int:
        raise classified(
            PluginError("manifest capabilities or priority is invalid"),
            "core_manifest_capabilities_or_priority_is_invalid_419856f0",
            {},
            phase="plugin_management",
        )
    if "config_file" in manifest:
        _relative_path(manifest["config_file"], suffix=".yaml")
    return PluginManifest(
        cast(Mapping[str, Any], freeze_json(manifest)),
        signature,
        _sha256(canonical_jcs(manifest)),
        directory,
    )


def _relaxed_manifest_mode(mode: PluginVerificationMode) -> bool:
    return mode in {"off", "bypass-all", "bypass-signature"}


def read_manifest(directory: Path, *, mode: PluginVerificationMode = "strict") -> PluginManifest:
    try:
        directory = existing_directory(directory, "plugin directory", required=True)
    except ConfigurationError as exc:
        raise PluginError(str(exc)) from exc
    value = _read_json(directory / "manifest.json")
    return (
        _validate_relaxed_manifest(value, directory)
        if _relaxed_manifest_mode(mode)
        else _validate_manifest(value, directory)
    )


def author_settings(manifest: PluginManifest, *, read_yaml: Callable[[Path], Any] | None = None) -> Mapping[str, Any]:
    config_file = manifest.value.get("config_file")
    if config_file is None:
        return cast(Mapping[str, Any], freeze_json({"config": {}}))
    if not isinstance(config_file, str):
        raise classified(
            PluginError("plugin author config must be a regular non-link file"),
            "core_plugin_author_config_must_be_a_regular_non_link_file_3d6c4126",
            {},
            phase="plugin_management",
        )
    path = manifest.directory / config_file
    _require_regular(path, "plugin author config must be a regular non-link file")
    try:
        value = read_yaml(path) if read_yaml is not None else yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise classified(
            PluginError("plugin author YAML is invalid"),
            "core_plugin_author_yaml_is_invalid_537de6f5",
            {},
            phase="plugin_management",
        ) from exc
    if (
        not isinstance(value, dict)
        or not {"config"} <= set(value) <= {"config", "authentication", "endpoints"}
        or any(not isinstance(item, dict) for item in value.values())
    ):
        raise classified(
            PluginError("plugin author YAML must contain config and optional authentication/endpoints mappings"),
            "core_plugin_author_yaml_must_contain_config_and_optional_aut_01a6b27a",
            {},
            phase="plugin_management",
        )
    return cast(Mapping[str, Any], freeze_json(value))


def author_config(manifest: PluginManifest) -> Mapping[str, Any]:
    return cast(Mapping[str, Any], author_settings(manifest)["config"])
