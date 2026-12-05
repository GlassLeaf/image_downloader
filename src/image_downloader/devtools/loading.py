"""Resolve development sources without installing or modifying their manifests."""

from __future__ import annotations

import ast
import hashlib
import inspect
from collections.abc import Callable, Mapping
from functools import wraps
from pathlib import Path
from typing import Any, cast

from ..immutable import freeze_json
from ..plugins.lifecycle import PluginClassLoader, PluginDiagnostic, PluginRecord, PluginRegistry
from ..plugins.plugin_files import canonical_jcs
from ..plugins.plugin_manifest import PluginConfigOverrides, PluginManifest, author_settings, read_manifest
from ..plugins.runtime import PluginRuntime
from ..ports import is_auth_flow
from .output import RawOutput, read_document

SITE_HOOKS = {
    "validate_config",
    "matches",
    "inspect",
    "create_image_request",
    "recover_image_request",
    "auth_flow",
    "transform_image",
}
OPTIONAL_HOOKS = {
    "image_save_options",
    "check_updates",
    "output_format_values",
    "cleanup_after_use",
    "additional_file_hook_points",
    "additional_files",
    "additional_file_received",
    "additional_file_saved",
}
OFFICIAL_HOOKS = SITE_HOOKS | OPTIONAL_HOOKS | {"transform"}


def workspace_for(target: Path) -> Path:
    path = target.resolve()
    directory = path if path.is_dir() else path.parent
    for candidate in (directory, *directory.parents):
        if (candidate / "plugin-dev.yaml").is_file():
            return candidate
    return directory.parent if (directory / "manifest.json").exists() else directory


class DevelopmentRuntime(PluginRuntime):
    """Explicit editable-source overlays owned by the development tools only."""

    def register_editable(self, record: PluginRecord) -> None:
        if not hasattr(self, "_editable"):
            self._editable: set[str] = set()
        self._editable.add(record.id)
        self.registry = PluginRegistry({**self.records, record.id: record}, catalog=self.catalog)

    def verified_record(self, record: PluginRecord) -> PluginRecord:
        if record.id in getattr(self, "_editable", set()):
            return record
        return super().verified_record(record)

    def verification_policy(self) -> dict[str, object]:
        policy = super().verification_policy()
        editable = sorted(getattr(self, "_editable", set()))
        if editable:
            policy["editable_sources"] = editable
            policy["development_skipped"] = ["signature", "tree", "approval-pin", "revocation"]
        return policy

    def doctor_validate(self, overrides: PluginConfigOverrides | None = None) -> None:
        editable = {key: self.records[key] for key in getattr(self, "_editable", set())}
        super().doctor_validate(overrides)
        self.registry = PluginRegistry({**self.records, **editable}, catalog=self.catalog)
        self.diagnostics = [item for item in self.diagnostics if item.name not in editable]
        for record in editable.values():
            self.effective_connections(record, plugin_config=self.effective_config(record, overrides))
            self.diagnostics.append(
                PluginDiagnostic(
                    record.id,
                    str(record.manifest.directory),
                    True,
                    "editable development source; signature, tree, approval and revocation checks skipped",
                    warning=True,
                )
            )


def resolve_target(target: Path, *, class_name: str | None = None, kind: str | None = None) -> PluginRecord:
    connections = {}
    target = target.resolve(strict=True)
    if target.is_dir() and (target / "plugin").is_dir() and (target / "plugin-dev.yaml").exists():
        target /= "plugin"
    elif target.is_dir() and (target / "plugin-dev.yaml").exists():
        configured = read_document(target / "plugin-dev.yaml").get("target")
        if configured:
            target = (target / configured).resolve(strict=True)
    if target.is_dir() or target.name == "manifest.json":
        directory = target if target.is_dir() else target.parent
        manifest = read_manifest(directory, mode="bypass-all")
        value = dict(manifest.value)
        settings = author_settings(manifest)
        defaults = settings["config"]
        connections = {key: item for key, item in settings.items() if key != "config"}
    else:
        directory = target.parent
        classes = [
            node for node in ast.parse(target.read_text(encoding="utf-8-sig")).body if isinstance(node, ast.ClassDef)
        ]
        candidates = [
            node.name
            for node in classes
            if any(
                isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name in {"inspect", "transform"}
                for child in node.body
            )
        ]
        if class_name is None:
            if len(candidates) != 1:
                raise ValueError(f"specify --class; candidate classes: {candidates or [node.name for node in classes]}")
            class_name = candidates[0]
        selected = next((node for node in classes if node.name == class_name), None)
        if selected is None:
            raise ValueError(f"class not found: {class_name}")
        inferred = (
            "site_plugin"
            if any(getattr(node, "name", "") == "inspect" for node in selected.body)
            else ("image_processor_plugin")
        )
        value = {
            "id": "dev.local." + hashlib.sha256(str(target).encode()).hexdigest()[:12],
            "kind": kind or inferred,
            "entry": {"file": target.name, "class": class_name},
            "match_priority": 0,
        }
        defaults = {}
        if (directory / "plugin.yaml").is_file():
            settings = read_document(directory / "plugin.yaml")
            defaults = settings.get("config", {})
            connections = {key: item for key, item in settings.items() if key in {"authentication", "endpoints"}}
    if class_name:
        value["entry"] = {**value["entry"], "class": class_name}
    if kind:
        value["kind"] = kind
    # A development record intentionally binds to editable source, not an obsolete signed tree.
    value = {key: item for key, item in value.items() if key not in {"file_tree", "file_tree_sha256"}}
    digest = hashlib.sha256(canonical_jcs(value)).hexdigest()
    dev_manifest = PluginManifest(cast(Mapping[str, Any], freeze_json(value)), None, digest, directory)
    return PluginRecord(
        dev_manifest,
        defaults,
        None,
        connection_defaults=cast(Mapping[str, Any], freeze_json(connections)),
    )


def _trace_method(callback: Callable[..., Any], name: str, output: RawOutput) -> Callable[..., Any]:
    def start(args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        output.event("call_started", method=name, instance=id(args[0]) if args else None, args=args[1:], kwargs=kwargs)

    def finish(value: Any) -> Any:
        output.event("call_finished", method=name, result=value)
        if name.endswith(".auth_flow") and value is not None and is_auth_flow(value):
            return traced_flow(value, output)
        return value

    if inspect.iscoroutinefunction(callback):

        @wraps(callback)
        async def async_call(*args: Any, **kwargs: Any) -> Any:
            start(args, kwargs)
            try:
                return finish(await callback(*args, **kwargs))
            except BaseException as exc:
                output.event("call_failed", method=name, error=exc)
                raise

        return async_call

    @wraps(callback)
    def sync_call(*args: Any, **kwargs: Any) -> Any:
        start(args, kwargs)
        try:
            return finish(callback(*args, **kwargs))
        except BaseException as exc:
            output.event("call_failed", method=name, error=exc)
            raise

    return sync_call


def traced_flow(flow: Any, output: RawOutput) -> Any:
    class Flow:
        async def initialize(self, auth_context: Any) -> Any:
            return await flow.initialize(auth_context)

        def apply(self, request: Any) -> Any:
            return flow.apply(request)

        def classify_response(self, request: Any, response: Any) -> Any:
            return flow.classify_response(request, response)

        async def verify(self, auth_context: Any) -> Any:
            return await flow.verify(auth_context)

        async def login(self, auth_context: Any) -> Any:
            return await flow.login(auth_context)

        async def refresh(self, auth_context: Any) -> Any:
            return await flow.refresh(auth_context)

    attributes = {
        name: _trace_method(getattr(Flow, name), "auth." + name, output)
        for name in ("initialize", "login", "apply", "classify_response", "verify", "refresh")
    }
    return type("TracedAuthFlow", (Flow,), attributes)()


class DevelopmentLoader(PluginClassLoader):
    def __init__(self, output: RawOutput) -> None:
        super().__init__()
        self.output = output

    def _import_class(self, record: PluginRecord) -> tuple[type[object], str]:
        plugin_class, namespace = super()._import_class(record)
        methods = {
            name: _trace_method(getattr(plugin_class, name), record.id + "." + name, self.output)
            for name in OFFICIAL_HOOKS
            if inspect.isfunction(getattr(plugin_class, name, None))
        }
        return type(plugin_class.__name__, (plugin_class,), methods), namespace


def describe_methods(instance: object) -> list[dict[str, Any]]:
    result = []
    for name in dir(instance):
        if name.startswith("__"):
            continue
        callback = getattr(instance, name)
        if callable(callback):
            try:
                signature = str(inspect.signature(callback))
            except (TypeError, ValueError):
                signature = "(signature unavailable)"
            result.append(
                {
                    "name": name,
                    "signature": signature,
                    "async": inspect.iscoroutinefunction(callback),
                    "official": name in OFFICIAL_HOOKS,
                }
            )
    return result
