"""Public auth-targets file loading, above the immutable composition model."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from ..exceptions import ConfigurationError
from .documents import document_error
from .runtime_configuration import RuntimeConfiguration


def load_runtime_configuration(
    path: Path | None,
    profile: str | None = None,
    site: str | None = None,
    *,
    require_config: bool = False,
    runtime_override: Mapping[str, Any] | None = None,
    source: Literal["defaults", "user", "explicit"] | None = None,
) -> RuntimeConfiguration:
    from .runtime_layers import resolve_runtime_documents

    try:
        return resolve_runtime_documents(
            path, profile, site, require_config=require_config, runtime_override=runtime_override, source=source
        )
    except ConfigurationError:
        raise
    except ValueError:
        raise document_error("configuration", "authentication origins or references are invalid") from None
