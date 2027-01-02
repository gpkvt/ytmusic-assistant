"""The log names the request it belongs to, without accounts or inference."""
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant


@pytest.fixture
def run(assistant, tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(assistant, "_run_main_impl", lambda args, parser: 0)

    def call(*argv):
        monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", *argv])
        return assistant.main()
    return call


def test_request_is_the_first_stderr_line(run, capsys):
    request = "be my dj,\x1b[31m\n" + "long " * 100 + "end"
    assert run("--no-progress", request) == 0
    output = capsys.readouterr()
    first = output.err.splitlines()[0]
    assert first.startswith("⠿ Request: be my dj, [31m long long")
    assert first.endswith("long end") and "\x1b" not in first
    assert "Request:" not in output.out


def test_json_stdout_stays_one_object(run, capsys):
    assert run("--json", "Be my DJ") == 0
    output = capsys.readouterr()
    assert isinstance(json.loads(output.out), dict)
    assert output.err.count("Request: Be my DJ") == 1


def test_maintenance_flag_without_request_is_not_reported(run, capsys):
    assert run("--no-progress", "--refresh-tag-cache") == 0
    assert "Request:" not in capsys.readouterr().err


def test_shell_requests_are_reported_without_exit_word(assistant, tmp_path, monkeypatch, capsys):
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    auth.chmod(0o600)
    monkeypatch.setitem(sys.modules, "ytmusicapi", SimpleNamespace(YTMusic=lambda *a: object()))
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(assistant, "request_model", lambda args: None)
    monkeypatch.setattr(assistant, "execute", lambda *a, **k: 0)
    monkeypatch.setattr("builtins.input", Mock(side_effect=["List my playlists", "exit"]))
    monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", "--no-progress", "--auth", str(auth)])
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    assert assistant.main() == 0
    error = capsys.readouterr().err
    assert error.count("Request: List my playlists") == 1
    assert "Request: exit" not in error
