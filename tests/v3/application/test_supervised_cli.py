from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from textwrap import dedent

import pytest
from PIL import Image
from support.plugins import install_fixture, make_plugin, trust_fixture

PLUGIN = "com.example.gallery"


@pytest.fixture
def gallery_server():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), "red").save(buffer, "PNG")
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Cookie", "")))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            if self.path == "/a/session":
                self.send_header("Set-Cookie", "session=first; Path=/")
            elif self.path == "/b/session":
                self.send_header("Set-Cookie", "session=unconfirmed; Path=/")
            elif self.path == "/feed/session":
                self.send_header("Set-Cookie", "session=feed; Path=/")
            self.send_header("Content-Length", str(len(buffer.getvalue())))
            self.end_headers()
            self.wfile.write(buffer.getvalue())

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", seen
        finally:
            server.shutdown()
            thread.join()


def configure(
    tmp_path,
    origin,
    *,
    mode="supervised",
    fault="none",
    timeout=2.0,
    sessions=False,
    marker=None,
    images=2,
    targets=("a", "b", "c"),
    transform=False,
    persistence="ephemeral",
    auth_use="allow",
    additional=False,
    feed_session=False,
    login_once=False,
):
    root = tmp_path / "plugins"
    marker = marker or tmp_path / "hang-once"
    source = dedent(f"""
        import asyncio, os, time
        from datetime import UTC, datetime
        from pathlib import Path
        from image_downloader import (BaseAuthFlow, AuthLease, Chapter, DownloadManifest, ImageResource,
                                      RequestSpec, UpdateCandidate, UpdateSnapshot,
                                      AdditionalFileSpec, DownloadHook, DownloadHookPoint)

        ORIGIN = {origin!r}
        FAULT = {fault!r}
        MARKER = Path({str(marker)!r})
        SESSIONS = {sessions!r}
        TARGETS = {targets!r}
        IMAGES = {images!r}
        TRANSFORM = {transform!r}
        ADDITIONAL = {additional!r}
        FEED_SESSION = {feed_session!r}
        LOGIN_ONCE = {login_once!r}

        class Flow(BaseAuthFlow):
            async def initialize(self, context): return AuthLease()
            async def login(self, context):
                await context.requests.execute(RequestSpec(ORIGIN + '/login', method='GET'))
                return AuthLease()

        def stall():
            if MARKER.exists(): return
            MARKER.touch()
            if FAULT == 'crash': os._exit(25)
            if FAULT == 'gil':
                import re
                re.fullmatch(r'(a+)+$', 'a' * 36 + '!')
            if FAULT in ('sync', 'transform', 'cleanup'): time.sleep(60)

        class Entry:
            def validate_config(self, config, app_settings): pass
            def matches(self, url, config, app_settings):
                if FAULT in ('sync', 'gil') and url.endswith('/b'): stall()
                return True
            def auth_flow(self, context): return Flow() if SESSIONS else None
            async def check_updates(self, url, context):
                if LOGIN_ONCE and not context.get_cookies(): await context.auth.request_login('fixture login')
                if FEED_SESSION: await context.requests.execute(RequestSpec(url + '/session'))
                candidates = tuple(UpdateCandidate(ORIGIN + '/' + n, n, '1') for n in TARGETS)
                return UpdateSnapshot(url, candidates, datetime.now(UTC))
            async def inspect(self, url, context):
                self.url = url
                if LOGIN_ONCE and not context.get_cookies(): await context.auth.request_login('fixture login')
                if SESSIONS: await context.requests.execute(RequestSpec(url + '/session'))
                if FAULT == 'error' and url.endswith('/b'): raise RuntimeError('fixture operation failed')
                if FAULT == 'async' and url.endswith('/b') and not MARKER.exists():
                    MARKER.touch()
                    await asyncio.sleep(60)
                if FAULT == 'uncancellable' and url.endswith('/b') and not MARKER.exists():
                    MARKER.touch()
                    while True:
                        try: await asyncio.sleep(60)
                        except asyncio.CancelledError: pass
                return DownloadManifest(url.rsplit('/', 1)[-1], (Chapter(1, 'chapter', images=tuple(
                    ImageResource(url + '/' + str(i) + '.png', index=i) for i in range(1, IMAGES + 1))),))
            async def create_image_request(self, image, context): return RequestSpec(image.url)
            async def recover_image_request(self, image, failed, response, context): return None
            def transform_image(self, artifact, context):
                assert artifact.source_url.startswith(self.url)
                if FAULT in ('transform', 'crash') and '/b/2.png' in artifact.source_url: stall()
                if TRANSFORM:
                    from dataclasses import replace
                    from io import BytesIO
                    from PIL import Image
                    with Image.open(BytesIO(artifact.data)) as image:
                        output = BytesIO()
                        image.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(output, 'PNG')
                    return replace(artifact, data=output.getvalue(), content_type='image/png', extension='.png')
                return artifact
            def download_hooks(self, context):
                return (DownloadHook(DownloadHookPoint.AFTER_IMAGE_SAVE, additional_files=True),) if ADDITIONAL else ()
            async def additional_files(self, hook, context):
                index = hook.image.index
                return (AdditionalFileSpec(f'meta-{{index}}', f'metadata/{{index}}.txt', data=b'metadata'),)
            def cleanup_after_use(self):
                if FAULT == 'cleanup' and getattr(self, 'url', '').endswith('/b'): stall()
        """)
    directory = make_plugin(root, source_override=source)
    trust_fixture(root, directory)
    settings = tmp_path / "plugin-settings"
    settings.mkdir()
    plugin = {"selection": {"origins": [origin]}}
    if sessions:
        plugin["auth"] = {
            "bindings": {
                "main": {
                    "origins": [origin],
                    "access": {"credential_access": "deny", "login": "allow", "auth_use": auth_use},
                    "session": {"persistence": persistence},
                }
            }
        }
    (settings / (PLUGIN + ".yaml")).write_text(json.dumps(plugin), encoding="utf-8")
    path = tmp_path / "app.yaml"
    path.write_text(
        json.dumps(
            {
                "config_version": 2,
                "config_format": "auth-targets",
                "site_plugins": {"order": [PLUGIN]},
                "storage": {"data_root": str(tmp_path / "data")},
                "plugins": {
                    "root": str(root),
                    "execution_mode": mode,
                    "hook_timeout_seconds": timeout if mode == "supervised" else None,
                    "transform_timeout_seconds": timeout if mode == "supervised" else None,
                },
                "download": {"image_concurrency_per_chapter": 1},
                "logging": {"console": {"enabled": False}},
                "network": {"max_attempts": 1},
            }
        ),
        encoding="utf-8",
    )
    return path


def cli(config, origin, *, retries=0, command="workflow", timeout=90, script=None):
    root = Path(__file__).resolve().parents[3]
    args = [
        sys.executable,
        "-m",
        "image_downloader",
        command,
        origin + ("/feed" if command == "workflow" else "/a"),
        "--config",
        str(config),
        "--json",
    ]
    if command == "workflow":
        args.extend(("--workflow-retries", str(retries), "--workflow-retry-delay", "0"))
    if script is not None:
        args[1:3] = [str(script)]
    result = subprocess.run(
        args,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
        capture_output=True,
        encoding="utf-8",
        timeout=timeout,
    )
    try:
        return result, json.loads(result.stdout)
    except json.JSONDecodeError:
        pytest.fail(f"CLI returned invalid JSON: {result.stdout!r} {result.stderr!r}")


@pytest.mark.parametrize("mode", ["in_process", "supervised"])
def test_signed_plugin_normal_workflow(tmp_path, gallery_server, mode):
    origin, seen = gallery_server
    config = configure(tmp_path, origin, mode=mode, timeout=None)
    repository = Path(__file__).resolve().parents[3]
    install_fixture(tmp_path / "plugins", repository / "plugin-sources/resize-processor")
    install_fixture(tmp_path / "plugins", repository / "plugin-sources/artifact-history-processor")
    settings = json.loads(config.read_text())
    settings["image_processors"] = {
        "chain": ["local.image-downloader.resize-processor", "local.image-downloader.artifact-history-processor"]
    }
    config.write_text(json.dumps(settings), encoding="utf-8")
    result, payload = cli(config, origin)
    assert result.returncode == 0, payload
    assert [item["status"] for item in payload["execution"]["result"]["items"]] == ["success"] * 3
    recorded = list((tmp_path / "data").rglob("image-verification/*/index.json"))
    assert len(recorded) == 1
    assert json.loads(recorded[0].read_bytes())["count"] == 6
    records = [json.loads(line) for line in (recorded[0].parent / "000000.jsonl").read_bytes().splitlines()]
    assert len({row["path"] for row in records}) == 6
    assert all(row["sha256"] and row["decoded"] for row in records)
    assert len(seen) == 6


@pytest.mark.parametrize("fault", ["sync", "async", "transform", "crash", "cleanup", "gil", "uncancellable"])
def test_supervised_workflow_recovers_and_preserves_cookie_checkpoint(tmp_path, gallery_server, fault):
    origin, seen = gallery_server
    config = configure(tmp_path, origin, fault=fault, sessions=True)
    result, payload = cli(config, origin)
    assert result.returncode == 5, payload
    items = payload["execution"]["result"]["items"]
    assert [item["status"] for item in items] == ["success", "failed", "success"]
    assert tmp_path.joinpath("hang-once").exists()
    assert ("/c/session", "session=first") in seen


@pytest.mark.parametrize("timing", ["on_exit", "operation_boundary"])
def test_supervised_persists_only_settled_binding(tmp_path, gallery_server, monkeypatch, timing):
    from image_downloader.configuration.runtime_loading import load_runtime_configuration
    from image_downloader.credentials.keyring import MasterKeyStore
    from image_downloader.credentials.vault import CredentialVault
    from image_downloader.storage.auth_sessions import AuthSessionStore

    origin, seen = gallery_server
    config = configure(tmp_path, origin, fault="crash", sessions=True, persistence="persistent")
    settings = json.loads(config.read_text())
    settings["storage"]["auth_session_save_timing"] = timing
    config.write_text(json.dumps(settings), encoding="utf-8")
    keys = tmp_path / "test-keys"
    keys.mkdir()
    script = tmp_path / "cli.py"
    script.write_text(
        dedent(f"""
        import multiprocessing, sys
        from pathlib import Path
        from image_downloader.credentials.keyring import MasterKeyStore
        from image_downloader.bootstrap import main
        KEYS = Path({str(keys)!r})
        def read(self, vault, key):
            path = KEYS / (vault + '-' + key)
            return path.read_bytes() if path.exists() else None
        MasterKeyStore.get = read
        MasterKeyStore.create = lambda self, vault, key, value: (KEYS / (vault + '-' + key)).write_bytes(value)
        MasterKeyStore.delete = lambda self, vault, key: (KEYS / (vault + '-' + key)).unlink(missing_ok=True)
        if __name__ == '__main__':
            code = main(sys.argv[1:])
            assert not multiprocessing.active_children()
            sys.exit(code)
        """),
        encoding="utf-8",
    )
    result, payload = cli(config, origin, script=script)
    assert result.returncode == 5, payload
    assert ("/c/session", "session=first") in seen
    monkeypatch.setattr(MasterKeyStore, "get", lambda self, vault, key: (keys / (vault + "-" + key)).read_bytes())
    runtime = load_runtime_configuration(config)
    binding = runtime.binding_for(PLUGIN, origin + "/c")
    store = AuthSessionStore(CredentialVault.from_config(runtime.config).profile(runtime.selected_profile))
    cookies = store.load(binding.session_id(runtime.selected_profile, PLUGIN))
    assert {cookie.name: cookie.value for cookie in cookies} == {"session": "first"}


def test_supervised_approval_survives_worker_replacement(tmp_path, gallery_server, monkeypatch):
    import asyncio

    from image_downloader.application import supervised
    from image_downloader.application.requests import WorkflowRequest
    from image_downloader.configuration.runtime_loading import load_runtime_configuration

    origin, _ = gallery_server
    config = configure(tmp_path, origin, fault="crash", sessions=True, auth_use="ask")
    decisions = []

    async def approve(request):
        decisions.append(request)
        return True

    monkeypatch.setattr(supervised, "console_permission_approver", approve)

    async def run():
        service = supervised.SupervisedService(
            load_runtime_configuration(config),
            plugin_root=tmp_path / "plugins",
            output_root=None,
            plugin_verification_override=None,
            json_output=True,
        )
        try:
            result = await service.workflow(WorkflowRequest(url=origin + "/feed", workflow_retries=0))
            assert [item.status for item in result.items] == ["success", "failed", "success"]
        finally:
            await service.close()

    asyncio.run(run())
    assert len(decisions) == 1


def test_supervised_retry_retains_confirmed_image(tmp_path, gallery_server):
    origin, seen = gallery_server
    config = configure(tmp_path, origin, fault="transform", additional=True)
    result, payload = cli(config, origin, retries=1)
    assert result.returncode == 0, payload
    items = payload["execution"]["result"]["items"]
    assert [item["status"] for item in items] == ["success"] * 3
    assert sum(path == "/b/1.png" for path, _ in seen) == 1
    assert sum(path == "/b/2.png" for path, _ in seen) == 2
    assert any(item["file_id"] == "meta-1" for item in items[1]["download"]["additional_files"])


def test_supervised_unacknowledged_save_uses_existing_policy(tmp_path, gallery_server):
    origin, seen = gallery_server
    config = configure(tmp_path, origin)
    settings = json.loads(config.read_text())
    settings["output"] = {"existing_file": "rename"}
    config.write_text(json.dumps(settings), encoding="utf-8")
    marker = tmp_path / "unacknowledged"
    script = tmp_path / "cli.py"
    script.write_text(
        dedent(f"""
        import os, sys
        from pathlib import Path
        from image_downloader.application.workflow_retry import ImageLedger
        from image_downloader.bootstrap import main
        marker = Path({str(marker)!r})
        original = ImageLedger._changed
        def changed(self, name, *args):
            if self.on_change and name == 'record' and '/b/1.png' in args[-1].image.url and not marker.exists():
                marker.touch()
                os._exit(26)
            return original(self, name, *args)
        ImageLedger._changed = changed
        if __name__ == '__main__':
            sys.exit(main(sys.argv[1:]))
        """),
        encoding="utf-8",
    )
    result, payload = cli(config, origin, retries=1, script=script)
    assert result.returncode == 0, payload
    assert marker.exists()
    assert sum(path == "/b/1.png" for path, _ in seen) == 2
    files = list((tmp_path / "data/profiles/default/downloads").rglob("*.png"))
    assert len(files) == 7


def test_supervised_standalone_download(tmp_path, gallery_server):
    origin, _ = gallery_server
    config = configure(tmp_path, origin, timeout=None)
    result, payload = cli(config, origin, command="download")
    assert result.returncode == 0, payload
    run_id = payload["execution"]["result"]["artifact_run_id"]
    [index] = (tmp_path / "data").rglob(f"image-verification/{run_id}/index.json")
    assert json.loads(index.read_bytes())["count"] > 0


@pytest.mark.parametrize("force_selector", [False, True] if sys.platform == "win32" else [False])
def test_supervised_sigint_reaps_worker_and_keeps_confirmed_url(tmp_path, gallery_server, force_selector):
    origin, _ = gallery_server
    marker = tmp_path / "active-transform"
    config = configure(tmp_path, origin, fault="transform", timeout=None, marker=marker)
    script = tmp_path / "interrupt.py"
    script.write_text(
        dedent(f"""
        import asyncio, multiprocessing, signal, sys
        from pathlib import Path
        from image_downloader.application.supervised import SupervisedService
        from image_downloader.bootstrap import main
        original = SupervisedService.workflow
        marker = Path({str(marker)!r})
        async def workflow(self, request):
            async def interrupt():
                async with asyncio.timeout(25):
                    while not marker.exists(): await asyncio.sleep(.02)
                signal.raise_signal(signal.SIGINT)
            task = asyncio.create_task(interrupt())
            try: return await original(self, request)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if __name__ == '__main__':
            if {force_selector!r}:
                def run(coro):
                    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                        return runner.run(coro)
                asyncio.run = run
            SupervisedService.workflow = workflow
            code = main(sys.argv[1:])
            assert not multiprocessing.active_children()
            sys.exit(code)
        """),
        encoding="utf-8",
    )
    result, payload = cli(config, origin, script=script)
    assert result.returncode == 130, payload
    assert marker.exists()
    items = payload["execution"]["result"]["items"]
    assert [item["status"] for item in items] == ["success", "unprocessed", "unprocessed"]


@pytest.mark.parametrize("force_selector", [False, True] if sys.platform == "win32" else [False])
def test_supervised_sigint_during_close_reaps_worker(tmp_path, gallery_server, force_selector):
    origin, _ = gallery_server
    config = configure(tmp_path, origin, timeout=None)
    marker = tmp_path / "closing-worker"
    script = tmp_path / "interrupt_close.py"
    script.write_text(
        dedent(f"""
        import asyncio, multiprocessing, signal, sys, time
        from pathlib import Path
        from image_downloader.application.supervised import SupervisedService
        from image_downloader.application.supervised_worker import _WorkerSession
        from image_downloader.bootstrap import main
        original = SupervisedService.close
        marker = Path({str(marker)!r})
        async def stalled_close(self):
            marker.touch()
            time.sleep(60)
        _WorkerSession.close = stalled_close
        async def close(self):
            async def interrupt():
                async with asyncio.timeout(25):
                    while not marker.exists(): await asyncio.sleep(.02)
                signal.raise_signal(signal.SIGINT)
            task = asyncio.create_task(interrupt())
            try: return await original(self)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if __name__ == '__main__':
            if {force_selector!r}:
                def run(coro):
                    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                        return runner.run(coro)
                asyncio.run = run
            SupervisedService.close = close
            code = main(sys.argv[1:])
            assert not multiprocessing.active_children()
            sys.exit(code)
        """),
        encoding="utf-8",
    )
    result, payload = cli(config, origin, script=script, timeout=40)
    assert result.returncode == 130, payload
    assert marker.exists()
    assert payload["shutdown"]["status"] == "cancelled"
    items = payload["execution"]["result"]["items"]
    assert [item["status"] for item in items] == ["success"] * 3
