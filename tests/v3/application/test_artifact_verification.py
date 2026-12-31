"""Round trips for the immutable image evidence and resumable offline checks."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from image_downloader.application.artifact_recording import DIRECTORY, RunRecords, fingerprint
from image_downloader.cli import main
from image_downloader.configuration.models import VerificationOptions
from image_downloader.exceptions import ImageDecodeError
from image_downloader.media.image_processor import ImageProcessor
from image_downloader.storage.filesystem import FileSystem


@pytest.fixture(autouse=True)
def config_file(tmp_path):
    (tmp_path / "app.yaml").write_text(
        "config_version: 2\nconfig_format: auth-targets\nsite_plugins:\n  order: []\n", encoding="utf-8"
    )


@pytest.fixture
def artifacts(tmp_path, capsys):
    root = tmp_path / "output"
    fs = FileSystem(root)
    run = RunRecords(fs, str(uuid4()))
    for name, data in (("one.jpg", b"abc"), ("two.jpg", b"defgh"), ("three.jpg", b"ijklmn")):
        path = fs.write_bytes_atomic(name, data)
        run.add(str(path), dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), decoded=True))
    run.finish()

    def check(*options, exit_code=0):
        command = [
            "verify",
            "artifacts",
            str(root),
            "--config",
            str(tmp_path / "app.yaml"),
            "--data-root",
            str(tmp_path / "data"),
            "--run-id",
            run.id,
            "--json",
            *options,
        ]
        code = main(command)
        captured = capsys.readouterr()
        assert code == exit_code, (captured.out, captured.err)
        return json.loads(captured.out)["execution"]["result"]["artifacts"]

    return root, check


def test_filtered_hash_and_same_size_replacement(artifacts):
    root, check = artifacts
    (root / "one.jpg").write_bytes(b"xyz")
    result = check("--min-bytes", "5", "--decode", "unverified")
    assert result["summary"]["bytes_read"] == 11
    assert result["summary"]["decode_reused"] == 2
    assert result["summary"]["excluded"] == 1
    assert check("--file", "one.jpg", exit_code=1)["issues"][0]["code"] == "hash_mismatch"
    assert check("--file", "unknown.jpg", exit_code=5)["summary"]["unknown"] == 1
    (root / "two.jpg").unlink()
    assert check("--file", "two.jpg", exit_code=1)["issues"][0]["code"] == "missing"


def test_empty_filter_passes_but_explicit_unknown_file_is_indeterminate(artifacts):
    _, check = artifacts
    filtered = check("--min-bytes", "99")
    assert filtered["status"] == "passed"
    assert filtered["summary"]["no_matches"] == 1
    assert filtered["summary"]["checked"] == 0
    assert filtered["issues"] == []

    missing = check("--file", "unlisted.jpg", exit_code=5)
    assert missing["status"] == "indeterminate"
    assert missing["summary"]["no_matches"] == 1
    assert missing["summary"]["checked"] == 0
    assert missing["summary"]["unknown"] == 1
    assert missing["issues"][0]["code"] == "not_in_manifest"


def test_budget_and_resume_preserve_failure(artifacts):
    root, check = artifacts
    (root / "one.jpg").write_bytes(b"xyz")
    first = check("--resume", "--max-read-bytes", "1", exit_code=5)
    assert first["incomplete"] and first["invocation_bytes"] == 3
    assert first["summary"]["remaining"] == 2
    last = check("--resume", "--max-read-bytes", "10", exit_code=1)
    assert not last["incomplete"] and last["summary"]["failed"] == 1
    assert last["invocation_bytes"] == 11
    assert last["summary"]["bytes_read"] == 14
    assert check("--resume", "--file", "three.jpg")["summary"]["checked"] == 1


def test_invalid_part_is_indeterminate(artifacts):
    root, check = artifacts
    next((root / DIRECTORY).rglob("*.jsonl")).write_bytes(b"broken")
    assert check(exit_code=5)["status"] == "indeterminate"


def test_record_metadata_select_and_decode(tmp_path, capsys):
    output = io.BytesIO()
    Image.new("RGB", (5, 3)).save(output, format="PNG")
    data = output.getvalue()
    fs = FileSystem(tmp_path)
    run = RunRecords(fs, str(uuid4()))
    with ImageProcessor() as worker:
        row = fingerprint(
            Path("pic.png"), data, (True, False, ()), VerificationOptions(min_width=5, max_frames=1), worker, None
        )
        assert row["frames"] == 1 and not row["decoded"]
        assert row["sha256"] == hashlib.sha256(data).hexdigest()
        run.add(str(fs.write_bytes_atomic("pic.png", data)), row)
    run.finish()
    command = [
        "verify",
        "artifacts",
        str(tmp_path),
        "--config",
        str(tmp_path / "app.yaml"),
        "--data-root",
        str(tmp_path / "profile"),
        "--run-id",
        run.id,
        "--decode",
        "unverified",
        "--json",
    ]
    for expected in [1, 0]:
        assert main(command) == 0
        result = json.loads(capsys.readouterr().out)["execution"]["result"]["artifacts"]
        assert result["summary"]["decoded"] == expected
        assert result["summary"]["bytes_read"] == len(data)


def test_size_change_avoids_full_stream_and_limits(artifacts):
    root, check = artifacts
    (root / "one.jpg").write_bytes(b"longer")
    result = check("--changed-size", exit_code=1)
    assert result["summary"]["bytes_read"] == 0
    assert result["summary"]["unchanged"] == 2
    assert check("--include", "two.*", "--exclude", "three.*")["summary"]["bytes_read"] == 5
    assert check("--min-width", "10", exit_code=5)["summary"]["unknown"] == 3


def test_missing_index_and_invalid_options(artifacts):
    root, check = artifacts
    next((root / DIRECTORY).rglob("index.json")).unlink()
    result = check(exit_code=5)
    assert result["issues"][0]["code"] == "baseline_missing_or_incomplete"


def test_skip_and_excluded_never_claim_saved_hash(tmp_path):
    fs = FileSystem(tmp_path)
    with ImageProcessor() as processor:
        evidence = fingerprint(
            Path("a.jpg"), b"data", (False, True, (1, 1, 1)), VerificationOptions(max_bytes=3), processor, None
        )
    assert "sha256" not in evidence
    run = RunRecords(fs, str(uuid4()))
    run.add(str(fs.write_bytes_atomic("a.jpg", b"old")), {"reason": "skipped"})
    run.finish()
    record = json.loads(next((tmp_path / DIRECTORY).rglob("*.jsonl")).read_bytes())
    assert "sha256" not in record and record["reason"] == "skipped"


def test_decoding_failure_only_after_matching_hash(artifacts):
    root, check = artifacts
    assert check("--file", "one.jpg", "--decode", "all", exit_code=1)["issues"][0]["code"] == "decode_failed"
    (root / "one.jpg").write_bytes(b"xyz")
    assert check("--file", "one.jpg", "--decode", "all", exit_code=1)["issues"][0]["code"] == "hash_mismatch"


def test_save_rules_and_unknown_dimensions(tmp_path):
    data = b"unsupported media"
    options = VerificationOptions(min_frames=2, include=("*.webp",), exclude=("test*",))
    with ImageProcessor() as worker:
        unknown = fingerprint(Path("page.webp"), data, (False, False, ()), options, worker, None)
        assert unknown["sha256"] == hashlib.sha256(data).hexdigest()
        blocked = fingerprint(Path("test.webp"), data, (False, False, ()), options, worker, None)
        assert "sha256" not in blocked
        options = VerificationOptions(decode_before_save=True)
        with pytest.raises(ImageDecodeError):
            fingerprint(Path("page.webp"), data, (True, False, ()), options, worker, None)
        reused = fingerprint(Path("page.webp"), data, (False, True, (23, 31, 4)), options, worker, None)
        assert reused["frames"] == 4


def test_conditional_and_disabled_records(tmp_path):
    from image_downloader.application.artifact_recording import record_image, recording

    fs = FileSystem(tmp_path)
    path = fs.write_bytes_atomic("x.jpeg", b"existing")
    with recording(fs, VerificationOptions(enabled=False)) as run_id:
        record_image(str(path), None)
    assert run_id is None and not (tmp_path / DIRECTORY).exists()
    with recording(fs, VerificationOptions()) as run_id:
        record_image(str(path), {"reason": "skipped"})
    baseline = tmp_path / DIRECTORY / run_id
    assert json.loads((baseline / "index.json").read_bytes())["count"] == 1
    assert "sha256" not in json.loads((baseline / "000000.jsonl").read_bytes())


def test_interrupted_record_is_unpublished(tmp_path):
    from image_downloader.application.artifact_recording import record_image, recording

    fs = FileSystem(tmp_path)
    path = fs.write_bytes_atomic("x.jpeg", b"existing")
    with pytest.raises(InterruptedError), recording(fs, VerificationOptions()) as run_id:
        record_image(str(path), {"reason": "skipped"})
        raise InterruptedError
    assert not (tmp_path / DIRECTORY / run_id / "index.json").exists()


def test_checkpoint_scope_and_untrusted_progress(artifacts):
    root, check = artifacts
    first = check("--max-read-bytes", "1", exit_code=5)
    assert first["incomplete"]
    assert check("--resume", "--min-bytes", "5")["summary"]["checked"] == 2
    [checkpoint] = (root.parent / "data").rglob("verification/*.json")
    saved = json.loads(checkpoint.read_bytes())
    saved["summary"]["passed"] = -1
    checkpoint.write_text(json.dumps(saved), encoding="utf-8")
    assert check("--resume", exit_code=5)["status"] == "indeterminate"
    assert check()["summary"]["checked"] == 3


def test_skipped_and_excluded_inputs_have_no_hash_baseline(artifacts):
    root, check = artifacts
    part = next((root / DIRECTORY).rglob("*.jsonl"))
    records = [json.loads(line) for line in part.read_bytes().splitlines()]
    records[0] = {"path": "one.jpg", "reason": "skipped"}
    records[1].pop("sha256")
    records[1]["reason"] = "excluded"
    data = b"".join(json.dumps(record).encode() + b"\n" for record in records)
    part.write_bytes(data)
    header = part.parent / "index.json"
    index = json.loads(header.read_bytes())
    index["parts"] = [hashlib.sha256(data).hexdigest()]
    header.write_text(json.dumps(index), encoding="utf-8")
    result = check(exit_code=5)
    assert result["summary"]["passed"] == 1
    assert result["summary"]["unknown"] == 2
    assert check("--file", "three.jpg")["summary"]["excluded"] == 2


def test_stream_detects_change_after_last_block(artifacts, monkeypatch):
    from contextlib import contextmanager

    from image_downloader.application import artifact_verification

    root, check = artifacts
    original = artifact_verification.stable_file

    @contextmanager
    def changed(*args):
        with original(*args) as stream:
            yield stream
            (root / "two.jpg").write_bytes(b"longer")

    monkeypatch.setattr(artifact_verification, "stable_file", changed)
    result = check("--file", "two.jpg", exit_code=5)
    assert result["summary"]["passed"] == 0 and result["summary"]["unknown"] == 1
