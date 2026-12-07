"""Plugin tree, signature and configured trust-policy verification."""

from __future__ import annotations

import base64
import os
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .._diagnostic import classified
from ..exceptions import PluginError
from .plugin_catalog import PluginCatalog
from .plugin_files import FileHash, _is_link, _require_regular, hash_file_bytes
from .plugin_manifest import CatalogEntry, PluginManifest, PluginVerificationMode, read_manifest


def collect_plugin_file_tree(directory: Path, *, algorithm: FileHash = "sha256") -> dict[str, str]:
    """Collect exactly the files covered by a signed plugin manifest."""
    tree: dict[str, str] = {}
    for current, dirs, files in os.walk(directory, topdown=True, followlinks=False):
        current_path = Path(current)
        if _is_link(current_path):
            raise classified(
                PluginError("plugin tree contains a link or reparse point"),
                "core_plugin_tree_contains_a_link_or_reparse_point_92bdfe50",
                {},
                phase="plugin_verification",
            )
        for name in dirs:
            candidate = current_path / name
            if _is_link(candidate):
                raise classified(
                    PluginError("plugin tree contains a link or reparse point"),
                    "core_plugin_tree_contains_a_link_or_reparse_point_92bdfe50",
                    {},
                    phase="plugin_verification",
                )
        for name in files:
            candidate = current_path / name
            if _is_link(candidate):
                raise classified(
                    PluginError("plugin tree contains a link or reparse point"),
                    "core_plugin_tree_contains_a_link_or_reparse_point_92bdfe50",
                    {},
                    phase="plugin_verification",
                )
            _require_regular(candidate, "plugin tree contains a non-regular file")
            relative = candidate.relative_to(directory).as_posix()
            if relative == "manifest.json" or (
                "__pycache__" in PurePosixPath(relative).parts and relative.endswith(".pyc")
            ):
                continue
            tree[relative] = hash_file_bytes(candidate.read_bytes(), algorithm)
    return dict(sorted(tree.items()))


def verify_plugin_tree(manifest: PluginManifest) -> None:
    """Verify the declared tree and its aggregate digest against local files."""
    _verified_plugin_tree(manifest)


def collect_manifest_file_tree(manifest: PluginManifest) -> dict[str, str]:
    if manifest.hash_algorithm == "sha512":
        return collect_plugin_file_tree(manifest.directory, algorithm="sha512")
    return collect_plugin_file_tree(manifest.directory)


def _verified_plugin_tree(manifest: PluginManifest) -> dict[str, str]:
    """Return the exact tree accepted by the declared content hashes."""
    actual = collect_manifest_file_tree(manifest)
    declared_tree = manifest.value.get("file_tree")
    declared_digest = manifest.tree_digest
    if not isinstance(declared_tree, Mapping) or not isinstance(declared_digest, str):
        raise classified(
            PluginError("manifest file tree is invalid"),
            "core_manifest_file_tree_is_invalid_0633082d",
            {},
            phase="plugin_verification",
        )
    expected = {str(key): str(value) for key, value in declared_tree.items()}
    if actual != expected or hash_file_bytes(manifest.canonical(actual), manifest.hash_algorithm) != declared_digest:
        raise classified(
            PluginError("plugin file tree hash does not match"),
            "core_plugin_file_tree_hash_does_not_match_362fbba0",
            {},
            phase="plugin_verification",
        )
    return actual


def plugin_content_digest(directory: Path) -> str:
    """Return the content pin for the locally measured file tree."""
    return _content_digest(read_manifest(directory, mode="bypass-signature"))


def _content_digest(manifest: PluginManifest) -> str:
    return hash_file_bytes(manifest.canonical(collect_manifest_file_tree(manifest)), manifest.hash_algorithm)


def verify_plugin_signature(manifest: PluginManifest, *, public_key: str | None = None) -> None:
    """Verify the declared keys, or an explicitly pinned Ed25519 key."""
    try:
        if manifest.signing_keys is not None:
            if public_key is not None:
                raise ValueError("an Ed25519 key cannot verify a version 2 manifest")
            manifest.signing_keys.verify(manifest.signing_bytes(), manifest.signatures)
            return
        if manifest.signature is None:
            raise classified(ValueError("signature missing"), "core_constraint_9cc5adc21818", phase="plugins")
        key = public_key or manifest.public_key
        if not isinstance(key, str):
            raise classified(ValueError("public key missing"), "core_constraint_2800f062bc5f", phase="plugins")
        public = base64.b64decode(key, validate=True)
        Ed25519PublicKey.from_public_bytes(public).verify(
            base64.b64decode(manifest.signature, validate=True), manifest.signing_bytes()
        )
    except (ImportError, UnsupportedAlgorithm) as exc:
        raise classified(
            PluginError("plugin signature backend does not support the required algorithm"),
            "plugin_policy_signature_backend_unsupported",
            {},
            phase="plugin_verification",
        ) from exc
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise classified(
            PluginError("plugin signature is invalid"),
            "core_plugin_signature_is_invalid_39b67050",
            {},
            phase="plugin_verification",
        ) from exc


def verify_signed_plugin_source(manifest: PluginManifest) -> None:
    """Apply the complete source validation shared by trust and install."""
    verify_plugin_tree(manifest)
    verify_plugin_signature(manifest)


def _catalog_pin_matches(manifest: PluginManifest, entry: CatalogEntry) -> bool:
    signer_matches = (
        entry.signing_keys == manifest.signing_keys and entry.file_tree_sha512 == manifest.tree_digest
        if manifest.signing_keys is not None
        else entry.signing_keys is None
        and entry.public_key == manifest.public_key
        and entry.signature_algorithm == "ed25519"
        and entry.file_tree_sha256 == manifest.tree_digest
    )
    return (
        not entry.content_pinned
        and entry.kind == manifest.kind
        and entry.publisher == manifest.value.get("publisher")
        and entry.version == manifest.value.get("version")
        and signer_matches
        and entry.key_id == manifest.key_id
        and entry.manifest_format == manifest.signature_format
        and entry.canonicalization == manifest.canonicalization
        and entry.manifest_digest == manifest.digest
    )


def verify_manifest(
    manifest: PluginManifest,
    catalog: PluginCatalog | None,
    *,
    mode: PluginVerificationMode,
) -> CatalogEntry | None:
    """Validate one manifest under the selected CLI/runtime policy."""
    entry, _ = _verify_manifest_with_tree(manifest, catalog, mode=mode)
    return entry


def _verify_manifest_with_tree(
    manifest: PluginManifest,
    catalog: PluginCatalog | None,
    *,
    mode: PluginVerificationMode,
) -> tuple[CatalogEntry | None, dict[str, str] | None]:
    """Keep the very same tree used to accept a signature or content pin."""
    if mode == "bypass-all":
        collect_plugin_file_tree(manifest.directory)
        return None, None
    if mode not in {"strict", "bypass-catalog", "bypass-signature"}:
        raise classified(
            PluginError("unsupported plugin verification mode"), "plugin_policy_ec4402d52663", {}, phase="plugin_policy"
        )
    entry = catalog.find(manifest.id) if catalog is not None else None
    if entry is not None and entry.revoked:
        raise classified(PluginError("plugin is revoked"), "plugin_policy_f02a00b3f721", {}, phase="plugin_policy")
    actual: dict[str, str] | None = None
    if mode == "bypass-catalog":
        required = entry.required_signature_profile if entry is not None else None
        if required is not None and (manifest.signing_keys is None or manifest.signing_keys.profile != required):
            raise classified(
                PluginError("plugin signature profile does not match the approved policy"),
                "plugin_policy_signature_profile_mismatch",
                {},
                phase="plugin_verification",
            )
        actual = _verified_plugin_tree(manifest)
        verify_plugin_signature(manifest)
        return None, actual
    if mode == "strict":
        actual = _verified_plugin_tree(manifest)
    if catalog is None:
        raise classified(
            PluginError("plugin catalog is unavailable"),
            "core_plugin_catalog_is_unavailable_b71a3c5b",
            {},
            phase="plugin_verification",
        )
    entry = catalog.find(manifest.id)
    if entry is None or entry.revoked:
        raise classified(
            PluginError("plugin is not trusted"), "core_plugin_is_not_trusted_745e2159", {}, phase="plugin_verification"
        )
    if mode == "bypass-signature":
        if entry.content_pinned:
            actual = collect_manifest_file_tree(manifest)
            matches = (
                entry.kind == manifest.kind
                and entry.manifest_digest == manifest.digest
                and entry.manifest_format == manifest.content_pin_format
                and entry.canonicalization == manifest.canonicalization
                and entry.content_digest == hash_file_bytes(manifest.canonical(actual), manifest.hash_algorithm)
            )
        else:
            matches = _catalog_pin_matches(manifest, entry)
            if matches:
                actual = _verified_plugin_tree(manifest)
        if not matches:
            raise classified(
                PluginError("plugin catalog pin does not match manifest"),
                "core_plugin_catalog_pin_does_not_match_manifest_cfa38f30",
                {},
                phase="plugin_verification",
            )
        return entry, actual
    if not _catalog_pin_matches(manifest, entry):
        raise classified(
            PluginError("plugin catalog pin does not match manifest"),
            "core_plugin_catalog_pin_does_not_match_manifest_cfa38f30",
            {},
            phase="plugin_verification",
        )
    verify_plugin_signature(manifest, public_key=entry.public_key)
    return entry, actual
