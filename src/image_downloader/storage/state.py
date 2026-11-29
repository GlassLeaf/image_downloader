"""Versioned, source-scoped persistence for per-profile update snapshots."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from .._diagnostic import classified
from ..exceptions import PluginError, UpdateStateError
from ..models import UpdateCandidate, UpdateChange, UpdateChangeKind, UpdateSnapshot
from .filesystem import FileSystem
from .interprocess_lock import InterProcessFileLock
from .source_identity import source_key
from .transactions import finish_transaction

_SCHEMA_VERSION = 2
_Record = dict[str, str | None]


@dataclass(slots=True)
class _SourceSnapshot:
    checked_at: str
    records: dict[str, _Record]


@dataclass(slots=True)
class _StateDocument:
    sources: dict[str, dict[str, _SourceSnapshot]] = field(default_factory=dict)
    legacy_records: dict[str, _Record] = field(default_factory=dict)


class UpdateState:
    def __init__(self, filesystem: FileSystem, *, lock_timeout_seconds: float = 30.0) -> None:
        self.filesystem = filesystem
        self.relative = Path("updates.json")
        self.lock_relative = Path("updates.lock")
        self.lock_timeout_seconds = lock_timeout_seconds

    def records(self) -> dict[str, _Record]:
        """Return legacy unscoped records for callers of the pre-v2 API."""
        return self._read().legacy_records

    def save(self, records: Mapping[str, Mapping[str, str | None]]) -> None:
        """Preserve the pre-v2 save API without discarding scoped snapshots."""
        with self._lock():
            document = self._read()
            document.legacy_records = self._parse_records(dict(records))
            self._write(document)

    def apply_snapshot(
        self,
        plugin_id: str,
        source_url: str,
        snapshot: UpdateSnapshot,
    ) -> tuple[UpdateChange, ...]:
        """Compare and atomically persist one requested feed without touching others."""
        with self._lock():
            return self._apply_snapshot_unlocked(plugin_id, source_url, snapshot)

    async def apply_snapshot_async(
        self,
        plugin_id: str,
        source_url: str,
        snapshot: UpdateSnapshot,
    ) -> tuple[UpdateChange, ...]:
        """Finish a started state transaction before cancellation leaves its lock."""
        return await finish_transaction(partial(self.apply_snapshot, plugin_id, source_url, snapshot))

    def _apply_snapshot_unlocked(
        self,
        plugin_id: str,
        source_url: str,
        snapshot: UpdateSnapshot,
    ) -> tuple[UpdateChange, ...]:
        document = self._read()
        plugin_sources = document.sources.setdefault(plugin_id, {})
        key = source_key(source_url)
        source_exists = key in plugin_sources
        previous = plugin_sources[key].records if source_exists else {}
        current: dict[str, _Record] = {}
        changes: list[UpdateChange] = []
        for candidate in snapshot.candidates:
            identity = self._identity(candidate)
            if identity in current:
                raise classified(
                    PluginError("check_updates returned duplicate candidate identities"),
                    "core_check_updates_returned_duplicate_candidate_identities_2eae857c",
                    {},
                    phase="storage",
                )
            old = previous.get(identity)
            if old is None and not source_exists:
                old = self._legacy_match(document.legacy_records, plugin_id, candidate)
            if old is None:
                changes.append(
                    UpdateChange(UpdateChangeKind.ADDED, candidate.url, candidate.content_id, candidate.revision)
                )
            elif old["url"] != candidate.url or old["revision"] != candidate.revision:
                changes.append(
                    UpdateChange(UpdateChangeKind.CHANGED, candidate.url, candidate.content_id, candidate.revision)
                )
            current[identity] = {
                "url": candidate.url,
                "revision": candidate.revision,
                "content_id": candidate.content_id,
            }
        for identity, old in previous.items():
            if identity not in current:
                changes.append(
                    UpdateChange(
                        UpdateChangeKind.REMOVED,
                        old["url"] or "",
                        old["content_id"],
                        old["revision"],
                    )
                )
        plugin_sources[key] = _SourceSnapshot(snapshot.checked_at.isoformat(), current)
        self._write(document)
        return tuple(changes)

    def validate(self) -> None:
        """Read and validate without migrating or updating history."""
        with self._lock():
            self._read()

    def _lock(self) -> InterProcessFileLock:
        self.filesystem.ensure_directory()
        self.filesystem.exists(self.lock_relative)  # Reject an existing symlink/reparse point.
        return InterProcessFileLock(self.filesystem.path(self.lock_relative), timeout_seconds=self.lock_timeout_seconds)

    @staticmethod
    def _identity(candidate: UpdateCandidate) -> str:
        if candidate.content_id:
            return f"id:{candidate.content_id}"
        return f"url:{candidate.url}"

    @staticmethod
    def _legacy_match(records: Mapping[str, _Record], plugin_id: str, candidate: UpdateCandidate) -> _Record | None:
        legacy_key = f"{plugin_id}:{candidate.content_id or candidate.url}"
        old = records.get(legacy_key)
        if old is not None and old["url"] == candidate.url and old["content_id"] == candidate.content_id:
            return old
        return None

    def _read(self) -> _StateDocument:
        if not self.filesystem.exists(self.relative):
            return _StateDocument()
        try:
            payload = json.loads(self.filesystem.read_text(self.relative))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise classified(
                UpdateStateError("update state cannot be read"),
                "core_update_state_cannot_be_read_a7640db1",
                {},
                phase="storage",
            ) from exc
        if not isinstance(payload, dict):
            raise classified(
                UpdateStateError("update state has an invalid schema"),
                "core_update_state_has_an_invalid_schema_e26807b9",
                {},
                phase="storage",
            )
        version = payload.get("schema_version", 1)
        if type(version) is not int or version not in {1, _SCHEMA_VERSION}:
            raise classified(
                UpdateStateError("update state schema version is unsupported"),
                "core_update_state_schema_version_is_unsupported_bce42c6c",
                {},
                phase="storage",
            )
        if version == 1:
            return _StateDocument(legacy_records=self._parse_records(payload.get("records")))
        sources = payload.get("sources")
        if not isinstance(sources, dict):
            raise classified(
                UpdateStateError("update state has an invalid schema"),
                "core_update_state_has_an_invalid_schema_e26807b9",
                {},
                phase="storage",
            )
        legacy = self._parse_records(payload.get("legacy_records", {}))
        parsed: dict[str, dict[str, _SourceSnapshot]] = {}
        for plugin_id, source_values in sources.items():
            if not isinstance(plugin_id, str) or not isinstance(source_values, dict):
                raise classified(
                    UpdateStateError("update state has an invalid source"),
                    "core_update_state_has_an_invalid_source_cf4d42ad",
                    {},
                    phase="storage",
                )
            parsed_sources: dict[str, _SourceSnapshot] = {}
            for source_url, source_value in source_values.items():
                if not isinstance(source_url, str) or not isinstance(source_value, dict):
                    raise classified(
                        UpdateStateError("update state has an invalid source"),
                        "core_update_state_has_an_invalid_source_cf4d42ad",
                        {},
                        phase="storage",
                    )
                checked_at = source_value.get("checked_at")
                if not isinstance(checked_at, str):
                    raise classified(
                        UpdateStateError("update state has an invalid source"),
                        "core_update_state_has_an_invalid_source_cf4d42ad",
                        {},
                        phase="storage",
                    )
                parsed_sources[source_url] = _SourceSnapshot(
                    checked_at,
                    self._parse_records(source_value.get("records")),
                )
            parsed[plugin_id] = parsed_sources
        return _StateDocument(parsed, legacy)

    @staticmethod
    def _parse_records(raw: Any) -> dict[str, _Record]:
        if not isinstance(raw, dict):
            raise classified(
                UpdateStateError("update state has an invalid schema"),
                "core_update_state_has_an_invalid_schema_e26807b9",
                {},
                phase="storage",
            )
        records: dict[str, _Record] = {}
        for key, value in raw.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                raise classified(
                    UpdateStateError("update state has an invalid record"),
                    "core_update_state_has_an_invalid_record_ff217f40",
                    {},
                    phase="storage",
                )
            fields = {name: value.get(name) for name in ("url", "revision", "content_id")}
            if any(item is not None and not isinstance(item, str) for item in fields.values()):
                raise classified(
                    UpdateStateError("update state has an invalid record"),
                    "core_update_state_has_an_invalid_record_ff217f40",
                    {},
                    phase="storage",
                )
            records[key] = fields
        return records

    def _write(self, document: _StateDocument) -> None:
        sources = {
            plugin_id: {
                source_url: {"checked_at": source.checked_at, "records": source.records}
                for source_url, source in plugin_sources.items()
            }
            for plugin_id, plugin_sources in document.sources.items()
        }
        self.filesystem.write_bytes_atomic(
            self.relative,
            json.dumps(
                {
                    "schema_version": _SCHEMA_VERSION,
                    "checked_at": datetime.now(UTC).isoformat(),
                    "sources": sources,
                    "legacy_records": document.legacy_records,
                },
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8"),
        )
