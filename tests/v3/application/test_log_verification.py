from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from image_downloader.application import log_verification
from image_downloader.application.log_verification import MAX_LOG_LINE_BYTES, verify_logs
from image_downloader.exceptions import StorageSafetyError
from image_downloader.observability.log_sinks import ChapterFailureRecord, DebugFileSink
from image_downloader.observability.logging import DownloadLogger
from image_downloader.storage.filesystem import FileSystem
from image_downloader.storage.reading import stable_file

HEADER = "---\nurl: https://example.test/gallery\ntitle: error in a title\n---\n"
DEBUG_RECORD = b"2026-10-01T12:00:00+00:00 [-] plugin event=python_log level=INFO logger=test message="


@pytest.mark.parametrize("newline", [b"\n", b"\r\n", b""])
@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"])
def test_verify_accepts_exact_byte_limit_including_bom_and_newline(tmp_path, newline, bom):
    path = tmp_path / "debug.log"
    prefix = bom + DEBUG_RECORD
    path.write_bytes(prefix + b"x" * (MAX_LOG_LINE_BYTES - len(prefix) - len(newline)) + newline)
    assert verify_logs(path)["status"] == "passed"


def test_verify_discards_whole_long_lines_and_continues_with_bounded_reads(tmp_path, monkeypatch):
    path = tmp_path / "debug.log"
    content = (
        DEBUG_RECORD
        + b"ordinary\n"
        + DEBUG_RECORD
        + ("大" * MAX_LOG_LINE_BYTES).encode("utf-8")
        + b"\r\n"
        + DEBUG_RECORD.replace(b"level=INFO", b"level=ERROR")
        + b"later error\n"
        + DEBUG_RECORD
        + b"x" * (MAX_LOG_LINE_BYTES + 1)
    )
    path.write_bytes(content)
    reads = []

    class BoundedReader:
        def __init__(self, stream):
            self.stream = stream

        def readline(self, size):
            assert 0 < size <= MAX_LOG_LINE_BYTES + 1
            reads.append(size)
            return self.stream.readline(size)

    @contextmanager
    def checked_stream(filesystem, relative):
        with stable_file(filesystem, relative) as stream:
            yield BoundedReader(stream)

    monkeypatch.setattr(log_verification, "stable_file", checked_stream)
    result = verify_logs(path)
    assert len(reads) > 4
    assert result["status"] == "indeterminate"
    assert result["summary"] == {"files": 1, "errors": 1, "indeterminate": 2}
    assert [(item["code"], item["line"]) for item in result["files"][0]["indeterminate"]] == [
        ("log_line_too_long", 2),
        ("log_line_too_long", 4),
    ]
    assert result["files"][0]["errors"][0]["line"] == 3
    assert "大" not in str(result)
    assert path.read_bytes() == content


def test_oversized_header_is_invalid_and_next_chapter_is_still_checked(tmp_path):
    path = tmp_path / "log.log"
    path.write_bytes(
        b"---\nurl: https://example.test/gallery\ntitle: "
        + b"x" * MAX_LOG_LINE_BYTES
        + b"\n---\n"
        + HEADER.encode()
        + b"error: image_fetch_failed (count=1)\ndone\n"
    )
    result = verify_logs(path)
    assert result["status"] == "indeterminate"
    assert [(item["code"], item["line"]) for item in result["files"][0]["indeterminate"]] == [
        ("log_line_too_long", 3),
        ("invalid_header", 1),
    ]
    assert result["files"][0]["errors"][0]["line"] == 9


def test_all_history_preserves_errors_without_keyword_false_positives(tmp_path):
    path = tmp_path / "log.log"
    path.write_text(
        HEADER + "download: https://example.test/error\n"
        "error: image_fetch_failed (count=2)\nreason: error detail\ndone\n" + HEADER + "save: error.png\ndone\n",
        encoding="utf-8-sig",
    )
    before = path.read_bytes()
    result = verify_logs(tmp_path)
    assert result["status"] == "failed"
    assert result["summary"] == {"files": 1, "errors": 1, "indeterminate": 0}
    assert result["files"][0]["errors"][0]["line"] == 6
    assert path.read_bytes() == before


@pytest.mark.parametrize("stage", ["image_fetch", "image_processing", "image_save"])
def test_actual_logger_chapter_failure_is_detected(tmp_path, stage):
    async def scenario():
        logger = DownloadLogger()
        logger.register_chapter("1", tmp_path / "log.log")
        await logger.chapter_header("1", url="https://example.test/error", title="error", subtitle=None)
        await logger.chapter_error_group(
            "1",
            stage + "_failed",
            [
                ChapterFailureRecord(
                    "https://example.test/image",
                    None,
                    None,
                    stage,
                    1,
                    404,
                    "http_status_error",
                    "failed",
                    "HttpStatusError",
                    "token=secret",
                )
            ],
        )
        await logger.chapter_done("1")
        await logger.close()

    asyncio.run(scenario())
    result = verify_logs(tmp_path)
    assert result["status"] == "failed"
    assert result["summary"]["errors"] == 1
    assert "secret" not in str(result)


def test_actual_debug_log_errors_warning_and_retry(tmp_path):
    async def scenario():
        logger = DownloadLogger([DebugFileSink(tmp_path / "debug.log")])
        await logger.core("request_retry", module="http", debug=True)
        await logger.core("download_failed", module="download", error=ValueError("error"), debug=True)
        await logger.error_detail(ValueError("token=secret"))
        await logger.debug("event=python_log level=WARNING logger=test message=error")
        await logger.debug("event=python_log level=ERROR logger=test message=token=secret")
        await logger.close()

    asyncio.run(scenario())
    result = verify_logs(tmp_path / "debug.log")
    assert result["status"] == "failed"
    assert result["summary"]["errors"] == 3
    assert "secret" not in str(result)
    assert verify_logs(tmp_path)["status"] == "indeterminate"  # Directory scans only chapter logs.


@pytest.mark.parametrize(
    "content",
    [b"", b"garbage", (HEADER + "download: image\n").encode(), (HEADER + "done\n" + HEADER).encode(), b"\xff"],
)
def test_incomplete_invalid_and_empty_logs_are_indeterminate(tmp_path, content):
    (tmp_path / "log.log").write_bytes(content)
    assert verify_logs(tmp_path)["status"] == "indeterminate"


def test_discovery_order_missing_and_unreadable(tmp_path, monkeypatch):
    assert verify_logs(tmp_path)["summary"]["indeterminate"] == 1
    for name in ("z", "a"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "log.log").write_text(HEADER + "done\n", encoding="utf-8")
    assert [file["path"] for file in verify_logs(tmp_path)["files"]] == ["a/log.log", "z/log.log"]
    original = os.open

    def denied(path, *args, **kwargs):
        if Path(path).parent.name == "a":
            raise PermissionError
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", denied)
    result = verify_logs(tmp_path)
    assert result["status"] == "indeterminate"
    assert len(result["files"]) == 2


def test_file_modified_during_verification_is_rejected(tmp_path):
    path = tmp_path / "log.log"
    path.write_text(HEADER + "done\n", encoding="utf-8")
    with pytest.raises(StorageSafetyError):
        with stable_file(FileSystem(tmp_path), Path("log.log")) as stream:
            stream.read()
            with path.open("ab") as writer:
                writer.write(b"changed\n")


@pytest.mark.parametrize("change", [None, "descriptor_ctime", "path_ctime"])
def test_stat_and_fstat_ctime_difference_preserves_change_detection(tmp_path, monkeypatch, change):
    path = tmp_path / "log.log"
    path.write_text(HEADER + "done\n", encoding="utf-8")
    filesystem = FileSystem(tmp_path)
    original_fstat = os.fstat
    original_require = filesystem._require_regular_file
    reading_finished = False

    def snapshot(value, ctime):
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_mode", "st_nlink", "st_file_attributes")
        return SimpleNamespace(**{field: getattr(value, field, 0) for field in fields}, st_ctime_ns=ctime)

    def descriptor_stat(descriptor):
        value = original_fstat(descriptor)
        # Reproduce Windows APIs disagreeing on ctime for an unchanged file.
        ctime = path.lstat().st_ctime_ns + 1000
        if reading_finished and change == "descriptor_ctime":
            ctime += 1
        return snapshot(value, ctime)

    def path_stat(candidate):
        value = original_require(candidate)
        return snapshot(value, value.st_ctime_ns + int(reading_finished and change == "path_ctime"))

    monkeypatch.setattr(os, "fstat", descriptor_stat)
    monkeypatch.setattr(filesystem, "_require_regular_file", path_stat)

    def read():
        nonlocal reading_finished
        with stable_file(filesystem, Path("log.log")) as stream:
            assert stream.read() == path.read_bytes()
            reading_finished = True

    if change is None:
        read()
    else:
        with pytest.raises(StorageSafetyError, match="file changed during verification"):
            read()


def test_symlink_is_not_followed(tmp_path):
    target = tmp_path / "outside"
    target.mkdir()
    (target / "log.log").write_text(HEADER + "done\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    try:
        (root / "linked").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable")
    result = verify_logs(root)
    assert result["status"] == "indeterminate"
    assert result["summary"]["files"] == 0
