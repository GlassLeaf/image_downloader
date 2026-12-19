"""Exercise real POSIX process signals against the ordinary CLI entry point."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from textwrap import dedent

import pytest
from test_supervised_cli import PLUGIN, configure
from test_supervised_cli import gallery_server as gallery_server

from image_downloader.application.workflow_state import WorkflowStateService
from image_downloader.configuration.runtime_loading import load_runtime_configuration
from image_downloader.credentials.keyring import MasterKeyStore
from image_downloader.credentials.vault import CredentialVault
from image_downloader.storage.auth_sessions import AuthSessionStore

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="requires POSIX process signals")


def _wait(process, predicate, timeout=30):
    deadline = time.monotonic() + timeout
    while not predicate():
        if process.poll() is not None:
            stdout, stderr = process.communicate()
            pytest.fail(f"CLI stopped before the test boundary: {stdout!r} {stderr!r}")
        if time.monotonic() >= deadline:
            pytest.fail("CLI did not reach the test boundary")
        time.sleep(0.02)


def _script(tmp_path, extra="", *, keys=None):
    script = tmp_path / "interrupted_cli.py"
    worker = tmp_path / "supervised-worker.pid"
    common = dedent("""
        import multiprocessing, sys, time
        from pathlib import Path
        from image_downloader.bootstrap import main
        from image_downloader.application.supervised_process import ExecutionGeneration
        from image_downloader.credentials.keyring import MasterKeyStore
        """)
    if keys is not None:
        keys.mkdir()
        common += dedent(f"""
            KEYS = Path({str(keys)!r})
            def read(self, vault, key):
                path = KEYS / (vault + '-' + key)
                return path.read_bytes() if path.exists() else None
            MasterKeyStore.get = read
            MasterKeyStore.create = lambda self, vault, key, value: (KEYS / (vault + '-' + key)).write_bytes(value)
            MasterKeyStore.delete = lambda self, vault, key: (KEYS / (vault + '-' + key)).unlink(missing_ok=True)
            """)
    script.write_text(
        common
        + dedent(extra)
        + dedent(f"""
            if __name__ == '__main__':
                import signal
                for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                    signal.signal(signum, signal.SIG_DFL)
                original = ExecutionGeneration.__init__
                def init(self, *args, **kwargs):
                    original(self, *args, **kwargs)
                    Path({str(worker)!r}).write_text(str(self.process.pid))
                ExecutionGeneration.__init__ = init
                code = main(sys.argv[1:])
                assert not multiprocessing.active_children()
                sys.exit(code)
            """),
        encoding="utf-8",
    )
    return script, worker


def _interrupt(
    config,
    origin,
    script,
    worker,
    signame,
    ready,
    *,
    command="workflow",
    extra_args=(),
    after=None,
    repeated=False,
    stdin=subprocess.DEVNULL,
):
    root = Path(__file__).resolve().parents[3]
    url = origin + ("/feed" if command == "workflow" else "/b")
    arguments = [sys.executable, str(script), command, url, "--config", str(config), "--json", *extra_args]
    if command == "workflow" and not extra_args:
        arguments.extend(("--workflow-retries", "0"))
    signum = getattr(signal, signame)
    with subprocess.Popen(
        arguments,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        start_new_session=True,
    ) as process:
        completed = False
        try:
            _wait(process, ready)
            os.kill(process.pid, signum)
            if repeated:
                # The active synchronous transform keeps the process in its
                # cooperative grace period while the second signal arrives.
                time.sleep(0.1)
                os.kill(process.pid, signal.SIGHUP if signame == "SIGTERM" else signal.SIGTERM)
            if after is not None:
                after(process)
            stdout, stderr = process.communicate(timeout=40)
            assert process.returncode == 128 + signum, (stdout, stderr)
            payload = json.loads(stdout)
            assert payload["exit_code"] == 128 + signum, payload
            completed = True
            return payload
        finally:
            if not completed:
                # All groups were created specifically for this subprocess.
                if worker.exists():
                    pid = int(worker.read_text())
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate(timeout=10)


def _assert_history(config, payload, *, phase="execution"):
    code = payload["exit_code"]
    assert payload[phase]["status"] == "cancelled"
    assert payload[phase]["exit_code"] == code
    runtime = load_runtime_configuration(config)
    run = WorkflowStateService(runtime.config).list_runs()[0]
    assert run.exit_code == code and run.details["cancelled"]
    path = next(config.parent.glob("data/profiles/default/logs/workflow/*.jsonl"))
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert events[-1]["event"] in {"run_finished", "run_corrected"}
    assert events[-1]["exit_code"] == code and events[-1]["cancelled"]
    return runtime, events


@pytest.mark.parametrize("signame", ["SIGTERM", "SIGHUP"])
@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_signal_preserves_confirmed_workflow_and_session(tmp_path, gallery_server, monkeypatch, signame, mode):
    origin, seen = gallery_server
    marker = tmp_path / "active"
    config = configure(
        tmp_path,
        origin,
        mode=mode,
        fault="transform" if mode == "supervised" else "async",
        timeout=None,
        marker=marker,
        sessions=True,
        persistence="persistent",
    )
    keys = tmp_path / "keys"
    script, worker = _script(tmp_path, keys=keys)
    payload = _interrupt(config, origin, script, worker, signame, marker.exists, repeated=mode == "supervised")
    runtime, events = _assert_history(config, payload)
    items = payload["execution"]["result"]["items"]
    assert [item["status"] for item in items] == ["success", "unprocessed", "unprocessed"]
    assert payload["shutdown"]["status"] == "success"
    assert any(event["event"] == "url_interrupted" for event in events)
    assert not any(path.startswith("/c/") for path, _ in seen)

    monkeypatch.setattr(MasterKeyStore, "get", lambda self, vault, key: (keys / (vault + "-" + key)).read_bytes())
    binding = runtime.binding_for(PLUGIN, origin + "/a")
    store = AuthSessionStore(CredentialVault.from_config(runtime.config).profile(runtime.selected_profile))
    cookies = store.load(binding.session_id(runtime.selected_profile, PLUGIN))
    # The normal in-process service persists its current scoped jar. A
    # supervised service retains the last parent-confirmed operation boundary.
    assert {cookie.name: cookie.value for cookie in cookies} == {
        "session": "first" if mode == "supervised" else "unconfirmed"
    }


@pytest.mark.parametrize("signame", ["SIGTERM", "SIGHUP"])
@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_signal_cancels_standalone_download(tmp_path, gallery_server, signame, mode):
    origin, _ = gallery_server
    marker = tmp_path / "active"
    config = configure(tmp_path, origin, mode=mode, fault="async", timeout=None, marker=marker)
    script, worker = _script(tmp_path)
    payload = _interrupt(config, origin, script, worker, signame, marker.exists, command="download")
    assert payload["execution"]["status"] == "cancelled"
    assert payload["execution"]["exit_code"] == payload["exit_code"]
    assert payload["shutdown"]["status"] == "success"


def test_signal_interrupts_supervised_shutdown(tmp_path, gallery_server):
    origin, _ = gallery_server
    marker = tmp_path / "closing"
    config = configure(tmp_path, origin, timeout=None)
    script, worker = _script(
        tmp_path,
        f"""
        from image_downloader.application.supervised_worker import _WorkerSession
        async def stalled_close(self):
            Path({str(marker)!r}).touch()
            time.sleep(60)
        _WorkerSession.close = stalled_close
        """,
    )
    payload = _interrupt(config, origin, script, worker, "SIGTERM", marker.exists)
    _assert_history(config, payload, phase="shutdown")
    assert payload["execution"]["status"] == "success"
    assert all(item["status"] == "success" for item in payload["execution"]["result"]["items"])


def test_signal_interrupts_worker_startup(tmp_path, gallery_server):
    origin, _ = gallery_server
    marker = tmp_path / "starting"
    config = configure(tmp_path, origin, timeout=None)
    script, worker = _script(
        tmp_path,
        f"""
        from image_downloader.application.supervised_worker import _WorkerSession
        original = _WorkerSession.__init__
        def stalled_start(self, *args, **kwargs):
            Path({str(marker)!r}).touch()
            time.sleep(60)
            original(self, *args, **kwargs)
        _WorkerSession.__init__ = stalled_start
        """,
    )
    payload = _interrupt(config, origin, script, worker, "SIGTERM", marker.exists)
    _assert_history(config, payload)
    assert payload["shutdown"]["status"] == "success"


def test_signal_interrupts_direct_image_worker(tmp_path, gallery_server):
    origin, _ = gallery_server
    marker = tmp_path / "image-worker-active"
    config = configure(tmp_path, origin, mode="in_process", timeout=None)
    script, worker = _script(
        tmp_path,
        f"""
        from image_downloader.media import image_processor
        original = image_processor._inspect_image
        def stalled_inspect(*args, **kwargs):
            Path({str(marker)!r}).touch()
            time.sleep(60)
            return original(*args, **kwargs)
        image_processor._inspect_image = stalled_inspect
        """,
    )
    payload = _interrupt(config, origin, script, worker, "SIGTERM", marker.exists, command="download")
    assert payload["execution"]["status"] == "cancelled"
    assert payload["shutdown"]["status"] == "success"


def test_signal_during_history_commit_finishes_and_corrects_record(tmp_path, gallery_server):
    origin, _ = gallery_server
    marker, delivered, release = (tmp_path / name for name in ("saving", "delivered", "release"))
    config = configure(tmp_path, origin, mode="in_process", targets=("a",))
    script, worker = _script(
        tmp_path,
        f"""
        from image_downloader.storage.workflow_history import WorkflowHistoryStore
        from image_downloader._termination import _Termination
        original_save = WorkflowHistoryStore.save
        original_request = _Termination.request
        def save(self, *args, **kwargs):
            Path({str(marker)!r}).touch()
            deadline = time.monotonic() + 25
            while not Path({str(release)!r}).exists():
                assert time.monotonic() < deadline
                time.sleep(.02)
            return original_save(self, *args, **kwargs)
        def request(self, signum):
            original_request(self, signum)
            Path({str(delivered)!r}).touch()
        WorkflowHistoryStore.save = save
        _Termination.request = request
        """,
    )

    def after(process):
        _wait(process, delivered.exists)
        release.touch()

    payload = _interrupt(config, origin, script, worker, "SIGHUP", marker.exists, after=after)
    _assert_history(config, payload)
    assert payload["execution"]["result"]["history_saved"]
    assert payload["execution"]["result"]["items"][0]["status"] == "success"


def test_signal_during_retention_check_corrects_finished_workflow(tmp_path, gallery_server):
    origin, _ = gallery_server
    config = configure(tmp_path, origin, mode="in_process", targets=("a",))
    marker, delivered, release = (tmp_path / name for name in ("retention", "delivered", "release"))
    script, worker = _script(
        tmp_path,
        f"""
        import asyncio
        from image_downloader.commands import workflow
        from image_downloader._termination import _Termination
        original_advisory = workflow.check_workflow_log_retention
        original_request = _Termination.request
        async def advisory(*args, **kwargs):
            Path({str(marker)!r}).touch()
            async with asyncio.timeout(25):
                while not Path({str(release)!r}).exists():
                    await asyncio.sleep(.02)
            return await original_advisory(*args, **kwargs)
        def request(self, signum):
            original_request(self, signum)
            Path({str(delivered)!r}).touch()
        workflow.check_workflow_log_retention = advisory
        _Termination.request = request
        """,
    )

    def after(process):
        _wait(process, delivered.exists)
        release.touch()

    payload = _interrupt(config, origin, script, worker, "SIGTERM", marker.exists, after=after)
    _assert_history(config, payload, phase="shutdown")
    assert payload["execution"]["status"] == "success"


def test_signal_interrupts_retry_wait(tmp_path, gallery_server):
    origin, _ = gallery_server
    config = configure(tmp_path, origin, fault="crash", timeout=None)
    script, worker = _script(tmp_path)

    def ready():
        return any(
            '"event":"retry_wait"' in p.read_text(encoding="utf-8")
            or '"event": "retry_wait"' in p.read_text(encoding="utf-8")
            for p in tmp_path.glob("data/profiles/default/logs/workflow/*.jsonl")
        )

    payload = _interrupt(
        config,
        origin,
        script,
        worker,
        "SIGTERM",
        ready,
        extra_args=("--workflow-retries", "1", "--workflow-retry-delay", "600"),
    )
    _assert_history(config, payload)
    assert all(len(item["attempts"]) == 1 for item in payload["execution"]["result"]["items"])


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_signal_interrupts_terminal_permission_prompt(tmp_path, gallery_server, mode):
    import pty

    origin, _ = gallery_server
    marker = tmp_path / "prompt"
    config = configure(tmp_path, origin, mode=mode, sessions=True, auth_use="ask", timeout=None)
    script, worker = _script(
        tmp_path,
        f"""
        import builtins
        original_input = builtins.input
        def waiting(*args, **kwargs):
            Path({str(marker)!r}).touch()
            return original_input(*args, **kwargs)
        builtins.input = waiting
        """,
    )
    master, slave = pty.openpty()
    try:
        payload = _interrupt(config, origin, script, worker, "SIGHUP", marker.exists, command="download", stdin=slave)
        assert payload["execution"]["status"] == "cancelled"
        assert payload["shutdown"]["status"] == "success"
    finally:
        os.close(master)
        os.close(slave)
