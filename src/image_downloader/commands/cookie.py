"""cookie CLI command implementation."""

from __future__ import annotations

import asyncio
import getpass
import sys
import warnings
from functools import partial
from pathlib import Path

from .._diagnostic import classified
from ..configuration.documents import document_error
from ..credentials.vault import CredentialVault
from ..exceptions import AuthenticationError
from ..storage.auth_sessions import BindingCookieStore
from ..storage.transactions import finish_transaction
from .constants import EXIT_SUCCESS
from .context import execution_context
from .outcome import CommandOutcome
from .prepared import CookieArguments, PreparedCommand
from .setup import (
    _persist_initial_user_config,
    _resolved_config_for,
)


def _confirmed_export_passphrase() -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            passphrase = getpass.getpass("Passphrase: ")
            if not passphrase:
                raise classified(
                    AuthenticationError("cookie export passphrase is required"),
                    "core_cookie_export_passphrase_is_required_3d1a78e9",
                    phase="cookie_storage",
                )
            confirmation = getpass.getpass("Confirm passphrase: ")
    except (EOFError, getpass.GetPassWarning):
        raise classified(
            AuthenticationError("cookie export passphrase input was interrupted"),
            "cookie_export_passphrase_input_interrupted",
            phase="cookie_storage",
        ) from None
    if confirmation != passphrase:
        raise classified(
            AuthenticationError("cookie export passphrases do not match"),
            "cookie_export_passphrases_do_not_match",
            phase="cookie_storage",
        )
    return passphrase


class CookieCommandHandler:
    async def handle(self, command: PreparedCommand, outcome: CommandOutcome) -> int:
        args = command.arguments
        assert isinstance(args, CookieArguments)
        action, value = args.cookie_action, args.cookie_value
        if args.plugin_id is None or args.binding is None:
            raise document_error("cookie", "cookie operations require --plugin ID and --binding NAME")
        resolved = _resolved_config_for(args, None, rewrite_user_layers=True)
        config, source = resolved.config, resolved.source
        binding = resolved.bindings.get(args.plugin_id, {}).get(args.binding)
        if binding is None:
            raise document_error("binding", "cookie operation requires a defined authentication binding")
        if binding.site.mode != "standard":
            raise document_error("binding", "cookie import/export requires a persistent authentication binding")
        _persist_initial_user_config(source)
        infrastructure = execution_context().infrastructure
        vault = infrastructure.vault(config) if infrastructure is not None else CredentialVault.from_config(config)
        credentials = vault.profile(config.profile.default)
        cookie_store = BindingCookieStore(
            credentials, binding.session_id(resolved.selected_profile, args.plugin_id), binding.site.origins
        )
        if action == "export":
            passphrase = _confirmed_export_passphrase()
            await finish_transaction(partial(cookie_store.export_file, Path(value), passphrase))
        elif action == "import":
            await asyncio.to_thread(cookie_store.import_file, Path(value), getpass.getpass("Passphrase: "))
        else:
            if args.chrome_user_data_dir is None:
                await asyncio.to_thread(cookie_store.import_browser, str(value))
            elif sys.platform == "win32":
                # browser-cookie3 imports WMI/COM even for explicit snapshots.
                # Keep those process-lived references on the CLI owner thread;
                # a short-lived executor thread can leave invalid COM references.
                cookie_store.import_browser(str(value), chrome_user_data_dir=args.chrome_user_data_dir)
            else:
                await asyncio.to_thread(
                    cookie_store.import_browser, str(value), chrome_user_data_dir=args.chrome_user_data_dir
                )
        # Cookies, passphrases and browser records never enter presentation data.
        return outcome.set_result({"operation": "cookie", "action": action, "target": str(value)}, EXIT_SUCCESS)
