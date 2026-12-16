from __future__ import annotations

import io
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import PurePosixPath
from types import TracebackType
from typing import TYPE_CHECKING, TypeVar
from urllib.parse import urlparse

from .._diagnostic import _public, classified, from_wire, relate, snapshot, snapshot_for, to_wire
from ..exceptions import (
    ConfigurationError,
    ImageDecodeError,
    ImageDimensionLimitError,
    ImageProcessorClosedError,
    ImageWorkerError,
    UnsupportedImageFormatError,
)

if TYPE_CHECKING:
    from PIL import Image


_EXTENSION_TO_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".gif": "GIF",
    ".bmp": "BMP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
}
_FORMAT_TO_EXTENSION = {"JPEG": ".jpeg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp", "TIFF": ".tiff"}
_CONTENT_TYPE_TO_FORMAT = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
    "image/gif": "GIF",
    "image/bmp": "BMP",
    "image/tiff": "TIFF",
}


@dataclass(frozen=True, slots=True)
class ImageEncodingOptions:
    """Resolved encoder settings, separate from plugin minimum requirements."""

    format: str | None = None
    extension: str | None = None
    quality: int | None = None
    optimize: bool | None = None
    progressive: bool | None = None
    lossless: bool | None = None
    compress_level: int | None = None
    exif: bool = False


@dataclass(frozen=True, slots=True)
class ImageDescription:
    format: str
    content_type: str
    width: int
    height: int


_ResultT = TypeVar("_ResultT")


@dataclass(frozen=True, slots=True)
class _WorkerFailure:
    exception: str
    diagnostic: dict[str, object] | None
    image_format: str | None = None


def _worker_call(operation: Callable[..., _ResultT], args: tuple[object, ...]) -> _ResultT | _WorkerFailure:
    try:
        _initialize_worker()
    except Exception as error:
        diagnostic = snapshot_for(error) or snapshot("error_image_worker_error", phase="image_worker_initialization")
        return _WorkerFailure("ImageWorkerError", to_wire(diagnostic))
    try:
        return operation(*args)
    except Exception as error:
        allowed = (ConfigurationError, ImageDecodeError, ImageDimensionLimitError, UnsupportedImageFormatError)
        name = type(error).__name__ if type(error) in allowed else "ImageDecodeError"
        image_format = _public(error.image_format, "format") if isinstance(error, UnsupportedImageFormatError) else None
        return _WorkerFailure(
            name, to_wire(snapshot_for(error)), image_format if isinstance(image_format, str) else None
        )


class ImageProcessor:
    """Run all Pillow work in one service-owned, long-lived worker process."""

    def __init__(self) -> None:
        self._lifecycle = threading.Condition()
        self._closed = False
        self._busy = False
        self._executor: ProcessPoolExecutor | None = ProcessPoolExecutor(max_workers=1)

    def process(
        self,
        data: bytes,
        *,
        source_url: str,
        content_type: str,
        options: ImageEncodingOptions | None = None,
        max_pixels: int | None = None,
    ) -> tuple[bytes, str]:
        return self._submit(
            _process_image,
            data,
            source_url,
            content_type,
            options or ImageEncodingOptions(),
            max_pixels,
        )

    def inspect(self, data: bytes, *, max_pixels: int | None = None) -> str:
        """Validate image bytes and return their detected MIME type without encoding."""
        return self._submit(_inspect_image, data, max_pixels)

    def describe(self, data: bytes, *, max_pixels: int | None = None) -> ImageDescription:
        """Read format and display dimensions without re-encoding."""
        return self._submit(_describe_image, data, max_pixels)

    def close(self) -> None:
        with self._lifecycle:
            if self._closed:
                return
            self._closed = True
            self._lifecycle.notify_all()
            self._lifecycle.wait_for(lambda: not self._busy)
            executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

    def __enter__(self) -> ImageProcessor:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _submit(self, operation: Callable[..., _ResultT], *args: object) -> _ResultT:
        # A broken pool fails every submitted future, including work the child
        # never started. Keep waiting requests outside the pool.
        with self._lifecycle:
            self._lifecycle.wait_for(lambda: self._closed or not self._busy)
            self._require_open()
            self._busy = True
        try:
            result = self._run(operation, args)
        finally:
            with self._lifecycle:
                self._busy = False
                self._lifecycle.notify_all()
        if isinstance(result, _WorkerFailure):
            diagnostic = from_wire(result.diagnostic)
            constructors = {
                "ConfigurationError": ConfigurationError,
                "ImageDecodeError": ImageDecodeError,
                "ImageDimensionLimitError": ImageDimensionLimitError,
                "ImageWorkerError": ImageWorkerError,
            }
            error = (
                UnsupportedImageFormatError(result.image_format or "unknown")
                if result.exception == "UnsupportedImageFormatError"
                else constructors.get(result.exception, ImageDecodeError)(
                    diagnostic.message if diagnostic is not None else "image worker operation failed"
                )
            )
            error._core_snapshot = diagnostic
            raise error
        return result

    def _require_open(self) -> None:
        if self._closed:
            raise classified(
                ImageProcessorClosedError("image processor is closed"),
                "core_image_processor_is_closed_3203c68a",
                {},
                phase="image_processing",
            )

    def _start(self, operation: Callable[..., _ResultT], args: tuple[object, ...]) -> Future[_ResultT | _WorkerFailure]:
        with self._lifecycle:
            self._require_open()
            if self._executor is None:
                self._executor = ProcessPoolExecutor(max_workers=1)
            return self._executor.submit(_worker_call, operation, args)

    def _run(self, operation: Callable[..., _ResultT], args: tuple[object, ...]) -> _ResultT | _WorkerFailure:
        try:
            try:
                future = self._start(operation, args)
            except BrokenProcessPool as error:
                self._discard_worker(error)
                # The first submit rejected the request before creating a future.
                try:
                    future = self._start(operation, args)
                except ImageProcessorClosedError:
                    raise error from None
            return future.result()
        except BrokenProcessPool as error:
            self._discard_worker(error)
            raise classified(
                ImageWorkerError("image worker process failed"),
                "core_image_worker_process_failed_1fcdbe35",
                {},
                phase="image_processing",
            ) from error

    def _discard_worker(self, error: BrokenProcessPool) -> None:
        with self._lifecycle:
            executor, self._executor = self._executor, None
        if executor is not None:
            try:
                executor.shutdown(wait=True, cancel_futures=True)
            except Exception as cleanup_error:
                relate(error, cleanup_error, phase="image_processing")


def _initialize_worker() -> None:
    from PIL import Image, ImageFile

    # The application owns dimension policy inside its isolated worker. The
    # parent process and other Pillow consumers retain their own global value.
    Image.MAX_IMAGE_PIXELS = None
    ImageFile.LOAD_TRUNCATED_IMAGES = False


def _process_image(
    data: bytes,
    source_url: str,
    content_type: str,
    options: ImageEncodingOptions,
    max_pixels: int | None,
) -> tuple[bytes, str]:
    _validate(options)
    try:
        with _open_verified(data, max_pixels) as image:
            frames = _decoded_frames(image, max_pixels)
            try:
                detected = (image.format or "").upper()
                requested = options.format.upper() if options.format else None
                source_format = _format_from_locator(source_url) or _format_from_content_type(content_type)
                # A locator suffix and Content-Type are hints; decoded bytes decide the final format.
                target = requested or (source_format if source_format == detected else detected) or detected
                if target not in _FORMAT_TO_EXTENSION:
                    raise UnsupportedImageFormatError(target)
                extension = _extension_for(options, target)
                if requested or extension != _FORMAT_TO_EXTENSION[target]:
                    return _encode_image(image, frames, options, target), extension
            except Exception:
                # Inspection used to finish before any encoding error surfaced.
                for _ in frames:
                    pass
                raise
            for _ in frames:
                pass
            return data, extension
    except (ConfigurationError, ImageDecodeError, ImageDimensionLimitError, UnsupportedImageFormatError):
        raise
    except Exception as exc:
        raise classified(
            ImageDecodeError("invalid image data"), "core_invalid_image_data_668f6d9f", {}, phase="image_encode"
        ) from exc


def _encode_image(image: Image.Image, frames: Iterator[None], options: ImageEncodingOptions, target: str) -> bytes:
    if options.exif and target not in {"JPEG", "PNG", "WEBP", "TIFF"}:
        raise classified(
            ConfigurationError(f"EXIF preservation is not supported for {target}"),
            "core_exif_preservation_is_not_supported_for_0b331cd3",
            {"format": target},
            phase="image_encode",
        )
    next(frames)
    animated = getattr(image, "n_frames", 1) > 1 and target in {"PNG", "WEBP", "TIFF", "GIF"}
    mode = "RGB" if target == "JPEG" else None
    if animated and target in {"PNG", "WEBP"}:
        mode = "RGBA"
    save_image, encoder_options = _encoding_frame(image, options, target, mode)
    if animated:
        durations = [image.info.get("duration", 0)]
        loop = image.info.get("loop")
        additional_frames = []
        for _ in frames:
            frame, _ = _encoding_frame(image, options, target, mode)
            additional_frames.append(frame)
            durations.append(image.info.get("duration", 0))
        encoder_options.update(save_all=True, append_images=additional_frames)
        if target != "TIFF":
            encoder_options["duration"] = durations
            if loop is not None:
                encoder_options["loop"] = loop
    else:
        for _ in frames:
            pass
    output = io.BytesIO()
    save_image.save(output, format=target, **encoder_options)
    return output.getvalue()


def _encoding_frame(
    image: Image.Image, options: ImageEncodingOptions, target: str, mode: str | None
) -> tuple[Image.Image, dict[str, object]]:
    from PIL import ImageOps

    encoder_options = _pillow_options(options, target)
    if options.exif:
        exif = image.getexif()
        if exif:
            encoder_options["exif"] = exif.tobytes()
        save_image = image.copy()
    else:
        # Keep the display orientation when removing its EXIF tag.
        oriented = ImageOps.exif_transpose(image)
        assert oriented is not None
        save_image = oriented
        save_image.info.pop("exif", None)
        save_image.info.pop("Raw profile type exif", None)
    if mode is not None:
        save_image = save_image.convert(mode)
    return save_image, encoder_options


def _open_verified(data: bytes, max_pixels: int | None) -> Image.Image:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            _check_dimensions(image.size, max_pixels)
            image.verify()
        return Image.open(io.BytesIO(data))
    except ImageDimensionLimitError:
        raise
    except Exception as exc:
        raise _inspection_error() from exc


def _decoded_frames(image: Image.Image, max_pixels: int | None) -> Iterator[None]:
    try:
        for index in range(getattr(image, "n_frames", 1)):
            image.seek(index)
            _check_dimensions(image.size, max_pixels)
            image.load()
            yield
    except ImageDimensionLimitError:
        raise
    except Exception as exc:
        raise _inspection_error() from exc


def _inspection_error() -> ImageDecodeError:
    return classified(
        ImageDecodeError("invalid image data"), "core_invalid_image_data_668f6d9f", {}, phase="image_inspect"
    )


def _inspect_image(data: bytes, max_pixels: int | None) -> str:
    from PIL import Image

    with _open_verified(data, max_pixels) as image:
        detected = Image.MIME.get(image.format or "", "application/octet-stream").lower()
        for _ in _decoded_frames(image, max_pixels):
            pass
        return detected


def _describe_image(data: bytes, max_pixels: int | None) -> ImageDescription:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            _check_dimensions(image.size, max_pixels)
            width, height = image.size
            if image.getexif().get(274) in {5, 6, 7, 8}:
                width, height = height, width
            return ImageDescription(
                (image.format or "").upper(),
                Image.MIME.get(image.format or "", "application/octet-stream").lower(),
                width,
                height,
            )
    except ImageDimensionLimitError:
        raise
    except Exception as exc:
        raise classified(
            ImageDecodeError("cannot determine image dimensions"),
            "core_cannot_determine_image_dimensions_cfca4457",
            {},
            phase="image_describe",
        ) from exc


def _format_from_locator(locator: str) -> str | None:
    """Use a locator suffix as a format hint without requiring an HTTP URL."""
    return _EXTENSION_TO_FORMAT.get(PurePosixPath(urlparse(locator).path).suffix.lower())


def _format_from_content_type(content_type: str) -> str | None:
    return _CONTENT_TYPE_TO_FORMAT.get(content_type.split(";", 1)[0].strip().lower())


def _extension_for(options: ImageEncodingOptions, image_format: str) -> str:
    if options.extension:
        ext = options.extension.lower()
        if not ext.startswith(".") or ext not in _EXTENSION_TO_FORMAT:
            raise classified(
                ConfigurationError(f"unsupported image extension: {options.extension}"),
                "core_unsupported_image_extension_699cd58c",
                {},
                phase="image_processing",
            )
        if _EXTENSION_TO_FORMAT[ext] != image_format:
            raise classified(
                ConfigurationError("extension must match the selected image format"),
                "core_extension_must_match_the_selected_image_format_6567ff2c",
                {},
                phase="image_processing",
            )
        return ext
    return _FORMAT_TO_EXTENSION[image_format]


def _validate(options: ImageEncodingOptions) -> None:
    if options.format and options.format.upper() not in _FORMAT_TO_EXTENSION:
        raise classified(
            ConfigurationError(f"unsupported image format: {options.format}"),
            "core_unsupported_image_format_216b1ff5",
            {},
            phase="image_options",
        )
    if options.quality is not None and not 0 <= options.quality <= 100:
        raise classified(
            ConfigurationError("quality must be between 0 and 100"),
            "core_quality_must_be_between_0_and_100_aa4065ea",
            {},
            phase="image_options",
        )
    if options.compress_level is not None and not 0 <= options.compress_level <= 9:
        raise classified(
            ConfigurationError("compress_level must be between 0 and 9"),
            "core_compress_level_must_be_between_0_and_9_3fa3f2cc",
            {},
            phase="image_options",
        )


def _check_dimensions(size: tuple[int, int], max_pixels: int | None) -> None:
    if max_pixels is not None and size[0] * size[1] > max_pixels:
        raise classified(
            ImageDimensionLimitError("image dimensions exceed the configured pixel limit"),
            "image_dimensions",
            {"width": size[0], "height": size[1], "max_pixels": max_pixels},
            phase="image_dimensions",
        )


def _pillow_options(options: ImageEncodingOptions, image_format: str) -> dict[str, object]:
    result: dict[str, object] = {}
    if options.quality is not None and image_format in {"JPEG", "WEBP"}:
        result["quality"] = options.quality
    if options.optimize is not None and image_format in {"JPEG", "PNG"}:
        result["optimize"] = options.optimize
    if options.progressive is not None and image_format == "JPEG":
        result["progressive"] = options.progressive
    if options.lossless is not None and image_format == "WEBP":
        result["lossless"] = options.lossless
    if options.compress_level is not None and image_format == "PNG":
        result["compress_level"] = options.compress_level
    return result
