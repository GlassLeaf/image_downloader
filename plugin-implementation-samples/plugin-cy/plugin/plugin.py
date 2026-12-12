"""Download a chapter through the site's email session and page-list API."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import replace
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from image_downloader import (
    AuthContext,
    AuthDecision,
    AuthenticationError,
    AuthFlow,
    AuthLease,
    AuthMode,
    BaseAuthFlow,
    Chapter,
    DownloadManifest,
    Endpoint,
    ImageArtifact,
    ImageResource,
    PluginError,
    PluginExecutionContext,
    RequestResponse,
    RequestSpec,
    SecretNotFoundError,
    TransformContext,
    )

DEFAULT_SITE_ORIGIN = "https://example.com"
LOGIN_PATH = "/api/user/login/email"
PAGE_LIST_PATH = "/api/chapter/page/list"


def _https_origin(value: str) -> str:
    origin = Endpoint(value).origin
    if not origin.startswith("https://"):
        raise ValueError("A concrete HTTPS origin is required")
    return origin.removesuffix(":443")

def _site_origin(config: Mapping[str, object]) -> str:
    origin = config.get("site_origin", DEFAULT_SITE_ORIGIN)
    if not isinstance(origin, str):
        raise ValueError("site_origin must be a concrete HTTPS origin")
    return _https_origin(origin)

def _request_origin(url: str) -> str:
    parsed = urlsplit(url)
    return _https_origin(f"{parsed.scheme}://{parsed.netloc}")

def _object(value: object, message: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise PluginError(message)
    return value

def _json_object(body: str | bytes, message: str) -> dict[str, object]:
    try:
        value = json.loads(body)
    except ValueError as exc:
        raise PluginError(message) from exc
    return _object(value, message)

def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PluginError(f"Chapter response is missing {field}")
    return value.strip()

def _identifier(value: object, field: str) -> str | int:
    if type(value) is int:
        return value
    return _text(value, field)


class _NextDataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._reading = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and ("id", "__NEXT_DATA__") in attrs:
            self._reading = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._reading = False

    def handle_data(self, data: str) -> None:
        if self._reading:
            self.parts.append(data)


def _chapter_detail(html: bytes) -> dict[str, object]:
    parser = _NextDataParser()
    try:
        parser.feed(html.decode("utf-8-sig"))
        parser.close()
    except UnicodeError as exc:
        raise PluginError("Chapter HTML is not UTF-8") from exc
    if not parser.parts:
        raise PluginError("Chapter HTML is missing the __NEXT_DATA__ script")

    message = "Chapter HTML has invalid __NEXT_DATA__"
    document = _json_object("".join(parser.parts), message)
    props = _object(document.get("props"), message)
    page_props = _object(props.get("pageProps"), message)
    fallback = _object(page_props.get("fallback"), message)
    details = [value for key, value in fallback.items() if "/api/chapter/detail" in key]
    if len(details) != 1:
        raise PluginError("Chapter HTML must contain one chapter detail entry")
    detail = _object(details[0], message)
    return _object(detail.get("data"), "Chapter detail is missing data")

def _pages(response: RequestResponse, referer: str) -> tuple[ImageResource, ...]:
    if not 200 <= response.status < 300:
        raise PluginError(f"Page list request failed (HTTP {response.status})")
    message = "Page list response has invalid data"
    data = _object(_json_object(response.body, message).get("data"), message)
    pages = data.get("pages")
    if not isinstance(pages, list) or not pages:
        raise PluginError("Page list response contains no images")

    images = []
    for index, page in enumerate(pages, 1):
        item = _object(page, f"Page {index} has invalid data")
        raw_url = item.get("image")
        if not isinstance(raw_url, str) or not raw_url.strip():
            raise PluginError(f"Page {index} is missing an image URL")
        try:
            url = urljoin(response.url, raw_url.strip())
            _request_origin(url)
        except ValueError as exc:
            raise PluginError(f"Page {index} has an invalid HTTPS image URL") from exc
        images.append(ImageResource(url, index=index, referer=referer))
    return tuple(images)


class _EmailAuthFlow(BaseAuthFlow):
    def __init__(self, origin: str) -> None:
        self._origin = origin
        self._session_id: str | None = None

    async def login(self, auth_context: AuthContext) -> AuthLease:
        try:
            email = auth_context.credentials.get("email")
            password = auth_context.credentials.get("password")
        except SecretNotFoundError:
            raise AuthenticationError(
                "This chapter requires login. Register email and password for the active profile."
                ) from None

        response = await auth_context.requests.execute(
                RequestSpec(
                    f"{self._origin}{LOGIN_PATH}",
                    method="POST",
                    headers={"Origin": self._origin},
                    referer=f"{self._origin}/",
                    json={"email": email, "password": password},
                    auth=AuthMode.NONE,
                    )
                )
        if not 200 <= response.status < 300:
            raise AuthenticationError(f"Email login failed (HTTP {response.status})")

        message = "Email login returned no valid session ID"
        try:
            data = _object(_json_object(response.body, message).get("data"), message)
        except PluginError:
            raise AuthenticationError(message) from None
        session_id = data.get("sessionId")
        if not isinstance(session_id, str) or not re.fullmatch(r"[!-~]+", session_id):
            raise AuthenticationError(message)
        self._session_id = session_id
        return AuthLease()

    def classify_response(self, request: RequestSpec, response: RequestResponse) -> AuthDecision:
        return AuthDecision.AUTH_FAILURE if response.status == 401 else AuthDecision.NOT_AUTH_FAILURE

    def apply(self, request: RequestSpec) -> RequestSpec:
        if self._session_id is None:
            raise AuthenticationError("Email session is missing")
        return replace(request, headers={**request.headers, "Authorization": f"token {self._session_id}"})


class CyPlugin:
    def validate_config(self, config: Mapping[str, object], app_settings: Mapping[str, object]) -> None:
        if set(config) - {"site_origin"}:
            raise ValueError("site_origin is the only supported plugin setting")
        _site_origin(config)

    def matches(self, url: str, config: Mapping[str, object], app_settings: Mapping[str, object]) -> bool:
        try:
            return _request_origin(url) == _site_origin(config)
        except ValueError:
            return False

    async def inspect(self, url: str, context: PluginExecutionContext) -> DownloadManifest:
        origin = _site_origin(context.config)
        if _request_origin(url) != origin:
            raise PluginError("Chapter URL is outside the configured site")

        html = await context.requests.execute(RequestSpec(url, auth=AuthMode.AUTO))
        if not 200 <= html.status < 300:
            raise PluginError(f"Chapter request failed (HTTP {html.status})")
        detail = _chapter_detail(html.body)
        chapter_id = _identifier(detail.get("id"), "id")
        title_id = _identifier(detail.get("titleId"), "titleId")
        title = _text(detail.get("titleName"), "titleName")
        chapter_title = _text(detail.get("name"), "name")
        subtitle = detail.get("subName")
        if subtitle is not None and not isinstance(subtitle, str):
            raise PluginError("Chapter response has an invalid subName")

        endpoint = context.endpoints["pages"]
        _https_origin(endpoint.origin)
        response = await context.requests.execute(
                endpoint.request(
                    PAGE_LIST_PATH,
                    method="POST",
                    headers={"Origin": origin},
                    referer=f"{origin}/",
                    json={"chapterId": chapter_id, "titleId": title_id},
                    retry_non_idempotent=True,  # The page-list POST only reads data.
                    auth=AuthMode.AUTO,
                    )
                )
        chapter = Chapter(
                1,
                chapter_title,
                subtitle.strip() if subtitle else "",
                images=_pages(response, url),
                chapter_id=str(chapter_id),
                )
        return DownloadManifest(title, (chapter,), content_id=str(title_id))

    async def create_image_request(self, image: ImageResource, context: PluginExecutionContext) -> RequestSpec:
        return RequestSpec(image.url, referer=image.referer, auth=AuthMode.NONE)

    async def recover_image_request(
            self, image: ImageResource, failed: RequestSpec, response: RequestResponse, context: PluginExecutionContext
            ) -> RequestSpec | None:
        return None

    def auth_flow(self, context: PluginExecutionContext) -> AuthFlow:
        return _EmailAuthFlow(_site_origin(context.config))

    def transform_image(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact:

        tt = [0] * 256
        n = 0
        keyHash = None
        m = re.search('/([0-9a-z]{32})/', artifact.source_url)
        if m:
            keyHash = m[1]
        if keyHash:
            tt = [x for x in range(256)]
            for i in range(256):
                n = (n + tt[i] + ord(keyHash[i % len(keyHash)])) % 256
                k = tt[i]
                tt[i] = tt[n]
                tt[n] = k
        n = 0
        descrambled = bytearray(artifact.data)
        v = memoryview(descrambled)
        for i in range(len(artifact.data)):
            k = (i + 1) % 256
            n = (n + tt[k]) % 256
            x = tt[k]
            tt[k] = tt[n]
            tt[n] = x
            v[i] = v[i] ^ tt[(tt[k] + tt[n]) % 256]
        return replace(artifact, data=v.tobytes(), content_type='image/jpeg', extension='jpeg')
