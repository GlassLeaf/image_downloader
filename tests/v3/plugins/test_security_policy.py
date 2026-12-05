"""Explicit routing, detached signatures, approval transitions and manual migration."""

from __future__ import annotations

import asyncio
import json
import shutil
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from support.plugins import make_minimal_plugin, make_plugin

from image_downloader.configuration.documents import validate_app_document
from image_downloader.configuration.models import AppConfig
from image_downloader.devtools.signing import load_key, sign
from image_downloader.exceptions import ConfigurationError, PluginError
from image_downloader.plugins.builtin import GenericHtmlPlugin
from image_downloader.plugins.management import (
    TrustOptions,
    catalog_entry_for,
    install_plugin,
    revoke_plugin,
    trust_plugin,
    uninstall_plugin,
)
from image_downloader.plugins.plugin_catalog import PluginCatalog
from image_downloader.plugins.plugin_files import canonical_jcs, canonical_rfc8785
from image_downloader.plugins.plugin_invoker import PluginInvoker
from image_downloader.plugins.plugin_manifest import read_manifest
from image_downloader.plugins.plugin_verification import (
    plugin_content_digest,
    verify_manifest,
    verify_signed_plugin_source,
)
from image_downloader.plugins.runtime import PluginRuntime
from image_downloader.plugins.selection import plan_selection


def config(*ids, origins=("https://example.test",)):
    return AppConfig.model_validate(
        {
            "site_plugins": {"order": list(ids)},
            "plugin_settings": {plugin_id: {"selection": {"origins": origins}} for plugin_id in ids},
        }
    )


def approve(root, directory):
    return trust_plugin(root, directory, options=TrustOptions(expected_key_id=read_manifest(directory).key_id))


async def acquire_and_release(runtime, url="https://example.test/", **kwargs):
    record, instance = await runtime.acquire_site(url, fallback_enabled=True, **kwargs)
    try:
        return record.id
    finally:
        try:
            await PluginInvoker(record.id).cleanup_after_use(instance)
        finally:
            runtime.release(record)


def test_configuration_requires_explicit_review_without_changing_version():
    with pytest.raises(ConfigurationError, match="plugin-security-migration"):
        validate_app_document({"config_version": 2}, main=True, role="app")
    assert validate_app_document(
        {"config_version": 2, "site_plugins": {"order": []}},
        main=True,
        role="app",
    )["site_plugins"] == {"order": []}
    for mode in ("warn", "off"):
        with pytest.raises(ValueError):
            AppConfig.model_validate({"security": {"plugin_verification": mode}})
    for mode in ("strict", "bypass-catalog", "bypass-signature", "bypass-all"):
        assert (
            AppConfig.model_validate({"security": {"plugin_verification": mode}}).security.plugin_verification == mode
        )


def test_origin_rules_and_order_are_pure_user_configuration(tmp_path):
    first, second = "com.example.first", "com.example.second"
    settings = config(first, second, origins=("https://*.example.com",))
    assert plan_selection(settings, "https://a.example.com/path", fallback_enabled=True).plugin_id == first
    for url in ("https://example.com", "https://a.b.example.com", "http://a.example.com", "https://a.example.com:444"):
        assert plan_selection(settings, url, fallback_enabled=True).plugin_id == "core.generic-html"
    grouped = AppConfig.model_validate(
        {
            "site_plugins": {"order": [first]},
            "plugin_settings": {
                first: {
                    "host_groups": {"input": ["xn--bcher-kva.example"]},
                    "selection": {"origins": ["https://${host_groups.input}"]},
                }
            },
        }
    )
    assert plan_selection(grouped, "https://bücher.example:443/p", fallback_enabled=False).plugin_id == first
    for reference in ("${config.host}", "${operation.origin}"):
        with pytest.raises(ValueError):
            config(first, origins=(reference,))
    with pytest.raises(ValueError):
        AppConfig.model_validate({"site_plugins": {"order": [first]}})


def test_priority_cannot_override_order_and_only_selected_code_runs(tmp_path):
    root = tmp_path / "plugins"
    first = make_plugin(root, plugin_id="com.example.first", priority=-100)
    second = make_plugin(root, plugin_id="com.example.second", priority=99999)
    marker = tmp_path / "unselected-ran"
    entry = second / "entry.source"
    entry.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n" + entry.read_text(), encoding="utf-8")
    runtime = PluginRuntime(config("com.example.first", "com.example.second"), root, mode="bypass-all")
    runtime.register_builtin(GenericHtmlPlugin)
    try:
        runtime.prepare()
        assert not marker.exists()
        assert asyncio.run(acquire_and_release(runtime)) == read_manifest(first).id
        assert not marker.exists()
        assert not runtime._active
    finally:
        runtime.close()


def test_missing_or_nonmatching_selected_plugin_never_falls_through(tmp_path):
    root = tmp_path / "plugins"
    make_plugin(root, plugin_id="com.example.second")
    runtime = PluginRuntime(config("com.example.first", "com.example.second"), root, mode="bypass-all")
    runtime.register_builtin(GenericHtmlPlugin)
    try:
        with pytest.raises(ConfigurationError):
            asyncio.run(acquire_and_release(runtime))
    finally:
        runtime.close()
    directory = make_plugin(root, plugin_id="com.example.first")
    marker = tmp_path / "cleanup"
    source = directory / "entry.source"
    source.write_text(
        source.read_text().replace("return 'example.test' in url", "return False")
        + f"\n    async def cleanup_after_use(self):\n        open({str(marker)!r}, 'a').write('x')\n"
    )
    runtime = PluginRuntime(config("com.example.first", "com.example.second"), root, mode="bypass-all")
    runtime.register_builtin(GenericHtmlPlugin)
    try:
        with pytest.raises(PluginError, match="no fallback"):
            asyncio.run(acquire_and_release(runtime))
        assert marker.read_text() == "x"
        assert not runtime._active
        assert asyncio.run(acquire_and_release(runtime, force_plugin=True, plugin_id="com.example.first"))
        with pytest.raises(PluginError, match="outside"):
            asyncio.run(
                acquire_and_release(runtime, "https://other.test/", force_plugin=True, plugin_id="com.example.first")
            )
    finally:
        runtime.close()


@pytest.mark.parametrize("mode", ["strict", "bypass-catalog", "bypass-signature", "bypass-all"])
def test_revocation_boundary_is_independent_of_positive_pin_bypass(tmp_path, mode):
    directory = make_plugin(tmp_path)
    pin = approve(tmp_path, directory)
    catalog = PluginCatalog((replace(pin, revoked=True),))
    manifest = read_manifest(directory)
    if mode == "bypass-all":
        verify_manifest(manifest, catalog, mode=mode)
    else:
        with pytest.raises(PluginError, match="revoked"):
            verify_manifest(manifest, catalog, mode=mode)


def test_approval_changes_require_runtime_recreation(tmp_path):
    directory = make_plugin(tmp_path)
    approve(tmp_path, directory)
    runtime = PluginRuntime(config("com.example.gallery"), tmp_path, mode="strict")
    try:
        assert asyncio.run(acquire_and_release(runtime)) == "com.example.gallery"
        revoke_plugin(tmp_path, "com.example.gallery")
        with pytest.raises(PluginError, match="approval changed"):
            asyncio.run(acquire_and_release(runtime))
    finally:
        runtime.close()


def test_unsigned_install_never_grants_trust_and_content_pin_is_not_strict(tmp_path):
    source = make_minimal_plugin(tmp_path / "source")
    root = tmp_path / "installed"
    result = install_plugin(root, source, allow_unsigned=True)
    assert result.as_json()["approved"] is False
    assert PluginCatalog.load(root / "catalog.json").entries == ()
    installed = root / "site_plugins" / source.name
    pin = trust_plugin(root, installed, content_digest=plugin_content_digest(installed))
    assert pin.content_pinned and pin.signed_history is None
    manifest = read_manifest(installed, mode="bypass-signature")
    verify_manifest(manifest, PluginCatalog((pin,)), mode="bypass-signature")
    with pytest.raises(PluginError):
        verify_manifest(manifest, PluginCatalog((pin,)), mode="strict")


def test_trust_controls_and_history_survive_content_approval_and_uninstall(tmp_path):
    source = make_plugin(tmp_path / "source")
    root = tmp_path / "installed"
    with pytest.raises(ConfigurationError, match="expected-key-id"):
        install_plugin(root, source)
    original = install_plugin(root, source, options=TrustOptions(expected_key_id=read_manifest(source).key_id))
    installed = root / "site_plugins" / source.name
    revoke_plugin(root, original.id)
    with pytest.raises(ConfigurationError, match="restore-trust"):
        trust_plugin(root, installed)
    trust_plugin(root, installed, options=TrustOptions(restore_trust=True))
    content = trust_plugin(root, installed, content_digest=plugin_content_digest(installed))
    assert content.signed_history["highest_approved_version"] == "1.0"
    uninstall_plugin(root, original.id)
    preserved = PluginCatalog.load(root / "catalog.json").find(original.id)
    assert preserved.signed_history["key_id"] == original.key_id
    uninstall_plugin(root, original.id, forget_trust=True)
    assert PluginCatalog.load(root / "catalog.json").entries == ()


def test_detached_roundtrip_rejects_algorithm_substitution_and_format_confusion(tmp_path):
    directory = make_plugin(tmp_path)
    legacy = read_manifest(directory)
    assert legacy.signature_format == "legacy"
    metadata = {
        key: value
        for key, value in json.loads((directory / "manifest.json").read_text())["manifest"].items()
        if key
        in {
            "id",
            "publisher",
            "version",
            "kind",
            "capabilities",
            "entry",
            "config_file",
        }
    }
    metadata["version"] = "2.0"
    (directory / "plugin-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    sign(directory, Ed25519PrivateKey.generate())
    manifest = read_manifest(directory)
    assert manifest.signature_format == "jcs-detached"
    assert manifest.value["schema_version"] == 1 and manifest.value["api_version"] == "3"
    assert "match_priority" not in manifest.value and "public_key" not in manifest.value
    verify_signed_plugin_source(manifest)
    wrapper = json.loads((directory / "manifest.json").read_text())
    wrapper["signatures"][0]["algorithm"] = "unknown"
    (directory / "manifest.json").write_text(json.dumps(wrapper))
    with pytest.raises(PluginError, match="algorithm"):
        read_manifest(directory, mode="bypass-all")
    wrapper["signature"] = ""
    (directory / "manifest.json").write_text(json.dumps(wrapper))
    with pytest.raises(PluginError, match="mixed"):
        read_manifest(directory)
    assert canonical_jcs({"\ue000": 1, "😀": 2}) != canonical_rfc8785({"\ue000": 1, "😀": 2})


def test_new_keys_are_encrypted_and_existing_keys_are_not_rewritten(tmp_path):
    path = tmp_path / "publisher.pem"
    key = load_key(path, True, password=b"test passphrase")
    before = path.read_bytes()
    assert b"ENCRYPTED PRIVATE KEY" in before
    assert load_key(path, False, password=b"test passphrase").public_key() == key.public_key()
    assert path.read_bytes() == before
    with pytest.raises(ValueError):
        load_key(path, False, password=b"wrong password")


def test_manual_catalog_update_preserves_legacy_pins_and_old_environment(tmp_path):
    old = tmp_path / "old"
    source = make_plugin(old)
    pin = catalog_entry_for(read_manifest(source))
    legacy_fields = {
        "id",
        "kind",
        "publisher",
        "version",
        "public_key",
        "key_id",
        "manifest_digest",
        "file_tree_sha256",
        "revoked",
    }
    legacy_entry = {key: value for key, value in pin.as_json().items() if key in legacy_fields}
    legacy_entry["selection_priority"] = 100
    original = json.dumps({"schema_version": 1, "plugins": [legacy_entry]}).encode()
    (old / "catalog.json").write_bytes(original)
    with pytest.raises(ConfigurationError, match="manual migration"):
        PluginCatalog.load(old / "catalog.json")
    new = tmp_path / "new"
    shutil.copytree(old, new)
    # These are the literal editor operations documented for the user, not a migration API.
    entry = json.loads((new / "catalog.json").read_text())["plugins"][0]
    del entry["selection_priority"]
    entry.update(
        approval_type="signed",
        manifest_format="legacy",
        canonicalization="legacy-json-v1",
        signature_algorithm="ed25519",
        highest_approved_version=entry["version"],
    )
    (new / "catalog.json").write_text(
        json.dumps({"schema_version": 1, "catalog_format": "trust-pins", "plugins": [entry]})
    )
    runtime = PluginRuntime(config(pin.id), new, mode="strict")
    try:
        assert asyncio.run(acquire_and_release(runtime)) == pin.id
        assert runtime.catalog.find(pin.id).manifest_digest == pin.manifest_digest
    finally:
        runtime.close()
    assert (old / "catalog.json").read_bytes() == original
    assert (new / "site_plugins" / source.name / "manifest.json").read_bytes() == (
        source / "manifest.json"
    ).read_bytes()


def test_duplicate_json_keys_do_not_get_reinterpreted(tmp_path):
    directory = make_plugin(tmp_path)
    path = directory / "manifest.json"
    path.write_text('{"manifest": {}, "manifest": {}, "signature": ""}')
    with pytest.raises(PluginError, match="JSON"):
        read_manifest(directory)
    catalog = tmp_path / "catalog.json"
    catalog.write_text('{"schema_version":1,"catalog_format":"trust-pins","plugins":[],"plugins":[]}')
    with pytest.raises(ConfigurationError):
        PluginCatalog.load(catalog)


def test_cli_keeps_manual_review_guidance_in_safe_diagnostics(tmp_path, capsys):
    from image_downloader.commands.dispatch import main

    path = tmp_path / "app.yaml"
    path.write_text("config_version: 2\nconfig_format: auth-targets\n", encoding="utf-8")
    assert main(["doctor", "--config", str(path), "--json"]) != 0
    report = json.loads(capsys.readouterr().out)
    assert "plugin-security-migration.md" in report["execution"]["error"]["message"]
    path.write_text("config_version: 2\nconfig_format: auth-targets\nsite_plugins:\n  order: []\n", encoding="utf-8")
    root = tmp_path / "plugins"
    root.mkdir()
    (root / "catalog.json").write_text('{"schema_version":1,"plugins":[]}')
    assert (
        main(
            [
                "plugin",
                "list",
                "--config",
                str(path),
                "--plugin-root",
                str(root),
                "--data-root",
                str(tmp_path / "data"),
                "--json",
            ]
        )
        != 0
    )
    report = json.loads(capsys.readouterr().out)
    assert "plugin-security-migration.md" in report["execution"]["error"]["message"]


def detached_unit(directory, key, version):
    manifest = read_manifest(directory, mode="bypass-all")
    metadata = {
        name: manifest.value[name] for name in ("id", "publisher", "kind", "capabilities", "entry", "config_file")
    }
    from image_downloader.immutable import thaw_json

    metadata = thaw_json(metadata)
    metadata["version"] = version
    (directory / "plugin-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    sign(directory, key)
    return read_manifest(directory)


def test_key_rotation_and_high_water_version_require_independent_consent(tmp_path):
    source = make_plugin(tmp_path / "source")
    key_a, key_b = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    root = tmp_path / "installed"
    first = detached_unit(source, key_a, "2.0")
    install_plugin(root, source, options=TrustOptions(expected_key_id=first.key_id))
    detached_unit(source, key_a, "3.0")
    install_plugin(root, source)
    detached_unit(source, key_a, "1.0")
    with pytest.raises(ConfigurationError, match="allow-downgrade"):
        install_plugin(root, source)
    approved = install_plugin(root, source, options=TrustOptions(allow_downgrade=True))
    assert approved.highest_approved_version == "3.0"
    installed = root / "site_plugins" / source.name
    trust_plugin(root, installed, content_digest=plugin_content_digest(installed))
    uninstall_plugin(root, first.id)
    detached_unit(source, key_a, "2.0")
    with pytest.raises(ConfigurationError, match="allow-downgrade"):
        install_plugin(root, source)
    changed = detached_unit(source, key_b, "4.0")
    for options in (TrustOptions(), TrustOptions(expected_key_id=changed.key_id), TrustOptions(allow_key_change=True)):
        with pytest.raises(ConfigurationError, match="allow-key-change"):
            install_plugin(root, source, options=options)
    approved = install_plugin(root, source, options=TrustOptions(expected_key_id=changed.key_id, allow_key_change=True))
    assert approved.highest_approved_version == "4.0" and approved.key_id == changed.key_id
    revoke_plugin(root, first.id)
    install_plugin(root, source, allow_unsigned=True)
    assert PluginCatalog.load(root / "catalog.json").find(first.id).revoked
    with pytest.raises(ConfigurationError, match="restore-trust"):
        trust_plugin(root, installed, content_digest=plugin_content_digest(installed))
    restored = trust_plugin(
        root, installed, options=TrustOptions(restore_trust=True), content_digest=plugin_content_digest(installed)
    )
    assert restored.signed_history["highest_approved_version"] == "4.0"
    assert not restored.revoked


def test_management_list_and_doctor_never_execute_valid_signed_code(tmp_path, capsys):
    from support.configuration import write_runtime_config as write_config

    from image_downloader.commands.dispatch import main

    source = make_plugin(tmp_path / "source")
    marker = tmp_path / "executed"
    entry = source / "entry.source"
    entry.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n" + entry.read_text(), encoding="utf-8")
    manifest = detached_unit(source, Ed25519PrivateKey.generate(), "2.0")
    root = tmp_path / "installed"
    install_plugin(root, source, options=TrustOptions(expected_key_id=manifest.key_id))
    installed = root / "site_plugins" / source.name
    trust_plugin(root, installed)
    settings = config(manifest.id)
    runtime = PluginRuntime(settings, root, mode="strict")
    try:
        runtime.prepare()
        runtime.doctor_validate()
        assert all(item.loaded or item.warning for item in runtime.diagnostics)
    finally:
        runtime.close()
    path = tmp_path / "conf/app.yaml"
    write_config(
        path,
        {
            "site_plugins": {"order": [manifest.id]},
            "plugin_settings": {manifest.id: {"selection": {"origins": ["https://example.test"]}}},
            "plugins": {"root": str(root)},
            "storage": {"data_root": str(tmp_path / "data")},
        },
    )
    assert main(["plugin", "list", "--config", str(path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)["execution"]["result"]
    assert result["plugin_code_executed"] is False and not marker.exists()
    runtime = PluginRuntime(settings, root, mode="strict")
    try:
        assert asyncio.run(acquire_and_release(runtime)) == manifest.id
        assert marker.exists()
    finally:
        runtime.close()


def test_manual_catalog_copy_keeps_content_revocation_and_missing_history(tmp_path):
    old = tmp_path / "old"
    signed = make_plugin(old, plugin_id="com.example.signed")
    revoked = make_plugin(old, plugin_id="com.example.revoked")
    missing = make_plugin(old, plugin_id="com.example.missing")
    content = make_minimal_plugin(old)
    signed_pins = [catalog_entry_for(read_manifest(path)) for path in (signed, revoked, missing)]
    content_pin = catalog_entry_for(read_manifest(content, mode="bypass-signature"), content_pinned=True)
    signed_pins[1] = replace(signed_pins[1], revoked=True)
    entries = []
    for pin in signed_pins:
        entry = pin.as_json()
        for name in (
            "approval_type",
            "manifest_format",
            "canonicalization",
            "signature_algorithm",
            "highest_approved_version",
        ):
            del entry[name]
        entry["selection_priority"] = 10
        entries.append(entry)
    entries.append(
        {name: getattr(content_pin, name) for name in ("id", "kind", "manifest_digest", "content_digest", "revoked")}
    )
    entries[-1]["selection_priority"] = 0
    original = json.dumps({"schema_version": 1, "plugins": entries}).encode()
    (old / "catalog.json").write_bytes(original)
    # The removed directory's approval must survive the user's manual copy.
    shutil.rmtree(missing)
    new = tmp_path / "new"
    shutil.copytree(old, new)
    edited = json.loads(original)
    edited["catalog_format"] = "trust-pins"
    for entry in edited["plugins"]:
        del entry["selection_priority"]
        if "content_digest" in entry:
            entry.update(
                approval_type="content",
                manifest_format="legacy-relaxed",
                canonicalization="legacy-json-v1",
                signed_history=None,
            )
        else:
            entry.update(
                approval_type="signed",
                manifest_format="legacy",
                canonicalization="legacy-json-v1",
                signature_algorithm="ed25519",
                highest_approved_version=entry["version"],
            )
    (new / "catalog.json").write_text(json.dumps(edited), encoding="utf-8")
    catalog = PluginCatalog.load(new / "catalog.json")
    assert {pin.id for pin in catalog.entries} == {pin["id"] for pin in entries}
    assert catalog.find("com.example.revoked").revoked
    assert catalog.find("com.example.missing").manifest_digest == signed_pins[2].manifest_digest
    verify_manifest(
        read_manifest(new / "site_plugins" / content.name, mode="bypass-signature"), catalog, mode="bypass-signature"
    )
    runtime = PluginRuntime(config("com.example.revoked"), new, mode="strict")
    try:
        with pytest.raises(PluginError, match="revoked"):
            asyncio.run(acquire_and_release(runtime))
    finally:
        runtime.close()
    runtime = PluginRuntime(config("com.example.missing"), new, mode="strict")
    try:
        with pytest.raises(ConfigurationError):
            asyncio.run(acquire_and_release(runtime))
    finally:
        runtime.close()
    # Rollback uses the untouched old catalog and package bytes as one environment.
    assert (old / "catalog.json").read_bytes() == original
    for path in (signed, revoked, content):
        assert (new / "site_plugins" / path.name / "manifest.json").read_bytes() == (
            path / "manifest.json"
        ).read_bytes()


def test_static_doctor_reports_configured_missing_site_without_import(tmp_path):
    runtime = PluginRuntime(config("com.example.missing"), tmp_path, mode="bypass-all")
    try:
        runtime.prepare()
        runtime.doctor_validate()
        assert any(item.name == "com.example.missing" and not item.loaded for item in runtime.diagnostics)
        assert not runtime.loader._cache
    finally:
        runtime.close()


def test_override_can_tighten_saved_bypass_and_unknown_modes_are_rejected(tmp_path):
    from image_downloader.plugins.plugin_manifest import effective_verification_mode

    directory = make_plugin(tmp_path)
    assert effective_verification_mode("bypass-all", "strict") == "strict"
    for invalid in ("warn", "off", "unknown"):
        with pytest.raises(ConfigurationError):
            effective_verification_mode("strict", invalid)
    runtime = PluginRuntime(
        config(read_manifest(directory).id), tmp_path, mode=effective_verification_mode("bypass-all", "strict")
    )
    try:
        with pytest.raises(PluginError, match="catalog is unavailable"):
            asyncio.run(acquire_and_release(runtime))
    finally:
        runtime.close()


def test_user_layers_replace_order_and_scope_without_operation_retargeting(tmp_path):
    import yaml
    from support.configuration import write_config

    from image_downloader.configuration.layers import load_application_config

    first, second = "com.example.first", "com.example.second"
    main = tmp_path / "app.yaml"
    write_config(
        main,
        {
            "site_plugins": {"order": [first, second]},
            "plugin_settings": {
                first: {
                    "host_groups": {"input": ["common.test"]},
                    "selection": {"origins": ["https://${host_groups.input}"]},
                },
                second: {"selection": {"origins": ["https://common.test"]}},
            },
        },
    )
    profile = tmp_path / "profiles/default"
    (profile / "plugin-settings").mkdir(parents=True)
    (profile / "app.yaml").write_text(yaml.safe_dump({"site_plugins": {"order": [second, first]}}), encoding="utf-8")
    (profile / "plugin-settings" / (second + ".yaml")).write_text(
        yaml.safe_dump({"selection": {"origins": ["https://profile.test"]}}), encoding="utf-8"
    )
    effective = load_application_config(main)
    assert effective.site_plugins.order == (second, first)
    assert effective.plugin_settings[second].selection.origins == ("https://profile.test:443",)
    assert plan_selection(effective, "https://common.test", fallback_enabled=True).plugin_id == first
    site = tmp_path / "sites/site.test"
    (site / "plugin-settings").mkdir(parents=True)
    (site / "app.yaml").write_text(yaml.safe_dump({"site_plugins": {"order": [first]}}), encoding="utf-8")
    (site / "plugin-settings" / (first + ".yaml")).write_text(
        yaml.safe_dump({"selection": {"origins": ["https://site.test"]}}), encoding="utf-8"
    )
    effective = load_application_config(main, site="site.test")
    assert effective.site_plugins.order == (first,)
    assert effective.plugin_settings[first].selection.origins == ("https://site.test:443",)
    for override in (
        {"site_plugins": {"order": [second]}},
        {"plugin_settings": {first: {"selection": {"origins": ["https://other.test"]}}}},
    ):
        with pytest.raises(ConfigurationError, match="routing"):
            load_application_config(main, runtime_override=override)
    # File selection groups were resolved independently before runtime overrides.
    overridden = load_application_config(
        main, runtime_override={"plugin_settings": {first: {"host_groups": {"input": ["other.test"]}}}}
    )
    assert overridden.plugin_settings[first].selection.origins == ("https://common.test:443",)
    assert plan_selection(overridden, "https://common.test", fallback_enabled=True).plugin_id == first


def test_failed_overlapping_acquisition_releases_import_after_last_peer(tmp_path):
    directory = make_plugin(tmp_path)
    source = directory / "entry.source"
    source.write_text(
        source.read_text() + "\n    def validate_config(self, config, app_settings):\n"
        "        if config.get('invalid'): raise ValueError('invalid fixture')\n",
        encoding="utf-8",
    )
    runtime = PluginRuntime(config("com.example.gallery"), tmp_path, mode="bypass-all")

    async def scenario():
        record, instance = await runtime.acquire_site("https://example.test", fallback_enabled=True)
        namespace = runtime.module_namespace(record)
        try:
            with pytest.raises((PluginError, ConfigurationError)):
                await runtime.acquire_site(
                    "https://example.test", fallback_enabled=True, overrides={record.id: {"invalid": True}}
                )
            assert runtime.module_namespace(record) == namespace
            assert runtime._active == {record.id: 1}
        finally:
            await PluginInvoker(record.id).cleanup_after_use(instance)
            runtime.release(record)
        assert runtime.module_namespace(record) is None
        assert not runtime._active

    try:
        asyncio.run(scenario())
    finally:
        runtime.close()


def test_development_author_yaml_uses_the_same_safely_read_bytes(tmp_path, monkeypatch):
    from image_downloader.devtools.loading import resolve_target
    from image_downloader.plugins.source_loader import _SourceContext

    directory = make_plugin(tmp_path)
    read = _SourceContext.read_source

    def changed_after_read(context, path):
        accepted = read(context, path)
        if path.name == "entry.yaml":
            path.write_text("config:\n  author: false\n", encoding="utf-8")
        return accepted

    monkeypatch.setattr(_SourceContext, "read_source", changed_after_read)
    record = resolve_target(directory)
    assert record.author_defaults["author"] is True
