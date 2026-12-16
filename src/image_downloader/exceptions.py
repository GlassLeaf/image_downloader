"""Public exception hierarchy for image-downloader.

The former catch-all exception is intentionally absent. Callers should catch
the smallest exception family that matches the recovery they can perform.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Final
from urllib.parse import urlsplit

from ._diagnostic import DiagnosticSnapshot

if TYPE_CHECKING:
    from .diagnostics import Diagnostic
    from .models import WorkflowPlanResult, WorkflowResult


@dataclass(frozen=True, slots=True)
class ImageFailureContext:
    """Classified image context, attached only after its failure has been reported."""

    stage: str
    transport: str
    image_url: str
    response_url: str | None = None
    http_status: int | None = None
    output_path: str | None = None


class ImageDownloaderError(Exception):
    """Base class for expected application failures."""

    code = "image_downloader_error"
    reason = "image downloader operation failed"
    image_failure: ImageFailureContext | None = None
    _core_diagnostic: Diagnostic | None = None
    _core_snapshot: DiagnosticSnapshot | None = None


class ConfigurationError(ImageDownloaderError, ValueError):
    # Internal YAML lookup path; never included in public diagnostics.
    _core_configuration_path: tuple[str, ...] = ()
    code = "configuration_error"
    reason = "configuration is invalid"


class ArgumentError(ConfigurationError):
    """The command-line input is invalid before configuration resolution."""

    code = "argument_error"
    reason = "command-line arguments are invalid"


class WorkflowRetryTimeoutError(ImageDownloaderError):
    code = "workflow_retry_timeout"
    reason = "workflow retry time limit was reached"


class PluginError(ImageDownloaderError):
    code = "plugin_error"
    reason = "plugin operation failed"


class UpdateCheckUnsupportedError(PluginError):
    """The selected plugin cannot provide a complete update snapshot."""

    code = "update_check_unsupported"
    reason = "selected plugin does not support update checks"


class UnsupportedSiteFeatureError(PluginError):
    """A site requires a capability outside the v3 plugin contract."""

    code = "unsupported_site_feature"
    reason = "site requires an unsupported feature"


class AuthenticationError(ImageDownloaderError):
    code = "authentication_error"
    reason = "authentication failed"


class AuthScopeError(ConfigurationError):
    code = "auth_scope_error"
    reason = "request origin has no compatible authentication declaration"


class AuthReentryError(PluginError):
    code = "auth_reentry_error"
    reason = "authentication hooks must use AuthContext.requests"


class AuthStateUnknownError(AuthenticationError):
    code = "auth_state_unknown"
    reason = "authentication state could not be verified"


class CredentialAccessDeniedError(AuthenticationError):
    code = "credential_access_denied"
    reason = "credential delivery is denied for this site"


class LoginDeniedError(AuthenticationError):
    code = "login_denied"
    reason = "login or credential renewal is denied for this site"


class LoginApprovalRequiredError(AuthenticationError):
    code = "login_approval_required"
    reason = "login requires approval; configure auth_access for unattended use"


class PermissionApprovalRequiredError(AuthenticationError):
    code = "permission_approval_required"
    reason = "authentication permission requires approval; configure allow or deny for unattended use"


class SecretNotFoundError(AuthenticationError):
    code = "secret_not_found"
    reason = "required secret was not found"


_VAULT_REASONS = {
    "missing": "credential vault is not initialized",
    "key_missing": "credential vault master key is missing",
    "access": "credential vault cannot be accessed",
    "backend": "a supported secure OS keyring backend is required",
    "corrupt": "credential vault data cannot be authenticated",
    "format": "credential vault format is unsupported",
    "scope": "credential vault data belongs to a different scope",
    "pending": "credential vault operation is incomplete; resume the operation",
    "rotation": "credential vault key rotation requires vault rotate-key --resume",
    "no_rotation": "credential vault has no key rotation to resume",
    "size": "credential vault input exceeds the size limit",
    "input": "credential vault input is invalid",
    "destination": "credential vault restore requires an empty destination",
    "exists": "credential vault backup destination already exists",
}


class VaultError(AuthenticationError):
    """A storage failure that never publishes provider errors or input values."""

    code = "vault_error"
    reason = "credential vault operation failed"

    def __init__(self, kind: str) -> None:
        self.code = "vault_" + (kind if kind in _VAULT_REASONS else "error")
        self.reason = _VAULT_REASONS.get(kind, type(self).reason)
        super().__init__(self.reason)


class RequestError(ImageDownloaderError):
    """The image or plugin HTTP request could not complete as requested."""

    code = "request_error"
    reason = "HTTP request failed"


class HttpTransportError(RequestError):
    code = "http_transport_error"
    reason = "HTTP transport failed"


class DestinationPolicyError(RequestError):
    code = "destination_policy_error"
    reason = "HTTP destination rejected by the public-only policy"

    def __init__(self) -> None:
        super().__init__(self.reason)


class HttpStatusError(RequestError):
    code = "http_status_error"
    reason = "HTTP server returned an error response"

    def __init__(self, status: int, *, response_url: str | None = None) -> None:
        super().__init__(f"HTTP request failed: {status}")
        self.status = status
        self.response_url = response_url


class RedirectPolicyError(RequestError):
    code = "redirect_policy_error"
    reason = "HTTP redirect violates the configured policy"

    def __init__(
        self,
        message: str | None = None,
        *,
        request_url: str | None = None,
        redirect_url: str | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message or self.reason)
        self.request_url = request_url
        self.redirect_url = redirect_url
        self.http_status = http_status
        # ``response_url`` is the URL of the response that carried the rejected
        # redirect, which is the most useful final-response field for diagnostics.
        self.response_url = request_url


class ResponseSizeLimitError(RequestError):
    code = "response_size_limit_error"
    reason = "HTTP response exceeds the configured byte limit"

    def __init__(
        self,
        message: str | None = None,
        *,
        response_url: str | None = None,
        http_status: int | None = None,
        limit_bytes: int | None = None,
    ) -> None:
        super().__init__(message or self.reason)
        self.response_url = response_url
        self.http_status = http_status
        self.limit_bytes = limit_bytes


class ImageProcessingError(ImageDownloaderError):
    """An HTTP response was obtained but cannot be processed as an image."""

    code = "image_processing_error"
    reason = "image processing failed"


class ImageDecodeError(ImageProcessingError):
    code = "image_decode_error"
    reason = "image data cannot be decoded"


class UnsupportedImageFormatError(ImageProcessingError):
    code = "unsupported_image_format"
    reason = "image format is unsupported"

    def __init__(self, image_format: str) -> None:
        super().__init__(f"unsupported image format: {image_format}")
        self.image_format = image_format


class ImageContentTypeError(ImageProcessingError):
    code = "image_content_type_error"
    reason = "image response has a non-image content type"


class ImageMimeMismatchError(ImageProcessingError):
    code = "image_mime_mismatch"
    reason = "declared image MIME does not match image data"


class ImageDimensionLimitError(ImageProcessingError):
    code = "image_dimension_limit_error"
    reason = "image dimensions exceed the configured pixel limit"


class ImageWorkerError(ImageProcessingError):
    code = "image_worker_error"
    reason = "image worker process failed"


class ImageProcessorClosedError(ImageProcessingError):
    code = "image_processor_closed"
    reason = "image processor is closed"


class PathLengthDiagnostic(StrEnum):
    COMPONENT = "component"
    PATH = "path"
    POSSIBLE = "possible"


class StorageError(ImageDownloaderError):
    code = "storage_error"
    reason = "storage operation failed"
    path_length_diagnostic: PathLengthDiagnostic | None = None


class WorkflowPlanLogError(StorageError):
    code = "workflow_plan_log_error"
    reason = "workflow execution plan could not be saved"


class OutputAllocationError(StorageError):
    code = "output_allocation_error"
    reason = "could not allocate a unique output filename"


class ExistingFileConflictError(StorageError):
    """An existing output is protected by the ``existing-file=error`` policy."""

    code = "existing_file_conflict"
    reason = "output file already exists and existing-file=error prevents overwrite"

    def __init__(self, relative_path: str | Path) -> None:
        super().__init__(self.reason)
        self.relative_path = Path(relative_path)
        self.policy = "error"


class UpdateStateError(StorageError):
    code = "update_state_error"
    reason = "update state is invalid or cannot be read"


class WorkflowStateFormatError(UpdateStateError):
    code = "workflow_state_format_error"
    reason = "workflow.json uses the obsolete completed format; recreate it with status records"


class WorkflowStateConflictError(UpdateStateError):
    code = "workflow_state_conflict_error"
    reason = "workflow state changed during confirmation; rerun the command and confirm the new plan"


class StorageSafetyError(StorageError):
    """A filesystem operation would leave its configured trusted root."""

    code = "storage_safety_error"
    reason = "storage operation would escape its trusted root"


class InterProcessLockError(StorageError):
    """An inter-process lock could not be acquired or released safely."""

    code = "interprocess_lock_error"
    reason = "inter-process lock operation failed"


class WorkflowExecutionError(ImageDownloaderError):
    """A stopped workflow with its settled partial result and original cause."""

    code = "workflow_execution_error"
    reason = "workflow execution stopped"

    def __init__(self, result: WorkflowResult, cause: Exception) -> None:
        super().__init__(self.reason)
        self.result, self.cause = result, cause
        self.__cause__ = cause


class WorkflowPlanError(ImageDownloaderError):
    """An unsuccessful workflow preview with its confirmed partial result."""

    code = "workflow_plan_error"
    reason = "workflow planning stopped"

    def __init__(self, result: WorkflowPlanResult, cause: Exception) -> None:
        super().__init__(self.reason)
        self.result, self.cause = result, cause
        self.__cause__ = cause


class WorkflowCancelledError(asyncio.CancelledError):
    """Cancellation remains cancellation and carries the settled workflow result."""

    def __init__(self, result: WorkflowResult) -> None:
        super().__init__("workflow cancelled")
        self.result = result


class WorkflowPlanCancelledError(asyncio.CancelledError):
    """A cancelled preview with the information confirmed before interruption."""

    def __init__(self, result: WorkflowPlanResult) -> None:
        super().__init__("workflow planning cancelled")
        self.result = result


def operation_cause(error: BaseException) -> BaseException:
    """Recover the operational cause for existing diagnostics and CLI status codes."""
    seen: set[int] = set()
    while isinstance(error, (WorkflowExecutionError, WorkflowPlanError)) and id(error) not in seen and len(seen) < 32:
        seen.add(id(error))
        cause = error.cause
        if not isinstance(cause, BaseException):
            break
        error = cause
    return error


@dataclass(frozen=True, slots=True)
class ErrorCatalogEntry:
    """One stable, user-facing contract entry for a public exception."""

    exception: type[ImageDownloaderError]
    attributes: tuple[str, ...] = ()

    @property
    def exception_name(self) -> str:
        return self.exception.__name__

    @property
    def code(self) -> str:
        return self.exception.code

    @property
    def reason(self) -> str:
        return self.exception.reason


ERROR_CATALOG: Final[tuple[ErrorCatalogEntry, ...]] = (
    ErrorCatalogEntry(ImageDownloaderError),
    ErrorCatalogEntry(WorkflowExecutionError, ("result", "cause")),
    ErrorCatalogEntry(WorkflowPlanError, ("result", "cause")),
    ErrorCatalogEntry(WorkflowRetryTimeoutError),
    ErrorCatalogEntry(ConfigurationError),
    ErrorCatalogEntry(ArgumentError),
    ErrorCatalogEntry(PluginError),
    ErrorCatalogEntry(UpdateCheckUnsupportedError),
    ErrorCatalogEntry(UnsupportedSiteFeatureError),
    ErrorCatalogEntry(AuthenticationError),
    ErrorCatalogEntry(AuthScopeError),
    ErrorCatalogEntry(AuthReentryError),
    ErrorCatalogEntry(AuthStateUnknownError),
    ErrorCatalogEntry(CredentialAccessDeniedError),
    ErrorCatalogEntry(LoginDeniedError),
    ErrorCatalogEntry(LoginApprovalRequiredError),
    ErrorCatalogEntry(PermissionApprovalRequiredError),
    ErrorCatalogEntry(SecretNotFoundError),
    ErrorCatalogEntry(VaultError),
    ErrorCatalogEntry(RequestError),
    ErrorCatalogEntry(HttpTransportError),
    ErrorCatalogEntry(DestinationPolicyError),
    ErrorCatalogEntry(HttpStatusError, ("status", "response_url")),
    ErrorCatalogEntry(RedirectPolicyError, ("request_url", "redirect_url", "response_url", "http_status")),
    ErrorCatalogEntry(ResponseSizeLimitError, ("response_url", "http_status", "limit_bytes")),
    ErrorCatalogEntry(ImageProcessingError),
    ErrorCatalogEntry(ImageDecodeError),
    ErrorCatalogEntry(UnsupportedImageFormatError, ("image_format",)),
    ErrorCatalogEntry(ImageContentTypeError),
    ErrorCatalogEntry(ImageMimeMismatchError),
    ErrorCatalogEntry(ImageDimensionLimitError),
    ErrorCatalogEntry(ImageWorkerError),
    ErrorCatalogEntry(ImageProcessorClosedError),
    ErrorCatalogEntry(StorageError),
    ErrorCatalogEntry(WorkflowPlanLogError),
    ErrorCatalogEntry(OutputAllocationError),
    ErrorCatalogEntry(ExistingFileConflictError, ("relative_path", "policy")),
    ErrorCatalogEntry(UpdateStateError),
    ErrorCatalogEntry(WorkflowStateFormatError),
    ErrorCatalogEntry(WorkflowStateConflictError),
    ErrorCatalogEntry(StorageSafetyError),
    ErrorCatalogEntry(InterProcessLockError),
)

PUBLIC_EXCEPTION_NAMES: Final[frozenset[str]] = frozenset(entry.exception_name for entry in ERROR_CATALOG)
_ERROR_REASONS = {entry.code: entry.reason for entry in ERROR_CATALOG}
_ERROR_REASONS.update({"vault_" + kind: reason for kind, reason in _VAULT_REASONS.items()})
_ERROR_REASONS.update(
    {
        "unexpected_image_failure": "unexpected image failure",
        "unexpected_runtime_error": "unexpected runtime failure",
    }
)


@dataclass(frozen=True, slots=True)
class ErrorInfo:
    """Safe diagnostic information shared by events and machine output."""

    code: str
    reason: str
    exception: str
    message: str
    response_url: str | None = None
    http_status: int | None = None
    output_path: str | None = None
    diagnostic: DiagnosticSnapshot | None = field(default=None, compare=False)


_PATH_LENGTH_MESSAGES = {
    "component": "A file or directory name exceeds the filesystem limit. Shorten the output name or configured path.",
    "path": "The storage path exceeds a path length limit. Use a shorter --output-dir for downloads "
    "or storage.data_root for profile data; on Windows, check long-path support.",
    "possible": "The parent directory exists, but creation failed on a long Windows path. A path length limit may be "
    "responsible. Use a shorter --output-dir or storage.data_root and check Windows long-path support.",
}


def error_info_for(error: BaseException) -> ErrorInfo:
    """Keep diagnostic capture failures from replacing the operational failure."""
    try:
        return _error_info_for(error)
    except Exception:
        entry = next((entry for entry in reversed(ERROR_CATALOG) if isinstance(error, entry.exception)), None)
        if entry is not None:
            name = type(error).__name__ if type(error).__name__ in PUBLIC_EXCEPTION_NAMES else "ImageDownloaderError"
            return ErrorInfo(entry.code, entry.reason, name, entry.reason)
        return ErrorInfo(
            "unexpected_runtime_error",
            "unexpected runtime failure",
            "UnknownError",
            "an unexpected runtime failure occurred",
        )


def _error_info_for(error: BaseException) -> ErrorInfo:
    """Return the stable public view of an error without exposing ``str(error)``."""

    from ._diagnostic import snapshot as make_snapshot
    from ._diagnostic import snapshot_for

    error = operation_cause(error)
    snapshot = snapshot_for(error)
    if not isinstance(error, ImageDownloaderError):
        return ErrorInfo(
            "unexpected_runtime_error",
            _ERROR_REASONS["unexpected_runtime_error"],
            "UnknownError",
            "an unexpected runtime failure occurred",
            diagnostic=snapshot,
        )
    code = error.code if type(error.code) is str and error.code in _ERROR_REASONS else ImageDownloaderError.code
    if snapshot is not None and snapshot.kind == "error_" + code and not snapshot.context and not snapshot.related:
        snapshot = None
    reason = _ERROR_REASONS[code]
    exception = type(error).__name__ if type(error).__name__ in PUBLIC_EXCEPTION_NAMES else "ImageDownloaderError"
    output_path = None
    if isinstance(error, ExistingFileConflictError) and isinstance(error.relative_path, Path):
        relative = error.relative_path
        windows = PureWindowsPath(str(relative))
        if not relative.anchor and not windows.anchor and ".." not in relative.parts and ".." not in windows.parts:
            output_path = str(relative)
    response_url = getattr(error, "response_url", None)
    http_status = getattr(error, "http_status", getattr(error, "status", None))
    if (
        type(response_url) is not str
        or urlsplit(response_url).scheme not in {"http", "https"}
        or not urlsplit(response_url).hostname
    ):
        response_url = None
    if type(http_status) is not int or not 100 <= http_status <= 599:
        http_status = None
    message = reason
    if type(error) is StorageError:
        diagnostic = error.path_length_diagnostic
        if isinstance(diagnostic, PathLengthDiagnostic):
            message = _PATH_LENGTH_MESSAGES.get(diagnostic, reason)
            specific = make_snapshot("path_length_" + diagnostic.value)
            if specific is not None:
                snapshot = (
                    replace(
                        specific,
                        context=snapshot.context,
                        related=snapshot.related,
                        omitted_count=snapshot.omitted_count,
                    )
                    if snapshot
                    else specific
                )
    return ErrorInfo(code, reason, exception, message, response_url, http_status, output_path, snapshot)


def error_catalog_markdown() -> str:
    """Render the checked public exception table embedded in the API document."""

    rows = ["| exception | code | reason | public attributes |", "| --- | --- | --- | --- |"]
    for entry in ERROR_CATALOG:
        attributes = ", ".join(f"`{value}`" for value in entry.attributes) or "—"
        rows.append(f"| `{entry.exception_name}` | `{entry.code}` | {entry.reason} | {attributes} |")
    return "\n".join(rows)


def error_reason_for_code(code: str | None) -> str | None:
    """Return a notification-safe reason for one application error code."""

    if code is None:
        return None
    return _ERROR_REASONS.get(code)
