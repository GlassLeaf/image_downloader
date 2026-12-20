from __future__ import annotations

import hashlib
import os
import re
import stat
import sys
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path, PurePath
from typing import TextIO

from .._diagnostic import classified
from ..exceptions import StorageSafetyError
from ._path_limits import _component_limit, _path_errors

_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"}
_WINDOWS_CHARACTER_REPLACEMENTS = str.maketrans(
    {
        '"': "\u201d",
        "*": "\uff0a",
        "/": "\uff0f",
        ":": "\uff1a",
        "<": "\uff1c",
        ">": "\uff1e",
        "?": "\uff1f",
        "\\": "\uff3c",
        "|": "\uff5c",
    }
)


def safe_name(value: str) -> str:
    value = re.sub(r"[\x00-\x1f]", "_", value.translate(_WINDOWS_CHARACTER_REPLACEMENTS)).strip(" .")
    stem = value.split(".", 1)[0].upper()
    if stem in _RESERVED_NAMES or (stem[:3] in {"COM", "LPT"} and stem[3:].isdigit()):
        value = f"_{value}"
    return value or "download"


def safe_component(value: str, *, max_length: int | None = None) -> str:
    """Return one safe path component without adding a suffix absent a real collision."""
    result = safe_name(str(value))
    if max_length is None or len(result) <= max_length:
        return result
    digest = hashlib.sha256(result.encode("utf-8")).hexdigest()[:8]
    return result[: max_length - 9].rstrip(" .") + "_" + digest


class FileSystem:
    """A root-confined filesystem boundary for application-managed files.

    The caller supplies a trusted root. All subsequent operations require a relative
    path and reject symlinks and Windows reparse points beneath that root.
    """

    def __init__(self, root: Path) -> None:
        if not root.is_absolute():
            raise classified(
                ValueError("FileSystem root must be absolute"), "core_constraint_94c591bb7d84", phase="storage"
            )
        self.root = root

    def ensure_directory(self, relative: str | Path = Path(".")) -> Path:
        parts = self._parts(relative, allow_empty=True)
        with _path_errors(self.root, creating=True):
            self.root.mkdir(parents=True, exist_ok=True)
        self._assert_directory(self.root)
        current = self.root
        for part in parts:
            current = current / part
            state = self._lstat(current)
            if state is None:
                with _path_errors(current, creating=True):
                    current.mkdir(exist_ok=True)
            self._assert_directory(current)
        return current

    def path(self, relative: str | Path) -> Path:
        parts = self._parts(relative)
        return self.root.joinpath(*parts)

    def validate_relative(self, relative: str | Path) -> None:
        """Validate a managed relative path before probing an absent directory."""
        self._parts(relative)

    def shorten_component(self, value: str, *, parent: str | Path = ".") -> str:
        """Fit an already safe component to the parent's native name limit."""
        parts = self._parts(parent, allow_empty=True)
        return _component_limit(self.root.joinpath(*parts)).shorten(value)

    def exists(self, relative: str | Path) -> bool:
        if self._lstat(self.root) is None:
            return False
        path = self._prepare_file(relative, create_parent=False)
        state = self._lstat(path)
        if state is None:
            return False
        self._assert_regular(path, state)
        return True

    def collision_key(self, relative: str | Path) -> str:
        """Return a portable, case-insensitive key for an application path."""
        parts = self._parts(relative, allow_empty=True)
        return "/".join(unicodedata.normalize("NFC", part).casefold() for part in parts) or "."

    def child_paths(self, relative: str | Path = Path(".")) -> tuple[Path, ...]:
        """Return direct child spellings without following entries below a safe directory."""
        parts = self._parts(relative, allow_empty=True)
        directory = self.root.joinpath(*parts)
        self._assert_safe_ancestors(directory)
        parent = Path(*parts)
        return tuple(parent / item.name for item in sorted(directory.iterdir(), key=lambda item: item.name))

    def directory_state(self, relative: str | Path) -> os.stat_result | None:
        """Inspect a directory without creating or following any path components."""
        current = self.root
        for part in (".", *self._parts(relative)):
            current /= part
            state = self._lstat(current)
            if state is None:
                return None
            self._assert_directory(current)
        return state

    def regular_file_state(self, relative: str | Path) -> os.stat_result:
        return self._require_regular_file(self._prepare_file(relative, create_parent=False))

    def unlink_regular_file(self, relative: Path, *, expected: os.stat_result, parent_state: os.stat_result) -> None:
        path = self._prepare_file(relative, create_parent=False)
        self._require_regular_file(path)
        self._assert_same(path, expected)
        self._assert_same(path.parent, parent_state)
        path.unlink()

    def read_text(self, relative: str | Path, *, encoding: str = "utf-8") -> str:
        path = self._prepare_file(relative, create_parent=False)
        before = self._require_regular_file(path)
        value = path.read_text(encoding=encoding)
        self._assert_same(path, before)
        return value

    def read_bytes_bounded(self, relative: str | Path, limit: int) -> bytes:
        if limit < 0:
            raise classified(
                ValueError("byte limit must be non-negative"), "core_constraint_3a01c87e6af6", phase="storage"
            )
        path = self._prepare_file(relative, create_parent=False)
        before = self._require_regular_file(path)
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not self._same_state(opened, before):
                raise classified(
                    StorageSafetyError("storage file changed before read"),
                    "core_storage_file_changed_before_read_eb368fa1",
                    {},
                    phase="storage",
                )
            # Reading limit + 1 directly reserves that much memory even when
            # a regular file is tiny. Use the opened size as a hint, then keep
            # reading in bounded chunks if the file grew past the hint.
            initial_size = min(limit + 1, opened.st_size + 1)
            value = stream.read(initial_size)
            if len(value) == initial_size and len(value) <= limit:
                chunks = [value]
                remaining = limit + 1 - len(value)
                while remaining:
                    chunk = stream.read(min(remaining, 64 * 1024))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                value = b"".join(chunks)
        self._assert_safe_ancestors(path.parent)
        self._assert_same(path, before)
        if len(value) > limit:
            raise classified(
                StorageSafetyError("additional file exceeds the configured size limit"),
                "core_additional_file_exceeds_the_configured_size_limit_e3c389fd",
                {},
                phase="storage",
            )
        return value

    def write_bytes_atomic(
        self, relative: str | Path, data: bytes, *,
        prepare_temporary: Callable[[Path], None] | None = None,
    ) -> Path:
        """Write and flush a temporary file, optionally prepare it, then replace atomically."""
        return self._write_bytes_atomic(relative, data, overwrite=True, prepare_temporary=prepare_temporary)

    def write_bytes_atomic_new(self, relative: str | Path, data: bytes) -> Path:
        """Publish a fully flushed file atomically, refusing an existing name."""
        return self._write_bytes_atomic(relative, data, overwrite=False)

    def _write_bytes_atomic(
        self, relative: str | Path, data: bytes, *, overwrite: bool,
        prepare_temporary: Callable[[Path], None] | None = None,
    ) -> Path:
        path = self._prepare_file(relative, create_parent=True)
        existing = self._lstat(path)
        if existing is not None:
            self._assert_regular(path, existing)
        parent_state = self._lstat(path.parent)
        if parent_state is None:
            raise classified(
                StorageSafetyError("storage parent disappeared during write"),
                "core_storage_parent_disappeared_during_write_6eb5b499",
                {},
                phase="storage",
            )
        with _path_errors(path.parent / ".id-temporary", creating=True):
            fd, temporary = tempfile.mkstemp(prefix=".id-", dir=path.parent)
        owns_temporary = True
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if prepare_temporary is not None:
                prepare_temporary(Path(temporary))
            self._assert_same(path.parent, parent_state)
            self._assert_safe_ancestors(path.parent)
            current = self._lstat(path)
            if current is not None:
                self._assert_regular(path, current)
            with _path_errors(path, creating=True):
                if overwrite:
                    os.replace(temporary, path)
                    owns_temporary = False
                else:
                    os.link(temporary, path)
        except BaseException:
            if owns_temporary:
                try:
                    _remove_temporary(temporary)
                except BaseException:
                    pass  # Preserve the write failure even if cleanup is interrupted.
            raise
        if owns_temporary and not _remove_temporary(temporary):
            raise classified(
                StorageSafetyError("file was published but its temporary link could not be removed"),
                "core_file_was_published_but_its_temporary_link_could_not_be__c922ae5d",
                {},
                phase="storage",
            )
        return path

    def open_text_append(self, relative: str | Path, *, encoding: str = "utf-8", newline: str = "") -> TextIO:
        path = self._prepare_file(relative, create_parent=True)
        existing = self._lstat(path)
        if existing is not None:
            self._assert_regular(path, existing)
        parent_state = self._lstat(path.parent)
        if parent_state is None:
            raise classified(
                StorageSafetyError("storage parent disappeared during append"),
                "core_storage_parent_disappeared_during_append_a5b23de2",
                {},
                phase="storage",
            )
        with _path_errors(path, creating=True):
            descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        try:
            self._assert_same(path.parent, parent_state)
            opened = os.fstat(descriptor)
            current = self._lstat(path)
            if current is None or not self._same_state(opened, current) or self._is_unsafe(current):
                raise classified(
                    StorageSafetyError("storage file changed during append"),
                    "core_storage_file_changed_during_append_284d75a7",
                    {},
                    phase="storage",
                )
            return os.fdopen(descriptor, "a", encoding=encoding, newline=newline)
        except Exception:
            os.close(descriptor)
            raise

    def _prepare_file(self, relative: str | Path, *, create_parent: bool) -> Path:
        parts = self._parts(relative)
        parent = Path(*parts[:-1]) if len(parts) > 1 else Path(".")
        if create_parent:
            self.ensure_directory(parent)
        else:
            self._assert_safe_ancestors(self.root.joinpath(*parts[:-1]))
        return self.root.joinpath(*parts)

    def _parts(self, relative: str | Path, *, allow_empty: bool = False) -> tuple[str, ...]:
        candidate = PurePath(relative)
        if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
            if not (allow_empty and candidate.parts in {(), (".",)}):
                raise classified(
                    StorageSafetyError("storage path must be a non-empty relative path"),
                    "core_storage_path_must_be_a_non_empty_relative_path_52ddd124",
                    {},
                    phase="storage",
                )
        parts = tuple(part for part in candidate.parts if part != ".")
        if not parts and not allow_empty:
            raise classified(
                StorageSafetyError("storage path must be a non-empty relative path"),
                "core_storage_path_must_be_a_non_empty_relative_path_52ddd124",
                {},
                phase="storage",
            )
        for part in parts:
            if safe_name(part) != part:
                raise classified(
                    StorageSafetyError("storage path contains an unsafe component"),
                    "core_storage_path_contains_an_unsafe_component_b5d7f7e8",
                    {},
                    phase="storage",
                )
        return parts

    def _assert_safe_ancestors(self, path: Path) -> None:
        try:
            relative = path.relative_to(self.root)
        except ValueError as exc:
            raise classified(
                StorageSafetyError("storage path escapes root"),
                "core_storage_path_escapes_root_285ed987",
                {},
                phase="storage",
            ) from exc
        self._assert_directory(self.root)
        current = self.root
        for part in relative.parts:
            current = current / part
            self._assert_directory(current)

    def _require_regular_file(self, path: Path) -> os.stat_result:
        state = self._lstat(path)
        if state is None:
            raise FileNotFoundError(path)
        self._assert_regular(path, state)
        return state

    def _assert_directory(self, path: Path) -> None:
        state = self._lstat(path)
        if state is None or self._is_unsafe(state) or not stat.S_ISDIR(state.st_mode):
            raise classified(
                StorageSafetyError(f"storage directory is unsafe: {path}"),
                "core_storage_directory_is_unsafe_a120e875",
                {},
                phase="storage",
            )

    def _assert_regular(self, path: Path, state: os.stat_result) -> None:
        if self._is_unsafe(state) or not stat.S_ISREG(state.st_mode) or getattr(state, "st_nlink", 1) != 1:
            raise classified(
                StorageSafetyError(f"storage file is unsafe: {path}"),
                "core_storage_file_is_unsafe_f24a2976",
                {},
                phase="storage",
            )

    @staticmethod
    def _lstat(path: Path) -> os.stat_result | None:
        try:
            with _path_errors(path):
                return path.lstat()
        except FileNotFoundError:
            return None

    @staticmethod
    def _is_unsafe(state: os.stat_result) -> bool:
        return stat.S_ISLNK(state.st_mode) or bool(
            getattr(state, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        )

    def _assert_same(self, path: Path, expected: os.stat_result) -> None:
        current = self._lstat(path)
        if current is None or not self._same_state(current, expected) or self._is_unsafe(current):
            raise classified(
                StorageSafetyError("storage path changed during operation"),
                "core_storage_path_changed_during_operation_8ca26130",
                {},
                phase="storage",
            )

    @staticmethod
    def _same_state(left: os.stat_result, right: os.stat_result) -> bool:
        return left.st_dev == right.st_dev and left.st_ino == right.st_ino


def _remove_temporary(path: str) -> bool:
    """Remove only the temporary name owned by this write, retrying once."""
    interruption: BaseException | None = None
    removed = False
    for _ in range(2):
        try:
            os.unlink(path)
            removed = True
            break
        except FileNotFoundError:
            removed = True
            break
        except (OSError, ValueError):
            pass
        except BaseException as exc:
            interruption = exc
    if interruption is not None:
        raise interruption
    return removed


def atomic_write(path: Path, data: bytes, *, overwrite: bool = True) -> None:
    with _path_errors(path.parent, creating=True):
        path.parent.mkdir(parents=True, exist_ok=True)
    with _path_errors(path.parent / ".id-temporary", creating=True):
        fd, temporary = tempfile.mkstemp(prefix=".id-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        with _path_errors(path, creating=True):
            if overwrite:
                os.replace(temporary, path)
            elif sys.platform == "win32":
                # Windows rename refuses an existing destination and works without hard links.
                os.rename(temporary, path)
            else:
                os.link(temporary, path)
                os.unlink(temporary)
    except BaseException:
        try:
            os.unlink(temporary)
        except (OSError, ValueError):
            pass
        raise
