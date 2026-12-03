"""Launch the ordinary CLI without taking ownership of its standard input."""

from __future__ import annotations

import argparse
import json
import math
import os
import signal
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any


def _interrupt(process: subprocess.Popen[Any]) -> None:
    if process.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.send_signal(signal.SIGINT)
    except OSError:
        if process.poll() is None:
            raise
        return
    try:
        process.wait(timeout=3)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)


def run_command(args: argparse.Namespace, argv: list[str]) -> int:
    # Parse help through the real CLI before inspecting even the project path.
    if any(token in {"-h", "--help"} for token in argv) or argv[0] == "help":
        from ..commands.dispatch import _main

        return _main(argv)
    if args.installed_only and args.sources:
        raise ValueError("--installed-only cannot be combined with --source")
    if args.json:
        raise ValueError("place --json after -- to select the ordinary CLI's JSON output")
    if args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout <= 0):
        raise ValueError("--timeout must be a finite positive duration")
    project = args.target.resolve()
    if not project.is_dir():
        raise ValueError("run PROJECT requires an existing project directory")
    directory = (args.run_root or project / ".plugin-dev/runs").resolve() / uuid.uuid4().hex
    directory.mkdir(parents=True)
    options = {key: str(value.absolute()) if isinstance(value, Path) else value for key, value in vars(args).items()}
    options.update(
        project=str(project),
        argv=argv,
        run_directory=str(directory),
        sources=[str(Path(path).absolute()) for path in args.sources],
    )
    path = directory / "command.json"
    path.write_text(json.dumps(options, ensure_ascii=False), encoding="utf-8")
    environment = dict(os.environ)
    environment["PYTHONPATH"] = (
        str(Path(__file__).resolve().parents[2]) + os.pathsep + environment.get("PYTHONPATH", "")
    )
    environment["PYTHONIOENCODING"] = "utf-8"
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        process = subprocess.Popen(
            [sys.executable, "-u", "-m", "image_downloader.devtools.run_worker", str(path)],
            env=environment,
            creationflags=creationflags,
        )
    except OSError as error:
        (directory / "run.json").write_text(
            json.dumps(
                {"diagnostics_complete": False, "core_exit_code": None, "exit_code": 1, "runner_error": str(error)},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"development worker could not start: {error}", file=sys.stderr)
        return 1
    reason = None
    try:
        status = process.wait(timeout=args.timeout)
    except (KeyboardInterrupt, subprocess.TimeoutExpired) as error:
        reason = "interrupted" if isinstance(error, KeyboardInterrupt) else "timed_out"
        _interrupt(process)
        status = 130 if reason == "interrupted" else 1
    try:
        metadata_path = directory / "run.json"
        metadata = (
            json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata_path.exists()
            else {
                "diagnostics_complete": False,
                "core_exit_code": None,
            }
        )
        if not metadata.get("diagnostics_complete", False):
            status = status or 1
        if status < 0:
            status = 1
        metadata.update(process_exit_code=process.returncode, exit_code=status)
        if reason:
            metadata["stop_reason"] = reason
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"development run metadata could not be saved: {error}", file=sys.stderr)
        status = status or 1
    print(f"development run: {directory}", file=sys.stderr)
    return status if status >= 0 else 1
