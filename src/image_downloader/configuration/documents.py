"""File-format v2 models, independent of the stable runtime/Python schema."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from functools import cache
from typing import Any, Literal

from pydantic import Field, StrictBool, StrictInt, StrictStr, ValidationError, field_validator

from .._diagnostic import classified
from ..diagnostics import configuration_error, validation_diagnostic
from ..exceptions import ConfigurationError
from ..immutable import thaw_json
from .file_origins import MIGRATION_GUIDE, file_origins, runtime_endpoints, runtime_origin
from .host_groups import normalize_host_groups
from .merging import deep_merge
from .models import (
    AppConfig,
    AuthenticationPolicy,
    PluginDownloadPolicy,
    PluginSelection,
    SiteAuthAccess,
    StrictModel,
    _valid_plugin_id,
)
from .plugin_layers import partial_plugin_layer


class SessionDocument(StrictModel):
    persistence: Literal["persistent", "ephemeral"] = "persistent"


class AuthDefaultsDocument(StrictModel):
    session: SessionDocument = Field(default_factory=SessionDocument)


class BindingDocument(StrictModel):
    origins: tuple[StrictStr, ...]
    credentials: Mapping[StrictStr, StrictStr] = Field(default_factory=dict)
    credential_access: Literal["allow", "deny"]
    login: Literal["allow", "ask", "deny"]
    session: SessionDocument | None = None

    @field_validator("session", mode="before")
    @classmethod
    def no_null_session(cls, value: object) -> object:
        if value is None:
            raise classified(
                ValueError("omit session to inherit the default persistence"),
                "core_constraint_e7d746f347ee",
                phase="configuration",
            )
        return value

    @field_validator("origins", mode="before")
    @classmethod
    def valid_origins(cls, value: object) -> tuple[str, ...]:
        return SiteAuthAccess.exact_origins(value)

    @field_validator("credentials")
    @classmethod
    def valid_credentials(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        return SiteAuthAccess.valid_references(value)

    def runtime(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "origins": self.origins,
            "secrets": dict(self.credentials),
            "credential_access": self.credential_access,
            "login": self.login,
        }
        if self.session is not None and "persistence" in self.session.model_fields_set:
            result["mode"] = "anonymous" if self.session.persistence == "ephemeral" else "standard"
        return result


class AccessPatchDocument(StrictModel):
    credential_access: Literal["allow", "deny"] | None = None
    login: Literal["allow", "ask", "deny"] | None = None
    session: SessionDocument | None = None

    @field_validator("credential_access", "login", "session", mode="before")
    @classmethod
    def no_explicit_null(cls, value: object) -> object:
        if value is None:
            raise classified(
                ValueError("explicit null is not an authentication policy"),
                "core_constraint_f06c3411f796",
                phase="configuration",
            )
        return value


class LegacyPluginDocument(StrictModel):
    enabled: StrictBool = True
    selection: PluginSelection = Field(default_factory=PluginSelection)
    config: Mapping[str, Any] = Field(default_factory=dict)
    download_policy: PluginDownloadPolicy = Field(default_factory=PluginDownloadPolicy)


class SelectionDocument(StrictModel):
    origins: tuple[StrictStr, ...] = ()
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)

    @field_validator("origins", mode="before")
    @classmethod
    def valid_origins(cls, value: object) -> tuple[str, ...]:
        return file_origins(value, "selection")

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, tuple[str, ...]]:
        return normalize_host_groups(value)


class PluginDocument(StrictModel):
    enabled: StrictBool = True
    selection: SelectionDocument = Field(default_factory=SelectionDocument)
    config: Mapping[str, Any] = Field(default_factory=dict)
    download_policy: PluginDownloadPolicy = Field(default_factory=PluginDownloadPolicy)


class FileBindingDocument(BindingDocument):
    @field_validator("origins", mode="before")
    @classmethod
    def valid_origins(cls, value: object) -> tuple[str, ...]:
        return file_origins(value, "auth")

    def runtime(self) -> dict[str, Any]:
        value = super().runtime()
        value["origins"] = tuple(runtime_origin(item, "auth") for item in self.origins)
        return value


class LegacyConnectionsDocument(StrictModel):
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)
    authentication: AuthenticationPolicy = Field(default_factory=AuthenticationPolicy)
    endpoints: Mapping[StrictStr, Mapping[str, Any]] = Field(default_factory=dict)

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, tuple[str, ...]]:
        return normalize_host_groups(value)


class ConnectionsDocument(LegacyConnectionsDocument):
    @field_validator("endpoints")
    @classmethod
    def valid_endpoints(cls, value: Mapping[str, Mapping[str, Any]]) -> Mapping[str, Mapping[str, Any]]:
        runtime_endpoints(value)
        return value


class LegacyPluginAuthDocument(StrictModel):
    defaults: AuthDefaultsDocument = Field(default_factory=AuthDefaultsDocument)
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)
    bindings: Mapping[StrictStr, BindingDocument | None] = Field(default_factory=dict)
    connections: LegacyConnectionsDocument = Field(default_factory=LegacyConnectionsDocument)

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, tuple[str, ...]]:
        return normalize_host_groups(value)

    @field_validator("bindings")
    @classmethod
    def valid_names(cls, value: Mapping[str, BindingDocument | None]) -> Mapping[str, BindingDocument | None]:
        if any(not name or name != name.strip() or not name.isprintable() for name in value):
            raise classified(
                ValueError("binding names must be non-empty printable names without surrounding whitespace"),
                "core_constraint_176da4ca8b1f",
                phase="configuration",
            )
        return value


class PluginAuthDocument(StrictModel):
    defaults: AuthDefaultsDocument = Field(default_factory=AuthDefaultsDocument)
    auth_host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)
    bindings: Mapping[StrictStr, FileBindingDocument | None] = Field(default_factory=dict)
    connections: ConnectionsDocument = Field(default_factory=ConnectionsDocument)

    @field_validator("auth_host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, tuple[str, ...]]:
        return normalize_host_groups(value)

    @field_validator("bindings")
    @classmethod
    def valid_names(cls, value: Mapping[str, FileBindingDocument | None]) -> Mapping[str, FileBindingDocument | None]:
        LegacyPluginAuthDocument.valid_names(value)
        return value


class SmtpAuthDocument(StrictModel):
    credential_reference: StrictStr | None = None

    @field_validator("credential_reference")
    @classmethod
    def valid_reference(cls, value: str | None) -> str | None:
        from .models import Email

        return Email.smtp_reference(value)


class AuthExecutionDocument(StrictModel):
    auth_refresh_attempts: StrictInt = Field(1, ge=0)


class AuthDocument(StrictModel):
    plugins: Mapping[StrictStr, PluginAuthDocument] = Field(default_factory=dict)
    smtp: SmtpAuthDocument = Field(default_factory=SmtpAuthDocument)
    execution: AuthExecutionDocument = Field(default_factory=AuthExecutionDocument)

    @field_validator("plugins")
    @classmethod
    def valid_ids(cls, value: Mapping[str, PluginAuthDocument]) -> Mapping[str, PluginAuthDocument]:
        if any(not _valid_plugin_id(key) for key in value):
            raise classified(
                ValueError("plugin IDs must be reverse-DNS identifiers"),
                "core_constraint_2b0fc3cecd2d",
                phase="configuration",
            )
        return value


def document_error(field: str, message: str, *, kind: str = "configuration_value") -> ConfigurationError:
    return configuration_error(message, kind, field=field)


class LegacyAuthDocument(StrictModel):
    plugins: Mapping[StrictStr, LegacyPluginAuthDocument] = Field(default_factory=dict)
    smtp: SmtpAuthDocument = Field(default_factory=SmtpAuthDocument)
    execution: AuthExecutionDocument = Field(default_factory=AuthExecutionDocument)

    @field_validator("plugins")
    @classmethod
    def valid_ids(
        cls, value: Mapping[StrictStr, LegacyPluginAuthDocument]
    ) -> Mapping[StrictStr, LegacyPluginAuthDocument]:
        if any(not _valid_plugin_id(key) for key in value):
            raise ValueError("plugin IDs must be reverse-DNS identifiers")
        return value


def validate_document(model: type[StrictModel], raw: Mapping[str, Any]) -> dict[str, Any]:
    _file_reference_locations(model, raw)
    try:
        result = thaw_json(model.model_validate(raw).model_dump(exclude_unset=True, warnings=False))
        assert isinstance(result, dict)
        return result
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        error = validation_diagnostic(issue, model=model)
        error._core_configuration_path = tuple(str(part) for part in issue["loc"])
        raise error from exc


def _file_reference_locations(model: type[StrictModel], raw: Mapping[str, Any]) -> None:
    """Locate rejected file expressions without inspecting arbitrary plugin config."""
    from .file_origins import HostPurpose

    locate = getattr(model, "file_reference_locations", None)
    entries: list[tuple[tuple[str, ...], object, HostPurpose]] = locate(raw) if callable(locate) else []
    if model is PluginDocument and isinstance(raw.get("selection"), Mapping):
        entries.append((("selection", "origins"), raw["selection"].get("origins", ()), "selection"))
    elif model is FileBindingDocument:
        entries.append((("origins",), raw.get("origins", ()), "auth"))
    elif model is AuthDocument and isinstance(raw.get("plugins"), Mapping):
        for plugin_id, plugin in raw["plugins"].items():
            if not isinstance(plugin, Mapping):
                continue
            bindings = plugin.get("bindings", {})
            if isinstance(bindings, Mapping):
                entries.extend(
                    (("plugins", plugin_id, "bindings", name, "origins"), binding.get("origins", ()), "auth")
                    for name, binding in bindings.items()
                    if isinstance(binding, Mapping)
                )
            connection = plugin.get("connections", {})
            endpoints = connection.get("endpoints", {}) if isinstance(connection, Mapping) else {}
            if isinstance(endpoints, Mapping):
                entries.extend(
                    (
                        ("plugins", plugin_id, "connections", "endpoints", name, "origin"),
                        endpoint.get("origin", ()),
                        "connection",
                    )
                    for name, endpoint in endpoints.items()
                    if isinstance(endpoint, Mapping)
                )
    for location, origins, purpose in entries:
        values = (origins,) if isinstance(origins, str) else origins
        for value in values if isinstance(values, (tuple, list)) else ():
            if not isinstance(value, str):
                continue
            try:
                runtime_origin(value, purpose)
            except ConfigurationError as error:
                error._core_configuration_path = tuple(str(part) for part in location)
                raise


def validate_app_document(
    raw: Mapping[str, Any],
    *,
    main: bool,
    role: str,
    require_selection_review: bool = True,
) -> dict[str, Any]:
    data = dict(raw)
    if "config_format" in data:
        raise document_error("config_format", "use load_runtime_configuration() for auth-targets configuration")
    if main:
        version = data.pop("config_version", None)
        if type(version) is not int or version != 2:
            raise document_error(
                "config_version",
                "configuration format 2 is required; use 'config migrate'",
                kind="configuration_version",
            )
        selection = data.get("site_plugins")
        if require_selection_review and (not isinstance(selection, Mapping) or "order" not in selection):
            raise classified(
                ConfigurationError(
                    "explicit site_plugins.order is required; see docs/v3/how-to/plugin-security-migration.md"
                ),
                "plugin_selection_review_required",
                {},
                field="site_plugins.order",
                phase="configuration",
            )
    forbidden = {"plugin_settings", "config_version"}
    if role != "app":
        forbidden.update({"profile", "storage", "plugins"})
    if role == "site":
        forbidden.add("security")
    for key in forbidden.intersection(data):
        raise document_error(key, "field is not allowed in this application document", kind="configuration_layer")
    network = data.get("network")
    if isinstance(network, Mapping) and "auth_refresh_attempts" in network:
        raise document_error("network.auth_refresh_attempts", "use auth.yaml execution.auth_refresh_attempts")
    notification = data.get("notification")
    email = notification.get("email") if isinstance(notification, Mapping) else None
    if isinstance(email, Mapping) and {"credential_reference", "username", "credential_service"}.intersection(email):
        raise document_error("notification.email", "SMTP credentials belong in auth.yaml")
    validate_partial_runtime(data)
    return data


def validate_partial_runtime(raw: Mapping[str, Any]) -> None:
    """Validate supplied fields independently; cross-field checks run after merging."""
    from pydantic import BaseModel

    def visit(model: type[BaseModel], value: Mapping[str, Any], prefix: tuple[str, ...]) -> None:
        fields = {field.alias or name: (name, field) for name, field in model.model_fields.items()}
        for key, item in value.items():
            path = (*prefix, key if isinstance(key, str) else "<unknown>")
            entry = fields.get(key)
            if entry is None:
                error = validation_diagnostic({"type": "extra_forbidden", "loc": path}, model=AppConfig)
                error._core_configuration_path = path
                raise error
            name, info = entry
            annotation = info.annotation
            if isinstance(annotation, type) and issubclass(annotation, BaseModel) and isinstance(item, Mapping):
                visit(annotation, item, path)
                continue
            try:
                _field_validator(model, name).validate_python(item)
                if model is AppConfig.model_fields["output"].annotation:
                    model.model_validate({key: item})
            except ValidationError as exc:
                issue = exc.errors(include_input=False)[0]
                issue["loc"] = (*path, *issue["loc"])
                raise validation_diagnostic(issue, model=AppConfig) from exc

    visit(AppConfig, raw, ())


@cache
def _field_validator(model: type[StrictModel], name: str) -> Any:
    """Use the runtime field's constraints and custom validators, without model checks."""
    from pydantic_core import SchemaValidator

    schema = model.__pydantic_core_schema__
    definitions = []
    while schema["type"] != "model-fields":
        if schema["type"] == "definitions":
            definitions.extend(schema["definitions"])
        schema = schema["schema"]
    field_schema = schema["fields"][name]["schema"]
    if definitions:
        field_schema = {"type": "definitions", "schema": field_schema, "definitions": definitions}
    return SchemaValidator(field_schema)


def validate_auth_document(raw: Mapping[str, Any], *, site: bool, legacy_intermediate: bool = False) -> dict[str, Any]:
    if not legacy_intermediate:
        for plugin_id, plugin in raw.get("plugins", {}).items() if isinstance(raw.get("plugins"), Mapping) else ():
            if isinstance(plugin, Mapping) and "host_groups" in plugin:
                error = document_error(
                    "plugins.<id>.auth_host_groups",
                    f"authentication host_groups was renamed to auth_host_groups; see {MIGRATION_GUIDE}",
                    kind="configuration_namespace_migration",
                )
                error._core_configuration_path = ("plugins", str(plugin_id), "host_groups")
                raise error
    data = validate_document(LegacyAuthDocument if legacy_intermediate else AuthDocument, raw)
    if site and "smtp" in data:
        raise document_error("smtp", "SMTP credential selection is not allowed in a site layer")
    for plugin_id, plugin in data.get("plugins", {}).items():
        if site and set(plugin) - {"connections"}:
            raise document_error("plugins." + plugin_id, "site layers allow only connection policy overrides")
        connections = plugin.get("connections", {})
        partial_plugin_layer(
            {
                "plugin_settings": {
                    plugin_id: {
                        "authentication": connections.get("authentication", {}),
                        "endpoints": connections.get("endpoints", {})
                        if legacy_intermediate
                        else runtime_endpoints(connections.get("endpoints", {})),
                    }
                }
            }
        )
    return data


def merge_auth(base: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    """Deep-merge policy, but replace/delete identity bindings atomically."""
    result = deep_merge(base, incoming)
    for plugin_id, plugin in incoming.get("plugins", {}).items():
        if "bindings" not in plugin:
            continue
        bindings = deepcopy(dict(base.get("plugins", {}).get(plugin_id, {}).get("bindings", {})))
        for name, binding in plugin["bindings"].items():
            if binding is None:
                bindings.pop(name, None)
            else:
                bindings[name] = deepcopy(binding)
        result["plugins"][plugin_id]["bindings"] = bindings
    return result


def auth_runtime(raw: Mapping[str, Any], *, partial: bool = False, legacy_intermediate: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {"plugin_settings": {}}
    if "smtp" in raw:
        result["notification"] = {"email": dict(raw["smtp"])}
    if "execution" in raw:
        result["network"] = dict(raw["execution"])
    for plugin_id, plugin in raw.get("plugins", {}).items():
        settings = deepcopy(plugin.get("connections", {}))
        if not legacy_intermediate and "endpoints" in settings:
            settings["endpoints"] = runtime_endpoints(settings["endpoints"])
        session = plugin.get("defaults", {}).get("session", {})
        persistence = session.get("persistence", "persistent")
        access: dict[str, Any] = {}
        if not partial or "persistence" in session:
            access["mode"] = "anonymous" if persistence == "ephemeral" else "standard"
        group_key = "host_groups" if legacy_intermediate else "auth_host_groups"
        if not partial or group_key in plugin:
            access["host_groups"] = deepcopy(plugin.get(group_key, {}))
        if not partial or "bindings" in plugin:
            access["sites"] = {
                name: None
                if value is None
                else (BindingDocument if legacy_intermediate else FileBindingDocument).model_validate(value).runtime()
                for name, value in plugin.get("bindings", {}).items()
            }
        if access:
            settings["auth_access"] = access
        result["plugin_settings"][plugin_id] = settings
    return result
