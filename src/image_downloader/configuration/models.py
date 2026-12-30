"""Immutable configuration schema and defaults."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Any, Literal, cast

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_serializer,
    field_validator,
    model_validator,
)

from .._diagnostic import classified
from .._numeric import _is_finite
from ..immutable import freeze_json, thaw_json
from ..output.format_tokens import has_invalid_plugin_token
from ..privacy.sensitive_values import is_sensitive_field_name


def _strict_finite_number(value: object) -> float | int:
    """Accept YAML numeric scalars, but never bools, strings, NaN, or infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not _is_finite(value):
        raise classified(ValueError("must be a finite number"), "core_constraint_d6ad2c6acd50", phase="configuration")
    return value


FiniteNumber = Annotated[float, BeforeValidator(_strict_finite_number)]
ImageFormat = Literal["ORIGINAL", "JPEG", "PNG", "WEBP"]
_IMAGE_FILENAME_TOKENS = ("%ORIGINAL_STEM%", "%ORIGINAL_FILENAME%", "%ORIGINAL_EXT%")
_LEGACY_FORMAT_TOKENS = ("%NUM%", "%TITLE%", "%SUBTITLE%")
_IMAGE_INDEX_TOKEN = "%IMAGE_INDEX%"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Profile(StrictModel):
    default: StrictStr = "default"

    @field_validator("default")
    @classmethod
    def safe_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise classified(
                ValueError("must contain only letters, numbers, '_' or '-'"),
                "core_constraint_fa30904c1f1c",
                phase="configuration",
            )
        return value


class VerificationOptions(StrictModel):
    enabled: StrictBool = True
    include: tuple[StrictStr, ...] = ()
    exclude: tuple[StrictStr, ...] = ()
    min_bytes: StrictInt | None = Field(None, ge=0)
    max_bytes: StrictInt | None = Field(None, ge=0)
    min_width: StrictInt | None = Field(None, ge=1)
    max_width: StrictInt | None = Field(None, ge=1)
    min_height: StrictInt | None = Field(None, ge=1)
    max_height: StrictInt | None = Field(None, ge=1)
    min_frames: StrictInt | None = Field(None, ge=1)
    max_frames: StrictInt | None = Field(None, ge=1)
    reencoded: StrictBool | None = None
    decoded: StrictBool | None = None
    decode_before_save: StrictBool = False

    @model_validator(mode="after")
    def valid_ranges(self) -> VerificationOptions:
        for name in ("bytes", "width", "height", "frames"):
            low, high = getattr(self, "min_" + name), getattr(self, "max_" + name)
            if low is not None and high is not None and low > high:
                raise ValueError("minimum exceeds maximum")
        return self


class Output(StrictModel):
    verification: VerificationOptions = Field(default_factory=VerificationOptions)
    directory_format: StrictStr = "%CHAPTER_NUMBER%_%CONTENT_TITLE%_%CHAPTER_TITLE%"
    filename_format: StrictStr = "%IMAGE_INDEX%.%EXT%"
    existing_file: Literal["overwrite", "skip", "rename", "error"] = "overwrite"
    image_format: ImageFormat | None = None
    isolate_by_plugin: StrictBool = False
    # Opt-in only: preserve existing names unless an operator selects a limit.
    max_component_length: StrictInt | None = Field(None, ge=16)
    lock_timeout_seconds: FiniteNumber = Field(30.0, ge=0)

    @model_validator(mode="after")
    def format_tokens_are_valid(self) -> Output:
        legacy = next(
            (
                token
                for token in _LEGACY_FORMAT_TOKENS
                if token in self.directory_format or token in self.filename_format
            ),
            None,
        )
        if legacy is not None:
            raise classified(
                ValueError(
                    f"output format cannot contain {legacy}; use explicit content, chapter, or image tokens instead"
                ),
                "core_constraint_db15c1a91552",
                phase="configuration",
            )
        if has_invalid_plugin_token(self.directory_format) or has_invalid_plugin_token(self.filename_format):
            raise classified(
                ValueError("output format contains an invalid %PLUGIN[...]% token"),
                "core_constraint_878427cdc11d",
                phase="configuration",
            )
        if _IMAGE_INDEX_TOKEN in self.directory_format or any(
            token in self.directory_format for token in _IMAGE_FILENAME_TOKENS
        ):
            raise classified(
                ValueError("output.directory_format cannot contain image-only tokens"),
                "core_constraint_7df4b82c9956",
                phase="configuration",
            )
        return self


class Media(StrictModel):
    transform_workers: StrictInt = Field(2, ge=1, le=4)
    input_validation: Literal["content_type", "decode", "both"] = "both"
    content_type_mismatch: Literal["accept", "error"] = "accept"
    # Opt-in only: arbitrary image dimensions remain accepted by default.
    max_image_pixels: StrictInt | None = Field(None, ge=1)
    worker_timeout_seconds: FiniteNumber | None = Field(None, gt=0)


class ConsoleLogging(StrictModel):
    enabled: StrictBool = True


class Logging(StrictModel):
    console: ConsoleLogging = Field(default_factory=ConsoleLogging)
    safe_query_parameters: tuple[StrictStr, ...] = ()
    safe_fragment_parameters: tuple[StrictStr, ...] = ()

    @field_validator("safe_query_parameters", "safe_fragment_parameters")
    @classmethod
    def safe_parameters(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        names: list[str] = []
        for value in values:
            name = value.lower()
            if (
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", value)
                or is_sensitive_field_name(name)
                or name in names
            ):
                raise classified(
                    ValueError("safe parameter names are invalid"),
                    "core_constraint_b44a5d3a6908",
                    phase="configuration",
                )
            names.append(name)
        return tuple(names)


class Network(StrictModel):
    request_concurrency: StrictInt = Field(8, ge=1)
    origin_request_concurrency: StrictInt | None = Field(None, ge=1)
    registrable_domain_request_concurrency: StrictInt | None = Field(None, ge=1)
    request_timeout_seconds: FiniteNumber = Field(30, gt=0)
    connect_timeout_seconds: FiniteNumber | None = Field(None, gt=0)
    read_timeout_seconds: FiniteNumber | None = Field(None, gt=0)
    write_timeout_seconds: FiniteNumber | None = Field(None, gt=0)
    pool_timeout_seconds: FiniteNumber | None = Field(None, gt=0)
    max_attempts: StrictInt = Field(3, ge=1)
    retry_max_delay_seconds: FiniteNumber = Field(30, ge=0)
    auth_refresh_attempts: StrictInt = Field(1, ge=0)
    global_request_interval_seconds: FiniteNumber = Field(0, ge=0)
    pool_max_connections: StrictInt = Field(8, ge=1)
    pool_max_idle_connections: StrictInt = Field(8, ge=0)
    max_response_bytes: StrictInt = Field(64 * 1024 * 1024, ge=1)
    http2: StrictBool = True
    follow_redirects: StrictBool = True
    proxy: StrictStr | None = None
    destination_policy: Literal["unrestricted", "public_only"] = "unrestricted"
    headers: Mapping[StrictStr, StrictStr] = Field(default_factory=lambda: {"User-Agent": "image-downloader/0.0.0.1b0"})

    @model_validator(mode="after")
    def coherent_limits(self) -> Network:
        if self.pool_max_idle_connections > self.pool_max_connections:
            raise classified(
                ValueError("pool_max_idle_connections must not exceed pool_max_connections"),
                "core_constraint_e814372c50cb",
                phase="configuration",
            )
        for name, value in (
            ("origin_request_concurrency", self.origin_request_concurrency),
            ("registrable_domain_request_concurrency", self.registrable_domain_request_concurrency),
        ):
            if value is not None and value > self.request_concurrency:
                raise classified(
                    ValueError(f"{name} must not exceed request_concurrency"),
                    "core_constraint_59f809cdbe8e",
                    phase="configuration",
                )
        return self

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "headers", freeze_json(self.headers))


class Email(StrictModel):
    smtp_host: StrictStr = ""
    smtp_port: StrictInt = Field(465, ge=1, le=65535)
    use_tls: StrictBool = True
    from_: StrictStr = Field("", alias="from")
    to: tuple[StrictStr, ...] = ()
    username: StrictStr = ""
    credential_service: StrictStr = "image-downloader.smtp"
    credential_reference: StrictStr | None = None

    @field_validator("credential_reference")
    @classmethod
    def smtp_reference(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Z0-9_]+", value):
            raise classified(
                ValueError("SMTP credential reference must be uppercase"),
                "core_constraint_399e7c75d03a",
                phase="configuration",
            )
        return value


NotificationMethod = Literal["desktop", "email"]
NotificationCategory = Literal[
    "fetch_error",
    "process_error",
    "save_error",
    "auth_error",
    "parse_error",
    "plugin_error",
    "config_error",
    "storage_error",
    "runtime_error",
    "update_error",
    "auth_cookie_store_access",
    "auth_credential_store_access",
    "auth_login_success",
    "auth_session_refresh_success",
    "download_success",
    "download_partial_success",
]


class Notification(StrictModel):
    enabled: StrictBool = False
    methods: tuple[NotificationMethod, ...] = ("desktop",)
    notify_on: tuple[NotificationCategory, ...] = (
        "fetch_error",
        "process_error",
        "save_error",
        "auth_error",
        "config_error",
        "plugin_error",
        "update_error",
        "storage_error",
        "runtime_error",
    )
    routes: Mapping[NotificationCategory, tuple[NotificationMethod, ...]] = Field(default_factory=dict)
    desktop: Mapping[str, Any] = Field(default_factory=dict)
    email: Email = Field(default_factory=lambda: Email.model_validate({}))

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "routes", freeze_json({key: tuple(value) for key, value in self.routes.items()}))
        object.__setattr__(self, "desktop", freeze_json(self.desktop))


def _valid_plugin_id(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+", value))


class PluginDownloadPolicy(StrictModel):
    """Core-owned limits and ordering for one selected site plugin operation."""

    request_concurrency: StrictInt | None = Field(None, ge=1)
    chapter_concurrency: StrictInt | None = Field(None, ge=1)
    image_concurrency_per_chapter: StrictInt | None = Field(None, ge=1)
    preserve_image_start_order: StrictBool = False


class AuthenticationPolicy(StrictModel):
    verify_on_start: StrictBool = False
    verify_before_request: StrictBool = False
    verify_interval_seconds: FiniteNumber | None = Field(None, gt=0)
    refresh_skew_seconds: FiniteNumber = Field(0, ge=0)


class EndpointVerification(StrictModel):
    before_request: StrictBool = False
    interval_seconds: FiniteNumber | None = Field(None, gt=0)


class EndpointSettings(StrictModel):
    origin: StrictStr | tuple[StrictStr, ...]
    auth: Literal["session", "none"]
    verification: EndpointVerification = Field(default_factory=EndpointVerification)

    @field_validator("origin", mode="before")
    @classmethod
    def valid_origin(cls, value: object) -> str | tuple[str, ...]:
        from .endpoint_origins import validate_origin

        if isinstance(value, str):
            return validate_origin(value)
        if not isinstance(value, (list, tuple)) or not value or any(not isinstance(item, str) for item in value):
            raise classified(
                ValueError("endpoint origin must be a string or a non-empty string array"),
                "core_constraint_87e50e9423db",
                phase="configuration",
            )
        return tuple(dict.fromkeys(validate_origin(item) for item in value))


class PluginConnections(StrictModel):
    authentication: AuthenticationPolicy = Field(default_factory=AuthenticationPolicy)
    endpoints: Mapping[StrictStr, EndpointSettings] = Field(default_factory=dict)

    @field_serializer("endpoints")
    def serialize_endpoints(self, value: Mapping[str, EndpointSettings]) -> dict[str, EndpointSettings]:
        return dict(value)

    @model_validator(mode="after")
    def consistent_origins(self) -> PluginConnections:
        seen: dict[str, tuple[str, object, object]] = {}
        for item in self.endpoints.values():
            overrides = item.verification.model_dump(exclude_unset=True)
            value = (
                item.auth,
                overrides.get("before_request", self.authentication.verify_before_request),
                overrides.get("interval_seconds", self.authentication.verify_interval_seconds),
            )
            for origin in (item.origin,) if isinstance(item.origin, str) else item.origin:
                if origin in seen and seen[origin] != value:
                    raise classified(
                        ValueError(f"conflicting authentication declarations for {origin}"),
                        "core_constraint_997448292cef",
                        phase="configuration",
                    )
                seen[origin] = value
        object.__setattr__(self, "endpoints", MappingProxyType(dict(self.endpoints)))
        return self


class SiteAuthAccess(StrictModel):
    """User-owned identity binding; author connection defaults cannot grant access."""

    origins: tuple[StrictStr, ...]
    secrets: Mapping[StrictStr, StrictStr] = Field(default_factory=dict)
    credential_access: Literal["allow", "deny"] | None = None
    login: Literal["allow", "ask", "deny"] | None = None
    mode: Literal["standard", "anonymous"] = "standard"

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "secrets", freeze_json(self.secrets))

    @field_validator("origins", mode="before")
    @classmethod
    def exact_origins(cls, value: object) -> tuple[str, ...]:
        from .auth_origins import validate_auth_origin

        if isinstance(value, str):
            value = (value,)
        if not isinstance(value, (list, tuple)) or not value or any(not isinstance(item, str) for item in value):
            raise classified(
                ValueError("site origins must be a string or a non-empty string array"),
                "core_constraint_b11b97302e71",
                phase="configuration",
            )
        return tuple(dict.fromkeys(validate_auth_origin(item) for item in value))

    @field_validator("secrets")
    @classmethod
    def valid_references(cls, values: Mapping[str, str]) -> Mapping[str, str]:
        for name, reference in values.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or not re.fullmatch(r"[A-Z0-9_]+", reference):
                raise classified(
                    ValueError("site secret names must be lower_snake_case and references uppercase"),
                    "core_constraint_a1892d35ebbe",
                    phase="configuration",
                )
        return cast(Mapping[str, str], freeze_json(values))

    @field_serializer("secrets")
    def serialize_references(self, value: Mapping[str, str]) -> dict[str, str]:
        return dict(value)

    @property
    def provides_credentials(self) -> bool:
        return self.credential_access == "allow" if self.credential_access is not None else bool(self.secrets)

    @property
    def login_policy(self) -> Literal["allow", "ask", "deny"]:
        return self.login if self.login is not None else "ask" if self.provides_credentials else "deny"


class PluginAuthAccess(StrictModel):
    mode: Literal["standard", "anonymous"] = "standard"
    sites: Mapping[StrictStr, SiteAuthAccess] = Field(default_factory=dict)
    # None retains the legacy Python API's shared namespace. File-v2 always
    # supplies an explicit mapping, including an empty one.
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] | None = None

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_auth_host_groups(cls, value: object) -> Mapping[str, tuple[str, ...]] | None:
        from .host_groups import normalize_host_groups

        return None if value is None else normalize_host_groups(value)

    @field_serializer("host_groups")
    def serialize_auth_host_groups(
        self, value: Mapping[str, tuple[str, ...]] | None
    ) -> dict[str, tuple[str, ...]] | None:
        return None if value is None else dict(value)

    @model_validator(mode="after")
    def unique_origins(self) -> PluginAuthAccess:
        for name in self.sites:
            if not name or name != name.strip() or not all(char.isprintable() for char in name):
                raise classified(
                    ValueError("site IDs must be non-empty printable names without surrounding whitespace"),
                    "core_constraint_cc52b3b07c66",
                    phase="configuration",
                )
        object.__setattr__(self, "sites", MappingProxyType(dict(self.sites)))
        if self.host_groups is not None:
            object.__setattr__(self, "host_groups", freeze_json(self.host_groups))
        return self

    @field_serializer("sites")
    def serialize_sites(self, value: Mapping[str, SiteAuthAccess]) -> dict[str, SiteAuthAccess]:
        return dict(value)


class PluginSelection(StrictModel):
    origins: tuple[StrictStr, ...] = ()

    @field_validator("origins", mode="before")
    @classmethod
    def selection_origins(cls, value: object) -> tuple[str, ...]:
        from .endpoint_origins import template_tokens, validate_origin
        from .host_groups import HOST_GROUP_REFERENCE

        values = (value,) if isinstance(value, str) else value
        if not isinstance(values, (list, tuple)) or any(not isinstance(item, str) for item in values):
            raise ValueError("selection.origins must contain HTTP(S) origins")
        for item in values:
            if any(not HOST_GROUP_REFERENCE.fullmatch(token.group(1)) for token in template_tokens(item)):
                raise ValueError("selection.origins may reference only host_groups.<name>")
        return tuple(dict.fromkeys(validate_origin(item) for item in values))


class SitePlugins(StrictModel):
    order: tuple[StrictStr, ...] = ()

    @field_validator("order")
    @classmethod
    def selection_order(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(values)) != len(values) or any(
            not _valid_plugin_id(item) or item == "core.generic-html" for item in values
        ):
            raise ValueError("site_plugins.order must contain unique external plugin IDs")
        return values


class PluginSettings(StrictModel):
    @model_validator(mode="before")
    @classmethod
    def reject_legacy_secrets(cls, value: Any) -> Any:
        if isinstance(value, Mapping) and "allowed_hosts" in value:
            from .host_groups import HostGroupError

            raise HostGroupError("legacy")
        if isinstance(value, Mapping) and "secrets" in value:
            raise classified(
                ValueError("plugin secrets moved to auth_access.sites.<site>.secrets; migrate the user configuration"),
                "core_constraint_c0a616946427",
                phase="configuration",
            )
        return value

    enabled: StrictBool = True
    selection: PluginSelection = Field(default_factory=PluginSelection)
    config: Mapping[str, Any] = Field(default_factory=dict)
    host_groups: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)
    auth_access: PluginAuthAccess = Field(default_factory=PluginAuthAccess)
    download_policy: PluginDownloadPolicy = Field(default_factory=PluginDownloadPolicy)
    authentication: AuthenticationPolicy = Field(default_factory=AuthenticationPolicy)
    # Profile values are partial overrides: validate the complete declaration after merging author defaults.
    endpoints: Mapping[StrictStr, Mapping[str, Any]] = Field(default_factory=dict)

    @field_validator("host_groups", mode="before")
    @classmethod
    def valid_host_groups(cls, value: object) -> Mapping[str, tuple[str, ...]]:
        from .host_groups import normalize_host_groups

        return normalize_host_groups(value)

    @field_serializer("host_groups")
    def serialize_host_groups(self, value: Mapping[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
        return dict(value)

    @field_serializer("endpoints")
    def serialize_endpoints(self, value: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
        return cast(dict[str, dict[str, Any]], thaw_json(value))

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "config", freeze_json(self.config))
        object.__setattr__(self, "host_groups", freeze_json(self.host_groups))
        object.__setattr__(self, "endpoints", freeze_json(self.endpoints))


class Security(StrictModel):
    plugin_verification: Literal["strict", "bypass-catalog", "bypass-signature", "bypass-all"] = "strict"


class Storage(StrictModel):
    """The user-controlled, absolute parent directory for profile data."""

    data_root: StrictStr | None = None
    auth_session_save_timing: Literal["on_exit", "operation_boundary"] = "on_exit"

    @field_validator("data_root")
    @classmethod
    def absolute_or_automatic(cls, value: str | None) -> str | None:
        if value is not None and (not value or not Path(value).is_absolute()):
            raise classified(
                ValueError("must be null or an absolute path"), "core_constraint_0d7a95a656d5", phase="configuration"
            )
        return value


class Plugins(StrictModel):
    """The user-controlled, absolute plugin/catalog directory."""

    root: StrictStr | None = None
    execution_mode: Literal["in_process", "supervised"] = "in_process"
    hook_timeout_seconds: FiniteNumber | None = Field(None, gt=0)
    transform_timeout_seconds: FiniteNumber | None = Field(None, gt=0)

    @model_validator(mode="after")
    def require_supervision(self) -> Plugins:
        if self.execution_mode == "in_process" and (
            self.hook_timeout_seconds is not None or self.transform_timeout_seconds is not None
        ):
            raise classified(
                ValueError("plugin timeouts require supervised execution_mode"),
                "plugin_timeout_requires_supervision",
                {},
                phase="configuration",
            )
        return self

    @field_validator("root")
    @classmethod
    def absolute_or_automatic(cls, value: str | None) -> str | None:
        if value is not None and (not value or not Path(value).is_absolute()):
            raise classified(
                ValueError("must be null or an absolute path"), "core_constraint_0d7a95a656d5", phase="configuration"
            )
        return value


class ImageProcessors(StrictModel):
    chain: tuple[StrictStr, ...] = ()
    transport_metadata_access: Mapping[StrictStr, tuple[StrictStr, ...]] = Field(default_factory=dict)

    @field_validator("chain")
    @classmethod
    def unique_ids(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)) or any(not _valid_plugin_id(value) for value in values):
            raise classified(
                ValueError("image processor IDs are invalid or duplicated"),
                "core_constraint_651c7d849525",
                phase="configuration",
            )
        return tuple(values)

    @field_validator("transport_metadata_access")
    @classmethod
    def valid_transport_metadata_access(cls, values: Mapping[str, tuple[str, ...]]) -> Mapping[str, tuple[str, ...]]:
        for processor_id, site_ids in values.items():
            if not _valid_plugin_id(processor_id) or not isinstance(site_ids, tuple):
                raise classified(
                    ValueError("transport metadata access IDs are invalid"),
                    "core_constraint_e825aa79d4d5",
                    phase="configuration",
                )
            if (
                not site_ids
                or len(site_ids) != len(set(site_ids))
                or any(not _valid_plugin_id(site_id) for site_id in site_ids)
            ):
                raise classified(
                    ValueError("transport metadata access site IDs are invalid or duplicated"),
                    "core_constraint_fbc6243a8c48",
                    phase="configuration",
                )
        return cast(Mapping[str, tuple[str, ...]], freeze_json(values))


class GenericHtmlFallback(StrictModel):
    enabled: StrictBool = True


class Fallback(StrictModel):
    generic_html: GenericHtmlFallback = Field(default_factory=GenericHtmlFallback)


class Download(StrictModel):
    chapter_concurrency: StrictInt = Field(3, ge=1)
    image_concurrency_per_chapter: StrictInt = Field(8, ge=1)
    continue_on_image_error: StrictBool = True
    allow_empty_chapter_manifest: StrictBool = False


class WorkflowLogging(StrictModel):
    progress_enabled: StrictBool = True


class WorkflowHistory(StrictModel):
    max_age_days: StrictInt = Field(90, ge=1)
    max_size_bytes: StrictInt = Field(104857600, ge=1)


class AppConfig(StrictModel):
    profile: Profile = Field(default_factory=Profile)
    storage: Storage = Field(default_factory=Storage)
    plugins: Plugins = Field(default_factory=Plugins)
    site_plugins: SitePlugins = Field(default_factory=SitePlugins)
    output: Output = Field(default_factory=lambda: Output.model_validate({}))
    media: Media = Field(default_factory=lambda: Media.model_validate({}))
    logging: Logging = Field(default_factory=Logging)
    network: Network = Field(default_factory=lambda: Network.model_validate({}))
    notification: Notification = Field(default_factory=Notification)
    security: Security = Field(default_factory=Security)
    download: Download = Field(default_factory=Download)
    image_processors: ImageProcessors = Field(default_factory=ImageProcessors)
    plugin_settings: Mapping[str, PluginSettings] = Field(default_factory=dict)
    fallback: Fallback = Field(default_factory=Fallback)
    workflow_history: WorkflowHistory = Field(default_factory=WorkflowHistory)
    workflow_logging: WorkflowLogging = Field(default_factory=WorkflowLogging)

    @model_validator(mode="after")
    def validate_site_routing(self) -> AppConfig:
        from .endpoint_origins import expand_origins

        for plugin_id in self.site_plugins.order:
            setting = self.plugin_settings.get(plugin_id)
            if setting is None or not setting.selection.origins:
                raise classified(
                    ValueError(f"selection.origins is required for {plugin_id}"),
                    "configuration_selection_origin_required",
                    {"plugin_id": plugin_id},
                    field="selection.origins",
                )
            expand_origins(setting.selection.origins, {}, None, host_groups=setting.host_groups)
        return self

    @field_validator("plugin_settings")
    @classmethod
    def plugin_ids(cls, values: Mapping[str, PluginSettings]) -> Mapping[str, PluginSettings]:
        if any(not _valid_plugin_id(str(key)) for key in values):
            raise classified(
                ValueError("plugin setting IDs must be reverse-DNS identifiers"),
                "core_constraint_82be65b3da74",
                phase="configuration",
            )
        return values

    @field_serializer("plugin_settings")
    def serialize_plugin_settings(self, value: Mapping[str, PluginSettings]) -> dict[str, PluginSettings]:
        return dict(value)

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "plugin_settings", freeze_json(self.plugin_settings))


DEFAULT_CONFIG = AppConfig()
