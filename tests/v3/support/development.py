"""Version-1 projects for legacy-extension and runtime regression coverage.

These deliberately use the frozen compatibility renderer, never the new scaffold
generator. New scaffold integration tests install explicit implementations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from image_downloader.devtools.generation import generation_state, render_legacy_project


def create_project(directory: Path, spec: dict[str, Any]) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    files = render_legacy_project(spec)
    for relative, content in files.items():
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    state = directory / ".plugin-dev/generation.json"
    state.parent.mkdir(exist_ok=True)
    state.write_text(json.dumps(generation_state(files), ensure_ascii=False, indent=2), encoding="utf-8")
    return {"directory": str(directory), "files": list(files)}
