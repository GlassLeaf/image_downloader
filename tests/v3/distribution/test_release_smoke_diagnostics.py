from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from tools.release_smoke import ROOT_MODULES, _check_archive_names, _run


@pytest.mark.parametrize("source_archive", [False, True])
def test_archive_accepts_current_modules_and_rejects_obsolete_roots(source_archive: bool) -> None:
    repository = Path(__file__).resolve().parents[3]
    package = repository / "src" / "image_downloader"
    names = [
        path.relative_to(repository / "src").as_posix()
        for path in package.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    prefix = "image_downloader-0.0.0.1b0/src/" if source_archive else ""
    archive_names = [prefix + name for name in names]
    _check_archive_names(archive_names, source_archive=source_archive)
    assert ROOT_MODULES == {path.name for path in package.glob("*.py")}
    with pytest.raises(RuntimeError, match="obsolete root module"):
        _check_archive_names([*archive_names, prefix + "image_downloader/legacy.py"], source_archive=source_archive)


@pytest.mark.parametrize("source_archive", [False, True])
@pytest.mark.parametrize(
    "module",
    [
        "_cli_help.py",
        "_termination.py",
        "application/session_persistence.py",
        "commands/help.py",
        "commands/help_catalog.py",
        "commands/option_help.py",
        "devtools/help.py",
        "devtools/project.py",
        "devtools/scaffolding.py",
        "devtools/templates/auth_flow.py.txt",
        "devtools/templates/project.md.txt",
        "devtools/templates/tests.py.txt",
    ],
)
def test_archives_require_cli_runtime_modules_and_templates(source_archive: bool, module: str) -> None:
    repository = Path(__file__).resolve().parents[3]
    source = repository / "src"
    prefix = "image_downloader-0.0.0.1b0/src/" if source_archive else ""
    names = [
        prefix + path.relative_to(source).as_posix()
        for path in (source / "image_downloader").rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.relative_to(source / "image_downloader").as_posix() != module
    ]
    with pytest.raises(RuntimeError, match="missing reorganized module: " + module.replace(".", r"\.")):
        _check_archive_names(names, source_archive=source_archive)


@pytest.mark.parametrize("expected_exit", [0, 1])
def test_failed_command_preserves_output_and_exit_status(
    capsys: pytest.CaptureFixture[str], expected_exit: int
) -> None:
    script = "import sys; print('smoke output'); print('smoke error', file=sys.stderr); sys.exit(4)"
    with pytest.raises(subprocess.CalledProcessError) as caught:
        _run(sys.executable, "-c", script, expected_exit=expected_exit)
    assert caught.value.returncode == 4
    captured = capsys.readouterr()
    assert "smoke output" in captured.err
    assert "smoke error" in captured.err
    assert captured.out == ""


def test_successful_command_returns_output_without_printing(capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(sys.executable, "-c", "print('smoke passed')").strip() == "smoke passed"
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


def test_expected_static_check_failure_returns_its_report(capsys: pytest.CaptureFixture[str]) -> None:
    script = "import sys; print('unimplemented hooks'); sys.exit(1)"
    assert _run(sys.executable, "-c", script, expected_exit=1).strip() == "unimplemented hooks"
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


def test_expected_static_check_failure_rejects_unexpected_success() -> None:
    with pytest.raises(RuntimeError, match="expected exit status 1"):
        _run(sys.executable, "-c", "pass", expected_exit=1)
