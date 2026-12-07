"""Canonical plugin bytes and safe regular-file access."""

from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path
from typing import Any, Literal, cast

from .._diagnostic import classified
from ..exceptions import PluginError
from ..immutable import thaw_json

FileHash = Literal["sha256", "sha512"]


def canonical_rfc8785(value: object) -> bytes:
    """RFC 8785 bytes for the explicitly identified detached format only."""
    import rfc8785

    return rfc8785.dumps(cast(Any, thaw_json(value)))


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def strict_json_loads(value: str) -> object:
    def invalid_constant(value: str) -> object:
        raise ValueError("non-finite JSON number")

    return json.loads(value, object_pairs_hook=_unique_object, parse_constant=invalid_constant)


def canonical_jcs(value: object) -> bytes:
    """Canonical JSON bytes for the restricted JSON manifest schema."""
    return json.dumps(
        thaw_json(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def hash_file_bytes(value: bytes, algorithm: FileHash) -> str:
    return hashlib.new(algorithm, value).hexdigest()


def _is_link(path: Path) -> bool:
    try:
        state = path.lstat()
    except OSError as exc:
        raise classified(
            PluginError(f"cannot inspect plugin path: {path}"),
            "core_cannot_inspect_plugin_path_070df0c2",
            {},
            phase="plugin_management",
        ) from exc
    return stat.S_ISLNK(state.st_mode) or bool(
        getattr(state, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _require_regular(path: Path, message: str) -> None:
    state = path.lstat()
    if _is_link(path) or not stat.S_ISREG(state.st_mode) or state.st_nlink != 1:
        raise PluginError(message)


def _read_json(path: Path) -> object:
    _require_regular(path, "plugin metadata must be a regular non-link file")
    try:
        return strict_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise classified(
            PluginError("plugin JSON is invalid"), "core_plugin_json_is_invalid_c56b5d8e", {}, phase="plugin_management"
        ) from exc
