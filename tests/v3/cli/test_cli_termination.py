from __future__ import annotations

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from image_downloader import _termination
from image_downloader.commands import dispatch
from image_downloader.commands.outcome import CommandOutcome


@contextmanager
def _scope():
    owner = asyncio.current_task()
    assert owner is not None
    state = _termination._Termination(owner)
    token = _termination._ACTIVE.set(state)
    try:
        yield state
    finally:
        _termination._ACTIVE.reset(token)


@pytest.mark.parametrize("signum,code", [(1, 129), (2, 130), (15, 143)])
def test_first_request_sets_exit_code_and_cancels_only_once(signum, code):
    async def scenario():
        with _scope() as state:
            state.request(signum)
            state.request(2 if signum != 2 else 15)
            try:
                await asyncio.sleep(0)
            except asyncio.CancelledError as error:
                outcome = CommandOutcome("workflow", json_output=True)
                outcome.fail(error)
                outcome.set_result({"cancelled": True}, outcome.exit_code)
                assert outcome.payload()["execution"]["status"] == "cancelled"
                assert outcome.exit_code == code
            else:
                pytest.fail("the CLI task was not cancelled")
            await asyncio.sleep(0)
            assert _termination.cancellation_exit_code() == code
        assert _termination.cancellation_exit_code() == 130

    asyncio.run(scenario())


@pytest.mark.parametrize("signum,code", [(1, 129), (15, 143)])
def test_confirmation_interrupt_delivers_cancellation_without_second_request(monkeypatch, signum, code):
    async def scenario():
        with _scope() as state:

            def interrupt():
                state.interrupt_prompt(signum, None)

            monkeypatch.setattr("builtins.input", interrupt)
            with pytest.raises(asyncio.CancelledError):
                _termination.confirmation_input()
            assert state.delivered and _termination.cancellation_exit_code() == code
            state.request(signum)
            # A second pending cancellation here would interrupt finalization.
            await asyncio.sleep(0)

    asyncio.run(scenario())


def test_late_shutdown_cancellation_preserves_existing_failure():
    async def scenario():
        with _scope() as state:
            state.signal_number = 15
            successful = CommandOutcome("workflow", json_output=True)
            successful.set_result({}, 0)
            successful.cancel_finalization(asyncio.CancelledError())
            assert successful.exit_code == 143
            assert successful.execution.status == "success"
            assert successful.shutdown.status == "cancelled"

            failed = CommandOutcome("workflow", json_output=True)
            failed.fail(RuntimeError("original failure"))
            failed.cancel_finalization(asyncio.CancelledError())
            assert failed.exit_code == 1
            assert failed.execution.status == "failed"

    asyncio.run(scenario())


def test_posix_scope_restores_handlers_and_respects_ignored_signal(monkeypatch):
    async def scenario():
        initial = {1: "ignored", 2: "runner", 15: "default"}
        handlers = dict(initial)
        registered = {}
        loop = asyncio.get_running_loop()

        def add(signum, callback, *args):
            handlers[signum] = "event loop"
            registered[signum] = (callback, args)

        def remove(signum):
            del registered[signum]

        def restore(signum, handler):
            handlers[signum] = handler

        monkeypatch.setattr(_termination, "sys", SimpleNamespace(platform="linux"))
        monkeypatch.setattr(
            _termination,
            "signal",
            SimpleNamespace(
                SIGHUP=1,
                SIGINT=2,
                SIGTERM=15,
                SIG_IGN="ignored",
                getsignal=handlers.get,
                signal=restore,
            ),
        )
        monkeypatch.setattr(loop, "add_signal_handler", add)
        monkeypatch.setattr(loop, "remove_signal_handler", remove)
        with _termination.cli_termination():
            assert set(registered) == {2, 15}
            assert handlers[1] == "ignored"
            callback, args = registered[15]
            callback(*args)
            with pytest.raises(asyncio.CancelledError):
                await asyncio.sleep(0)
            assert _termination.cancellation_exit_code() == 143
        assert handlers == initial and not registered
        assert _termination.cancellation_exit_code() == 130

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "arguments, process_signals, expected",
    [
        (["workflow", "https://example.test/feed"], True, True),
        (["download", "https://example.test/page"], True, True),
        (["workflow", "https://example.test/feed", "--dry-run"], True, False),
        (["download", "https://example.test/page", "--refresh-update-snapshot"], True, False),
        (["inspect", "https://example.test/page"], True, False),
        (["workflow", "https://example.test/feed"], False, False),
    ],
)
def test_signal_scope_is_limited_to_process_level_download_and_workflow(
    monkeypatch, arguments, process_signals, expected
):
    active = []

    @contextmanager
    def scope():
        active.append(True)
        yield
        active.append(False)

    async def handle(command, outcome):
        assert bool(active) == expected
        return 0

    monkeypatch.setattr(dispatch, "cli_termination", scope)
    parsed = dispatch.build_parser().parse_args(arguments)
    monkeypatch.setattr(dispatch, "_COMMAND_HANDLERS", {parsed.command_handler: SimpleNamespace(handle=handle)})
    outcome = asyncio.run(dispatch._execute(parsed, process_signals=process_signals))
    assert outcome.exit_code == 0
    assert active == ([True, False] if expected else [])
