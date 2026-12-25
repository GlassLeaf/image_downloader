"""Giga episode site plugin for API v3."""

from __future__ import annotations

# devtools:imports:begin
import json
import re
from collections.abc import Mapping
from dataclasses import replace
from io import BytesIO
from urllib.parse import urljoin, urlsplit

from PIL import Image
from selectolax.lexbor import LexborHTMLParser

from image_downloader import (
    AdditionalFileHookContext,
    AdditionalFileSpec,
    AuthFlow,
    Chapter,
    DownloadHook,
    DownloadHookPoint,
    DownloadManifest,
    ImageArtifact,
    ImageResource,
    PluginError,
    PluginExecutionContext,
    RequestError,
    RequestResponse,
    RequestSpec,
    TransformContext,
)

# devtools:imports:end

HEADER_KEYS = ("headers", "json_headers", "html_headers", "image_headers")
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
PAGE_PROPERTIES = ("pages", "single", "spread")


def _configured_headers(config: Mapping[str, object], key: str) -> dict[str, str]:
    raw_headers = config.get(key, {})
    if not isinstance(raw_headers, Mapping):
        raise ValueError(f"Giga: {key} must be a mapping")
    headers = {}
    for name, value in raw_headers.items():
        if not isinstance(name, str) or not HEADER_NAME.fullmatch(name):
            raise ValueError(f"Giga: invalid header name in {key}")
        if name.lower() in {"authorization", "proxy-authorization", "cookie"}:
            raise ValueError(f"Giga: use authentication settings for {name}")
        if not isinstance(value, str) or any(ord(char) < 32 and char != "\t" or ord(char) > 126 for char in value):
            raise ValueError(f"Giga: invalid header value in {key}.{name}")
        if value != value.strip():
            raise ValueError(f"Giga: leading or trailing whitespace in {key}.{name}")
        headers[name.lower()] = value
    return headers


def _request_headers(config: Mapping[str, object], key: str) -> dict[str, str]:
    return {**_configured_headers(config, "headers"), **_configured_headers(config, key)}


def _object(value: object, field: str) -> dict:
    if not isinstance(value, dict):
        raise PluginError(f"Giga: invalid or missing {field}")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PluginError(f"Giga: invalid or missing {field}")
    return value


def _decode_json(body: bytes | str) -> dict:
    try:
        return _object(json.loads(body), "episode JSON")
    except ValueError as exc:
        raise PluginError("Giga: invalid episode JSON") from exc


def _page_structure(data: dict) -> dict:
    product = _object(data.get("readableProduct"), "readableProduct")
    return _object(product.get("pageStructure"), "pageStructure")


def _image_urls(structure: dict, base_url: str) -> list[str]:
    urls = []
    seen = set()
    for property_name in PAGE_PROPERTIES:
        pages = structure.get(property_name, [])
        if not isinstance(pages, list):
            raise PluginError(f"Giga: invalid pageStructure.{property_name}")
        for raw_page in pages:
            page = _object(raw_page, property_name)
            if "src" not in page:
                continue
            source = urljoin(base_url, _text(page["src"], "page src"))
            parsed = urlsplit(source)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise PluginError("Giga: invalid image URL")
            if source not in seen:
                urls.append(source)
                seen.add(source)
    return urls


class GigaPlugin:
    def __init__(self) -> None:
        self._info_json: bytes | None = None

    # devtools:begin validate_config
    def validate_config(self, config: Mapping[str, object], app_settings: Mapping[str, object]) -> None:
        unknown = set(config) - set(HEADER_KEYS)
        if unknown:
            raise ValueError(f"Giga: unknown configuration keys: {', '.join(sorted(unknown))}")
        for key in HEADER_KEYS:
            _configured_headers(config, key)

    # devtools:end validate_config

    # devtools:begin matches
    def matches(self, url: str, config: Mapping[str, object], app_settings: Mapping[str, object]) -> bool:
        try:
            parsed = urlsplit(url)
            # The runtime checks the configured selection.origins before invoking this hook.
            return parsed.scheme in {"http", "https"} and bool(parsed.hostname)
        except ValueError:
            return False

    # devtools:end matches

    async def get_json(self, url: str, context: PluginExecutionContext) -> dict:
        parsed = urlsplit(url)
        json_url = parsed._replace(path=parsed.path.rstrip("/") + ".json", fragment="").geturl()
        try:
            external = await context.requests.execute(
                RequestSpec(json_url, headers=_request_headers(context.config, "json_headers"), referer=url)
            )
            if 200 <= external.status < 300:
                data = _decode_json(external.body)
                structure = _page_structure(data)
                if structure.get("choJuGiga") != "baku" and any(
                    "/original/" in source for source in _image_urls(structure, url)
                ):
                    return data
        except (RequestError, PluginError):
            # External JSON is optional. HTTP errors, transport failures and
            # malformed JSON should still allow inspection of the episode HTML.
            pass

        response = await context.requests.execute(
            RequestSpec(url, headers=_request_headers(context.config, "html_headers"))
        )
        if not 200 <= response.status < 300:
            raise PluginError(f"Giga: episode HTML returned HTTP {response.status}")
        node = LexborHTMLParser(response.body).css_first("#episode-json[data-value]")
        if node is None:
            raise PluginError("Giga: episode-json is missing from HTML")
        return _decode_json(node.attributes["data-value"] or "")

    # devtools:begin inspect
    async def inspect(self, url: str, context: PluginExecutionContext) -> DownloadManifest:
        self._info_json = None
        data = await self.get_json(url, context)
        product = _object(data.get("readableProduct"), "readableProduct")
        series = _object(product.get("series"), "series")
        structure = _page_structure(data)
        urls = _image_urls(structure, url)
        if not urls:
            raise PluginError("Giga: no image URLs in episode JSON")

        images = tuple(
            ImageResource(
                source,
                index=index,
                referer=url,
                plugin_data={"transform": structure.get("choJuGiga") == "baku"},
            )
            for index, source in enumerate(urls, 1)
        )
        title = _text(series.get("title"), "series.title")
        subtitle = _text(product.get("title"), "episode title")
        number = 1
        chapter = Chapter(
            number if type(number) is int and number > 0 else 1,
            title,
            subtitle=subtitle,
            images=images,
            chapter_id=_text(product.get("id"), "episode id"),
            page_url=url,
        )
        manifest = DownloadManifest(
            title,
            (chapter,),
            content_id=_text(series.get("id"), "series id"),
        )
        self._info_json = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        return manifest

    # devtools:end inspect

    # devtools:begin create_image_request
    async def create_image_request(self, image: ImageResource, context: PluginExecutionContext) -> RequestSpec:
        headers = _request_headers(context.config, "image_headers")
        headers.update({name.lower(): value for name, value in image.headers.items()})
        return RequestSpec(image.url, headers=headers, referer=image.referer)

    # devtools:end create_image_request

    # devtools:begin recover_image_request
    async def recover_image_request(
        self, image: ImageResource, failed: RequestSpec, response: RequestResponse, context: PluginExecutionContext
    ) -> None:
        return None

    # devtools:end recover_image_request

    # devtools:begin auth_flow
    def auth_flow(self, context: PluginExecutionContext) -> AuthFlow | None:
        return None

    # devtools:end auth_flow

    # devtools:begin transform_image
    def transform_image(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact:
        if not context.plugin_data.image.get("transform", "/original/" not in artifact.source_url):
            return artifact

        with Image.open(BytesIO(artifact.data)) as original:
            # Transpose the four-by-four grid of 8-pixel-aligned blocks.
            cw = original.width // 32 * 8
            ch = original.height // 32 * 8
            if cw == 0 or ch == 0:
                return artifact
            transformed = original.copy()
            for row in range(4):
                for column in range(4):
                    x, y = column * cw, row * ch
                    transformed.paste(
                        original.crop((x, y, x + cw, y + ch)),
                        (row * cw, column * ch),
                    )
            with BytesIO() as output:
                transformed.save(output, format="PNG", optimize=True)
                return replace(artifact, data=output.getvalue(), content_type="image/png", extension="png")

    # devtools:end transform_image

    def download_hooks(self, context: PluginExecutionContext) -> tuple[DownloadHook, ...]:
        return (DownloadHook(DownloadHookPoint.CHAPTER_READY, additional_files=True),)

    async def additional_files(
        self, hook: AdditionalFileHookContext, context: PluginExecutionContext
    ) -> tuple[AdditionalFileSpec, ...]:
        if self._info_json is None:
            raise PluginError("Giga: episode JSON is unavailable")
        return (AdditionalFileSpec("episode-info", "info.json", data=self._info_json),)

    def cleanup_after_use(self) -> None:
        self._info_json = None
