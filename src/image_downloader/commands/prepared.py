"""Validated CLI inputs, separate from parser-owned syntax metadata."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, cast

from ..configuration.models import ImageFormat
from ..immutable import freeze_json
from ..plugins.plugin_manifest import PluginConfigOverrides, PluginDownloadPolicyOverrides, PluginVerificationOverride
from .outcome import CommandOutcome


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfigurationArguments:
    """Configuration selection shared by commands; parser metadata stays outside."""

    config: Path | None = None
    profile: str | None = None
    data_root: Path | None = None
    plugin_root: Path | None = None
    plugin_verification_override: PluginVerificationOverride | None = None
    json_output: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteArguments(ConfigurationArguments):
    fallback_generic: Literal["auto", "enabled", "disabled"] = "auto"
    plugin_id: str | None = None
    force_plugin_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloadOutputArguments(SiteArguments):
    existing_file: Literal["overwrite", "skip", "rename", "error"] | None = None
    image_format: ImageFormat | None = None
    image_quality: int | None = None
    output_dir: Path | None = None
    directory_format: str | None = None
    no_console_log: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloadArguments(DownloadOutputArguments):
    url: str
    inspect_only: bool = False
    refresh_update_snapshot: bool = False
    manifest_only: bool = False
    inspection_data: Literal["url", "http", "all"] = "url"


@dataclass(frozen=True, slots=True, kw_only=True)
class InspectArguments(SiteArguments):
    url: str
    manifest_only: bool = False
    inspection_data: Literal["url", "http", "all"] = "url"


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowArguments(DownloadOutputArguments):
    url: str
    dry_run: bool = False
    candidate_scope: Literal["all", "updated"] | None = None
    workflow_retries: int | None = None
    workflow_retry_delay: float | None = None
    workflow_retry_timeout: float | None = None
    workflow_progress_log: Literal["enabled", "disabled"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DoctorArguments(ConfigurationArguments):
    host: str | None = None
    fallback_generic: Literal["auto", "enabled", "disabled"] = "auto"
    existing_file: Literal["overwrite", "skip", "rename", "error"] | None = None
    image_format: ImageFormat | None = None
    no_console_log: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfigArguments(ConfigurationArguments):
    destination: Path | None = None
    apply: bool = False
    command_args: tuple[str, ...]
    host: str | None = None
    existing_file: Literal["overwrite", "skip", "rename", "error"] | None = None
    image_format: ImageFormat | None = None
    no_console_log: bool = False
    scope: str | None = None
    site: str | None = None
    purpose: str | None = None
    before: str | None = None
    after: str | None = None
    dry_run: bool = False
    origin_values: tuple[str, ...] = ()
    host_values: tuple[str, ...] = ()
    credential_values: tuple[str, ...] = ()
    credential_access: str | None = None
    login: str | None = None
    session_persistence: str | None = None
    explain_url: str | None = None
    auth_use: str | None = None
    target: str | None = None
    credentials: str | None = None
    input_file: Path | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PluginArguments(ConfigurationArguments):
    command_args: tuple[str, ...]
    yes: bool = False
    expected_key_id: str | None = None
    allow_key_change: bool = False
    allow_downgrade: bool = False
    restore_trust: bool = False
    allow_unsigned: bool = False
    content_digest: str | None = None
    forget_trust: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class CookieArguments(ConfigurationArguments):
    cookie_action: Literal["export", "import", "browser-import"]
    cookie_value: str | Path
    chrome_user_data_dir: Path | None = None
    plugin_id: str | None = None
    binding: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StateArguments(ConfigurationArguments):
    command_args: tuple[str, ...]
    plugin_id: str | None = None
    limit: int | None = None
    dry_run: bool = False
    run_id: str | None = None
    workflow_logs_before: datetime | None = None
    url_regex: str | None = None
    all_targets: bool = False
    filter_workflow_url: str | None = None
    query_targets_from_workflow_url: str | None = None
    from_status: Literal["completed", "pending", "cancelled"] | None = None
    status: Literal["completed", "pending", "cancelled"] | None = None
    candidate_scope: Literal["all", "updated"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifyArguments(ConfigurationArguments):
    verify_resource: Literal["logs", "workflow", "artifacts"]
    target: str
    source_dir: Path | None = None
    run_id: str | None = None
    input_file: Path | None = None
    level: str | None = None
    decode: str | None = None
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    reencoded: str | None = None
    decoded: str | None = None
    changed_size: bool = False
    max_seconds: int | None = None
    max_read_bytes: int | None = None
    resume: bool = False
    min_bytes: int | None = None
    max_bytes: int | None = None
    min_width: int | None = None
    max_width: int | None = None
    min_height: int | None = None
    max_height: int | None = None
    min_frames: int | None = None
    max_frames: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CredentialArguments(ConfigurationArguments):
    credential_kind: Literal["plugin", "smtp"]
    credential_action: Literal["set", "list", "delete"]
    credential_plugin_id: str | None = None
    credential_reference: str | None = None
    secret_stdin: bool = False
    yes: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class VaultArguments(ConfigurationArguments):
    vault_action: Literal["init", "status", "backup", "restore", "rotate-key"]
    vault_target: Path | None = None
    passphrase_stdin: bool = False
    resume: bool = False


CommandArguments = (
    DownloadArguments
    | InspectArguments
    | WorkflowArguments
    | DoctorArguments
    | ConfigArguments
    | PluginArguments
    | CookieArguments
    | StateArguments
    | VerifyArguments
    | CredentialArguments
    | VaultArguments
)

_ARGUMENT_TYPES: dict[str, type[ConfigurationArguments]] = {
    "download": DownloadArguments,
    "inspect": InspectArguments,
    "workflow": WorkflowArguments,
    "doctor": DoctorArguments,
    "config": ConfigArguments,
    "plugin": PluginArguments,
    "cookie": CookieArguments,
    "state": StateArguments,
    "verify": VerifyArguments,
    "credential": CredentialArguments,
    "vault": VaultArguments,
}


def command_arguments(name: str, namespace: argparse.Namespace) -> CommandArguments:
    """Copy validated parser values once into the command's closed, immutable shape."""
    argument_type = _ARGUMENT_TYPES[name]
    values = {
        field.name: getattr(namespace, field.name) for field in fields(argument_type) if hasattr(namespace, field.name)
    }
    if "command_args" in values:
        values["command_args"] = tuple(values["command_args"])
    for member in ("include", "exclude", "origin_values", "host_values", "credential_values"):
        if member in values:
            values[member] = tuple(values[member])
    return cast(CommandArguments, argument_type(**values))


@dataclass(frozen=True, slots=True)
class PreparedCommand:
    name: str
    arguments: CommandArguments
    plugin_config: PluginConfigOverrides
    download_policy: PluginDownloadPolicyOverrides
    auth_replacements: PluginConfigOverrides = field(default_factory=dict)
    auth_patches: PluginConfigOverrides = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "auth_replacements", cast(PluginConfigOverrides, freeze_json(self.auth_replacements)))
        object.__setattr__(self, "auth_patches", cast(PluginConfigOverrides, freeze_json(self.auth_patches)))
        object.__setattr__(self, "plugin_config", cast(PluginConfigOverrides, freeze_json(self.plugin_config)))
        object.__setattr__(
            self, "download_policy", cast(PluginDownloadPolicyOverrides, freeze_json(self.download_policy))
        )


class CommandHandler(Protocol):
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int: ...
