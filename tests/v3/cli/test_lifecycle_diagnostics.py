from __future__ import annotations

import asyncio
import errno
import json
import os
import pickle
import subprocess
import sys
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from support.workflow import Gallery, compose

from image_downloader._diagnostic import (
    DiagnosticSnapshot,
    NoticeCollector,
    RelatedDiagnostic,
    classified,
    from_wire,
    snapshot,
    snapshot_for,
    to_wire,
)
from image_downloader.application.concurrency import bounded
from image_downloader.application.requests import InspectRequest
from image_downloader.application.site_operation import SiteOperationFactory
from image_downloader.application.workflow_reporting import history_details
from image_downloader.commands.dispatch import main
from image_downloader.commands.errors import _error_payload
from image_downloader.commands.outcome import CommandOutcome
from image_downloader.commands.state_formatting import _print_error
from image_downloader.configuration.models import WorkflowHistory
from image_downloader.diagnostic_rendering import concrete, error_payload
from image_downloader.exceptions import ConfigurationError, ImageDecodeError, PluginError, error_info_for
from image_downloader.media.image_processor import ImageProcessor
from image_downloader.models import WorkflowResult, WorkflowRunRecord
from image_downloader.observability.diagnostic_safety import best_effort_diagnostic
from image_downloader.output.output_writer import OutputWriter
from image_downloader.storage.filesystem import FileSystem
from image_downloader.storage.workflow_history import WorkflowHistoryStore, encode_records

SECRET = "PRIVATE_SECRET_DO_NOT_PUBLISH"


def diagnosed(plugin_id="com.example.absent"):
    return classified(
        ConfigurationError(SECRET), "plugin_id_unknown", {"plugin_id": plugin_id}, field="plugin_settings"
    )


def test_snapshot_pickle_json_and_shared_classification():
    error = diagnosed()
    info = error_info_for(error)
    assert info.message == "configuration is invalid"
    assert info.diagnostic is not None
    assert pickle.loads(pickle.dumps(info.diagnostic)) == info.diagnostic
    restored = from_wire(json.loads(json.dumps(to_wire(info.diagnostic))))
    assert restored == info.diagnostic
    payload = _error_payload(error, operation="download")
    assert "com.example.absent" in payload["message"]
    assert SECRET not in json.dumps(payload)


def test_new_public_diagnostic_annotations_resolve_at_runtime():
    from typing import get_type_hints

    from image_downloader.exceptions import ErrorInfo
    from image_downloader.models import ImageFailure, ImageRequestResolutionFailure

    for model in (ErrorInfo, ImageFailure, ImageRequestResolutionFailure):
        assert get_type_hints(model)["diagnostic"] == DiagnosticSnapshot | None


def test_known_dependency_names_are_preserved_at_later_failure_boundaries():
    from image_downloader.bootstrap import _DEPENDENCIES

    for module, package in _DEPENDENCIES.items():
        info = error_info_for(ModuleNotFoundError(SECRET, name=module))
        assert package in error_payload(info)["message"], module
        assert SECRET not in json.dumps(error_payload(info))


def test_snapshot_detaches_mutable_values_and_rejects_exception_references():
    choices = ["JPEG", "PNG"]
    value = DiagnosticSnapshot("operation_failed", parameters=[("choices", choices), ("unsafe", RuntimeError(SECRET))])
    choices.append(SECRET)
    assert dict(value.parameters) == {"choices": ("JPEG", "PNG")}
    assert SECRET not in repr(value)
    forged = replace(value, context=(("phase", SECRET), ("resource", SECRET)))
    assert SECRET not in json.dumps(to_wire(forged))


def test_every_core_definition_has_valid_fields_and_a_renderable_transfer():
    from image_downloader._diagnostic_catalog import DEFINITIONS

    examples = {
        "ids": ("com.example.first", "com.example.second"),
        "argument": "url",
        "choices_join": "JPEG, PNG",
        "command": "download",
        "condition": "is required",
        "contract_type": "RequestSpec",
        "field": "configuration",
        "format": "PNG",
        "hook": "inspect",
        "id": "com.example.test",
        "number": 123,
        "numeric_rule": "positive",
        "option": "--config",
        "option_name": "config",
        "options_join": "--config and --profile",
        "path_role": "file",
        "resource_index": "chapters[0].images[1]",
        "save_option": "quality",
    }
    for kind, (_, fields, _) in DEFINITIONS.items():
        parameters = {name: examples[policy] for name, policy in fields if policy != "withheld"}
        diagnostic = snapshot(kind, parameters)
        assert diagnostic is not None, kind
        assert from_wire(to_wire(diagnostic)) == diagnostic, kind
        assert diagnostic.message, kind


@pytest.mark.parametrize(
    "kind,values",
    [
        ("unknown_kind", {}),
        ("plugin_id_unknown", {"plugin_id": SECRET}),
        ("plugin_id_unknown", {"plugin_id": "C:/Users/private/password"}),
    ],
)
def test_unknown_or_invalid_diagnostic_never_publishes_arbitrary_values(kind, values):
    error = ConfigurationError(SECRET)
    error._core_snapshot = DiagnosticSnapshot(kind, tuple(values.items()))
    payload = _error_payload(error, operation="download")
    assert SECRET not in json.dumps(payload)
    assert "C:/Users" not in json.dumps(payload)


def test_hostile_exception_string_and_cyclic_causes_do_not_break_diagnostics():
    class HostileError(Exception):
        def __str__(self):
            raise RuntimeError(SECRET)

    error = HostileError()
    error.__cause__ = error
    assert snapshot_for(error) is None
    assert _error_payload(error, operation="download")["code"] == "unexpected_runtime_error"


def test_plugin_diagnostic_does_not_evaluate_exception_string():
    from image_downloader.commands.reporting import _plugin_diagnostic_payload
    from image_downloader.plugins.lifecycle import PluginDiagnostic, bind_plugin_diagnostic

    class HostileConfigurationError(ConfigurationError):
        def __str__(self):
            raise RuntimeError(SECRET)

    error = classified(HostileConfigurationError(), "plugin_id_unknown", {"plugin_id": "com.example.test"})
    item = bind_plugin_diagnostic(PluginDiagnostic("test", "builtin", False), error, "com.example.test")
    payload = _plugin_diagnostic_payload(item)
    assert "unknown plugin ID: com.example.test" in payload["detail"]
    assert SECRET not in json.dumps(payload)


def test_related_diagnostic_depth_nodes_and_notice_limits():
    leaf = snapshot("plugin_id_unknown", {"plugin_id": "com.example.test"})
    assert leaf is not None
    nested = leaf
    for _ in range(12):
        nested = replace(leaf, related=(RelatedDiagnostic("cause", nested),))
    wire = to_wire(nested)
    assert wire is not None
    for _ in range(3):
        wire = wire["related"][0]["diagnostic"]
    assert wire["related"] == [] and wire["omitted_count"] == 1
    broad = to_wire(replace(leaf, related=tuple(RelatedDiagnostic("peer", leaf) for _ in range(100))))
    assert broad is not None and len(broad["related"]) == 31 and broad["omitted_count"] == 69
    collector = NoticeCollector()
    for i in range(110):
        collector.record(snapshot("plugin_id_unknown", {"plugin_id": f"com.example.p{i}"}))
    collector.record(snapshot("plugin_id_unknown", {"plugin_id": "com.example.p0"}))
    assert len(collector.items) == 100 and collector.omitted_count == 10
    assert next(iter(collector.items.values()))["count"] == 2


def test_exception_cause_capture_reports_its_depth_limit():
    error = diagnosed()
    for _ in range(10):
        outer = diagnosed()
        outer.__cause__ = error
        error = outer
    value = snapshot_for(error)
    assert value is not None
    for _ in range(3):
        value = value.related[0].diagnostic
    assert value.omitted_count == 1 and value.related == ()


def test_path_length_advice_preserves_omission_metadata():
    from image_downloader.exceptions import PathLengthDiagnostic, StorageError

    error = StorageError(SECRET)
    error.path_length_diagnostic = PathLengthDiagnostic.COMPONENT
    value = snapshot("operation_failed")
    assert value is not None
    error._core_snapshot = replace(value, omitted_count=6)
    payload = _error_payload(error, operation="download")
    assert "Shorten" in payload["message"] and payload["details"]["omitted_count"] == 6
    assert SECRET not in json.dumps(payload)


def test_workflow_specific_message_survives_text_and_nested_json(tmp_path, capsys):
    config = tmp_path / "app.yaml"
    config.write_text(
        "config_version: 2\n"
        "config_format: auth-targets\nsite_plugins:\n  order: []\nnetwork: {request_concurrency: 0}\n",
        encoding="utf-8",
    )
    arguments = ["--config", str(config), "workflow", "https://example.test/feed", "--dry-run"]
    assert main(arguments) == 2
    text = capsys.readouterr()
    expected = "network.request_concurrency must be greater than or equal to 1"
    assert expected in text.err
    assert str(tmp_path) not in text.err
    assert main([*arguments, "--json"]) == 2
    execution = json.loads(capsys.readouterr().out)["execution"]
    assert execution["error"]["message"] == execution["result"]["stop_error"]["message"] == expected


def test_site_close_failure_preserves_original_and_related_error():
    async def scenario():
        factory = object.__new__(SiteOperationFactory)
        factory.logger = None
        factory.runtime_configuration = None
        factory.select = AsyncMock(return_value=(SimpleNamespace(id="com.example.sample"), object()))
        factory.registry = SimpleNamespace(release=lambda record: None, verified_record=lambda record: record)

        async def close():
            raise PermissionError(errno.EACCES, SECRET)

        async def noop(*args):
            pass

        factory.build = lambda *args, **kwargs: (object(), SimpleNamespace(close=close), object())
        factory.cleanup_after_failure = noop
        primary = diagnosed()
        with pytest.raises(ConfigurationError) as caught:
            async with factory.open("https://example.test"):
                raise primary
        assert caught.value is primary
        payload = _error_payload(primary, operation="download")
        assert payload["code"] == "configuration_error"
        assert payload["details"]["related"][0]["relation"] == "cleanup"
        assert "denied" in payload["details"]["related"][0]["message"]
        assert SECRET not in json.dumps(payload)

    asyncio.run(scenario())


def test_write_abort_failure_preserves_disk_full(tmp_path):
    async def scenario():
        @asynccontextmanager
        async def hold(_directory):
            yield

        async def noop(*args):
            pass

        async def abort():
            raise RuntimeError(SECRET)

        async def allocate():
            return SimpleNamespace(relative_path=Path("image.png"), should_write=True, abort=abort)

        primary = OSError(errno.ENOSPC, SECRET)

        def failed_write(*args):
            raise primary

        writer = OutputWriter(
            SimpleNamespace(
                refresh_directory=noop,
                filesystem=SimpleNamespace(path=lambda p: tmp_path / p, write_bytes_atomic=failed_write),
            ),
            SimpleNamespace(hold=hold),
        )
        with pytest.raises(OSError) as caught:
            await writer._publish(Path("chapter"), Path("chapter"), allocate, b"sample", lambda receipt: None)
        assert caught.value is primary
        diagnostic = snapshot_for(primary)
        assert diagnostic is not None and diagnostic.kind == "os_disk_full"
        assert diagnostic.related[0].relation == "cleanup"

    asyncio.run(scenario())


def test_parallel_errors_keep_existing_priority_and_peer_diagnostics():
    async def scenario():
        errors = [diagnosed("com.example.first"), diagnosed("com.example.second")]

        async def fail(error):
            raise error

        with pytest.raises(ConfigurationError) as caught:
            await bounded([lambda error=error: fail(error) for error in errors], 2)
        assert caught.value is errors[0]
        diagnostic = snapshot_for(caught.value)
        assert diagnostic is not None and diagnostic.related[0].relation == "peer"
        assert "com.example.second" in diagnostic.related[0].diagnostic.message

    asyncio.run(scenario())


def test_best_effort_failure_becomes_bounded_notice_and_keeps_success(capsys):
    async def scenario():
        outcome = CommandOutcome("download", json_output=True)

        async def broken():
            raise OSError(errno.ENOSPC, SECRET)

        with outcome.diagnostics():
            await best_effort_diagnostic(broken)
            await best_effort_diagnostic(broken)
            outcome.no_shutdown()
            outcome.set_result({"saved": []})
        assert outcome.finish() == 0

    asyncio.run(scenario())
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["exit_code"] == 0
    assert len(payload["notices"]) == 1 and payload["notices"][0]["count"] == 2
    assert "insufficient free space" in captured.err
    assert SECRET not in captured.out + captured.err


def test_normal_output_reports_notices_omitted_by_capacity(capsys):
    outcome = CommandOutcome("download", json_output=False)
    outcome.no_shutdown()
    outcome.notices.omitted_count = 2
    assert outcome.finish() == 0
    assert "2 additional notice(s) omitted" in capsys.readouterr().err


@pytest.mark.parametrize("status", [0, 2])
def test_final_renderer_failure_uses_safe_single_fallback_and_keeps_primary(status, capsys):
    outcome = CommandOutcome("download", json_output=False)
    if status:
        outcome.fail(diagnosed())
    primary = outcome.primary

    def broken():
        print("partial result")
        raise ValueError(SECRET)

    outcome.render_text = broken
    assert outcome.finish() == (status or 1)
    captured = capsys.readouterr()
    assert captured.out == "partial result\n" and captured.err.count("error [") == 1
    assert SECRET not in captured.err and outcome.primary is primary


def test_malformed_import_metadata_uses_safe_startup_fallback(capsys):
    from image_downloader.bootstrap import _startup_failure

    error = ModuleNotFoundError(SECRET, name=object())
    assert _startup_failure(error, ["doctor", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["execution"]["error"]["details"]["kind"] == "initialization_failed"
    assert SECRET not in json.dumps(payload)


def test_inspection_result_preserves_safe_diagnostic(tmp_path):
    class BrokenGallery(Gallery):
        async def create_image_request(self, image, context):
            raise diagnosed()

    async def scenario():
        service = compose(tmp_path, BrokenGallery())
        try:
            result = await service.inspect(InspectRequest(url="https://example.test/gallery"))
            assert result.failures
            failure = result.failures[0].failure
            assert failure is not None and failure.diagnostic is not None
            assert "com.example.absent" in concrete(failure.code, failure.diagnostic)["message"]
        finally:
            await service.close()

    asyncio.run(scenario())


def test_real_worker_transfers_diagnostic_without_pickling_exception_text():
    with ImageProcessor() as processor, pytest.raises(ImageDecodeError) as caught:
        processor.inspect(SECRET.encode())
    info = error_info_for(caught.value)
    assert info.diagnostic is not None
    assert "invalid image" in concrete(info.code, info.diagnostic)["message"]
    assert SECRET not in json.dumps(error_payload(info))


def test_history_v1_is_read_without_rewrite_then_saved_as_v2(tmp_path, capsys):
    now = datetime.now(UTC)
    history = WorkflowHistoryStore(FileSystem(tmp_path), WorkflowHistory())
    result = WorkflowResult("https://example.test/feed", "all", None, (), ())
    record = WorkflowRunRecord(
        str(uuid4()), "com.example.test", "a" * 64, result.source_url, now, now, 0, history_details(result, tmp_path)
    )
    document = json.loads(encode_records([record]))
    document["schema_version"] = 1
    path = tmp_path / "workflow-history.json"
    original = json.dumps(document).encode()
    path.write_bytes(original)
    assert len(history.visible(now)) == 1 and path.read_bytes() == original
    info = error_info_for(diagnosed())
    result = replace(result, stop_error=info)
    new_record = replace(record, run_id=str(uuid4()), details=history_details(result, tmp_path))
    history.save(new_record, now=now)
    saved = json.loads(path.read_bytes())
    assert saved["schema_version"] == 2
    stored = next(run for run in saved["runs"] if run["run_id"] == new_record.run_id)["details"]["stop_error"]
    _print_error(stored, prefix="")
    assert "com.example.absent" in capsys.readouterr().out
    stored["diagnostic"] = {"version": 1, "kind": "unknown", "parameters": {"secret": SECRET}, "context": {}}
    stored["message"] = SECRET
    _print_error(stored, prefix="")
    assert SECRET not in capsys.readouterr().out


def test_stored_error_urls_keep_safe_detail_and_reject_file_paths():
    from image_downloader.diagnostic_rendering import stored_error
    from image_downloader.privacy.log_safety import safe_url

    original = "https://user:" + SECRET + "@[::1]:443/page?id=123&token=" + SECRET
    safe = safe_url(original)
    assert safe_url(safe) == safe
    fields = {"code": "http_status_error", "response_url": safe}
    assert stored_error(fields).response_url == safe
    assert SECRET not in safe and "/page?id=123" in safe
    fields["response_url"] = "C:/Users/private/" + SECRET
    assert stored_error(fields).response_url is None


@pytest.mark.parametrize("entry", ["module", "facade", "console"])
@pytest.mark.parametrize(
    "arguments",
    [["doctor", "--json"], ["inspect", "https://example.test"], ["--config", "inspect", "doctor", "--json"]],
)
def test_dependency_missing_is_safe_at_all_cli_entries(entry, arguments, repository_root):
    program = """import sys, importlib.abc, runpy
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "pydantic":
            raise ModuleNotFoundError("PRIVATE_SECRET_DO_NOT_PUBLISH", name="pydantic")
sys.meta_path.insert(0, Block())
entry, arguments = sys.argv[1], sys.argv[2:]
if entry == "module":
    sys.argv = ["image_downloader", *arguments]
    runpy.run_module("image_downloader", run_name="__main__")
elif entry == "facade":
    from image_downloader.cli import main
    raise SystemExit(main(arguments))
else:
    from importlib.metadata import entry_points
    entrypoint = next(item for item in entry_points(group="console_scripts") if item.name == "image-downloader")
    raise SystemExit(entrypoint.load()(arguments))
"""
    env = {**os.environ, "PYTHONPATH": str(repository_root / "src")}
    completed = subprocess.run(
        [sys.executable, "-B", "-c", program, entry, *arguments], env=env, capture_output=True, text=True, timeout=30
    )
    assert completed.returncode == 1, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["execution"]["error"]["details"] == {"kind": "dependency_missing", "package": "pydantic"}
    assert SECRET not in completed.stdout + completed.stderr and "Traceback" not in completed.stderr


@pytest.mark.parametrize("status", [0, 2])
def test_partial_final_output_is_not_written_twice(monkeypatch, status):
    class BrokenStream:
        calls = 0

        def write(self, text):
            self.calls += 1
            raise BrokenPipeError(errno.EPIPE, SECRET)

    outcome = CommandOutcome("download", json_output=True)
    outcome.no_shutdown()
    if status:
        outcome.fail(diagnosed())
    output = BrokenStream()
    monkeypatch.setattr(sys, "stdout", output)
    monkeypatch.setattr(sys, "stderr", BrokenStream())
    assert outcome.finish() == (status or 1)
    assert output.calls == 1


def test_dedicated_public_attributes_survive_classified_wrappers():
    from image_downloader.exceptions import HttpStatusError, RedirectPolicyError, ResponseSizeLimitError

    limited = classified(ResponseSizeLimitError(SECRET, limit_bytes=4096), "operation_failed", phase="http_response")
    assert _error_payload(limited, operation="download")["details"]["limit_bytes"] == 4096
    rejected = classified(
        RedirectPolicyError(
            SECRET, redirect_url="https://user:password@example.test/next?token=" + SECRET, http_status=302
        ),
        "operation_failed",
        phase="http_redirect",
    )
    payload = _error_payload(rejected, operation="download")
    assert payload["details"]["http_status"] == 302
    assert "example.test/next" in payload["details"]["redirect_url"]
    assert SECRET not in json.dumps(payload) and "password" not in json.dumps(payload)
    assert "503" in _error_payload(HttpStatusError(503), operation="download")["message"]


def test_broken_core_template_falls_back_without_replacing_original(monkeypatch):
    from image_downloader._diagnostic_catalog import DEFINITIONS

    error = diagnosed()
    monkeypatch.setitem(DEFINITIONS, "plugin_id_unknown", ("{missing_field}", (), None))
    payload = _error_payload(error, operation="download")
    assert payload["code"] == "configuration_error" and payload["message"] == "configuration is invalid"
    assert SECRET not in json.dumps(payload)


def test_wire_size_is_bounded_when_reading_and_writing():
    leaf = snapshot("operation_failed", field="a" * 255, phase="http_request", resource="http")
    assert leaf is not None
    large = replace(leaf, related=tuple(RelatedDiagnostic("peer", leaf) for _ in range(31)))
    # Grow nodes with additional validated context until related entries exceed the byte limit.
    child = replace(
        leaf,
        context=(
            *leaf.context,
            ("source", "configuration"),
            ("reference_field", "d" * 255),
            ("plugin_id", "com.example." + "a" * 240),
            ("option", "--" + "a" * 62),
        ),
    )
    large = replace(large, related=tuple(RelatedDiagnostic("peer", child) for _ in range(31)))
    encoded = to_wire(large)
    assert encoded is not None and len(json.dumps(encoded).encode()) <= 32768
    assert encoded["omitted_count"] > 0
    restored = from_wire(encoded)
    assert restored is not None and len(json.dumps(to_wire(restored)).encode()) <= 32768


def test_normal_output_reaches_nested_known_cause_without_raw_text(capsys):
    from image_downloader.diagnostic_rendering import print_error

    primary = classified(ConfigurationError(SECRET), "operation_failed", field="configuration", source="user:app.yaml")
    wrapper = classified(ConfigurationError(SECRET), "http_client_initialization", phase="http_client_initialization")
    primary.__cause__ = wrapper
    wrapper.__cause__ = TimeoutError(SECRET)
    print_error(error_info_for(primary))
    text = capsys.readouterr().err
    assert "cause/cause:" in text and "timed out" in text
    assert SECRET not in text and "additional diagnostic(s) omitted" in text


def test_real_duplicate_and_unknown_plugin_id_keep_specific_diagnostics(tmp_path):
    import shutil

    from support.plugins import make_minimal_plugin

    from image_downloader.configuration.models import AppConfig, PluginSettings
    from image_downloader.plugins.lifecycle import PluginDiscovery
    from image_downloader.plugins.runtime import PluginRuntime

    root = tmp_path / "plugins"
    directory = make_minimal_plugin(root)
    shutil.copytree(directory, directory.with_name("other"))
    with pytest.raises(ConfigurationError) as caught:
        PluginDiscovery(root, mode="bypass-all").discover()
    payload = _error_payload(caught.value, operation="download")
    assert payload["details"]["kind"] == "plugin_id_duplicate"
    assert payload["details"]["count"] == 2 and "com.example.minimal" in payload["message"]
    empty = tmp_path / "empty"
    empty.mkdir()
    runtime = PluginRuntime(
        AppConfig(
            site_plugins={"order": ["com.example.absent"]},
            plugin_settings={"com.example.absent": PluginSettings(selection={"origins": ["https://example.test"]})},
        ),
        empty,
        mode="bypass-all",
    )
    try:
        with pytest.raises(ConfigurationError) as caught:
            asyncio.run(runtime.acquire_site("https://example.test", fallback_enabled=True))
        assert "com.example.absent" in _error_payload(caught.value, operation="download")["message"]
    finally:
        runtime.close()


def test_builtin_selection_explains_policy_without_claiming_wrong_plugin_kind(tmp_path):
    from image_downloader.configuration.models import AppConfig
    from image_downloader.plugins.runtime import PluginRuntime

    runtime = PluginRuntime(AppConfig(), tmp_path, mode="bypass-all")
    runtime.register_builtin(type("BuiltinSite", (), {}))
    try:
        with pytest.raises(ConfigurationError) as caught:
            runtime.plan_selection("https://example.test", fallback_enabled=True, plugin_id="core.generic-html")
        payload = _error_payload(caught.value, operation="download")
        assert "builtin fallback cannot be explicitly selected" in payload["message"]
    finally:
        runtime.close()


def test_excluded_verified_identity_keeps_cause_but_filename_does_not(tmp_path):
    from support.plugins import make_plugin

    from image_downloader.configuration.models import AppConfig, PluginSettings
    from image_downloader.plugins.runtime import PluginRuntime

    root = tmp_path / "plugins"
    make_plugin(root)
    config = AppConfig(
        site_plugins={"order": ["com.example.gallery"]},
        plugin_settings={"com.example.gallery": PluginSettings(selection={"origins": ["https://example.test"]})},
    )
    runtime = PluginRuntime(config, root, mode="strict")  # Valid manifest, no trusted catalog entry.
    try:
        with pytest.raises(PluginError) as caught:
            asyncio.run(runtime.acquire_site("https://example.test", fallback_enabled=True))
        payload = _error_payload(caught.value, operation="download")
        assert "catalog is unavailable" in payload["message"]
    finally:
        runtime.close()
    (root / "site_plugins" / "gallery" / "manifest.json").write_text(SECRET)
    runtime = PluginRuntime(config, root, mode="bypass-all")
    try:
        with pytest.raises(ConfigurationError) as caught:
            asyncio.run(runtime.acquire_site("https://example.test", fallback_enabled=True))
        assert "related" not in _error_payload(caught.value, operation="download")["details"]
    finally:
        runtime.close()


def test_uninstall_rollback_failure_keeps_primary_and_recovery(tmp_path, monkeypatch):
    from support.plugins import make_minimal_plugin

    from image_downloader.plugins import management

    source = make_minimal_plugin(tmp_path / "source")
    root = tmp_path / "plugins"
    management.install_plugin(root, source, allow_unsigned=True)
    from image_downloader.plugins.plugin_verification import plugin_content_digest

    management.trust_plugin(root, source, content_digest=plugin_content_digest(source))
    primary = OSError(errno.ENOSPC, SECRET)

    def failed_catalog(*args):
        raise primary

    original = Path.replace

    def failed_restore(path, target):
        if path.name == "removed":
            raise PermissionError(errno.EACCES, SECRET)
        return original(path, target)

    monkeypatch.setattr(management, "_write_catalog_unlocked", failed_catalog)
    monkeypatch.setattr(Path, "replace", failed_restore)
    with pytest.raises(OSError) as caught:
        management.uninstall_plugin(root, "com.example.minimal", forget_trust=True)
    assert caught.value is primary
    payload = _error_payload(primary, operation="download")
    related = payload["details"]["related"][0]
    assert related["relation"] == "recovery" and "denied" in related["message"]
    assert SECRET not in json.dumps(payload) and str(tmp_path) not in json.dumps(payload)


@pytest.mark.parametrize("fatal", [False, True])
def test_multiple_shutdown_failures_preserve_priority_and_context(fatal):
    from image_downloader.application.shutdown import shutdown_resources

    first, last = diagnosed(), KeyboardInterrupt() if fatal else diagnosed("com.example.second")

    async def fail_first():
        raise first

    async def fail_last():
        raise last

    async def noop():
        pass

    result = asyncio.run(
        shutdown_resources(
            persist_cookies=None,
            gateway=SimpleNamespace(close=fail_first),
            image_processor=SimpleNamespace(close=lambda: None),
            transform_executor=SimpleNamespace(close=noop),
            registry=SimpleNamespace(close=lambda: None),
            logger=SimpleNamespace(close=fail_last),
        )
    )
    # Ordinary logger errors are notices; fatal logger interruption remains primary.
    assert result is (last if fatal else first)
    if fatal:
        payload = snapshot_for(result)
        assert payload is not None and payload.related[0].relation == "cleanup"
        assert dict(payload.related[0].diagnostic.context)["resource"] == "http"


def test_parser_construction_failure_keeps_early_output_mode(monkeypatch, capsys):
    from image_downloader.commands import dispatch

    def failed_parser():
        raise diagnosed()

    monkeypatch.setattr(dispatch, "build_parser", failed_parser)
    assert dispatch.main(["--config", "inspect", "doctor", "--json"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["operation"] == "doctor" and "com.example.absent" in payload["execution"]["error"]["message"]


def test_flush_failure_keeps_failed_status_and_does_not_append_json(monkeypatch):
    class FlushFailure:
        text = ""

        def write(self, value):
            self.text += value

        def flush(self):
            raise BrokenPipeError()

    outcome = CommandOutcome("download", json_output=True)
    outcome.fail(diagnosed())
    output = FlushFailure()
    monkeypatch.setattr(sys, "stdout", output)
    assert outcome.finish() == 2
    assert json.loads(output.text)["exit_code"] == 2


def test_proxy_initialization_keeps_specific_condition_without_url_or_credentials():
    from image_downloader.configuration.models import AppConfig
    from image_downloader.transport.gateway import RequestGateway

    config = AppConfig.model_validate({"network": {"proxy": "unsupported://user:" + SECRET + "@private.example"}})
    with pytest.raises(ValueError) as caught:
        RequestGateway(config)
    payload = _error_payload(caught.value, operation="download")
    assert payload["message"] == "HTTP proxy scheme is unsupported"
    assert SECRET not in json.dumps(payload) and "private.example" not in json.dumps(payload)


def test_http_response_close_failure_does_not_replace_response_limit():
    import httpx

    from image_downloader.configuration.models import AppConfig
    from image_downloader.exceptions import ResponseSizeLimitError
    from image_downloader.models import RequestSpec
    from image_downloader.transport.gateway import RequestGateway

    async def scenario():
        async def close():
            raise PermissionError(errno.EACCES, SECRET)

        def response(request):
            result = httpx.Response(200, content=b"too large")
            result.aclose = close
            return result

        gateway = RequestGateway(
            AppConfig.model_validate({"network": {"max_response_bytes": 1}}),
            transport_factory=lambda: httpx.MockTransport(response),
        )
        try:
            with pytest.raises(ResponseSizeLimitError) as caught:
                await gateway.execute(RequestSpec("https://example.test/image"))
            payload = _error_payload(caught.value, operation="download")
            assert payload["details"]["limit_bytes"] == 1
            assert payload["details"]["related"][0]["relation"] == "cleanup"
            assert SECRET not in json.dumps(payload)
        finally:
            await gateway.close()

    asyncio.run(scenario())


def test_nested_result_failures_are_specific_in_normal_workflow_output(capsys):
    from image_downloader.commands.workflow import _print_workflow, workflow_payload
    from image_downloader.models import (
        Chapter,
        ChapterResult,
        DownloadManifest,
        DownloadResult,
        FailureKind,
        ImageFailure,
        ImageOutcome,
        ImageOutcomeKind,
        ImageResource,
        WorkflowAttemptResult,
        WorkflowItemResult,
    )

    diagnostic = error_info_for(diagnosed()).diagnostic
    image = ImageResource("https://example.test/image", 1)
    chapter = Chapter(1, "one", (image,))
    failure = ImageFailure(
        FailureKind.PROCESS,
        "ConfigurationError",
        SECRET,
        "configuration_error",
        "configuration is invalid",
        diagnostic=diagnostic,
    )
    download = DownloadResult(
        "https://example.test/item",
        DownloadManifest("book", (chapter,)),
        (ChapterResult(chapter, (ImageOutcome(image, ImageOutcomeKind.FAILED, failure=failure),)),),
    )
    attempt = WorkflowAttemptResult(0, "failed", download)
    result = WorkflowResult(
        "https://example.test/feed",
        "all",
        None,
        (),
        (WorkflowItemResult(download.source_url, ("all",), "failed", download, attempts=(attempt,)),),
    )
    _print_workflow(result, workflow_payload(result, Path.cwd()))
    output = capsys.readouterr().err
    assert output.count("unknown plugin ID: com.example.absent") == 1
    assert SECRET not in output
