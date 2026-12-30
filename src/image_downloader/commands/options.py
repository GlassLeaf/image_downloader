"""One ordered registry for CLI types, defaults, repetition, scope, and effects."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from .option_help import OPTION_HELP


class _HostAction(argparse.Action):
    """Keep existing host operands scalar; collect DNS groups for config hosts."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "command_handler", None) == "config" and "hosts" in getattr(
            namespace, "configuration_words", ()
        ):
            namespace.host_values = (*getattr(namespace, "host_values", ()), values)
        else:
            setattr(namespace, self.dest, values)


@dataclass(frozen=True)
class OptionDefinition:
    name: str
    commands: frozenset[str]
    converter: Callable[[str], object] | None = None
    default: object = None
    dest: str | None = None
    repeat: bool = False
    flag: bool = False
    choices: tuple[str, ...] | None = None
    metavar: str | None = None
    help: str | None = None
    no_effect: frozenset[str] = frozenset()
    group: str = "Other options"
    omitted: str = ""

    @property
    def attribute(self) -> str:
        return self.dest or self.name.replace("-", "_")

    def add_to(self, parser: argparse.ArgumentParser) -> None:
        if self.flag:
            parser.add_argument(
                "--" + self.name, dest=self.attribute, action="store_true", default=self.default, help=self.help
            )
            return
        parser.add_argument(
            "--" + self.name,
            dest=self.attribute,
            action="append" if self.repeat else _HostAction if self.name == "host" else "store",
            type=self.converter or str,
            choices=self.choices,
            metavar=self.metavar,
            default=[] if self.repeat else self.default,
            help=self.help,
        )


_DOWNLOAD = frozenset({"download", "workflow"})
_INSPECT = frozenset({"inspect", "download --inspect-only"})
_PLUGIN_MUTATIONS = frozenset({"plugin install", "plugin trust", "plugin revoke", "plugin uninstall"})
_PLUGIN = _PLUGIN_MUTATIONS | {"plugin list"}
_TARGETS = frozenset("state workflow " + action for action in ("targets", "set", "reset"))
_TARGET_MUTATIONS = frozenset({"state workflow set", "state workflow reset"})
_PRUNE_LOGS = frozenset({"state workflow prune-logs"})
_STATE = (
    frozenset("state workflow " + action for action in ("list", "show", "run", "history", "prune"))
    | _TARGETS
    | _PRUNE_LOGS
)
_CONFIG_EDITS = frozenset(
    {
        *("config routing " + action for action in ("add", "remove", "move", "clear")),
        *("config plugin " + member + " " + action for member in ("origins", "enabled") for action in ("set", "unset")),
        "config hosts set",
        "config hosts unset",
        "config auth binding set",
        *("config auth target " + action for action in ("set", "unset", "remove")),
        *("config auth hosts " + action for action in ("set", "unset")),
        *("config plugin credentials " + action for action in ("set", "unset", "remove")),
        *("config plugin auth binding " + action for action in ("set", "unset", "remove")),
        "config plugin apply",
        "config auth binding remove",
    }
)
_CONFIG_READS = frozenset(
    {
        "config routing list",
        "config auth binding show",
        "config auth target show",
        "config plugin credentials show",
        "config plugin auth binding show",
    }
)
_CONFIG = (
    _CONFIG_EDITS
    | _CONFIG_READS
    | frozenset(
        {"config path", "config explain", "config init", "config profile init", "config validate", "config migrate"}
    )
)
_CREDENTIAL = frozenset(
    f"credential {kind} {action}" for kind in ("plugin", "smtp") for action in ("set", "list", "delete")
)
_VAULT = frozenset(f"vault {action}" for action in ("init", "status", "backup", "restore", "rotate-key"))
_MANAGED = _CREDENTIAL | _VAULT
_RUNTIME = _DOWNLOAD | _INSPECT | _PLUGIN | {"doctor", "cookie"}
_VERIFY_WORKFLOW = frozenset({"verify workflow", "verify artifacts"})
_ALL = _RUNTIME | _STATE | _CONFIG | _VERIFY_WORKFLOW | {"verify logs"} | _MANAGED
_OVERRIDES = _DOWNLOAD | _INSPECT | {"doctor"}
_FORMAT = _DOWNLOAD | {"doctor", "config explain"}
_OUTPUT_NOOP = frozenset({"download --inspect-only", "download --refresh-update-snapshot"})
_IMAGE_FORMATS = ("ORIGINAL", "JPEG", "PNG", "WEBP")

OPTIONS: tuple[OptionDefinition, ...] = (
    OptionDefinition(
        "config",
        _RUNTIME
        | _STATE
        | _VERIFY_WORKFLOW
        | {"config explain", "config profile init", "config validate", "config migrate"}
        | _CONFIG_EDITS
        | _CONFIG_READS
        | _MANAGED,
        Path,
    ),
    OptionDefinition(
        "profile",
        _RUNTIME | _STATE | _VERIFY_WORKFLOW | {"config explain"} | _CREDENTIAL | _CONFIG_EDITS | _CONFIG_READS,
    ),
    OptionDefinition("scope", _CONFIG_EDITS, choices=("common", "profile", "site")),
    OptionDefinition("site", _CONFIG_EDITS, metavar="GLOBAL_OR_HOST"),
    OptionDefinition(
        "purpose", frozenset({"config hosts set", "config hosts unset"}), choices=("selection", "connection", "auth")
    ),
    OptionDefinition(
        "origin",
        frozenset(
            {
                "config plugin origins set",
                "config auth binding set",
                "config auth target set",
                "config plugin auth binding set",
            }
        ),
        repeat=True,
        dest="origin_values",
    ),
    OptionDefinition("before", frozenset({"config routing add", "config routing move"}) | _PRUNE_LOGS, metavar="ID"),
    OptionDefinition("after", frozenset({"config routing add", "config routing move"}), metavar="ID"),
    OptionDefinition(
        "credential",
        frozenset({"config auth binding set", "config plugin credentials set"}),
        repeat=True,
        dest="credential_values",
        metavar="NAME=REFERENCE",
    ),
    OptionDefinition(
        "credential-access",
        frozenset({"config auth binding set", "config plugin auth binding set"}),
        choices=("allow", "ask", "deny"),
    ),
    OptionDefinition(
        "login",
        frozenset({"config auth binding set", "config plugin auth binding set"}),
        choices=("allow", "ask", "deny"),
    ),
    OptionDefinition(
        "session-persistence",
        frozenset({"config auth binding set", "config plugin auth binding set"}),
        choices=("persistent", "ephemeral"),
    ),
    OptionDefinition("auth-use", frozenset({"config plugin auth binding set"}), choices=("allow", "ask", "deny")),
    OptionDefinition("target", frozenset({"config plugin auth binding set"})),
    OptionDefinition("credentials", frozenset({"config plugin auth binding set"})),
    OptionDefinition("file", frozenset({"config plugin apply"}) | _VERIFY_WORKFLOW, Path, dest="input_file"),
    OptionDefinition("binding", frozenset({"cookie"})),
    OptionDefinition("url", frozenset({"config explain"}), dest="explain_url", metavar="URL"),
    OptionDefinition("plugin-root", _RUNTIME | _TARGETS | {"config explain", "config init"} | _MANAGED, Path),
    OptionDefinition(
        "data-root", _RUNTIME | _STATE | _VERIFY_WORKFLOW | {"config explain", "config init"} | _MANAGED, Path
    ),
    OptionDefinition(
        "yes",
        _RUNTIME | {"config init", "config profile init", "credential plugin delete", "credential smtp delete"},
        default=False,
        flag=True,
        no_effect=(_RUNTIME | {"config init", "config profile init"}) - _PLUGIN_MUTATIONS,
    ),
    OptionDefinition(
        "plugin-verification-override",
        _RUNTIME | _TARGETS | _CONFIG | _MANAGED,
        choices=("strict", "bypass-all", "bypass-catalog", "bypass-signature"),
        metavar="MODE",
        no_effect=_CONFIG | {"cookie", "plugin revoke", "plugin uninstall"} | _MANAGED,
    ),
    OptionDefinition("json", _ALL, default=False, dest="json_output", flag=True),
    OptionDefinition(
        "stdin",
        frozenset({"credential plugin set", "credential smtp set"}),
        default=False,
        dest="secret_stdin",
        flag=True,
    ),
    OptionDefinition("passphrase-stdin", frozenset({"vault backup", "vault restore"}), default=False, flag=True),
    OptionDefinition("resume", _VERIFY_WORKFLOW | {"vault rotate-key"}, default=False, flag=True),
    OptionDefinition("auth-binding-replace", _DOWNLOAD | _INSPECT, repeat=True, metavar="ID=JSON"),
    OptionDefinition("auth-binding-replace-file", _DOWNLOAD | _INSPECT, Path, repeat=True),
    OptionDefinition("auth-policy-patch", _DOWNLOAD | _INSPECT, repeat=True, metavar="ID=JSON"),
    OptionDefinition("auth-policy-patch-file", _DOWNLOAD | _INSPECT, Path, repeat=True),
    OptionDefinition("destination", frozenset({"config migrate"}), Path, help="New absolute configuration directory"),
    OptionDefinition("apply", frozenset({"config migrate"}), default=False, flag=True, help="Write the migration"),
    OptionDefinition("plugin-config", _OVERRIDES, repeat=True, metavar="ID=JSON"),
    OptionDefinition("plugin-config-file", _OVERRIDES, Path, repeat=True, metavar="ABSOLUTE_PATH"),
    OptionDefinition("fallback-generic", _OVERRIDES, default="auto", choices=("auto", "enabled", "disabled")),
    OptionDefinition("no-console-log", _FORMAT, default=False, flag=True),
    OptionDefinition(
        "refresh-update-snapshot", frozenset({"download", "download --inspect-only"}), default=False, flag=True
    ),
    OptionDefinition("inspect-only", frozenset({"download", "download --inspect-only"}), default=False, flag=True),
    OptionDefinition("existing-file", _FORMAT, choices=("overwrite", "skip", "rename", "error")),
    OptionDefinition("image-format", _DOWNLOAD, choices=_IMAGE_FORMATS, no_effect=_OUTPUT_NOOP),
    OptionDefinition("image-quality", _DOWNLOAD, int, no_effect=_OUTPUT_NOOP),
    OptionDefinition(
        "output-dir",
        _DOWNLOAD | {"download --inspect-only"},
        Path,
        metavar="ABSOLUTE_PATH",
        no_effect=_OUTPUT_NOOP,
    ),
    OptionDefinition("level", _VERIFY_WORKFLOW, choices=("presence", "size", "hash"), help="Artifact check: level"),
    OptionDefinition("decode", _VERIFY_WORKFLOW, choices=("off", "unverified", "all"), help="Artifact check: decode"),
    OptionDefinition("include", _VERIFY_WORKFLOW, repeat=True, help="Artifact check: include"),
    OptionDefinition("exclude", _VERIFY_WORKFLOW, repeat=True, help="Artifact check: exclude"),
    OptionDefinition("reencoded", _VERIFY_WORKFLOW, choices=("yes", "no"), help="Artifact check: reencoded"),
    OptionDefinition("decoded", _VERIFY_WORKFLOW, choices=("yes", "no"), help="Artifact check: decoded"),
    OptionDefinition("changed-size", _VERIFY_WORKFLOW, flag=True, help="Artifact check: changed size"),
    OptionDefinition("max-seconds", _VERIFY_WORKFLOW, int, help="Artifact check: max seconds"),
    OptionDefinition("max-read-bytes", _VERIFY_WORKFLOW, int, help="Artifact check: max read bytes"),
    OptionDefinition("min-bytes", _VERIFY_WORKFLOW, int, help="Artifact check: min bytes"),
    OptionDefinition("max-bytes", _VERIFY_WORKFLOW, int, help="Artifact check: max bytes"),
    OptionDefinition("min-width", _VERIFY_WORKFLOW, int, help="Artifact check: min width"),
    OptionDefinition("max-width", _VERIFY_WORKFLOW, int, help="Artifact check: max width"),
    OptionDefinition("min-height", _VERIFY_WORKFLOW, int, help="Artifact check: min height"),
    OptionDefinition("max-height", _VERIFY_WORKFLOW, int, help="Artifact check: max height"),
    OptionDefinition("min-frames", _VERIFY_WORKFLOW, int, help="Artifact check: min frames"),
    OptionDefinition("max-frames", _VERIFY_WORKFLOW, int, help="Artifact check: max frames"),
    OptionDefinition("source-dir", frozenset({"verify workflow"}), Path, metavar="ABSOLUTE_PATH"),
    OptionDefinition(
        "directory-format", _DOWNLOAD | {"download --inspect-only"}, metavar="FORMAT", no_effect=_OUTPUT_NOOP
    ),
    OptionDefinition(
        "plugin",
        _DOWNLOAD
        | _INSPECT
        | {"state workflow list", "state workflow show", "state workflow history"}
        | _TARGETS
        | {"cookie"},
        dest="plugin_id",
        metavar="ID",
    ),
    OptionDefinition("force-plugin", _DOWNLOAD | _INSPECT, dest="force_plugin_id", metavar="ID"),
    OptionDefinition("plugin-download-policy", _DOWNLOAD, repeat=True, metavar="ID=JSON"),
    OptionDefinition("plugin-download-policy-file", _DOWNLOAD, Path, repeat=True, metavar="ABSOLUTE_PATH"),
    OptionDefinition(
        "inspection-data", _INSPECT, default=argparse.SUPPRESS, choices=("url", "http", "all"), metavar="LEVEL"
    ),
    OptionDefinition("manifest-only", _INSPECT, default=False, flag=True),
    OptionDefinition("expected-key-id", frozenset({"plugin install", "plugin trust"}), metavar="FINGERPRINT"),
    OptionDefinition("allow-key-change", frozenset({"plugin install", "plugin trust"}), default=False, flag=True),
    OptionDefinition("allow-downgrade", frozenset({"plugin install", "plugin trust"}), default=False, flag=True),
    OptionDefinition("restore-trust", frozenset({"plugin install", "plugin trust"}), default=False, flag=True),
    OptionDefinition("allow-unsigned", frozenset({"plugin install"}), default=False, flag=True),
    OptionDefinition("content-digest", frozenset({"plugin trust"}), metavar="DIGEST"),
    OptionDefinition("forget-trust", frozenset({"plugin uninstall"}), default=False, flag=True),
    OptionDefinition(
        "host",
        frozenset({"doctor", "config explain", "config hosts set", "config auth hosts set", "config routing list"}),
        help="bare host or absolute HTTP(S) URL",
    ),
    OptionDefinition(
        "chrome-user-data-dir",
        frozenset({"cookie"}),
        Path,
        metavar="ABSOLUTE_PATH",
        help="explicit Chrome Default profile source; cookie browser-import only",
    ),
    OptionDefinition("limit", frozenset({"state workflow history"}), int, help="history limit (default: 20)"),
    OptionDefinition("run-id", _PRUNE_LOGS | {"verify artifacts"}, metavar="RUN_ID"),
    OptionDefinition(
        "dry-run",
        frozenset({"workflow", "state workflow prune"}) | _TARGET_MUTATIONS | _CONFIG_EDITS | _PRUNE_LOGS,
        default=False,
        flag=True,
        help="preview workflow URL selection, state changes or history pruning",
    ),
    OptionDefinition("candidate-scope", frozenset({"workflow"}) | _TARGETS, choices=("all", "updated")),
    OptionDefinition(
        "url-regex",
        _TARGETS,
        metavar="PATTERN",
        help="case-sensitive regex for download target URLs returned by a plugin",
    ),
    OptionDefinition(
        "all-matching-targets",
        _TARGETS,
        default=False,
        dest="all_targets",
        flag=True,
        help="select all matching target URLs; does not change the download scope",
    ),
    OptionDefinition(
        "filter-workflow-url",
        _TARGETS,
        metavar="WORKFLOW_INPUT_URL",
        help="filter saved targets by the original workflow input URL; does not execute plugins",
    ),
    OptionDefinition(
        "query-targets-from-workflow-url",
        _TARGETS,
        metavar="WORKFLOW_INPUT_URL",
        help=(
            "run the plugin's update check using this workflow input URL; no image downloads; "
            "targets and dry-run do not save state"
        ),
    ),
    OptionDefinition("from-status", _TARGETS, choices=("completed", "pending", "cancelled")),
    OptionDefinition("status", frozenset({"state workflow set"}), choices=("completed", "pending", "cancelled")),
    OptionDefinition("workflow-progress-log", frozenset({"workflow"}), choices=("enabled", "disabled")),
    OptionDefinition("workflow-retries", frozenset({"workflow"}), int, help="extra workflow rounds (default: 1)"),
    OptionDefinition(
        "workflow-retry-delay", frozenset({"workflow"}), float, help="seconds before each retry round (default: 600)"
    ),
    OptionDefinition(
        "workflow-retry-timeout",
        frozenset({"workflow"}),
        float,
        help="positive retry duration including waits (default: unlimited)",
    ),
)

# Enrich the same definitions used by parsing; presentation never registers a
# competing set of arguments or defaults in the command hierarchy.
OPTIONS = tuple(
    replace(option, group=metadata[0], help=metadata[1], omitted=metadata[2])
    if (metadata := OPTION_HELP.get(option.name)) is not None
    else option
    for option in OPTIONS
)

# Conditional fallback exclusions are evaluated by common validation using the
# same canonical option names.
CONFLICT_GROUPS = (
    ("plugin", "force-plugin"),
    ("inspect-only", "refresh-update-snapshot"),
    ("filter-workflow-url", "query-targets-from-workflow-url"),
    ("before", "after"),
    ("run-id", "before"),
    ("url", "host"),
)
