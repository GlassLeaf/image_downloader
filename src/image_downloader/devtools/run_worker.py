"""One ordinary CLI invocation, with inherited stdin and separate diagnostics."""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO, cast

from ..commands.dispatch import _main
from .display import SOURCES, DisplayPolicy
from .output import CapturedStream, RawLogHandler, RawOutput, capture_native_streams
from .run_environment import RunInfrastructure


class RunOutput(RawOutput):
    """A recorder failure must not interrupt an operation or its cleanup."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.failures: list[str] = []
        super().__init__(*args, **kwargs)

    def failed(self, error: BaseException) -> None:
        if len(self.failures) < 32:
            self.failures.append(f"{type(error).__name__}: {error}")

    def event(self, event: str, **values: Any) -> None:
        try:
            super().event(event, **values)
        except Exception as error:
            self.failed(error)

    def write_stream(self, name: str, data: bytes) -> None:
        try:
            super().write_stream(name, data)
        except Exception as error:
            self.failed(error)


class RunLogHandler(RawLogHandler):
    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "_development_recorder", None) is self:
            return
        record._development_recorder = self
        try:
            super().emit(record)
        except Exception as error:
            if isinstance(self.output, RunOutput):
                self.output.failed(error)


class TeeStream:
    def __init__(self, stream: Any, file: Any, output: RunOutput) -> None:
        self.stream, self.file, self.output = stream, file, output
        self.encoding = "utf-8"
        self.buffer = self

    def write(self, data: Any) -> int:
        binary = isinstance(data, bytes)
        encoded = data if binary else data.encode("utf-8")
        try:
            self.file.write(encoded)
            self.file.flush()
        except Exception as error:
            self.output.failed(error)
        target = getattr(self.stream, "buffer", None) if binary else self.stream
        if target is not None:
            target.write(data)
        else:
            self.stream.write(data.decode("utf-8", errors="backslashreplace"))
        self.stream.flush()
        return len(data)

    def flush(self) -> None:
        self.stream.flush()

    def fileno(self) -> int:
        return int(self.stream.fileno())

    def isatty(self) -> bool:
        return bool(self.stream.isatty())


def execute(options: dict[str, Any], stdout: Any, stderr: Any) -> int:
    directory = Path(options["run_directory"])
    if options.get("log_sources") is None:
        options["log_sources"] = list(SOURCES)
    output = RunOutput(
        directory, stream=stderr, binary=options.get("binary", "file"), policy=DisplayPolicy.from_options(options)
    )
    metadata: dict[str, Any] = {
        "started_at": datetime.now(UTC).isoformat(),
        "project": options["project"],
        "argv": options["argv"],
        "installed_only": options.get("installed_only", False),
        "diagnostics_complete": False,
        "core_exit_code": None,
    }
    infrastructure: RunInfrastructure | None = None
    status = 1

    @contextmanager
    def execution_scope() -> Iterator[None]:
        with (
            capture_native_streams(
                output, on_incomplete=lambda: output.failed(RuntimeError("native diagnostic streams remain open"))
            ),
            redirect_stdout(CapturedStream(output, "stdout")),
            redirect_stderr(CapturedStream(output, "stderr")),
        ):
            yield

    def outcome(value: Any) -> None:
        fatal = False
        for phase in (value.execution, value.shutdown):
            if phase.failure is not None:
                output.event("command_failed", error=phase.failure)
                fatal = fatal or not isinstance(phase.failure, Exception)
        if fatal:
            return
        try:
            output.result(value.payload())
        except Exception as error:
            output.failed(error)

    root = logging.getLogger()
    level = root.level
    handler = RunLogHandler(output)
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        with (
            (directory / "command.stdout.log").open("wb") as command_stdout,
            (directory / "command.stderr.log").open("wb") as command_stderr,
        ):
            output.stream = cast(TextIO, TeeStream(stderr, command_stderr, output))
            output.console.stream = output.stream
            with redirect_stdout(TeeStream(stdout, command_stdout, output)), redirect_stderr(output.stream):
                try:
                    infrastructure = RunInfrastructure(
                        Path(options["project"]), options, output, raw_log_handler=handler, normal_root_level=level
                    )
                    context = infrastructure.context(
                        execution_scope, outcome, lambda error: output.event("command_failed", error=error)
                    )
                    status = _main(options["argv"], context=context)
                    metadata["core_exit_code"] = status
                except SystemExit as error:
                    output.event("command_exited", error=error)
                    status = error.code if isinstance(error.code, int) else (0 if error.code is None else 1)
                    metadata["core_exit_code"] = status
                except BaseException as error:
                    output.event("runner_failed", error=error)
                    status = 130 if isinstance(error, KeyboardInterrupt) else 1
                finally:
                    try:
                        output.console.finish(str(directory))
                    except Exception as error:
                        output.failed(error)
    except Exception as error:
        output.failed(error)
        stderr.write(f"development runner failed: {error}\n")
    finally:
        root.removeHandler(handler)
        root.setLevel(level)
        metadata.update(
            finished_at=datetime.now(UTC).isoformat(),
            effective=infrastructure.effective if infrastructure is not None else {},
            diagnostics_complete=not output.failures,
            diagnostic_errors=output.failures,
        )
        status = status or (1 if output.failures else 0)
        metadata["exit_code"] = status
        try:
            (directory / "run.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as error:
            stderr.write(f"development run metadata could not be saved: {error}\n")
            status = status or 1
        if output.failures:
            stderr.write("development diagnostics could not be completely saved\n")
            for failure in output.failures:
                stderr.write(f"  {failure}\n")
    return status


def main() -> int:
    if hasattr(signal, "SIGBREAK"):

        def interrupt(signum: int, frame: Any) -> None:
            raise KeyboardInterrupt

        signal.signal(signal.SIGBREAK, interrupt)
    options = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    with (
        os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1) as stdout,
        os.fdopen(os.dup(2), "w", encoding="utf-8", buffering=1) as stderr,
    ):
        return execute(options, stdout, stderr)


if __name__ == "__main__":
    raise SystemExit(main())
