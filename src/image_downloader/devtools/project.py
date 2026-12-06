"""Project configuration and source inspection without importing plugin code."""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..configuration.inventory import validate_tree
from ..configuration.merging import deep_merge
from ..configuration.models import AppConfig
from ..configuration.runtime_configuration import RuntimeConfiguration
from ..configuration.runtime_loading import load_runtime_configuration
from ..plugins.lifecycle import PluginRecord
from .loading import resolve_target, workspace_for
from .output import read_document
from .scaffolding import FORMAT_VERSION, required_hooks


def application_path(options: dict[str, Any], settings: dict[str, Any], workspace: Path) -> Path | None:
    value = options.get("app_config")
    if value is not None:
        return Path(value).absolute()
    if "app_config" not in settings:
        return None
    value = settings["app_config"]
    if not isinstance(value, str) or not value.strip():
        raise ValueError("project app_config must be a nonempty path string")
    # Preserve symlink/reparse components for the configuration loader's safety checks.
    return (workspace / value).absolute()


def development_config(
    options: dict[str, Any],
    settings: dict[str, Any],
    workspace: Path,
    records: list[PluginRecord],
    run_directory: Path,
) -> AppConfig:
    result = development_configuration(options, settings, workspace, records, run_directory)
    return result.config if isinstance(result, RuntimeConfiguration) else result


def development_configuration(
    options: dict[str, Any],
    settings: dict[str, Any],
    workspace: Path,
    records: list[PluginRecord],
    run_directory: Path,
) -> RuntimeConfiguration | AppConfig:
    resolved = None
    application = dict(settings.get("application", {}))
    path = application_path(options, settings, workspace)
    if path is not None:
        resolved = load_runtime_configuration(
            path,
            profile=options.get("profile"),
            site=urlparse(options.get("url") or settings.get("sample_url", "")).hostname,
            require_config=True,
        )
        loaded = resolved.config
        incoming = loaded.model_dump(by_alias=True, warnings=False)
        for record in records:
            if record.kind == "image_processor_plugin" and record.id in loaded.plugin_settings:
                private = loaded.plugin_settings[record.id].model_dump(
                    by_alias=True,
                    exclude_unset=True,
                    warnings=False,
                )
                # Format-v2 adds an empty auth namespace to every settings file.
                # Preserve explicit auth policy, but do not turn that synthetic
                # namespace (or model defaults) into processor auth declarations.
                if not resolved.plugin_documents.get(record.id, {}).get("auth") and not resolved.plugin_documents.get(
                    record.id, {}
                ).get("credentials"):
                    private.pop("auth_access")
                incoming["plugin_settings"][record.id] = private
        application = deep_merge(application, incoming)
    elif options.get("profile"):
        application = deep_merge(application, {"profile": {"default": options["profile"]}})
    application = deep_merge(
        application,
        {
            "storage": {"data_root": str(run_directory / "data")},
            "plugins": {"root": str(run_directory / "plugins")},
            "logging": {"console": {"enabled": False}},
            "notification": {"enabled": False},
            "security": {"plugin_verification": "bypass-all"},
        },
    )
    application["image_processors"] = {
        **application.get("image_processors", {}),
        "chain": [record.id for record in records if record.kind == "image_processor_plugin"],
    }
    private_settings = application.setdefault("plugin_settings", {})
    application.setdefault("site_plugins", {"order": [record.id for record in records if record.kind == "site_plugin"]})
    for record in records:
        private = private_settings.setdefault(record.id, {})
        if record.kind == "site_plugin" and "selection" not in private:
            parsed = urlparse(settings.get("sample_url", "https://example.test/"))
            private["selection"] = {"origins": [f"{parsed.scheme}://{parsed.netloc}"]}
        configured = dict(private.get("config", {}))
        if record is records[0]:
            configured = deep_merge(configured, settings.get("config", {}))
            if options.get("config"):
                supplied = read_document(Path(options["config"])) or {}
                configured = deep_merge(configured, supplied.get("config", supplied))
        private["config"] = configured
    config = AppConfig.model_validate(application)
    return replace(resolved, config=config) if resolved is not None else config


def source_report(record: PluginRecord, *, generated: bool = False) -> dict[str, Any]:
    source = record.manifest.directory / record.manifest.value["entry"]["file"]
    entry_class = record.manifest.value["entry"]["class"]
    pending = []
    methods = []
    sources = set(record.manifest.directory.rglob("*.py")) | {source}
    for path in sorted(sources):
        text = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(text, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Conditional unsupported branches are valid implementations, not empty stubs.
                for statement in node.body:
                    if not isinstance(statement, ast.Raise) or statement.exc is None:
                        continue
                    raised = statement.exc.func if isinstance(statement.exc, ast.Call) else statement.exc
                    if isinstance(raised, ast.Name) and raised.id == "NotImplementedError":
                        pending.append(
                            {
                                "file": str(path),
                                "method": node.name,
                                "line": statement.lineno,
                                "message": ast.get_source_segment(text, statement),
                            }
                        )
        if path == source:
            selected = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == entry_class), None)
            if selected is None:
                raise ValueError(f"entry class not found: {entry_class}")
            methods = [
                {"name": n.name, "async": isinstance(n, ast.AsyncFunctionDef), "line": n.lineno}
                for n in selected.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            if generated and not selected.bases:
                missing = required_hooks(record.kind) - {item["name"] for item in methods}
                pending.extend(
                    {
                        "file": str(path),
                        "method": name,
                        "line": selected.lineno,
                        "message": f"missing required hook: {name}",
                    }
                    for name in sorted(missing)
                )
    return {"valid": not pending, "plugin_id": record.id, "unimplemented": pending, "methods": methods}


def inspect_project(options: dict[str, Any]) -> dict[str, Any]:
    target = Path(options["target"])
    workspace = workspace_for(target)
    spec_path = workspace / "plugin-dev.yaml"
    settings = read_document(spec_path) if spec_path.exists() else {}
    version = settings.get("generation_format")
    if "generation_format" in settings and (type(version) is not int or version != FORMAT_VERSION):
        raise ValueError("unsupported generation_format")
    record = resolve_target(target, class_name=options.get("class_name"), kind=options.get("kind"))
    records = [record] + [resolve_target(Path(path)) for path in options.get("processors", [])]
    if len({item.id for item in records}) != len(records):
        raise ValueError("selected plugin sources have duplicate IDs")
    report = source_report(record, generated=version == FORMAT_VERSION)
    for processor in records[1:]:
        additional = source_report(processor)
        report["unimplemented"].extend(additional["unimplemented"])
    report["valid"] = not report["unimplemented"]
    path = application_path(options, settings, workspace)
    report["configuration"] = validate_tree(path) if path is not None else {"valid": True, "files": []}
    # Validate effective config and profile selection, without creating a runtime, vault, or HTTP client.
    development_config(options, settings, workspace, records, workspace / ".plugin-dev/static")
    report.update({"static_only": True, "runtime_validated": False, "scenarios": []})
    return report
