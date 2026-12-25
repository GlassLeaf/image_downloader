from __future__ import annotations

import asyncio
import io
import multiprocessing
import os
import subprocess
import sys
import threading
import time
from functools import partial
from pathlib import Path
from textwrap import dedent

import pytest
from PIL import Image
from support.errors import expect_workflow_error
from support.workflow import FEED, Gallery, attach_transport, compose

from image_downloader import AppConfig, WorkflowCancelledError, WorkflowRequest, WorkflowRetryTimeoutError
from image_downloader.diagnostics import diagnostic_for
from image_downloader.exceptions import ConfigurationError, ImageDecodeError, ImageWorkerError
from image_downloader.media import ImageProcessor, _image_worker
from image_downloader.media._image_worker import run_worker_call


def _png() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(output, "PNG")
    return output.getvalue()


def _hold(started: Path, release: Path | None = None) -> str:
    started.touch()
    deadline = time.monotonic() + 60
    while release is None or not release.exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("test worker was not released")
        time.sleep(0.01)
    return "finished"


async def _wait_marker(path: Path) -> None:
    async with asyncio.timeout(10):
        while not path.exists():
            await asyncio.sleep(0.01)


def _stalled_reader(connection, _handler, *, marker: Path, ready) -> None:
    with connection:
        ready.set()
        _hold(marker)


def _stalled_response(connection, _handler, *, marker: Path, ready) -> None:
    with connection:
        ready.set()
        _image_worker._receive(connection)
        connection.sendall((16 * 1024 * 1024).to_bytes(8, "big"))
        connection.sendall(b"x" * (8 * 1024 * 1024))
        _hold(marker)


def _assert_reaped(pid: int) -> None:
    assert pid not in {child.pid for child in multiprocessing.active_children()}


def test_timeout_clears_worker_and_releases_next_call(tmp_path):
    async def scenario():
        with ImageProcessor(timeout_seconds=5) as processor:
            await run_worker_call(processor.inspect, _png())
            worker = processor._worker_manager._worker
            pid = worker.process.pid
            marker = tmp_path / "timeout"
            active = asyncio.create_task(run_worker_call(processor._submit, _hold, marker))
            await _wait_marker(marker)
            following = asyncio.create_task(run_worker_call(processor.inspect, _png()))
            with pytest.raises(ImageWorkerError, match="timed out") as caught:
                await asyncio.wait_for(active, 12)
            assert diagnostic_for(caught.value).message == "image worker processing timed out"
            assert await asyncio.wait_for(following, 12) == "image/png"
            assert processor._worker_manager._worker is not worker
            _assert_reaped(pid)

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["send", "receive"])
def test_timeout_interrupts_blocked_socket_transfer(monkeypatch, tmp_path, stage):
    marker = tmp_path / stage
    target = _stalled_reader if stage == "send" else _stalled_response
    ready = multiprocessing.get_context("spawn").Event()
    with ImageProcessor(timeout_seconds=5) as processor:
        with monkeypatch.context() as patch:
            patch.setattr(_image_worker, "_worker_main", partial(target, marker=marker, ready=ready))
            manager = processor._worker_manager
            # Isolate the transport timeout from variable process startup time.
            manager._worker = _image_worker._Worker(manager._handler)
        assert ready.wait(30)
        payload = b"x" * (16 * 1024 * 1024) if stage == "send" else _png()
        with pytest.raises(ImageWorkerError, match="timed out"):
            processor.inspect(payload)
        assert marker.exists()
        assert manager._worker is None
        assert processor.inspect(_png()) == "image/png"


def test_cancel_queued_call_does_not_interrupt_active_worker(tmp_path, monkeypatch):
    async def scenario():
        with ImageProcessor() as processor:
            await run_worker_call(processor.inspect, _png())
            manager = processor._worker_manager
            worker = manager._worker
            block, release = tmp_path / "block", tmp_path / "release"
            active = asyncio.create_task(run_worker_call(processor._submit, _hold, block, release))
            await _wait_marker(block)
            waiting = threading.Event()
            wait_for = manager._condition.wait_for

            def observe_wait(predicate, timeout=None):
                if not predicate():
                    waiting.set()
                return wait_for(predicate, timeout)

            monkeypatch.setattr(manager._condition, "wait_for", observe_wait)
            queued = asyncio.create_task(run_worker_call(processor.inspect, _png()))
            try:
                assert await asyncio.to_thread(waiting.wait, 5)
                queued.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(queued, 5)
                assert manager._worker is worker
            finally:
                release.touch()
            assert await asyncio.wait_for(active, 5) == "finished"
            assert processor.inspect(_png()) == "image/png"
            assert manager._worker is worker

    asyncio.run(scenario())


def test_cancel_active_worker_with_unlimited_timeout_and_reuse(tmp_path):
    async def scenario():
        with ImageProcessor() as processor:
            marker = tmp_path / "active"
            task = asyncio.create_task(run_worker_call(processor._submit, _hold, marker))
            await _wait_marker(marker)
            worker = processor._worker_manager._worker
            pid = worker.process.pid
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 10)
            _assert_reaped(pid)
            assert processor._worker_manager._worker is None
            assert await run_worker_call(processor.inspect, _png()) == "image/png"

    asyncio.run(scenario())


def test_cancel_after_result_is_settled_does_not_kill_next_generation(tmp_path):
    async def scenario():
        with ImageProcessor() as processor:
            entered, release_first = threading.Event(), threading.Event()
            marker, release_next = tmp_path / "next", tmp_path / "release-next"

            def first():
                result = processor.inspect(_png())
                entered.set()
                assert release_first.wait(10)
                return result

            completed = asyncio.create_task(run_worker_call(first))
            assert await asyncio.to_thread(entered.wait, 10)
            next_call = asyncio.create_task(run_worker_call(processor._submit, _hold, marker, release_next))
            await _wait_marker(marker)
            worker = processor._worker_manager._worker
            try:
                completed.cancel()
                release_first.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(completed, 5)
                assert processor._worker_manager._worker is worker
            finally:
                release_first.set()
                release_next.touch()
            assert await asyncio.wait_for(next_call, 5) == "finished"

    asyncio.run(scenario())


def test_repeated_cancellation_reaps_each_generation_and_monitor(tmp_path):
    async def scenario():
        with ImageProcessor() as processor:
            manager = processor._worker_manager
            pids = []
            for number in range(5):
                marker = tmp_path / f"iteration-{number}"
                task = asyncio.create_task(run_worker_call(processor._submit, _hold, marker))
                await _wait_marker(marker)
                pids.append(manager._worker.process.pid)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 10)
                _assert_reaped(pids[-1])
                assert manager._worker is None
            assert await run_worker_call(processor.inspect, _png()) == "image/png"
            monitor = manager._monitor
            assert monitor.is_alive()
            pids.append(manager._worker.process.pid)
        assert not monitor.is_alive()
        assert all(pid not in {child.pid for child in multiprocessing.active_children()} for pid in pids)

    asyncio.run(scenario())


def test_large_message_round_trip_preserves_bytes():
    payload = b"example data" * (3 * 1024 * 1024)
    with ImageProcessor() as processor:
        assert processor._submit(bytes, payload) == payload


@pytest.mark.parametrize("value", [0, -1, True, "30", float("inf"), float("nan")])
def test_worker_timeout_rejects_invalid_settings(value):
    with pytest.raises(ValueError):
        AppConfig.model_validate({"media": {"worker_timeout_seconds": value}})
    with pytest.raises(ConfigurationError):
        ImageProcessor(timeout_seconds=value)


def test_worker_timeout_default_and_valid_settings():
    assert AppConfig().media.worker_timeout_seconds is None
    assert AppConfig.model_validate({"media": {"worker_timeout_seconds": 0.5}}).media.worker_timeout_seconds == 0.5


def test_workflow_worker_timeout_continues_and_retries_failed_image(tmp_path, monkeypatch):
    from image_downloader import DownloadHook, DownloadHookPoint

    observed = []

    class ObservedGallery(Gallery):
        def download_hooks(self, context):
            return (
                DownloadHook(DownloadHookPoint.IMAGE_FAILED, notify=True),
                DownloadHook(DownloadHookPoint.AFTER_IMAGE_SAVE, notify=True),
            )

        async def on_download_event(self, event, context):
            observed.append(event)

    async def scenario():
        async with compose(tmp_path, ObservedGallery(), media={"worker_timeout_seconds": 5}) as service:
            await attach_transport(service)
            processor = service.image_processor
            original = processor.inspect
            marker = tmp_path / "timeout-image"
            calls = 0

            def inspect(data, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 1:
                    processor._submit(_hold, marker)
                return original(data, **kwargs)

            monkeypatch.setattr(processor, "inspect", inspect)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retries=1, workflow_retry_delay=0))
            assert marker.exists()
            assert [item.status for item in result.items] == ["success", "success"]
            first, second = result.items
            assert len(first.attempts) == 2 and len(second.attempts) == 1
            assert first.attempts[0].download.failures[0].code == "image_worker_error"
            assert len(observed) == 3
            failed = next(event for event in observed if event.point == DownloadHookPoint.IMAGE_FAILED)
            assert failed.attempt_number == 1
            assert any(
                event.operation_id == failed.operation_id
                and event.attempt_number == 2
                and event.point == DownloadHookPoint.AFTER_IMAGE_SAVE
                for event in observed
            )

    asyncio.run(scenario())


def test_workflow_retry_deadline_interrupts_image_worker(tmp_path, monkeypatch):
    async def scenario():
        async with compose(tmp_path, Gallery()) as service:
            await attach_transport(service)
            processor = service.image_processor
            original = processor.inspect
            marker = tmp_path / "retry-image"
            calls = 0

            def inspect(data, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise ImageDecodeError("first attempt failed")
                if calls == 3:
                    processor._submit(_hold, marker)
                return original(data, **kwargs)

            monkeypatch.setattr(processor, "inspect", inspect)
            with expect_workflow_error(WorkflowRetryTimeoutError) as caught:
                await service.workflow(
                    WorkflowRequest(url=FEED, workflow_retries=1, workflow_retry_delay=0, workflow_retry_timeout=5)
                )
            assert marker.exists()
            assert caught.value.result.timed_out and not caught.value.result.cancelled
            assert any(item.status == "success" for item in caught.value.result.items)
            assert processor._worker_manager._worker is None
            assert processor.inspect(_png()) == "image/png"

    asyncio.run(scenario())


def test_workflow_cancellation_reaps_active_worker_and_keeps_completed_url(tmp_path, monkeypatch):
    async def scenario():
        async with compose(tmp_path, Gallery()) as service:
            await attach_transport(service)
            processor = service.image_processor
            original = processor.inspect
            marker = tmp_path / "second-image"
            calls = 0

            def inspect(data, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    processor._submit(_hold, marker)
                return original(data, **kwargs)

            monkeypatch.setattr(processor, "inspect", inspect)
            task = asyncio.create_task(service.workflow(WorkflowRequest(url=FEED, workflow_retries=0)))
            await _wait_marker(marker)
            pid = processor._worker_manager._worker.process.pid
            task.cancel()
            with pytest.raises(WorkflowCancelledError) as caught:
                await asyncio.wait_for(task, 15)
            assert caught.value.result.items[0].status == "success"
            _assert_reaped(pid)
            monkeypatch.setattr(processor, "inspect", original)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retries=0))
            assert len(result.items) == 1
            assert result.items[0].status == "success"

    asyncio.run(scenario())


def test_cli_sigint_interrupts_active_worker_and_returns_130(tmp_path):
    # Keep SIGINT and the real CLI runner isolated from pytest's signal handlers.
    script = tmp_path / "interrupt_cli.py"
    script.write_text(
        dedent(
            """
            import asyncio
            import json
            import multiprocessing
            import signal
            import sys
            import time
            from pathlib import Path
            from types import SimpleNamespace
            from image_downloader.commands import dispatch, workflow as command
            from support.workflow import FEED, Gallery, attach_transport, compose

            def hold(marker):
                marker.touch()
                time.sleep(60)

            def run(root):
                config = root / "app.yaml"
                config.write_text(json.dumps({
                    "config_version": 2, "config_format": "auth-targets",
                    "site_plugins": {"order": []},
                    "storage": {"data_root": str(root / "data")},
                    "plugins": {"root": str(root / "plugins")},
                }), encoding="utf-8")
                service = compose(root, Gallery())
                processor = service.image_processor
                marker = root / "worker-started"
                original = service.workflow
                def inspect(*args, **kwargs):
                    return processor._submit(hold, marker)
                processor.inspect = inspect

                async def workflow(request):
                    await attach_transport(service)
                    async def interrupt():
                        async with asyncio.timeout(10):
                            while not marker.exists():
                                await asyncio.sleep(0.01)
                        signal.raise_signal(signal.SIGINT)
                    signaler = asyncio.create_task(interrupt())
                    try:
                        return await original(request)
                    finally:
                        if not signaler.done():
                            signaler.cancel()
                        await asyncio.gather(signaler, return_exceptions=True)

                service.workflow = workflow
                command.RuntimeComposer = lambda *a, **kw: SimpleNamespace(compose=lambda: service)
                code = dispatch.main(["workflow", FEED, "--config", str(config), "--workflow-retries", "0", "--json"])
                assert marker.exists()
                assert processor._worker_manager._worker is None
                assert not multiprocessing.active_children()
                return code

            if __name__ == "__main__":
                sys.exit(run(Path(sys.argv[1])))
            """
        ),
        encoding="utf-8",
    )
    repository = Path(__file__).resolve().parents[3]
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join((str(repository / "src"), str(repository / "tests/v3")))}
    result = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 130, (result.stdout, result.stderr)
