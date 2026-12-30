"""Presentation metadata; acceptance, types and choices live in options.py."""

GROUPS = (
    "Operation mode",
    "Configuration and profile",
    "Plugins",
    "Authentication",
    "Output location and naming",
    "Output setting overrides",
    "Inspection",
    "Workflow and retries",
    "Target selection and status",
    "Display and limits",
    "Preview and confirmation",
    "Credential input and recovery",
    "Browser cookie source",
)

# name: (purpose group, meaning, behavior when omitted).
OPTION_HELP = {
    "level": (
        "Inspection",
        "Check presence, byte size, or SHA-256. Enables artifact verification for workflow.",
        "hash for artifacts",
    ),
    "decode": (
        "Inspection",
        "After hash match, decode all images or only those without prior full-frame validation.",
        "unverified for hash",
    ),
    "include": ("Inspection", "Match a relative path or file name with a glob. Repeat for alternatives.", "no filter"),
    "exclude": ("Inspection", "Exclude matching relative paths or file names. Repeat to add exclusions.", "no filter"),
    "reencoded": ("Inspection", "Filter by final encoding performed by the core.", "no filter"),
    "decoded": ("Inspection", "Filter by full-frame inspection of the final bytes before save.", "no filter"),
    "changed-size": (
        "Inspection",
        "Report files missing or different in size. Requires a filesystem lookup per candidate.",
        "no filter",
    ),
    "max-seconds": ("Inspection", "Pause after this many seconds, finishing the current image.", "unlimited"),
    "max-read-bytes": ("Inspection", "Pause after this many image bytes, finishing the current file.", "unlimited"),
    "min-bytes": ("Inspection", "Minimum recorded bytes (inclusive).", "no filter"),
    "max-bytes": ("Inspection", "Maximum recorded bytes (inclusive).", "unlimited"),
    "min-width": ("Inspection", "Minimum recorded width (inclusive).", "no filter"),
    "max-width": ("Inspection", "Maximum recorded width (inclusive).", "unlimited"),
    "min-height": ("Inspection", "Minimum recorded height (inclusive).", "no filter"),
    "max-height": ("Inspection", "Maximum recorded height (inclusive).", "unlimited"),
    "min-frames": ("Inspection", "Minimum recorded frames (inclusive).", "no filter"),
    "max-frames": ("Inspection", "Maximum recorded frames (inclusive).", "unlimited"),
    "auth-use": (
        "Authentication",
        "Allow, ask, or deny core-managed Cookie and token use.",
        "required for binding set",
    ),
    "target": ("Authentication", "Use one shared authentication target.", "specify target or origins"),
    "credentials": ("Authentication", "Select a named credential-reference set.", "no credentials"),
    "binding": ("Authentication", "Select a local persistent binding for Cookie operations.", "required"),
    "file": ("Configuration and profile", "Read top-level plugin settings to replace from this YAML file.", "required"),
    "scope": ("Configuration and profile", "Edit only the common, profile, or site layer.", "required for writes"),
    "site": (
        "Configuration and profile",
        "Edit the global site layer or a normalized host layer.",
        "required for site scope",
    ),
    "purpose": (
        "Configuration and profile",
        "Select selection or connection; the old auth spelling redirects to config auth hosts.",
        "required",
    ),
    "origin": (
        "Configuration and profile",
        "Set an input origin or purpose-qualified expression; repeat for a list.",
        "required for set",
    ),
    "before": ("Configuration and profile", "Place the routing ID before this registered ID.", "append on add"),
    "after": ("Configuration and profile", "Place the routing ID after this registered ID.", "append on add"),
    "url": (
        "Configuration and profile",
        "Explain static selection for this absolute HTTP(S) URL; matches is not executed.",
        "no URL selection",
    ),
    "credential": (
        "Authentication",
        "Bind NAME=VAULT_REFERENCE; repeat for multiple names. Never pass secret values.",
        "no credentials",
    ),
    "credential-access": (
        "Authentication",
        "Explicitly allow, ask, or deny access to bound credentials.",
        "required for binding set",
    ),
    "login": ("Authentication", "Explicitly allow, ask, or deny login for this binding.", "required for binding set"),
    "session-persistence": (
        "Authentication",
        "Set persistent or ephemeral sessions for the entire binding.",
        "inherit defaults",
    ),
    "destination": (
        "Configuration and profile",
        "Write migration output to a new, separate absolute directory.",
        "required",
    ),
    "apply": ("Preview and confirmation", "Write the verified migration plan to the new directory.", "inspection only"),
    "auth-binding-replace": (
        "Authentication",
        (
            "Replace/add named bindings using ID=<JSON-object>; null deletes a binding. Unspecified "
            "bindings remain unchanged."
        ),
        "",
    ),
    "auth-binding-replace-file": (
        "Authentication",
        (
            "Read binding replacements/deletions from an absolute JSON file with plugin_id and "
            "bindings. Files precede inline replacements."
        ),
        "",
    ),
    "auth-policy-patch": (
        "Authentication",
        (
            "Patch the selected binding's credential_access, login, auth_use or session.persistence using "
            "ID=<JSON-object>; omitted fields keep their effective values."
        ),
        "",
    ),
    "auth-policy-patch-file": (
        "Authentication",
        ("Read policy changes from an absolute JSON file with plugin_id and patch. Files precede inline patches."),
        "",
    ),
    "host": (
        "Configuration and profile",
        "Resolve site-specific settings for a bare host or absolute HTTP(S) URL.",
        "no site-specific target",
    ),
    "config": (
        "Configuration and profile",
        "Read application settings from this absolute file path.",
        "uses the fixed user configuration, or bundled settings if absent",
    ),
    "profile": (
        "Configuration and profile",
        "Select the configuration and data profile by name.",
        "Uses configuration",
    ),
    "data-root": (
        "Configuration and profile",
        "Use this absolute directory as the data root for this invocation.",
        "Uses configuration",
    ),
    "plugin-root": ("Plugins", "Discover or manage plugins under this absolute directory.", "Uses configuration"),
    "plugin": ("Plugins", "Select a site plugin by ID; its URL matcher must accept the URL.", "automatic selection"),
    "force-plugin": (
        "Plugins",
        "Select an enabled external site plugin by ID, bypassing its URL matcher.",
        "automatic selection",
    ),
    "plugin-verification-override": (
        "Plugins",
        "Override plugin verification for this invocation only.",
        "Uses configuration",
    ),
    "plugin-config": ("Plugins", "Override plugin settings using ID=<JSON-object>; inline values override files.", ""),
    "plugin-config-file": ("Plugins", "Read plugin settings from an absolute JSON file with plugin_id and config.", ""),
    "plugin-download-policy": (
        "Plugins",
        "Override download policy using ID=<JSON-object>; inline values override files.",
        "",
    ),
    "plugin-download-policy-file": ("Plugins", "Read an absolute JSON file with plugin_id and download_policy.", ""),
    "fallback-generic": ("Plugins", "Control generic HTML fallback; auto preserves the configured setting.", ""),
    "expected-key-id": (
        "Plugins",
        "Expected signing key or key-set fingerprint obtained from a trusted source.",
        "Use an existing approved key",
    ),
    "allow-key-change": ("Plugins", "Approve a key change together with --expected-key-id.", ""),
    "allow-downgrade": ("Plugins", "Approve a downgrade while preserving the highest approved version.", ""),
    "restore-trust": ("Plugins", "Explicitly restore approval for a revoked plugin ID.", ""),
    "allow-unsigned": ("Plugins", "Install files without granting or restoring catalog approval.", ""),
    "content-digest": (
        "Plugins",
        "Approve this exact content digest for bypass-signature mode only.",
        "Verify signature",
    ),
    "forget-trust": ("Plugins", "Explicitly remove trust, revocation, and version history when uninstalling.", ""),
    "inspect-only": (
        "Operation mode",
        "Inspect the manifest and image requests instead of downloading; alias of inspect.",
        "",
    ),
    "refresh-update-snapshot": (
        "Operation mode",
        (
            "Check for updates, save the latest comparison snapshot, and list added or changed URLs "
            "without downloading images. This snapshot is independent of workflow state."
        ),
        "",
    ),
    "output-dir": (
        "Output location and naming",
        "Save downloads under this absolute directory for this invocation.",
        "Uses configuration",
    ),
    "source-dir": (
        "Inspection",
        (
            "Verify saved files and chapter logs under this absolute source directory. Use the output "
            "root of the recorded run; files are not changed."
        ),
        "required for verify workflow",
    ),
    "directory-format": (
        "Output location and naming",
        "Override the chapter directory naming template.",
        "Uses configuration",
    ),
    "existing-file": (
        "Output setting overrides",
        "Choose how to handle an existing output file.",
        "Uses configuration",
    ),
    "image-format": (
        "Image output",
        "Choose the final format, overriding output.image_format. ORIGINAL preserves final plugin bytes.",
        "uses output.image_format; null preserves the final format",
    ),
    "image-quality": (
        "Image output",
        "Set lossy JPEG/WEBP quality (0-100), overriding plugin quality and lossless requirements.",
        "uses plugin requirements",
    ),
    "inspection-data": (
        "Inspection",
        "Choose displayed inspection fields only; this does not reduce request resolution. "
        "http and all may expose credentials and request bodies.",
        "url",
    ),
    "manifest-only": ("Inspection", "Inspect only the manifest; do not resolve individual image requests.", ""),
    "candidate-scope": (
        "Workflow and retries",
        (
            "Select new, changed and unfinished candidates (updated), or every current candidate (all). "
            "This does not select all matching targets for a state change."
        ),
        "updated",
    ),
    "workflow-progress-log": (
        "Workflow and retries",
        "Enable or disable incremental workflow logs; the acquisition plan is still saved before downloads.",
        "Uses configuration",
    ),
    "workflow-retries": (
        "Workflow and retries",
        "Number of extra workflow rounds; an integer greater than or equal to 0.",
        "1",
    ),
    "workflow-retry-delay": (
        "Workflow and retries",
        "Seconds to wait before each retry round; finite and non-negative.",
        "600 seconds",
    ),
    "workflow-retry-timeout": (
        "Workflow and retries",
        "Maximum retry duration including waits, in finite positive seconds.",
        "unlimited",
    ),
    "url-regex": (
        "Target selection and status",
        "Match returned download target URLs with a case-sensitive regex.",
        "no regex filter",
    ),
    "all-matching-targets": (
        "Target selection and status",
        "Select all matching target URLs; does not change --candidate-scope.",
        "",
    ),
    "filter-workflow-url": (
        "Target selection and status",
        "Filter saved registrations by the original workflow input URL; does not execute plugins.",
        "no workflow URL filter",
    ),
    "query-targets-from-workflow-url": (
        "Target selection and status",
        "Run the plugin update check using this workflow "
        "input URL; may use authentication and network access, but downloads no images. "
        "Querying alone does not save state.",
        "use saved registrations",
    ),
    "from-status": ("Target selection and status", "Filter targets by their current status.", "all statuses"),
    "status": ("Target selection and status", "Set the status of approved targets.", "required for set"),
    "json": ("Display and limits", "Write one structured JSON result; help remains plain text.", ""),
    "no-console-log": (
        "Display and limits",
        "Disable console diagnostic logging for this invocation.",
        "Uses configuration",
    ),
    "limit": ("Display and limits", "Maximum number of saved runs to display; a positive integer.", "20"),
    "run-id": ("Target selection and status", "Select one workflow execution by its canonical UUID.", "use --before"),
    "dry-run": ("Preview and confirmation", "Preview planned actions without applying them.", ""),
    "yes": ("Preview and confirmation", "Skip the confirmation prompt for this change.", "confirmation required"),
    "stdin": (
        "Credential input and recovery",
        "Read the secret from standard input. SMTP expects a JSON object with "
        "username and password; plugin credentials expect a UTF-8 secret.",
        "hidden interactive input",
    ),
    "passphrase-stdin": (
        "Credential input and recovery",
        "Read the backup passphrase from standard input.",
        "hidden interactive input",
    ),
    "resume": ("Credential input and recovery", "Resume an interrupted key rotation.", "start a new key rotation"),
    "chrome-user-data-dir": (
        "Browser cookie source",
        "Read the Chrome Default profile from this existing absolute "
        "user-data directory. Only accepted by cookie browser-import.",
        "automatic browser selection",
    ),
}
