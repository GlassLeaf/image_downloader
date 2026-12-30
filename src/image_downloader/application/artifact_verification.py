"""Offline, budgeted inspection of the final bytes of a single download run."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..configuration.models import AppConfig, VerificationOptions
from ..configuration.paths import resolve_paths
from ..exceptions import (
    ConfigurationError,
    ImageDecodeError,
    ImageDimensionLimitError,
    ImageWorkerError,
    StorageSafetyError,
)
from ..media.image_processor import ImageProcessor
from ..privacy.log_safety import safe_relative_path
from ..storage.filesystem import FileSystem
from ..storage.interprocess_lock import InterProcessFileLock, InterProcessLockError
from ..storage.path_safety import canonical_path
from ..storage.reading import has_missing_ancestor, stable_file
from .artifact_recording import DIRECTORY, matches

_LIMIT = 32 * 1024 * 1024


def selection(args: Any) -> VerificationOptions:
    values = {
        name: getattr(args, name) for name in VerificationOptions.model_fields if name.startswith(("min_", "max_"))
    }
    for name in ("decoded", "reencoded"):
        value = getattr(args, name)
        values[name] = None if value is None else value == "yes"
    return VerificationOptions(include=tuple(args.include), exclude=tuple(args.exclude), **values)


def enhanced(args: Any) -> bool:
    return bool(
        args.level
        or args.decode
        or args.input_file
        or args.changed_size
        or args.resume
        or args.max_seconds
        or args.max_read_bytes
        or selection(args) != VerificationOptions()
    )


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _batch(fs: FileSystem, base: Path, number: int, expected: str) -> list[dict[str, Any]]:
    data = fs.read_bytes_bounded(base / f"{number:06}.jsonl", _LIMIT)
    if _digest(data) != expected:
        raise ValueError("invalid batch")
    rows = [json.loads(line) for line in data.splitlines()]
    if not all(isinstance(row, dict) and isinstance(row.get("path", ""), str) for row in rows):
        raise ValueError("invalid record")
    for row in rows:
        name = row.get("path")
        if name is not None and (not name or safe_relative_path(str(fs.root / name), fs.root) != name):
            raise ValueError("invalid recorded name")
        if not all(
            type(row.get(key, 0)) is int and row.get(key, 0) >= 0 for key in ("bytes", "width", "height", "frames")
        ):
            raise ValueError("invalid numeric metadata")
        if any(type(row.get(key, False)) is not bool for key in ("decoded", "reencoded")):
            raise ValueError("invalid inspection metadata")
        if "sha256" in row and (not isinstance(row["sha256"], str) or len(row["sha256"]) != 64):
            raise ValueError("invalid hash")
    return rows


def _check_size(size: int, row: dict[str, Any], level: str, changed_size: bool) -> str | None:
    if size == 0:
        return "empty"
    if changed_size and size == row.get("bytes"):
        return "unchanged"
    if level == "presence":
        if changed_size:
            return "size_mismatch" if row.get("bytes") is not None else "no_baseline"
        return "ok"
    if row.get("bytes") is None:
        return "no_baseline"
    if size != row["bytes"]:
        return "size_mismatch"
    if level == "size":
        return "ok"
    expected = row.get("sha256")
    if not expected:
        return "no_baseline"
    return None


def _inspect(
    fs: FileSystem,
    row: dict[str, Any],
    args: Any,
    stats: dict[str, int],
    processor: ImageProcessor,
    config: AppConfig,
    decoded: set[str],
) -> str:
    path = Path(row["path"])
    if path.anchor or not path.parts or ".." in path.parts:
        return "unsafe_path"
    if path.parts[0].casefold() == DIRECTORY.name.casefold():
        return "unsafe_path"
    level = args.level or "hash"
    try:
        fs.validate_relative(path)
        with stable_file(fs, path) as stream:
            size = os.fstat(stream.fileno()).st_size
            verdict = _check_size(size, row, level, args.changed_size)
            if verdict:
                return verdict
            expected = row["sha256"]
            decode = args.decode == "all" or (
                args.decode == "unverified" and not row.get("decoded") and expected not in decoded
            )
            hasher = hashlib.sha256()
            buffer = bytearray() if decode and size <= config.network.max_response_bytes else None
            while block := stream.read(1024 * 1024):
                stats["bytes_read"] += len(block)
                hasher.update(block)
                if buffer is not None:
                    if len(buffer) + len(block) > size:
                        return "changed_during_read"
                    buffer.extend(block)
    except FileNotFoundError:
        return "missing"
    except (StorageSafetyError, OSError):
        return "missing" if has_missing_ancestor(fs, path) else "unreadable"
    if hasher.hexdigest() != expected:
        return "hash_mismatch"
    return _decode(buffer, expected, decode, args, stats, processor, config, decoded)


def _decode(
    buffer: bytearray | None,
    expected: str,
    decode: bool,
    args: Any,
    stats: dict[str, int],
    processor: ImageProcessor,
    config: AppConfig,
    decoded: set[str],
) -> str:
    if decode:
        if buffer is None:
            return "decode_limit"
        try:
            processor.inspect(bytes(buffer), max_pixels=config.media.max_image_pixels)
        except ImageDecodeError:
            return "decode_failed"
        except ImageDimensionLimitError:
            return "decode_limit"
        except ImageWorkerError:
            return "worker_error"
        decoded.add(expected)
        stats["decoded"] += 1
    elif args.decode == "unverified":
        stats["decode_reused"] += 1
    return "ok"


def _count(stats: dict[str, int], findings: list[dict[str, Any]], name: str | None, code: str) -> None:
    stats["checked"] += 1
    if code == "ok":
        stats["passed"] += 1
    elif code == "unchanged":
        stats["unchanged"] = stats.get("unchanged", 0) + 1
    else:
        failed = code in {"missing", "empty", "size_mismatch", "hash_mismatch", "decode_failed"}
        stats["failed" if failed else "unknown"] += 1
        if len(findings) < 1000:
            findings.append({"path": name, "code": code})


def _status(incomplete: bool, summary: dict[str, int]) -> str:
    if incomplete or summary["unknown"]:
        return "indeterminate"
    return "failed" if summary["failed"] else "passed"


def _restore(
    state: FileSystem, checkpoint: Path, key: str, index: dict[str, Any], resume: bool
) -> tuple[dict[str, int], list[dict[str, Any]], int]:
    labels = (
        "total",
        "selected",
        "excluded",
        "checked",
        "passed",
        "failed",
        "unknown",
        "bytes_read",
        "decoded",
        "decode_reused",
    )
    stats = dict.fromkeys(labels, 0)
    findings: list[dict[str, Any]] = []
    start = 0
    saved = json.loads(state.read_bytes_bounded(checkpoint, _LIMIT)) if resume and state.exists(checkpoint) else None
    if saved is not None:
        if not isinstance(saved, dict):
            raise ValueError("malformed progress")
        if saved["key"] != key or saved["count"] != index["count"]:
            raise ValueError("wrong checkpoint")
        stats, findings, start = saved["summary"], saved["issues"], saved["position"]
        if not isinstance(stats, dict) or not isinstance(findings, list):
            raise ValueError("invalid checkpoint data")
        if any(type(stats.get(label)) is not int or stats[label] < 0 for label in labels):
            raise ValueError("invalid checkpoint counters")
        if not all(isinstance(i, dict) and isinstance(i.get("code"), str) for i in findings):
            raise ValueError("invalid checkpoint issues")
        if start != stats["checked"] or not 0 <= start <= index["count"]:
            raise ValueError("invalid checkpoint")
    return stats, findings, start


def _budget_reached(args: Any, stats: dict[str, int], started: float, before: int, start: int) -> bool:
    if stats["checked"] <= start:
        return False
    return bool(
        (args.max_seconds and time.monotonic() - started >= args.max_seconds)
        or (args.max_read_bytes and stats["bytes_read"] - before >= args.max_read_bytes)
    )


def _selected(
    rows: list[dict[str, Any]], rules: VerificationOptions, single: str | None, seen: set[str]
) -> Iterator[tuple[dict[str, Any], bool | None]]:
    for row in rows:
        name = row.get("path")
        if single and name != single:
            continue
        selected = matches(row, rules) if name else None
        if selected is False:
            continue
        identity = name or f"<redacted:{len(seen)}>"
        if identity in seen:
            raise ValueError("ambiguous duplicate path")
        seen.add(identity)
        yield row, selected


def _scan(
    fs: FileSystem,
    state: FileSystem,
    base: Path,
    index: dict[str, Any],
    key: str,
    args: Any,
    config: AppConfig,
    started: float,
) -> dict[str, Any]:
    rules = selection(args)
    single = args.input_file.as_posix() if args.input_file else None
    checkpoint = Path("verification") / (key + ".json")
    cache = Path("verification") / (
        _digest((str(fs.root) + base.name + str(config.media.max_image_pixels)).encode()) + ".decoded.json"
    )
    stats, findings, start = _restore(state, checkpoint, key, index, args.resume)
    before = stats["bytes_read"]
    seen: set[str] = set()
    decoded = (
        set(json.loads(state.read_bytes_bounded(cache, _LIMIT)))
        if args.decode == "unverified" and state.exists(cache)
        else set()
    )
    previous = len(decoded)
    paused = False
    number = 0
    last_saved = start

    def save_progress() -> None:
        data = dict(key=key, count=index["count"], position=stats["checked"], summary=stats, issues=findings)
        state.write_bytes_atomic(checkpoint, json.dumps(data, separators=(",", ":")).encode())

    with ImageProcessor(timeout_seconds=config.media.worker_timeout_seconds) as worker:
        for part, digest in enumerate(index["parts"]):
            batch = _batch(fs, base, part, digest)
            for row, selected in _selected(batch, rules, single, seen):
                name = row.get("path")
                if len(seen) <= start or paused:
                    continue
                if _budget_reached(args, stats, started, before, start):
                    paused = True
                    continue
                if selected is None:
                    code = "unknown_selection"
                else:
                    code = _inspect(fs, row, args, stats, worker, config, decoded)
                _count(stats, findings, name, code)
            number += len(batch)
            if args.resume and not paused and stats["checked"] - last_saved >= 512:
                save_progress()
                last_saved = stats["checked"]
    if number != index["count"] or start > len(seen):
        raise ValueError("incomplete manifest")
    if single and not seen:
        findings.append({"path": None, "code": "not_in_manifest"})
        stats["unknown"] += 1
    stats["issues_omitted"] = max(0, stats["unknown"] + stats["failed"] - len(findings))
    stats.update(total=number, selected=len(seen), excluded=number - len(seen), remaining=len(seen) - stats["checked"])
    if args.decode == "unverified" and len(decoded) > previous:
        cache_data = json.dumps(sorted(decoded), separators=(",", ":")).encode()
        if len(cache_data) <= _LIMIT:
            state.write_bytes_atomic(cache, cache_data)
    if args.resume or args.max_seconds or args.max_read_bytes:
        if paused:
            save_progress()
        elif state.exists(checkpoint):
            state.write_bytes_atomic(checkpoint, b"null")
    stats["no_matches"] = int(not seen)
    status = _status(paused, stats)
    return dict(
        status=status,
        summary=stats,
        issues=findings,
        incomplete=paused,
        invocation_bytes=stats["bytes_read"] - before,
        elapsed_seconds=time.monotonic() - started,
    )


def verify_artifacts(root: Path, run_id: str, args: Any, config: AppConfig) -> dict[str, Any]:
    started = time.monotonic()
    if args.decode is None and args.level in (None, "hash"):
        args = replace(args, decode="unverified")
    try:
        canonical_path(root, "verification output root")
        fs = FileSystem(root)
        base = DIRECTORY / run_id
        if not fs.exists(base / "index.json"):
            return dict(
                status="indeterminate",
                summary={},
                issues=[{"code": "baseline_missing_or_incomplete"}],
                incomplete=False,
            )
        raw = fs.read_bytes_bounded(base / "index.json", _LIMIT)
        index = json.loads(raw)
        if not isinstance(index, dict) or index.get("version") != 1 or index.get("run_id") != run_id:
            raise ValueError("wrong verification run")
        if not isinstance(index.get("parts"), list) or type(index.get("count")) is not int:
            raise ValueError("unsupported index")
        scope = [
            str(root),
            _digest(raw),
            selection(args).model_dump(),
            args.input_file.as_posix() if args.input_file is not None else None,
            args.level,
            args.decode,
            args.changed_size,
            config.media.max_image_pixels,
        ]
        key = _digest(json.dumps(scope, sort_keys=True).encode())
        state = FileSystem(resolve_paths(config)["state"])
        lock_dir = state.ensure_directory("verification")
        with InterProcessFileLock(lock_dir / (run_id + ".lock"), timeout_seconds=0):
            return _scan(fs, state, base, index, key, args, config, started)
    except (OSError, ValueError, KeyError, TypeError, StorageSafetyError, ConfigurationError, InterProcessLockError):
        return dict(
            status="indeterminate", summary={}, issues=[{"code": "unavailable_or_invalid_record"}], incomplete=False
        )
