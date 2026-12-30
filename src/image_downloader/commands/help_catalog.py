"""Static command meanings and examples; never inspect user files to show help."""

from .._cli_help import CommandHelp

PROGRAM = "image-downloader"
PAGE = "https://example.test/gallery"
FEED = "https://example.test/feed"
RUN = "12345678-1234-4234-8234-123456789abc"
FILE = '"C:\\Downloads\\cookies.enc"'
SOURCE = '"C:\\Plugin Sources\\gallery"'
PLUGIN = "com.example.gallery"

URL = (("URL", "Absolute HTTP(S) URL of the page to process."),)
WORKFLOW_URL = (("WORKFLOW_URL", "Original workflow input URL, rather than a returned download target URL."),)
TARGET_URL = (("TARGET_URL", "Exact download target URL returned by a plugin, rather than the workflow input URL."),)


def command(
    summary: str,
    invocation: str,
    arguments: tuple[tuple[str, str], ...] = (),
    notes: tuple[str, ...] = (),
    variant: str = "--json",
    related: tuple[str, ...] = (),
) -> CommandHelp:
    base = f"{PROGRAM} {invocation}"
    return CommandHelp(summary, (base, f"{base} {variant}"), arguments, notes, related)


ROOT_GROUPS = (
    ("Download and inspect", ("download", "workflow", "inspect")),
    ("State and verification", ("state", "verify")),
    ("Configuration and diagnostics", ("config", "doctor")),
    ("Plugins and credentials", ("plugin", "cookie", "credential", "vault")),
)

COMMANDS = {
    "": CommandHelp(
        "Download images with local API v3 plugins, inspect requests, and manage saved state.",
        (f"{PROGRAM} download {PAGE}", f"{PROGRAM} workflow {FEED} --dry-run", f"{PROGRAM} help download"),
    ),
    "download": command(
        "Download images from a page using a matching site plugin.",
        f"download {PAGE}",
        URL,
        ("The bare-URL form is equivalent to download URL. Output overrides apply only to this invocation.",),
        '--output-dir "C:\\Downloads"',
        ("inspect", "workflow"),
    ),
    "download --inspect-only": command(
        "Inspect the manifest and image requests without downloading image bodies; alias of inspect.",
        f"download {PAGE} --inspect-only",
        URL,
        ("Manifest discovery and authentication may use the network. Request previews may contain secrets.",),
        "--manifest-only",
        ("inspect",),
    ),
    "download --refresh-update-snapshot": command(
        "List added or changed download URLs and save the independent update snapshot; do not download images.",
        f"download {FEED} --refresh-update-snapshot",
        URL,
        ("This operation updates its saved snapshot. Its history is independent of workflow completion state.",),
        related=("workflow",),
    ),
    "workflow": command(
        "Check a workflow input URL, select targets, download them, and retry unfinished work.",
        f"workflow {FEED}",
        URL,
        (
            "--dry-run performs one real update check, which may use authentication and network access. It does not "
            "save workflow state or download images; output settings and retry rounds are not simulated.",
        ),
        "--dry-run",
        ("state workflow", "verify workflow"),
    ),
    "inspect": command(
        "Inspect a manifest and resolved image requests without downloading image bodies.",
        f"inspect {PAGE}",
        URL,
        (
            "--inspection-data changes displayed fields only; --manifest-only skips image-request resolution. "
            "Manifest discovery and authentication may use the network. Previews may contain secrets.",
        ),
        "--manifest-only",
        ("download",),
    ),
    "doctor": command(
        "Diagnose effective configuration, plugin loading, and plugin selection.",
        "doctor",
        variant="--host example.test",
        related=("config explain", "plugin list"),
    ),
    "config": command("Locate, explain, or initialize application and profile configuration.", "config path"),
    "config path": command("Show standard configuration locations and automatic storage roots.", "config path"),
    "config validate": command(
        "Validate every user profile and site without loading plugins or accessing credentials.",
        'config validate --config "C:\\Config\\app.yaml"',
    ),
    "config migrate": command(
        "Inspect migration from current-v3 configuration; --apply writes a new, separate directory.",
        'config migrate --config "C:\\OldConfig\\app.yaml" --destination "C:\\NewConfig"',
        notes=("The source, credential store and cookies are never modified. An existing destination is rejected.",),
    ),
    "config explain": command(
        "Show effective configuration, configuration layers, and where each value originated.",
        "config explain",
        variant="--url https://example.test/gallery",
        related=("doctor",),
    ),
    "config init": command(
        "Create a configuration template; an existing file is never overwritten.",
        "config init",
        (("PATH", "Absolute destination file path; omitted: the fixed user configuration path."),),
        variant='--data-root "C:\\Image Data"',
    ),
    "config profile": command("Create profile-specific configuration overrides.", "config profile init work"),
    "config profile init": command(
        "Create an empty profile configuration, creating the main configuration if necessary.",
        "config profile init work",
        (("NAME", "Profile name using letters, digits, underscores, or hyphens."),),
    ),
    "plugin": command("List, install, trust, revoke, or uninstall local plugins.", "plugin list"),
    "plugin list": command("List catalog registrations and static verification diagnostics.", "plugin list"),
    "plugin install": command(
        "Verify, copy, and trust a plugin source directory in the configured plugin root.",
        f"plugin install {SOURCE}",
        (("SOURCE_DIR", "Existing absolute plugin source directory."),),
        variant="--expected-key-id FINGERPRINT --yes",
    ),
    "plugin trust": command(
        "Verify a plugin source and register its trust without copying the source directory.",
        f"plugin trust {SOURCE}",
        (("SOURCE_DIR", "Existing absolute plugin source directory."),),
        variant="--expected-key-id FINGERPRINT",
    ),
    "plugin revoke": command(
        "Revoke a plugin catalog registration while keeping installed files.",
        f"plugin revoke {PLUGIN}",
        (("ID", "Registered plugin identifier."),),
        variant="--yes",
    ),
    "plugin uninstall": command(
        "Remove installed files while preserving trust and revocation history.",
        f"plugin uninstall {PLUGIN}",
        (("ID", "Installed plugin identifier."),),
        variant="--yes",
    ),
    "cookie": command(
        "Export, import, or copy browser cookies for the selected profile.",
        f"cookie export {FILE} --plugin {PLUGIN} --binding main",
    ),
    "cookie export": command(
        "Export the selected profile's cookies to an encrypted file; prompts for a passphrase.",
        f"cookie export {FILE} --plugin {PLUGIN} --binding main",
        (("FILE", "Destination encrypted cookie file."),),
    ),
    "cookie import": command(
        "Import an encrypted cookie file into the selected profile; prompts for a passphrase.",
        f"cookie import {FILE} --plugin {PLUGIN} --binding main",
        (("FILE", "Encrypted cookie file to read."),),
    ),
    "cookie browser-import": command(
        "Copy cookies for a domain from a local browser into the selected profile.",
        f"cookie browser-import example.test --plugin {PLUGIN} --binding main",
        (("DOMAIN", "Cookie domain to import."),),
        variant='--chrome-user-data-dir "C:\\Browser Data"',
    ),
    "state": command(
        "View workflow registrations, inspect saved runs, or change target statuses.", "state workflow list"
    ),
    "state workflow": command(
        "Manage saved workflow state and execution history. Omitting the subcommand is equivalent to list.",
        "state workflow list",
        related=("workflow",),
    ),
    "state workflow list": command(
        "List saved workflow registrations and completion summaries.", "state workflow list"
    ),
    "state workflow show": command(
        "Show saved state for an original workflow input URL.",
        f"state workflow show {FEED}",
        WORKFLOW_URL,
    ),
    "state workflow history": command(
        "List saved workflow runs, optionally filtered by the original input URL.",
        "state workflow history",
        WORKFLOW_URL,
        variant="--limit 5",
        related=("state workflow run",),
    ),
    "state workflow run": command(
        "Show details of one saved workflow run.",
        f"state workflow run {RUN}",
        (("RUN_ID", "Identifier of a saved workflow execution; this operation only displays its record."),),
        related=("state workflow history", "verify workflow"),
    ),
    "state workflow prune": command(
        "Prune saved execution history according to configured retention and size limits.",
        "state workflow prune",
        variant="--dry-run",
    ),
    "state workflow prune-logs": command(
        "Delete selected workflow plans and both progress logs from one profile.",
        f"state workflow prune-logs --run-id {RUN} --dry-run",
        notes=("Choose --run-id or --before. No files are removed while a workflow is active in the profile.",),
        related=("state workflow prune",),
    ),
    "state workflow targets": command(
        "List download target URLs and their statuses, using saved registrations or a live update query.",
        "state workflow targets",
        TARGET_URL,
        variant=f"--filter-workflow-url {FEED}",
    ),
    "state workflow set": command(
        "Change approved target URLs to the requested status.",
        f"state workflow set {PAGE} --status completed",
        TARGET_URL,
        variant="--dry-run",
    ),
    "state workflow reset": command(
        "Change approved target URLs to pending so they can be selected by a later workflow.",
        f"state workflow reset {PAGE}",
        TARGET_URL,
        variant="--dry-run",
    ),
    "verify": command(
        "Check recorded log errors or match a saved workflow run to output files.", 'verify logs "C:\\Downloads"'
    ),
    "verify logs": command(
        "Check saved logs for recorded errors, incomplete sections, and indeterminate records.",
        'verify logs "C:\\Downloads"',
        (("PATH", "Absolute directory, or a single log.log or debug.log file."),),
        ("This checks recorded evidence, not image decoding or content integrity. No downloads are performed.",),
    ),
    "verify artifacts": command(
        "Check recorded sizes, SHA-256 and optional frame decoding for one run.",
        f'verify artifacts "D:\\Images" --run-id {RUN} --level hash --decode unverified',
        (("PATH", "Absolute output root containing image-verification."),),
        ("Use --file for one relative path, --include for patterns. Budgets stop between files.",),
    ),
    "verify workflow": command(
        "Check a saved run's selected URLs, expected files, and chapter logs under a source directory.",
        f'verify workflow {RUN} --source-dir "C:\\Downloads"',
        (("RUN_ID", "Canonical UUID of a saved workflow run."),),
        ("--source-dir is required. Add --level hash to compare the saved image bytes.",),
    ),
    "credential": command(
        "Manage plugin and SMTP credentials without displaying secret values.", "credential plugin list"
    ),
    "vault": command(
        "Manage the data-root-wide credential vault, backups, and encryption keys.",
        "vault status",
        notes=("Vault operations cover the entire data root and do not accept --profile.",),
    ),
}

for _kind in ("plugin", "smtp"):
    COMMANDS[f"credential {_kind}"] = command(
        f"Manage {_kind} credentials in the selected profile.", f"credential {_kind} list"
    )
    for _action in ("set", "list", "delete"):
        _arguments = (
            ()
            if _action == "list"
            else (
                ((("PLUGIN_ID", "Plugin identifier owning the credential."),) if _kind == "plugin" else ())
                + (("REF", "Credential reference name."),)
            )
        )
        _operand = "" if _action == "list" else (f" {PLUGIN}" if _kind == "plugin" else "") + " account"
        _summary = {
            "set": f"Store {_kind} credentials using hidden input or explicit standard input.",
            "list": f"List {_kind} credential references without revealing their values.",
            "delete": f"Delete a {_kind} credential reference after confirmation.",
        }[_action]
        COMMANDS[f"credential {_kind} {_action}"] = command(
            _summary,
            f"credential {_kind} {_action}{_operand}",
            _arguments,
            variant="--yes" if _action == "delete" else "--json",
        )

COMMANDS.update(
    {
        "config routing": command("Manage explicit automatic-selection order.", "config routing list"),
        "config routing list": command(
            "Show effective routing order, origins, and inheritance.", "config routing list"
        ),
        "config hosts": command(
            "Manage purpose-specific host groups.",
            f"config hosts set {PLUGIN} input --purpose selection --host example.test --scope common",
        ),
        "config plugin": command(
            "Manage user-owned plugin origins and enabled state.",
            f"config plugin origins set {PLUGIN} --origin https://example.test --scope common",
        ),
        "config plugin origins": command(
            "Set origins or inherit them from a parent layer.",
            f"config plugin origins set {PLUGIN} --origin https://example.test --scope common",
        ),
        "config plugin enabled": command(
            "Set enabled state or inherit it from a parent layer.",
            f"config plugin enabled set {PLUGIN} true --scope common",
        ),
        "config auth": command(
            "Manage shared authentication targets and variables; plugin permissions use config plugin auth.",
            f"config auth binding show {PLUGIN} personal",
        ),
        "config auth binding": command(
            "Removed spelling; use config plugin auth binding show/set/unset/remove.",
            f"config auth binding show {PLUGIN} personal",
        ),
    }
)
_CONFIG_PLUGIN_ARGUMENT = (("ID", "External reverse-DNS plugin ID, identical to its manifest ID."),)
for _verb in ("add", "remove", "move", "clear"):
    _operand = "" if _verb == "clear" else f" {PLUGIN}"
    _position = " --before com.example.other" if _verb == "move" else ""
    COMMANDS[f"config routing {_verb}"] = command(
        f"{_verb.capitalize()} automatic-selection routing in one layer.",
        f"config routing {_verb}{_operand}{_position} --scope common",
        _CONFIG_PLUGIN_ARGUMENT if _verb != "clear" else (),
        notes=(
            "Origins must be configured before add. Arrays replace inherited arrays; "
            "move requires --before or --after.",
        ),
        variant="--dry-run",
    )
for _member in ("origins", "enabled"):
    for _verb in ("set", "unset"):
        _value = (" --origin https://example.test" if _member == "origins" else " true") if _verb == "set" else ""
        COMMANDS[f"config plugin {_member} {_verb}"] = command(
            f"{_verb.capitalize()} plugin {_member} in one layer; unset reveals inherited values.",
            f"config plugin {_member} {_verb} {PLUGIN}{_value} --scope common",
            _CONFIG_PLUGIN_ARGUMENT + (("VALUE", "true enables the plugin; false disables it."),)
            if _member == "enabled" and _verb == "set"
            else _CONFIG_PLUGIN_ARGUMENT,
            variant="--dry-run",
        )
for _verb in ("set", "unset"):
    COMMANDS[f"config hosts {_verb}"] = command(
        f"{_verb.capitalize()} one purpose-specific host group; other namespaces remain independent.",
        f"config hosts {_verb} {PLUGIN} input --purpose selection"
        + (" --host example.test" if _verb == "set" else "")
        + " --scope common",
        _CONFIG_PLUGIN_ARGUMENT + (("NAME", "Host group name, using lowercase letters, digits, and underscores."),),
        variant="--dry-run",
    )
for _verb in ("show", "set", "remove"):
    _values = " --origin https://example.test --credential-access deny --login deny" if _verb == "set" else ""
    _scope = "" if _verb == "show" else " --scope common"
    COMMANDS[f"config auth binding {_verb}"] = command(
        "Removed spelling; use config plugin auth binding show/set/unset/remove.",
        f"config auth binding {_verb} {PLUGIN} personal{_values}{_scope}",
        _CONFIG_PLUGIN_ARGUMENT + (("NAME", "Authentication binding name within this plugin."),),
        variant="--json" if _verb == "show" else "--dry-run",
    )

for _action, _summary in (
    ("init", "Initialize the credential vault and its master key."),
    ("status", "Show vault readiness and key-rotation state without initializing it."),
    ("backup", "Create a passphrase-encrypted backup of the credential vault."),
    ("restore", "Restore the credential vault from a passphrase-encrypted backup."),
    ("rotate-key", "Rotate the vault master key or resume an interrupted rotation."),
):
    _has_file = _action in {"backup", "restore"}
    COMMANDS[f"vault {_action}"] = command(
        _summary,
        f"vault {_action}" + (' "C:\\Backups\\vault.enc"' if _has_file else ""),
        (("FILE", "Absolute backup file path."),) if _has_file else (),
        ("This operation covers the entire data root; --profile is not accepted.",),
    )


COMMANDS.update(
    {
        "config plugin credentials": command(
            "Manage named credential references without reading secrets.",
            f"config plugin credentials show {PLUGIN} personal",
        ),
        "config plugin apply": command(
            "Replace supplied top-level plugin settings in one file.",
            f'config plugin apply {PLUGIN} --file "C:\\Config\\plugin.yaml" --scope common',
            variant="--dry-run",
        ),
        "config plugin auth": command(
            "Manage plugin authentication permissions and targets.", f"config plugin auth binding show {PLUGIN} main"
        ),
        "config plugin auth binding": command(
            "Manage complete plugin-local authentication bindings.", f"config plugin auth binding show {PLUGIN} main"
        ),
        "config auth target": command(
            "Manage shared origin sets; targets do not grant permissions.", "config auth target show gallery"
        ),
        "config auth hosts": command(
            "Manage shared authentication-only host variables.",
            "config auth hosts set gallery --host example.test --scope common",
            variant="--dry-run",
        ),
    }
)
for _family in ("credentials", "auth binding"):
    for _verb in ("show", "set", "unset", "remove"):
        _values = ""
        if _verb == "set":
            _values = (
                " --credential password=GALLERY_PASSWORD"
                if _family == "credentials"
                else " --origin https://example.test --credential-access deny --login deny --auth-use deny"
            )
        _scope = "" if _verb == "show" else " --scope common"
        COMMANDS[f"config plugin {_family} {_verb}"] = command(
            f"{_verb.capitalize()} a whole plugin {_family}; unset reveals inherited settings.",
            f"config plugin {_family} {_verb} {PLUGIN} personal{_values}{_scope}",
            _CONFIG_PLUGIN_ARGUMENT + (("NAME", "Local binding or credential-set name."),),
            variant="--json" if _verb == "show" else "--dry-run",
        )
for _verb in ("show", "set", "unset", "remove"):
    COMMANDS[f"config auth target {_verb}"] = command(
        f"{_verb.capitalize()} a shared authentication origin set; references must remain valid.",
        f"config auth target {_verb} gallery"
        + (" --origin https://example.test" if _verb == "set" else "")
        + ("" if _verb == "show" else " --scope common"),
        (("NAME", "Shared target name."),),
        variant="--json" if _verb == "show" else "--dry-run",
    )
for _verb in ("set", "unset"):
    COMMANDS[f"config auth hosts {_verb}"] = command(
        f"{_verb.capitalize()} one shared authentication host variable.",
        f"config auth hosts {_verb} gallery" + (" --host example.test" if _verb == "set" else "") + " --scope common",
        (("NAME", "Authentication host-group name."),),
        variant="--dry-run",
    )
