"""Pure projections of application download results for CLI output."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..application.additional_files import additional_file_payload
from ..diagnostic_rendering import concrete
from ..exceptions import ErrorInfo, error_reason_for_code
from ..models import DownloadResult
from ..privacy.log_safety import safe_exception_name, safe_relative_path, safe_url


def download_errors(result: DownloadResult | None) -> Iterator[ErrorInfo]:
    if result is not None:
        for failure in result.failures:
            reason = error_reason_for_code(failure.code) or "unexpected image failure"
            yield ErrorInfo(failure.code, reason, failure.exception_type, reason, diagnostic=failure.diagnostic)
        for item in result.additional_files:
            if item.error is not None:
                yield item.error


def download_payload(result: DownloadResult, output_root: Path) -> dict[str, object]:
    return {
        **({"artifact_run_id": result.artifact_run_id} if getattr(result, "artifact_run_id", None) else {}),
        "saved": result.saved_files,
        "additional_files": additional_file_payload(result, output_root),
        "skipped": result.skipped_files,
        "failures": [
            {
                "kind": item.kind,
                "exception": safe_exception_name(item.exception_type),
                "message": error_reason_for_code(item.code) or "image failure",
                "code": item.code,
                "reason": error_reason_for_code(item.code) or "image failure",
                "output_path": safe_relative_path(item.output_path, output_root)
                if item.output_path is not None and Path(item.output_path).is_absolute()
                else item.output_path,
                "response_url": safe_url(item.response_url) if item.response_url is not None else None,
                "http_status": item.http_status,
                "transport": item.transport,
                **concrete(item.code, item.diagnostic, item.message),
            }
            for item in result.failures
        ],
    }
