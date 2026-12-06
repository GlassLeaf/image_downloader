from __future__ import annotations

import json

import pytest
import yaml

from image_downloader.commands.dispatch import main
from image_downloader.config import load_runtime_configuration as resolve_application_config
from image_downloader.configuration.editor import edit_configuration
from image_downloader.configuration.edits import ConfigurationEdit
from image_downloader.exceptions import ConfigurationError

PLUGIN = "com.example.gallery"
OTHER = "com.example.other"


def init(tmp_path):
    path = tmp_path / "app.yaml"
    path.write_bytes(
        b"# keep this comment\r\nconfig_version: 2\r\nconfig_format: auth-targets\r\nsite_plugins:\r\n  order: []\r\n"
    )
    with path.open("ab") as stream:
        stream.write(
            yaml.safe_dump(
                {"storage": {"data_root": str(tmp_path / "data")}, "plugins": {"root": str(tmp_path / "plugins")}}
            )
            .replace("\n", "\r\n")
            .encode()
        )
    return path


def run(path, capsys, *args, code=0):
    result = main(["config", *args, "--config", str(path), "--json"])
    captured = capsys.readouterr()
    assert result == code, captured.out + captured.err
    payload = json.loads(captured.out)
    return payload["execution"]["result"] if code == 0 else payload["execution"]["error"]


def test_two_step_registration_is_single_file_and_does_not_execute_plugins(tmp_path, capsys, monkeypatch):
    from image_downloader.plugins.runtime import PluginRuntime

    def forbidden(*args, **kwargs):
        pytest.fail("configuration editing attempted plugin discovery")

    monkeypatch.setattr(PluginRuntime, "prepare", forbidden)
    path = init(tmp_path)
    original = path.read_bytes()
    run(path, capsys, "routing", "add", PLUGIN, "--scope", "common", code=2)
    assert path.read_bytes() == original
    first = run(
        path, capsys, "plugin", "origins", "set", PLUGIN, "--origin", "https://example.com", "--scope", "common"
    )
    assert first["writes_applied"] and not first["plugin_code_executed"]
    assert path.read_bytes() == original
    settings = path.parent / "plugin-settings" / (PLUGIN + ".yaml")
    settings_bytes = settings.read_bytes()
    second = run(path, capsys, "routing", "add", PLUGIN, "--scope", "common")
    assert second["after"]["order"] == [PLUGIN]
    assert settings.read_bytes() == settings_bytes
    assert b"# keep this comment\r\n" in path.read_bytes()
    assert b"\n" not in path.read_bytes().replace(b"\r\n", b"")
    run(path, capsys, "routing", "add", PLUGIN, "--scope", "common", code=2)
    shown = run(path, capsys, "explain", "--url", "https://example.com/work")
    assert shown["selection"]["plugin_id"] == PLUGIN
    assert shown["selection"]["matches_executed"] is False
    run(path, capsys, "plugin", "enabled", "set", PLUGIN, "false", "--scope", "common")
    assert not resolve_application_config(path).config.plugin_settings[PLUGIN].enabled


def test_binding_management_accepts_ask_without_prompting_or_reading_secrets(tmp_path, capsys, monkeypatch):
    from image_downloader.credentials.permissions import CommandPermissions
    from image_downloader.credentials.profile_store import ProfileCredentialStore

    def forbidden(*args, **kwargs):
        pytest.fail("static configuration operation attempted authentication")

    monkeypatch.setattr(CommandPermissions, "approve", forbidden)
    monkeypatch.setattr(ProfileCredentialStore, "get_plugin", forbidden)
    path = init(tmp_path)
    run(
        path,
        capsys,
        "plugin",
        "auth",
        "binding",
        "set",
        PLUGIN,
        "main",
        "--scope",
        "common",
        "--origin",
        "https://example.com",
        "--credential-access",
        "ask",
        "--login",
        "ask",
        "--auth-use",
        "ask",
    )
    configured = resolve_application_config(path)
    assert set(configured.bindings[PLUGIN]["main"].permissions.model_dump().values()) == {"ask"}
    shown = run(path, capsys, "explain", "--url", "https://example.com")
    assert "not_evaluated" in json.dumps(shown)


def test_dry_run_does_not_create_files_and_reports_replacement_scope(tmp_path, capsys):
    path = init(tmp_path)
    original = path.read_bytes()
    result = run(
        path,
        capsys,
        "plugin",
        "origins",
        "set",
        PLUGIN,
        "--origin",
        "https://example.com",
        "--scope",
        "common",
        "--dry-run",
    )
    assert result["changed"] and not result["writes_applied"]
    assert path.read_bytes() == original
    assert not (path.parent / "plugin-settings").exists()
    assert not (path.parent / ".config-edit.lock").exists()


def test_scoped_group_editing_collects_all_hosts_and_expands_selection(tmp_path, capsys):
    path = init(tmp_path)
    run(
        path,
        capsys,
        "hosts",
        "set",
        PLUGIN,
        "input",
        "--purpose",
        "selection",
        "--host",
        "example.com",
        "--host",
        "example.org",
        "--scope",
        "common",
    )
    run(
        path,
        capsys,
        "plugin",
        "origins",
        "set",
        PLUGIN,
        "--origin",
        "https://${selection.host_groups.input}",
        "--scope",
        "common",
    )
    run(path, capsys, "routing", "add", PLUGIN, "--scope", "common")
    resolved = resolve_application_config(path)
    assert resolved.config.plugin_settings[PLUGIN].selection.origins == (
        "https://example.com:443",
        "https://example.org:443",
    )
    run(
        path,
        capsys,
        "hosts",
        "set",
        PLUGIN,
        "input",
        "--purpose",
        "connection",
        "--host",
        "api.example.com",
        "--scope",
        "common",
    )
    assert resolve_application_config(path).config.plugin_settings[PLUGIN].selection.origins == (
        "https://example.com:443",
        "https://example.org:443",
    )
    run(path, capsys, "hosts", "unset", PLUGIN, "input", "--purpose", "selection", "--scope", "common", code=2)


def test_binding_set_is_complete_and_profile_remove_tombstones_without_reading_credentials(tmp_path, capsys):
    path = init(tmp_path)
    run(path, capsys, "auth", "hosts", "set", "account", "--host", "example.com", "--scope", "common")
    run(
        path,
        capsys,
        "plugin",
        "credentials",
        "set",
        PLUGIN,
        "personal",
        "--credential",
        "password=PRIVATE_REF",
        "--scope",
        "common",
    )
    run(
        path,
        capsys,
        "plugin",
        "auth",
        "binding",
        "set",
        PLUGIN,
        "personal",
        "--origin",
        "https://${auth_host_groups.account}",
        "--credential-access",
        "allow",
        "--login",
        "ask",
        "--auth-use",
        "allow",
        "--credentials",
        "personal",
        "--scope",
        "common",
    )
    shown = run(path, capsys, "plugin", "auth", "binding", "show", PLUGIN, "personal")
    assert shown["origins"] == ["https://example.com:443"]
    assert shown["credential_set"] == "personal"
    assert "PRIVATE_REF" not in json.dumps(shown)
    profile = tmp_path / "profiles/work"
    profile.mkdir(parents=True)
    (profile / "app.yaml").write_text("{}\n", encoding="utf-8")
    run(
        path,
        capsys,
        "plugin",
        "auth",
        "binding",
        "remove",
        PLUGIN,
        "personal",
        "--scope",
        "profile",
        "--profile",
        "work",
    )
    value = yaml.safe_load((profile / "plugin-settings" / (PLUGIN + ".yaml")).read_text())
    assert value["auth"]["bindings"]["personal"] is None
    assert not resolve_application_config(path, profile="work").config.plugin_settings[PLUGIN].auth_access.sites
    assert resolve_application_config(path).config.plugin_settings[PLUGIN].auth_access.sites


def test_origin_unset_reveals_parent_and_invalid_child_prevents_parent_change(tmp_path, capsys):
    path = init(tmp_path)
    run(path, capsys, "plugin", "origins", "set", PLUGIN, "--origin", "https://parent.com", "--scope", "common")
    run(path, capsys, "routing", "add", PLUGIN, "--scope", "common")
    profile = tmp_path / "profiles/work"
    profile.mkdir(parents=True)
    (profile / "app.yaml").write_text("{}\n", encoding="utf-8")
    run(
        path,
        capsys,
        "plugin",
        "origins",
        "set",
        PLUGIN,
        "--origin",
        "https://child.com",
        "--scope",
        "profile",
        "--profile",
        "work",
    )
    payload = run(path, capsys, "plugin", "origins", "unset", PLUGIN, "--scope", "profile", "--profile", "work")
    assert payload["after"]["plugins"][PLUGIN]["selection_origins"] == ["https://parent.com:443"]
    assert payload["warnings"]
    sources = {file: file.read_bytes() for file in tmp_path.rglob("*.yaml")}
    run(path, capsys, "plugin", "origins", "unset", PLUGIN, "--scope", "common", code=2)
    assert all(file.read_bytes() == data for file, data in sources.items())


@pytest.mark.parametrize(
    "args",
    [
        ("routing", "clear"),
        ("routing", "clear", "--scope", "common", "--profile", "work"),
        (
            "hosts",
            "set",
            PLUGIN,
            "account",
            "--purpose",
            "auth",
            "--host",
            "example.com",
            "--scope",
            "site",
            "--site",
            "example.com",
        ),
        ("auth", "binding", "set", PLUGIN, "personal", "--origin", "https://example.com", "--scope", "common"),
    ],
)
def test_edit_scope_and_required_policies_are_explicit(tmp_path, capsys, args):
    path = init(tmp_path)
    original = path.read_bytes()
    run(path, capsys, *args, code=2)
    assert path.read_bytes() == original


def test_write_failure_and_concurrent_changes_do_not_overwrite_user_data(tmp_path, monkeypatch):
    import image_downloader.configuration.editor as editor

    path = init(tmp_path)
    request = ConfigurationEdit("enabled", "set", PLUGIN, value=False)
    original = editor.ConfigurationSnapshot.verify
    count = 0

    def mutate(snapshot):
        nonlocal count
        count += 1
        if count == 2:
            path.write_bytes(path.read_bytes() + b"# concurrent edit\r\n")
        original(snapshot)

    monkeypatch.setattr(editor.ConfigurationSnapshot, "verify", mutate)
    with pytest.raises(ConfigurationError, match="changed"):
        edit_configuration(path, request, scope="common")
    assert b"concurrent edit" in path.read_bytes()
    assert not (path.parent / "plugin-settings" / (PLUGIN + ".yaml")).exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_routing_reorder_remove_and_clear_leave_plugin_settings(tmp_path, capsys):
    path = init(tmp_path)
    for plugin_id in (PLUGIN, OTHER):
        run(path, capsys, "plugin", "origins", "set", plugin_id, "--origin", "https://example.com", "--scope", "common")
        run(path, capsys, "routing", "add", plugin_id, "--scope", "common")
    run(path, capsys, "routing", "move", OTHER, "--before", PLUGIN, "--scope", "common")
    assert resolve_application_config(path).config.site_plugins.order == (OTHER, PLUGIN)
    run(path, capsys, "routing", "remove", OTHER, "--scope", "common")
    run(path, capsys, "routing", "clear", "--scope", "common")
    assert not resolve_application_config(path).config.site_plugins.order
    assert (tmp_path / "plugin-settings" / (OTHER + ".yaml")).exists()


def test_atomic_replace_failure_preserves_file_and_cleans_tempfile(tmp_path, monkeypatch):
    import image_downloader.configuration.editor as editor

    path = init(tmp_path)
    target = tmp_path / "plugin-settings" / (PLUGIN + ".yaml")
    target.parent.mkdir()
    target.write_text("# user comment\nenabled: true\n", encoding="utf-8")
    original = target.read_bytes()

    def fail(*args):
        raise OSError("simulated replacement failure")

    monkeypatch.setattr(editor.os, "replace", fail)
    with pytest.raises(OSError, match="replacement failure"):
        edit_configuration(path, ConfigurationEdit("enabled", "set", PLUGIN, value=False), scope="common")
    assert target.read_bytes() == original
    assert not list(tmp_path.rglob("*.tmp"))


def test_added_file_is_detected_before_publishing(tmp_path, monkeypatch):
    import image_downloader.configuration.editor as editor

    path = init(tmp_path)
    verify = editor.ConfigurationSnapshot.verify

    def add(snapshot):
        (tmp_path / "auth.yaml").write_text("{}\n", encoding="utf-8")
        verify(snapshot)

    monkeypatch.setattr(editor.ConfigurationSnapshot, "verify", add)
    with pytest.raises(ConfigurationError, match="inventory changed"):
        edit_configuration(path, ConfigurationEdit("enabled", "set", PLUGIN, value=False), scope="common")
    assert not (tmp_path / "plugin-settings").exists()


def test_added_empty_profile_is_a_placement_conflict_even_without_new_files(tmp_path, monkeypatch):
    import image_downloader.configuration.editor as editor

    path = init(tmp_path)
    verify = editor.ConfigurationSnapshot.verify

    def add(snapshot):
        (tmp_path / "profiles/concurrent").mkdir(parents=True, exist_ok=True)
        verify(snapshot)

    monkeypatch.setattr(editor.ConfigurationSnapshot, "verify", add)
    with pytest.raises(ConfigurationError, match="inventory changed"):
        edit_configuration(path, ConfigurationEdit("enabled", "set", PLUGIN, value=False), scope="common")
    assert not (tmp_path / "plugin-settings").exists()


def test_profile_is_validated_with_every_existing_site_before_writing(tmp_path):
    path = init(tmp_path)
    profile = tmp_path / "profiles/new"
    profile.mkdir(parents=True)
    (profile / "app.yaml").write_text("{}\n", encoding="utf-8")
    before = (profile / "app.yaml").read_bytes()
    target = tmp_path / "sites/example.com/plugin-settings" / (PLUGIN + ".yaml")
    target.parent.mkdir(parents=True)
    target.write_text("selection:\n  origins: []\n", encoding="utf-8")
    private = tmp_path / "plugin-settings" / (PLUGIN + ".yaml")
    private.parent.mkdir()
    private.write_text("selection:\n  origins: [https://example.com]\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="selection.origins"):
        edit_configuration(path, ConfigurationEdit("routing", "add", PLUGIN), scope="profile", profile="new")
    assert (profile / "app.yaml").read_bytes() == before


def test_site_scope_and_nonstandard_main_filename_edit_only_selected_file(tmp_path, capsys):
    original = init(tmp_path)
    path = tmp_path / "settings.yaml"
    original.rename(path)
    run(path, capsys, "plugin", "origins", "set", PLUGIN, "--origin", "https://example.com", "--scope", "common")
    run(path, capsys, "routing", "add", PLUGIN, "--scope", "common")
    assert not original.exists()
    run(path, capsys, "plugin", "enabled", "set", PLUGIN, "false", "--scope", "site", "--site", "EXAMPLE.com.")
    assert not resolve_application_config(path, site="example.com").config.plugin_settings[PLUGIN].enabled
    assert resolve_application_config(path).config.plugin_settings[PLUGIN].enabled


def test_concurrent_management_commands_are_serialized(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = init(tmp_path)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(
                edit_configuration, path, ConfigurationEdit("enabled", "set", value, value=False), scope="common"
            )
            for value in (PLUGIN, OTHER)
        ]
        assert all(future.result()["writes_applied"] for future in futures)
    config = resolve_application_config(path).config
    assert all(not config.plugin_settings[value].enabled for value in (PLUGIN, OTHER))


def test_editing_shared_yaml_anchor_does_not_change_other_purpose(tmp_path, capsys):
    path = init(tmp_path)
    private = tmp_path / "plugin-settings" / (PLUGIN + ".yaml")
    private.parent.mkdir()
    private.write_text(
        "selection:\n  host_groups: &shared\n    account: [identity.example.com]\n"
        "  origins: ['https://${selection.host_groups.account}']\n"
        "connections:\n  host_groups: *shared\n",
        encoding="utf-8",
    )

    result = run(
        path,
        capsys,
        "hosts",
        "set",
        PLUGIN,
        "account",
        "--purpose",
        "connection",
        "--host",
        "api.example.net",
        "--scope",
        "common",
    )
    setting = resolve_application_config(path).config.plugin_settings[PLUGIN]
    assert setting.selection.origins == ("https://identity.example.com:443",)
    assert setting.host_groups["account"] == ("api.example.net",)
    assert result["after"]["plugins"][PLUGIN]["namespaces"]["selection"]["variables"]["account"]["values"] == [
        "identity.example.com"
    ]


def test_unset_of_yaml_merge_value_stops_and_set_validates_actual_serialization(tmp_path, capsys):
    path = init(tmp_path)
    private = tmp_path / "plugin-settings" / (PLUGIN + ".yaml")
    private.parent.mkdir()
    private.write_text("config: &base\n  enabled: false\n<<: *base\n", encoding="utf-8")
    original = private.read_bytes()
    failure = run(path, capsys, "plugin", "enabled", "unset", PLUGIN, "--scope", "common", code=2)
    assert "edit the merge manually" in failure["message"]
    assert private.read_bytes() == original
    result = run(path, capsys, "plugin", "enabled", "set", PLUGIN, "true", "--scope", "common")
    setting = resolve_application_config(path).config.plugin_settings[PLUGIN]
    assert setting.enabled and result["after"]["plugins"][PLUGIN]["enabled"]
    assert setting.config["enabled"] is False


def test_explain_reports_disabled_fallback_without_executing_matches(tmp_path, capsys):
    path = init(tmp_path)
    with path.open("a", encoding="utf-8") as stream:
        stream.write("fallback:\n  generic_html:\n    enabled: false\n")
    result = run(path, capsys, "explain", "--url", "https://unregistered.example.com/work")
    assert result["selection"] == {
        "plugin_id": None,
        "reason": "fallback-disabled",
        "candidates": [],
        "matches_executed": False,
        "fallback": {"enabled": False, "used": False},
    }


def test_unset_nested_yaml_merge_value_does_not_promote_or_reintroduce_it(tmp_path, capsys):
    path = init(tmp_path)
    private = tmp_path / "plugin-settings" / (PLUGIN + ".yaml")
    private.parent.mkdir()
    private.write_text("config: &route\n  origins: [https://example.com]\nselection:\n  <<: *route\n", encoding="utf-8")
    original = private.read_bytes()
    error = run(path, capsys, "plugin", "origins", "unset", PLUGIN, "--scope", "common", code=2)
    assert "edit the merge manually" in error["message"]
    assert private.read_bytes() == original


def test_targets_credentials_and_apply_are_single_file_edits(tmp_path, capsys, monkeypatch):
    from image_downloader.credentials.vault import CredentialVault

    monkeypatch.setattr(CredentialVault, "read_locked", lambda *a, **k: pytest.fail("configuration edit read vault"))
    main = init(tmp_path)
    run(main, capsys, "auth", "target", "set", "gallery", "--origin", "https://example.com", "--scope", "common")
    shared = tmp_path / "auth.yaml"
    before = shared.read_bytes()
    incoming = tmp_path / "edit.yaml"
    incoming.write_text(
        yaml.safe_dump(
            {
                "selection": {"origins": ["https://example.com"]},
                "credentials": {"personal": {"password": "PRIVATE_REFERENCE"}},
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
        ),
        encoding="utf-8",
    )
    payload = run(main, capsys, "plugin", "apply", PLUGIN, "--file", str(incoming), "--scope", "common")
    assert payload["writes_applied"] and shared.read_bytes() == before
    assert "PRIVATE_REFERENCE" not in json.dumps(payload)
    shown = run(main, capsys, "auth", "target", "show", "gallery")
    assert shown["users"] == [{"plugin_id": PLUGIN, "binding": "main"}]
    run(main, capsys, "auth", "target", "remove", "gallery", "--scope", "common", code=2)
    assert shared.read_bytes() == before
    run(
        main,
        capsys,
        "auth",
        "target",
        "set",
        "gallery",
        "--origin",
        "https://changed.com",
        "--scope",
        "common",
        "--dry-run",
    )
    assert shared.read_bytes() == before
    run(
        main,
        capsys,
        "plugin",
        "apply",
        PLUGIN,
        "--file",
        str(incoming),
        "--scope",
        "site",
        "--site",
        "example.com",
        code=2,
    )
    assert not (tmp_path / "sites").exists()


def test_apply_detects_changed_input_before_writing(tmp_path, monkeypatch):
    import image_downloader.configuration.editor as editor

    main = init(tmp_path)
    incoming = tmp_path / "edit.yaml"
    source = b"enabled: false\n"
    incoming.write_bytes(source)
    verify = editor.ConfigurationSnapshot.verify

    def changed(snapshot):
        incoming.write_bytes(b"enabled: true\n")
        verify(snapshot)

    monkeypatch.setattr(editor.ConfigurationSnapshot, "verify", changed)
    with pytest.raises(ConfigurationError, match="changed"):
        edit_configuration(
            main,
            ConfigurationEdit("apply", "set", PLUGIN, value={"enabled": False}, input_source=(incoming, source)),
            scope="common",
        )
    assert not (tmp_path / "plugin-settings").exists()


def test_normal_cli_refuses_old_format_with_manual_guide(tmp_path, capsys):
    main = init(tmp_path)
    main.write_bytes(main.read_bytes().replace(b"config_format: auth-targets\r\n", b""))
    error = run(main, capsys, "validate", code=2)
    assert "plugin-configuration-migration.md" in error["message"]
