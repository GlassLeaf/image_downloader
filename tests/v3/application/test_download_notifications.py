from __future__ import annotations

import asyncio

import httpx
import pytest
from support.additional_files import URL, service

from image_downloader import DownloadHook, DownloadRequest, InspectRequest
from image_downloader import DownloadHookPoint as Point
from image_downloader.plugins.builtin import GenericHtmlPlugin


def subscribe(monkeypatch, callback, points=tuple(Point)):
    monkeypatch.setattr(
        GenericHtmlPlugin,
        "download_hooks",
        lambda self, context: tuple(DownloadHook(p, notify=True) for p in points),
        raising=False,
    )
    monkeypatch.setattr(GenericHtmlPlugin, "on_download_event", callback, raising=False)


def test_order_wait_and_skip(tmp_path, monkeypatch):
    events = []
    started = asyncio.Event()
    release = asyncio.Event()

    async def observe(self, event, context):
        events.append(event)
        if event.point == Point.BEFORE_IMAGE_FETCH:
            started.set()
            await release.wait()

    subscribe(monkeypatch, observe)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            await runtime.inspect(InspectRequest(url=URL))
            assert not events
            task = asyncio.create_task(runtime.download(DownloadRequest(url=URL)))
            await asyncio.wait_for(started.wait(), 5)
            assert [e.point for e in events] == [Point.BEFORE_MANIFEST, Point.CHAPTER_READY, Point.BEFORE_IMAGE_FETCH]
            release.set()
            await task
            await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    asyncio.run(scenario())
    assert [e.point for e in events] == [p for p in Point if p != Point.IMAGE_FAILED] * 2
    assert events[5].status == "saved" and events[6].saved == 1
    assert events[-2].status == "skipped" and events[-1].skipped == 1
    assert events[0].operation_id != events[-1].operation_id
    url = "https://example.test/image.png"
    for event in events:
        if event.image_index is None:
            assert event.image_url is event.request_url is event.response_url is None
        elif event.point == Point.BEFORE_IMAGE_FETCH:
            assert event.image_url == url and event.request_url is event.response_url is None
        else:
            assert event.image_url == event.request_url == event.response_url == url


def test_failure_and_observer_exception(tmp_path, monkeypatch):
    events = []

    async def observe(self, event, context):
        events.append(event)
        raise ValueError("private observer detail")

    def handler(request):
        if request.url.path == "/gallery":
            return httpx.Response(200, text="<img src='/image.png'>")
        return httpx.Response(404)

    subscribe(monkeypatch, observe)

    async def scenario():
        runtime = await service(tmp_path, handler)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.failures) == 1 and not result.additional_files
    assert [e.point for e in events] == [
        Point.BEFORE_MANIFEST,
        Point.CHAPTER_READY,
        Point.BEFORE_IMAGE_FETCH,
        Point.IMAGE_FAILED,
        Point.CHAPTER_RESULT_READY,
    ]
    assert events[3].image_url == "https://example.test/image.png"
    assert events[3].request_url is events[3].response_url is None
    assert events[3].failure_stage is not None and events[-1].failed == 1


def test_cancel_propagates(tmp_path, monkeypatch):
    async def observe(self, event, context):
        raise asyncio.CancelledError

    subscribe(monkeypatch, observe, (Point.BEFORE_IMAGE_FETCH,))

    async def scenario():
        runtime = await service(tmp_path)
        try:
            with pytest.raises(asyncio.CancelledError):
                await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("points", [("chapter_ready",), (Point.CHAPTER_READY,), [], ()])
def test_invalid_or_empty_declaration_does_not_affect_download(tmp_path, monkeypatch, points):
    seen = []

    async def observe(self, event, context):
        seen.append(event)

    monkeypatch.setattr(GenericHtmlPlugin, "download_hooks", lambda self, context: points, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "on_download_event", observe, raising=False)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.saved_files) == 1
    assert not result.additional_files
    assert seen == []


def test_images_can_overlap_without_crossing_chapters(tmp_path, monkeypatch):
    from image_downloader import Chapter, DownloadManifest, ImageResource

    seen = []
    both_started = asyncio.Event()

    async def inspect(self, url, context):
        return DownloadManifest(
            "example",
            tuple(
                Chapter(
                    number,
                    "chapter",
                    images=tuple(
                        ImageResource(f"https://example.test/{number}/{i}.png", index=i, plugin_data={"slot": i})
                        for i in (1, 2)
                    ),
                )
                for number in (1, 2)
            ),
        )

    async def observe(self, event, context):
        if event.image_index is not None:
            assert context.plugin_data.image["slot"] == event.image_index
        seen.append(event)
        if event.point == Point.BEFORE_IMAGE_FETCH:
            if sum(e.point == Point.BEFORE_IMAGE_FETCH for e in seen) >= 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), 4)

    monkeypatch.setattr(GenericHtmlPlugin, "inspect", inspect)
    subscribe(monkeypatch, observe)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    assert len(asyncio.run(scenario()).saved_files) == 4
    assert both_started.is_set()
    for number in (1, 2):
        chapter = [event for event in seen if event.chapter_number == number]
        for event in chapter:
            if event.image_index is not None and event.point != Point.BEFORE_IMAGE_FETCH:
                expected_url = f"https://example.test/{number}/{event.image_index}.png"
                assert event.request_url == event.response_url == event.image_url == expected_url
        assert chapter[0].point == Point.CHAPTER_READY
        assert chapter[-1].point == Point.CHAPTER_RESULT_READY and chapter[-1].saved == 2
        for index in (1, 2):
            assert [event.point for event in chapter if event.image_index == index] == [
                Point.BEFORE_IMAGE_FETCH,
                Point.IMAGE_FETCH_SUCCEEDED,
                Point.BEFORE_IMAGE_SAVE,
                Point.AFTER_IMAGE_SAVE,
            ]


def test_retry_reports_only_attempted_images_and_counts_retained_results(tmp_path):
    from support.workflow import FEED, compose
    from support.workflow_retry import RetryGallery, transport

    from image_downloader import WorkflowRequest

    observed = []

    class GalleryWithEvents(RetryGallery):
        def download_hooks(self, context):
            return (
                DownloadHook(Point.BEFORE_IMAGE_FETCH, notify=True),
                DownloadHook(Point.CHAPTER_RESULT_READY, notify=True),
            )

        async def on_download_event(self, event, context):
            observed.append(event)

    async def scenario():
        gallery = GalleryWithEvents()
        async with compose(tmp_path, gallery, network={"max_attempts": 1}) as runtime:
            await transport(runtime, gallery)
            return await runtime.workflow(WorkflowRequest(url=FEED, workflow_retry_delay=0))

    result = asyncio.run(scenario())
    assert result.items[0].status == "success"
    assert [e.attempt_number for e in observed if e.point == Point.BEFORE_IMAGE_FETCH] == [1, 1, 2]
    assert [(e.saved, e.failed) for e in observed if e.point == Point.CHAPTER_RESULT_READY] == [(1, 1), (2, 0)]


@pytest.mark.parametrize("stage", ["process", "save"])
def test_urls_survive_failure_after_redirect(tmp_path, monkeypatch, stage):
    from support.additional_files import png

    from image_downloader.runtime import ArtifactPipeline
    from image_downloader.storage import FileSystem

    events = []

    async def observe(self, event, context):
        events.append(event)

    def handler(request):
        if request.url.path == "/gallery":
            return httpx.Response(200, text="<img src='/start.png'>")
        if request.url.path == "/start.png":
            return httpx.Response(302, headers={"Location": "/signed.png?token=private"})
        return httpx.Response(200, content=png(), headers={"content-type": "image/png"})

    if stage == "process":

        async def fail_process(self, *args, **kwargs):
            raise RuntimeError("processing failed")

        monkeypatch.setattr(ArtifactPipeline, "process", fail_process)
    else:
        write = FileSystem.write_bytes_atomic

        def fail_save(self, path, data):
            if str(path).endswith(".png"):
                raise OSError("save failed")
            return write(self, path, data)

        monkeypatch.setattr(FileSystem, "write_bytes_atomic", fail_save)

    subscribe(monkeypatch, observe, (Point.IMAGE_FAILED,))

    async def scenario():
        runtime = await service(tmp_path, handler)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.failures) == 1
    (event,) = events
    assert event.failure_stage == stage
    assert event.image_url == event.request_url == "https://example.test/start.png"
    assert event.response_url == "https://example.test/signed.png?token=private"
    assert "private" not in repr(event)


def test_both_uses_share_one_event_and_preserve_order(tmp_path, monkeypatch):
    seen = []
    declarations = []

    def declare(self, context):
        declarations.append(context)
        return tuple(DownloadHook(point, notify=True, additional_files=True) for point in Point)

    async def notify(self, event, context):
        seen.append(("notify", event))
        if event.point == Point.IMAGE_FETCH_SUCCEEDED:
            raise ValueError("notification failed")

    async def files(self, hook, context):
        seen.append(("files", hook.event))
        if hook.point == Point.BEFORE_IMAGE_FETCH:
            raise ValueError("file provider failed")
        return ()

    monkeypatch.setattr(GenericHtmlPlugin, "download_hooks", declare, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "on_download_event", notify, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "additional_files", files, raising=False)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(declarations) == len(result.saved_files) == 1
    assert [x.phase for x in result.additional_files] == ["hook"]
    assert len(seen) == 14
    for pos, point in enumerate(p for p in Point if p != Point.IMAGE_FAILED):
        (first, event), (second, other) = seen[pos * 2 : pos * 2 + 2]
        assert event is other and event.point == point
        assert (first, second) == (
            ("files", "notify")
            if point in (Point.BEFORE_MANIFEST, Point.CHAPTER_READY, Point.BEFORE_IMAGE_FETCH, Point.BEFORE_IMAGE_SAVE)
            else ("notify", "files")
        )
    assert seen[0][1].chapter_number is None


def test_failed_image_rejects_requests_and_keeps_valid_data(tmp_path, monkeypatch):
    from image_downloader import AdditionalFileSpec, RequestSpec

    urls = []
    seen = []

    def handler(request):
        urls.append(request.url.path)
        if request.url.path == "/gallery":
            return httpx.Response(200, text="<img src='/missing.png'>")
        return httpx.Response(404)

    async def notify(self, event, context):
        seen.append(event)
        raise ValueError("notification failed")

    async def files(self, hook, context):
        seen.append(hook.event)
        return (
            AdditionalFileSpec("blocked", "blocked.txt", request=RequestSpec("https://example.test/blocked")),
            AdditionalFileSpec("reason", "reason.txt", data=hook.event.failure_stage.value.encode()),
        )

    monkeypatch.setattr(
        GenericHtmlPlugin,
        "download_hooks",
        lambda self, ctx: (
            DownloadHook(Point.IMAGE_FAILED, notify=True, additional_files=True),
            DownloadHook(Point.IMAGE_FAILED, notify=True),
        ),
        raising=False,
    )
    monkeypatch.setattr(GenericHtmlPlugin, "on_download_event", notify, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "additional_files", files, raising=False)

    async def scenario():
        runtime = await service(tmp_path, handler)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.failures) == 1
    assert len(seen) == 2 and seen[0] is seen[1]
    assert "/blocked" not in urls
    assert [(item.file_id, item.status) for item in result.additional_files] == [
        ("blocked", "failed"),
        ("reason", "received"),
        ("reason", "saved"),
    ]
    assert next(tmp_path.rglob("reason.txt")).read_bytes() == b"fetch"


@pytest.mark.parametrize("missing", ["additional_files", "on_download_event"])
def test_missing_callback_preserves_other_use(tmp_path, monkeypatch, missing):
    calls = []

    async def notify(self, event, context):
        calls.append("on_download_event")

    async def files(self, hook, context):
        calls.append("additional_files")
        return ()

    monkeypatch.setattr(
        GenericHtmlPlugin,
        "download_hooks",
        lambda self, ctx: (DownloadHook(Point.CHAPTER_READY, notify=True, additional_files=True),),
        raising=False,
    )
    for name, method in (("additional_files", files), ("on_download_event", notify)):
        if name != missing:
            monkeypatch.setattr(GenericHtmlPlugin, name, method, raising=False)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    assert len(asyncio.run(scenario()).saved_files) == 1
    assert calls == (["on_download_event"] if missing == "additional_files" else ["additional_files"])


def test_hook_registration_keeps_valid_flags_and_merges_duplicates(tmp_path, monkeypatch):
    calls = []

    def declare(self, context):
        return (
            DownloadHook(Point.CHAPTER_READY, notify=True, additional_files="invalid"),
            "bad-stage",
            DownloadHook(Point.CHAPTER_READY, notify=True),
            DownloadHook(Point.CHAPTER_READY, additional_files=True),
            DownloadHook(Point.AFTER_IMAGE_SAVE, notify="invalid", additional_files=True),
        )

    async def observe(self, event, context):
        calls.append(("notify", event.point))

    async def provide(self, hook, context):
        calls.append(("files", hook.point))
        return ()

    monkeypatch.setattr(GenericHtmlPlugin, "download_hooks", declare, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "on_download_event", observe, raising=False)
    monkeypatch.setattr(GenericHtmlPlugin, "additional_files", provide, raising=False)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.saved_files) == 1
    assert calls == [
        ("files", Point.CHAPTER_READY),
        ("notify", Point.CHAPTER_READY),
        ("files", Point.AFTER_IMAGE_SAVE),
    ]
    assert [(x.phase, x.status) for x in result.additional_files] == [("declaration", "failed")]
