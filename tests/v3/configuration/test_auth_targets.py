from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
import yaml

from image_downloader import apply_runtime_overrides, load_application_config, load_runtime_configuration
from image_downloader.exceptions import ConfigurationError

PLUGIN = "com.example.gallery"


def files(tmp_path, plugin=None, auth=None):
    main = tmp_path / "app.yaml"
    main.write_text("config_version: 2\nconfig_format: auth-targets\nsite_plugins: {order: []}\n", encoding="utf-8")
    if plugin is not None:
        directory = tmp_path / "plugin-settings"
        directory.mkdir(exist_ok=True)
        (directory / f"{PLUGIN}.yaml").write_text(yaml.safe_dump(plugin), encoding="utf-8")
    if auth is not None:
        (tmp_path / "auth.yaml").write_text(yaml.safe_dump(auth), encoding="utf-8")
    return main


def binding(**kwargs):
    return {
        "origins": ["https://gallery.test"],
        "access": {"credential_access": "deny", "login": "deny", "auth_use": "allow"},
        **kwargs,
    }


def test_targets_and_all_three_namespaces_are_independent(tmp_path):
    plugin = {
        "selection": {"host_groups": {"same": ["input.test"]}, "origins": ["https://${selection.host_groups.same}"]},
        "connections": {"host_groups": {"same": ["connection.test"]}},
        "credentials": {"personal": {"password": "PASSWORD"}},
        "auth": {
            "bindings": {
                "main": {
                    "target": "gallery",
                    "credentials": "personal",
                    "access": {"credential_access": "allow", "login": "ask", "auth_use": "deny"},
                }
            }
        },
    }
    auth = {
        "auth_host_groups": {"same": ["auth.test"]},
        "targets": {"gallery": {"origins": ["https://${auth_host_groups.same}"]}},
    }
    config = load_runtime_configuration(files(tmp_path, plugin, auth))
    assert config.config.plugin_settings[PLUGIN].selection.origins == ("https://input.test:443",)
    assert config.config.plugin_settings[PLUGIN].host_groups["same"] == ("connection.test",)
    selected = config.binding_for(PLUGIN, "https://auth.test/work")
    assert selected.auth_use == "deny"
    assert selected.site.secrets == {"password": "PASSWORD"}
    assert selected.site.login == "ask"
    with pytest.raises((FrozenInstanceError, AttributeError)):
        config.selected_profile = "other"
    with pytest.raises(TypeError):
        config.plugin_documents[PLUGIN]["credentials"]["personal"]["password"] = "OTHER"


def test_unbound_denies_every_permission_and_legacy_loader_rejects_new_format(tmp_path):
    main = files(tmp_path)
    config = load_runtime_configuration(main)
    selected = config.binding_for(PLUGIN, "https://other.test")
    assert selected.auth_use == selected.site.credential_access == selected.site.login == "deny"
    assert selected.site.mode == "anonymous"
    with pytest.raises(ConfigurationError, match="load_runtime_configuration"):
        load_application_config(main)


@pytest.mark.parametrize(
    "change",
    [
        {"target": "absent", "origins": None},
        {"credentials": "missing"},
        {"origins": ["https://${connections.host_groups.same}"]},
        {"origins": ["https://${auth_host_groups.missing}"]},
        {"origins": ["https://${auth_host_groups.empty}"]},
        {"access": {"credential_access": "allow", "login": "allow"}},
    ],
)
def test_invalid_binding_is_rejected_before_execution(tmp_path, change):
    value = binding(**change)
    if value.get("origins") is None:
        value.pop("origins", None)
    main = files(tmp_path, {"auth": {"bindings": {"main": value}}}, {"auth_host_groups": {"empty": []}})
    with pytest.raises((ConfigurationError, ValueError)):
        load_runtime_configuration(main)


def test_profile_replaces_named_objects_and_null_deletes(tmp_path):
    main = files(
        tmp_path,
        {
            "credentials": {"personal": {"password": "OLD", "username": "USER"}},
            "auth": {"bindings": {"old": binding(), "keep": binding(origins=["https://keep.test"])}},
        },
    )
    profile = tmp_path / "profiles/work/plugin-settings"
    profile.mkdir(parents=True)
    (profile.parent / "app.yaml").write_text("{}", encoding="utf-8")
    (profile / f"{PLUGIN}.yaml").write_text(
        yaml.safe_dump(
            {
                "credentials": {"personal": {"password": "NEW"}},
                "auth": {
                    "bindings": {"old": None, "keep": binding(origins=["https://new.test"], credentials="personal")}
                },
            }
        ),
        encoding="utf-8",
    )
    config = load_runtime_configuration(main, "work")
    assert set(config.bindings[PLUGIN]) == {"keep"}
    assert config.bindings[PLUGIN]["keep"].site.secrets == {"password": "NEW"}
    assert config.binding_for(PLUGIN, "https://keep.test").auth_use == "deny"


def test_session_identity_ignores_reference_names_but_not_accounts(tmp_path):
    main = files(
        tmp_path,
        {
            "credentials": {"a": {"password": "ONE"}, "b": {"password": "ONE"}},
            "auth": {"bindings": {"main": binding(credentials="a")}},
        },
    )
    first = load_runtime_configuration(main)
    second = apply_runtime_overrides(first, auth_replacements={PLUGIN: {"main": binding(credentials="b")}})
    assert first.binding_for(PLUGIN, "https://gallery.test").session_id("default", PLUGIN) == second.binding_for(
        PLUGIN, "https://gallery.test"
    ).session_id("default", PLUGIN)
    third = apply_runtime_overrides(first, auth_patches={PLUGIN: {"auth_use": "deny", "login": "allow"}})
    assert third.binding_for(PLUGIN, "https://gallery.test").auth_use == "deny"
    assert first.binding_for(PLUGIN, "https://gallery.test").auth_use == "allow"


def test_shared_targets_can_overlap_but_selected_plugin_bindings_cannot(tmp_path):
    auth = {"targets": {"a": {"origins": ["https://same.test"]}, "b": {"origins": ["https://same.test"]}}}
    main = files(tmp_path, auth=auth)
    load_runtime_configuration(main)
    files(tmp_path, {"auth": {"bindings": {"a": binding(), "b": binding()}}}, auth)
    with pytest.raises(ConfigurationError, match="overlap"):
        load_runtime_configuration(main)


@pytest.mark.parametrize("section", ["selection", "connections"])
def test_profile_group_deletion_is_named_and_common_null_is_rejected(tmp_path, section):
    main = files(tmp_path, {section: {"host_groups": {"keep": ["keep.test"], "drop": ["drop.test"]}}})
    profile = tmp_path / "profiles/work"
    (profile / "plugin-settings").mkdir(parents=True)
    (profile / "app.yaml").write_text("{}\n", encoding="utf-8")
    (profile / "plugin-settings" / f"{PLUGIN}.yaml").write_text(
        yaml.safe_dump({section: {"host_groups": {"drop": None}}}), encoding="utf-8"
    )
    result = load_runtime_configuration(main, profile="work")
    assert result.plugin_documents[PLUGIN][section]["host_groups"] == {"keep": ("keep.test",)}
    (main.parent / "plugin-settings" / f"{PLUGIN}.yaml").write_text(
        yaml.safe_dump({section: {"host_groups": {"drop": None}}}), encoding="utf-8"
    )
    with pytest.raises(ConfigurationError, match="profile"):
        load_runtime_configuration(main)


def test_unbound_policy_patch_cannot_create_a_permission_grant(tmp_path):
    configured = apply_runtime_overrides(
        load_runtime_configuration(files(tmp_path)), auth_patches={PLUGIN: {"auth_use": "allow"}}
    )
    with pytest.raises(ConfigurationError, match="selected binding"):
        configured.binding_for(PLUGIN, "https://other.test")


def test_ask_survives_loading_patches_and_static_diagnostics(tmp_path):
    from image_downloader.commands.reporting import _authentication_selection, _doctor_redact

    main = files(tmp_path, {"auth": {"bindings": {"main": binding()}}})
    configured = load_runtime_configuration(main)
    original = configured.binding_for(PLUGIN, "https://gallery.test")
    patched = apply_runtime_overrides(
        configured, auth_patches={PLUGIN: {"credential_access": "ask", "login": "ask", "auth_use": "ask"}}
    )
    selected = patched.binding_for(PLUGIN, "https://gallery.test")
    assert set(selected.permissions.model_dump().values()) == {"ask"}
    assert selected.site.credential_access == selected.auth_use == "deny"
    assert selected.session_id("default", PLUGIN) == original.session_id("default", PLUGIN)
    report = _authentication_selection(patched, "https://gallery.test")[PLUGIN]
    assert report["credential_access"] == report["login"] == report["auth_use"] == "ask"
    assert set(report["approval_state"].values()) == {"not_evaluated"}
    replacement = binding(access={"credential_access": "ask", "login": "ask", "auth_use": "ask"})
    files(tmp_path, {"auth": {"bindings": {"main": replacement}}})
    loaded = load_runtime_configuration(main)
    assert set(loaded.bindings[PLUGIN]["main"].permissions.model_dump().values()) == {"ask"}
    assert loaded.file_configuration[PLUGIN]["authentication"]["main"]["credential_access"] == "ask"
    effective = _doctor_redact(loaded)["plugin_settings"][PLUGIN]["auth_access"]["sites"]["main"]
    assert effective["credential_access"] == effective["auth_use"] == "ask"
    replaced = apply_runtime_overrides(configured, auth_replacements={PLUGIN: {"main": replacement}})
    assert set(replaced.binding_for(PLUGIN, "https://gallery.test").permissions.model_dump().values()) == {"ask"}


@pytest.mark.parametrize("guide", ["plugin-configuration.md", "plugin-configuration-migration.md"])
def test_complete_documented_file_examples_are_valid(tmp_path, repository_root, guide):
    import re

    text = (repository_root / "docs/v3/how-to" / guide).read_text(encoding="utf-8")
    roots = set()
    for path, content in re.findall(r"```yaml\n# ([^\n]+\.yaml)\n(.*?)\n```", text, re.S):
        destination = tmp_path / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content + "\n", encoding="utf-8")
        roots.add(path.split("/")[0])
    assert roots
    for root in roots:
        main = tmp_path / root / "app.yaml"
        if not main.exists():
            continue
        configured = load_runtime_configuration(main)
        for profile in (main.parent / "profiles").iterdir() if (main.parent / "profiles").exists() else ():
            load_runtime_configuration(main, profile=profile.name)
        assert configured.config.site_plugins.order == (PLUGIN,)


def test_authentication_explanation_reports_actual_session_inheritance(tmp_path):
    from image_downloader.commands.reporting import _authentication_selection

    configured = load_runtime_configuration(
        files(
            tmp_path,
            {
                "auth": {
                    "defaults": {"session": {"persistence": "ephemeral"}},
                    "bindings": {"main": binding()},
                }
            },
        )
    )
    explanation = _authentication_selection(configured, "https://gallery.test")[PLUGIN]
    assert explanation["session_inheritance"] == "auth.defaults.session.persistence"
    assert explanation["session"] == {"persistence": "ephemeral"}
    patched = apply_runtime_overrides(configured, auth_patches={PLUGIN: {"session": {"persistence": "persistent"}}})
    assert (
        _authentication_selection(patched, "https://gallery.test")[PLUGIN]["session_inheritance"]
        == "runtime policy patch"
    )
    unbound = _authentication_selection(configured, "https://other.test")[PLUGIN]
    assert unbound["binding"] is None and unbound["auth_use"] == "deny"
    assert unbound["session_inheritance"] == "unbound"
