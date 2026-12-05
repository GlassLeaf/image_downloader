"""Classified origin resolution failures with safe file provenance."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..diagnostics import configuration_error
from ..exceptions import ConfigurationError
from .auth_origins import AuthOriginError, expand_auth_origins
from .file_origins import runtime_origin
from .host_groups import HostGroupError, normalize_host_groups


def resolve_auth_origins(expressions: Sequence[str], groups: Mapping[str, object], field: str) -> tuple[str, ...]:
    try:
        return expand_auth_origins(
            tuple(runtime_origin(value, "auth") for value in expressions), normalize_host_groups(groups)
        )
    except (AuthOriginError, HostGroupError) as failure:
        kind = ("auth_origins_" if isinstance(failure, AuthOriginError) else "host_groups_") + failure.kind
        error = configuration_error(str(failure), kind, field=field)
        error._core_configuration_path = tuple(field.split("."))
        raise error from None


def locate_error(error: ConfigurationError, origins: Mapping[str, str], field: str, *, prefix: str = "") -> None:
    from pathlib import Path

    from .document_layers import _source_error

    label = origins.get(prefix + field)
    if label is not None and label.endswith(".yaml"):
        _source_error(error, Path(label), "configuration", field)
