"""Create a local Ed25519 key when requested and sign v3 site plugin units."""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from image_downloader.credentials.vault_files import restrict
from image_downloader.plugins.plugin_files import _require_regular, canonical_rfc8785, strict_json_loads
from image_downloader.plugins.plugin_manifest import detached_signing_bytes
from image_downloader.plugins.plugin_verification import collect_plugin_file_tree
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
    existing_directory(path.parent, "signing key directory")
    if path.exists():
        _require_regular(path, "signing key must be a regular non-link file")
        data = path.read_bytes()
        encrypted = b"ENCRYPTED PRIVATE KEY" in data
        if encrypted and password is None:
            password = _passphrase(stdin=passphrase_stdin, confirm=False)
        value = serialization.load_pem_private_key(data, password=password if encrypted else None)
        if not isinstance(value, Ed25519PrivateKey):
            raise ValueError("signing key is not an Ed25519 private key")
        return value
    if not create:
        raise FileNotFoundError(f"signing key does not exist: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_directory(path.parent, "signing key directory", required=True)
    password = password or _passphrase(stdin=passphrase_stdin, confirm=True)
    key = Ed25519PrivateKey.generate()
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


def sign(directory: Path, key: Ed25519PrivateKey) -> None:
    metadata_path = directory / "plugin-metadata.json"
    metadata = strict_json_loads(metadata_path.read_text(encoding="utf-8"))
    expected = {"id", "publisher", "version", "kind", "capabilities", "entry", "config_file"}
    if not isinstance(metadata, dict) or set(metadata) not in (expected, expected | {"match_priority"}):
        raise ValueError(f"invalid plugin metadata: {metadata_path}")
    metadata.pop("match_priority", None)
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--create-key", action="store_true")
    parser.add_argument("--passphrase-stdin", action="store_true")
    parser.add_argument("plugin_directories", type=Path, nargs="+")
    args = parser.parse_args()
    if any(args.key.absolute().is_relative_to(directory.resolve()) for directory in args.plugin_directories):
        raise ValueError("signing key must be outside the plugin source tree")
    key = load_key(args.key.absolute(), args.create_key, passphrase_stdin=args.passphrase_stdin)
    for directory in args.plugin_directories:
        sign(directory.resolve(), key)
        print(f"signed {directory.resolve()}")


if __name__ == "__main__":
    main()
