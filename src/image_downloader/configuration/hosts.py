"""Offline host normalization and site overlay names."""

from __future__ import annotations

import ipaddress
import re

from .._diagnostic import classified
from ..exceptions import ConfigurationError
from . import public_suffix

_HOST_NAME = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"
)


def normalize_host(host: str) -> tuple[str, bool]:
    candidate = host.strip().rstrip(".")
    if not candidate:
        raise classified(
            ConfigurationError("site host is empty"), "core_site_host_is_empty_0287420e", {}, phase="configuration"
        )
    try:
        return ipaddress.ip_address(candidate).compressed.lower(), True
    except ValueError:
        pass
    try:
        value = candidate.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise classified(
            ConfigurationError("site host is not valid IDNA"),
            "core_site_host_is_not_valid_idna_bc385c41",
            {},
            phase="configuration",
        ) from exc
    if not _HOST_NAME.fullmatch(value):
        raise classified(
            ConfigurationError("site host is not a DNS hostname"),
            "core_site_host_is_not_a_dns_hostname_91a22416",
            {},
            phase="configuration",
        )
    return value, False


def registrable_domain(host: str) -> str:
    """Group known registrable domains, otherwise use the exact normalized host."""
    normalized, is_ip = normalize_host(host)
    if is_ip:
        return normalized
    psl = public_suffix.packaged_suffix_list()
    if psl is None:
        return normalized
    return public_suffix.registrable_dns_domain(psl, normalized) or normalized


def site_file_name(host: str) -> str:
    normalized, is_ip = normalize_host(host)
    if not is_ip:
        return f"{normalized}.yaml"
    address = ipaddress.ip_address(normalized)
    return f"ipv6-{address.exploded.replace(':', '')}.yaml" if address.version == 6 else f"{normalized}.yaml"
