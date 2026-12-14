import argparse
import io
import sys
from unittest.mock import Mock

import pytest

from ytmusic_download import Progress, TerminalArgumentParser, progress_print


def test_plain_mode_disables_legacy_live_progress(monkeypatch, capsys):
    monkeypatch.setattr(Progress, "enabled", True)
    monkeypatch.setattr(Progress, "session_available", classmethod(lambda cls: False))
    monkeypatch.setattr(Progress, "_session_root", None)
    def operation():
        assert not Progress.enabled
        with Progress("Transient phase") as phase:
            assert phase.thread is None
            progress_print("Ordinary report")
        return 17
    assert Progress.run_terminal(operation) == 17
    assert Progress.enabled
    assert capsys.readouterr().out == "Ordinary report\n"


def test_argument_error_uses_session_when_available(monkeypatch, capsys):
    monkeypatch.setattr(Progress, "_session_root", None)
    monkeypatch.setattr(Progress, "session_available", classmethod(lambda cls: True))
    run = Mock(side_effect=lambda callback: callback())
    monkeypatch.setattr(Progress, "run_terminal", run)
    parser = TerminalArgumentParser(prog="assistant")
    parser.add_argument("--no-progress", action="store_true")
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--invalid"])
    assert exc.value.code == 2
    run.assert_called_once()
    assert "unrecognized arguments: --invalid" in capsys.readouterr().err


def test_argument_error_respects_no_progress(monkeypatch, capsys):
    monkeypatch.setattr(Progress, "_session_root", None)
    monkeypatch.setattr(Progress, "session_available", classmethod(lambda cls: True))
    run = Mock()
    monkeypatch.setattr(Progress, "run_terminal", run)
    parser = TerminalArgumentParser(prog="assistant")
    parser.add_argument("--no-progress", action="store_true")
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--no-progress", "--invalid"])
    assert exc.value.code == 2
    run.assert_not_called()
    assert "unrecognized arguments: --invalid" in capsys.readouterr().err


def test_custom_output_stream_stays_plain(monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(Progress, "_session_root", None)
    progress_print("a", "b", sep=":", end="!", file=stream)
    assert stream.getvalue() == "a:b!"
