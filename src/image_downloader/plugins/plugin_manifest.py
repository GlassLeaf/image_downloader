"""Plugin manifest, signature, and trust-catalog boundaries."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Literal, cast

import yaml
from packaging.version import InvalidVersion, Version

from image_downloader.plugins.plugin_files import (
    FileHash,
    _read_json,
    _require_regular,
    _sha256,
    canonical_jcs,
    canonical_rfc8785,
    hash_file_bytes,
)
from image_downloader.plugins.plugin_signatures import SIGNATURE_FORMAT_V2, SigningKeys

from .._diagnostic import classified
from ..configuration.yaml_input import DuplicateYamlKeyError, safe_load_unique
from ..diagnostics import configuration_error, configuration_source
from ..exceptions import ConfigurationError, PluginError
from ..immutable import freeze_json, thaw_json
from ..storage.path_safety import existing_directory

PluginKind = Literal["site_plugin", "image_processor_plugin"]
PluginConfigOverrides = Mapping[str, Mapping[str, Any]]
PluginDownloadPolicyOverrides = Mapping[str, Mapping[str, Any]]
PluginAuthAccessOverrides = Mapping[str, Mapping[str, Any]]
PluginVerificationMode = Literal[
    "strict",
    "bypass-all",
    "bypass-catalog",
    "bypass-signature",
]
PluginVerificationOverride = Literal["strict", "bypass-all", "bypass-catalog", "bypass-signature"]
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
_SHA512 = re.compile(r"[0-9a-f]{128}$")
_MANIFEST_FIELDS_V2 = (_MANIFEST_FIELDS - {"match_priority", "public_key", "key_id", "file_tree_sha256"}) | {
    "file_tree_sha512"
}


def effective_verification_mode(
    configured: PluginVerificationMode,
    override: PluginVerificationOverride | None = None,
) -> PluginVerificationMode:
    """Resolve persisted verification policy and one-shot CLI override."""
    selected = override if override is not None else configured
    if selected not in {"strict", "bypass-all", "bypass-catalog", "bypass-signature"}:
        raise classified(
            ConfigurationError("unsupported plugin verification mode; see docs/v3/how-to/plugin-security-migration.md"),
            "plugin_policy_72f8778ede50",
            {},
            phase="plugin_policy",
        )
    return selected


def _relative_path(value: object, *, suffix: str | None = None) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise classified(
            PluginError("manifest path is invalid"),
            "core_manifest_path_is_invalid_ac7a3378",
            {},
            phase="plugin_management",
        )
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or PureWindowsPath(value).drive
        or ":" in value
        or "\x00" in value
        or any(part in {"", ".", ".."} or part != part.rstrip(" .") for part in value.split("/"))
    ):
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
    signature_format: str = "legacy"
    signer: Mapping[str, str] | None = None
    signing_keys: SigningKeys | None = None
    signatures: tuple[bytes, ...] = ()

    @property
    def public_key(self) -> str | None:
        return self.signer["public_key"] if self.signer else self.value.get("public_key")

    @property
    def key_id(self) -> str | None:
        if self.signing_keys is not None:
            return self.signing_keys.fingerprint
        return self.signer["key_id"] if self.signer else self.value.get("key_id")

    @property
    def canonicalization(self) -> str:
        return "rfc8785" if self.signature_format in {"jcs-detached", SIGNATURE_FORMAT_V2} else "legacy-json-v1"

    @property
    def hash_algorithm(self) -> FileHash:
        return "sha512" if self.signature_format == SIGNATURE_FORMAT_V2 else "sha256"

    @property
    def tree_digest(self) -> object:
        return self.value.get(f"file_tree_{self.hash_algorithm}")

    @property
    def content_pin_format(self) -> str:
        return "legacy-relaxed" if self.signature_format == "legacy" else self.signature_format

    def canonical(self, value: object) -> bytes:
        return canonical_rfc8785(value) if self.canonicalization == "rfc8785" else canonical_jcs(value)

    def signing_bytes(self) -> bytes:
        if self.signing_keys is not None:
            return self.signing_keys.signing_bytes(self.value)
        if self.signature_format != "jcs-detached":
            return canonical_jcs(self.value)
        return detached_signing_bytes(self.value, self.signer)

    @property
    def id(self) -> str:
        return str(self.value["id"])

    @property
    def kind(self) -> PluginKind:
        return cast(PluginKind, self.value["kind"])


def detached_signing_bytes(manifest: object, signer: object) -> bytes:
    return b"image-downloader/plugin-manifest/jcs-detached\0" + canonical_rfc8785(
        {"signature_format": "jcs-detached", "manifest": manifest, "signer": signer}
    )


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    id: str
    kind: PluginKind
    manifest_digest: str
    revoked: bool = False
    publisher: str | None = None
    version: str | None = None
    public_key: str | None = None
    key_id: str | None = None
    file_tree_sha256: str | None = None
    content_digest: str | None = None
    approval_type: str = "signed"
    manifest_format: str = "legacy"
    canonicalization: str = "legacy-json-v1"
    signature_algorithm: str | None = "ed25519"
    highest_approved_version: str | None = None
    signed_history: Mapping[str, Any] | None = None
    signing_keys: SigningKeys | None = None
    file_tree_sha512: str | None = None

    def __post_init__(self) -> None:
        if self.signed_history is not None:
            object.__setattr__(self, "signed_history", freeze_json(self.signed_history))

    @property
    def content_pinned(self) -> bool:
        return self.content_digest is not None

    @property
    def required_signature_profile(self) -> str | None:
        if self.signing_keys is not None:
            return self.signing_keys.profile
        if self.signed_history is not None:
            return self.signed_history.get("signature_profile")
        return None

    def as_json(self) -> dict[str, object]:
        common: dict[str, object] = {
            "id": self.id,
            "kind": self.kind,
            "manifest_digest": self.manifest_digest,
            "revoked": self.revoked,
            "approval_type": self.approval_type,
            "manifest_format": self.manifest_format,
            "canonicalization": self.canonicalization,
        }
        if self.content_pinned:
            return {
                **common,
                "content_digest": self.content_digest,
                "signed_history": thaw_json(self.signed_history),
            }
        if self.signing_keys is not None:
            return {
                **common,
                "publisher": self.publisher,
                "version": self.version,
                "keys": self.signing_keys.as_json(),
                "key_id": self.key_id,
                "file_tree_sha512": self.file_tree_sha512,
                "signature_profile": self.signing_keys.profile,
                "highest_approved_version": self.highest_approved_version or self.version,
            }
        return {
            **common,
            "publisher": self.publisher,
            "version": self.version,
            "public_key": self.public_key,
            "key_id": self.key_id,
            "file_tree_sha256": self.file_tree_sha256,
            "signature_algorithm": self.signature_algorithm,
            "highest_approved_version": self.highest_approved_version or self.version,
        }


def _manifest_file_tree(
    manifest: dict[str, Any],
    entry: dict[str, Any],
    canonical: Callable[[object], bytes] = canonical_jcs,
    *,
    algorithm: FileHash = "sha256",
) -> dict[str, str]:
    config_file = _relative_path(manifest["config_file"], suffix=".yaml")
    pattern = _SHA512 if algorithm == "sha512" else _SHA256
    tree_digest = manifest[f"file_tree_{algorithm}"]
    if not isinstance(manifest["file_tree"], dict) or not pattern.fullmatch(str(tree_digest)):
        raise classified(
            PluginError("manifest file tree is invalid"),
            "core_manifest_file_tree_is_invalid_0633082d",
            {},
            phase="plugin_management",
        )
    tree: dict[str, str] = {}
    for name, digest in manifest["file_tree"].items():
        key = _relative_path(name)
        if not pattern.fullmatch(str(digest)):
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
    if hash_file_bytes(canonical(tree), algorithm) != tree_digest:
        raise classified(
            PluginError("manifest file tree digest is invalid"),
            "core_manifest_file_tree_digest_is_invalid_d7ae374b",
            {},
            phase="plugin_management",
        )
    return tree


def _validate_manifest_fields(
    manifest: dict[str, Any],
    canonical: Callable[[object], bytes],
    *,
    schema: int = 1,
    algorithm: FileHash = "sha256",
) -> None:
    if (
        set(manifest) != (_MANIFEST_FIELDS if schema == 1 else _MANIFEST_FIELDS_V2)
        or type(manifest.get("schema_version")) is not int
        or manifest.get("schema_version") != schema
        or manifest.get("api_version") != "3"
        or not isinstance(manifest.get("version"), str)
    ):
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
        or not isinstance(kind, str)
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
        or type(manifest.get("match_priority", 0)) is not int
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
    _manifest_file_tree(manifest, entry, canonical, algorithm=algorithm)


def _validate_manifest(
    value: object,
    directory: Path,
    *,
    canonical: Callable[[object], bytes] = canonical_jcs,
) -> PluginManifest:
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
    _validate_manifest_fields(manifest, canonical)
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
    if (
        manifest.get("api_version", "3") != "3"
        or type(manifest.get("schema_version", 1)) is not int
        or manifest.get("schema_version", 1) != 1
    ):
        raise classified(
            PluginError("manifest schema/API is unsupported"), "plugin_policy_3e92a1f8ad7e", {}, phase="plugin_policy"
        )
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
    return mode in {"bypass-all", "bypass-signature"}


def _validate_detached(value: dict[str, Any], directory: Path) -> PluginManifest:
    if set(value) != {"signature_format", "manifest", "signatures"} or value["signature_format"] != "jcs-detached":
        raise classified(
            PluginError("unsupported or mixed manifest signature format"),
            "plugin_policy_8fe33637b542",
            {},
            phase="plugin_policy",
        )
    manifest, signatures = value["manifest"], value["signatures"]
    fields = _MANIFEST_FIELDS - {"match_priority", "public_key", "key_id"}
    if not isinstance(manifest, dict) or set(manifest) != fields:
        raise classified(
            PluginError("detached manifest schema is invalid"), "plugin_policy_eee5018ee92b", {}, phase="plugin_policy"
        )
    if not isinstance(signatures, list) or len(signatures) > 1:
        raise classified(
            PluginError("detached manifest must contain zero or one signature"),
            "plugin_policy_cb9c72c72f23",
            {},
            phase="plugin_policy",
        )
    signer, signature = None, None
    if signatures:
        item = signatures[0]
        if not isinstance(item, dict) or set(item) != {"algorithm", "key_id", "public_key", "signature"}:
            raise classified(
                PluginError("detached signature schema is invalid"),
                "plugin_policy_bf7959c1997e",
                {},
                phase="plugin_policy",
            )
        if item["algorithm"] != "ed25519":
            raise classified(
                PluginError("unsupported plugin signature algorithm"),
                "plugin_policy_2fbfce0058ef",
                {},
                phase="plugin_policy",
            )
        signer = {key: item[key] for key in ("algorithm", "key_id", "public_key")}
        signature = item["signature"]
    # Reuse identity, path, version and tree validation without altering signed bytes.
    public = signer["public_key"] if signer else base64.b64encode(bytes(32)).decode("ascii")
    key_id = signer["key_id"] if signer else _sha256(bytes(32))
    validation = {**manifest, "match_priority": 0, "public_key": public, "key_id": key_id}
    placeholder = signature if signature is not None else base64.b64encode(bytes(64)).decode("ascii")
    _validate_manifest({"manifest": validation, "signature": placeholder}, directory, canonical=canonical_rfc8785)
    return PluginManifest(
        cast(Mapping[str, Any], freeze_json(manifest)),
        signature,
        _sha256(canonical_rfc8785(manifest)),
        directory,
        "jcs-detached",
        cast(Mapping[str, str], freeze_json(signer)) if signer is not None else None,
    )


def _validate_detached_v2(value: dict[str, Any], directory: Path) -> PluginManifest:
    if set(value) != {"signature_format", "profile", "manifest", "keys", "signatures"} or not isinstance(
        value["manifest"], dict
    ):
        raise classified(
            PluginError("detached manifest schema is invalid"), "plugin_policy_eee5018ee92b", {}, phase="plugin_policy"
        )
    manifest = value["manifest"]
    try:
        signing_keys = SigningKeys.parse(value["profile"], value["keys"])
        signatures = signing_keys.parse_signatures(value["signatures"])
        _validate_manifest_fields(manifest, canonical_rfc8785, schema=2, algorithm="sha512")
        digest = hash_file_bytes(signing_keys.signing_bytes(manifest), "sha512")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise classified(
            PluginError("detached signature schema is invalid"),
            "plugin_policy_bf7959c1997e",
            {},
            phase="plugin_policy",
        ) from exc
    return PluginManifest(
        cast(Mapping[str, Any], freeze_json(manifest)),
        None,
        digest,
        directory,
        SIGNATURE_FORMAT_V2,
        signing_keys=signing_keys,
        signatures=signatures,
    )


def read_manifest(directory: Path, *, mode: PluginVerificationMode = "strict") -> PluginManifest:
    try:
        directory = existing_directory(directory, "plugin directory", required=True)
    except ConfigurationError as exc:
        raise PluginError(str(exc)) from exc
    value = _read_json(directory / "manifest.json")
    if isinstance(value, dict) and ("signature_format" in value or "signatures" in value):
        if value.get("signature_format") == SIGNATURE_FORMAT_V2:
            return _validate_detached_v2(value, directory)
        return _validate_detached(value, directory)
    return (
        _validate_relaxed_manifest(value, directory)
        if _relaxed_manifest_mode(mode)
        else _validate_manifest(value, directory)
    )


def author_settings(
    manifest: PluginManifest,
    *,
    source_hashes: Mapping[str, str] | None = None,
) -> Mapping[str, Any]:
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
        from .source_loader import _SourceContext

        source = _SourceContext(manifest.directory, source_hashes, manifest.hash_algorithm).read_source(path)
        value = safe_load_unique(source.decode("utf-8"))
    except DuplicateYamlKeyError as exc:
        raise configuration_error(
            "plugin author YAML contains a duplicate explicit key",
            "configuration_duplicate_key",
            source=configuration_source(path, "plugin_author"),
            line=exc.problem_mark.line + 1,
            column=exc.problem_mark.column + 1,
        ) from exc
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
