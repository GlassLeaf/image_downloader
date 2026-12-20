from __future__ import annotations

from contextlib import contextmanager

import httpx
import pytest
from support.vault import MemoryKeys

from image_downloader.application.session_persistence import SessionPersistence
from image_downloader.credentials.vault import CredentialVault
from image_downloader.exceptions import AuthScopeError, VaultError
from image_downloader.storage.auth_sessions import AuthSessionStore, BindingCookieStore
from image_downloader.storage.cookies import CookieStore
from image_downloader.storage.filesystem import FileSystem


def jar(**values):
    cookies = httpx.Cookies()
    for name, value in values.items():
        cookies.set(name, value, domain="a.test", path="/")
    return cookies.jar


def test_session_updates_survive_other_sessions_and_stale_readers(tmp_path):
    vault = CredentialVault(tmp_path, keys=MemoryKeys())
    store = AuthSessionStore(vault.profile("default"))
    first, second = "a" * 64, "b" * 64
    store.replace(first, jar(original="one"))
    baseline = CookieStore.snapshot(store.load(first))
    store.replace(first, jar(original="one", concurrent="two"))
    store.replace(second, jar(other="three"))
    store.persist_delta(first, baseline, jar(original="one", added="four"))
    assert {cookie.name: cookie.value for cookie in store.load(first)} == {
        "original": "one",
        "concurrent": "two",
        "added": "four",
    }
    assert {cookie.name: cookie.value for cookie in store.load(second)} == {"other": "three"}
    assert not list(AuthSessionStore(vault.profile("other")).load(first))


def test_checkpoints_rebase_only_their_local_changes(tmp_path, monkeypatch):
    store = AuthSessionStore(CredentialVault(tmp_path, keys=MemoryKeys()).profile("default"))
    session, other = "a" * 64, "b" * 64
    store.replace(session, jar(token="initial", deleted="old"))
    original = CookieStore.snapshot(store.load(session))
    first, second = SessionPersistence(store), SessionPersistence(store)
    first.persist([(session, original, jar(token="first"))])
    second.persist([(session, original, jar(token="second", deleted="old", added="new"))])
    store.replace(other, jar(value="other"))
    path = store.store.vault.filesystem.path(store.store.vault.relative("default", "auth_sessions"))
    before = path.read_bytes()
    # Even when a replacement worker reports the original baseline, the parent
    # must not replay its already committed token or deletion.
    first.persist([(session, original, jar(token="first"))])
    assert before == path.read_bytes()
    assert {cookie.name: cookie.value for cookie in store.load(session)} == {"token": "second", "added": "new"}
    first.persist([(session, original, jar(token="third", local="new"))])
    assert {cookie.name: cookie.value for cookie in store.load(session)} == {
        "token": "third", "added": "new", "local": "new"
    }
    assert {cookie.name: cookie.value for cookie in store.load(other)} == {"value": "other"}
    monkeypatch.setattr(store, "_locked", lambda **kwargs: pytest.fail("unchanged checkpoint acquired a lock"))
    first.persist([(session, original, jar(token="third", local="new"))])


def test_checkpoint_write_failure_retains_changes_and_other_bindings_commit(tmp_path, monkeypatch):
    store = AuthSessionStore(CredentialVault(tmp_path, keys=MemoryKeys()).profile("default"))
    first, second = "a" * 64, "b" * 64
    checkpoints = SessionPersistence(store)
    persist = store.persist_delta

    def fail_first(key, *args, **kwargs):
        if key == first:
            raise OSError("test failure")
        persist(key, *args, **kwargs)

    monkeypatch.setattr(store, "persist_delta", fail_first)
    with pytest.raises(OSError):
        checkpoints.persist([(first, {}, jar(token="first")), (second, {}, jar(token="second"))])
    assert not list(store.load(first))
    assert [cookie.value for cookie in store.load(second)] == ["second"]
    monkeypatch.setattr(store, "persist_delta", persist)
    store.replace(second, jar(token="concurrent"))
    checkpoints.persist([(first, {}, jar(token="first")), (second, {}, jar(token="second"))])
    assert [cookie.value for cookie in store.load(first)] == ["first"]
    assert [cookie.value for cookie in store.load(second)] == ["concurrent"]


def test_checkpoint_security_failure_occurs_before_publication(tmp_path, monkeypatch):
    from image_downloader.credentials import vault_files

    store = AuthSessionStore(CredentialVault(tmp_path, keys=MemoryKeys()).profile("default"))
    session = "a" * 64
    store.replace(session, jar(token="old"))
    original = CookieStore.snapshot(store.load(session))
    checkpoints = SessionPersistence(store)
    restrict = vault_files.restrict

    def fail_file(path, *, directory):
        if not directory:
            raise OSError("test permissions failure")
        restrict(path, directory=directory)

    with monkeypatch.context() as patch:
        patch.setattr(vault_files, "restrict", fail_file)
        with pytest.raises(VaultError):
            checkpoints.persist([(session, original, jar(token="new"))])
    assert [cookie.value for cookie in store.load(session)] == ["old"]
    checkpoints.persist([(session, original, jar(token="new"))])
    assert [cookie.value for cookie in store.load(session)] == ["new"]


def test_checkpoint_lock_release_failure_does_not_replay_committed_delta(tmp_path, monkeypatch):
    vault = CredentialVault(tmp_path, keys=MemoryKeys())
    store = AuthSessionStore(vault.profile("default"))
    other_store = AuthSessionStore(vault.profile("default"))
    checkpoints = SessionPersistence(store)
    key = "a" * 64
    original_lock = store._locked

    @contextmanager
    def lock_with_failed_release(*, write=False):
        with original_lock(write=write):
            yield
        if write:
            raise OSError("test lock release failure")

    with monkeypatch.context() as patch:
        patch.setattr(store, "_locked", lock_with_failed_release)
        with pytest.raises(OSError):
            checkpoints.persist([(key, {}, jar(token="committed"))])
    assert [cookie.value for cookie in store.load(key)] == ["committed"]
    other_store.replace(key, jar(token="concurrent"))
    checkpoints.persist([(key, {}, jar(token="committed"))])
    assert [cookie.value for cookie in store.load(key)] == ["concurrent"]


def test_sessions_rotate_and_backup_restore_with_independent_keys(tmp_path):
    keys = MemoryKeys()
    source = tmp_path / "source"
    source.mkdir()
    vault = CredentialVault(source, keys=keys)
    store = AuthSessionStore(vault.profile("default"))
    store.replace("a" * 64, jar(session="canary"))
    vault.rotate_key()
    assert [cookie.value for cookie in store.load("a" * 64)] == ["canary"]
    backup = tmp_path / "backup.enc"
    vault.backup(backup, "test-only-passphrase")
    destination = tmp_path / "destination"
    destination.mkdir()
    restored = CredentialVault(destination, keys=keys)
    restored.restore(backup, "test-only-passphrase")
    assert restored.status()["vault_id"] != vault.status()["vault_id"]
    assert [cookie.value for cookie in AuthSessionStore(restored.profile("default")).load("a" * 64)] == ["canary"]


def test_legacy_export_import_requires_an_explicit_compatible_binding(tmp_path):
    vault = CredentialVault(tmp_path, keys=MemoryKeys())
    profile = vault.profile("default")
    legacy = CookieStore(FileSystem(tmp_path / "profiles/default/cookie"), store=profile)
    legacy.save(jar(session="legacy"))
    export = tmp_path / "cookie-export.enc"
    legacy.export_file(export, "test-only-passphrase")
    selected = BindingCookieStore(profile, "a" * 64, ("https://a.test:443",))
    selected.import_file(export, "test-only-passphrase")
    assert [cookie.value for cookie in selected.load()] == ["legacy"]
    before = vault.filesystem.path(vault.relative("default", "auth_sessions")).read_bytes()
    legacy.save(jar(session="changed"))
    other = httpx.Cookies(legacy.load())
    other.set("outside", "must-not-import", domain="other.test", path="/")
    legacy.save(other.jar)
    export = tmp_path / "out-of-scope.export"
    legacy.export_file(export, "test-only-passphrase")
    with pytest.raises(AuthScopeError):
        selected.import_file(export, "test-only-passphrase")
    assert vault.filesystem.path(vault.relative("default", "auth_sessions")).read_bytes() == before
