from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from image_downloader import AppConfig, UpdateCandidate, UpdateSnapshot, UpdateStateError, WorkflowStateService
from image_downloader.application.runtime_configuration import ConfiguredRuntimeComposer
from image_downloader.cli import main
from image_downloader.configuration.paths import resolve_paths
from image_downloader.storage.filesystem import FileSystem
from image_downloader.storage.workflow import WorkflowState
from image_downloader.storage.workflow_log_maintenance import WorkflowLogMaintenance

URL = "https://example.test/feed?token=secret"


def configuration(tmp_path):
    config_path = tmp_path / "app.yaml"
    config = AppConfig.model_validate({"storage": {"data_root": str(tmp_path / "data")}})
    config_path.write_text(
        f"config_version: 2\n"
        f"config_format: auth-targets\nsite_plugins:\n  order: []\nstorage:\n  data_root: '{tmp_path / 'data'}'\n",
        encoding="utf-8",
    )
    return config_path, config


def test_offline_show_and_plugin_filter_without_config_rewrite(tmp_path, capsys, monkeypatch):
    config_path, config = configuration(tmp_path)
    state = WorkflowState(FileSystem(resolve_paths(config)["state"]))
    for plugin in ("test.a", "test.b"):
        state.prepare(
            plugin,
            URL,
            UpdateSnapshot(
                URL, (UpdateCandidate("https://example.test/image?key=secret", "id", "1"),), datetime.now(UTC)
            ),
            "updated",
        )
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and not p.name.endswith(".lock")}

    def forbidden(*args, **kwargs):
        raise AssertionError("runtime must not be constructed")

    monkeypatch.setattr("image_downloader.runtime.RuntimeComposer.compose", forbidden)
    assert main(["state", "workflow", "show", URL, "--config", str(config_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)["execution"]["result"]
    assert len(payload["workflows"]) == 2
    assert payload["workflows"][0]["source_url"] is None
    assert payload["workflows"][0]["summary"]["unfinished"] == 1
    assert "secret" not in json.dumps(payload)
    assert main(["--config", str(config_path), "--json", "state", "workflow", "show", URL, "--plugin", "test.a"]) == 0
    assert len(json.loads(capsys.readouterr().out)["execution"]["result"]["workflows"]) == 1
    after = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and not p.name.endswith(".lock")}
    assert after == before


@pytest.mark.parametrize("action", [[], ["list"], ["history"], ["history", "--limit", "1"], ["prune", "--dry-run"]])
def test_empty_state_is_success_and_only_locks_are_created(tmp_path, capsys, action):
    config_path, _ = configuration(tmp_path)
    assert main(["--config", str(config_path), "state", "workflow", *action, "--json"]) == 0
    json.loads(capsys.readouterr().out)["execution"]["result"]
    assert all(p == config_path or p.name.endswith(".lock") for p in tmp_path.rglob("*") if p.is_file())


@pytest.mark.parametrize("action", [["show", URL], ["history", URL], ["run", "missing"]])
def test_explicit_missing_feed_or_run_returns_one(tmp_path, capsys, action):
    config_path, _ = configuration(tmp_path)
    assert main(["state", "workflow", *action, "--config", str(config_path), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["execution"]["result"]["not_found"]


@pytest.mark.parametrize(
    "action",
    [
        ["list", "--dry-run"],
        ["history", "--limit", "0"],
        ["list", "--limit", "2"],
        ["prune", "--plugin", "x"],
        ["list", "--workflow-retries", "0"],
        ["list", "--existing-file", "skip"],
        ["list", "--yes"],
        ["list", "--host", "example.test"],
        ["list", "--force-plugin", "x"],
        ["show"],
    ],
)
def test_invalid_state_options_return_configuration_error(tmp_path, capsys, action):
    config_path, _ = configuration(tmp_path)
    assert main(["--config", str(config_path), "state", "workflow", *action, "--json"]) == 2
    json.loads(capsys.readouterr().out)["execution"]["result"]


def test_corrupt_history_returns_one_and_is_untouched(tmp_path, capsys):
    config_path, config = configuration(tmp_path)
    path = resolve_paths(config)["state"] / "workflow-history.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"schema_version":99,"runs":[]}', encoding="utf-8")
    before = path.read_bytes()
    assert main(["--config", str(config_path), "state", "workflow", "history", "--json"]) == 1
    json.loads(capsys.readouterr().out)["execution"]["result"]
    assert path.read_bytes() == before
    with pytest.raises(UpdateStateError):
        WorkflowStateService(config).prune_history()


def test_prune_logs_previews_and_removes_only_the_selected_run_files(tmp_path, capsys):
    config_path, config = configuration(tmp_path)
    root = resolve_paths(config)["logs"] / "workflow"
    root.mkdir(parents=True)
    first, boundary = str(uuid4()), str(uuid4())
    selected = [
        root / f"20261201T000000000000Z_{first}{suffix}"
        for suffix in ("_run1.plan.json", "_run2.plan.json", ".jsonl", ".log")
    ]
    kept = [root / f"20261202T000000000000Z_{boundary}.jsonl", root / "other.log", root.parent / "debug.log"]
    other_logs = root.parent.parent.parent / "other" / "logs" / "workflow"
    other_logs.mkdir(parents=True)
    kept.append(other_logs / selected[0].name)
    for path in selected + kept:
        path.write_text(URL, encoding="utf-8")
    command = ["--config", str(config_path), "state", "workflow", "prune-logs", "--json"]

    assert main([*command, "--before", "2026-12-02T09:00:00+09:00", "--dry-run"]) == 0
    output = capsys.readouterr().out
    preview = json.loads(output)["execution"]["result"]["prune_logs"]
    assert preview["file_count"] == 4 and preview["total_bytes"] == len(URL) * 4
    assert {entry["status"] for entry in preview["files"]} == {"would_delete"}
    assert {entry["run_id"] for entry in preview["files"]} == {first}
    assert "secret" not in output and all(path.exists() for path in selected)

    assert main([*command, "--run-id", first]) == 0
    report = json.loads(capsys.readouterr().out)["execution"]["result"]["prune_logs"]
    assert report["deleted_bytes"] == len(URL) * 4
    assert all(not path.exists() for path in selected)
    assert all(path.read_text(encoding="utf-8") == URL for path in kept)
    assert main([*command, "--run-id", first]) == 0
    assert json.loads(capsys.readouterr().out)["execution"]["result"]["prune_logs"]["files"] == []


@pytest.mark.parametrize(
    "options",
    [
        [],
        ["--run-id", "../log"],
        ["--before", "2026-12-01"],
        ["--before", "2026-12-01T00:00:00"],
        ["--run-id", "9b19dffd-4f4a-4b01-8e91-0d3021aed8c9", "--before", "2026-12-01T00:00:00+09:00"],
    ],
)
def test_prune_logs_requires_a_valid_selector_before_touching_profile(tmp_path, capsys, options):
    config_path, _ = configuration(tmp_path)
    assert main(["--config", str(config_path), "state", "workflow", "prune-logs", *options, "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["execution"]["error"]["code"] == "argument_error"
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("option,value", [("--selection-priority", "0"), ("--fallback-generic", "auto")])
def test_explicit_default_execution_option_is_rejected(tmp_path, capsys, option, value):
    config_path, _ = configuration(tmp_path)
    assert main([option, value, "--config", str(config_path), "state", "workflow", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["execution"]["error"]["code"] == "argument_error"


@pytest.mark.parametrize("failure", ["storage", "cancel", "config"])
def test_cli_close_updates_same_history_run_and_preserves_exit_code(tmp_path, capsys, monkeypatch, failure):
    import asyncio
    from types import SimpleNamespace

    from image_downloader import ConfigurationError, StorageSafetyError
    from image_downloader.commands import workflow as command

    config_path, config = configuration(tmp_path)
    with config_path.open("a", encoding="utf-8") as stream:
        stream.write("workflow_history:\n  max_size_bytes: 1\n")
    run_ids = []

    async def check(url, context):
        return UpdateSnapshot(url, (), datetime.now(UTC))

    def composer(config, **kwargs):
        service = ConfiguredRuntimeComposer(config, **kwargs).compose()
        record = service.registry.records["core.generic-html"]
        plugin = SimpleNamespace(check_updates=check, auth_flow=lambda context: None, cleanup_after_use=lambda: None)
        service.registry.acquire_site = AsyncMock(side_effect=lambda *args, **kwargs: (record, plugin))
        original_close = service.close

        async def close():
            run_ids.append(WorkflowStateService(config.config).list_runs()[0].run_id)
            logs = WorkflowLogMaintenance(resolve_paths(config.config)["profile"])
            attempt = logs.prune(run_id=run_ids[0], before=None, dry_run=False)
            assert attempt.busy and not attempt.files
            await original_close()
            raise {"storage": StorageSafetyError(), "cancel": asyncio.CancelledError(), "config": ConfigurationError()}[
                failure
            ]

        service.close = close
        return SimpleNamespace(compose=lambda: service)

    monkeypatch.setattr(command, "RuntimeComposer", composer)
    status = main(["workflow", URL, "--config", str(config_path), "--json"])
    captured = capsys.readouterr()
    envelope = json.loads(captured.out)
    payload = envelope["execution"]["result"]
    assert status == {"storage": 1, "cancel": 130, "config": 2}[failure]
    assert envelope["execution"]["exit_code"] == 0
    assert payload["stop_error"] is None and payload["cancelled"] is False
    assert envelope["shutdown"]["result"]["history_saved"]
    assert "state workflow prune " in envelope["shutdown"]["result"]["history_warning"]
    assert "state workflow prune-logs " in envelope["shutdown"]["result"]["workflow_log_warning"]
    assert captured.err.count("warning: workflow history:") == 1
    assert captured.err.count("warning: workflow logs:") == 1
    runs = WorkflowStateService(config).list_runs()
    assert len(runs) == 1
    assert runs[0].run_id == run_ids[0] == payload["run_id"]
    assert runs[0].exit_code == status
    assert runs[0].details["cancelled"] == (failure == "cancel")
    assert "secret" not in json.dumps(payload)
    assert main(["state", "workflow", "run", runs[0].run_id, "--config", str(config_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["execution"]["result"]["run"]["exit_code"] == status
