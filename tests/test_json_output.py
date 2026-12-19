"""Machine-readable command output with mocked/offline operations."""
import json
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def invoke(assistant, monkeypatch, capsys, *args):
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", *args])
    code = assistant.main()
    streams = capsys.readouterr()
    payload = json.loads(streams.out, parse_constant=lambda value: pytest.fail(value))
    assert isinstance(payload, dict)
    return code, payload, streams.err


@pytest.mark.parametrize("command", ["Taste status", "Show Taste status"])
def test_json_status_keeps_native_payload(assistant, monkeypatch, tmp_path, capsys, command):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "missing")
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", command)
    assert code == 0
    assert payload["action"] == "status"
    assert payload["section"] == "taste"
    assert payload["tables"][0]["status"] == "missing_database"
    assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize("option", ["--help", "--version"])
def test_json_early_parser_output(assistant, monkeypatch, capsys, option):
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", option)
    assert code == 0
    assert payload["ok"] is True
    assert payload["messages"]
    assert payload["results"] == []


@pytest.mark.parametrize("args", [("--json", "--unknown-option"), ("--json",)])
def test_json_argument_errors(assistant, monkeypatch, capsys, args):
    code, payload, err = invoke(assistant, monkeypatch, capsys, *args)
    assert code == 2
    assert payload["exit_code"] == 2
    assert not payload["ok"]
    assert payload["diagnostics"]
    assert "Error:" in err


def test_resume_notice_keeps_json_stdout_clean(assistant, monkeypatch, tmp_path, capsys):
    from types import SimpleNamespace
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    checkpoint = dl.write_resume_checkpoint(tmp_path,
        [{"kind": "song", "id": "a" * 11, "track_ids": ["a" * 11]}],
        "original", SimpleNamespace())
    before = checkpoint.read_bytes()
    code, payload, err = invoke(assistant, monkeypatch, capsys,
                                "--json", "--dry-run", "Taste status")
    assert code == 0 and payload["action"] == "status"
    assert "Found 1 download resume checkpoint" in err
    code, payload, err = invoke(assistant, monkeypatch, capsys,
                                "--json", "--dry-run", "--no-resume-notice", "Taste status")
    assert code == 0 and payload["action"] == "status"
    assert "resume checkpoint" not in err
    assert checkpoint.read_bytes() == before


def test_resume_without_checkpoint_fails_before_auth(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    code, payload, err = invoke(assistant, monkeypatch, capsys, "--json", "--resume")
    assert code == 1 and not payload["ok"]
    assert "No saved download or maintenance resume checkpoint found" in err


def test_json_operational_failure(assistant, monkeypatch, capsys):
    code, payload, err = invoke(assistant, monkeypatch, capsys, "--json",
                                "--db-limit", "1", "Taste status")
    assert code == 1
    assert payload["exit_code"] == 1
    assert "Status does not support pagination" in err
    assert any("Status does not support pagination" in line for line in payload["diagnostics"])


def test_json_lastfm_tracks(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(assistant, "lastfm_live", Mock(return_value=[("Jóga", ["Björk"], "Homogenic")]))
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", "--no-progress",
                              "List all my loved tracks on Last.fm")
    assert code == 0
    assert payload["ok"]
    assert payload["results"] == [{"type": "lastfm_tracks", "data": {
        "source": "lastfm-live", "scope": "loved", "count": 1,
        "tracks": [{"title": "Jóga", "artists": ["Björk"], "album": "Homogenic"}]}}]
    assert payload["messages"]


def test_json_preview_and_confirmation(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    answer = Mock(return_value="n")
    monkeypatch.setattr("builtins.input", answer)

    def artwork(args, confirm, *, config):
        dl.progress_print("Preview before confirmation")
        assert confirm("Apply? ") == "n"
        dl.progress_print("Cancelled")
        dl.record_json_result("example", {"applied": False, "nonfinite": float("nan")})

    monkeypatch.setattr(assistant, "_download_library_artwork", artwork)
    code, payload, err = invoke(assistant, monkeypatch, capsys, "--json", "--download-artwork")
    assert code == 0
    assert payload["messages"] == ["Preview before confirmation", "Cancelled"]
    assert "Preview before confirmation\nApply? " in err
    assert payload["results"][0]["data"] == {"applied": False, "nonfinite": None}
    answer.assert_called_once_with()


def test_json_interruption(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(assistant, "_refresh_tag_cache", Mock(side_effect=KeyboardInterrupt))
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", "--refresh-tag-cache")
    assert code == 130
    assert payload["exit_code"] == 130
    assert not payload["ok"]


def test_json_native_stdout_cannot_pollute_document():
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    # Run with real process stdout/stderr descriptors, not pytest's Python streams.
    script = """
import os
import runpy
import sys
import ytmusic_download as dl
app = runpy.run_path("ytmusic-assistant")
def refresh(args, *, config):
    os.write(1, b"native diagnostic\\n")
    dl.progress_print("Finished")
app["main"].__globals__["_refresh_tag_cache"] = refresh
sys.argv = ["ytmusic-assistant", "--json", "--refresh-tag-cache", "--dry-run"]
raise SystemExit(app["main"]())
"""
    result = subprocess.run([sys.executable, "-c", script], cwd=root,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["messages"] == ["Finished"]
    assert "native diagnostic" in result.stderr


@pytest.mark.parametrize("flags,expected_resume", [
    ([], True),
    (["--no-resume"], False),
    (["--no-resume-notice"], False),
])
def test_interactive_startup_uses_newest_resume(assistant, monkeypatch, tmp_path, flags, expected_resume):
    import os
    import shlex
    import sys
    from types import SimpleNamespace
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    auth = tmp_path / "browser.json"
    auth.write_text("{}")
    auth.chmod(0o600)
    older = dl.write_resume_checkpoint(tmp_path, [{"kind": "song", "id": "a" * 11}], "original", SimpleNamespace())
    newer = dl.write_resume_checkpoint(tmp_path, [{"kind": "song", "id": "b" * 11}], "original", SimpleNamespace())
    os.utime(older, (1, 1))
    os.utime(newer, (2, 2))
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setitem(sys.modules, "ytmusicapi", SimpleNamespace(YTMusic=Mock()))
    monkeypatch.setattr(assistant, "browser_auth_snapshot", lambda text: None)
    monkeypatch.setattr(assistant, "Model", Mock())
    execute = Mock()
    monkeypatch.setattr(assistant, "execute", execute)
    monkeypatch.setattr(assistant, "input", Mock(return_value="" if expected_resume else "quit"))
    monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", "--auth", str(auth), "--no-progress", *flags])
    assert assistant.main() == 0
    if expected_resume:
        assert execute.call_args.args[2] == "Download retry file " + shlex.quote(str(newer))
        assert not execute.call_args.args[3].yes
    else:
        execute.assert_not_called()
    assert set(dl.find_resume_files(tmp_path)) == {older, newer}


@pytest.mark.parametrize("command", [("--sync-mp3",), ("--copy-mp3",), ("Copy music as MP3",)])
def test_main_mp3_copy_preview_without_auth(assistant, monkeypatch, tmp_path, capsys, command):
    import sync_mp3
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    (source / "song.webm").write_bytes(b"synthetic audio")
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "missing-config")
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("Must not start inference")))
    monkeypatch.setattr(sync_mp3, "convert", Mock(side_effect=AssertionError("Preview cannot convert")))
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", "--no-progress",
                              *command, "--source", str(source), "--destination", str(destination),
                              "--dry-run", "--workers", "16")
    assert code == 0
    assert payload["results"] == [{"type": "mp3_sync", "data": {
        "source": str(source), "destination": str(destination), "preview": True,
        "cancelled": False, "missing": 1, "copied": 0, "existing": 0, "failed": 0}}]
    assert not list(destination.iterdir())
    assert not (tmp_path / "missing-config").exists()


@pytest.mark.parametrize("args", [
    ("--sync-mp3",),
    ("--destination", "/tmp", "Taste status"),
    ("--copy-mp3", "--destination", "/tmp", "--refresh-tag-cache"),
])
def test_main_mp3_copy_rejects_missing_destination_and_unrelated_commands(assistant, monkeypatch, capsys, args):
    code, payload, _ = invoke(assistant, monkeypatch, capsys, "--json", *args)
    assert code == 2 and not payload["ok"]
