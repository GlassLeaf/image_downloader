"""User-file authentication targets, separate from the stable Python models."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any, Literal

from pydantic import Field, StrictBool, StrictStr, field_validator, model_validator

from .documents import (
    AuthDefaultsDocument,
    AuthExecutionDocument,
    SessionDocument,
    SmtpAuthDocument,
)
from .file_origins import file_origins, runtime_endpoints
from .host_groups import normalize_host_groups
from .merging import deep_merge
from .models import AuthenticationPolicy, PluginDownloadPolicy, SiteAuthAccess, StrictModel

FORMAT = "auth-targets"
GUIDE = "docs/v3/how-to/plugin-configuration-migration.md"


def named_entries(value: Mapping[str, Any]) -> Mapping[str, Any]:
    if any(not isinstance(name, str) or not name or name != name.strip() or not name.isprintable() for name in value):
        raise ValueError("names must be non-empty printable strings without surrounding whitespace")
    return value


class RuntimeFileDocument(StrictModel):
    @classmethod
    def file_reference_locations(cls, raw: Mapping[str, Any]) -> list[Any]:
        return runtime_reference_locations(cls, raw)


class AuthTargetDocument(RuntimeFileDocument):
    origins: tuple[StrictStr, ...]

    @field_validator("origins", mode="before")
    @classmethod
    def origins_valid(cls, value: object) -> tuple[str, ...]:
        return file_origins(value, "auth")


class AuthPermissions(StrictModel):
    credential_access: Literal["allow", "ask", "deny"]
    login: Literal["allow", "ask", "deny"]
    auth_use: Literal["allow", "ask", "deny"]


class RuntimeBindingDocument(RuntimeFileDocument):
    target: StrictStr | None = None
    origins: tuple[StrictStr, ...] | None = None
    credentials: StrictStr | None = None
    access: AuthPermissions
    session: SessionDocument | None = None

    @field_validator("origins", mode="before")
    @classmethod
    def origins_valid(cls, value: object) -> tuple[str, ...]:
        return file_origins(value, "auth")

    @field_validator("target", "origins", "credentials", "session", mode="before")
    @classmethod
    def no_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("omit an optional binding member instead of specifying null")
        return value

    @field_validator("target", "credentials")
    @classmethod
    def reference_valid(cls, value: str | None) -> str | None:
        if value is not None:
            named_entries({value: None})
        return value

    @model_validator(mode="after")
    def exclusive_target(self) -> RuntimeBindingDocument:
        if (self.target is None) == (self.origins is None):
            raise ValueError("binding requires exactly one of target or origins")
        return self


class RuntimeAuthDocument(StrictModel):
    defaults: AuthDefaultsDocument = Field(default_factory=AuthDefaultsDocument)
    bindings: Mapping[StrictStr, RuntimeBindingDocument | None] = Field(default_factory=dict)

    @field_validator("bindings")
    @classmethod
    def names_valid(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        return named_entries(value)


def file_host_groups(value: object) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        normalize_host_groups(value)  # classified, fixed host-group error
        raise AssertionError
    result = {}
    for name, hosts in value.items():
        normalize_host_groups({name: []})  # Validate deletion names too.
        result[name] = None if hosts is None else normalize_host_groups({name: hosts})[name]
    return result


class RuntimeSelectionDocument(StrictModel):
    origins: tuple[StrictStr, ...] = ()
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...] | None] = Field(default_factory=dict)

    @field_validator("origins", mode="before")
    @classmethod
    def valid_origins(cls, value: object) -> tuple[str, ...]:
        return file_origins(value, "selection")

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, Any]:
        return file_host_groups(value)


class RuntimeConnectionsDocument(StrictModel):
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...] | None] = Field(default_factory=dict)
    authentication: AuthenticationPolicy = Field(default_factory=AuthenticationPolicy)
    endpoints: Mapping[StrictStr, Mapping[str, Any]] = Field(default_factory=dict)

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_hosts(cls, value: object) -> Mapping[str, Any]:
        return file_host_groups(value)

    @field_validator("endpoints")
    @classmethod
    def valid_endpoints(cls, value: Mapping[str, Mapping[str, Any]]) -> Mapping[str, Mapping[str, Any]]:
        runtime_endpoints(value)
        return value


class RuntimePluginDocument(RuntimeFileDocument):
    enabled: StrictBool = True
    selection: RuntimeSelectionDocument = Field(default_factory=RuntimeSelectionDocument)
    config: Mapping[str, Any] = Field(default_factory=dict)
    download_policy: PluginDownloadPolicy = Field(default_factory=PluginDownloadPolicy)
    connections: RuntimeConnectionsDocument = Field(default_factory=RuntimeConnectionsDocument)
    credentials: Mapping[StrictStr, Mapping[StrictStr, StrictStr] | None] = Field(default_factory=dict)
    auth: RuntimeAuthDocument = Field(default_factory=RuntimeAuthDocument)

    @field_validator("credentials")
    @classmethod
    def credentials_valid(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        named_entries(value)
        for references in value.values():
            if references is not None:
                SiteAuthAccess.valid_references(references)
        return value


class RuntimeSharedAuthDocument(RuntimeFileDocument):
    targets: Mapping[StrictStr, AuthTargetDocument | None] = Field(default_factory=dict)
    auth_host_groups: Mapping[StrictStr, tuple[StrictStr, ...] | None] = Field(default_factory=dict)
    smtp: SmtpAuthDocument = Field(default_factory=SmtpAuthDocument)
    execution: AuthExecutionDocument = Field(default_factory=AuthExecutionDocument)

    @field_validator("targets")
    @classmethod
    def names_valid(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        return named_entries(value)

    @field_validator("auth_host_groups", mode="before")
    @classmethod
    def hosts_valid(cls, value: object) -> Mapping[str, Any]:
        return file_host_groups(value)


class RuntimeAccessPatch(StrictModel):
    credential_access: Literal["allow", "ask", "deny"] | None = None
    login: Literal["allow", "ask", "deny"] | None = None
    auth_use: Literal["allow", "ask", "deny"] | None = None
    session: SessionDocument | None = None

    @field_validator("credential_access", "login", "auth_use", "session", mode="before")
    @classmethod
    def no_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("omit an unchanged authentication policy instead of specifying null")
        return value


def merge_named(base: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    result = deepcopy(dict(base))
    for name, value in incoming.items():
        if value is None:
            result.pop(name, None)
        else:
            result[name] = deepcopy(value)
    return result


def merge_plugin(base: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    result = deep_merge(base, incoming)
    if "credentials" in incoming:
        result["credentials"] = merge_named(base.get("credentials", {}), incoming["credentials"])
    if "bindings" in incoming.get("auth", {}):
        result["auth"]["bindings"] = merge_named(base.get("auth", {}).get("bindings", {}), incoming["auth"]["bindings"])
    for purpose in ("selection", "connections"):
        if "host_groups" in incoming.get(purpose, {}):
            result[purpose]["host_groups"] = merge_named(
                base.get(purpose, {}).get("host_groups", {}), incoming[purpose]["host_groups"]
            )
    return result


def merge_shared(base: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    result = deep_merge(base, incoming)
    for member in ("targets", "auth_host_groups"):
        if member in incoming:
            result[member] = merge_named(base.get(member, {}), incoming[member])
    return result


def runtime_reference_locations(model: type[StrictModel], raw: Mapping[str, Any]) -> list[Any]:
    entries: list[Any] = []
    if model in {RuntimeBindingDocument, AuthTargetDocument}:
        entries.append((("origins",), raw.get("origins", ()), "auth"))
    if model is RuntimeSharedAuthDocument and isinstance(raw.get("targets"), Mapping):
        entries.extend(
            (("targets", name, "origins"), value.get("origins", ()), "auth")
            for name, value in raw["targets"].items()
            if isinstance(value, Mapping)
        )
    if model is RuntimePluginDocument:
        selection = raw.get("selection")
        if isinstance(selection, Mapping):
            entries.append((("selection", "origins"), selection.get("origins", ()), "selection"))
        auth = raw.get("auth")
        bindings = auth.get("bindings", {}) if isinstance(auth, Mapping) else {}
        if isinstance(bindings, Mapping):
            entries.extend(
                (("auth", "bindings", name, "origins"), value.get("origins", ()), "auth")
                for name, value in bindings.items()
                if isinstance(value, Mapping)
            )
        connections = raw.get("connections")
        endpoints = connections.get("endpoints", {}) if isinstance(connections, Mapping) else {}
        if isinstance(endpoints, Mapping):
            entries.extend(
                (("connections", "endpoints", name, "origin"), value.get("origin", ()), "connection")
                for name, value in endpoints.items()
                if isinstance(value, Mapping)
            )
    return entries
