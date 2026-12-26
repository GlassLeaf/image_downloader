

"""Site plugin for the supplied local XML reader. Requires BeautifulSoup and Pillow."""

from __future__ import annotations

import io
import json
import re
import time
from dataclasses import dataclass, replace
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
from PIL import Image, ImageCms

from image_downloader import (
    Chapter,
    DownloadManifest,
    ImageArtifact,
    ImageFetchRequest,
    ImageResource,
    PluginExecutionContext,
    RequestSpec,
    TransformContext,
)


@dataclass(frozen=True)
class ViewerConfig:
    HOST: str = "https://example.jp"
    SERIES_PATH: str = "/ebook/series"
    READER_PATH: str = "/reader"
    READER_API: str = "/api/reader"
    KEYNAME_TOKEN: str = "_token"
    KEYNAME_CID: str = "ebook_id"
    KEYNAME_VERTICAL: str = "vertical"
    READER_TOKEN: str = "token"
    VERTICAL: str = "0"
    CODE_SUCCESS: int = 1000
    MODE_DL_AUTH_KEY: int = 999
    MODE_DL_FACE_XML: int = 7
    MODE_DL_PAGE_XML: int = 8
    MODE_DL_JPEG: int = 1
    REQUEST_TYPE_AUTH_FIRST: int = 1
    REQUEST_TYPE_FILE: int = 0
    VIEW_MODE: int = 4
    TIMESTAMP_MODULUS: int = 10_000_000
    FACE_FILE: str = "face.xml"
    PAGE_FILE: str = "{index:04d}_0000.bin"
    MAX_PAGES: int = 10_000
    CHAPTER_SELECTOR: str = "li.shop-item-btn [data-api=reader]"
    SERIES_TITLE_SELECTOR: str = "div.ebook-series-title"
    CODE_ERROR_AUTH_XML: int = 3000
    CODE_ERROR_FACE_XML: int = 3001
    MODE_DL_XML: int = 0
    DATA_TYPE_JPEG: int = 1
    DATA_TYPE_LESIA_OLD: int = 7
    DATA_TYPE_LESIA: int = 10
    EXT_XML: str = ".xml"
    EXT_BIN: str = ".bin"
    EXT_JSON: str = ".json"
    NAME_FACE: str = "face"
    NAME_EXTEND_INFO: str = "extend_info"


BLOCK_SIZE = 8


def target(url, cfg):
    try:
        parts = urlsplit(url)
        origin = urlsplit(cfg.HOST)
        if (parts.scheme, parts.netloc.lower()) != (origin.scheme, origin.netloc.lower()):
            return None
    except ValueError:
        return None
    series = re.escape(cfg.SERIES_PATH)
    reader = re.escape(cfg.READER_PATH)
    match = re.fullmatch(rf"(?:{series}/([0-9]+)(?:/([0-9]+))?|{reader}/([0-9]+))/?", parts.path)
    if match and match[3] and not parse_qs(parts.query).get(cfg.READER_TOKEN):
        return None
    return match


def title(html, selector):
    node = html.select_one(selector)
    return node.get_text(" ", strip=True) if node else ""


async def fetch(context, url, **options):
    response = await context.requests.execute(RequestSpec(url, **options))
    if not 200 <= response.status < 300:
        raise ValueError(f"FC request failed (HTTP {response.status})")
    return response


def reader_field(html, query, name):
    node = html.select_one(f'[name="{name}"][value]')
    value = (node.get("value") if node else None) or query.get(name, [""])[0]
    if not value:
        raise ValueError(f"Missing viewer field: {name}")
    return value


def viewer_url(endpoint, cfg, mode, param, timestamp, filename=None):
    args = {
        "mode": mode,
        "reqtype": cfg.REQUEST_TYPE_AUTH_FIRST if filename is None else cfg.REQUEST_TYPE_FILE,
        "param": param,
        "time": timestamp,
    }
    if filename is not None:
        args.update(file=filename, vm=cfg.VIEW_MODE)
    return endpoint + "?" + urlencode(args, safe="/", quote_via=quote)


async def pages(context, reader, html, ebook_id, cfg):
    query = parse_qs(urlsplit(reader).query)
    endpoint = urljoin(cfg.HOST, reader_field(html, query, "cgi"))
    parts = urlsplit(endpoint)
    if not endpoint.startswith(cfg.HOST + "/") or parts.query or parts.fragment:
        raise ValueError("Invalid viewer endpoint")
    param = reader_field(html, query, "param")
    timestamp = str(time.time_ns() // 1_000_000 % cfg.TIMESTAMP_MODULUS)

    def resource(mode, filename=None):
        return viewer_url(endpoint, cfg, mode, param, timestamp, filename)

    auth = ET.fromstring((await fetch(context, resource(cfg.MODE_DL_AUTH_KEY))).body)
    if auth.findtext("Code") != str(cfg.CODE_SUCCESS) or auth.findtext("Content") != param:
        raise ValueError("Viewer authentication failed")
    face = ET.fromstring((await fetch(context, resource(cfg.MODE_DL_FACE_XML, cfg.FACE_FILE))).body)
    count = int(face.findtext("TotalPage", "0"))
    if not 1 <= count <= cfg.MAX_PAGES:
        raise ValueError("Invalid page count")

    columns = int(face.findtext("./Scramble/Width", "0"))
    rows = int(face.findtext("./Scramble/Height", "0"))
    if columns < 1 or rows < 1:
        raise ValueError("Invalid or missing Scramble/Width or Scramble/Height in face.xml")
    return tuple(
        ImageResource(
            resource(cfg.MODE_DL_JPEG, cfg.PAGE_FILE.format(index=index)),
            index=index + 1,
            image_id=f"{ebook_id}-{index}",
            metadata={"columns": str(columns), "rows": str(rows)},
        )
        for index in range(count)
    )


def parse_table(text, count):
    if not text or not text.strip():
        raise ValueError("Missing or empty Scramble in page XML")
    raw = text.strip()
    values = json.loads(raw if raw.startswith("[") else f"[{raw}]")
    if (
        not isinstance(values, list)
        or len(values) != count
        or any(type(item) is not int or not 0 <= item < count for item in values)
        or len(set(values)) != count
    ):
        raise ValueError("Scramble must contain every tile index exactly once")
    return values


def rearrange(source, columns, rows, table):
    width = source.width // columns // BLOCK_SIZE * BLOCK_SIZE
    height = source.height // rows // BLOCK_SIZE * BLOCK_SIZE
    if not width or not height:
        raise ValueError("Tile size is smaller than 8 pixels")
    result = source.copy()
    for dest, src in enumerate(table):
        left, top = src % columns * width, src // columns * height
        with source.crop((left, top, left + width, top + height)) as tile:
            result.paste(tile, (dest % columns * width, dest // columns * height))
    return result


def normalize_color(image):
    has_alpha = "A" in image.getbands() or "transparency" in image.info
    alpha = image.convert("RGBA").getchannel("A") if has_alpha else None
    mode = "CMYK" if image.mode == "CMYK" else "L" if image.mode in ("1", "L", "LA") else "RGB"
    color = image.convert(mode)
    icc = image.info.get("icc_profile")
    profile = None
    if icc:
        try:
            profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        except (OSError, TypeError, ValueError):
            profile = None
    space = profile.profile.xcolor_space.strip() if profile else None
    if space == "RGB" and mode == "RGB":
        result = color
    else:
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        if profile and (space, mode) in (("CMYK", "CMYK"), ("GRAY", "L")):
            result = ImageCms.profileToProfile(color, profile, srgb, outputMode="RGB")
        else:
            result = color.convert("RGB")
        icc = srgb.tobytes()
    if alpha is not None:
        result.putalpha(alpha)
    return result, icc


def webp_bytes(image):
    color, icc = normalize_color(image)
    with color, io.BytesIO() as stream:
        color.save(stream, format="WEBP", lossless=True, icc_profile=icc, exif=image.info.get("exif") or b"")
        return stream.getvalue()


class FCPlugin:
    def __init__(self, viewer_config: ViewerConfig | None = None):
        self.viewer_config = viewer_config or ViewerConfig()

    def validate_config(self, config, app_settings):
        return None

    def matches(self, url, config, app_settings):
        return target(url, self.viewer_config) is not None

    async def inspect(self, url, context: PluginExecutionContext) -> DownloadManifest:
        cfg = self.viewer_config
        match = target(url, cfg)
        if not match:
            raise ValueError("Invalid FC URL")
        series_id, chapter_id, reader_id = match.groups()
        chapters = []
        token = ""
        if reader_id:
            readers = [(reader_id, url)]
            name = ""
        else:
            series_url = f"{cfg.HOST}{cfg.SERIES_PATH}/{series_id}"
            series = BeautifulSoup((await fetch(context, series_url)).body, "html.parser")
            meta = series.select_one('meta[property="og:title"]')
            name = (meta.get("content") if meta else None) or title(series, "title") or series_id
            token = reader_field(series, {}, cfg.KEYNAME_TOKEN)
            ids = (
                [chapter_id]
                if chapter_id
                else list(
                    dict.fromkeys(
                        node["value"]
                        for node in series.select(f"{cfg.CHAPTER_SELECTOR} [name={cfg.KEYNAME_CID}][value]")
                        if re.fullmatch("[0-9]+", node["value"])
                    )
                )
            )
            if not ids:
                raise ValueError("No downloadable chapters")
            readers = [(item, None) for item in ids]

        for ebook_id, reader in readers:
            if reader is None:
                response = await fetch(
                    context,
                    cfg.HOST + cfg.READER_API,
                    method="POST",
                    form={cfg.KEYNAME_TOKEN: token, cfg.KEYNAME_CID: ebook_id, cfg.KEYNAME_VERTICAL: cfg.VERTICAL},
                )
                reader = urljoin(cfg.HOST, json.loads(response.body)["redirect"])
            destination = target(reader, cfg)
            if (
                not destination
                or destination[3] != ebook_id
                or "1" in parse_qs(urlsplit(reader).query).get("trial", [])
            ):
                raise ValueError("Unexpected reader redirect")
            response = await fetch(context, reader)
            final = target(response.url, cfg)
            if not final or final[3] != ebook_id or "1" in parse_qs(urlsplit(response.url).query).get("trial", []):
                raise ValueError("Unexpected reader response")
            html = BeautifulSoup(response.body, "html.parser")
            chapter_name = title(html, "title") or ebook_id
            if reader_id:
                name = title(html, cfg.SERIES_TITLE_SELECTOR) or chapter_name
            images = await pages(context, response.url, html, ebook_id, cfg)
            chapters.append(Chapter(len(chapters) + 1, chapter_name, images=images, chapter_id=ebook_id))
        return DownloadManifest(name, tuple(chapters))

    async def create_image_request(self, image: ImageResource, context: PluginExecutionContext) -> ImageFetchRequest:
        cfg = self.viewer_config
        parts = urlsplit(image.url)
        endpoint = parts._replace(query="", fragment="").geturl()
        if not endpoint.startswith(cfg.HOST + "/"):
            raise ValueError("Invalid image endpoint")
        query = parse_qs(parts.query)
        page_index = image.index - 1
        page_url = viewer_url(
            endpoint, cfg, cfg.MODE_DL_PAGE_XML, query["param"][0], query["time"][0], f"{page_index:04d}{cfg.EXT_XML}"
        )
        root = ET.fromstring((await fetch(context, page_url)).body)
        count = int(image.metadata["columns"]) * int(image.metadata["rows"])
        table = parse_table(root.findtext(".//Scramble"), count)
        return ImageFetchRequest(RequestSpec(image.url), plugin_data={"table": json.dumps(table)})

    async def recover_image_request(self, image, failed, response, context):
        return None

    def auth_flow(self, context):
        return None

    def transform_image(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact:
        metadata = context.transport_metadata
        if metadata is None or "table" not in metadata.plugin_data:
            raise ValueError("Image transform requires request-time table")
        columns = int(context.image_metadata["columns"])
        rows = int(context.image_metadata["rows"])
        table = parse_table(metadata.plugin_data["table"], columns * rows)
        with Image.open(io.BytesIO(artifact.data)) as source:
            with rearrange(source, columns, rows, table) as result:
                return replace(artifact, data=webp_bytes(result), content_type="image/webp", extension="webp")
















