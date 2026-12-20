"""Real CLI operation checkpoints, including abrupt termination and concurrent writers."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from textwrap import dedent

import pytest
from test_supervised_cli import PLUGIN, configure
from test_supervised_cli import gallery_server as gallery_server

from image_downloader.configuration.runtime_loading import load_runtime_configuration
from image_downloader.credentials.keyring import MasterKeyStore
from image_downloader.credentials.vault import CredentialVault
from image_downloader.storage.auth_sessions import AuthSessionStore


def _configure_timing(config, timing):
    value = json.loads(config.read_text())
    value["storage"]["auth_session_save_timing"] = timing
    config.write_text(json.dumps(value), encoding="utf-8")


def _script(tmp_path, name, extra=""):
    keys = tmp_path / "keys"
    keys.mkdir(exist_ok=True)
    worker = tmp_path / (name + "-worker.pid")
    script = tmp_path / (name + ".py")
    script.write_text(
        dedent(f"""
        import os, sys, time
        from pathlib import Path
        from image_downloader.bootstrap import main
        from image_downloader.application.supervised_process import ExecutionGeneration
        from image_downloader.credentials.keyring import MasterKeyStore
        KEYS = Path({str(keys)!r})
        def read(self, vault, key):
            path = KEYS / (vault + '-' + key)
            return path.read_bytes() if path.exists() else None
        MasterKeyStore.get = read
        MasterKeyStore.create = lambda self, vault, key, value: (KEYS / (vault + '-' + key)).write_bytes(value)
        MasterKeyStore.delete = lambda self, vault, key: (KEYS / (vault + '-' + key)).unlink(missing_ok=True)
        """)
        + dedent(extra)
        + dedent(f"""
        if __name__ == '__main__':
            if sys.platform != 'win32':
                import signal
                for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                    signal.signal(number, signal.SIG_DFL)
            original_generation_init = ExecutionGeneration.__init__
            def init(self, *args, **kwargs):
                original_generation_init(self, *args, **kwargs)
                Path({str(worker)!r}).write_text(str(self.process.pid))
            ExecutionGeneration.__init__ = init
            sys.exit(main(sys.argv[1:]))
        """),
        encoding="utf-8",
    )
    return script, worker


@contextmanager
def _launch(config, url, command, script, worker, *args):
    root = Path(__file__).resolve().parents[3]
    words = [sys.executable, str(script), command, url, "--config", str(config), "--json", *args]
    if command == "workflow" and "--dry-run" not in args:
        words.extend(("--workflow-retries", "0"))
    stdout, stderr = script.with_suffix(".out"), script.with_suffix(".err")
    with stdout.open("wb") as out, stderr.open("wb") as err:
        with subprocess.Popen(
            words,
            env={**os.environ, "PYTHONPATH": str(root / "src")},
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=sys.platform != "win32",
        ) as process:
            try:
                yield process
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=20)
                if sys.platform != "win32" and process.returncode < 0:
                    groups = [process.pid]
                    if worker.exists():
                        groups.append(int(worker.read_text()))
                    for group in groups:
                        try:
                            os.killpg(group, signal.SIGKILL)
                        except ProcessLookupError:
                            pass


def _wait(process, marker):
    deadline = time.monotonic() + 120
    while not marker.exists():
        assert process.poll() is None, f"CLI exited before {marker.name}"
        assert time.monotonic() < deadline, f"CLI did not reach {marker.name}"
        time.sleep(0.02)


def _stored(config, origin, monkeypatch):
    keys = config.parent / "keys"

    def get(self, vault, key):
        path = keys / (vault + "-" + key)
        return path.read_bytes() if path.exists() else None

    monkeypatch.setattr(MasterKeyStore, "get", get)
    runtime = load_runtime_configuration(config)
    binding = runtime.binding_for(PLUGIN, origin + "/a")
    store = AuthSessionStore(CredentialVault.from_config(runtime.config).profile(runtime.selected_profile))
    return {cookie.name: cookie.value for cookie in store.load(binding.session_id(runtime.selected_profile, PLUGIN))}


def _pause_close(marker):
    return f"""
        if __name__ == '__main__':
            from image_downloader.application.service import DownloadService
            from image_downloader.application.supervised import SupervisedService
            async def close(self):
                Path({str(marker)!r}).touch()
                time.sleep(60)
            DownloadService.close = SupervisedService.close = close
        """


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
@pytest.mark.parametrize("timing", ["on_exit", "operation_boundary"])
def test_killed_workflow_keeps_only_the_saved_boundary(tmp_path, gallery_server, monkeypatch, mode, timing):
    origin, seen = gallery_server
    marker = tmp_path / "in-flight"
    config = configure(
        tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None, fault="async", marker=marker
    )
    _configure_timing(config, timing)
    script, worker = _script(tmp_path, "workflow")
    with _launch(config, origin + "/feed", "workflow", script, worker) as process:
        _wait(process, marker)
        process.kill()
        process.wait(timeout=20)
    expected = {"session": "first"} if timing == "operation_boundary" else {}
    assert _stored(config, origin, monkeypatch) == expected

    # A new ordinary CLI loads the durable state rather than the interrupted
    # operation's last cookie update.
    restart, restart_worker = _script(tmp_path, "restart")
    with _launch(config, origin + "/c", "download", restart, restart_worker) as process:
        assert process.wait(timeout=120) == 0, restart.with_suffix(".err").read_text()
    assert ("/c/session", "session=first" if expected else "") in seen


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_feed_check_is_a_durable_operation_boundary(tmp_path, gallery_server, monkeypatch, mode):
    origin, _ = gallery_server
    marker = tmp_path / "in-flight"
    config = configure(
        tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None,
        fault="async", marker=marker, targets=("b",), feed_session=True,
    )
    _configure_timing(config, "operation_boundary")
    script, worker = _script(tmp_path, "feed")
    with _launch(config, origin + "/feed", "workflow", script, worker) as process:
        _wait(process, marker)
        process.kill()
        process.wait(timeout=20)
    assert _stored(config, origin, monkeypatch) == {"session": "feed"}


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
@pytest.mark.parametrize("persistence, fault, expected", [
    ("persistent", "none", {"session": "first"}),
    ("persistent", "error", {"session": "unconfirmed"}),
    ("ephemeral", "none", {}),
])
def test_standalone_download_saves_before_shutdown(
    tmp_path, gallery_server, monkeypatch, mode, persistence, fault, expected
):
    origin, _ = gallery_server
    marker = tmp_path / "closing"
    config = configure(tmp_path, origin, mode=mode, sessions=True, persistence=persistence, timeout=None, fault=fault)
    _configure_timing(config, "operation_boundary")
    script, worker = _script(tmp_path, "standalone", _pause_close(marker))
    target = "/b" if fault == "error" else "/a"
    with _launch(config, origin + target, "download", script, worker) as process:
        _wait(process, marker)
        process.kill()
        process.wait(timeout=20)
    assert _stored(config, origin, monkeypatch) == expected


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_concurrent_cli_write_survives_unchanged_next_boundary(tmp_path, gallery_server, monkeypatch, mode):
    origin, _ = gallery_server
    config = configure(
        tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None, targets=("a", "c")
    )
    _configure_timing(config, "operation_boundary")
    marker, release = tmp_path / "saved", tmp_path / "release"
    path = tmp_path / "data/profiles/default/cookie/auth-sessions.enc"
    first, first_worker = _script(tmp_path, "first", f"""
        if __name__ == '__main__':
            from image_downloader.application.session_persistence import SessionPersistence
            original = SessionPersistence.persist
            def persist(self, sessions):
                original(self, sessions)
                if Path({str(path)!r}).exists() and not Path({str(marker)!r}).exists():
                    Path({str(marker)!r}).touch()
                    deadline = time.monotonic() + 120
                    while not Path({str(release)!r}).exists():
                        assert time.monotonic() < deadline
                        time.sleep(.02)
            SessionPersistence.persist = persist
        """)
    second, second_worker = _script(tmp_path, "second")
    with _launch(config, origin + "/feed", "workflow", first, first_worker) as first_process:
        _wait(first_process, marker)
        assert _stored(config, origin, monkeypatch) == {"session": "first"}
        with _launch(config, origin + "/b", "download", second, second_worker) as second_process:
            assert second_process.wait(timeout=120) == 0, second.with_suffix(".err").read_text()
        release.touch()
        assert first_process.wait(timeout=120) == 0, first.with_suffix(".err").read_text()
    assert _stored(config, origin, monkeypatch) == {"session": "unconfirmed"}


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
@pytest.mark.parametrize("persistent_failure", [False, True])
def test_checkpoint_failure_warns_and_retries_on_later_boundary(
    tmp_path, gallery_server, monkeypatch, mode, persistent_failure
):
    origin, _ = gallery_server
    config = configure(
        tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None, targets=("a", "c")
    )
    _configure_timing(config, "operation_boundary")
    marker, retried = tmp_path / "failed", tmp_path / "retried"
    script, worker = _script(tmp_path, "retry", f"""
        if __name__ == '__main__':
            from image_downloader.storage.auth_sessions import AuthSessionStore
            original = AuthSessionStore.persist_delta
            def persist(self, key, baseline, jar, **kwargs):
                if len(jar) and ({persistent_failure!r} or not Path({str(marker)!r}).exists()):
                    Path({str(marker)!r}).touch()
                    raise OSError('test secret-canary storage failure')
                result = original(self, key, baseline, jar, **kwargs)
                if len(jar): Path({str(retried)!r}).touch()
                return result
            AuthSessionStore.persist_delta = persist
            if not {persistent_failure!r}:
                from image_downloader.application.service import DownloadService
                from image_downloader.application.supervised import SupervisedService
                original_close = {'SupervisedService' if mode == 'supervised' else 'DownloadService'}.close
                async def close(self):
                    assert Path({str(retried)!r}).exists()
                    await original_close(self)
                {'SupervisedService' if mode == 'supervised' else 'DownloadService'}.close = close
        """)
    with _launch(config, origin + "/feed", "workflow", script, worker) as process:
        assert process.wait(timeout=120) == (1 if persistent_failure else 0), script.with_suffix(".err").read_text()
    assert marker.exists()
    stdout, stderr = script.with_suffix(".out").read_text(), script.with_suffix(".err").read_text()
    assert "authentication session checkpoint failed" in stdout + stderr
    assert "secret-canary" not in stdout + stderr
    payload = json.loads(stdout)
    assert payload["execution"]["status"] == "success"
    assert payload["shutdown"]["status"] == ("failed" if persistent_failure else "success")
    assert _stored(config, origin, monkeypatch) == ({} if persistent_failure else {"session": "first"})


def test_setting_is_strict_and_defaults_to_exit(tmp_path):
    from image_downloader.exceptions import ConfigurationError

    assert load_runtime_configuration(None, source="defaults").config.storage.auth_session_save_timing == "on_exit"
    config = configure(tmp_path, "https://example.test")
    _configure_timing(config, "operation_boundary")
    assert load_runtime_configuration(config).config.storage.auth_session_save_timing == "operation_boundary"
    _configure_timing(config, "unknown")
    with pytest.raises(ConfigurationError):
        load_runtime_configuration(config)


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_killed_during_second_publication_preserves_previous_session(tmp_path, gallery_server, monkeypatch, mode):
    origin, _ = gallery_server
    config = configure(
        tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None, targets=("a", "b")
    )
    _configure_timing(config, "operation_boundary")
    marker = tmp_path / "before-replace"
    script, worker = _script(tmp_path, "replace", f"""
        if __name__ == '__main__':
            original = os.replace
            def replace(source, target, *args, **kwargs):
                path = Path(target)
                if path.name == 'auth-sessions.enc' and path.exists():
                    Path({str(marker)!r}).touch()
                    time.sleep(120)
                return original(source, target, *args, **kwargs)
            os.replace = replace
        """)
    with _launch(config, origin + "/feed", "workflow", script, worker) as process:
        _wait(process, marker)
        process.kill()
        process.wait(timeout=20)
    assert _stored(config, origin, monkeypatch) == {"session": "first"}


@pytest.mark.parametrize("fail", [False, True])
def test_checkpoint_finishes_started_save_before_cancellation(fail, capsys):
    from image_downloader.application.session_persistence import persist_checkpoint

    started, release, finished = threading.Event(), threading.Event(), threading.Event()

    def save():
        started.set()
        assert release.wait(15)
        finished.set()
        if fail:
            raise OSError("secret-canary")

    async def run():
        task = asyncio.create_task(persist_checkpoint(save))
        assert await asyncio.to_thread(started.wait, 15)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert finished.is_set()

    asyncio.run(run())
    assert "secret-canary" not in capsys.readouterr().err


def test_library_keeps_exit_only_and_inspect_discards_session_changes(tmp_path, gallery_server, monkeypatch):
    from support.vault import MemoryKeys

    from image_downloader import DownloadRequest, InspectRequest, compose_runtime

    keys = MemoryKeys()
    monkeypatch.setattr(MasterKeyStore, "get", lambda self, vault, key: keys.get(vault, key))
    monkeypatch.setattr(MasterKeyStore, "create", lambda self, vault, key, value: keys.create(vault, key, value))
    monkeypatch.setattr(MasterKeyStore, "delete", lambda self, vault, key: keys.delete(vault, key))
    origin, _ = gallery_server
    config = configure(tmp_path, origin, mode="in_process", sessions=True, persistence="persistent", timeout=None)
    _configure_timing(config, "operation_boundary")
    runtime = load_runtime_configuration(config)
    binding = runtime.binding_for(PLUGIN, origin + "/a")
    session_id = binding.session_id(runtime.selected_profile, PLUGIN)

    async def run():
        service = compose_runtime(runtime)
        store = service._operations.auth_sessions
        try:
            await service.inspect(InspectRequest(url=origin + "/b"))
            await service.download(DownloadRequest(url=origin + "/a"))
            assert not list(store.load(session_id))
        finally:
            await service.close()
        assert [cookie.value for cookie in store.load(session_id)] == ["first"]

    asyncio.run(run())


@pytest.mark.parametrize("command, args", [("workflow", ("--dry-run",)), ("download", ("--refresh-update-snapshot",))])
def test_other_cli_operations_do_not_checkpoint(tmp_path, gallery_server, monkeypatch, command, args):
    origin, _ = gallery_server
    config = configure(
        tmp_path, origin, mode="in_process", sessions=True, persistence="persistent", timeout=None, feed_session=True
    )
    _configure_timing(config, "operation_boundary")
    marker = tmp_path / "closing"
    script, worker = _script(tmp_path, "other", _pause_close(marker))
    with _launch(config, origin + "/feed", command, script, worker, *args) as process:
        _wait(process, marker)
        process.kill()
        process.wait(timeout=20)
    assert not _stored(config, origin, monkeypatch)


@pytest.mark.skipif(sys.platform == "win32", reason="requires POSIX process signals")
@pytest.mark.parametrize("mode", ["in_process", "supervised"])
@pytest.mark.parametrize("signame", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_signal_during_checkpoint_settles_storage_and_preserves_code(
    tmp_path, gallery_server, monkeypatch, mode, signame
):
    origin, _ = gallery_server
    config = configure(tmp_path, origin, mode=mode, sessions=True, persistence="persistent", timeout=None)
    _configure_timing(config, "operation_boundary")
    marker, delivered, release = (tmp_path / name for name in ("saving", "delivered", "release"))
    script, worker = _script(tmp_path, "cancel", f"""
        if __name__ == '__main__':
            from image_downloader._termination import _Termination
            from image_downloader.storage.auth_sessions import AuthSessionStore
            original_persist, original_request = AuthSessionStore.persist_delta, _Termination.request
            def persist(self, key, baseline, jar, **kwargs):
                if len(jar) and not Path({str(marker)!r}).exists():
                    Path({str(marker)!r}).touch()
                    deadline = time.monotonic() + 120
                    while not Path({str(release)!r}).exists():
                        assert time.monotonic() < deadline
                        time.sleep(.02)
                return original_persist(self, key, baseline, jar, **kwargs)
            def request(self, number):
                original_request(self, number)
                Path({str(delivered)!r}).touch()
            AuthSessionStore.persist_delta = persist
            _Termination.request = request
        """)
    number = getattr(signal, signame)
    with _launch(config, origin + "/a", "download", script, worker) as process:
        _wait(process, marker)
        os.kill(process.pid, number)
        _wait(process, delivered)
        release.touch()
        assert process.wait(timeout=120) == 128 + number, script.with_suffix(".err").read_text()
    payload = json.loads(script.with_suffix(".out").read_text(encoding="utf-8"))
    assert payload["exit_code"] == 128 + number and payload["shutdown"]["status"] == "success"
    assert _stored(config, origin, monkeypatch) == {"session": "first"}
