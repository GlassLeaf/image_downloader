"""Profile-owned encrypted container of independent binding cookie jars."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.cookiejar import CookieJar
from typing import Any

from .._diagnostic import classified
from ..credentials.profile_store import ProfileCredentialStore
from ..credentials.vault_crypto import decode, encode
from ..exceptions import VaultError
from .cookies import CookieSnapshot, CookieStore, _deserialize, _serialize
from .interprocess_lock import InterProcessFileLock

PURPOSE = "auth_sessions"


def validate_sessions(data: bytes) -> dict[str, Any]:
    value = decode(data)
    if (
        not isinstance(value, dict)
        or set(value) != {"format", "sessions"}
        or type(value["format"]) is not int
        or value["format"] != 1
        or not isinstance(value["sessions"], dict)
    ):
        raise VaultError("corrupt")
    for name, cookies in value["sessions"].items():
        if not isinstance(name, str) or not re.fullmatch(r"[0-9a-f]{64}", name) or not isinstance(cookies, str):
            raise VaultError("corrupt")
        try:
            _deserialize(cookies)
        except (ValueError, TypeError, RecursionError):
            raise VaultError("corrupt") from None
    return value


class AuthSessionStore:
    def __init__(self, store: ProfileCredentialStore) -> None:
        self.store = store

    @contextmanager
    def _locked(self, *, write: bool = False) -> Iterator[None]:
        with self.store.vault.locked(write=write):
            path = self.store.vault.filesystem.path(self.store.vault.relative(self.store.profile, PURPOSE))
            # The vault root lock covers readers of an absent container too.
            if not path.parent.exists():
                if not write:
                    yield
                    return
                from ..credentials.vault_files import private_directory

                private_directory(
                    self.store.vault.filesystem, self.store.vault.relative(self.store.profile, PURPOSE).parent
                )
            with InterProcessFileLock(path.with_suffix(".lock"), timeout_seconds=self.store.vault.lock_timeout_seconds):
                yield

    def _load(self) -> dict[str, Any]:
        data = self.store.vault.read_locked(self.store.profile, PURPOSE)
        return {"format": 1, "sessions": {}} if data is None else validate_sessions(data)

    def load(self, session_id: str) -> CookieJar:
        self._check_id(session_id)
        with self._locked():
            cookies = self._load()["sessions"].get(session_id)
        return CookieJar() if cookies is None else _deserialize(cookies)

    def replace(self, session_id: str, jar: CookieJar) -> None:
        self._check_id(session_id)
        with self._locked(write=True):
            value = self._load()
            value["sessions"][session_id] = _serialize(jar)
            self.store.vault.write_locked(self.store.profile, PURPOSE, encode(value))

    @staticmethod
    def _check_id(session_id: str) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", session_id):
            raise VaultError("input")

    def persist_delta(
        self, session_id: str, baseline: CookieSnapshot, current: CookieJar, *,
        committed: Callable[[CookieSnapshot], None] | None = None,
    ) -> None:
        self._check_id(session_id)
        import time

        from .cookies import _cookie_record, _expired, _resolved_cookie

        after = CookieStore.snapshot(current)
        changed = {key: record for key, record in after.items() if baseline.get(key) != record}
        deleted = {key for key in baseline if key not in after and not _expired(baseline[key], time.time())}
        if not changed and not deleted:
            if committed is not None:
                committed(after)
            return
        with self._locked(write=True):
            value = self._load()
            existing_jar = (
                _deserialize(value["sessions"][session_id]) if session_id in value["sessions"] else CookieJar()
            )
            existing = CookieStore.snapshot(existing_jar)
            for key in deleted:
                if key in existing:
                    existing_jar.clear(*key)
            for key, record in changed.items():
                if _expired(record, time.time()):
                    if key in existing:
                        existing_jar.clear(*key)
                elif existing.get(key) != _cookie_record(_resolved_cookie(record, existing.get(key))):
                    existing_jar.set_cookie(_resolved_cookie(record, existing.get(key)))
            value["sessions"][session_id] = _serialize(existing_jar)
            self.store.vault.write_locked(self.store.profile, PURPOSE, encode(value))
            # A release failure after a successful publication must not cause
            # a later checkpoint to replay this delta over a newer writer.
            if committed is not None:
                committed(after)


class BindingCookieStore(CookieStore):
    """Normal import/export operations with an explicit destination binding."""

    def __init__(self, store: ProfileCredentialStore, session_id: str, origins: tuple[str, ...]) -> None:
        from ..configuration.auth_origins import OriginMatcher
        from .filesystem import FileSystem

        relative = store.vault.relative(store.profile, PURPOSE)
        root = store.vault.filesystem.path(relative).parent
        super().__init__(FileSystem(root), store=store)
        self.relative = relative.relative_to(relative.parent)
        self.path = self.filesystem.path(self.relative)
        self.lock_relative = self.relative.with_suffix(".lock")
        self.sessions = AuthSessionStore(store)
        self.session_id = session_id
        self.matcher = OriginMatcher.compile(origins)

    @contextmanager
    def _lock(self, *, write: bool = True) -> Iterator[None]:
        with self.sessions._locked(write=write):
            yield

    def load(self) -> CookieJar:
        with self._lock(write=False):
            return self._load_unlocked()

    def _load_unlocked(self) -> CookieJar:
        value = self.sessions._load()["sessions"].get(self.session_id)
        return CookieJar() if value is None else _deserialize(value)

    def _save_unlocked(self, jar: CookieJar) -> None:
        self._check_scope(jar)
        value = self.sessions._load()
        value["sessions"][self.session_id] = _serialize(jar)
        self.store.vault.write_locked(self.store.profile, PURPOSE, encode(value))

    def _check_scope(self, jar: CookieJar) -> None:
        from ..exceptions import AuthScopeError

        if any(not cookie.is_expired() and not self.matcher.accepts_cookie(cookie) for cookie in jar):
            raise classified(
                AuthScopeError("cookie import includes records outside the selected binding"),
                "auth_cookie_import_scope",
                {},
                field="origins",
                phase="authentication",
            )

    def _merge(self, target: CookieJar, imported: CookieJar) -> bool:
        self._check_scope(imported)
        return super()._merge(target, imported)
