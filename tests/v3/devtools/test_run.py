from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

import httpx
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from support.plugins import make_plugin

from image_downloader.commands.dispatch import _main
from image_downloader.configuration.models import AppConfig
from image_downloader.devtools.cli import main, parser
from image_downloader.devtools.generation import PNG
from image_downloader.devtools.output import RawOutput, capture_native_streams
from image_downloader.devtools.run_environment import RunInfrastructure
from image_downloader.devtools.run_worker import RunLogHandler, RunOutput, execute
from image_downloader.devtools.signing import sign
from image_downloader.devtools.transport import TraceTransport
from image_downloader.observability.log_sinks import DebugFileSink
from image_downloader.plugins.plugin_manifest import read_manifest
from image_downloader.transport.gateway import RequestGateway

URL = "https://example.test/feed"
IMAGE = "https://example.test/image.png?Key-Pair-Id=VISIBLE&Signature=SECRET"
API = "https://example.test/api?Key-Pair-Id=VISIBLE&Signature=SECRET"
MISSING_SOURCES = "development_sources_missing"


@pytest.fixture
def project(tmp_path):
    source = make_plugin(tmp_path / "sources", runnable=True, update_provider=True)
    entry = source / "entry.source"
    entry.write_text(
        entry.read_text(encoding="utf-8")
        + f"""
    async def inspect(self, url, context):
        import os, sys, subprocess
        from image_downloader import Chapter, ImageResource, RequestSpec
        print("PRINT password=RAW")
        print("STDERR token=RAW", file=sys.stderr)
        os.write(1, b"NATIVE-STDOUT token=RAW\\n")
        os.write(2, b"NATIVE-STDERR token=RAW\\n")
        sys.stdout.buffer.write(b"BINARY-STDOUT token=RAW\\n")
        subprocess.run([sys.executable, "-c", "print('CHILD token=RAW')"], check=True)
        logging.getLogger(__name__).warning("password=RAW")
        await context.requests.execute(RequestSpec({API!r}))
        return DownloadManifest("Run Book", (Chapter(1, "First", images=(ImageResource({IMAGE!r}),)),))
    async def create_image_request(self, image, context):
        from image_downloader import RequestSpec
        return RequestSpec(image.url)
    async def check_updates(self, url, context):
        import json
        from pathlib import Path
        from datetime import UTC, datetime
        from image_downloader import UpdateSnapshot, UpdateCandidate
        items = json.loads(Path(__file__).with_name("updates.json").read_text())
        return UpdateSnapshot(url, tuple(UpdateCandidate(**item) for item in items), datetime.now(UTC))
""",
        encoding="utf-8",
    )
    updates = source / "updates.json"
    updates.write_text(json.dumps([{"url": "https://example.test/a", "revision": "1"}]), encoding="utf-8")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))["manifest"]
    fields = ("id", "publisher", "version", "kind", "capabilities", "match_priority", "entry", "config_file")
    (source / "plugin-metadata.json").write_text(json.dumps({key: manifest[key] for key in fields}), encoding="utf-8")
    sign(source, Ed25519PrivateKey.generate())
    project = tmp_path / "project with spaces"
    (project / "conf").mkdir(parents=True)
    (project / "plugin-dev.yaml").write_text(yaml.safe_dump({"target": str(source), "app_config": "conf/app.yaml"}))
    (project / "conf/app.yaml").write_text(
        "config_version: 2\nconfig_format: auth-targets\n"
        "site_plugins:\n  order: [com.example.gallery]\n"
        "network:\n  global_request_interval_seconds: 0\n"
    )
    routing_config(project / "conf/app.yaml", preserve=True)
    (project / "image.png").write_bytes(PNG)
    (project / "fixture.yaml").write_text(
        yaml.safe_dump(
            {
                "requests": [
                    {"match": {"url": API}, "response": {"json": {"ok": True}}, "repeat_last": True},
                    {
                        "match": {"url": IMAGE},
                        "response": {"headers": {"content-type": "image/png"}, "body_file": "image.png"},
                        "repeat_last": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    return project, source


def routing_config(path, preserve=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not preserve:
        path.write_text(
            "config_version: 2\nconfig_format: auth-targets\n"
        "site_plugins:\n  order: [com.example.gallery]\n"
        )
    settings = path.parent / "plugin-settings"
    settings.mkdir(exist_ok=True)
    (settings / "com.example.gallery.yaml").write_text(
        "selection:\n  origins: [https://example.test]\n", encoding="utf-8"
    )


def invoke(project, capfd, argv, *, options=()):
    status = main(["run", str(project), *options, "--", *argv, "--json"])
    captured = capfd.readouterr()
    payload = json.loads(captured.out)
    assert payload["exit_code"] == status, captured.err
    return status, payload, captured.err


def run_events(project):
    return [
        json.loads(line)
        for path in (project / ".plugin-dev/runs").glob("*/events.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


@pytest.mark.parametrize("layout", ["default", "configured", "flat-manifest"])
@pytest.mark.parametrize("fallback", ["enabled", "disabled"])
def test_missing_sources_warns_without_changing_normal_outcome(tmp_path, capfd, layout, fallback):
    directory = make_plugin(tmp_path / "sources") if layout == "flat-manifest" else tmp_path
    target = "missing/source" if layout == "configured" else "plugin"
    if layout == "configured":
        (directory / "plugin-dev.yaml").write_text(yaml.safe_dump({"target": target}))
    config = directory / "app.yaml"
    config.write_text("config_version: 2\nconfig_format: auth-targets\nsite_plugins:\n  order: []\n")
    args = [
        "doctor",
        "--host",
        URL,
        "--fallback-generic",
        fallback,
        "--config",
        str(config),
        "--plugin-root",
        str(directory / "installed"),
        "--data-root",
        str(directory / "data"),
    ]
    ordinary_status = _main([*args, "--json"])
    ordinary = json.loads(capfd.readouterr().out)
    status, payload, stderr = invoke(directory, capfd, args)
    assert status == ordinary_status
    assert (status == 0) == (fallback == "enabled")
    assert payload["execution"]["status"] == ordinary["execution"]["status"]
    if status == 0:
        selection = payload["execution"]["result"]["configuration"]["selection"]
        assert selection == ordinary["execution"]["result"]["configuration"]["selection"]
        assert selection == [
            {
                "id": "core.generic-html",
                "origin": "https://example.test:443",
                "reason": "no-scoped-candidate",
                "matches": "not-executed",
            }
        ]
    else:
        assert payload["execution"]["error"] == ordinary["execution"]["error"]
    events = run_events(directory)
    (warning,) = [event for event in events if event["event"] == MISSING_SOURCES]
    assert warning["level"] == "WARNING" and warning["source"] == "event"
    assert warning["path"] == str((directory / target).absolute())
    assert "continuing with normal plugin selection" in warning["message"]
    assert all(option in warning["message"] for option in ("target", "plugin-dev.yaml", "--source", "--installed-only"))
    assert warning in [json.loads(line) for line in stderr.splitlines() if line.startswith("{")]
    (sources,) = [event for event in events if event["event"] == "development_sources"]
    assert sources["sources"] == sources["ids"] == []
    run = next((directory / ".plugin-dev/runs").iterdir())
    assert json.loads((run / "command.stdout.log").read_text(encoding="utf-8")) == payload
    metadata = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert metadata["core_exit_code"] == status and metadata["diagnostics_complete"]
    assert metadata["effective"]["sources"] == []


def test_missing_sources_warning_precedes_installed_plugin_selection(tmp_path, capfd):
    routing_config(tmp_path / "conf/app.yaml")
    make_plugin(tmp_path / ".plugin-dev/env/plugins", runnable=True, update_provider=True)
    args = ["download", URL, "--refresh-update-snapshot", "--plugin-verification-override", "bypass-all"]
    status, payload, stderr = invoke(tmp_path, capfd, args)
    assert status == 0 and payload["execution"]["result"]["updated_urls"]
    events = run_events(tmp_path)
    (warning,) = [event for event in events if event["event"] == MISSING_SOURCES]
    (selected,) = [event for event in events if event["event"] == "runtime_plugin_selected"]
    assert selected["plugin_id"] == "com.example.gallery"
    assert warning["sequence"] < selected["sequence"] and MISSING_SOURCES in stderr
    status, _, stderr = invoke(tmp_path, capfd, args, options=["--installed-only"])
    assert status == 0 and MISSING_SOURCES not in stderr
    assert len([event for event in run_events(tmp_path) if event["event"] == MISSING_SOURCES]) == 1


@pytest.mark.parametrize("location", ["default", "configured", "extra-default", "extra-configured"])
def test_available_source_suppresses_missing_target_warning(tmp_path, capfd, location):
    source = make_plugin(tmp_path / "sources")
    directory = tmp_path / "project"
    directory.mkdir()
    routing_config(directory / "conf/app.yaml")
    options = []
    if location == "default":
        source.rename(directory / "plugin")
    elif location == "configured":
        (directory / "plugin-dev.yaml").write_text(yaml.safe_dump({"target": str(source)}))
    else:
        options = ["--source", str(source / "manifest.json")]
        if location == "extra-configured":
            (directory / "plugin-dev.yaml").write_text("target: missing/source\n")
    status, payload, stderr = invoke(directory, capfd, ["doctor", "--host", URL], options=options)
    assert status == 0 and MISSING_SOURCES not in stderr
    assert payload["execution"]["result"]["configuration"]["selection"][0]["id"] == "com.example.gallery"
    assert not any(event["event"] == MISSING_SOURCES for event in run_events(directory))


@pytest.mark.parametrize("reason", ["unmatched", "disabled", "import-failed"])
def test_registered_source_is_not_reported_as_missing(project, capfd, reason):
    directory, source = project
    url = "https://other.test/" if reason == "unmatched" else URL
    if reason == "disabled":
        settings = directory / "conf/plugin-settings"
        settings.mkdir(exist_ok=True)
        (settings / "com.example.gallery.yaml").write_text(
            "enabled: false\nselection:\n  origins: [https://example.test]\n"
        )
    elif reason == "import-failed":
        (source / "entry.source").write_text("raise RuntimeError('source import failed')\n")
    status, payload, stderr = invoke(directory, capfd, ["doctor", "--host", url])
    assert status == 0
    result = payload["execution"]["result"]
    assert result["plugin_code_executed"] is False
    assert result["verification_policy"]["editable_sources"] == ["com.example.gallery"]
    assert result["verification_policy"]["development_skipped"] == ["signature", "tree", "approval-pin", "revocation"]
    expected = "com.example.gallery" if reason == "import-failed" else "core.generic-html"
    assert payload["execution"]["result"]["configuration"]["selection"][-1]["id"] == expected
    assert MISSING_SOURCES not in stderr
    events = run_events(directory)
    assert not any(event["event"] == MISSING_SOURCES for event in events)
    assert next(event for event in events if event["event"] == "development_sources")["ids"] == ["com.example.gallery"]


@pytest.mark.parametrize("issue", ["absent-extra", "invalid-target", "invalid-extra"])
def test_invalid_source_remains_an_error(tmp_path, capfd, issue):
    options = []
    if issue == "absent-extra":
        options = ["--source", str(tmp_path / "absent")]
    else:
        source = tmp_path / ("plugin" if issue == "invalid-target" else "extra")
        source.mkdir()
        (source / "manifest.json").write_text("invalid")
        if issue == "invalid-extra":
            options = ["--source", str(source)]
    status, payload, stderr = invoke(tmp_path, capfd, ["doctor"], options=options)
    assert status != 0 and payload["execution"]["status"] == "failed"
    assert MISSING_SOURCES not in stderr
    assert not any(event["event"] == MISSING_SOURCES for event in run_events(tmp_path))


@pytest.mark.parametrize("options", [["--log-level", "ERROR"], ["--exclude-event", MISSING_SOURCES]])
def test_filtered_missing_source_warning_is_still_saved(tmp_path, capfd, options):
    status, _, stderr = invoke(tmp_path, capfd, ["doctor"], options=options)
    assert status == 0 and MISSING_SOURCES not in stderr
    (warning,) = [event for event in run_events(tmp_path) if event["event"] == MISSING_SOURCES]
    assert warning["level"] == "WARNING"


def test_missing_source_warning_is_emitted_once_across_registry_rebuilds(tmp_path):
    stream = io.StringIO()
    output = RunOutput(tmp_path / "run", stream=stream)
    infrastructure = RunInfrastructure(tmp_path, {}, output)
    for _ in range(2):
        registry = infrastructure.registry(AppConfig(), tmp_path / "installed", mode="strict")
        registry.close()
    saved = [json.loads(line) for line in (tmp_path / "run/events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len([event for event in saved if event["event"] == MISSING_SOURCES]) == 1
    assert len([event for event in saved if event["event"] == "development_sources"]) == 2
    assert len(stream.getvalue().splitlines()) == 1


@pytest.mark.parametrize(
    "command", [["config", "path"], ["plugin", "list"], ["state", "workflow", "list"], ["vault", "status"]]
)
def test_commands_without_sources_do_not_emit_missing_source_warning(tmp_path, capfd, command):
    status, _, stderr = invoke(tmp_path, capfd, command)
    assert status == 0 and MISSING_SOURCES not in stderr
    assert not any(event["event"].startswith("development_sources") for event in run_events(tmp_path))


def test_log_verification_does_not_check_development_sources(tmp_path, capfd):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "debug.log").write_text("2026-12-03T00:00:00+00:00 [core] runtime event=operation_finished\n")
    status, payload, stderr = invoke(tmp_path, capfd, ["verify", "logs", str(logs / "debug.log")])
    assert status == 0 and payload["execution"]["result"]["status"] == "passed"
    assert MISSING_SOURCES not in stderr
    assert not any(event["event"].startswith("development_sources") for event in run_events(tmp_path))
    assert not (tmp_path / "plugin").exists()


def test_run_preserves_argument_boundary_and_help_has_no_side_effects(tmp_path, capsys):
    parsed = parser().parse_args(["run", str(tmp_path), "--", "download", URL, "--json", "--", "trailing"])
    assert parsed.ordinary_argv == ["download", URL, "--json", "--", "trailing"]
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(tmp_path / "absent"), "--", "workflow", "--help"])
    assert stopped.value.code == 0
    captured = capsys.readouterr()
    assert "workflow" in captured.out and captured.err == ""
    assert list(tmp_path.iterdir()) == []


def test_updates_keep_state_and_reload_edited_sources(project, capfd):
    directory, source = project
    args = ["download", URL, "--refresh-update-snapshot"]
    status, first, _ = invoke(directory, capfd, args)
    assert status == 0, first
    assert first["execution"]["result"]["updated_urls"] == ["https://example.test/a"]
    status, second, _ = invoke(directory, capfd, args)
    assert status == 0 and second["execution"]["result"]["updated_urls"] == []
    (source / "updates.json").write_text(
        json.dumps(
            [
                {"url": "https://example.test/a", "revision": "2"},
                {"url": "https://example.test/b", "revision": "1"},
            ]
        )
    )
    entry = source / "entry.source"
    original = entry.read_text(encoding="utf-8")
    added_line = '        items.append({"url": "https://example.test/c", "revision": "1"})\n'
    entry.write_text(
        original.replace("        return UpdateSnapshot(url,", added_line + "        return UpdateSnapshot(url,"),
        encoding="utf-8",
    )
    status, changed, _ = invoke(directory, capfd, args)
    assert status == 0 and len(changed["execution"]["result"]["updated_urls"]) == 3
    (source / "updates.json").write_text("[]")
    entry.write_text(original, encoding="utf-8")
    status, removed, _ = invoke(directory, capfd, args)
    assert status == 0 and removed["execution"]["result"]["removed"] == 3
    assert (directory / ".plugin-dev/env/data/profiles/default/state").is_dir()
    assert len(list((directory / ".plugin-dev/runs").iterdir())) == 4


def test_download_keeps_normal_masked_logs_and_raw_diagnostics(project, capfd):
    directory, _ = project
    status, payload, stderr = invoke(
        directory, capfd, ["download", URL], options=["--fixture", str(directory / "fixture.yaml"), "--record"]
    )
    assert status == 0, (payload, stderr)
    assert "PRINT password=RAW" in stderr
    root = directory / ".plugin-dev"
    run = next((root / "runs").iterdir())
    events = (run / "events.jsonl").read_text(encoding="utf-8")
    assert "Key-Pair-Id=VISIBLE" in events and "Signature=SECRET" in events
    assert '"message": "password=RAW"' in events
    assert "NATIVE-STDOUT token=RAW" in (run / "stdout.log").read_text(encoding="utf-8")
    raw_streams = (run / "stdout.log").read_text(encoding="utf-8") + (run / "stderr.log").read_text(encoding="utf-8")
    assert "BINARY-STDOUT token=RAW" in raw_streams
    assert "CHILD token=RAW" in (run / "stdout.log").read_text(encoding="utf-8")
    assert "NATIVE-STDERR token=RAW" in (run / "stderr.log").read_text(encoding="utf-8")
    json.loads((run / "command.stdout.log").read_text(encoding="utf-8"))
    assert (run / "recording.yaml").exists()
    data = root / "env/data/profiles/default"
    logs = "\n".join(path.read_text(encoding="utf-8") for path in data.rglob("*.log"))
    assert "[REDACTED]" in logs and "Signature=SECRET" not in logs and "password=RAW" not in logs
    assert list((data / "downloads").rglob("*.png"))
    assert invoke(directory, capfd, ["verify", "logs", str(data)])[0] == 0


def test_workflow_state_and_verification_share_environment(project, capfd):
    directory, _ = project
    status, workflow, stderr = invoke(
        directory,
        capfd,
        ["workflow", URL, "--workflow-retries", "0"],
        options=["--fixture", str(directory / "fixture.yaml")],
    )
    assert status == 0, (workflow, stderr)
    status, state, stderr = invoke(directory, capfd, ["state", "workflow", "list"])
    assert status == 0, (state, stderr)
    run_id = workflow["execution"]["result"]["run_id"]
    downloads = directory / ".plugin-dev/env/data/profiles/default/downloads"
    assert invoke(directory, capfd, ["verify", "workflow", run_id, "--source-dir", str(downloads)])[0] == 0


def test_management_does_not_import_source_and_honors_explicit_paths(tmp_path, capfd):
    (tmp_path / "plugin").mkdir()
    (tmp_path / "plugin/manifest.json").write_text("invalid")
    assert invoke(tmp_path, capfd, ["config", "init"])[0] == 0
    assert (tmp_path / "conf/app.yaml").exists()
    assert invoke(tmp_path, capfd, ["config", "validate"])[0] == 0
    assert invoke(tmp_path, capfd, ["plugin", "list"])[0] == 0
    assert invoke(tmp_path, capfd, ["config", "profile", "init", "test"])[0] == 0
    custom = tmp_path / "custom.yaml"
    custom_data, custom_plugins = tmp_path / "custom-data", tmp_path / "custom-plugins"
    custom.write_text(
        yaml.safe_dump(
            {
                "config_version": 2,
                "config_format": "auth-targets",
                "site_plugins": {"order": []},
                "storage": {"data_root": str(custom_data)},
                "plugins": {"root": str(custom_plugins)},
            }
        )
    )
    status, payload, _ = invoke(tmp_path, capfd, ["config", "explain", "--config", str(custom)])
    effective = payload["execution"]["result"]["effective"]
    assert status == 0 and effective["storage"]["data_root"] == str(custom_data)
    assert effective["plugins"]["root"] == str(custom_plugins)
    assert invoke(tmp_path, capfd, ["vault", "status"])[0] == 0
    assert invoke(tmp_path, capfd, ["vault", "init"])[0] == 0
    assert list((tmp_path / ".plugin-dev/env/keys").glob("*.key"))
    assert invoke(tmp_path, capfd, ["vault", "rotate-key"])[0] == 0


def test_stdin_is_inherited_for_credentials(tmp_path):
    environment = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[3] / "src"))
    base = [sys.executable, "-m", "image_downloader.devtools", "run", str(tmp_path), "--"]
    result = subprocess.run(
        [*base, "credential", "plugin", "set", "com.example.gallery", "TOKEN", "--stdin", "--json"],
        input="stdin-secret",
        text=True,
        capture_output=True,
        env=environment,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "stdin-secret" not in result.stdout + result.stderr
    listed = subprocess.run(
        [*base, "credential", "plugin", "list", "--json"], text=True, capture_output=True, env=environment, timeout=30
    )
    assert listed.returncode == 0 and "TOKEN" in listed.stdout


def test_installed_catalog_and_source_overlay_are_separate(project, capfd):
    directory, source = project
    assert (
        invoke(
            directory,
            capfd,
            ["plugin", "install", str(source), "--expected-key-id", read_manifest(source).key_id, "--yes"],
            options=["--installed-only"],
        )[0]
        == 0
    )
    assert invoke(directory, capfd, ["doctor"], options=["--installed-only"])[0] == 0
    installed = next((directory / ".plugin-dev/env/plugins").rglob("entry.source"))
    installed.write_text(installed.read_text(encoding="utf-8") + "\n# modified after signing\n", encoding="utf-8")
    assert invoke(directory, capfd, ["doctor"], options=["--installed-only"])[0] != 0
    assert (
        invoke(directory, capfd, ["plugin", "revoke", "com.example.gallery", "--yes"], options=["--installed-only"])[0]
        == 0
    )
    args = ["download", URL, "--refresh-update-snapshot", "--plugin", "com.example.gallery"]
    assert invoke(directory, capfd, args, options=["--installed-only"])[0] != 0
    assert invoke(directory, capfd, args)[0] == 0
    assert (
        invoke(directory, capfd, ["plugin", "uninstall", "com.example.gallery", "--yes"], options=["--installed-only"])[
            0
        ]
        == 0
    )
    assert source.exists()


def test_recording_failure_keeps_core_outcome(tmp_path, monkeypatch):
    directory = tmp_path / "run"
    directory.mkdir()

    def failed(*args, **kwargs):
        raise OSError("recorder unavailable")

    monkeypatch.setattr(RunOutput, "result", failed)
    stdout, stderr = io.StringIO(), io.StringIO()
    status = execute(
        {"project": str(tmp_path), "run_directory": str(directory), "argv": ["config", "path", "--json"]},
        stdout,
        stderr,
    )
    assert status == 1 and json.loads(stdout.getvalue())["exit_code"] == 0
    assert "OSError: recorder unavailable" in stderr.getvalue()
    metadata = json.loads((directory / "run.json").read_text(encoding="utf-8"))
    assert metadata["core_exit_code"] == 0 and not metadata["diagnostics_complete"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX multiprocessing helpers inherit pipe writers")
def test_spawn_helpers_do_not_make_diagnostics_incomplete(project, capfd):
    directory, source = project
    entry = source / "entry.source"
    entry.write_text(
        'import multiprocessing\nmultiprocessing.set_start_method("spawn", force=True)\n'
        + entry.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    status, _, stderr = invoke(directory, capfd, ["download", URL, "--refresh-update-snapshot"])
    assert status == 0 and "diagnostics could not be completely saved" not in stderr
    metadata = json.loads(next((directory / ".plugin-dev/runs").glob("*/run.json")).read_text())
    assert metadata["diagnostics_complete"] and metadata["diagnostic_errors"] == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pipes support readiness polling and pass_fds")
def test_native_capture_drains_scope_output_when_a_child_keeps_writers_open(tmp_path):
    output = RawOutput(tmp_path / "run", stream=io.StringIO())
    incomplete = []
    reader, writer = os.pipe()
    process = None
    try:
        with capture_native_streams(output, on_incomplete=lambda: incomplete.append(True)):
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    "import os,sys; os.write(1,b'captured stdout'); os.write(2,b'captured stderr'); "
                    "os.write(int(sys.argv[1]),b'OK'); sys.stdin.buffer.read(1)",
                    str(writer),
                ],
                stdin=subprocess.PIPE,
                pass_fds=(writer,),
            )
            os.close(writer)
            writer = -1
            assert os.read(reader, 2) == b"OK"
        assert process.poll() is None and incomplete == []
        assert (output.directory / "stdout.log").read_bytes() == b"captured stdout"
        assert (output.directory / "stderr.log").read_bytes() == b"captured stderr"
    finally:
        os.close(reader)
        if writer != -1:
            os.close(writer)
        if process is not None:
            process.communicate(b"x", timeout=10)


def test_context_restores_defaults_and_notification_policy(tmp_path):
    options = {"project": str(tmp_path)}
    infrastructure = RunInfrastructure(tmp_path, options, RunOutput(tmp_path / "run", stream=io.StringIO()))
    context = infrastructure.context(nullcontext, lambda outcome: None, lambda error: None)
    from image_downloader.commands.context import execution_context
    from image_downloader.configuration.layers import resolve_application_config

    assert execution_context().user_config is None
    with context.activate():
        configured = infrastructure.configure(resolve_application_config(None))
        assert not configured.config.notification.enabled
        assert execution_context().user_config == tmp_path / "conf/app.yaml"
    assert execution_context().user_config is None


def test_installed_execution_matches_ordinary_cli(project, capfd):
    directory, _ = project
    source = Path(yaml.safe_load((directory / "plugin-dev.yaml").read_text())["target"])
    assert (
        invoke(
            directory,
            capfd,
            ["plugin", "install", str(source), "--expected-key-id", read_manifest(source).key_id, "--yes"],
            options=["--installed-only"],
        )[0]
        == 0
    )
    shared = ["--config", str(directory / "conf/app.yaml"), "--plugin-root", str(directory / ".plugin-dev/env/plugins")]
    operation = ["download", URL, "--refresh-update-snapshot", "--json"]
    status = _main([*operation, *shared, "--data-root", str(directory / "ordinary-data")])
    ordinary = json.loads(capfd.readouterr().out)
    dev_status, development, _ = invoke(directory, capfd, [*operation[:-1], *shared], options=["--installed-only"])
    assert status == dev_status == 0
    assert ordinary == development


def test_fixture_mismatch_and_cleanup_errors_keep_one_result(project, capfd):
    directory, source = project
    fixture = directory / "empty.yaml"
    fixture.write_text("requests: []\n")
    status, payload, stderr = invoke(directory, capfd, ["inspect", URL], options=["--fixture", str(fixture)])
    assert status != 0 and payload["execution"]["status"] == "failed"
    assert "http_error" in "\n".join(
        path.read_text(encoding="utf-8") for path in (directory / ".plugin-dev/runs").glob("*/events.jsonl")
    )
    entry = source / "entry.source"
    entry.write_text(
        entry.read_text(encoding="utf-8")
        + '\n    async def cleanup_after_use(self):\n        raise RuntimeError("cleanup-RAW")\n',
        encoding="utf-8",
    )
    status, payload, stderr = invoke(directory, capfd, ["download", URL, "--refresh-update-snapshot"])
    assert status != 0
    assert "cleanup-RAW" in "\n".join(
        path.read_text(encoding="utf-8") for path in (directory / ".plugin-dev/runs").glob("*/events.jsonl")
    )


def test_timeout_cancels_before_worker_is_terminated(project, capfd):
    directory, source = project
    marker = source / "cancelled.txt"
    entry = source / "entry.source"
    entry.write_text(
        entry.read_text(encoding="utf-8")
        + f"""
    async def inspect(self, url, context):
        import asyncio
        from pathlib import Path
        try:
            await asyncio.sleep(60)
        finally:
            Path({str(marker)!r}).write_text("cancelled")
""",
        encoding="utf-8",
    )
    status = main(["run", str(directory), "--timeout", "10", "--", "inspect", URL, "--json"])
    capfd.readouterr()
    assert status == 1 and marker.read_text() == "cancelled"
    metadata = json.loads(next((directory / ".plugin-dev/runs").glob("*/run.json")).read_text())
    assert metadata["stop_reason"] == "timed_out"


@pytest.mark.skipif(sys.platform != "win32", reason="Uses Windows console control events")
def test_windows_ctrl_c_interrupts_running_download(project):
    directory, source = project
    marker = source / "download.ready"
    entry = source / "entry.source"
    with entry.open("a", encoding="utf-8") as stream:
        stream.write(
            f"""
    async def inspect(self, url, context):
        import asyncio
        from pathlib import Path
        marker = Path({str(marker)!r})
        marker.touch()
        try:
            await asyncio.sleep(8)
            marker.with_suffix(".completed").touch()
            return DownloadManifest("Completed", ())
        finally:
            marker.with_suffix(".cleaned").touch()
"""
        )

    # Broadcast Ctrl+C inside a private console so pytest and its shell never receive it.
    controller = """
import ctypes
import subprocess
import sys
import time
from pathlib import Path

console = ctypes.WinDLL("kernel32", use_last_error=True)
if not console.SetConsoleCtrlHandler(None, False):
    raise ctypes.WinError(ctypes.get_last_error())
marker = Path(sys.argv[1])
with subprocess.Popen([sys.executable, "-m", "image_downloader.devtools", *sys.argv[2:]]) as run:
    deadline = time.monotonic() + 15
    while not marker.is_file() and run.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    if not marker.is_file():
        run.terminate()
        raise RuntimeError("download did not start")
    if not console.SetConsoleCtrlHandler(None, True) or not console.GenerateConsoleCtrlEvent(0, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    raise SystemExit(run.wait(timeout=15))
"""
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    environment = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[3] / "src"))
    result = subprocess.run(
        [sys.executable, "-c", controller, str(marker), "run", str(directory), "--", "download", URL],
        env=environment,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        startupinfo=startup,
        capture_output=True,
        timeout=35,
    )

    assert result.returncode == 130, result.stderr.decode(errors="replace")
    assert marker.with_suffix(".cleaned").is_file()
    assert not marker.with_suffix(".completed").exists()
    (metadata_path,) = (directory / ".plugin-dev/runs").glob("*/run.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["stop_reason"] == "interrupted"
    assert metadata["exit_code"] == 130


@pytest.mark.parametrize("argv", [[], ["download", URL, "--json"]])
def test_runner_option_conflicts_do_not_create_runs(tmp_path, capsys, argv):
    assert main(["run", str(tmp_path), "--installed-only", "--source", str(tmp_path), "--", *argv]) == 2
    capsys.readouterr()
    assert list(tmp_path.iterdir()) == []


def test_raw_python_logging_does_not_change_normal_capture_levels(tmp_path, caplog, monkeypatch):
    output = RunOutput(tmp_path / "run", stream=io.StringIO())
    handler = RunLogHandler(output)
    infrastructure = RunInfrastructure(tmp_path, {}, output, raw_log_handler=handler, normal_root_level=logging.WARNING)
    plugin_logger = logging.getLogger("development-run-log-test")
    monkeypatch.setattr(plugin_logger, "propagate", False)

    async def scenario():
        logger = infrastructure.logger([DebugFileSink(tmp_path / "normal.log")])
        logger.begin_python_log_capture([plugin_logger.name])
        try:
            plugin_logger.debug("password=raw-debug")
            plugin_logger.warning("password=raw-warning")
            await logger.flush_python_log_capture()
        finally:
            logger.end_python_log_capture()
            await logger.close()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(scenario())
    raw = (tmp_path / "run/events.jsonl").read_text(encoding="utf-8")
    normal = (tmp_path / "normal.log").read_text(encoding="utf-8")
    assert "raw-debug" in raw and "raw-warning" in raw
    assert "raw-debug" not in normal and "raw-warning" not in normal
    assert "[REDACTED]" in normal and "level=WARNING" in normal


def test_fatal_plugin_exit_keeps_ordinary_process_status(project, capfd):
    directory, source = project
    entry = source / "entry.source"
    entry.write_text(
        entry.read_text(encoding="utf-8")
        + "\n    async def check_updates(self, url, context):\n        raise SystemExit(7)\n",
        encoding="utf-8",
    )
    assert main(["run", str(directory), "--", "download", URL, "--refresh-update-snapshot", "--json"]) == 7
    assert capfd.readouterr().out == ""
    metadata = json.loads(next((directory / ".plugin-dev/runs").glob("*/run.json")).read_text())
    assert metadata["core_exit_code"] == 7


def test_live_tracing_preserves_normal_proxy_routing_and_pool_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.test:8080")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.test:8080")
    monkeypatch.setenv("NO_PROXY", "example.test")
    config = AppConfig.model_validate({"network": {"pool_max_connections": 3, "pool_max_idle_connections": 2}})
    infrastructure = RunInfrastructure(tmp_path, {}, RunOutput(tmp_path / "run", stream=io.StringIO()))

    async def scenario():
        normal = RequestGateway(config)
        traced = infrastructure.gateway(config)
        fork = traced._fork()
        try:
            for url in ("https://example.test/api", "https://external.test/api", "http://external.test/api"):
                ordinary = normal.client._transport_for_url(httpx.URL(url))
                observed = traced.client._transport_for_url(httpx.URL(url))
                assert isinstance(observed, TraceTransport)
                assert type(ordinary) is type(observed.inner)
                assert getattr(ordinary._pool, "_proxy_url", None) == getattr(observed.inner._pool, "_proxy_url", None)
                assert ordinary._pool._max_connections == observed.inner._pool._max_connections == 3
            assert fork.client._transport.client is traced.client
        finally:
            await fork.close()
            await traced.close()
            await normal.close()

    asyncio.run(scenario())
