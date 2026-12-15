from __future__ import annotations

import multiprocessing
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from image_downloader.configuration.models import WorkflowHistory
from image_downloader.storage.workflow_log_maintenance import WorkflowLogMaintenance


def files_for(profile, started, *suffixes):
    logs = profile / "logs" / "workflow"
    logs.mkdir(parents=True, exist_ok=True)
    run_id = str(uuid4())
    prefix = f"{started:%Y%m%dT%H%M%S%fZ}_{run_id}"
    paths = tuple(logs / (prefix + suffix) for suffix in suffixes)
    for path in paths:
        path.write_bytes(b"abcd")
    return run_id, paths


def test_retention_counts_all_formats_and_checks_age_and_size_independently(tmp_path):
    now = datetime(2026, 12, 15, tzinfo=UTC)
    run_id, paths = files_for(tmp_path, now - timedelta(days=90), ".jsonl", ".log", "_run1.plan.json")
    maintenance = WorkflowLogMaintenance(tmp_path)
    (paths[0].parent / "unrelated.log").write_bytes(b"unrelated data")
    os.utime(paths[0], (now.timestamp(), now.timestamp()))

    age_only, oldest = maintenance.retention_status(WorkflowHistory(max_size_bytes=12), now=now)
    assert oldest == run_id and age_only.expired and not age_only.over_limit
    size_only, _ = maintenance.retention_status(WorkflowHistory(max_size_bytes=11), now=now - timedelta(microseconds=1))
    assert size_only.over_limit and not size_only.expired
    assert all(path.read_bytes() == b"abcd" for path in paths)


def test_partial_removal_reports_the_failure_and_retries_the_remainder(tmp_path, monkeypatch):
    run_id, (first, second) = files_for(tmp_path, datetime.now(UTC), ".jsonl", "_run1.plan.json")
    maintenance = WorkflowLogMaintenance(tmp_path)
    original = maintenance.filesystem.unlink_regular_file

    def deny_one(relative, **kwargs):
        if relative.name == second.name:
            raise PermissionError
        original(relative, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(maintenance.filesystem, "unlink_regular_file", deny_one)
        report = maintenance.prune(run_id=run_id, before=None, dry_run=False)
    assert report.failed
    assert {entry.status for entry in report.files} == {"deleted", "failed"}
    assert not first.exists() and second.exists()
    retry = maintenance.prune(run_id=run_id, before=None, dry_run=False)
    assert [entry.status for entry in retry.files] == ["deleted"] and not second.exists()


def test_managed_name_cannot_delete_a_hardlink(tmp_path):
    run_id, (path,) = files_for(tmp_path, datetime.now(UTC), ".log")
    other = tmp_path / "unrelated.txt"
    os.link(path, other)
    report = WorkflowLogMaintenance(tmp_path).prune(run_id=run_id, before=None, dry_run=False)
    assert report.failed and report.files[0].reason == "unsafe file"
    assert path.read_bytes() == other.read_bytes() == b"abcd"


def _hold_writer(profile, ready, release):
    with WorkflowLogMaintenance(Path(profile)).lock(shared=True):
        ready.set()
        if not release.wait(25):
            raise RuntimeError("writer release signal was not delivered")


@pytest.mark.parametrize("terminate_writer", [False, True])
def test_shared_writers_in_multiple_processes_exclude_pruning(tmp_path, terminate_writer):
    run_id, (log,) = files_for(tmp_path, datetime.now(UTC), ".jsonl")
    maintenance = WorkflowLogMaintenance(tmp_path)
    context = multiprocessing.get_context("spawn")
    ready, release = context.Event(), context.Event()
    writer = context.Process(target=_hold_writer, args=(str(tmp_path), ready, release))
    try:
        with maintenance.lock(shared=True):
            writer.start()
            assert ready.wait(15), "second workflow could not acquire a concurrent shared lock"
            assert maintenance.prune(run_id=run_id, before=None, dry_run=False).busy and log.exists()
        assert maintenance.prune(run_id=run_id, before=None, dry_run=False).busy and log.exists()
        if terminate_writer:
            writer.terminate()
        else:
            release.set()
        writer.join(10)
        assert writer.exitcode is not None
        assert (writer.exitcode != 0) if terminate_writer else (writer.exitcode == 0)
    finally:
        if writer.pid is not None and writer.is_alive():
            writer.terminate()
            writer.join(5)
    assert not maintenance.prune(run_id=run_id, before=None, dry_run=False).busy and not log.exists()
