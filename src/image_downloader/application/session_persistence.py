"""Durable operation boundaries for confirmed persistent authentication sessions."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable, Iterable
from functools import partial
from http.cookiejar import CookieJar

from .._diagnostic import notice, relate
from ..storage.auth_sessions import AuthSessionStore
from ..storage.cookies import CookieSnapshot
from ..storage.transactions import settle_operation

SessionCheckpoint = dict[str, tuple[CookieSnapshot, str, str, tuple[str, ...]]]
SessionToSave = tuple[str, CookieSnapshot, CookieJar]


class SessionPersistence:
    """Track this CLI's committed local snapshots independently of worker generations."""

    def __init__(self, store: AuthSessionStore) -> None:
        self.store = store
        self._baselines: dict[str, CookieSnapshot] = {}

    def persist(self, sessions: Iterable[SessionToSave]) -> None:
        failure: Exception | None = None
        for key, original, current in sessions:
            baseline = self._baselines.get(key, original)
            try:
                self.store.persist_delta(
                    key, baseline, current, committed=partial(self._baselines.__setitem__, key)
                )
            except Exception as error:
                if failure is None:
                    failure = error
                else:
                    relate(failure, error)
        if failure is not None:
            raise failure


def warn_checkpoint(error: Exception) -> None:
    if not notice(error, "auth_session_checkpoint"):
        try:
            sys.stderr.write("warning: authentication session checkpoint failed; pending changes will be retried\n")
        except Exception:
            pass


async def persist_checkpoint(save: Callable[[], None]) -> None:
    # Do not abandon a thread holding the vault lock. A concurrent cancellation
    # must still propagate, including when an ordinary storage failure occurred.
    settled = await settle_operation(asyncio.to_thread(save))
    settled.raise_interruption()
    if settled.error is not None:
        if not isinstance(settled.error, Exception):
            raise settled.error
        warn_checkpoint(settled.error)
    if settled.cancellation is not None:
        raise settled.cancellation
