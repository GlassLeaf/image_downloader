from __future__ import annotations

import asyncio

from image_downloader.commands.errors import _error_payload
from image_downloader.exceptions import ImageFailureContext, RequestError
from image_downloader.observability.events import EventBus, EventName, EventPayload
from image_downloader.observability.logging import mask_log_text, safe_locator, safe_url
from image_downloader.privacy.url_safety import MAX_DIAGNOSTIC_TEXT, OMITTED_DIAGNOSTIC_TEXT


def test_safe_locator_preserves_non_url_identity_without_url_reconstruction() -> None:
    assert safe_locator("image:42") == "locator:image:42"
    assert safe_locator("/placeholder/42") == "locator:/placeholder/42"
    assert (
        safe_locator("https://cdn.example.test/image?token=secret") == "https://cdn.example.test/image?token=[REDACTED]"
    )


def test_oversized_diagnostic_values_are_omitted_before_url_parsing(monkeypatch) -> None:
    def fail_if_parsed(_value):
        raise AssertionError("oversized value must be omitted without parsing")

    monkeypatch.setattr("image_downloader.privacy.url_safety.urlsplit", fail_if_parsed)
    monkeypatch.setattr("image_downloader.privacy.log_safety.urlsplit", fail_if_parsed)
    oversized_url = "https://example.test/gallery?" + "section=gallery&" * MAX_DIAGNOSTIC_TEXT
    oversized_label = "gallery page label " * MAX_DIAGNOSTIC_TEXT
    assert safe_url(oversized_url) == OMITTED_DIAGNOSTIC_TEXT
    assert safe_locator(oversized_label) == "locator:" + OMITTED_DIAGNOSTIC_TEXT
    assert mask_log_text(oversized_label) == OMITTED_DIAGNOSTIC_TEXT


def test_masking_retains_ordinary_context_and_omits_complete_credential_values() -> None:
    message = (
        'Gallery ready password="artificial phrase" status=ready\n'
        "headers={'X-Example': {'values': ['synthetic nested value']}} stage=loaded\n"
        "Authorization: Bearer synthetic-header-value\n"
        "Open https://example.test/gallery?page=2&token=synthetic-query-value"
    )
    assert mask_log_text(message) == (
        "Gallery ready password=[REDACTED] status=ready\n"
        "headers=[REDACTED] stage=loaded\n"
        "Authorization: [REDACTED]\n"
        "Open https://example.test/gallery?page=2&token=[REDACTED]"
    )
    assert mask_log_text("Open https://example.test/gallery/session=synthetic-path-value") == (
        "Open https://example.test/gallery/session=[REDACTED]"
    )


def test_image_events_and_cli_failures_render_locator_without_treating_it_as_http_url() -> None:
    received: list[EventPayload] = []

    async def scenario() -> None:
        bus = EventBus()
        bus.on(EventName.BEFORE_FETCH, received.append)
        await bus.emit(EventName.BEFORE_FETCH, EventPayload(url="image:42"))

    asyncio.run(scenario())
    assert received == [EventPayload(url="locator:image:42")]

    error = RequestError("failed")
    error.image_failure = ImageFailureContext(
        stage="image_fetch",
        transport="failed",
        image_url="image:42",
        response_url="https://cdn.example.test/image?token=secret",
    )
    payload = _error_payload(error, operation="download")
    assert payload["image_url"] == "locator:image:42"
    assert payload["response_url"] == "https://cdn.example.test/image?token=[REDACTED]"
