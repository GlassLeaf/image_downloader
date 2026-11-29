"""Profile-wide, atomically merged workflow summaries and retention."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from .._diagnostic import classified
from ..configuration.models import WorkflowHistory as HistoryPolicy
from ..exceptions import UpdateStateError
from ..immutable import thaw_json
from ..models import WorkflowPruneResult, WorkflowRunRecord
from .filesystem import FileSystem
from .interprocess_lock import InterProcessFileLock


def run_payload(record: WorkflowRunRecord) -> dict[str, object]:
    return {
        "run_id": record.run_id,
        "plugin_id": record.plugin_id,
        "feed_key": record.feed_key,
        "source_url": record.source_url,
        "started_at": record.started_at.isoformat(),
        "ended_at": record.ended_at.isoformat(),
        "exit_code": record.exit_code,
        "details": thaw_json(record.details),
    }


def _encode_record(record: WorkflowRunRecord) -> bytes:
    return json.dumps(
        run_payload(record),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _assemble(records: list[bytes]) -> bytes:
    return b'{"schema_version":2,"runs":[' + b",".join(records) + b"]}"


def encode_records(records: list[WorkflowRunRecord]) -> bytes:
    return _assemble([_encode_record(record) for record in records])


@dataclass(frozen=True, slots=True)
class _EncodedRun:
    record: WorkflowRunRecord
    payload: bytes


def parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise classified(ValueError("invalid timestamp"), "state_38e47d919748", phase="state_read")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise classified(ValueError("invalid timestamp"), "state_38e47d919748", phase="state_read") from error
    if parsed.tzinfo is None:
        raise classified(ValueError("timestamp needs a timezone"), "state_cd8940cb2673", phase="state_read")
    return parsed.astimezone(UTC)


def _record(value: Any) -> WorkflowRunRecord:
    if not isinstance(value, dict) or set(value) != {
        "run_id",
        "plugin_id",
        "feed_key",
        "source_url",
        "started_at",
        "ended_at",
        "exit_code",
        "details",
    }:
        raise classified(ValueError("invalid run"), "state_8bed1da4f563", phase="state_read")
    if not isinstance(value["run_id"], str) or str(UUID(value["run_id"])) != value["run_id"]:
        raise classified(ValueError("invalid run ID"), "state_f2fc3baf4700", phase="state_read")
    if value["plugin_id"] is not None and (not isinstance(value["plugin_id"], str) or not value["plugin_id"]):
        raise classified(ValueError("invalid plugin ID"), "state_1ae8d4345c6f", phase="state_read")
    key = value["feed_key"]
    if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise classified(ValueError("invalid feed key"), "state_404544115c3c", phase="state_read")
    if not isinstance(value["source_url"], str) or not value["source_url"]:
        raise classified(ValueError("invalid source URL"), "state_f94adec9f223", phase="state_read")
    if type(value["exit_code"]) is not int or value["exit_code"] not in {0, 1, 2, 3, 4, 5, 130}:
        raise classified(ValueError("invalid exit code"), "state_abd1f28367d5", phase="state_read")
    details = _details(value["details"])
    if parse_time(value["ended_at"]) < parse_time(value["started_at"]):
        raise classified(ValueError("end precedes start"), "state_977450131338", phase="state_read")
    return WorkflowRunRecord(
        value["run_id"],
        value["plugin_id"],
        key,
        value["source_url"],
        parse_time(value["started_at"]),
        parse_time(value["ended_at"]),
        value["exit_code"],
        details,
    )


def _details(details: Any) -> dict[str, Any]:
    from .workflow_history_schema import HistoryDetails

    return HistoryDetails.model_validate(details).model_dump()


def _cutoff(now: datetime, days: int) -> datetime:
    try:
        return now - timedelta(days=days)
    except OverflowError:
        return datetime.min.replace(tzinfo=UTC)


class WorkflowHistoryStore:
    def __init__(self, filesystem: FileSystem, policy: HistoryPolicy, *, lock_timeout_seconds: float = 30.0) -> None:
        self.filesystem, self.policy = filesystem, policy
        self.lock_timeout_seconds = lock_timeout_seconds
        self.relative = Path("workflow-history.json")

    def lock(self) -> InterProcessFileLock:
        self.filesystem.ensure_directory()
        relative = Path("workflow-history.lock")
        self.filesystem.exists(relative)
        return InterProcessFileLock(self.filesystem.path(relative), timeout_seconds=self.lock_timeout_seconds)

    def _read(self) -> tuple[list[WorkflowRunRecord], int]:
        if not self.filesystem.exists(self.relative):
            return [], 0
        try:
            text = self.filesystem.read_text(self.relative)
            value = json.loads(text, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
            if not isinstance(value, dict) or set(value) != {"schema_version", "runs"}:
                raise classified(ValueError("invalid document"), "state_df2ee7b049a6", phase="state_read")
            if type(value["schema_version"]) is not int or value["schema_version"] not in {1, 2}:
                raise classified(ValueError("unsupported schema"), "state_cc544b47698c", phase="state_read")
            if not isinstance(value["runs"], list):
                raise classified(ValueError("invalid runs"), "state_7c6a851908d8", phase="state_read")
            records = [_record(r) for r in value["runs"]]
            if len({r.run_id for r in records}) != len(records):
                raise classified(ValueError("duplicate run IDs"), "state_6468c2fdd423", phase="state_read")
            records.sort(key=lambda r: (r.ended_at, r.run_id))
            # read_text normalizes CRLF; retention measures the actual stored UTF-8 bytes.
            return records, self.filesystem.path(self.relative).stat().st_size
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            raise classified(
                UpdateStateError("workflow history has an invalid schema or cannot be read"),
                "core_workflow_history_has_an_invalid_schema_or_cannot_be_rea_1cd791c4",
                {},
                phase="state_read",
            ) from exc

    def visible(self, now: datetime | None = None) -> list[WorkflowRunRecord]:
        with self.lock():
            records, _ = self._read()
        cutoff = _cutoff(now or datetime.now(UTC), self.policy.max_age_days)
        return [r for r in records if r.ended_at > cutoff]

    def _retain(
        self, records: list[_EncodedRun], now: datetime, *, incoming: _EncodedRun | None = None
    ) -> tuple[list[_EncodedRun], int]:
        cutoff = _cutoff(now, self.policy.max_age_days)
        retained = [r for r in records if r.record.ended_at > cutoff]
        expired = len(records) - len(retained)
        envelope_size = len(_assemble([]))
        oversized = incoming is not None and envelope_size + len(incoming.payload) > self.policy.max_size_bytes
        if not oversized:
            sizes = [len(r.payload) for r in retained]
            total = envelope_size + sum(sizes) + max(0, len(retained) - 1)
            first = 0
            while len(retained) - first > 1 and total > self.policy.max_size_bytes:
                total -= sizes[first] + 1
                first += 1
            retained = retained[first:]
        return retained, expired

    def _write(self, payload: bytes) -> None:
        try:
            self.filesystem.write_bytes_atomic(self.relative, payload)
        except OSError as exc:
            raise classified(
                UpdateStateError("workflow history cannot be saved"),
                "core_workflow_history_cannot_be_saved_d2c9db91",
                {},
                phase="state_read",
            ) from exc

    def _save_records(self, records: list[WorkflowRunRecord], incoming: WorkflowRunRecord, now: datetime) -> bool:
        encoded = [_EncodedRun(record, _encode_record(record)) for record in records]
        item = next(item for item in encoded if item.record.run_id == incoming.run_id)
        retained, _ = self._retain(encoded, now, incoming=item)
        payload = _assemble([item.payload for item in retained])
        self._write(payload)
        return len(payload) > self.policy.max_size_bytes

    def save(self, record: WorkflowRunRecord, *, now: datetime | None = None) -> bool:
        with self.lock():
            records, _ = self._read()
            records = [r for r in records if r.run_id != record.run_id]
            records.append(record)
            records.sort(key=lambda r: (r.ended_at, r.run_id))
            return self._save_records(records, record, now or datetime.now(UTC))

    def revise(self, run_id: str, details: dict[str, object], exit_code: int) -> bool:
        with self.lock():
            records, _ = self._read()
            old = next((r for r in records if r.run_id == run_id), None)
            if old is None:
                raise classified(
                    UpdateStateError("workflow run is no longer stored"),
                    "core_workflow_run_is_no_longer_stored_69b3b750",
                    {},
                    phase="state_read",
                )
            record = replace(old, details=details, exit_code=exit_code, ended_at=max(old.started_at, datetime.now(UTC)))
            records = [r for r in records if r.run_id != run_id] + [record]
            records.sort(key=lambda r: (r.ended_at, r.run_id))
            return self._save_records(records, record, datetime.now(UTC))

    def prune(self, *, dry_run: bool = False, now: datetime | None = None) -> WorkflowPruneResult:
        with self.lock():
            records, before = self._read()
            encoded = [_EncodedRun(record, _encode_record(record)) for record in records]
            retained, expired = self._retain(encoded, now or datetime.now(UTC))
            ids = {r.record.run_id for r in retained}
            deleted = tuple(r.run_id for r in records if r.run_id not in ids)
            payload = _assemble([item.payload for item in retained])
            after = len(payload) if before else 0
            if not dry_run and before:
                self._write(payload)
            return WorkflowPruneResult(deleted, before, after, expired, after > self.policy.max_size_bytes, dry_run)
