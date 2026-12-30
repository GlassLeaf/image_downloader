"""Bind final image bytes to immutable, per-run verification records."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..configuration.models import VerificationOptions
from ..exceptions import ImageDecodeError, ImageDimensionLimitError
from ..media.image_processor import ImageProcessor
from ..privacy.log_safety import safe_relative_path
from ..storage.filesystem import FileSystem

DIRECTORY = Path("image-verification")
Evidence = dict[str, Any]


def matches(row: Evidence, rules: VerificationOptions) -> bool | None:
    path = row["path"]
    name = Path(path).name

    def match(pattern: str) -> bool:
        return fnmatchcase(path, pattern) or fnmatchcase(name, pattern)

    if any(map(match, rules.exclude)) or (rules.include and not any(map(match, rules.include))):
        return False
    unknown = False
    for key in ("reencoded", "decoded"):
        expected = getattr(rules, key)
        if expected is not None:
            if row.get(key) is None:
                unknown = True
            elif row[key] != expected:
                return False
    for key in ("bytes", "width", "height", "frames"):
        low, high = getattr(rules, "min_" + key), getattr(rules, "max_" + key)
        if low is None and high is None:
            continue
        value = row.get(key)
        if value is None:
            unknown = True
        elif (low is not None and value < low) or (high is not None and value > high):
            return False
    return None if unknown else True


def fingerprint(
    path: Path,
    data: bytes,
    facts: tuple[bool, bool, tuple[int, ...]],
    rules: VerificationOptions,
    processor: ImageProcessor,
    pixels: int | None,
) -> Evidence:
    encoded, decoded, dimensions = facts
    row: Evidence = dict(path=path.as_posix(), bytes=len(data), reencoded=encoded, decoded=decoded)
    if dimensions:
        row.update(zip(("width", "height", "frames"), dimensions, strict=True))
    selected = matches(row, rules)
    if selected is False:
        row["reason"] = "excluded"
        return row
    if rules.decode_before_save and not decoded:
        _, width, height, frames = processor.inspect_details(data, max_pixels=pixels)
        row.update(width=width, height=height, frames=frames, decoded=True)
        selected = matches(row, rules)
    if selected is None:
        try:
            width, height, frames = processor.measure(data, max_pixels=pixels)
            row.update(width=width, height=height, frames=frames)
            selected = matches(row, rules)
        except (ImageDecodeError, ImageDimensionLimitError):
            row["selection_notice"] = "metadata_unavailable"
    if selected is False:
        row["reason"] = "excluded"
    else:
        row["sha256"] = hashlib.sha256(data).hexdigest()
    return row


class RunRecords:
    """Publish bounded immutable batches; only the final index marks completion."""

    def __init__(self, fs: FileSystem, run_id: str) -> None:
        self.fs = fs
        self.id = run_id
        self.path = DIRECTORY / run_id
        self.batch: list[bytes] = []
        self.parts: list[str] = []
        self.count = 0

    def add(self, path: str, evidence: Evidence | None) -> None:
        relative = Path(path).relative_to(self.fs.root)
        self.fs.validate_relative(relative)
        value = relative.as_posix()
        if safe_relative_path(path, self.fs.root) != value:
            row = {"reason": "redacted"}
        else:
            row = dict(evidence or {"reason": "no_evidence"}, path=value)
        self.batch.append(json.dumps(row, separators=(",", ":")).encode() + b"\n")
        self.count += 1
        if len(self.batch) >= 512:
            self.flush()

    def flush(self) -> None:
        if self.batch:
            data = b"".join(self.batch)
            self.fs.write_bytes_atomic_new(self.path / f"{len(self.parts):06}.jsonl", data)
            self.parts.append(hashlib.sha256(data).hexdigest())
            self.batch.clear()

    def finish(self) -> None:
        self.flush()
        index = dict(version=1, run_id=self.id, count=self.count, parts=self.parts)
        self.fs.write_bytes_atomic_new(self.path / "index.json", json.dumps(index).encode())


_active: ContextVar[RunRecords | None] = ContextVar("artifact_run", default=None)


def record_image(path: str | None, evidence: Evidence | None) -> None:
    run = _active.get()
    if run is not None and path and evidence is not None:
        run.add(path, evidence)


@contextmanager
def recording(fs: FileSystem, rules: VerificationOptions, run_id: str | None = None) -> Iterator[str | None]:
    run = RunRecords(fs, run_id or str(uuid4())) if rules.enabled else None
    token = _active.set(run)
    try:
        yield run.id if run else None
        if run:
            run.finish()
    finally:
        _active.reset(token)
