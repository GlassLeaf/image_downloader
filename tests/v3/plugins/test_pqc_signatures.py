from __future__ import annotations

import base64
import io
import json
import sys
from hashlib import sha512
from pathlib import Path

import pytest
from cryptography.exceptions import UnsupportedAlgorithm
from support.plugins import install_fixture, make_plugin

from image_downloader.configuration.models import AppConfig
from image_downloader.devtools.cli import main as dev_main
from image_downloader.exceptions import ConfigurationError, PluginError
from image_downloader.plugins import management
from image_downloader.plugins.management import TrustOptions, install_plugin, revoke_plugin, trust_plugin
from image_downloader.plugins.plugin_catalog import PluginCatalog
from image_downloader.plugins.plugin_manifest import read_manifest
from image_downloader.plugins.plugin_signatures import SigningKeys
from image_downloader.plugins.plugin_verification import plugin_content_digest, verify_manifest, verify_plugin_signature
from image_downloader.plugins.runtime import PluginRuntime


@pytest.fixture
def pqc_source(tmp_path):
    module = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.mldsa")
    try:
        module.MLDSA65PrivateKey.generate()
    except UnsupportedAlgorithm:
        pytest.skip("ML-DSA is unavailable in this backend")
    source = make_plugin(tmp_path / "build", runnable=True)
    manifest = read_manifest(source)
    original = json.loads((source / "manifest.json").read_bytes())["manifest"]
    metadata = {
        key: original[key]
        for key in (
            "id",
            "publisher",
            "version",
            "kind",
            "capabilities",
            "entry",
            "config_file",
        )
    }
    (source / "plugin-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    entry = source / manifest.value["entry"]["file"]
    entry.write_bytes(b"from .marker import MARKER\n" + entry.read_bytes() + b"\nEntry.marker = MARKER\n")
    (source / "marker.py").write_bytes(b"MARKER = 'verified-source'\n")
    return source


def _sign(source, monkeypatch, capsys, profile="ml-dsa-65"):
    key_dir = source.parents[1].parent / "keys"
    key = key_dir / "ml.pem"
    options = [
        "sign",
        str(source),
        "--key",
        str(key),
        "--signature-profile",
        profile,
        "--create-key",
        "--passphrase-stdin",
        "--json",
    ]
    if profile != "ml-dsa-65":
        options += ["--component-key", str(key_dir / f"{profile}.pem")]
    monkeypatch.setattr(sys, "stdin", io.StringIO("test passphrase\nclassical test passphrase\n"))
    assert dev_main(options) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["signature_profile"] == profile
    return TrustOptions(expected_key_id=result["key_id"], allow_key_change=True)


def _set_version(source: Path, version: str) -> None:
    metadata = source / "plugin-metadata.json"
    value = json.loads(metadata.read_bytes())
    value["version"] = version
    metadata.write_text(json.dumps(value), encoding="utf-8")


@pytest.mark.parametrize("profile", ["ml-dsa-65", "ml-dsa-65-ed448", "ml-dsa-65-p384"])
def test_sign_install_and_load_verified_sources(pqc_source, tmp_path, monkeypatch, capsys, profile):
    root = tmp_path / "installed"
    legacy = make_plugin(tmp_path / "legacy", plugin_id="com.example.legacy")
    install_fixture(root, legacy)
    assert PluginCatalog.load(root / "catalog.json").schema_version == 1
    first = _sign(pqc_source, monkeypatch, capsys, profile)
    entry = install_plugin(root, pqc_source, options=first)
    assert entry.key_id == first.expected_key_id
    assert entry.file_tree_sha512 is not None
    manifest = read_manifest(pqc_source)
    assert manifest.value["file_tree"]["marker.py"] == sha512((pqc_source / "marker.py").read_bytes()).hexdigest()

    _set_version(pqc_source, "1.1")
    assert _sign(pqc_source, monkeypatch, capsys, profile) == first
    install_plugin(root, pqc_source)
    catalog = PluginCatalog.load(root / "catalog.json")
    assert catalog.schema_version == 2
    assert catalog.find("com.example.legacy").signature_algorithm == "ed25519"
    assert catalog.find(entry.id).required_signature_profile == profile
    runtime = PluginRuntime(AppConfig(), root, mode="strict")
    try:
        runtime.doctor_validate()
        record = runtime.records[entry.id]
        instance = runtime.site_instance(record)
        assert instance.marker == "verified-source"
        assert record.author_defaults["author"] is True
    finally:
        runtime.close()


def test_hybrid_rejects_signature_removal_and_profile_substitution(pqc_source, monkeypatch, capsys):
    _sign(pqc_source, monkeypatch, capsys, "ml-dsa-65-ed448")
    manifest_path = pqc_source / "manifest.json"
    original = manifest_path.read_bytes()
    wrapper = json.loads(original)
    wrapper["signatures"].pop()
    manifest_path.write_text(json.dumps(wrapper), encoding="utf-8")
    with pytest.raises(PluginError, match="signature schema"):
        read_manifest(pqc_source)
    wrapper["profile"] = "ml-dsa-65"
    wrapper["keys"].pop()
    manifest_path.write_text(json.dumps(wrapper), encoding="utf-8")
    with pytest.raises(PluginError, match="signature is invalid"):
        verify_plugin_signature(read_manifest(pqc_source))
    wrapper = json.loads(original)
    signature = base64.b64decode(wrapper["signatures"][1])
    wrapper["signatures"][1] = base64.b64encode(bytes([signature[0] ^ 1]) + signature[1:]).decode()
    manifest_path.write_text(json.dumps(wrapper), encoding="utf-8")
    with pytest.raises(PluginError, match="signature is invalid"):
        verify_plugin_signature(read_manifest(pqc_source))


def test_explicit_ed25519_key_rejects_pqc_manifest(pqc_source, monkeypatch, capsys):
    public_key = read_manifest(pqc_source).public_key
    assert public_key is not None
    _sign(pqc_source, monkeypatch, capsys, "ml-dsa-65-ed448")
    manifest = read_manifest(pqc_source)
    verify_plugin_signature(manifest)
    with pytest.raises(PluginError, match="signature is invalid"):
        verify_plugin_signature(manifest, public_key=public_key)


def test_requires_explicit_recovery_to_remove_a_component(pqc_source, tmp_path, monkeypatch, capsys):
    root = tmp_path / "installed"
    entry = install_plugin(root, pqc_source, options=_sign(pqc_source, monkeypatch, capsys, "ml-dsa-65-ed448"))
    directory = root / "site_plugins" / pqc_source.name
    trust_plugin(root, directory, content_digest=plugin_content_digest(directory))
    _set_version(pqc_source, "2.0")
    new = _sign(pqc_source, monkeypatch, capsys)
    with pytest.raises(ConfigurationError, match="remove a required algorithm"):
        install_plugin(root, pqc_source, options=new)
    catalog = PluginCatalog.load(root / "catalog.json")
    with pytest.raises(PluginError, match="signature profile"):
        verify_manifest(read_manifest(pqc_source), catalog, mode="bypass-catalog")
    revoke_plugin(root, entry.id)
    updated = install_plugin(
        root,
        pqc_source,
        options=TrustOptions(expected_key_id=new.expected_key_id, allow_key_change=True, restore_trust=True),
    )
    assert updated.required_signature_profile == "ml-dsa-65"


def test_failed_first_migration_keeps_legacy_catalog(pqc_source, tmp_path, monkeypatch, capsys):
    root = tmp_path / "installed"
    legacy = make_plugin(tmp_path / "legacy")
    install_fixture(root, legacy)
    before = (root / "catalog.json").read_bytes()
    installed = root / "site_plugins" / legacy.name
    old_manifest = (installed / "manifest.json").read_bytes()
    _set_version(pqc_source, "2.0")
    options = _sign(pqc_source, monkeypatch, capsys)

    def fail_before_catalog_publication(*_):
        raise OSError("catalog publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(management, "_write_catalog_unlocked", fail_before_catalog_publication)
        with pytest.raises(OSError, match="catalog publication failure"):
            install_plugin(root, pqc_source, options=options)
    assert (installed / "manifest.json").read_bytes() == old_manifest
    assert (root / "catalog.json").read_bytes() == before
    install_plugin(root, pqc_source, options=options)
    assert read_manifest(installed).key_id == options.expected_key_id
    assert PluginCatalog.load(root / "catalog.json").schema_version == 2


def test_missing_backend_fails_without_legacy_fallback(pqc_source, monkeypatch, capsys):
    _sign(pqc_source, monkeypatch, capsys)

    def unavailable(*_):
        raise UnsupportedAlgorithm("synthetic failure")

    monkeypatch.setattr(SigningKeys, "verify", unavailable)
    with pytest.raises(PluginError, match="backend does not support"):
        verify_plugin_signature(read_manifest(pqc_source))
