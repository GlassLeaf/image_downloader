"""download CLI command implementation."""

from __future__ import annotations

import sys
from urllib.parse import urlparse

from ..application.requests import DownloadRequest, UpdateCheckRequest
from ..application.runtime_configuration import ConfiguredRuntimeComposer as RuntimeComposer
from ..configuration.paths import resolve_paths
from ..configuration.runtime_configuration import apply_runtime_overrides
from ..diagnostic_rendering import print_errors
from ..models import UpdateChangeKind
from .constants import EXIT_FAILURE, EXIT_PARTIAL, EXIT_SUCCESS
from .context import execution_context
from .download_payload import download_errors, download_payload
from .inspect import inspect_command
from .outcome import CommandOutcome
from .prepared import DownloadArguments, PreparedCommand
from .setup import (
    _fallback,
    _output_root,
    _persist_initial_user_config,
    _plugin_root,
    _resolved_config_for,
)


class DownloadCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        args = command.arguments
        assert isinstance(args, DownloadArguments)
        if args.inspect_only:
            return await inspect_command(command, outcome)
        outcome.expect_shutdown()
        hostname = urlparse(args.url).hostname
        overrides = command.plugin_config
        download_policy_overrides = command.download_policy
        plugin_id = args.plugin_id or args.force_plugin_id
        force_plugin = args.force_plugin_id is not None
        resolved = _resolved_config_for(
            args,
            hostname,
            rewrite_user_layers=True,
        )
        config, config_root, source = resolved.config, resolved.config_root, resolved.source
        _persist_initial_user_config(source)
        custom_output_root = None if args.refresh_update_snapshot else _output_root(args)
        output_root = custom_output_root or resolve_paths(config)["downloads"]
        composer = RuntimeComposer(
            apply_runtime_overrides(
                resolved, auth_replacements=command.auth_replacements, auth_patches=command.auth_patches
            ),
            config_root=config_root,
            plugin_root=_plugin_root(args, config),
            output_root=custom_output_root,
            plugin_verification_override=args.plugin_verification_override,
            **execution_context().runtime_options,
        )
        supervised = config.plugins.execution_mode == "supervised" and not args.refresh_update_snapshot
        if supervised:
            from ..application.supervised import compose_cli_service

            service = compose_cli_service(composer, json_output=outcome.json_output)
        else:
            service = composer.compose()
            if not args.refresh_update_snapshot and config.storage.auth_session_save_timing == "operation_boundary":
                service._enable_session_checkpoints()
        status = EXIT_FAILURE
        async with outcome.closing(service.close, interruptible_close=supervised):
            if args.refresh_update_snapshot:
                with outcome.diagnostics():
                    update_result = await service.check_updates(
                        UpdateCheckRequest(
                            url=args.url,
                            plugin_overrides=overrides,
                            fallback_override=_fallback(args),
                            plugin_id=plugin_id,
                            force_plugin=force_plugin,
                            plugin_download_policy_overrides=download_policy_overrides,
                        )
                    )
                visible = [change for change in update_result.changes if change.kind is not UpdateChangeKind.REMOVED]
                removed = sum(change.kind is UpdateChangeKind.REMOVED for change in update_result.changes)

                def print_updates() -> None:
                    for change in visible:
                        print(change.url)
                    print(f"updated: {len(visible)}, removed: {removed}", file=sys.stderr)

                status = outcome.set_result(
                    {"updated_urls": [change.url for change in visible], "removed": removed},
                    EXIT_SUCCESS,
                    text=print_updates,
                )
            else:
                with outcome.diagnostics():
                    download_result = await service.download(
                        DownloadRequest(
                            url=args.url,
                            plugin_overrides=overrides,
                            fallback_override=_fallback(args),
                            plugin_id=plugin_id,
                            force_plugin=force_plugin,
                            plugin_download_policy_overrides=download_policy_overrides,
                            image_format=args.image_format,
                            image_quality=args.image_quality,
                        )
                    )
                status = (
                    EXIT_SUCCESS
                    if not download_result.failures
                    else EXIT_PARTIAL
                    if download_result.saved_files or download_result.skipped_files
                    else EXIT_FAILURE
                )
                if getattr(download_result, "artifact_run_id", None) and not outcome.json_output:
                    print(f"artifacts: {download_result.artifact_run_id} ({output_root})", file=sys.stderr)
                outcome.set_result(
                    download_payload(download_result, output_root) if outcome.json_output else {},
                    status,
                    text=lambda: print_errors(download_errors(download_result)),
                )
        return status
