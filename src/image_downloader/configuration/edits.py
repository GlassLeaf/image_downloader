"""Pure, purpose-aware edits of one format-v2 document."""

from __future__ import annotations

import re
from collections.abc import MutableMapping
from copy import deepcopy
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from ..diagnostics import configuration_error
from .documents import validate_document
from .host_groups import HOST_GROUP_NAME, normalize_host_groups
from .hosts import normalize_host, site_file_name
from .models import _valid_plugin_id
from .resolution import ResolvedApplicationConfig
from .runtime_configuration import RuntimeConfiguration
from .runtime_documents import AuthTargetDocument, RuntimeBindingDocument, RuntimePluginDocument


def edit_error(message: str) -> None:
    raise configuration_error(message, "configuration_edit")


@dataclass(frozen=True)
class ConfigurationEdit:
    family: str
    action: str
    plugin_id: str | None = None
    name: str | None = None
    value: Any = None
    purpose: str | None = None
    before: str | None = None
    after: str | None = None
    input_source: tuple[Path, bytes] | None = None

    def validate(self) -> None:
        from .runtime_documents import named_entries

        if self.name is not None:
            named_entries({self.name: None})
        if self.plugin_id is not None and (
            not _valid_plugin_id(self.plugin_id) or self.plugin_id == "core.generic-html"
        ):
            edit_error("configuration editing requires an external reverse-DNS plugin ID")
        if self.before is not None and self.after is not None:
            edit_error("choose only one of --before and --after")
        if self.family in {"hosts", "auth_hosts"}:
            if self.purpose not in {"selection", "connection", "auth"}:
                edit_error("--purpose selection|connection|auth is required")
            if not self.name or not HOST_GROUP_NAME.fullmatch(self.name):
                edit_error("host group names must match [a-z][a-z0-9_]{0,63}")
            if self.action == "set" and not self.value:
                edit_error("config hosts set requires at least one --host")
        if self.family == "origins" and self.action == "set" and not self.value:
            edit_error("config plugin origins set requires at least one --origin")

    def filename(self) -> str:
        if self.family == "routing":
            return "app.yaml"
        if self.family in {"origins", "enabled", "binding", "credentials", "apply", "hosts"}:
            return f"plugin-settings/{self.plugin_id}.yaml"
        return "auth.yaml"


def scope_directory(root: Path, scope: str | None, profile: str | None, site: str | None) -> tuple[Path, str | None]:
    if profile is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", profile):
        edit_error("profile name must contain only letters, numbers, '_' or '-'")
    if scope not in {"common", "profile", "site"}:
        edit_error("writes require --scope common|profile|site")
    if scope == "common":
        if profile is not None or site is not None:
            edit_error("common scope does not accept --profile or --site")
        return root, None
    if scope == "profile":
        if profile is None or site is not None:
            edit_error("profile scope requires --profile and does not accept --site")
        return root / "profiles" / str(profile), None
    if site is None:
        edit_error("site scope requires --site global|HOST")
    assert site is not None
    host = None if site == "global" else normalize_host(site)[0]
    name = "global" if host is None else site_file_name(host)[:-5]
    parent = root if profile is None else root / "profiles" / profile
    return parent / "sites" / name, host


def _parent(
    document: MutableMapping[str, Any], path: tuple[str, ...], *, create: bool
) -> MutableMapping[str, Any] | None:
    current = document
    for part in path:
        if part not in current:
            if not create:
                return None
            current[part] = {}
        if not isinstance(current[part], MutableMapping):
            edit_error("the edited configuration member must be a mapping")
        # A YAML alias can share this mapping with another purpose. Detach every
        # edited ancestor; changing connections must not rewrite auth policy.
        current[part] = _detached(current[part])
        current = current[part]
    return current


def _detached(value: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    result: MutableMapping[str, Any]
    if callable(getattr(value, "non_merged_items", None)):
        # CommentedMap.__deepcopy__ promotes merged members to explicit keys.
        # A round trip preserves which members belong to this YAML layer.
        codec = YAML()
        codec.preserve_quotes = True
        codec.width = 4096
        stream = StringIO()
        codec.dump(value, stream)
        result = codec.load(stream.getvalue())
    else:
        result = deepcopy(value)
    pending: list[Any] = [result]
    seen = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        anchor = getattr(node, "yaml_set_anchor", None)
        if callable(anchor):
            anchor(None)
        if isinstance(node, MutableMapping):
            pending.extend(node.keys())
            pending.extend(node.values())
            pending.extend(getattr(node, "merge", ()))
        elif isinstance(node, (tuple, list)):
            pending.extend(node)
    return result


def _unset(parent: MutableMapping[str, Any], name: str) -> None:
    explicit = getattr(parent, "non_merged_items", None)
    if callable(explicit) and name in parent and name not in dict(explicit()):
        edit_error("cannot unset a value inherited through a YAML merge; edit the merge manually")
    parent.pop(name, None)


def apply_edit(
    document: MutableMapping[str, Any],
    request: ConfigurationEdit,
    previous: ResolvedApplicationConfig | RuntimeConfiguration,
    *,
    scope: str,
) -> None:
    value: Any
    path: tuple[str, ...]
    if request.family == "routing":
        _routing(document, request, previous)
        return
    if request.family == "apply":
        value = validate_document(RuntimePluginDocument, request.value)
        for key, item in value.items():
            document[key] = deepcopy(item)
        return
    if request.family in {"target", "credentials", "binding"}:
        _named_edit(document, request, scope)
        return
    if request.family == "auth_hosts":
        path = ("auth_host_groups", str(request.name))
        value = (
            list(normalize_host_groups({str(request.name): request.value})[str(request.name)])
            if request.action == "set"
            else None
        )
    elif request.family == "hosts":
        path = _group_path(request)
        value = (
            list(normalize_host_groups({str(request.name): request.value})[str(request.name)])
            if request.action == "set"
            else None
        )
    else:
        path = ("selection", "origins") if request.family == "origins" else ("enabled",)
        value = list(request.value) if request.family == "origins" else request.value
    parent = _parent(document, path[:-1], create=request.action != "unset")
    if parent is not None:
        if request.action == "unset":
            _unset(parent, path[-1])
        else:
            parent[path[-1]] = value


def _group_path(request: ConfigurationEdit) -> tuple[str, ...]:
    if request.purpose == "selection":
        return ("selection", "host_groups", str(request.name))
    if request.purpose == "auth":
        edit_error("use config auth hosts set/unset NAME for authentication host groups")
    return ("connections", "host_groups", str(request.name))


def _named_edit(document: MutableMapping[str, Any], request: ConfigurationEdit, scope: str) -> None:
    paths = {"target": ("targets",), "credentials": ("credentials",), "binding": ("auth", "bindings")}
    parent = _parent(document, paths[request.family], create=request.action != "unset")
    if parent is None:
        return
    name = str(request.name)
    if request.action == "unset" or request.action == "remove" and scope == "common":
        _unset(parent, name)
    elif request.action == "remove":
        parent[name] = None
    elif request.family == "credentials":
        value = validate_document(RuntimePluginDocument, {"credentials": {name: request.value}})
        parent[name] = value["credentials"][name]
    else:
        model = AuthTargetDocument if request.family == "target" else RuntimeBindingDocument
        parent[name] = validate_document(model, request.value)


def _routing(
    document: MutableMapping[str, Any],
    request: ConfigurationEdit,
    previous: ResolvedApplicationConfig | RuntimeConfiguration,
) -> None:
    order = list(previous.config.site_plugins.order)
    plugin_id = request.plugin_id
    if request.action == "clear":
        order = []
    elif request.action == "add":
        if plugin_id in order:
            edit_error("plugin is already registered; use config routing move")
        assert plugin_id is not None
        order.append(plugin_id)
    elif request.action in {"remove", "move"}:
        if plugin_id not in order:
            edit_error("plugin is not registered in the effective selection order")
        assert plugin_id is not None
        order.remove(plugin_id)
    if request.action == "move" and request.before is None and request.after is None:
        edit_error("config routing move requires --before or --after")
    anchor = request.before or request.after
    if anchor is not None:
        if anchor == plugin_id or anchor not in order:
            edit_error("the ordering anchor must be another registered plugin")
        if plugin_id in order:
            order.remove(plugin_id)
        assert plugin_id is not None
        order.insert(order.index(anchor) + (request.after is not None), plugin_id)
    parent = _parent(document, ("site_plugins",), create=True)
    assert parent is not None
    parent["order"] = order
