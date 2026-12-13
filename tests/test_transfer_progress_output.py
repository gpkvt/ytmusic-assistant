import io
from types import SimpleNamespace

import pytest

import ytmusic_download as download


class Terminal(io.StringIO):
    def isatty(self):
        return True

    @property
    def encoding(self):
        return "utf-8"


@pytest.fixture
def transfer(monkeypatch):
    stdout = Terminal()
    phase = download.Progress("Downloading tracks", 2)
    phase.stream = Terminal()
    overall = download.Progress("Overall progress")
    clears = []
    monkeypatch.setattr(download, "sys", SimpleNamespace(stdout=stdout, stderr=phase.stream))
    monkeypatch.setattr(download.Progress, "_current", phase)
    monkeypatch.setattr(download.Progress, "_operation", overall)
    monkeypatch.setattr(download.Progress, "clear", lambda: clears.append(True))
    monkeypatch.setattr(download, "VERBOSE_DOWNLOADS", False)
    monkeypatch.setenv("NO_COLOR", "1")
    return phase, overall, stdout, clears


@pytest.mark.parametrize("interrupt", [False, True])
def test_transfer_diagnostics_do_not_clear_frame(transfer, interrupt):
    phase, overall, stdout, clears = transfer

    def run():
        with phase.defer_transfer_output():
            download.progress_print("WARNING: first", flush=True)
            download.status_print("warning", "second", flush=True)
            download.progress_print("ERROR: third\n", end="")
            assert clears == []
            assert stdout.getvalue() == ""
            assert overall.diagnostics == [
                "WARNING: first", "Warning: second", "ERROR: third",
            ]
            if interrupt:
                raise KeyboardInterrupt

    if interrupt:
        with pytest.raises(KeyboardInterrupt):
            run()
    else:
        run()

    assert clears == [True]
    assert phase.deferred_terminal_output is None
    assert stdout.getvalue().splitlines() == [
        "⠿⠇ WARNING: first", "⠿⠇ second", "× ERROR: third",
    ]


def test_verbose_transfer_retains_immediate_output(transfer, monkeypatch):
    phase, overall, stdout, clears = transfer
    monkeypatch.setattr(download, "VERBOSE_DOWNLOADS", True)
    with phase.defer_transfer_output():
        download.progress_print("WARNING: immediate")
        assert "WARNING: immediate" in stdout.getvalue()
        assert clears == [True]
        assert overall.diagnostics == ["WARNING: immediate"]


def test_redirected_transfer_retains_immediate_output(transfer, monkeypatch):
    phase, overall, _, clears = transfer
    stdout = io.StringIO()
    monkeypatch.setattr(download.sys, "stdout", stdout)
    with phase.defer_transfer_output():
        download.progress_print("WARNING: redirected")
        assert stdout.getvalue() == "WARNING: redirected\n"
        assert clears == [True]
        assert overall.diagnostics == ["WARNING: redirected"]


def test_empty_transfer_buffer_does_not_clear(transfer):
    phase, _, stdout, clears = transfer
    with phase.defer_transfer_output():
        pass
    assert stdout.getvalue() == ""
    assert clears == []
