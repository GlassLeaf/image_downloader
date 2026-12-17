from __future__ import annotations

import httpx
import pytest
from support.vault import MemoryKeys

from image_downloader.credentials.vault import CredentialVault
from image_downloader.exceptions import AuthScopeError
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
