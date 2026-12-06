"""Validated single-file configuration editing with round-trip YAML and conflict checks."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import dataclass, field, replace
from io import StringIO
from pathlib import Path
from typing import Any, cast

from ruamel.yaml import YAML

from ..immutable import thaw_json
from ..storage.interprocess_lock import InterProcessFileLock
from ..storage.path_safety import canonical_path, existing_directory, existing_regular_file
from .edits import ConfigurationEdit, apply_edit, edit_error, scope_directory
from .file_view import configuration_view
from .inventory import inventory
from .normalization import _YamlLineBreak
from .resolution import ResolvedApplicationConfig, _read_yaml_document
from .runtime_configuration import RuntimeConfiguration
from .runtime_layers import resolve_runtime_documents
from .yaml_input import safe_load_unique


@dataclass(frozen=True)
class ConfigurationSnapshot:
    main: Path
    documents: Mapping[Path, dict[str, Any]]
    sources: Mapping[Path, bytes]
    profiles: tuple[str, ...]
    hosts: tuple[str, ...]
    inputs: Mapping[Path, bytes] = field(default_factory=dict)

    @classmethod
    def read(cls, main: Path) -> ConfigurationSnapshot:
        files, profiles, hosts = inventory(main)
        documents, sources = {}, {}
        for path in files:
            document, source = _read_yaml_document(path, path)
            documents[path], sources[path] = document, source
        return cls(main, documents, sources, profiles, hosts)

    def resolve(
        self, documents: Mapping[Path, dict[str, Any]], profile: str | None = None, host: str | None = None
    ) -> RuntimeConfiguration:
        return resolve_runtime_documents(
            self.main, profile, host, require_config=True, runtime_override=None, source="explicit", documents=documents
        )

    def validate(
        self, documents: Mapping[Path, dict[str, Any]], extra_host: str | None, extra_profile: str | None
    ) -> int:
        default = self.resolve(documents)
        profiles = sorted(
            set(self.profiles) | {default.selected_profile} | ({extra_profile} if extra_profile else set())
        )
        hosts = sorted(set(self.hosts) | ({extra_host} if extra_host is not None else set()))
        for profile in profiles:
            for host in (None, *hosts):
                self.resolve(documents, profile, host)
        return len(profiles) * (len(hosts) + 1)

    def verify(self) -> None:
        files, profiles, hosts = inventory(self.main)
        if set(files) != set(self.sources) or profiles != self.profiles or hosts != self.hosts:
            edit_error("configuration file inventory changed during editing")
        for path, source in (*self.sources.items(), *self.inputs.items()):
            existing_regular_file(path, "configuration file", required=True)
            if path.read_bytes() != source:
                edit_error("configuration changed during editing; reload and retry")


def edit_configuration(
    main: Path,
    request: ConfigurationEdit,
    *,
    scope: str | None,
    profile: str | None = None,
    site: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    main = canonical_path(main, "main configuration")
    existing_regular_file(main, "main configuration", required=True)
    request.validate()
    directory, host = scope_directory(main.parent, scope, profile, site)
    if scope == "site" and (
        request.family in {"binding", "credentials", "target", "auth_hosts"} or request.purpose == "auth"
    ):
        edit_error("authentication bindings and auth host groups cannot be edited in site scope")
    target = canonical_path(
        main if request.family == "routing" and scope == "common" else directory / request.filename(),
        "configuration edit target",
    )
    lock = nullcontext() if dry_run else InterProcessFileLock(main.parent / ".config-edit.lock")
    with lock:
        snapshot = ConfigurationSnapshot.read(main)
        if request.input_source is not None:
            input_path, input_bytes = request.input_source
            snapshot = replace(snapshot, inputs={input_path: input_bytes})
        previous = snapshot.resolve(snapshot.documents, profile, host)
        source = snapshot.sources.get(target)
        document_yaml = YAML()
        document_yaml.preserve_quotes = True
        document_yaml.width = 4096
        if source is not None:
            cast(_YamlLineBreak, document_yaml).line_break = "\r\n" if b"\r\n" in source else "\n"
        document = document_yaml.load(source.decode("utf-8")) if source is not None else document_yaml.map()
        if not isinstance(document, dict):
            edit_error("configuration document must be a mapping")
        original = deepcopy(document)
        apply_edit(document, request, previous, scope=str(scope))
        changed = document != original
        output = StringIO()
        document_yaml.dump(document, output)
        content = output.getvalue().encode("utf-8")
        # Validate the exact serialization, including YAML merges and aliases,
        # rather than assuming the mutable round-trip view equals a fresh load.
        candidate = {**snapshot.documents, target: safe_load_unique(output.getvalue())}
        cases = snapshot.validate(candidate, host, profile)
        following = snapshot.resolve(candidate, profile, host)
        payload = {
            "scope": scope,
            "profile": profile,
            "site": site,
            "file": str(target),
            "changed": changed,
            "writes_applied": changed and not dry_run,
            "validated_cases": cases,
            "plugin_code_executed": False,
            "before": _summary(previous, request.plugin_id),
            "after": _summary(following, request.plugin_id),
            "shared_impacts": _shared_impacts(snapshot, candidate, request),
            "warnings": ["scope arrays replace inherited arrays; later parent additions are not inherited"]
            if changed and scope != "common" and request.family in {"routing", "origins", "hosts"}
            else [],
        }
        snapshot.verify()
        if changed and not dry_run:
            _publish(target, content, snapshot, host)
        return payload


def _shared_impacts(
    snapshot: ConfigurationSnapshot, candidate: Mapping[Path, dict[str, Any]], request: ConfigurationEdit
) -> list[dict[str, Any]]:
    if request.family not in {"target", "auth_hosts"}:
        return []
    from .runtime_view import shared_authentication_view

    default = snapshot.resolve(snapshot.documents)
    profiles = sorted(set(snapshot.profiles) | {default.selected_profile})
    return [
        {
            "profile": profile,
            "before": shared_authentication_view(snapshot.resolve(snapshot.documents, profile)),
            "after": shared_authentication_view(snapshot.resolve(candidate, profile)),
        }
        for profile in profiles
    ]


def _publish(target: Path, content: bytes, snapshot: ConfigurationSnapshot, host: str | None) -> None:
    existing_directory(target.parent, "configuration edit directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        descriptor, name = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".tmp", dir=target.parent)
        temporary = Path(name)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        # This command may have created its already-validated host directory.
        # Other new profiles/hosts, including empty ones, remain conflicts.
        expected = replace(snapshot, hosts=tuple(sorted(set(snapshot.hosts) | {host}))) if host else snapshot
        expected.verify()
        existing_regular_file(target, "configuration edit target", required=False)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _summary(resolved: ResolvedApplicationConfig | RuntimeConfiguration, plugin_id: str | None) -> dict[str, Any]:
    ids = (plugin_id,) if plugin_id is not None else tuple(resolved.config.plugin_settings)
    plugins = {}
    for name in ids:
        setting = resolved.config.plugin_settings.get(name)
        if setting is None:
            continue
        plugins[name] = {
            "enabled": setting.enabled,
            "selection_origins": list(setting.selection.origins),
            "namespaces": thaw_json(configuration_view(resolved).get(name, {})),
            "bindings": {
                binding_id: {
                    "origins": list(binding.origins),
                    "credential_access": binding.credential_access,
                    "login": binding.login,
                    "credential_names": sorted(binding.secrets),
                }
                for binding_id, binding in setting.auth_access.sites.items()
            },
            "sources": {
                key: value for key, value in resolved.origins.items() if key.startswith("plugin_settings." + name + ".")
            },
        }
    from .runtime_view import shared_authentication_view

    return {
        "shared_authentication": shared_authentication_view(resolved)
        if isinstance(resolved, RuntimeConfiguration)
        else {},
        "order": list(resolved.config.site_plugins.order),
        "plugins": plugins,
        "order_source": resolved.origins.get("site_plugins.order", "schema default"),
    }
