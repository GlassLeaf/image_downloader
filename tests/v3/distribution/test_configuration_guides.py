"""Run the published file examples and a manual-copy migration with unchanged trust."""

from __future__ import annotations

import asyncio
import re
import shutil

import pytest
import yaml
from support.plugins import make_plugin, trust_fixture

from image_downloader.config import load_runtime_configuration as resolve_application_config
from image_downloader.configuration.inventory import validate_tree
from image_downloader.exceptions import ConfigurationError
from image_downloader.plugins.management import trust_plugin
from image_downloader.plugins.plugin_invoker import PluginInvoker
from image_downloader.plugins.plugin_verification import plugin_content_digest
from image_downloader.plugins.runtime import PluginRuntime

PLUGIN = "com.example.gallery"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def test_normal_guide_complete_examples_parse_and_validate(repository_root, tmp_path):
    guide = (repository_root / "docs/v3/how-to/plugin-configuration.md").read_text(encoding="utf-8")
    groups = set()
    for name, source in re.findall(
        r"```yaml\n# ((?:minimal|direct|shared|separate|accounts)/[^\n]+)\n(.*?)```", guide, re.S
    ):
        groups.add(name.split("/")[0])
        write(tmp_path / name, yaml.safe_load(source))
    assert groups == {"minimal", "direct", "shared", "separate", "accounts"}
    for group in groups:
        assert validate_tree(tmp_path / group / "app.yaml")["valid"]
        config = resolve_application_config(tmp_path / group / "app.yaml").config
        assert config.site_plugins.order == (PLUGIN,)
        assert config.plugin_settings[PLUGIN].selection.origins == ("https://gallery.example.com:443",)


def test_shipped_user_templates_are_valid_file_documents(repository_root, tmp_path):
    source = repository_root / "src/image_downloader"
    for template, destination in (
        ("config-template.yaml", "app.yaml"),
        ("auth-template.yaml", "auth.yaml"),
        ("plugin-settings-template.yaml", f"plugin-settings/{PLUGIN}.yaml"),
    ):
        target = tmp_path / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((source / template).read_bytes())
    assert validate_tree(tmp_path / "app.yaml")["valid"]


@pytest.mark.parametrize("approval", ["signed", "content"])
def test_manual_file_migration_and_rollback_preserve_signed_package_and_catalog(tmp_path, approval):
    plugin_root = tmp_path / "plugins"
    package = make_plugin(plugin_root)
    if approval == "signed":
        trust_fixture(plugin_root, package)
    else:
        trust_plugin(plugin_root, package, content_digest=plugin_content_digest(package))
    catalog = (plugin_root / "catalog.json").read_bytes()
    package_bytes = {path.relative_to(package): path.read_bytes() for path in package.rglob("*") if path.is_file()}
    old = tmp_path / "old"
    write(old / "app.yaml", {"config_version": 2, "site_plugins": {"order": [PLUGIN]}})
    write(old / "plugin-settings" / (PLUGIN + ".yaml"), {"selection": {"origins": ["https://${host_groups.input}"]}})
    write(
        old / "auth.yaml",
        {
            "plugins": {
                PLUGIN: {
                    "host_groups": {"account": ["example.test"]},
                    "bindings": {
                        "personal": {
                            "origins": ["https://${host_groups.account}"],
                            "credential_access": "deny",
                            "login": "deny",
                        }
                    },
                    "connections": {"host_groups": {"input": ["example.test"]}},
                }
            }
        },
    )
    old_bytes = {path.relative_to(old): path.read_bytes() for path in old.rglob("*.yaml")}
    new = tmp_path / "new"
    shutil.copytree(old, new)
    with pytest.raises(ConfigurationError, match="config_format"):
        resolve_application_config(new / "app.yaml")
    # Explicit manual replacements: no migration command, script, or product converter.
    write(new / "app.yaml", {"config_version": 2, "config_format": "auth-targets", "site_plugins": {"order": [PLUGIN]}})
    write(
        new / "plugin-settings" / (PLUGIN + ".yaml"),
        {
            "selection": {
                "host_groups": {"input": ["example.test"]},
                "origins": ["https://${selection.host_groups.input}"],
            },
            "connections": {"host_groups": {"input": ["example.test"]}},
            "auth": {
                "bindings": {
                    "personal": {
                        "target": "sample",
                        "access": {"credential_access": "deny", "login": "deny", "auth_use": "allow"},
                    }
                }
            },
        },
    )
    write(
        new / "auth.yaml",
        {
            "auth_host_groups": {"account": ["example.test"]},
            "targets": {"sample": {"origins": ["https://${auth_host_groups.account}"]}},
        },
    )
    assert validate_tree(new / "app.yaml")["valid"]
    config = resolve_application_config(new / "app.yaml").config
    runtime = PluginRuntime(config, plugin_root, mode="strict" if approval == "signed" else "bypass-signature")

    async def execute():
        record, instance = await runtime.acquire_site("https://example.test/work", fallback_enabled=True)
        try:
            assert record.id == PLUGIN
        finally:
            try:
                await PluginInvoker(record.id).cleanup_after_use(instance)
            finally:
                runtime.release(record)

    try:
        runtime.prepare()
        runtime.doctor_validate({})
        asyncio.run(execute())
    finally:
        runtime.close()
    assert (plugin_root / "catalog.json").read_bytes() == catalog
    assert all((package / name).read_bytes() == source for name, source in package_bytes.items())
    # Roll back to the saved old settings paired with the old binary, never overwrite them with the new files.
    restored = tmp_path / "rollback"
    shutil.copytree(old, restored)
    assert {path.relative_to(restored): path.read_bytes() for path in restored.rglob("*.yaml")} == old_bytes
    assert {path.relative_to(old): path.read_bytes() for path in old.rglob("*.yaml")} == old_bytes
