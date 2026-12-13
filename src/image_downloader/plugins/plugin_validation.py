"""Pure validation of plugin results, retaining plugin and hook error identity."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from urllib.parse import urlparse

from .._diagnostic import classified
from ..exceptions import PluginError
from ..immutable import freeze_plugin_data
from ..models import (
    AuthLease,
    AuthMode,
    Chapter,
    DownloadManifest,
    ImageArtifact,
    ImageFetchRequest,
    ImageResource,
    ImageSaveOptions,
    RequestSpec,
    UpdateCandidate,
    UpdateSnapshot,
    _validate_publication_fields,
)

_HTTP_METHOD = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def plugin_error(plugin_id: str, hook: str, message: str) -> PluginError:
    return classified(
        PluginError(f"{message} (plugin={plugin_id}, hook={hook})"),
        "plugin_hook_failed",
        {"plugin_id": plugin_id, "hook": hook},
        plugin_id=plugin_id,
        hook=hook,
        phase="plugin_contract",
    )


def validate_auth_data(plugin_id: str, hook: str, lease: AuthLease) -> None:
    if lease.public_data is not None:
        validate_plugin_data(plugin_id, hook, lease.public_data)


def validate_plugin_data(plugin_id: str, hook: str, data: Mapping[str, object]) -> None:
    try:
        freeze_plugin_data(data)
    except (TypeError, ValueError, RecursionError) as exc:
        raise classified(
            plugin_error(plugin_id, hook, "invalid structured plugin data"),
            "plugin_invalid_structured_plugin_data_e8d4e8c9",
            {},
            phase="plugin_contract",
        ) from exc


def validate_manifest(plugin_id: str, hook: str, value: object) -> None:
    if not isinstance(value, DownloadManifest):
        raise classified(
            plugin_error(plugin_id, hook, "inspect must return DownloadManifest"),
            "plugin_inspect_must_return_downloadmanifest_8c97a733",
            {},
            phase="plugin_contract",
        )
    validate_publication(plugin_id, hook, value)
    validate_plugin_data(plugin_id, hook, value.plugin_data)
    if not isinstance(value.title, str):
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned an invalid title"),
            "plugin_inspect_returned_an_invalid_title_91911081",
            {},
            phase="plugin_contract",
        )
    optional_text = (value.content_id, value.author, value.access, value.revision)
    if any(item is not None and not isinstance(item, str) for item in optional_text):
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned invalid manifest metadata"),
            "plugin_inspect_returned_invalid_manifest_metadata_5e228c7a",
            {},
            phase="plugin_contract",
        )
    if any(not isinstance(key, str) or not isinstance(item, str) for key, item in value.metadata.items()):
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned invalid manifest metadata"),
            "plugin_inspect_returned_invalid_manifest_metadata_5e228c7a",
            {},
            phase="plugin_contract",
        )
    if value.allow_empty_chapters is not None and not isinstance(value.allow_empty_chapters, bool):
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned invalid allow_empty_chapters"),
            "plugin_inspect_returned_invalid_allow_empty_chapters_812c5f7e",
            {},
            phase="plugin_contract",
        )
    for chapter_index, chapter in enumerate(value.chapters):
        if not isinstance(chapter, Chapter):
            raise classified(
                plugin_error(plugin_id, hook, f"inspect returned an invalid chapter at chapters[{chapter_index}]"),
                "plugin_inspect_returned_an_invalid_chapter_at_chapters_2c987b40",
                {"value0": chapter_index},
                phase="plugin_contract",
            )
        validate_chapter(plugin_id, hook, chapter, chapter_index)


def validate_chapter(plugin_id: str, hook: str, chapter: Chapter, chapter_index: int) -> None:
    validate_publication(plugin_id, hook, chapter)
    if chapter.page_url is not None:
        validate_http_url(plugin_id, hook, chapter.page_url, "inspect returned an invalid chapter page URL")
    validate_plugin_data(plugin_id, hook, chapter.plugin_data)
    if isinstance(chapter.number, bool) or not isinstance(chapter.number, int) or chapter.number < 0:
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned an invalid chapter number at chapters[{chapter_index}]"),
            "plugin_inspect_returned_an_invalid_chapter_number_at_ch_07410471",
            {"value0": chapter_index},
            phase="plugin_contract",
        )
    if not isinstance(chapter.title, str) or not isinstance(chapter.subtitle, str):
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned invalid chapter text at chapters[{chapter_index}]"),
            "plugin_inspect_returned_invalid_chapter_text_at_chapter_67621668",
            {"value0": chapter_index},
            phase="plugin_contract",
        )
    if chapter.chapter_id is not None and not isinstance(chapter.chapter_id, str):
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned an invalid chapter ID at chapters[{chapter_index}]"),
            "plugin_inspect_returned_an_invalid_chapter_id_at_chapte_954f478d",
            {"value0": chapter_index},
            phase="plugin_contract",
        )
    if chapter.allow_empty_images is not None and not isinstance(chapter.allow_empty_images, bool):
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned invalid allow_empty_images"),
            "plugin_inspect_returned_invalid_allow_empty_images_2b200ce4",
            {},
            phase="plugin_contract",
        )
    for image_index, image in enumerate(chapter.images):
        if not isinstance(image, ImageResource):
            path = f"chapters[{chapter_index}].images[{image_index}]"
            raise classified(
                plugin_error(plugin_id, hook, f"inspect returned an invalid image at {path}"),
                "plugin_inspect_returned_an_invalid_image_at_623eecf3",
                {"value0": path},
                phase="plugin_contract",
            )
        validate_image(plugin_id, hook, image, chapter_index, image_index)


def validate_publication(plugin_id: str, hook: str, value: Chapter | DownloadManifest) -> None:
    try:
        _validate_publication_fields(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise classified(
            plugin_error(plugin_id, hook, "inspect returned invalid publication fields"),
            "plugin_inspect_returned_invalid_publication_fields_0bf1e14c",
            {},
            phase="plugin_contract",
        ) from exc


def validate_image(plugin_id: str, hook: str, image: ImageResource, chapter_index: int, image_index: int) -> None:
    validate_plugin_data(plugin_id, hook, image.plugin_data)
    path = f"chapters[{chapter_index}].images[{image_index}]"
    validate_locator(plugin_id, hook, image.url, f"inspect returned an invalid image locator at {path}")
    if isinstance(image.index, bool) or not isinstance(image.index, int) or image.index < 0:
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned an invalid image index at {path}"),
            "plugin_inspect_returned_an_invalid_image_index_at_81e68759",
            {"value0": path},
            phase="plugin_contract",
        )
    if image.referer is not None:
        validate_http_url(plugin_id, hook, image.referer, f"inspect returned an invalid referer at {path}")
    validate_string_mapping(plugin_id, hook, image.headers, f"inspect returned invalid image headers at {path}")
    validate_string_mapping(plugin_id, hook, image.metadata, f"inspect returned invalid image metadata at {path}")
    if image.image_id is not None and not isinstance(image.image_id, str):
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned an invalid image ID at {path}"),
            "plugin_inspect_returned_an_invalid_image_id_at_a3119bd1",
            {"value0": path},
            phase="plugin_contract",
        )
    if image.original_filename is not None and (
        not isinstance(image.original_filename, str)
        or not image.original_filename.strip()
        or "/" in image.original_filename
        or "\\" in image.original_filename
    ):
        raise classified(
            plugin_error(plugin_id, hook, f"inspect returned an invalid original filename at {path}"),
            "plugin_inspect_returned_an_invalid_original_filename_at_fba1a387",
            {"value0": path},
            phase="plugin_contract",
        )


def validate_update_snapshot(plugin_id: str, hook: str, value: object) -> None:
    if not isinstance(value, UpdateSnapshot):
        raise classified(
            plugin_error(plugin_id, hook, "check_updates must return UpdateSnapshot"),
            "plugin_check_updates_must_return_updatesnapshot_bc84993c",
            {},
            phase="plugin_contract",
        )
    validate_http_url(plugin_id, hook, value.source_url, "check_updates returned an invalid source URL")
    if not isinstance(value.checked_at, datetime):
        raise classified(
            plugin_error(plugin_id, hook, "check_updates returned an invalid checked_at value"),
            "plugin_check_updates_returned_an_invalid_checked_at_val_741c0c36",
            {},
            phase="plugin_contract",
        )
    for index, candidate in enumerate(value.candidates):
        if not isinstance(candidate, UpdateCandidate):
            raise classified(
                plugin_error(plugin_id, hook, f"check_updates returned an invalid candidate at candidates[{index}]"),
                "plugin_check_updates_returned_an_invalid_candidate_at_c_e70db018",
                {"value0": index},
                phase="plugin_contract",
            )
        validate_http_url(
            plugin_id,
            hook,
            candidate.url,
            f"check_updates returned an invalid candidate URL at candidates[{index}]",
        )
        if candidate.content_id is not None and not isinstance(candidate.content_id, str):
            raise classified(
                plugin_error(plugin_id, hook, f"check_updates returned an invalid content ID at candidates[{index}]"),
                "plugin_check_updates_returned_an_invalid_content_id_at__41307ebd",
                {"value0": index},
                phase="plugin_contract",
            )
        if candidate.revision is not None and not isinstance(candidate.revision, str):
            raise classified(
                plugin_error(plugin_id, hook, f"check_updates returned an invalid revision at candidates[{index}]"),
                "plugin_check_updates_returned_an_invalid_revision_at_ca_2f07e71a",
                {"value0": index},
                phase="plugin_contract",
            )


def validate_request(plugin_id: str, hook: str, value: object, *, allow_none: bool) -> None:
    if value is None and allow_none:
        return
    if not isinstance(value, RequestSpec):
        expected = "RequestSpec or None" if allow_none else "RequestSpec"
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} must return {expected}"),
            "plugin_must_return_3991b650",
            {"value0": hook, "value1": expected},
            phase="plugin_contract",
        )
    validate_http_url(plugin_id, hook, value.url, f"{hook} returned an invalid request URL")
    if not isinstance(value.method, str) or _HTTP_METHOD.fullmatch(value.method) is None:
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned an invalid HTTP method"),
            "plugin_returned_an_invalid_http_method_6957a3b0",
            {"value0": hook},
            phase="plugin_contract",
        )
    validate_string_mapping(plugin_id, hook, value.headers, f"{hook} returned invalid request headers")
    validate_string_mapping(plugin_id, hook, value.cookies, f"{hook} returned invalid request cookies")
    validate_string_mapping(plugin_id, hook, value.query, f"{hook} returned invalid request query")
    validate_string_mapping(plugin_id, hook, value.form, f"{hook} returned invalid request form")
    if value.referer is not None:
        validate_http_url(plugin_id, hook, value.referer, f"{hook} returned an invalid referer")
    if not isinstance(value.auth, AuthMode) or not isinstance(value.retry_non_idempotent, bool):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned invalid request flags"),
            "plugin_returned_invalid_request_flags_d205fce6",
            {"value0": hook},
            phase="plugin_contract",
        )


def validate_image_fetch_request(plugin_id: str, hook: str, value: object, *, allow_none: bool) -> None:
    if value is None and allow_none:
        return
    if isinstance(value, ImageFetchRequest):
        validate_request(plugin_id, hook, value.request, allow_none=False)
        validate_string_mapping(plugin_id, hook, value.plugin_data, f"{hook} returned invalid plugin data")
        return
    if isinstance(value, RequestSpec):
        validate_request(plugin_id, hook, value, allow_none=False)
        return
    expected = "RequestSpec, ImageFetchRequest, or None" if allow_none else "RequestSpec or ImageFetchRequest"
    raise classified(
        plugin_error(plugin_id, hook, f"{hook} must return {expected}"),
        "plugin_must_return_3991b650",
        {"value0": hook, "value1": expected},
        phase="plugin_contract",
    )


def validate_artifact(plugin_id: str, hook: str, value: object) -> None:
    if not isinstance(value, ImageArtifact):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} must return ImageArtifact"),
            "plugin_must_return_imageartifact_44b750d8",
            {"value0": hook},
            phase="plugin_contract",
        )
    if not isinstance(value.data, bytes) or not isinstance(value.content_type, str):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned invalid image data"),
            "plugin_returned_invalid_image_data_f468c97d",
            {"value0": hook},
            phase="plugin_contract",
        )
    validate_locator(plugin_id, hook, value.source_url, f"{hook} returned an invalid source locator")
    if value.image_id is not None and not isinstance(value.image_id, str):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned an invalid image ID"),
            "plugin_returned_an_invalid_image_id_acff1fd8",
            {"value0": hook},
            phase="plugin_contract",
        )
    if value.extension is not None and not isinstance(value.extension, str):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned an invalid extension"),
            "plugin_returned_an_invalid_extension_dd6abf57",
            {"value0": hook},
            phase="plugin_contract",
        )
    if any(not isinstance(item, str) for item in value.history):
        raise classified(
            plugin_error(plugin_id, hook, f"{hook} returned an invalid history"),
            "plugin_returned_an_invalid_history_d59d734b",
            {"value0": hook},
            phase="plugin_contract",
        )


def validate_save_options(plugin_id: str, hook: str, value: object) -> None:
    if value is None:
        return
    if not isinstance(value, ImageSaveOptions):
        raise classified(
            plugin_error(plugin_id, hook, "image_save_options must return ImageSaveOptions or None"),
            "plugin_image_save_options_must_return_imagesaveoptions__debca6f2",
            {},
            phase="plugin_contract",
        )
    for name, minimum, maximum in (
        ("min_width", 1, None),
        ("min_height", 1, None),
        ("quality", 0, 100),
        ("compress_level", 0, 9),
    ):
        item = getattr(value, name)
        if item is not None and (type(item) is not int or item < minimum or (maximum is not None and item > maximum)):
            raise classified(
                plugin_error(plugin_id, hook, f"invalid save option: {name}"),
                "plugin_invalid_save_option_944ebcd5",
                {"value0": name},
                phase="plugin_contract",
            )
    for name in ("optimize", "progressive", "lossless", "exif"):
        item = getattr(value, name)
        if item is not None and not isinstance(item, bool):
            raise classified(
                plugin_error(plugin_id, hook, f"invalid save option: {name}"),
                "plugin_invalid_save_option_944ebcd5",
                {"value0": name},
                phase="plugin_contract",
            )


def validate_http_url(plugin_id: str, hook: str, value: object, message: str) -> None:
    if not isinstance(value, str):
        raise plugin_error(plugin_id, hook, message)
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise plugin_error(plugin_id, hook, message)


def validate_locator(plugin_id: str, hook: str, value: object, message: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise plugin_error(plugin_id, hook, message)


def validate_string_mapping(plugin_id: str, hook: str, value: object, message: str) -> None:
    if not isinstance(value, Mapping):
        raise plugin_error(plugin_id, hook, message)
    if any(not isinstance(key, str) or not isinstance(item, str) for key, item in value.items()):
        raise plugin_error(plugin_id, hook, message)
