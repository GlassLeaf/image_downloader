"""Run the signed Giga sample's implementation with a local episode fixture."""

from __future__ import annotations

import asyncio
import json
import runpy
from pathlib import Path

import pytest
from support.additional_files import URL, service

from image_downloader import DownloadHook, DownloadHookPoint, DownloadRequest
from image_downloader.plugins.builtin import GenericHtmlPlugin

SAMPLE = Path(__file__).resolve().parents[3] / "plugin-implementation-samples" / "plugin-giga"


@pytest.mark.parametrize("mode", ["original", "observer", "exception"])
def test_episode_info_with_observer(tmp_path, monkeypatch, mode):
    giga = runpy.run_path(str(SAMPLE / "plugin" / "plugin.py"))["GigaPlugin"]
    episode = {
        "readableProduct": {
            "id": "1",
            "title": "Episode",
            "series": {"id": "series", "title": "Local"},
            "pageStructure": {"pages": [{"src": "/image.png"}]},
        }
    }
    seen = []

    class LocalEpisode(giga):
        async def get_json(self, url, context):
            return episode

    class ObservedEpisode(LocalEpisode):
        def download_hooks(self, context):
            return (
                DownloadHook(DownloadHookPoint.CHAPTER_READY, notify=True, additional_files=True),
                DownloadHook(DownloadHookPoint.AFTER_IMAGE_SAVE, notify=True),
            )

        async def on_download_event(self, event, context):
            seen.append(event)
            if mode == "exception":
                raise ValueError("observer failed")

    plugin = LocalEpisode() if mode == "original" else ObservedEpisode()
    # Use the runtime's local test host and keep the signed package intact.
    for name in (
        "inspect",
        "create_image_request",
        "transform_image",
        "download_hooks",
        "additional_files",
        "on_download_event",
    ):
        if hasattr(plugin, name):
            monkeypatch.setattr(GenericHtmlPlugin, name, getattr(plugin, name), raising=False)

    async def scenario():
        runtime = await service(tmp_path)
        try:
            return await runtime.download(DownloadRequest(url=URL))
        finally:
            await runtime.close()

    result = asyncio.run(scenario())
    assert len(result.saved_files) == 1 and not result.failures
    paths = list((tmp_path / "data").rglob("info.json"))
    assert len(paths) == 1 and json.loads(paths[0].read_bytes()) == episode
    expected = [DownloadHookPoint.CHAPTER_READY, DownloadHookPoint.AFTER_IMAGE_SAVE]
    assert [event.point for event in seen] == ([] if mode == "original" else expected)
    if seen:
        assert seen[0].image_url is seen[0].request_url is seen[0].response_url is None
        assert seen[1].image_url == seen[1].request_url == seen[1].response_url == "https://example.test/image.png"
