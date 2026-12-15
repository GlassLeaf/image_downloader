"""Inventory and explicit cleanup of the dedicated workflow files in one profile."""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .._diagnostic import notice
from ..configuration.models import WorkflowHistory
from ..exceptions import InterProcessLockError, StorageSafetyError
from .filesystem import FileSystem
from .interprocess_lock import InterProcessFileLock, LockTimeoutError
from .workflow_history import RetentionStatus, retention_cutoff

_DIRECTORY = Path("logs/workflow")
_LOCK = Path("state/workflow-logs.lock")
_NAME = re.compile(
    r"(?P<started>[0-9]{8}T[0-9]{12}Z)_"
    r"(?P<run_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    r"(?:\.jsonl|\.log|_run[1-9][0-9]*\.plan\.json)"
)
_writer_owner: ContextVar[tuple[Path, asyncio.Task[object] | None] | None] = ContextVar(
    "workflow_log_writer_owner", default=None
)


@dataclass(frozen=True, slots=True)
class _LogFile:
    path: Path
    run_id: str
    started: datetime
    state: os.stat_result | None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class LogPruneEntry:
    path: str
    run_id: str
    size_bytes: int | None
    status: str
    reason: str | None = None


@dataclass(slots=True)
class LogPruneResult:
    dry_run: bool
    busy: bool = False
    files: list[LogPruneEntry] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return any(item.status == "failed" for item in self.files)


class WorkflowLogMaintenance:
    def __init__(self, profile_root: Path) -> None:
        self.filesystem = FileSystem(profile_root)

    def lock(self, *, shared: bool) -> InterProcessFileLock:
        self.filesystem.ensure_directory(_LOCK.parent)
        self.filesystem.exists(_LOCK)
        return InterProcessFileLock(
            self.filesystem.path(_LOCK),
            mode="shared" if shared else "exclusive",
            timeout_seconds=InterProcessFileLock.DEFAULT_TIMEOUT_SECONDS if shared else 0,
        )

    @asynccontextmanager
    async def writer(self) -> AsyncIterator[bool]:
        """Hold the profile guard through finalization, including any CLI correction."""
        owner = (self.filesystem.root, asyncio.current_task())
        if _writer_owner.get() == owner:
            yield False
            return
        lock = self.lock(shared=True)
        await lock.acquire_async()
        token = _writer_owner.set(owner)
        try:
            yield True
        finally:
            _writer_owner.reset(token)
            try:
                lock.release()
            except (InterProcessLockError, OSError) as error:
                notice(error, "workflow_log_maintenance")

    def _files(self, *, run_id: str | None = None, before: datetime | None = None) -> Iterator[_LogFile]:
        for path in self.filesystem.child_paths(_DIRECTORY):
            match = _NAME.fullmatch(path.name)
            if match is None or (run_id is not None and match["run_id"] != run_id):
                continue
            try:
                started = datetime.strptime(match["started"], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
            except ValueError:
                continue
            if before is not None and started >= before:
                continue
            try:
                state = self.filesystem.regular_file_state(path)
            except FileNotFoundError:
                continue
            except StorageSafetyError:
                yield _LogFile(path, match["run_id"], started, None, "unsafe file")
            except OSError:
                yield _LogFile(path, match["run_id"], started, None, "file could not be inspected")
            else:
                yield _LogFile(path, match["run_id"], started, state)

    def retention_status(self, policy: WorkflowHistory, *, now: datetime) -> tuple[RetentionStatus, str | None]:
        oldest: _LogFile | None = None
        size = 0
        if self.filesystem.directory_state(_DIRECTORY) is not None:
            for item in self._files():
                if item.state is None:
                    continue
                size += item.state.st_size
                if oldest is None or (item.started, item.run_id) < (oldest.started, oldest.run_id):
                    oldest = item
        return (
            RetentionStatus(
                expired=oldest is not None and oldest.started <= retention_cutoff(now, policy.max_age_days),
                over_limit=size > policy.max_size_bytes,
            ),
            oldest.run_id if oldest is not None else None,
        )

    def prune(self, *, run_id: str | None, before: datetime | None, dry_run: bool) -> LogPruneResult:
        if (run_id is None) == (before is None):
            raise ValueError("exactly one workflow log selector is required")
        result = LogPruneResult(dry_run)
        lock = self.lock(shared=False)
        try:
            lock.acquire()
        except LockTimeoutError:
            result.busy = True
            return result
        try:
            parent = self.filesystem.directory_state(_DIRECTORY)
            if parent is not None:
                for item in self._files(run_id=run_id, before=before):
                    result.files.append(self._prune_file(item, parent, dry_run=dry_run))
            return result
        finally:
            lock.release()

    def _prune_file(self, item: _LogFile, parent: os.stat_result, *, dry_run: bool) -> LogPruneEntry:
        path = item.path.as_posix()
        if item.state is None:
            return LogPruneEntry(path, item.run_id, None, "failed", item.error)
        size = item.state.st_size
        if dry_run:
            return LogPruneEntry(path, item.run_id, size, "would_delete")
        try:
            self.filesystem.unlink_regular_file(item.path, expected=item.state, parent_state=parent)
        except FileNotFoundError:
            return LogPruneEntry(path, item.run_id, size, "missing")
        except (OSError, StorageSafetyError):
            return LogPruneEntry(path, item.run_id, size, "failed", "file could not be safely deleted")
        return LogPruneEntry(path, item.run_id, size, "deleted")
