"""Bounded file reads remain complete without reserving the maximum for small files."""

import os
import tracemalloc
from types import SimpleNamespace

import pytest

from image_downloader.exceptions import StorageSafetyError
from image_downloader.storage.filesystem import FileSystem


def test_small_file_read_does_not_allocate_the_full_bound(tmp_path):
    filesystem = FileSystem(tmp_path)
    (tmp_path / "small.bin").write_bytes(b"x" * 512)
    started = not tracemalloc.is_tracing()
    if started:
        tracemalloc.start()
    try:
        current, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        assert filesystem.read_bytes_bounded("small.bin", 64 * 1024 * 1024) == b"x" * 512
        _, peak = tracemalloc.get_traced_memory()
        assert peak - current < 2 * 1024 * 1024
    finally:
        if started:
            tracemalloc.stop()


@pytest.mark.parametrize("limit", [9, 10, 100])
def test_read_continues_when_file_is_larger_than_opened_size_hint(tmp_path, monkeypatch, limit):
    filesystem = FileSystem(tmp_path)
    payload = b"0123456789"
    (tmp_path / "growing.bin").write_bytes(payload)
    stat = os.fstat

    def smaller_size(descriptor):
        actual = stat(descriptor)
        return SimpleNamespace(st_dev=actual.st_dev, st_ino=actual.st_ino, st_size=1)

    monkeypatch.setattr(os, "fstat", smaller_size)
    if limit < len(payload):
        with pytest.raises(StorageSafetyError):
            filesystem.read_bytes_bounded("growing.bin", limit)
    else:
        assert filesystem.read_bytes_bounded("growing.bin", limit) == payload


def test_zero_bound_accepts_only_empty_input(tmp_path):
    filesystem = FileSystem(tmp_path)
    path = tmp_path / "zero.bin"
    path.write_bytes(b"")
    assert filesystem.read_bytes_bounded("zero.bin", 0) == b""
    path.write_bytes(b"x")
    with pytest.raises(StorageSafetyError):
        filesystem.read_bytes_bounded("zero.bin", 0)
