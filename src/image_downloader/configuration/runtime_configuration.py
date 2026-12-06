"""Complete, immutable user-file configuration including authentication permissions."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

from ..credentials.access import ResolvedAuthAccess
from ..diagnostics import diagnostic_for
from ..exceptions import ConfigurationError
from ..immutable import freeze_json, thaw_json
from .auth_origins import OriginMatcher
from .documents import document_error, validate_document
from .file_origins import compile_selections, runtime_endpoints
from .models import AppConfig, PluginAuthAccess, SiteAuthAccess, _valid_plugin_id
from .resolution import ConfigurationLayer, ResolvedApplicationConfig
from .runtime_documents import AuthPermissions, RuntimeAccessPatch, RuntimeBindingDocument
from .runtime_origins import locate_error, resolve_auth_origins


@dataclass(frozen=True, slots=True)
class RuntimeBinding:
    name: str
    site: SiteAuthAccess
    auth_use: Literal["allow", "deny"]
    target: str | None = None
    credential_set: str | None = None
    bound: bool = True
    configured_permissions: AuthPermissions | None = field(default=None, kw_only=True)

    @property
    def permissions(self) -> AuthPermissions:
        return self.configured_permissions or AuthPermissions(
            credential_access=self.site.credential_access or ("allow" if self.site.provides_credentials else "deny"),
            login=self.site.login_policy,
            auth_use=self.auth_use,
        )

    def access(self, plugin_id: str) -> ResolvedAuthAccess:
        return ResolvedAuthAccess(plugin_id, self.name, self.site)

    def session_id(self, profile: str, plugin_id: str) -> str:
        value = {
            "profile": profile,
            "plugin_id": plugin_id,
            "binding": self.name,
            "origins": sorted(self.site.origins),
            "credentials": sorted(self.site.secrets.items()),
        }
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        return hashlib.sha256(b"image-downloader.auth-session.v1\0" + encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class RuntimeConfiguration:
    config: AppConfig
    main_config_path: Path | None
    config_root: Path
    source: Literal["defaults", "user", "explicit"]
    selected_profile: str
    layers: tuple[ConfigurationLayer, ...]
    origins: Mapping[str, str]
    bindings: Mapping[str, Mapping[str, RuntimeBinding]]
    plugin_documents: Mapping[str, Any]
    shared_auth: Mapping[str, Any]
    file_configuration: Mapping[str, Any]
    auth_replacements: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    auth_patches: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        for name in (
            "origins",
            "bindings",
            "plugin_documents",
            "shared_auth",
            "file_configuration",
            "auth_replacements",
            "auth_patches",
        ):
            object.__setattr__(self, name, freeze_json(getattr(self, name)))
        object.__setattr__(self, "layers", tuple(self.layers))

    @property
    def main_config_kind(self) -> str:
        return {"defaults": "package_defaults", "user": "fixed_user", "explicit": "explicit"}[self.source]

    def binding_for(self, plugin_id: str, url: str) -> RuntimeBinding:
        from ..transport.metadata import _request_origin

        for changes in (self.auth_replacements, self.auth_patches):
            if changes and set(changes) != {plugin_id}:
                raise document_error("authentication_override", "authentication change must target the selected plugin")
        documents = cast(dict[str, Any], thaw_json(self.plugin_documents))
        setting = documents.setdefault(plugin_id, {})
        bindings = setting.setdefault("auth", {}).setdefault("bindings", {})
        for name, value in self.auth_replacements.get(plugin_id, {}).items():
            if value is None:
                bindings.pop(name, None)
            else:
                bindings[name] = thaw_json(value)
        compiled = compile_bindings(plugin_id, setting, self.shared_auth)
        origin = _request_origin(url)
        matched = next(
            (value for value in compiled.values() if OriginMatcher.compile(value.site.origins).matches(origin)),
            None,
        )
        selected = matched or RuntimeBinding(
            origin,
            SiteAuthAccess(origins=(origin,), credential_access="deny", login="deny", mode="anonymous"),
            "deny",
            bound=False,
        )
        patch = self.auth_patches.get(plugin_id)
        if patch is not None and matched is None:
            raise document_error("authentication_override", "authentication policy patch requires a selected binding")
        if patch is not None:
            checked = RuntimeAccessPatch.model_validate(thaw_json(patch))
            site = selected.site.model_dump(warnings=False)
            permissions = selected.permissions.model_dump()
            for key in ("credential_access", "login"):
                if key in checked.model_fields_set:
                    permissions[key] = getattr(checked, key)
            if checked.auth_use is not None:
                permissions["auth_use"] = checked.auth_use
            configured = AuthPermissions.model_validate(permissions)
            site["credential_access"] = "allow" if configured.credential_access == "allow" else "deny"
            site["login"] = configured.login
            if checked.session is not None and "persistence" in checked.session.model_fields_set:
                site["mode"] = "anonymous" if checked.session.persistence == "ephemeral" else "standard"
            selected = replace(
                selected,
                site=SiteAuthAccess.model_validate(site),
                auth_use="allow" if configured.auth_use == "allow" else "deny",
                configured_permissions=configured,
            )
        return selected


def compile_bindings(
    plugin_id: str, setting: Mapping[str, Any], shared: Mapping[str, Any]
) -> Mapping[str, RuntimeBinding]:
    groups = shared.get("auth_host_groups", {})
    targets = shared.get("targets", {})
    sets = setting.get("credentials", {})
    auth = setting.get("auth", {})
    default = auth.get("defaults", {}).get("session", {}).get("persistence", "persistent")
    result: dict[str, RuntimeBinding] = {}
    for name, raw in auth.get("bindings", {}).items():
        checked = RuntimeBindingDocument.model_validate(
            validate_document(RuntimeBindingDocument, cast(Mapping[str, Any], thaw_json(raw)))
        )
        if checked.target is not None and checked.target not in targets:
            raise document_error(f"auth.bindings.{name}.target", "authentication target is undefined")
        if checked.credentials is not None and checked.credentials not in sets:
            raise document_error(f"auth.bindings.{name}.credentials", "credential set is undefined")
        expressions = targets[checked.target]["origins"] if checked.target is not None else checked.origins
        assert expressions is not None
        origins = resolve_auth_origins(expressions, groups, f"auth.bindings.{name}.origins")
        persistence = (
            checked.session.persistence
            if checked.session is not None and "persistence" in checked.session.model_fields_set
            else default
        )
        site = SiteAuthAccess(
            origins=origins,
            secrets=sets[checked.credentials] if checked.credentials is not None else {},
            credential_access="allow" if checked.access.credential_access == "allow" else "deny",
            login=checked.access.login,
            mode="anonymous" if persistence == "ephemeral" else "standard",
        )
        matcher = OriginMatcher.compile(origins)
        if any(matcher.overlaps(OriginMatcher.compile(previous.site.origins)) for previous in result.values()):
            raise document_error(f"auth.bindings.{name}.origins", "authentication binding ranges must not overlap")
        result[name] = RuntimeBinding(
            name,
            site,
            "allow" if checked.access.auth_use == "allow" else "deny",
            checked.target,
            checked.credentials,
            configured_permissions=checked.access,
        )
    return MappingProxyType(result)


def build_runtime_configuration(
    resolved: ResolvedApplicationConfig, plugins: Mapping[str, Any], shared: Mapping[str, Any]
) -> RuntimeConfiguration:
    from .file_view import build_view
    from .resolution import _validate_effective_auth_access, validate_config

    data = resolved.config.model_dump(by_alias=True, warnings=False)
    selections = {key: value.get("selection", {}) for key, value in plugins.items()}
    bindings = {}
    old_auth: dict[str, Any] = {"plugins": {}}
    for plugin_id, document in plugins.items():
        try:
            compiled = compile_bindings(plugin_id, document, shared)
        except ConfigurationError as error:
            diagnostic = diagnostic_for(error)
            field = str(diagnostic.details.get("field", "auth")) if diagnostic else "auth"
            locate_error(error, resolved.origins, field, prefix=f"plugin_settings.{plugin_id}.")
            raise
        bindings[plugin_id] = compiled
        setting = {
            key: deepcopy_value(value)
            for key, value in document.items()
            if key not in {"connections", "auth", "credentials"}
        }
        connection = document.get("connections", {})
        setting.update(deepcopy_value(connection))
        if "endpoints" in setting:
            setting["endpoints"] = runtime_endpoints(setting["endpoints"])
        setting["auth_access"] = PluginAuthAccess(
            sites={name: item.site for name, item in compiled.items()}, host_groups={}
        ).model_dump(warnings=False)
        data["plugin_settings"][plugin_id] = setting
        old_auth["plugins"][plugin_id] = {
            "connections": deepcopy_value(connection),
            "auth_host_groups": deepcopy_value(shared.get("auth_host_groups", {})),
            "bindings": {
                name: {
                    "origins": shared["targets"][item.target]["origins"]
                    if item.target is not None
                    else document["auth"]["bindings"][name]["origins"]
                }
                for name, item in compiled.items()
            },
        }
    compile_selections(data)
    config = _validate_effective_auth_access(validate_config(data))
    view = cast(dict[str, Any], thaw_json(build_view(selections, old_auth, config, resolved.origins)))
    for plugin_id, compiled in bindings.items():
        view[plugin_id]["auth"]["scope"] = "shared"
        for purpose, prefix in (("connection", "connections.host_groups."), ("auth", "auth_host_groups.")):
            for name, variable in view[plugin_id][purpose]["variables"].items():
                field = prefix + name if purpose == "auth" else f"plugin_settings.{plugin_id}." + prefix + name
                variable["source"] = resolved.origins.get(field, "schema default")
        for name, item in compiled.items():
            field = (
                f"targets.{item.target}.origins"
                if item.target is not None
                else f"plugin_settings.{plugin_id}.auth.bindings.{name}.origins"
            )
            view[plugin_id]["auth"]["expression_sources"][f"bindings.{name}.origins"] = resolved.origins.get(
                field, "schema default"
            )
        view[plugin_id]["authentication"] = {
            name: {
                "target": item.target,
                "credential_set": item.credential_set,
                "credential_names": sorted(item.site.secrets),
                "origins": list(item.site.origins),
                **item.permissions.model_dump(),
                "approval_state": {
                    key: "not_evaluated" if value == "ask" else "not_required"
                    for key, value in item.permissions.model_dump().items()
                },
                "persistence": "ephemeral" if item.site.mode == "anonymous" else "persistent",
                "session_id": item.session_id(resolved.selected_profile, plugin_id),
            }
            for name, item in compiled.items()
        }
    return RuntimeConfiguration(
        config,
        resolved.main_config_path,
        resolved.config_root,
        resolved.source,
        resolved.selected_profile,
        resolved.layers,
        resolved.origins,
        MappingProxyType(bindings),
        cast(Mapping[str, Any], freeze_json(plugins)),
        cast(Mapping[str, Any], freeze_json(shared)),
        cast(Mapping[str, Any], freeze_json(view)),
    )


def deepcopy_value(value: Any) -> Any:
    return thaw_json(freeze_json(value))


def validate_runtime_auth_changes(replacements: Mapping[str, Any] | None, patches: Mapping[str, Any] | None) -> None:
    from .runtime_documents import named_entries

    for changes in (replacements, patches):
        if changes is not None and (
            not isinstance(changes, Mapping)
            or any(not isinstance(key, str) or not _valid_plugin_id(key) for key in changes)
        ):
            raise document_error("authentication_override", "authentication changes require a mapping of plugin IDs")
    for entries in (replacements or {}).values():
        if not isinstance(entries, Mapping):
            raise document_error("authentication_override", "binding replacements must be a mapping")
        named_entries(entries)
        for value in entries.values():
            if value is not None:
                validate_document(RuntimeBindingDocument, value)
    for patch in (patches or {}).values():
        validate_document(RuntimeAccessPatch, patch)


def apply_runtime_overrides(
    configuration: RuntimeConfiguration,
    override: Mapping[str, Any] | None = None,
    *,
    auth_replacements: Mapping[str, Any] | None = None,
    auth_patches: Mapping[str, Any] | None = None,
) -> RuntimeConfiguration:
    from .resolution import apply_overrides

    validate_runtime_auth_changes(auth_replacements, auth_patches)
    if override and isinstance(override.get("plugin_settings"), Mapping):
        for setting in override["plugin_settings"].values():
            if isinstance(setting, Mapping) and "auth_access" in setting:
                raise document_error("auth_access", "use auth_replacements or auth_patches with the runtime API")
    config = apply_overrides(configuration.config, override) if override else configuration.config
    origins = dict(configuration.origins)
    if override:
        from .provenance import _record_origins

        _record_origins(
            origins, override, "runtime override", configuration.config.model_dump(by_alias=True, warnings=False)
        )
    return replace(
        configuration,
        config=config,
        origins=origins,
        auth_replacements=cast(
            Mapping[str, Any],
            freeze_json(configuration.auth_replacements if auth_replacements is None else auth_replacements),
        ),
        auth_patches=cast(
            Mapping[str, Any], freeze_json(configuration.auth_patches if auth_patches is None else auth_patches)
        ),
    )
