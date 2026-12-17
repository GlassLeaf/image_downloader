from __future__ import annotations

import asyncio
import io
import threading
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from PIL import Image
from support.errors import expect_workflow_error
from support.synchronization import managed_task, wait_until_started
from support.workflow import FEED, A, B, Gallery, compose
from support.workflow_retry import RetryGallery, manifest, transport

from image_downloader import (
    AuthenticationError,
    AuthMode,
    Chapter,
    ConfigurationError,
    DownloadManifest,
    DownloadRequest,
    ImageDecodeError,
    ImageResource,
    ImageSaveOptions,
    InterProcessLockError,
    PluginError,
    RequestSpec,
    StorageError,
    StorageSafetyError,
    UpdateCandidate,
    WorkflowRequest,
    WorkflowRetryTimeoutError,
)
from image_downloader.application.concurrency import bounded
from image_downloader.application.workflow_retry import ImageLedger, retryable
from image_downloader.commands.workflow import _status, workflow_payload
from image_downloader.config import Notification
from image_downloader.models import ImageOutcome, ImageOutcomeKind
from image_downloader.observability.events import EventName
from image_downloader.output.output_allocator import OutputAllocation
from image_downloader.privacy.url_safety import MAX_DIAGNOSTIC_TEXT, OMITTED_DIAGNOSTIC_TEXT
from image_downloader.storage.workflow import WorkflowState


def test_large_image_download_uses_the_original_locator_when_diagnostics_omit_it(tmp_path):
    locator = "gallery-page:" + "ordinary-label-" * MAX_DIAGNOSTIC_TEXT
    size = (2400, 1600)
    encoded = io.BytesIO()
    Image.new("RGB", size, "blue").save(encoded, "PNG", compress_level=0)

    class GalleryWithOpaqueLocator(Gallery):
        async def inspect(self, url, context):
            return manifest(ImageResource(locator, index=1))

        async def create_image_request(self, image, context):
            assert image.url == locator
            return RequestSpec("https://example.test/assets/large.png", auth=AuthMode.NONE)

    async def scenario():
        async with compose(tmp_path, GalleryWithOpaqueLocator()) as service:
            await service.gateway.client.aclose()
            service.gateway.client = httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(
                        200, content=encoded.getvalue(), headers={"content-type": "image/png"}
                    )
                )
            )
            result = await service.download(DownloadRequest(url=A.url))
        assert len(result.saved_files) == 1 and not result.failures
        path = Path(result.saved_files[0])
        with Image.open(path) as saved:
            assert saved.size == size
        log = (path.parent / "log.log").read_text(encoding="utf-8")
        assert "download: locator:" + OMITTED_DIAGNOSTIC_TEXT in log
        assert locator not in log

    asyncio.run(scenario())


@pytest.mark.parametrize("scope", ["all", "updated"])
@pytest.mark.parametrize("policy", ["overwrite", "skip", "rename", "error"])
def test_retry_keeps_successful_images_and_recovers(tmp_path, scope, policy):
    async def scenario():
        gallery = RetryGallery()
        async with compose(tmp_path, gallery, network={"max_attempts": 1}, existing_file=policy) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, download_scope=scope, workflow_retry_delay=0))
            assert result.items[0].status == "success"
            assert _status(result) == 0
            assert gallery.requested == [(1, A.url + "/good.png"), (1, A.url + "/bad.png"), (2, A.url + "/bad.png")]
            assert [a.status for a in result.items[0].attempts] == ["partial", "success"]
            assert [i.retained for i in result.items[0].attempts[1].images] == [True, False]
            assert (await service.workflow(WorkflowRequest(url=FEED))).items == ()

    asyncio.run(scenario())


@pytest.mark.parametrize("error", [AuthenticationError(), PluginError(), ImageDecodeError()])
def test_retry_operation_failures(tmp_path, error):
    async def scenario():
        gallery = RetryGallery()
        gallery.failure = error
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert [a.status for a in result.items[0].attempts] == ["failed", "success"]
            assert gallery.checks == 2

    asyncio.run(scenario())


def test_retry_limits_zero_and_multiple_rounds(tmp_path):
    async def scenario():
        for retries in (0, 2):
            gallery = RetryGallery()
            (tmp_path / str(retries)).mkdir()
            async with compose(tmp_path / str(retries), gallery, network={"max_attempts": 1}) as service:
                await transport(service, gallery, permanent=True)
                result = await service.workflow(
                    WorkflowRequest(url=FEED, workflow_retries=retries, workflow_retry_delay=0)
                )
                assert len(result.rounds) == retries + 1
                assert result.items[0].status == "partial"
                assert _status(result) == 5
                assert Counter(url for _, url in gallery.requested)[A.url + "/good.png"] == 1

    asyncio.run(scenario())


def test_retry_refreshes_feed_and_changed_images(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        original = manifest()
        gallery.manifests[2, A.url] = manifest(
            replace(original.chapters[0].images[0], metadata={"revision": "2"}),
            original.chapters[0].images[1],
            ImageResource(A.url + "/new.png", index=3),
        )
        original_check = gallery.check_updates

        async def check(url, context):
            gallery.candidates = (A,) if gallery.checks == 0 else (UpdateCandidate(A.url, "a", "2"), B)
            return await original_check(url, context)

        gallery.check_updates = check
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert result.rounds[1].selected_urls == (A.url, B.url)
            assert all(item.status == "success" for item in result.items)
            assert (2, A.url + "/good.png") in gallery.requested
            assert (2, A.url + "/new.png") in gallery.requested

    asyncio.run(scenario())


def test_retry_removes_failed_url_without_download(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        original_check = gallery.check_updates

        async def check(url, context):
            if gallery.checks:
                gallery.candidates = ()
            return await original_check(url, context)

        gallery.check_updates = check
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert result.items[0].status == "removed"
            assert result.rounds[1].removed_urls == (A.url,)
            assert _status(result) == 0
            assert gallery.seen == [A.url]
            state = WorkflowState(service.state.filesystem)._read()
            assert not next(iter(next(iter(state["sources"].values())).values()))["records"]

    asyncio.run(scenario())


@pytest.mark.parametrize("phase", ["wait", "check", "download"])
def test_retry_deadline_keeps_results_and_is_not_user_cancellation(tmp_path, phase):
    async def scenario():
        gallery = RetryGallery()
        original_check, original_inspect = gallery.check_updates, gallery.inspect

        async def check(url, context):
            if gallery.checks and phase == "check":
                await asyncio.Event().wait()
            return await original_check(url, context)

        async def inspect(url, context):
            if gallery.checks > 1 and phase == "download":
                await asyncio.Event().wait()
            return await original_inspect(url, context)

        gallery.check_updates, gallery.inspect = check, inspect
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            with expect_workflow_error(WorkflowRetryTimeoutError) as caught:
                await service.workflow(
                    WorkflowRequest(
                        url=FEED, workflow_retry_delay=600 if phase == "wait" else 0, workflow_retry_timeout=0.03
                    )
                )
            result = caught.value.result
            assert result.timed_out and not result.cancelled
            assert result.stop_error.code == "workflow_retry_timeout"
            assert _status(result) == 5
            assert len(result.items[0].download.saved_files) == 1
            assert result.rounds[-1].error.code == "workflow_retry_timeout"
            assert workflow_payload(result, tmp_path)["timed_out"] is True

    asyncio.run(scenario())


def test_ledger_matches_identity_and_ignores_manifest_revision():
    ledger = ImageLedger(A.url)
    old = manifest()
    ledger.begin(old, "plugin")
    for ip, image in enumerate(old.chapters[0].images):
        ledger.record(0, ip, ImageOutcome(image, ImageOutcomeKind.SAVED, "saved.png"))
    ledger.begin(replace(old, revision="new"), "plugin")
    assert len(ledger.retained) == 2
    ledger.begin(manifest(*reversed(old.chapters[0].images)), "plugin")
    assert len(ledger.retained) == 2
    ledger.begin(manifest(*old.chapters[0].images, old.chapters[0].images[0]), "plugin")
    assert ledger.retained == {(0, 1)}
    ledger.begin(old, "different-plugin")
    assert not ledger.retained


@pytest.mark.parametrize(
    "code,status,expected",
    [
        ("authentication_error", None, True),
        ("secret_not_found", None, False),
        ("plugin_error", None, True),
        ("unsupported_site_feature", None, False),
        ("image_decode_error", None, True),
        ("image_dimension_limit_error", None, False),
        ("http_status_error", 404, False),
        ("http_status_error", 403, True),
        ("http_status_error", 408, True),
        ("http_status_error", 503, True),
        ("storage_error", None, False),
        ("existing_file_conflict", None, False),
        ("redirect_policy_error", None, False),
        ("unexpected_runtime_error", None, False),
    ],
)
def test_retry_classification(code, status, expected):
    assert retryable(code, status) is expected


@pytest.mark.parametrize(
    "kwargs",
    [
        {"workflow_retries": -1},
        {"workflow_retries": True},
        {"workflow_retries": 1.5},
        {"workflow_retry_delay": float("nan")},
        {"workflow_retry_delay": -1},
        {"workflow_retry_timeout": float("inf")},
        {"workflow_retry_timeout": 0},
    ],
)
def test_retry_api_validates_before_start(tmp_path, kwargs):
    async def scenario():
        gallery = RetryGallery()
        async with compose(tmp_path, gallery) as service:
            with pytest.raises(ValueError):
                await service.workflow(WorkflowRequest(url=FEED, **kwargs))
            assert not gallery.checks

    asyncio.run(scenario())


def test_cleanup_retry_preserves_saved_images(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))

        def cleanup():
            if gallery.seen and gallery.checks == 1:
                raise RuntimeError("cleanup failed")

        gallery.cleanup_after_use = cleanup
        async with compose(tmp_path, gallery) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert result.items[0].status == "success"
            assert gallery.requested == [(1, A.url + "/good.png")]
            assert result.items[0].attempts[1].images[0].retained

    asyncio.run(scenario())


def test_fail_fast_keeps_concurrent_success_and_retries_unprocessed_images(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(
            ImageResource(A.url + "/good.png", index=1),
            ImageResource(A.url + "/bad.png", index=2),
            ImageResource(A.url + "/third.png", index=3),
        )
        async with compose(
            tmp_path,
            gallery,
            network={"max_attempts": 1},
            download={
                "continue_on_image_error": False,
                "image_concurrency_per_chapter": 2,
            },
        ) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            first = result.items[0].attempts[0]
            assert len(first.download.saved_files) == 1
            assert first.images[2].status == "unprocessed"
            assert gallery.requested.count((1, A.url + "/good.png")) == 1
            assert (2, A.url + "/good.png") not in gallery.requested
            assert result.items[0].status == "success"

    asyncio.run(scenario())


@pytest.mark.parametrize("permanent", [False, True])
def test_only_final_failures_are_notified_and_secrets_masked(tmp_path, permanent):
    async def scenario():
        gallery = RetryGallery()
        messages, events = [], []

        class Sender:
            async def send(self, title, message):
                messages.append(message)
                return True

        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            service.notifications.config = Notification(enabled=True, notify_on=("fetch_error", "download_success"))
            service.notifications.senders = {"desktop": Sender()}
            service.events.on(EventName.FETCH_FAILED, events.append)
            await transport(service, gallery, permanent=permanent)
            await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert len(events) == (2 if permanent else 1)
            assert len(messages) == 1
            assert ("image_fetch_failed: count=1" in messages[0]) is permanent
            assert ("download_success" in messages[0]) is not permanent

    asyncio.run(scenario())


def test_full_success_does_not_wait_or_refresh(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))
        async with compose(tmp_path, gallery) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED))
            assert gallery.checks == 1
            assert len(result.rounds) == 1
            assert result.workflow_retry_delay == 600

    asyncio.run(scenario())


def test_permanent_http_failure_does_not_wait(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        async with compose(tmp_path, gallery) as service:
            await service.gateway.client.aclose()
            service.gateway.client = httpx.AsyncClient(
                transport=httpx.MockTransport(lambda request: httpx.Response(404))
            )
            result = await service.workflow(WorkflowRequest(url=FEED))
            assert gallery.checks == 1
            assert _status(result) == 1

    asyncio.run(scenario())


def test_internal_image_error_stops_without_retry(tmp_path, monkeypatch):
    async def scenario():
        gallery = RetryGallery()
        async with compose(tmp_path, gallery) as service:

            async def broken(*args, **kwargs):
                raise RuntimeError("private core error")

            monkeypatch.setattr(service.gateway, "_transport", broken)
            with expect_workflow_error(RuntimeError) as caught:
                await service.workflow(WorkflowRequest(url=FEED))
            assert caught.value.result.stop_error.code == "unexpected_runtime_error"
            assert gallery.checks == 1

    asyncio.run(scenario())


def test_retry_feed_uses_fresh_instances_after_cleanup(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        instances = []

        class Fresh:
            closed = False

            def __init__(self):
                instances.append(self)

            def auth_flow(self, context):
                assert not self.closed
                return None

            async def check_updates(self, url, context):
                assert not self.closed
                return await gallery.check_updates(url, context)

            async def inspect(self, url, context):
                assert not self.closed
                return await gallery.inspect(url, context)

            async def create_image_request(self, image, context):
                assert not self.closed
                return await gallery.create_image_request(image, context)

            def transform_image(self, artifact, context):
                return artifact

            async def recover_image_request(self, image, failed, response, context):
                return None

            def cleanup_after_use(self):
                assert not self.closed
                self.closed = True

        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            record = service.registry.records["core.generic-html"]
            service.registry.acquire_site = AsyncMock(side_effect=lambda *_args, **_kwargs: (record, Fresh()))
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert result.items[0].status == "success"
            assert len(instances) == 4
            assert all(instance.closed for instance in instances)

    asyncio.run(scenario())


def test_retry_wait_holds_feed_lock_and_cancellation_releases_it(tmp_path, monkeypatch):
    async def scenario():
        first, second = RetryGallery(), RetryGallery()
        started = asyncio.Event()
        original_sleep = asyncio.sleep

        async def sleep(delay):
            if delay == 600:
                started.set()
                await asyncio.Event().wait()
            else:
                await original_sleep(delay)

        monkeypatch.setattr(asyncio, "sleep", sleep)
        async with (
            compose(tmp_path, first, network={"max_attempts": 1}) as one,
            compose(
                tmp_path,
                second,
                network={"max_attempts": 1},
            ) as two,
        ):
            await transport(one, first)
            await transport(two, second)
            async with managed_task(one.workflow(WorkflowRequest(url=FEED))) as task1:
                await wait_until_started(started, task1)
                async with managed_task(two.workflow(WorkflowRequest(url=FEED, workflow_retries=0))) as task2:
                    await original_sleep(0.05)
                    assert second.checks == 0
                    task1.cancel()
                    with pytest.raises(asyncio.CancelledError) as caught:
                        await task1
                    assert caught.value.result.cancelled
                    assert not caught.value.result.timed_out
                    await asyncio.wait_for(task2, 10)
                    assert second.checks == 1

    asyncio.run(scenario())


def test_feed_republication_clears_removed_image_ledger(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.candidates = (A, B)
        old_check = gallery.check_updates

        async def check(url, context):
            gallery.candidates = (B,) if gallery.checks == 1 else (A, B)
            return await old_check(url, context)

        gallery.check_updates = check
        async with compose(tmp_path, gallery, network={"max_attempts": 1}, existing_file="rename") as service:
            await transport(service, gallery, permanent=True)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retries=2, workflow_retry_delay=0))
            assert result.rounds[1].removed_urls == (A.url,)
            assert result.rounds[2].selected_urls == (A.url, B.url)
            assert (3, A.url + "/good.png") in gallery.requested
            assert (2, A.url + "/good.png") not in gallery.requested

    asyncio.run(scenario())


def test_changed_completed_url_is_checked_on_retry(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.candidates = (A, B)
        good = ImageResource(A.url + "/good.png", image_id="same")
        gallery.manifests[1, A.url] = manifest(good)
        gallery.manifests[2, A.url] = manifest(replace(good, metadata={"version": "2"}))
        old_check = gallery.check_updates

        async def check(url, context):
            if gallery.checks:
                gallery.candidates = (UpdateCandidate(A.url, "a", "2"), B)
            return await old_check(url, context)

        gallery.check_updates = check
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert (2, A.url + "/good.png") in gallery.requested
            assert result.items[0].attempts[0].status == "success"
            assert all(item.status == "success" for item in result.items)

    asyncio.run(scenario())


def test_final_notification_and_attempt_json_mask_opaque_locators(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(ImageResource("opaque?token=private-locator-secret"))
        messages = []

        class Sender:
            async def send(self, title, message):
                messages.append(message)
                return True

        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            service.notifications.config = Notification(enabled=True, notify_on=("fetch_error",))
            service.notifications.senders = {"desktop": Sender()}

            async def create(image, context):
                raise AuthenticationError("private-secret")

            gallery.create_image_request = create
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            payload = workflow_payload(result, service.outputs.root)
            assert "private-locator-secret" not in str(payload)
            assert "private-locator-secret" not in str(messages)
            assert "private-secret" not in str(messages)
            assert len(messages) == 1
            assert payload["items"][0]["attempts"][1]["images"][0]["failure"]["code"] == "authentication_error"

    asyncio.run(scenario())


def test_nonretryable_fail_fast_still_retries_unprocessed_images(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        old_manifest = manifest()
        async with compose(
            tmp_path,
            gallery,
            download={
                "continue_on_image_error": False,
                "image_concurrency_per_chapter": 1,
            },
        ) as service:
            gallery.manifests[1, A.url] = manifest(*reversed(old_manifest.chapters[0].images))
            await transport(service, gallery, permanent=True)
            old_request = gallery.create_image_request

            async def create(image, context):
                if image.url.endswith("/bad.png"):
                    from image_downloader import HttpStatusError

                    raise HttpStatusError(404)
                return await old_request(image, context)

            gallery.create_image_request = create
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            assert gallery.checks == 2
            assert result.items[0].status == "partial"
            assert (2, A.url + "/good.png") in gallery.requested
            assert result.items[0].attempts[1].images[0].retained

    asyncio.run(scenario())


def test_save_os_error_is_not_retried(tmp_path, monkeypatch):
    async def scenario():
        gallery = RetryGallery()
        async with compose(tmp_path, gallery) as service:
            await transport(service, gallery)
            old_write = service.outputs.write_bytes_atomic

            def write(relative, data):
                if str(relative).endswith(".png"):
                    raise OSError("disk error")
                return old_write(relative, data)

            monkeypatch.setattr(service.outputs, "write_bytes_atomic", write)
            # Use a successful single image so there is no retryable transport failure.
            gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))
            result = await service.workflow(WorkflowRequest(url=FEED))
            assert gallery.checks == 1
            assert result.items[0].download.failures[0].code == "storage_error"
            assert _status(result) == 1

    asyncio.run(scenario())


def test_cancellation_during_output_commit_keeps_settled_success(tmp_path, monkeypatch):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))
        started, release = asyncio.Event(), asyncio.Event()
        original = OutputAllocation.commit

        async def commit(allocation):
            started.set()
            await release.wait()
            await original(allocation)

        monkeypatch.setattr(OutputAllocation, "commit", commit)
        async with compose(tmp_path, gallery) as service:
            await transport(service, gallery)
            async with managed_task(service.workflow(WorkflowRequest(url=FEED, workflow_retries=0))) as task:
                try:
                    await wait_until_started(started, task)
                    task.cancel()
                    await asyncio.sleep(0)
                    assert not task.done()
                    release.set()
                    with pytest.raises(asyncio.CancelledError) as caught:
                        await task
                    result = caught.value.result
                    assert len(result.items[0].download.saved_files) == 1
                    assert result.items[0].attempts[0].images[0].status == "saved"
                finally:
                    release.set()

    asyncio.run(scenario())


def test_deadline_during_state_commit_finishes_transaction(tmp_path, monkeypatch):
    retry_deadline = None
    create_timeout = asyncio.timeout

    def controlled_timeout(delay):
        nonlocal retry_deadline
        if delay == 0.5:
            # CI preparation may consume the deadline before the state commit starts.
            assert retry_deadline is None
            retry_deadline = create_timeout(None)
            return retry_deadline
        return create_timeout(delay)

    monkeypatch.setattr(asyncio, "timeout", controlled_timeout)

    async def scenario():
        gallery = RetryGallery()
        started, release = asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()
        original = WorkflowState.complete

        def complete(state, *args):
            loop.call_soon_threadsafe(started.set)
            assert release.wait(30)
            original(state, *args)

        monkeypatch.setattr(WorkflowState, "complete", complete)
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            async with managed_task(
                service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0, workflow_retry_timeout=0.5))
            ) as task:
                try:
                    await wait_until_started(started, task)
                    assert retry_deadline is not None
                    retry_deadline.reschedule(asyncio.get_running_loop().time())
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)  # Deliver cancellation while the commit remains blocked.
                    assert retry_deadline.expired()
                    assert not task.done()
                    release.set()
                    with expect_workflow_error(WorkflowRetryTimeoutError) as caught:
                        await task
                    assert caught.value.result.items[0].status == "success"
                    assert (await service.workflow(WorkflowRequest(url=FEED))).items == ()
                finally:
                    release.set()

    asyncio.run(scenario())


@pytest.mark.parametrize("force,extension", [(None, ".png"), ("WEBP", ".webp")])
def test_retry_preserves_image_format_precedence(tmp_path, force, extension):
    async def scenario():
        gallery = RetryGallery()
        save_calls = []

        def image_save_options(artifact, context):
            save_calls.append(context.image_id)
            return ImageSaveOptions(quality=90)

        gallery.image_save_options = image_save_options
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            result = await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0, image_format=force))
            assert all(path.endswith(extension) for path in result.items[0].download.saved_files)
            assert result.items[0].attempts[1].images[0].retained
            assert len(save_calls) == 2

    asyncio.run(scenario())


def test_cancellation_during_final_notification_keeps_completed_results(tmp_path):
    async def scenario():
        gallery = RetryGallery()
        gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))
        started = asyncio.Event()

        class Sender:
            async def send(self, title, message):
                started.set()
                await asyncio.Event().wait()

        async with compose(tmp_path, gallery) as service:
            await transport(service, gallery)
            service.notifications.config = Notification(enabled=True, notify_on=("download_success",))
            service.notifications.senders = {"desktop": Sender()}
            async with managed_task(service.workflow(WorkflowRequest(url=FEED))) as task:
                await wait_until_started(started, task)
                task.cancel()
                with pytest.raises(asyncio.CancelledError) as caught:
                    await task
                result = caught.value.result
                assert result.cancelled
                assert result.items[0].status == "success"
                assert result.items[0].download.saved_files

    asyncio.run(scenario())


@pytest.mark.parametrize("timing", ["simultaneous", "later"])
@pytest.mark.parametrize("fatal_first", [False, True])
@pytest.mark.parametrize(
    "failure_type", [ConfigurationError, StorageError, StorageSafetyError, InterProcessLockError, RuntimeError]
)
def test_parallel_failures_prioritize_stopping_errors(monkeypatch, timing, fatal_first, failure_type):
    async def scenario():
        release = asyncio.Event()
        fatal = failure_type("operation must stop")
        started = []
        original_wait = asyncio.wait
        if timing == "simultaneous":
            release.set()

        async def wait(tasks, **kwargs):
            if timing == "simultaneous":
                kwargs["return_when"] = asyncio.ALL_COMPLETED
            result = await original_wait(tasks, **kwargs)
            release.set()
            return result

        monkeypatch.setattr(asyncio, "wait", wait)

        async def recoverable():
            started.append("recoverable")
            raise ImageDecodeError()

        async def stopping():
            started.append("stopping")
            await release.wait()
            raise fatal

        async def queued():
            started.append("queued")

        factories = [stopping, recoverable] if fatal_first else [recoverable, stopping]
        with pytest.raises(failure_type) as caught:
            await bounded([*factories, queued], 2)
        assert caught.value is fatal
        assert set(started) == {"recoverable", "stopping"}

    asyncio.run(scenario())


@pytest.mark.parametrize("separate_chapters", [False, True])
def test_concurrent_configuration_error_stops_workflow_and_keeps_success(tmp_path, separate_chapters):
    async def scenario():
        gallery = RetryGallery()
        gallery.candidates = (A, B)
        images = (
            ImageResource(A.url + "/good.png", index=1),
            ImageResource(A.url + "/decode.png", index=2),
            ImageResource(A.url + "/config.png", index=3),
        )
        chapters = (
            tuple(Chapter(i, "chapter", images=(image,)) for i, image in enumerate(images, 1))
            if separate_chapters
            else (Chapter(1, "chapter", images=images),)
        )
        gallery.manifests[1, A.url] = DownloadManifest("gallery", chapters)
        decode_failed = threading.Event()

        def transform(artifact, context):
            if context.index == 2:
                decode_failed.set()
                raise ImageDecodeError()
            if context.index == 3:
                assert decode_failed.wait(5)
                raise ConfigurationError("fatal configuration")
            return artifact

        gallery.transform_image = transform
        async with compose(tmp_path, gallery, download={"continue_on_image_error": False}) as service:
            await transport(service, gallery)
            with expect_workflow_error(ConfigurationError) as caught:
                await service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))
            result = caught.value.result
            assert result.stop_error.code == "configuration_error"
            assert gallery.checks == 1
            assert result.items[1].status == "unprocessed"
            assert len(result.items[0].download.saved_files) == 1
            assert {failure.code for failure in result.items[0].download.failures} == {
                "image_decode_error",
                "configuration_error",
            }

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["after_download", "diagnostics"])
@pytest.mark.parametrize("round_number", [0, 1])
def test_cancellation_after_download_keeps_latest_attempt(tmp_path, monkeypatch, stage, round_number):
    async def scenario():
        gallery = RetryGallery()
        if round_number == 0:
            gallery.manifests[1, A.url] = manifest(ImageResource(A.url + "/good.png"))
        entered = asyncio.Event()
        blocked = False

        async def block_once():
            nonlocal blocked
            if gallery.checks == round_number + 1 and not blocked:
                blocked = True
                entered.set()
                await asyncio.Event().wait()

        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as service:
            await transport(service, gallery)
            if stage == "after_download":

                async def after_download(payload):
                    await block_once()

                service.events.on(EventName.AFTER_DOWNLOAD, after_download)
            else:
                original_flush = service.notifications.flush

                async def flush(*, source_url, **kwargs):
                    if source_url == A.url:
                        await block_once()
                    await original_flush(source_url=source_url, **kwargs)

                monkeypatch.setattr(service.notifications, "flush", flush)

            async with managed_task(service.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))) as task:
                await wait_until_started(entered, task)
                task.cancel()
                with pytest.raises(asyncio.CancelledError) as caught:
                    await task
                result = caught.value.result
                item = result.items[0]
                assert result.cancelled and not result.timed_out
                assert item.status == "unprocessed"
                assert len(item.attempts) == round_number + 1
                assert item.attempts[-1].round_number == round_number
                assert len(item.download.saved_files) == round_number + 1
                assert not item.download.failures
                assert all(image.status == "saved" for image in item.attempts[-1].images)
                assert all(Path(path).is_file() for path in item.download.saved_files)

    asyncio.run(scenario())
