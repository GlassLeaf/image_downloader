"""Shared, offline access to the packaged ICANN and PRIVATE suffix list."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from io import StringIO
from typing import Any

try:
    from publicsuffix2 import PublicSuffixList
except ImportError:
    PublicSuffixList = None


@lru_cache(maxsize=1)
def packaged_suffix_list() -> Any:
    if PublicSuffixList is None:
        return None
    try:
        content = files("image_downloader.configuration").joinpath("public_suffix_list.dat").read_text(encoding="utf-8")
        if not all(
            marker in content
            for marker in (
                "===BEGIN ICANN DOMAINS===",
                "===END ICANN DOMAINS===",
                "===BEGIN PRIVATE DOMAINS===",
                "===END PRIVATE DOMAINS===",
            )
        ):
            return None
        return PublicSuffixList(StringIO(content))
    except (OSError, UnicodeError, ValueError):
        return None


def registrable_dns_domain(psl: Any, host: str) -> str | None:
    """Resolve a normalized DNS host only if it has a known registrable domain."""
    suffix = psl.get_tld(host, strict=True)
    domain = psl.get_sld(host, strict=True)
    return str(domain) if suffix and domain and domain != suffix else None
