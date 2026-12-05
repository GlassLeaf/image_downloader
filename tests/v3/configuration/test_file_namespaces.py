from __future__ import annotations

import pytest
import yaml

from image_downloader.configuration.document_layers import resolve_documents
from image_downloader.configuration.file_view import configuration_view, diagnosed_view, unused_variables
from image_downloader.configuration.layers import apply_overrides, resolve_application_config
from image_downloader.configuration.models import AppConfig, PluginConnections
from image_downloader.credentials.access import compile_auth_access
from image_downloader.diagnostics import diagnostic_for
from image_downloader.exceptions import ConfigurationError
from image_downloader.plugins.selection import plan_selection

PLUGIN = "com.example.gallery"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")
    return path


def configuration(tmp_path):
    main = write(tmp_path / "app.yaml", {"config_version": 2, "site_plugins": {"order": [PLUGIN]}})
    private = {
        "selection": {
            "host_groups": {"same": ["input.example.com"]},
            "origins": ["https://${selection.host_groups.same}"],
        },
        "config": {"untouched": "${host_groups.private}"},
    }
    auth = {
        "plugins": {
            PLUGIN: {
                "auth_host_groups": {"same": ["identity.example.com"]},
                "bindings": {
                    "account": {
                        "origins": ["https://${auth_host_groups.same}"],
                        "credential_access": "deny",
                        "login": "deny",
                    }
                },
                "connections": {
                    "host_groups": {"same": ["api.example.com"]},
                    "endpoints": {"api": {"origin": "https://${connections.host_groups.same}", "auth": "none"}},
                },
            }
        },
    }
    write(tmp_path / "plugin-settings" / (PLUGIN + ".yaml"), private)
    write(tmp_path / "auth.yaml", auth)
    return main, private, auth


def test_three_namespaces_are_independent_and_public_models_remain_stable(tmp_path):
    main, _, _ = configuration(tmp_path)
    resolved = resolve_application_config(main)
    config = resolved.config
    setting = config.plugin_settings[PLUGIN]
    assert setting.selection.origins == ("https://input.example.com:443",)
    assert "host_groups" not in type(setting.selection).model_fields
    assert setting.host_groups == {"same": ("api.example.com",)}
    assert setting.auth_access.host_groups == {"same": ("identity.example.com",)}
    assert setting.endpoints["api"]["origin"] == "https://${host_groups.same}"
    assert compile_auth_access(PLUGIN, setting.auth_access).sites["account"].origins == (
        "https://identity.example.com:443",
    )
    assert setting.config["untouched"] == "${host_groups.private}"
    assert plan_selection(config, "https://input.example.com/work", fallback_enabled=True).plugin_id == PLUGIN
    assert plan_selection(config, "https://api.example.com", fallback_enabled=True).plugin_id == "core.generic-html"
    view = configuration_view(resolved)[PLUGIN]
    assert view["selection"]["expressions"]["selection.origins"] == ("https://${selection.host_groups.same}",)
    assert view["selection"]["variables"]["same"]["referenced_by"] == ("selection.origins",)
    assert view["selection"]["variables"]["same"]["source"].endswith(PLUGIN + ".yaml")
    assert not view["connection"]["variables"]["same"]["usage_complete"]


@pytest.mark.parametrize(
    "expression",
    [
        "https://${host_groups.same}",
        "https://${connections.host_groups.same}",
        "https://${auth_host_groups.same}",
        "https://${config.host}",
        "https://${operation.host}",
    ],
)
def test_selection_rejects_legacy_and_other_purposes_in_physical_and_candidate_documents(tmp_path, expression):
    main, private, _ = configuration(tmp_path)
    private["selection"]["origins"] = [expression]
    path = write(tmp_path / "plugin-settings" / (PLUGIN + ".yaml"), private)
    for documents in (None, {main: yaml.safe_load(main.read_text()), path: private}):
        with pytest.raises(ConfigurationError):
            resolve_documents(
                main, None, None, require_config=True, runtime_override=None, source="explicit", documents=documents
            )


def test_legacy_auth_names_require_manual_migration(tmp_path):
    main, _, auth = configuration(tmp_path)
    plugin = auth["plugins"][PLUGIN]
    plugin["host_groups"] = plugin.pop("auth_host_groups")
    write(tmp_path / "auth.yaml", auth)
    with pytest.raises(ConfigurationError) as captured:
        resolve_application_config(main)
    assert diagnostic_for(captured.value).details["kind"] == "configuration_namespace_migration"
    assert "plugin-configuration-migration.md" in str(captured.value)


def test_scope_arrays_replace_and_connections_do_not_retarget_selection(tmp_path):
    main, _, _ = configuration(tmp_path)
    profile = tmp_path / "profiles/work"
    write(profile / "app.yaml", {})
    write(
        profile / "plugin-settings" / (PLUGIN + ".yaml"),
        {
            "selection": {"host_groups": {"same": ["profile.example.com"]}},
        },
    )
    write(
        profile / "auth.yaml",
        {
            "plugins": {
                PLUGIN: {
                    "connections": {"host_groups": {"same": ["other-api.example.com"]}},
                }
            }
        },
    )
    resolved = resolve_application_config(main, profile="work")
    setting = resolved.config.plugin_settings[PLUGIN]
    assert setting.selection.origins == ("https://profile.example.com:443",)
    assert setting.host_groups["same"] == ("other-api.example.com",)
    overridden = resolve_application_config(
        main,
        profile="work",
        runtime_override={
            "plugin_settings": {PLUGIN: {"host_groups": {"same": ["operation-api.example.com"]}}},
        },
    )
    assert overridden.config.plugin_settings[PLUGIN].selection.origins == setting.selection.origins
    with pytest.raises(ConfigurationError, match="routing"):
        resolve_application_config(main, runtime_override={"plugin_settings": {PLUGIN: {"selection": {"origins": []}}}})


@pytest.mark.parametrize("groups", [{}, {"same": []}])
def test_selection_does_not_fall_back_to_connection_groups(tmp_path, groups):
    main, private, _ = configuration(tmp_path)
    private["selection"]["host_groups"] = groups
    write(tmp_path / "plugin-settings" / (PLUGIN + ".yaml"), private)
    with pytest.raises(ConfigurationError):
        resolve_application_config(main)


def test_programmatic_api_retains_legacy_expressions_and_model_fields():
    config = AppConfig.model_validate(
        {
            "site_plugins": {"order": [PLUGIN]},
            "plugin_settings": {
                PLUGIN: {
                    "host_groups": {"same": ["legacy.example.com"]},
                    "selection": {"origins": ["https://${host_groups.same}"]},
                }
            },
        }
    )
    assert plan_selection(config, "https://legacy.example.com", fallback_enabled=True).plugin_id == PLUGIN
    with pytest.raises(ConfigurationError, match="routing"):
        apply_overrides(config, {"plugin_settings": {PLUGIN: {"host_groups": {"same": ["changed.example.com"]}}}})


def test_legacy_intermediate_exception_cannot_read_physical_files(tmp_path):
    main, _, _ = configuration(tmp_path)
    with pytest.raises(ConfigurationError, match="in memory"):
        resolve_documents(
            main, None, None, require_config=True, runtime_override=None, source="explicit", legacy_intermediate=True
        )


@pytest.mark.parametrize("purpose", ["auth", "connection"])
@pytest.mark.parametrize("reference", ["host_groups.same", "selection.host_groups.same"])
def test_auth_and_connection_file_references_reject_other_namespaces_with_location(tmp_path, purpose, reference):
    main, _, auth = configuration(tmp_path)
    plugin = auth["plugins"][PLUGIN]
    expression = "https://${" + reference + "}"
    if purpose == "auth":
        plugin["bindings"]["account"]["origins"] = [expression]
    else:
        plugin["connections"]["endpoints"]["api"]["origin"] = expression
    write(tmp_path / "auth.yaml", auth)
    with pytest.raises(ConfigurationError) as captured:
        resolve_application_config(main)
    details = diagnostic_for(captured.value).details
    assert details["source"] == "app:auth.yaml" and details["plugin_id"] == PLUGIN
    assert details["line"] > 3 and details["column"] > 1


def test_unknown_selection_keys_report_allowed_keys_and_safe_file_location(tmp_path):
    from image_downloader.commands.errors import _error_payload

    main, private, _ = configuration(tmp_path)
    private["selection"]["SECRET_TYPO_CANARY"] = "DO_NOT_PRINT"
    write(tmp_path / "plugin-settings" / (PLUGIN + ".yaml"), private)
    with pytest.raises(ConfigurationError) as captured:
        resolve_application_config(main)
    payload = _error_payload(captured.value, operation="config")
    assert payload["details"]["allowed_keys"] == ("host_groups", "origins")
    assert payload["details"]["plugin_id"] == PLUGIN
    assert payload["details"]["line"] > 1
    assert "CANARY" not in str(payload) and "DO_NOT_PRINT" not in str(payload)


def test_usage_is_independent_and_author_endpoint_usage_requires_static_composition(tmp_path):
    main, _, auth = configuration(tmp_path)
    auth["plugins"][PLUGIN]["connections"]["host_groups"]["author"] = ["static.example.net"]
    write(tmp_path / "auth.yaml", auth)
    resolved = resolve_application_config(main)
    assert not unused_variables(configuration_view(resolved))
    connections = PluginConnections.model_validate(
        {
            "endpoints": {
                "api": {"origin": "https://${host_groups.same}", "auth": "none"},
                "author": {"origin": "https://${host_groups.author}", "auth": "none"},
            }
        }
    )
    view = diagnosed_view(resolved, {PLUGIN: connections})
    assert not unused_variables(view)
    assert view[PLUGIN]["connection"]["variables"]["author"]["referenced_by"] == ["endpoints.author.origin"]
    assert view[PLUGIN]["selection"]["variables"]["same"]["usage_complete"]


def test_site_selection_overrides_are_late_and_do_not_change_authentication(tmp_path):
    main, _, _ = configuration(tmp_path)
    target = write(
        tmp_path / "sites/input.example.com/plugin-settings" / (PLUGIN + ".yaml"),
        {
            "selection": {"host_groups": {"same": ["site.example.org"]}},
        },
    )
    resolved = resolve_application_config(main, site="input.example.com")
    setting = resolved.config.plugin_settings[PLUGIN]
    assert setting.selection.origins == ("https://site.example.org:443",)
    assert setting.auth_access.host_groups["same"] == ("identity.example.com",)
    assert configuration_view(resolved)[PLUGIN]["selection"]["variables"]["same"]["source"] == str(target)
