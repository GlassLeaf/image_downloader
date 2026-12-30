"""Immutable public value objects for the local plugin API v3."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from http.cookies import CookieError, SimpleCookie
from types import MappingProxyType
from typing import Literal, TypeVar

from ._diagnostic import DiagnosticSnapshot, classified
from ._numeric import _is_finite
from .exceptions import ErrorInfo
from .immutable import freeze_json as freeze_json
from .immutable import freeze_plugin_data
from .immutable import thaw_json as thaw_json

T = TypeVar("T")


def freeze_mapping(value: Mapping[str, T] | None = None) -> Mapping[str, T]:
    return MappingProxyType(dict(value or {}))


def _freeze_string_mapping(value: Mapping[str, str], *, field_name: str) -> Mapping[str, str]:
    if not isinstance(value, Mapping) or any(
        not isinstance(key, str) or not isinstance(item, str) for key, item in value.items()
    ):
        raise classified(
            TypeError(f"{field_name} must map strings to strings"),
            "core_constraint_bab23dd35fba",
            phase="contract_validation",
        )
    return freeze_mapping(value)


def _freeze_header_values(value: Mapping[str, tuple[str, ...]], *, field_name: str) -> Mapping[str, tuple[str, ...]]:
    if not isinstance(value, Mapping):
        raise classified(
            TypeError(f"{field_name} must be a mapping"), "core_constraint_1bb5c5945901", phase="contract_validation"
        )
    frozen: dict[str, tuple[str, ...]] = {}
    for key, items in value.items():
        if not isinstance(key, str) or not isinstance(items, tuple) or any(not isinstance(item, str) for item in items):
            raise classified(
                TypeError(f"{field_name} must map strings to tuples of strings"),
                "core_constraint_8af2ea11856f",
                phase="contract_validation",
            )
        frozen[key] = tuple(items)
    return freeze_mapping(frozen)


def _validate_publication_fields(value: Chapter | DownloadManifest) -> Mapping[str, str]:
    for name in ("published_at", "publication_date"):
        item = getattr(value, name)
        if item is not None and not isinstance(item, str):
            raise classified(
                TypeError(f"{name} must be a string or None"),
                "core_constraint_7b2f442d0da6",
                phase="contract_validation",
            )
    fields = _freeze_string_mapping(value.log_fields, field_name="log_fields")
    if any(re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", key) is None for key in fields):
        raise classified(
            ValueError("log_fields keys must be lower snake_case"),
            "core_constraint_1533b8e0e7ad",
            phase="contract_validation",
        )
    return fields


class AuthMode(StrEnum):
    AUTO = "auto"
    NONE = "none"
    REQUIRED = "required"


class AuthDecision(StrEnum):
    AUTH_FAILURE = "auth_failure"
    NOT_AUTH_FAILURE = "not_auth_failure"
    UNKNOWN = "unknown"


class AuthStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class AuthLease:
    expires_in_seconds: float | None = None
    public_data: Mapping[str, object] | None = field(default=None, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        value = self.expires_in_seconds
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or not _is_finite(value) or value <= 0
        ):
            raise classified(
                ValueError("expires_in_seconds must be a positive finite number or None"),
                "core_constraint_0c05a319aa4b",
                phase="contract_validation",
            )
        if self.public_data is not None:
            object.__setattr__(self, "public_data", freeze_plugin_data(self.public_data))


@dataclass(frozen=True, slots=True)
class AuthSnapshot:
    """An immutable, no-I/O view of the operation's current authentication generation."""

    flow_configured: bool = False
    credentials_ready: bool = False
    last_verified_status: AuthStatus = AuthStatus.UNKNOWN
    generation: int = 0
    remaining_seconds: float | None = None
    public_data: Mapping[str, object] = field(default_factory=freeze_mapping, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.flow_configured, bool) or not isinstance(self.credentials_ready, bool):
            raise classified(
                TypeError("authentication snapshot flags must be bool"),
                "core_constraint_54f0cca74323",
                phase="contract_validation",
            )
        if not isinstance(self.last_verified_status, AuthStatus):
            raise classified(
                TypeError("last_verified_status must be AuthStatus"),
                "core_constraint_b44fa7465565",
                phase="contract_validation",
            )
        if isinstance(self.generation, bool) or not isinstance(self.generation, int) or self.generation < 0:
            raise classified(
                ValueError("generation must be a non-negative integer"),
                "core_constraint_bafaa7a2a759",
                phase="contract_validation",
            )
        remaining = self.remaining_seconds
        if remaining is not None and (
            isinstance(remaining, bool)
            or not isinstance(remaining, (int, float))
            or not _is_finite(remaining)
            or remaining < 0
        ):
            raise classified(
                ValueError("remaining_seconds must be finite and non-negative or None"),
                "core_constraint_aa3d3ba33d7d",
                phase="contract_validation",
            )
        data = freeze_plugin_data(self.public_data)
        object.__setattr__(self, "public_data", data if self.credentials_ready else freeze_mapping())


@dataclass(frozen=True, slots=True)
class AuthVerification:
    status: AuthStatus
    lease: AuthLease | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, AuthStatus):
            raise classified(
                TypeError("status must be AuthStatus"), "core_constraint_fbb7361ac9ec", phase="contract_validation"
            )
        if self.lease is not None and (not isinstance(self.lease, AuthLease) or self.status is not AuthStatus.VALID):
            raise classified(
                ValueError("only VALID verification may contain an AuthLease"),
                "core_constraint_7c1a4491f640",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class AuthReceipt:
    """Opaque, operation-local evidence of the credentials used for a response."""

    operation_id: str
    generation: int


@dataclass(frozen=True, slots=True)
class RequestSpec:
    url: str
    method: str = "GET"
    headers: Mapping[str, str] = field(default_factory=freeze_mapping)
    cookies: Mapping[str, str] = field(default_factory=freeze_mapping)
    referer: str | None = None
    query: Mapping[str, str] = field(default_factory=freeze_mapping)
    form: Mapping[str, str] = field(default_factory=freeze_mapping)
    json: object | None = None
    auth: AuthMode = AuthMode.AUTO
    retry_non_idempotent: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.auth, AuthMode):
            raise classified(
                TypeError("RequestSpec.auth must be AuthMode; auth_required was removed"),
                "core_constraint_be7f0c3316f0",
                phase="contract_validation",
            )
        if self.form and self.json is not None:
            raise classified(
                ValueError("RequestSpec.form and RequestSpec.json are mutually exclusive"),
                "core_constraint_a5c37bff17e9",
                phase="contract_validation",
            )
        object.__setattr__(self, "headers", freeze_mapping(self.headers))
        object.__setattr__(self, "cookies", freeze_mapping(self.cookies))
        object.__setattr__(self, "query", freeze_mapping(self.query))
        object.__setattr__(self, "form", freeze_mapping(self.form))
        object.__setattr__(self, "json", freeze_json(self.json))


@dataclass(frozen=True, slots=True)
class RequestResponse:
    url: str
    status: int
    headers: Mapping[str, str]
    body: bytes
    set_cookie_headers: tuple[str, ...] | None = field(default=None, kw_only=True, repr=False)
    auth_receipt: AuthReceipt | None = field(default=None, kw_only=True, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", freeze_mapping(self.headers))
        if self.set_cookie_headers is not None and (
            not isinstance(self.set_cookie_headers, tuple)
            or any(not isinstance(value, str) for value in self.set_cookie_headers)
        ):
            raise classified(
                TypeError("set_cookie_headers must be a tuple of strings or None"),
                "core_constraint_4f6dda6208ff",
                phase="contract_validation",
            )

    def set_cookies(self) -> dict[str, str]:
        """Extract this response's Set-Cookie values without modifying any jar.

        Deletion directives retain their stated value; later duplicate names
        win. The legacy headers fallback cannot reconstruct merged headers.
        """
        headers = self.set_cookie_headers
        if headers is None:
            headers = tuple(value for name, value in self.headers.items() if name.lower() == "set-cookie")
        result: dict[str, str] = {}
        for value in headers:
            parsed = SimpleCookie()
            try:
                parsed.load(value)
            except CookieError:
                continue
            result.update((name, morsel.value) for name, morsel in parsed.items())
        return result


@dataclass(frozen=True, slots=True)
class ImageFetchRequest:
    """A resolved image request plus plugin-defined transform data.

    ``RequestSpec`` remains valid as a return value from the image request and
    recovery hooks.  Plugins opt in to this DTO only when request-time data is
    needed by image transforms.
    """

    request: RequestSpec
    plugin_data: Mapping[str, str] = field(default_factory=freeze_mapping)

    def __post_init__(self) -> None:
        if not isinstance(self.request, RequestSpec):
            raise classified(
                TypeError("ImageFetchRequest.request must be RequestSpec"),
                "core_constraint_013bbcef36a8",
                phase="contract_validation",
            )
        object.__setattr__(self, "plugin_data", _freeze_string_mapping(self.plugin_data, field_name="plugin_data"))


class ImageRequestResolutionStatus(StrEnum):
    """Outcome of inspecting one manifest image without fetching its body."""

    RESOLVED = "resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ImageRequestResolutionFailure:
    """Stable diagnostic data for one inspection resolution failure."""

    code: str
    reason: str
    exception: str
    phase: str = "create_image_request"
    diagnostic: DiagnosticSnapshot | None = None

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (self.code, self.reason, self.exception, self.phase)):
            raise classified(
                TypeError("ImageRequestResolutionFailure fields must be strings"),
                "core_constraint_3e803d7ea8bf",
                phase="contract_validation",
            )
        if self.phase not in {"create_image_request", "effective_request"}:
            raise classified(
                ValueError("ImageRequestResolutionFailure.phase is invalid"),
                "core_constraint_d0850cc714f4",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class ImageRequestResolution:
    """One request returned by ``create_image_request`` during inspection.

    Positions are one-based positions in the manifest arrays and deliberately
    differ from plugin-controlled ``Chapter.number`` and ``ImageResource.index``.
    """

    chapter_position: int
    image_position: int
    status: ImageRequestResolutionStatus
    request: RequestSpec | None = None
    plugin_data: Mapping[str, str] = field(default_factory=freeze_mapping)
    uses_image_fetch_request: bool | None = None
    failure: ImageRequestResolutionFailure | None = None
    effective_request: EffectiveRequestPreview | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.chapter_position, bool)
            or not isinstance(self.chapter_position, int)
            or self.chapter_position < 1
            or isinstance(self.image_position, bool)
            or not isinstance(self.image_position, int)
            or self.image_position < 1
        ):
            raise classified(
                ValueError("ImageRequestResolution positions must be positive integers"),
                "core_constraint_56ff4e2a4180",
                phase="contract_validation",
            )
        object.__setattr__(
            self,
            "plugin_data",
            _freeze_string_mapping(self.plugin_data, field_name="ImageRequestResolution.plugin_data"),
        )
        if self.status is ImageRequestResolutionStatus.RESOLVED:
            if not isinstance(self.request, RequestSpec) or self.failure is not None:
                raise classified(
                    TypeError("resolved ImageRequestResolution requires request and no failure"),
                    "core_constraint_c4c633bd42d4",
                    phase="contract_validation",
                )
            if not isinstance(self.uses_image_fetch_request, bool):
                raise classified(
                    TypeError("resolved ImageRequestResolution requires uses_image_fetch_request"),
                    "core_constraint_560ff5ce0288",
                    phase="contract_validation",
                )
            if self.effective_request is not None and not isinstance(self.effective_request, EffectiveRequestPreview):
                raise classified(
                    TypeError(
                        "resolved ImageRequestResolution.effective_request must be EffectiveRequestPreview or None"
                    ),
                    "core_constraint_cb1207d1d234",
                    phase="contract_validation",
                )
        elif self.status is ImageRequestResolutionStatus.PARTIALLY_RESOLVED:
            if not isinstance(self.request, RequestSpec) or not isinstance(self.uses_image_fetch_request, bool):
                raise classified(
                    TypeError(
                        "partially resolved ImageRequestResolution requires request and uses_image_fetch_request"
                    ),
                    "core_constraint_253f81aa6eec",
                    phase="contract_validation",
                )
            if not isinstance(self.failure, ImageRequestResolutionFailure) or self.effective_request is not None:
                raise classified(
                    TypeError("partially resolved ImageRequestResolution requires failure and no effective_request"),
                    "core_constraint_8c025a0c8755",
                    phase="contract_validation",
                )
        elif self.status is ImageRequestResolutionStatus.FAILED:
            if (
                self.request is not None
                or self.failure is None
                or self.uses_image_fetch_request is not None
                or self.effective_request is not None
            ):
                raise classified(
                    TypeError("failed ImageRequestResolution requires failure only"),
                    "core_constraint_bd43becbef1f",
                    phase="contract_validation",
                )
            if not isinstance(self.failure, ImageRequestResolutionFailure):
                raise classified(
                    TypeError("failed ImageRequestResolution requires ImageRequestResolutionFailure"),
                    "core_constraint_a03a0fdbaa8a",
                    phase="contract_validation",
                )
        else:
            raise classified(
                TypeError("ImageRequestResolution.status is invalid"),
                "core_constraint_cdc6595edebc",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class TransportCookie:
    """One name/value pair actually sent in an HTTP Cookie header."""

    name: str
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not isinstance(self.value, str):
            raise classified(
                TypeError("TransportCookie fields must be strings"),
                "core_constraint_206dc8cab231",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class TransportHeader:
    """One header exactly as prepared for one HTTP request."""

    name: str
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not isinstance(self.value, str):
            raise classified(
                TypeError("TransportHeader fields must be strings"),
                "core_constraint_e075f86b51db",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class EffectiveRequestPreview:
    """A no-send snapshot of the HTTP request immediately before transport."""

    method: str
    url: str
    headers: tuple[TransportHeader, ...]
    cookies: tuple[TransportCookie, ...] = ()
    body: bytes = b""

    def __post_init__(self) -> None:
        if not isinstance(self.method, str) or not isinstance(self.url, str):
            raise classified(
                TypeError("EffectiveRequestPreview.method and url must be strings"),
                "core_constraint_ca68d3c754af",
                phase="contract_validation",
            )
        if any(not isinstance(header, TransportHeader) for header in self.headers):
            raise classified(
                TypeError("EffectiveRequestPreview.headers must contain TransportHeader values"),
                "core_constraint_3bdf9797f72e",
                phase="contract_validation",
            )
        if any(not isinstance(cookie, TransportCookie) for cookie in self.cookies):
            raise classified(
                TypeError("EffectiveRequestPreview.cookies must contain TransportCookie values"),
                "core_constraint_059d87402c28",
                phase="contract_validation",
            )
        if not isinstance(self.body, bytes):
            raise classified(
                TypeError("EffectiveRequestPreview.body must be bytes"),
                "core_constraint_df4d85832460",
                phase="contract_validation",
            )
        object.__setattr__(self, "headers", tuple(self.headers))
        object.__setattr__(self, "cookies", tuple(self.cookies))


@dataclass(frozen=True, slots=True)
class TransportRequestMetadata:
    """A snapshot of one actual HTTP request hop for an image fetch."""

    url: str
    headers: Mapping[str, tuple[str, ...]]
    cookies: tuple[TransportCookie, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.url, str):
            raise classified(
                TypeError("TransportRequestMetadata.url must be a string"),
                "core_constraint_e5b9da9aa923",
                phase="contract_validation",
            )
        object.__setattr__(self, "headers", _freeze_header_values(self.headers, field_name="headers"))
        if any(not isinstance(cookie, TransportCookie) for cookie in self.cookies):
            raise classified(
                TypeError("TransportRequestMetadata.cookies must contain TransportCookie values"),
                "core_constraint_6dad10bd5e4d",
                phase="contract_validation",
            )
        object.__setattr__(self, "cookies", tuple(self.cookies))


@dataclass(frozen=True, slots=True)
class ImageTransportMetadata:
    """Successful image-fetch transport data exposed only to transforms."""

    initial_request: TransportRequestMetadata
    final_request: TransportRequestMetadata
    response_url: str
    response_headers: Mapping[str, tuple[str, ...]]
    plugin_data: Mapping[str, str] = field(default_factory=freeze_mapping)
    is_redacted: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.initial_request, TransportRequestMetadata) or not isinstance(
            self.final_request, TransportRequestMetadata
        ):
            raise classified(
                TypeError("ImageTransportMetadata request fields must be TransportRequestMetadata"),
                "core_constraint_752c2e8a390e",
                phase="contract_validation",
            )
        if not isinstance(self.response_url, str):
            raise classified(
                TypeError("ImageTransportMetadata.response_url must be a string"),
                "core_constraint_b87bc7246538",
                phase="contract_validation",
            )
        object.__setattr__(
            self,
            "response_headers",
            _freeze_header_values(self.response_headers, field_name="response_headers"),
        )
        object.__setattr__(self, "plugin_data", _freeze_string_mapping(self.plugin_data, field_name="plugin_data"))
        if not isinstance(self.is_redacted, bool):
            raise classified(
                TypeError("ImageTransportMetadata.is_redacted must be bool"),
                "core_constraint_6ac3ec7c0fbd",
                phase="contract_validation",
            )


@dataclass(frozen=True, slots=True)
class ImageSaveOptions:
    """Minimum save requirements; None leaves an item unspecified."""

    min_width: int | None = None
    min_height: int | None = None
    quality: int | None = None
    optimize: bool | None = None
    progressive: bool | None = None
    lossless: bool | None = None
    compress_level: int | None = None
    exif: bool | None = None


@dataclass(frozen=True, slots=True)
class ImageResource:
    """A manifest image identified by an opaque, non-empty string locator.

    ``url`` is retained as the public field name for compatibility, but it is
    not necessarily a network URL.  A plugin resolves it to the actual
    absolute HTTP(S) ``RequestSpec.url`` in ``create_image_request``.
    """

    url: str
    index: int = 1
    referer: str | None = None
    headers: Mapping[str, str] = field(default_factory=freeze_mapping)
    image_id: str | None = None
    metadata: Mapping[str, str] = field(default_factory=freeze_mapping)
    original_filename: str | None = None
    plugin_data: Mapping[str, object] = field(default_factory=freeze_mapping, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", freeze_mapping(self.headers))
        object.__setattr__(self, "metadata", _freeze_string_mapping(self.metadata, field_name="ImageResource.metadata"))
        object.__setattr__(self, "plugin_data", freeze_plugin_data(self.plugin_data))


@dataclass(frozen=True, slots=True)
class Chapter:
    number: int
    title: str
    subtitle: str = ""
    images: tuple[ImageResource, ...] = ()
    chapter_id: str | None = None
    allow_empty_images: bool | None = field(default=None, kw_only=True, repr=False)
    published_at: str | None = field(default=None, kw_only=True, repr=False)
    publication_date: str | None = field(default=None, kw_only=True, repr=False)
    log_fields: Mapping[str, str] = field(default_factory=freeze_mapping, kw_only=True, repr=False)
    plugin_data: Mapping[str, object] = field(default_factory=freeze_mapping, kw_only=True, repr=False)
    page_url: str | None = field(default=None, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "log_fields", _validate_publication_fields(self))
        if self.allow_empty_images is not None and not isinstance(self.allow_empty_images, bool):
            raise classified(
                TypeError("Chapter.allow_empty_images must be bool or None"),
                "core_constraint_13b169c68666",
                phase="contract_validation",
            )
        object.__setattr__(self, "images", tuple(self.images))
        object.__setattr__(self, "plugin_data", freeze_plugin_data(self.plugin_data))


@dataclass(frozen=True, slots=True)
class DownloadManifest:
    title: str
    chapters: tuple[Chapter, ...]
    content_id: str | None = None
    author: str | None = None
    access: str | None = None
    revision: str | None = None
    metadata: Mapping[str, str] = field(default_factory=freeze_mapping)
    allow_empty_chapters: bool | None = field(default=None, kw_only=True, repr=False)
    published_at: str | None = field(default=None, kw_only=True, repr=False)
    publication_date: str | None = field(default=None, kw_only=True, repr=False)
    log_fields: Mapping[str, str] = field(default_factory=freeze_mapping, kw_only=True, repr=False)
    plugin_data: Mapping[str, object] = field(default_factory=freeze_mapping, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "plugin_data", freeze_plugin_data(self.plugin_data))
        object.__setattr__(self, "log_fields", _validate_publication_fields(self))
        if self.allow_empty_chapters is not None and not isinstance(self.allow_empty_chapters, bool):
            raise classified(
                TypeError("DownloadManifest.allow_empty_chapters must be bool or None"),
                "core_constraint_f24ce8c5a376",
                phase="contract_validation",
            )
        object.__setattr__(self, "chapters", tuple(self.chapters))
        object.__setattr__(
            self,
            "metadata",
            _freeze_string_mapping(self.metadata, field_name="DownloadManifest.metadata"),
        )


@dataclass(frozen=True, slots=True)
class PluginDataView:
    """Non-secret work/chapter/image data; scopes are independent and never merged."""

    work: Mapping[str, object] = field(default_factory=freeze_mapping)
    chapter: Mapping[str, object] = field(default_factory=freeze_mapping)
    image: Mapping[str, object] = field(default_factory=freeze_mapping)

    def __post_init__(self) -> None:
        for name in ("work", "chapter", "image"):
            object.__setattr__(self, name, freeze_plugin_data(getattr(self, name)))

    @classmethod
    def from_resources(
        cls,
        manifest: DownloadManifest | None = None,
        chapter: Chapter | None = None,
        image: ImageResource | None = None,
    ) -> PluginDataView:
        """Share the already validated immutable data, without copying it per image."""
        view = object.__new__(cls)
        for name, resource, expected in (
            ("work", manifest, DownloadManifest),
            ("chapter", chapter, Chapter),
            ("image", image, ImageResource),
        ):
            if resource is not None and not isinstance(resource, expected):
                raise classified(
                    TypeError("plugin data view requires resource DTOs"),
                    "core_constraint_cb90f4e0e537",
                    phase="contract_validation",
                )
            object.__setattr__(view, name, resource.plugin_data if resource is not None else freeze_mapping())
        return view

    def _with_image(self, image: ImageResource) -> PluginDataView:
        view = object.__new__(type(self))
        object.__setattr__(view, "work", self.work)
        object.__setattr__(view, "chapter", self.chapter)
        object.__setattr__(view, "image", image.plugin_data)
        return view


@dataclass(frozen=True, slots=True)
class ManifestInspectionResult:
    """A manifest and optional per-image request resolutions without image fetches."""

    source_url: str
    plugin_id: str
    manifest: DownloadManifest
    request_resolution_performed: bool
    image_requests: tuple[ImageRequestResolution, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.source_url, str) or not isinstance(self.plugin_id, str):
            raise classified(
                TypeError("ManifestInspectionResult source_url and plugin_id must be strings"),
                "core_constraint_73a12b430639",
                phase="contract_validation",
            )
        if not isinstance(self.manifest, DownloadManifest):
            raise classified(
                TypeError("ManifestInspectionResult.manifest must be DownloadManifest"),
                "core_constraint_1ad29338480f",
                phase="contract_validation",
            )
        if not isinstance(self.request_resolution_performed, bool):
            raise classified(
                TypeError("ManifestInspectionResult.request_resolution_performed must be bool"),
                "core_constraint_94887c86e43a",
                phase="contract_validation",
            )
        requests = tuple(self.image_requests)
        if any(not isinstance(value, ImageRequestResolution) for value in requests):
            raise classified(
                TypeError("ManifestInspectionResult.image_requests must contain ImageRequestResolution values"),
                "core_constraint_d2f105fa9677",
                phase="contract_validation",
            )
        if not self.request_resolution_performed and requests:
            raise classified(
                ValueError("manifest-only inspection cannot contain image request resolutions"),
                "core_constraint_d276fd132851",
                phase="contract_validation",
            )
        object.__setattr__(self, "image_requests", requests)

    @property
    def failures(self) -> tuple[ImageRequestResolution, ...]:
        return tuple(
            value for value in self.image_requests if value.status is not ImageRequestResolutionStatus.RESOLVED
        )


@dataclass(frozen=True, slots=True)
class ImageArtifact:
    """Image bytes with the manifest locator that identified their source.

    ``source_url`` preserves the source ``ImageResource.url`` locator rather
    than the final response URL, so transforms can keep using the stable
    per-image value supplied by the manifest.
    """

    data: bytes
    content_type: str
    source_url: str
    image_id: str | None = None
    extension: str | None = None
    history: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "history", tuple(self.history))


class FailureKind(StrEnum):
    FETCH = "fetch"
    PROCESS = "process"
    SAVE = "save"


@dataclass(frozen=True, slots=True)
class ImageFailure:
    kind: FailureKind
    exception_type: str
    message: str
    code: str = "unexpected_image_failure"
    reason: str = "unexpected image failure"
    response_url: str | None = None
    http_status: int | None = None
    output_path: str | None = None
    transport: str | None = None
    diagnostic: DiagnosticSnapshot | None = None


class ImageOutcomeKind(StrEnum):
    SAVED = "saved"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ImageOutcome:
    image: ImageResource
    kind: ImageOutcomeKind
    path: str | None = None
    failure: ImageFailure | None = None
    evidence: dict[str, int | str | bool | None] | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class ChapterResult:
    chapter: Chapter
    outcomes: tuple[ImageOutcome, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "outcomes", tuple(self.outcomes))


@dataclass(frozen=True, slots=True)
class DownloadResult:
    source_url: str
    manifest: DownloadManifest
    chapters: tuple[ChapterResult, ...]
    additional_files: tuple[AdditionalFileOutcome, ...] = ()
    artifact_run_id: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "chapters", tuple(self.chapters))
        object.__setattr__(self, "additional_files", tuple(self.additional_files))

    @property
    def saved_files(self) -> tuple[str, ...]:
        return tuple(
            item.path
            for chapter in self.chapters
            for item in chapter.outcomes
            if item.kind is ImageOutcomeKind.SAVED and item.path is not None
        )

    @property
    def skipped_files(self) -> tuple[str, ...]:
        return tuple(
            item.path
            for chapter in self.chapters
            for item in chapter.outcomes
            if item.kind is ImageOutcomeKind.SKIPPED and item.path is not None
        )

    @property
    def failures(self) -> tuple[ImageFailure, ...]:
        return tuple(item.failure for chapter in self.chapters for item in chapter.outcomes if item.failure is not None)


@dataclass(frozen=True, slots=True)
class UpdateCandidate:
    url: str
    content_id: str | None = None
    revision: str | None = None


class UpdateChangeKind(StrEnum):
    ADDED = "added"
    CHANGED = "changed"
    REMOVED = "removed"


@dataclass(frozen=True, slots=True)
class UpdateChange:
    kind: UpdateChangeKind
    url: str
    content_id: str | None = None
    revision: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateSnapshot:
    source_url: str
    candidates: tuple[UpdateCandidate, ...]
    checked_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidates", tuple(self.candidates))


@dataclass(frozen=True, slots=True)
class UpdateResult:
    source_url: str
    plugin_id: str
    changes: tuple[UpdateChange, ...]
    checked_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "changes", tuple(self.changes))


@dataclass(frozen=True, slots=True)
class WorkflowImageResult:
    chapter_position: int
    image_position: int
    image: ImageResource
    status: Literal["saved", "skipped", "failed", "unprocessed"]
    retained: bool = False
    outcome: ImageOutcome | None = None
    attempted: bool = False


@dataclass(frozen=True, slots=True)
class WorkflowAttemptResult:
    round_number: int
    status: Literal["success", "partial", "failed", "unprocessed"]
    download: DownloadResult | None = None
    error: ErrorInfo | None = None
    images: tuple[WorkflowImageResult, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "images", tuple(self.images))


@dataclass(frozen=True, slots=True)
class WorkflowRoundResult:
    round_number: int
    snapshot: UpdateSnapshot | None
    changes: tuple[UpdateChange, ...] = ()
    selected_urls: tuple[str, ...] = ()
    removed_urls: tuple[str, ...] = ()
    status: Literal["complete", "stopped"] = "complete"
    error: ErrorInfo | None = None

    def __post_init__(self) -> None:
        for name in ("changes", "selected_urls", "removed_urls"):
            object.__setattr__(self, name, tuple(getattr(self, name)))


@dataclass(frozen=True, slots=True)
class WorkflowItemResult:
    url: str
    reasons: tuple[str, ...]
    status: Literal["success", "partial", "failed", "unprocessed", "removed"]
    download: DownloadResult | None = None
    error: ErrorInfo | None = None
    attempts: tuple[WorkflowAttemptResult, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "reasons", tuple(self.reasons))
        object.__setattr__(self, "attempts", tuple(self.attempts))


@dataclass(frozen=True, slots=True)
class WorkflowPlanItem:
    candidate: UpdateCandidate
    selected: bool
    reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "reasons", tuple(self.reasons))


@dataclass(frozen=True, slots=True)
class WorkflowPlanResult:
    source_url: str
    download_scope: Literal["all", "updated"]
    plugin_id: str | None = None
    snapshot: UpdateSnapshot | None = None
    changes: tuple[UpdateChange, ...] = ()
    first_run: bool | None = None
    items: tuple[WorkflowPlanItem, ...] = ()
    stop_error: ErrorInfo | None = None
    cancelled: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "changes", tuple(self.changes))
        object.__setattr__(self, "items", tuple(self.items))

    @property
    def selected_urls(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item.candidate.url for item in self.items if item.selected))


@dataclass(frozen=True, slots=True)
class WorkflowLogResult:
    plan_files: tuple[str, ...] = ()
    progress_enabled: bool = True
    jsonl_path: str | None = None
    text_path: str | None = None
    jsonl_saved: bool | None = None
    text_saved: bool | None = None
    warnings: tuple[str, ...] = ()
    event_sequence: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "plan_files", tuple(self.plan_files))
        object.__setattr__(self, "warnings", tuple(self.warnings))


@dataclass(frozen=True, slots=True)
class WorkflowResult:
    source_url: str
    download_scope: Literal["all", "updated"]
    snapshot: UpdateSnapshot | None
    changes: tuple[UpdateChange, ...]
    items: tuple[WorkflowItemResult, ...]
    stop_error: ErrorInfo | None = None
    cancelled: bool = False
    workflow_retries: int = 1
    workflow_retry_delay: float = 600.0
    workflow_retry_timeout: float | None = None
    rounds: tuple[WorkflowRoundResult, ...] = ()
    timed_out: bool = False
    run_id: str | None = None
    history_saved: bool | None = None
    history_warning: str | None = None
    workflow_log: WorkflowLogResult | None = None
    workflow_log_warning: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "changes", tuple(self.changes))
        object.__setattr__(self, "items", tuple(self.items))
        object.__setattr__(self, "rounds", tuple(self.rounds))

    @property
    def selected_urls(self) -> tuple[str, ...]:
        return tuple(item.url for item in self.items)


@dataclass(frozen=True, slots=True)
class WorkflowRunRecord:
    run_id: str
    plugin_id: str | None
    feed_key: str
    source_url: str
    started_at: datetime
    ended_at: datetime
    exit_code: int
    details: Mapping[str, object]

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", freeze_json(self.details))


@dataclass(frozen=True, slots=True)
class WorkflowStateItem:
    candidate: UpdateCandidate
    completed: bool
    status: Literal["completed", "pending", "cancelled"] | None = None

    def __post_init__(self) -> None:
        status = self.status if self.status is not None else ("completed" if self.completed else "pending")
        if status not in {"completed", "pending", "cancelled"} or self.completed != (status == "completed"):
            raise classified(
                ValueError("inconsistent workflow state"), "core_constraint_f10c12bed03a", phase="contract_validation"
            )
        object.__setattr__(self, "status", status)


WorkflowTargetStatus = Literal["completed", "pending", "cancelled"]


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowTargetSelector:
    url: str | None = None
    url_regex: str | None = None
    all_targets: bool = False
    source_url: str | None = None
    plugin_id: str | None = None
    from_status: WorkflowTargetStatus | None = None

    def __post_init__(self) -> None:
        if sum((self.url is not None, self.url_regex is not None, self.all_targets)) > 1:
            raise classified(
                ValueError("choose one URL selector"), "core_constraint_82e33d33a810", phase="contract_validation"
            )
        if self.from_status not in (None, "completed", "pending", "cancelled"):
            raise classified(
                ValueError("invalid workflow target status"),
                "core_constraint_a14cd080ca68",
                phase="contract_validation",
            )
        if self.url_regex is not None:
            try:
                re.compile(self.url_regex)
            except re.error:
                raise classified(
                    ValueError("invalid URL regular expression"),
                    "core_constraint_a3f424d16dc2",
                    phase="contract_validation",
                ) from None


@dataclass(frozen=True, slots=True)
class WorkflowTargetRecord:
    plugin_id: str
    feed_key: str
    identity: str
    candidate: UpdateCandidate
    status: WorkflowTargetStatus

    @property
    def completed(self) -> bool:
        return self.status == "completed"


@dataclass(frozen=True, slots=True)
class WorkflowTargetChange:
    before: WorkflowTargetRecord | None
    after: WorkflowTargetRecord

    @property
    def requires_write(self) -> bool:
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class WorkflowTargetChangePlan:
    selector: WorkflowTargetSelector
    status: WorkflowTargetStatus | None
    changes: tuple[WorkflowTargetChange, ...]
    baseline: str
    snapshot: UpdateSnapshot | None = None
    plugin_id: str | None = None
    download_scope: Literal["all", "updated"] = "updated"

    def __post_init__(self) -> None:
        object.__setattr__(self, "changes", tuple(self.changes))


@dataclass(frozen=True, slots=True)
class WorkflowTargetChangeResult:
    matched_urls: int
    matched_records: int
    planned_records: int
    approved_urls: int
    approved_records: int
    skipped_urls: int
    skipped_records: int
    unchanged_records: int
    changed_records: int
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class WorkflowStateView:
    plugin_id: str | None
    feed_key: str
    source_url: str | None
    checked_at: datetime | None
    items: tuple[WorkflowStateItem, ...]
    latest_run: WorkflowRunRecord | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple(self.items))


@dataclass(frozen=True, slots=True)
class WorkflowPruneResult:
    deleted_run_ids: tuple[str, ...]
    before_bytes: int
    after_bytes: int
    expired_count: int
    over_limit: bool
    dry_run: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "deleted_run_ids", tuple(self.deleted_run_ids))


class DownloadHookPoint(StrEnum):
    BEFORE_MANIFEST = "before_manifest"
    CHAPTER_READY = "chapter_ready"
    BEFORE_IMAGE_FETCH = "before_image_fetch"
    IMAGE_FETCH_SUCCEEDED = "image_fetch_succeeded"
    BEFORE_IMAGE_SAVE = "before_image_save"
    AFTER_IMAGE_SAVE = "after_image_save"
    IMAGE_FAILED = "image_failed"
    CHAPTER_RESULT_READY = "chapter_result_ready"


@dataclass(frozen=True, slots=True)
class DownloadHook:
    point: DownloadHookPoint
    notify: bool = False
    additional_files: bool = False


@dataclass(frozen=True, slots=True)
class DownloadEvent:
    point: DownloadHookPoint
    operation_id: str
    attempt_number: int
    chapter_number: int | None
    chapter_id: str | None
    image_index: int | None = None
    status: ImageOutcomeKind | None = None
    failure_stage: FailureKind | None = None
    saved: int = 0
    skipped: int = 0
    failed: int = 0
    image_url: str | None = field(default=None, repr=False)
    request_url: str | None = field(default=None, repr=False)
    response_url: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class AdditionalFileSpec:
    file_id: str
    relative_path: str
    request: RequestSpec | None = field(default=None, repr=False)
    data: bytes | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class AdditionalFileHookContext:
    point: DownloadHookPoint
    operation_id: str
    attempt_number: int
    operation_url: str = field(repr=False)
    invocation_id: str = ""
    event: DownloadEvent | None = None
    manifest: DownloadManifest | None = None
    chapter: Chapter | None = None
    image: ImageResource | None = None
    response: RequestResponse | None = field(default=None, repr=False)
    artifact: ImageArtifact | None = field(default=None, repr=False)
    image_outcome: ImageOutcome | None = None
    chapter_result: ChapterResult | None = None


@dataclass(frozen=True, slots=True)
class AdditionalFileReceiveResult:
    hook: AdditionalFileHookContext
    file_id: str
    status: Literal["received", "failed"]
    data: bytes | None = field(default=None, repr=False)
    response: RequestResponse | None = field(default=None, repr=False)
    error: ErrorInfo | None = None


@dataclass(frozen=True, slots=True)
class AdditionalFileSaveResult:
    hook: AdditionalFileHookContext
    file_id: str
    status: Literal["saved", "skipped", "failed"]
    path: str | None = None
    data: bytes | None = field(default=None, repr=False)
    error: ErrorInfo | None = None
    read_error: ErrorInfo | None = None


@dataclass(frozen=True, slots=True)
class AdditionalFileOutcome:
    file_id: str
    point: DownloadHookPoint
    operation_id: str
    invocation_id: str
    attempt_number: int
    chapter_number: int | None
    image_index: int | None
    phase: Literal["declaration", "hook", "receive", "save", "read", "received_callback", "saved_callback"]
    status: Literal["received", "saved", "skipped", "failed", "completed", "no_target"]
    path: str | None = None
    error: ErrorInfo | None = None
