"""Immutable inputs to the public application operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

from .._diagnostic import classified
from .._numeric import numeric_value_error
from ..configuration.models import AppConfig, ImageFormat
from ..diagnostics import configuration_error
from ..exceptions import ConfigurationError
from ..immutable import freeze_json
from ..plugins.plugin_manifest import PluginAuthAccessOverrides, PluginConfigOverrides, PluginDownloadPolicyOverrides


def _freeze_options(request: object, name: str, value: PluginConfigOverrides | None) -> None:
    if value is not None:
        object.__setattr__(request, name, cast(PluginConfigOverrides, freeze_json(value)))


def _validate_selection(plugin_id: str | None, force_plugin: bool, fallback_override: bool | None) -> None:
    if plugin_id is not None and fallback_override is not None:
        raise classified(
            ConfigurationError("explicit plugin selection cannot be combined with fallback_override"),
            "core_explicit_plugin_selection_cannot_be_combined_with_fallb_3960de1b",
            {},
            phase="download",
        )
    if force_plugin and plugin_id is None:
        raise classified(
            ConfigurationError("force_plugin requires plugin_id"),
            "core_force_plugin_requires_plugin_id_fd19a8cd",
            {},
            phase="download",
        )


def _validate_format(value: ImageFormat | None) -> None:
    if value not in (None, "ORIGINAL", "JPEG", "PNG", "WEBP"):
        raise classified(
            ValueError("image_format must be ORIGINAL, JPEG, PNG, WEBP, or None"),
            "core_constraint_016112ff5bff",
            phase="application",
        )


def validate_image_output(image_format: ImageFormat | None, image_quality: int | None) -> None:
    _validate_format(image_format)
    if image_quality is not None:
        if type(image_quality) is not int or not 0 <= image_quality <= 100:
            raise classified(
                ValueError("image_quality must be an integer between 0 and 100"),
                "core_constraint_a6ccd35d5915",
                phase="application",
            )
        if image_format == "ORIGINAL":
            raise classified(
                ValueError("ORIGINAL image format cannot be combined with image_quality"),
                "core_constraint_5e76f99e4881",
                phase="application",
            )


def resolve_image_output(
    config: AppConfig, image_format: ImageFormat | None, image_quality: int | None
) -> ImageFormat | None:
    """Resolve operation settings over persistent policy without mutating either."""
    validate_image_output(image_format, image_quality)
    resolved = image_format if image_format is not None else config.output.image_format
    if resolved == "ORIGINAL" and image_quality is not None:
        raise classified(
            configuration_error(
                "output.image_format ORIGINAL cannot be combined with image_quality; "
                "override the format with JPEG, PNG, or WEBP",
                "configuration_value",
                field="output.image_format",
            ),
            "core_output_image_format_original_cannot_be_combined_with_im_ece09353",
            {},
            field="output.image_format",
        )
    return resolved


def _validate_retry(retries: int, delay: float, timeout: float | None) -> None:
    # API retry counts have no float-conversion bound; durations must be finite.
    if type(retries) is not int or retries < 0:
        raise classified(
            ValueError("workflow_retries must be a non-negative integer"),
            "core_constraint_10ef9203ebf0",
            phase="application",
        )
    for name, value, positive in (
        ("workflow_retry_delay", delay, False),
        ("workflow_retry_timeout", timeout, True),
    ):
        if name == "workflow_retry_timeout" and value is None:
            continue
        error = numeric_value_error(value, positive=positive)
        if error is not None:
            raise classified(ValueError(f"{name} {error}"), "core_constraint_4d2454ec8d8b", phase="application")


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloadRequest:
    """Inputs for the download operation."""

    url: str
    plugin_overrides: PluginConfigOverrides | None = None
    plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None
    plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None
    plugin_auth_access_patches: PluginAuthAccessOverrides | None = None
    fallback_override: bool | None = None
    plugin_id: str | None = None
    force_plugin: bool = False
    plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None
    image_format: ImageFormat | None = None
    image_quality: int | None = None

    def __post_init__(self) -> None:
        _validate_selection(self.plugin_id, self.force_plugin, self.fallback_override)
        _freeze_options(self, "plugin_overrides", self.plugin_overrides)
        from ..credentials.overrides import validate_auth_changes

        validate_auth_changes(
            self.plugin_auth_access_overrides, self.plugin_auth_access_replacements, self.plugin_auth_access_patches
        )
        _freeze_options(self, "plugin_auth_access_overrides", self.plugin_auth_access_overrides)
        _freeze_options(self, "plugin_auth_access_replacements", self.plugin_auth_access_replacements)
        _freeze_options(self, "plugin_auth_access_patches", self.plugin_auth_access_patches)
        _freeze_options(self, "plugin_download_policy_overrides", self.plugin_download_policy_overrides)
        validate_image_output(self.image_format, self.image_quality)


@dataclass(frozen=True, slots=True, kw_only=True)
class InspectRequest:
    """Inputs for the inspect operation."""

    url: str
    plugin_overrides: PluginConfigOverrides | None = None
    plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None
    plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None
    plugin_auth_access_patches: PluginAuthAccessOverrides | None = None
    fallback_override: bool | None = None
    plugin_id: str | None = None
    force_plugin: bool = False
    resolve_image_requests: bool = True

    def __post_init__(self) -> None:
        _validate_selection(self.plugin_id, self.force_plugin, self.fallback_override)
        _freeze_options(self, "plugin_overrides", self.plugin_overrides)
        from ..credentials.overrides import validate_auth_changes

        validate_auth_changes(
            self.plugin_auth_access_overrides, self.plugin_auth_access_replacements, self.plugin_auth_access_patches
        )
        _freeze_options(self, "plugin_auth_access_overrides", self.plugin_auth_access_overrides)
        _freeze_options(self, "plugin_auth_access_replacements", self.plugin_auth_access_replacements)
        _freeze_options(self, "plugin_auth_access_patches", self.plugin_auth_access_patches)
        if not isinstance(self.resolve_image_requests, bool):
            raise classified(
                TypeError("resolve_image_requests must be bool"), "core_constraint_76e2648a27e7", phase="application"
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateCheckRequest:
    """Inputs for the check_updates operation."""

    url: str
    plugin_overrides: PluginConfigOverrides | None = None
    plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None
    plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None
    plugin_auth_access_patches: PluginAuthAccessOverrides | None = None
    fallback_override: bool | None = None
    plugin_id: str | None = None
    force_plugin: bool = False
    plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None

    def __post_init__(self) -> None:
        _validate_selection(self.plugin_id, self.force_plugin, self.fallback_override)
        _freeze_options(self, "plugin_overrides", self.plugin_overrides)
        from ..credentials.overrides import validate_auth_changes

        validate_auth_changes(
            self.plugin_auth_access_overrides, self.plugin_auth_access_replacements, self.plugin_auth_access_patches
        )
        _freeze_options(self, "plugin_auth_access_overrides", self.plugin_auth_access_overrides)
        _freeze_options(self, "plugin_auth_access_replacements", self.plugin_auth_access_replacements)
        _freeze_options(self, "plugin_auth_access_patches", self.plugin_auth_access_patches)
        _freeze_options(self, "plugin_download_policy_overrides", self.plugin_download_policy_overrides)


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowPlanRequest:
    """Inputs for the plan_workflow operation."""

    url: str
    download_scope: Literal["all", "updated"] = "updated"
    plugin_overrides: PluginConfigOverrides | None = None
    plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None
    plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None
    plugin_auth_access_patches: PluginAuthAccessOverrides | None = None
    fallback_override: bool | None = None
    plugin_id: str | None = None
    force_plugin: bool = False
    plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None

    def __post_init__(self) -> None:
        _validate_selection(self.plugin_id, self.force_plugin, self.fallback_override)
        _freeze_options(self, "plugin_overrides", self.plugin_overrides)
        from ..credentials.overrides import validate_auth_changes

        validate_auth_changes(
            self.plugin_auth_access_overrides, self.plugin_auth_access_replacements, self.plugin_auth_access_patches
        )
        _freeze_options(self, "plugin_auth_access_overrides", self.plugin_auth_access_overrides)
        _freeze_options(self, "plugin_auth_access_replacements", self.plugin_auth_access_replacements)
        _freeze_options(self, "plugin_auth_access_patches", self.plugin_auth_access_patches)
        _freeze_options(self, "plugin_download_policy_overrides", self.plugin_download_policy_overrides)
        if self.download_scope not in ("all", "updated"):
            raise classified(
                ValueError("download_scope must be all or updated"), "core_constraint_772bb55af997", phase="application"
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowRequest:
    """Inputs for the workflow operation."""

    url: str
    download_scope: Literal["all", "updated"] = "updated"
    workflow_retries: int = 1
    workflow_retry_delay: float = 600.0
    workflow_retry_timeout: float | None = None
    workflow_progress_log: bool | None = None
    plugin_overrides: PluginConfigOverrides | None = None
    plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None
    plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None
    plugin_auth_access_patches: PluginAuthAccessOverrides | None = None
    fallback_override: bool | None = None
    plugin_id: str | None = None
    force_plugin: bool = False
    plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None
    image_format: ImageFormat | None = None
    image_quality: int | None = None

    def __post_init__(self) -> None:
        _validate_selection(self.plugin_id, self.force_plugin, self.fallback_override)
        _freeze_options(self, "plugin_overrides", self.plugin_overrides)
        from ..credentials.overrides import validate_auth_changes

        validate_auth_changes(
            self.plugin_auth_access_overrides, self.plugin_auth_access_replacements, self.plugin_auth_access_patches
        )
        _freeze_options(self, "plugin_auth_access_overrides", self.plugin_auth_access_overrides)
        _freeze_options(self, "plugin_auth_access_replacements", self.plugin_auth_access_replacements)
        _freeze_options(self, "plugin_auth_access_patches", self.plugin_auth_access_patches)
        _freeze_options(self, "plugin_download_policy_overrides", self.plugin_download_policy_overrides)
        validate_image_output(self.image_format, self.image_quality)
        if self.download_scope not in ("all", "updated"):
            raise classified(
                ValueError("download_scope must be all or updated"), "core_constraint_772bb55af997", phase="application"
            )
        _validate_retry(self.workflow_retries, self.workflow_retry_delay, self.workflow_retry_timeout)
        if self.workflow_progress_log is not None and type(self.workflow_progress_log) is not bool:
            raise classified(
                ValueError("workflow_progress_log must be bool or None"),
                "core_constraint_ae414bf4e5b1",
                phase="application",
            )
