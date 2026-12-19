from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from image_downloader.security import (
    canonical_jcs,
)


def trust_fixture(root: Path, directory: Path, **kwargs):
    """Approve a fixture's known signer explicitly, using the production trust boundary."""
    from image_downloader.plugins.management import TrustOptions, trust_plugin
    from image_downloader.plugins.plugin_manifest import read_manifest

    return trust_plugin(
        root, directory, options=TrustOptions(expected_key_id=read_manifest(directory).key_id), **kwargs
    )


def install_fixture(root: Path, directory: Path, **kwargs):
    from image_downloader.plugins.management import TrustOptions, install_plugin
    from image_downloader.plugins.plugin_manifest import read_manifest

    return install_plugin(
        root, directory, options=TrustOptions(expected_key_id=read_manifest(directory).key_id), **kwargs
    )


def routed_config(
    value=None, *, ids=("com.example.gallery",), origins=("https://example.test", "https://alternate.test")
):
    """Explicit user routing shared by gallery fixtures, independent of author metadata."""
    from copy import deepcopy

    from image_downloader.configuration.models import AppConfig

    data = deepcopy(value or {})
    data.setdefault("site_plugins", {"order": list(ids)})
    for plugin_id in ids:
        data.setdefault("plugin_settings", {}).setdefault(plugin_id, {}).setdefault(
            "selection", {"origins": list(origins)}
        )
    return AppConfig.model_validate(data)


def resolve_fixture(runtime, *args, **kwargs):
    """Synchronous fixture acquisition; the test owns the returned instance."""
    import asyncio

    return asyncio.run(runtime.acquire_site(*args, **kwargs))


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def make_plugin(
    root: Path,
    *,
    plugin_id: str = "com.example.gallery",
    kind: str = "site_plugin",
    priority: int = 1,
    configured_match: bool = False,
    runnable: bool = False,
    update_provider: bool = False,
    source_override: str | None = None,
) -> Path:
    folder = "site_plugins" if kind == "site_plugin" else "image_processor_plugins"
    directory = root / folder / plugin_id.rsplit(".", 1)[-1]
    directory.mkdir(parents=True)
    source_name = "entry.source"
    source = ("import logging\nfrom image_downloader.models import DownloadManifest\n\n" if runnable else "") + (
        "class Entry:\n"
        "    def validate_config(self, config, app_settings):\n"
        "        if 'author' not in config: raise ValueError('config')\n"
        "        return None\n"
    )
    if kind == "site_plugin":
        match_source = (
            "    def matches(self, url, config, app_settings):\n"
            "        from urllib.parse import urlsplit\n"
            "        host = config.get('alternate_host')\n"
            "        return isinstance(host, str) and bool(host) and urlsplit(url).hostname == host\n"
            if configured_match
            else "    def matches(self, url, config, app_settings): return 'example.test' in url\n"
        )
        inspect_source = (
            "    async def inspect(self, url, context):\n"
            "        logging.getLogger(__name__).warning('plugin-operation-marker')\n"
            "        return DownloadManifest('logged', ())\n"
            if runnable
            else "    async def inspect(self, url, context): raise AssertionError('not used')\n"
        )
        source += (
            match_source
            + inspect_source
            + "    async def create_image_request(self, image, context): raise AssertionError('not used')\n"
            "    async def recover_image_request(self, image, failed, response, context): return None\n"
            "    def auth_flow(self, context): return None\n"
            "    def transform_image(self, artifact, context): return artifact\n"
        )
        if update_provider:
            source += (
                "    async def check_updates(self, url, context):\n"
                "        from datetime import UTC, datetime\n"
                "        from image_downloader import UpdateCandidate, UpdateSnapshot\n"
                "        candidates = tuple(UpdateCandidate('https://example.test/' + name, name, '1') "
                "for name in ('a', 'b'))\n"
                "        return UpdateSnapshot(url, candidates, datetime.now(UTC))\n"
            )
    else:
        source += "    def transform(self, artifact, context): return artifact\n"
    if source_override is not None:
        source = source_override
    author_name = "entry.yaml"
    files = {source_name: source.encode(), author_name: b"config:\n  author: true\n  nested:\n    one: 1\n"}
    for name, content in files.items():
        (directory / name).write_bytes(content)
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    tree = {name: _digest(content) for name, content in files.items()}
    manifest = {
        "schema_version": 1,
        "id": plugin_id,
        "publisher": "com.example",
        "version": "1.0",
        "api_version": "3",
        "kind": kind,
        "capabilities": ["reserved"],
        "match_priority": priority,
        "entry": {"file": source_name, "class": "Entry"},
        "config_file": author_name,
        "public_key": base64.b64encode(public).decode(),
        "key_id": _digest(public),
        "file_tree": tree,
        "file_tree_sha256": _digest(canonical_jcs(tree)),
    }
    wrapper = {"manifest": manifest, "signature": base64.b64encode(private.sign(canonical_jcs(manifest))).decode()}
    (directory / "manifest.json").write_text(json.dumps(wrapper), encoding="utf-8")
    return directory


def make_minimal_plugin(root: Path, *, plugin_id: str = "com.example.minimal") -> Path:
    directory = make_plugin(root, plugin_id=plugin_id)
    (directory / "manifest.json").write_text(
        json.dumps(
            {
                "manifest": {
                    "id": plugin_id,
                    "kind": "site_plugin",
                    "entry": {"file": "entry.source", "class": "Entry"},
                }
            }
        ),
        encoding="utf-8",
    )
    return directory
