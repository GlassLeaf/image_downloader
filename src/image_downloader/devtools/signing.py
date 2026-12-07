"""Create local signing keys and sign version 3 plugin packages."""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeVar, cast

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed448
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from image_downloader.credentials.vault_files import restrict
from image_downloader.plugins.plugin_files import (
    _require_regular,
    canonical_rfc8785,
    hash_file_bytes,
    strict_json_loads,
)
from image_downloader.plugins.plugin_manifest import _validate_manifest_fields, detached_signing_bytes
from image_downloader.plugins.plugin_signatures import SIGNATURE_FORMAT_V2, SIGNATURE_PROFILES, SigningKeys
from image_downloader.plugins.plugin_verification import collect_plugin_file_tree
from image_downloader.storage.filesystem import FileSystem
from image_downloader.storage.path_safety import existing_directory


def canonical_json(value: object) -> bytes:
    return canonical_rfc8785(value)


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _passphrase(*, stdin: bool, confirm: bool) -> bytes:
    if stdin:
        phrase = sys.stdin.readline(4097).rstrip("\r\n").encode("utf-8")
        if len(phrase) > 4096:
            raise ValueError("key passphrase is too long")
    else:
        if not sys.stdin.isatty():
            raise ValueError("key passphrase requires a terminal or --passphrase-stdin")
        phrase = getpass.getpass("Signing key passphrase: ").encode("utf-8")
        if confirm and phrase != getpass.getpass("Confirm passphrase: ").encode("utf-8"):
            raise ValueError("key passphrases do not match")
    if not phrase:
        raise ValueError("key passphrase must not be empty")
    return phrase


def load_key(
    path: Path,
    create: bool,
    *,
    password: bytes | None = None,
    passphrase_stdin: bool = False,
) -> Ed25519PrivateKey:
    return _load_private_key(
        path,
        create,
        lambda value: isinstance(value, Ed25519PrivateKey),
        Ed25519PrivateKey.generate,
        "Ed25519",
        password=password,
        passphrase_stdin=passphrase_stdin,
    )


class _SerializableKey(Protocol):
    def private_bytes(
        self,
        encoding: serialization.Encoding,
        format: serialization.PrivateFormat,
        encryption_algorithm: serialization.KeySerializationEncryption,
        /,
    ) -> bytes: ...


_Key = TypeVar("_Key", bound=_SerializableKey)


def _load_private_key(
    path: Path,
    create: bool,
    matches_key: Callable[[object], bool],
    generate: Callable[[], _Key],
    algorithm: str,
    *,
    password: bytes | None = None,
    passphrase_stdin: bool,
) -> _Key:
    existing_directory(path.parent, "signing key directory")
    if path.exists():
        _require_regular(path, "signing key must be a regular non-link file")
        data = path.read_bytes()
        encrypted = b"ENCRYPTED PRIVATE KEY" in data
        if encrypted and password is None:
            password = _passphrase(stdin=passphrase_stdin, confirm=False)
        value = serialization.load_pem_private_key(data, password=password if encrypted else None)
        if not matches_key(value):
            raise ValueError(f"signing key is not an {algorithm} private key")
        return cast(_Key, value)
    if not create:
        raise FileNotFoundError(f"signing key does not exist: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_directory(path.parent, "signing key directory", required=True)
    password = password or _passphrase(stdin=passphrase_stdin, confirm=True)
    key = generate()
    data = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(password),
    )
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            restrict(path, directory=False)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return key


def file_tree(directory: Path) -> dict[str, str]:
    return collect_plugin_file_tree(directory)


def _read_metadata(directory: Path) -> dict[str, object]:
    metadata_path = directory / "plugin-metadata.json"
    metadata = strict_json_loads(metadata_path.read_text(encoding="utf-8"))
    expected = {"id", "publisher", "version", "kind", "capabilities", "entry", "config_file"}
    if not isinstance(metadata, dict) or set(metadata) not in (expected, expected | {"match_priority"}):
        raise ValueError(f"invalid plugin metadata: {metadata_path}")
    metadata.pop("match_priority", None)
    return metadata


def sign(directory: Path, key: Ed25519PrivateKey) -> None:
    metadata = _read_metadata(directory)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    tree = file_tree(directory)
    manifest = {
        "schema_version": 1,
        **metadata,
        "api_version": "3",
        "file_tree": tree,
        "file_tree_sha256": sha256(canonical_json(tree)),
    }
    signer = {"algorithm": "ed25519", "public_key": base64.b64encode(public).decode("ascii"), "key_id": sha256(public)}
    signature = base64.b64encode(key.sign(detached_signing_bytes(manifest, signer))).decode("ascii")
    wrapper = {
        "signature_format": "jcs-detached",
        "manifest": manifest,
        "signatures": [{**signer, "signature": signature}],
    }
    (directory / "manifest.json").write_text(json.dumps(wrapper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _component_signer(
    algorithm: str, path: Path, create: bool, passphrase_stdin: bool
) -> tuple[str, Callable[[bytes], bytes]]:
    if algorithm == "ml-dsa-65":
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

        ml_key = _load_private_key(
            path,
            create,
            lambda value: isinstance(value, MLDSA65PrivateKey),
            MLDSA65PrivateKey.generate,
            "ML-DSA-65",
            passphrase_stdin=passphrase_stdin,
        )
        return _encode(ml_key.public_key().public_bytes_raw()), ml_key.sign
    if algorithm == "ed448":
        ed_key = _load_private_key(
            path,
            create,
            lambda value: isinstance(value, ed448.Ed448PrivateKey),
            ed448.Ed448PrivateKey.generate,
            "Ed448",
            passphrase_stdin=passphrase_stdin,
        )
        return _encode(ed_key.public_key().public_bytes_raw()), ed_key.sign
    if algorithm != "ecdsa-p384-sha384":
        raise ValueError("unsupported signature algorithm")
    ec_key = _load_private_key(
        path,
        create,
        lambda value: isinstance(value, ec.EllipticCurvePrivateKey),
        lambda: ec.generate_private_key(ec.SECP384R1()),
        "ECDSA",
        passphrase_stdin=passphrase_stdin,
    )
    if not isinstance(ec_key.curve, ec.SECP384R1):
        raise ValueError("signing key must use the P-384 curve")
    public = ec_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _encode(public), lambda data: ec_key.sign(data, ec.ECDSA(hashes.SHA384()))


def _sign_v2(directory: Path, keys: SigningKeys, signers: tuple[Callable[[bytes], bytes], ...]) -> None:
    tree = collect_plugin_file_tree(directory, algorithm="sha512")
    manifest = {
        "schema_version": 2,
        **_read_metadata(directory),
        "api_version": "3",
        "file_tree": tree,
        "file_tree_sha512": hash_file_bytes(canonical_json(tree), "sha512"),
    }
    _validate_manifest_fields(manifest, canonical_rfc8785, schema=2, algorithm="sha512")
    data = keys.signing_bytes(manifest)
    wrapper = {
        "signature_format": SIGNATURE_FORMAT_V2,
        "profile": keys.profile,
        "manifest": manifest,
        "keys": keys.as_json(),
        "signatures": [_encode(signer(data)) for signer in signers],
    }
    output = json.dumps(wrapper, ensure_ascii=False, indent=2) + "\n"
    FileSystem(directory).write_bytes_atomic("manifest.json", output.encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--create-key", action="store_true")
    parser.add_argument("--passphrase-stdin", action="store_true")
    parser.add_argument("--signature-profile", default="ed25519", choices=("ed25519", *SIGNATURE_PROFILES))
    parser.add_argument("--component-key", type=Path, action="append", default=[])
    parser.add_argument("plugin_directories", type=Path, nargs="+")
    args = parser.parse_args()
    keys = sign_packages(args.plugin_directories, args)
    for directory in args.plugin_directories:
        print(f"signed {directory.resolve()}")
    if keys is not None:
        print(f"{keys.profile} {keys.fingerprint}")


def sign_packages(directories: list[Path], args: argparse.Namespace) -> SigningKeys | None:
    directories = [directory.resolve() for directory in directories]
    paths = [args.key, *args.component_key]
    resolved = [path.resolve() for path in paths]
    if any(path.is_relative_to(directory) for path in resolved for directory in directories):
        raise ValueError("signing key must be outside the plugin source tree")
    if args.signature_profile == "ed25519":
        if args.component_key:
            raise ValueError("Ed25519 requires exactly one key")
        key = load_key(args.key.absolute(), args.create_key, passphrase_stdin=args.passphrase_stdin)
        for directory in directories:
            sign(directory, key)
        return None
    algorithms = SIGNATURE_PROFILES.get(args.signature_profile)
    if algorithms is None:
        raise ValueError("unsupported plugin signature profile")
    if len(paths) != len(algorithms) or len(set(resolved)) != len(paths):
        raise ValueError("signature profile requires one distinct key file per algorithm")
    try:
        components = tuple(
            _component_signer(algorithm, path.absolute(), args.create_key, args.passphrase_stdin)
            for algorithm, path in zip(algorithms, paths, strict=True)
        )
        keys = SigningKeys(args.signature_profile, tuple(public for public, _ in components))
        for directory in directories:
            _sign_v2(directory, keys, tuple(signer for _, signer in components))
    except (ImportError, UnsupportedAlgorithm) as exc:
        raise ValueError("signature profile requires the pqc extra and an ML-DSA-capable backend") from exc
    return keys


if __name__ == "__main__":
    main()
