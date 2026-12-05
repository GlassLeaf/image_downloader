from __future__ import annotations

import json
from uuid import uuid4

import pytest
from support.configuration import runtime_configuration_mock
from support.workflow import FEED, A, B, Gallery, compose, snapshot

from image_downloader._diagnostic import from_wire, to_wire
from image_downloader._diagnostic import snapshot as diagnostic_snapshot
from image_downloader.cli import build_parser, main
from image_downloader.commands import download, inspect, setup, workflow
from image_downloader.commands.validation import validate_arguments
from image_downloader.configuration.paths import resolve_paths
from image_downloader.exceptions import PluginError
from image_downloader.models import UpdateCandidate
from image_downloader.storage.filesystem import FileSystem
from image_downloader.storage.workflow import WorkflowState

REMOVED = (
    "--export-cookies",
    "--import-cookies",
    "--import-browser-cookies",
    "--plugin-auth-access",
    "--plugin-auth-access-replace",
    "--plugin-auth-access-replace-file",
    "--plugin-auth-access-patch",
    "--plugin-auth-access-patch-file",
    "--download-scope",
    "--all",
    "--list-updated-urls",
)


@pytest.mark.parametrize("option", REMOVED)
@pytest.mark.parametrize("json_mode", [False, True])
@pytest.mark.parametrize("before", [False, True])
def test_removed_options_fail_without_configuration_or_execution(option, json_mode, before, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("removed options must fail before configuration or execution")

    monkeypatch.setattr(setup, "_resolved_config_for", forbidden)
    monkeypatch.setattr(download.DownloadCommandHandler, "handle", forbidden)
    command = ["download", FEED]
    words = [f"{option}=PRIVATE_OPTION_CANARY"]
    assert main([*(words + command if before else command + words), *(["--json"] if json_mode else [])]) == 2
    output = capsys.readouterr()
    assert "PRIVATE_OPTION_CANARY" not in output.out + output.err
    if json_mode:
        assert not output.err
        details = json.loads(output.out)["execution"]["error"]["details"]
        assert details == {"kind": "unknown_option", "option": option}
    else:
        assert not output.out and option in output.err


@pytest.mark.parametrize("position", [0, 1, 2, 3])
def test_source_directory_is_independent_from_download_output(position, tmp_path, capsys):
    command = ["verify", "workflow", str(uuid4())]
    words = [*command[:position], "--source-dir", str(tmp_path), *command[position:]]
    prepared = validate_arguments(build_parser().parse_args(words))
    assert prepared.arguments.source_dir == tmp_path
    assert not hasattr(prepared.arguments, "output_dir")
    assert main([*words, "--output-dir", str(tmp_path), "--json"]) == 2
    details = json.loads(capsys.readouterr().out)["execution"]["error"]["details"]
    assert details == {"kind": "option_scope", "option": "--output-dir", "command": "verify workflow"}


@pytest.mark.parametrize("command", [["download", FEED], ["workflow", FEED], ["verify", "logs", "relative"]])
def test_source_directory_is_only_accepted_for_workflow_verification(command, tmp_path, capsys):
    assert main([*command, "--source-dir", str(tmp_path), "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["execution"]["error"]["details"]["kind"] == "option_scope"


def test_missing_source_directory_names_current_option(capsys):
    assert main(["verify", "workflow", str(uuid4()), "--json"]) == 2
    error = json.loads(capsys.readouterr().out)["execution"]["error"]
    assert error["details"] == {"kind": "missing_value", "option": "--source-dir"}
    assert "--source-dir" in error["message"] and "--output-dir" not in error["message"]


def test_historical_option_diagnostics_remain_readable():
    for name in REMOVED:
        diagnostic = diagnostic_snapshot("core_requires_a_non_empty_value_ff68c8af", {"value0": name[2:]})
        assert diagnostic is not None and name[2:] in diagnostic.message
        assert from_wire(to_wire(diagnostic)) == diagnostic
    for kind, expected in (
        ("core_verify_workflow_requires_output_dir_4dec9460", "--output-dir"),
        ("core_choose_target_url_url_regex_or_all_2c3472d3", "--all"),
    ):
        diagnostic = diagnostic_snapshot(kind)
        restored = from_wire(to_wire(diagnostic))
        assert restored is not None and expected in restored.message


@pytest.mark.parametrize(
    "words",
    [
        ["download", FEED],
        ["download", FEED, "--refresh-update-snapshot"],
        ["inspect", FEED],
        ["workflow", FEED],
        ["workflow", FEED, "--dry-run"],
    ],
)
def test_authentication_overrides_reach_each_application_request(words, tmp_path, monkeypatch, capsys):
    from image_downloader.configuration.models import AppConfig

    config = AppConfig.model_validate({"storage": {"data_root": str(tmp_path / "data")}})
    requests, closed, configurations = [], [], []

    class Service:
        async def execute(self, request):
            requests.append(request)
            raise PluginError("stop after inspecting the public request")

        download = check_updates = inspect = workflow = plan_workflow = execute

        async def close(self):
            closed.append(True)

    class Composer:
        def __init__(self, configuration, **kwargs):
            configurations.append(configuration)

        def compose(self):
            return Service()

        _compose_for_inspection = _compose_for_workflow_plan = compose

    for module in (download, inspect, workflow):
        monkeypatch.setattr(module, "RuntimeComposer", Composer)
        monkeypatch.setattr(
            module,
            "_resolved_config_for",
            runtime_configuration_mock(lambda *a, **k: (config, tmp_path, tmp_path / "app.yaml", "test")),
        )
    assert (
        main(
            [
                *words,
                "--auth-binding-replace",
                'com.example.gallery={"personal":null}',
                "--auth-policy-patch",
                'com.example.gallery={"login":"deny"}',
                "--json",
            ]
        )
        == 4
    )
    capsys.readouterr()
    assert len(requests) == len(closed) == 1
    request = requests[0]
    assert request.plugin_auth_access_overrides is None
    assert request.plugin_auth_access_replacements is None
    assert configurations[0].auth_replacements == {"com.example.gallery": {"personal": None}}
    assert request.plugin_auth_access_patches is None
    assert configurations[0].auth_patches == {"com.example.gallery": {"login": "deny"}}
    assert not tmp_path.joinpath("app.yaml").exists()


def test_refresh_publishes_full_snapshots_without_downloading_or_changing_workflow(tmp_path, monkeypatch, capsys):
    gallery = Gallery()
    first = compose(tmp_path, gallery)
    config = first.config
    paths = resolve_paths(config)
    state = WorkflowState(FileSystem(paths["state"]))
    state.prepare("core.generic-html", FEED, snapshot(A), "updated")
    workflow_before = state.filesystem.read_text("workflow.json")
    services = [first]

    class Composer:
        def __init__(self, *args, **kwargs):
            pass

        def compose(self):
            return services.pop() if services else compose(tmp_path, gallery)

    monkeypatch.setattr(download, "RuntimeComposer", Composer)
    monkeypatch.setattr(
        download,
        "_resolved_config_for",
        runtime_configuration_mock(lambda *a, **k: (config, tmp_path, tmp_path / "app.yaml", "test")),
    )
    changed_b = UpdateCandidate(B.url, B.content_id, "2")
    c = UpdateCandidate("https://example.test/c", "c", "1")
    for candidates, expected in (
        ((A, B), {"updated_urls": [A.url, B.url], "removed": 0}),
        ((A, B), {"updated_urls": [], "removed": 0}),
        ((changed_b, c), {"updated_urls": [B.url, c.url], "removed": 1}),
    ):
        gallery.candidates = candidates
        assert main(["download", FEED, "--refresh-update-snapshot", "--json"]) == 0
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["operation"] == "download"
        assert envelope["execution"]["result"] == expected
        saved = json.loads((paths["state"] / "updates.json").read_text(encoding="utf-8"))
        assert len(saved["sources"]["core.generic-html"]) == 1
        stored = next(iter(saved["sources"]["core.generic-html"].values()))
        assert {(row["url"], row["content_id"], row["revision"]) for row in stored["records"].values()} == {
            (candidate.url, candidate.content_id, candidate.revision) for candidate in candidates
        }
        assert state.filesystem.read_text("workflow.json") == workflow_before
    assert gallery.checks == 3 and not gallery.seen
    assert not list(paths["downloads"].rglob("*.png"))
