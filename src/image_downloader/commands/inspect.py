"""Read-only manifest and image-request inspection CLI command."""

from __future__ import annotations

import base64
import sys
from contextlib import redirect_stdout
from urllib.parse import urlparse

from .._diagnostic import classified
from ..application.requests import InspectRequest
from ..application.runtime_configuration import ConfiguredRuntimeComposer as RuntimeComposer
from ..configuration.runtime_configuration import apply_runtime_overrides
from ..diagnostic_rendering import concrete
from ..immutable import thaw_json
from ..models import (
    Chapter,
    DownloadManifest,
    EffectiveRequestPreview,
    ManifestInspectionResult,
    RequestSpec,
)
from .constants import EXIT_PARTIAL, EXIT_SUCCESS
from .context import execution_context
from .outcome import CommandOutcome
from .prepared import DownloadArguments, InspectArguments, PreparedCommand
from .setup import _fallback, _plugin_root, _resolved_config_for


class InspectCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        return await inspect_command(command, outcome)


async def inspect_command(command: PreparedCommand, outcome: CommandOutcome) -> int:
    """Run inspection for the canonical command and the download alias."""
    args = command.arguments
    assert isinstance(args, (InspectArguments, DownloadArguments))
    outcome.expect_shutdown()
    hostname = urlparse(args.url).hostname
    overrides = command.plugin_config
    plugin_id = args.plugin_id or args.force_plugin_id
    force_plugin = args.force_plugin_id is not None
    resolved = _resolved_config_for(
        args,
        hostname,
        rewrite_user_layers=False,
    )
    config, config_root = resolved.config, resolved.config_root
    # Registry discovery/import can execute plugin module top-level code. Keep a
    # plugin's accidental stdout from corrupting the one result object as well.
    with redirect_stdout(sys.stderr):
        service = RuntimeComposer(
            apply_runtime_overrides(
                resolved, auth_replacements=command.auth_replacements, auth_patches=command.auth_patches
            ),
            config_root=config_root,
            plugin_root=_plugin_root(args, config),
            plugin_verification_override=args.plugin_verification_override,
            **execution_context().runtime_options,
        )._compose_for_inspection()
    async with outcome.closing(service.close):
        # Plugin output must not mix with the one structured command result.
        with redirect_stdout(sys.stderr):
            result = await service.inspect(
                InspectRequest(
                    url=args.url,
                    plugin_overrides=overrides,
                    fallback_override=_fallback(args),
                    plugin_id=plugin_id,
                    force_plugin=force_plugin,
                    resolve_image_requests=not args.manifest_only,
                )
            )
        payload = _inspection_json(result, args.inspection_data)
        outcome.set_result(payload, EXIT_PARTIAL if result.failures else EXIT_SUCCESS)
    return outcome.exit_code


def _request_json(request: RequestSpec) -> dict[str, object]:
    return {
        "url": request.url,
        "method": request.method,
        "headers": dict(request.headers),
        "cookies": dict(request.cookies),
        "referer": request.referer,
        "query": dict(request.query),
        "form": dict(request.form),
        "json": thaw_json(request.json),
        "auth": request.auth.value,
        "retry_non_idempotent": request.retry_non_idempotent,
    }


def _effective_request_json(request: EffectiveRequestPreview) -> dict[str, object]:
    return {
        "method": request.method,
        "url": request.url,
        "headers": [{"name": header.name, "value": header.value} for header in request.headers],
        "cookies": [{"name": cookie.name, "value": cookie.value} for cookie in request.cookies],
        "body": {
            "encoding": "base64",
            "size_bytes": len(request.body),
            "data": base64.b64encode(request.body).decode("ascii"),
        },
    }


def _manifest_summary(result: ManifestInspectionResult) -> dict[str, int]:
    return {
        "chapter_count": len(result.manifest.chapters),
        "image_count": sum(len(chapter.images) for chapter in result.manifest.chapters),
    }


def _publication_json(value: Chapter | DownloadManifest) -> dict[str, object]:
    result: dict[str, object] = {}
    for name in ("published_at", "publication_date"):
        item = getattr(value, name)
        if item is not None:
            result[name] = item
    if value.log_fields:
        result["log_fields"] = dict(value.log_fields)
    return result


def _full_manifest_json(result: ManifestInspectionResult) -> dict[str, object]:
    manifest = result.manifest
    return {
        "title": manifest.title,
        "content_id": manifest.content_id,
        "author": manifest.author,
        "access": manifest.access,
        "revision": manifest.revision,
        "metadata": dict(manifest.metadata),
        **({"plugin_data": thaw_json(manifest.plugin_data)} if manifest.plugin_data else {}),
        **_publication_json(manifest),
        **(
            {"allow_empty_chapters": manifest.allow_empty_chapters} if manifest.allow_empty_chapters is not None else {}
        ),
        "chapters": [
            {
                "number": chapter.number,
                "title": chapter.title,
                "subtitle": chapter.subtitle,
                "chapter_id": chapter.chapter_id,
                **({"plugin_data": thaw_json(chapter.plugin_data)} if chapter.plugin_data else {}),
                **_publication_json(chapter),
                **(
                    {"allow_empty_images": chapter.allow_empty_images} if chapter.allow_empty_images is not None else {}
                ),
                "images": [
                    {
                        "url": image.url,
                        "index": image.index,
                        "referer": image.referer,
                        "headers": dict(image.headers),
                        "image_id": image.image_id,
                        "metadata": dict(image.metadata),
                        **({"plugin_data": thaw_json(image.plugin_data)} if image.plugin_data else {}),
                        "original_filename": image.original_filename,
                    }
                    for image in chapter.images
                ],
            }
            for chapter in manifest.chapters
        ],
    }


def _failure_json(result: ManifestInspectionResult, index: int) -> dict[str, object]:
    failure = result.image_requests[index].failure
    assert failure is not None
    return {
        "code": failure.code,
        "reason": failure.reason,
        "exception": failure.exception,
        "phase": failure.phase,
        **concrete(failure.code, failure.diagnostic),
    }


def _inspection_json(result: ManifestInspectionResult, level: str) -> dict[str, object]:
    if level not in {"url", "http", "all"}:
        raise classified(
            ValueError("inspection data level must be url, http, or all"),
            "core_constraint_ee9b3311886d",
            phase="commands",
        )
    payload: dict[str, object] = {
        "source_url": result.source_url,
        "plugin_id": result.plugin_id,
        "inspection_data": level,
        "request_resolution": "resolved" if result.request_resolution_performed else "manifest_only",
        "manifest": _full_manifest_json(result) if level == "all" else _manifest_summary(result),
    }
    requests: list[dict[str, object]] = []
    for index, resolution in enumerate(result.image_requests):
        item: dict[str, object] = {
            "chapter_position": resolution.chapter_position,
            "image_position": resolution.image_position,
            "status": resolution.status.value,
        }
        if level == "url":
            if resolution.effective_request is not None:
                item["effective_url"] = resolution.effective_request.url
        else:
            if resolution.request is not None:
                item["request"] = _request_json(resolution.request)
                item["uses_image_fetch_request"] = resolution.uses_image_fetch_request
            if resolution.effective_request is not None:
                item["effective_request"] = _effective_request_json(resolution.effective_request)
            if level == "all" and resolution.request is not None:
                item["plugin_data"] = dict(resolution.plugin_data)
        if resolution.failure is not None:
            item["failure"] = _failure_json(result, index)
        requests.append(item)
    payload["image_requests"] = requests
    return payload
