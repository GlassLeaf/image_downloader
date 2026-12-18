"""Refresh the packaged PSL from its official source during release preparation."""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime
from io import StringIO
from pathlib import Path
from urllib.request import Request, urlopen

from publicsuffix2 import PublicSuffixList

SOURCE = "https://publicsuffix.org/list/public_suffix_list.dat"
TARGET = Path(__file__).resolve().parents[1] / "src/image_downloader/configuration/public_suffix_list.dat"
MAX_SNAPSHOT_BYTES = 2_000_000
STALE_AFTER_DAYS = 90


def validate_snapshot(data: bytes) -> tuple[str, date]:
    if len(data) > MAX_SNAPSHOT_BYTES:
        raise ValueError("PSL exceeds the expected snapshot size")
    content = data.decode("utf-8")
    required = (
        "// VERSION:",
        "// COMMIT:",
        "Mozilla Public",
        "===BEGIN ICANN DOMAINS===",
        "===END ICANN DOMAINS===",
        "===BEGIN PRIVATE DOMAINS===",
        "===END PRIVATE DOMAINS===",
    )
    if not all(marker in content for marker in required):
        raise ValueError("upstream PSL lacks its license, version or complete domain sections")
    psl = PublicSuffixList(StringIO(content))
    if psl.get_sld("www.example.co.jp", strict=True) != "example.co.jp" or psl.get_tld("github.io") != "github.io":
        raise ValueError("upstream PSL does not preserve expected public and private boundaries")
    version = next(line for line in content.splitlines() if line.startswith("// VERSION:"))
    published = date.fromisoformat(version.removeprefix("// VERSION:").strip().split("_", 1)[0])
    return version, published


def warn_if_stale(published: date, today: date) -> None:
    age = (today - published).days
    if age >= STALE_AFTER_DAYS:
        print(
            f"::warning::Packaged Public Suffix List is {age} days old. Review the official snapshot at release time."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the packaged snapshot offline and warn if stale")
    if parser.parse_args().check:
        with TARGET.open("rb") as stream:
            version, published = validate_snapshot(stream.read(MAX_SNAPSHOT_BYTES + 1))
        print(version)
        warn_if_stale(published, datetime.now(UTC).date())
        return

    request = Request(SOURCE, headers={"User-Agent": "image-downloader-release"})
    with urlopen(request, timeout=30) as response:
        data = response.read(MAX_SNAPSHOT_BYTES + 1)
    version, _ = validate_snapshot(data)
    temporary = TARGET.with_suffix(".dat.tmp")
    temporary.write_bytes(data)
    temporary.replace(TARGET)
    print(version)


if __name__ == "__main__":
    main()
