"""Regression tests for safe duplicate-playlist discovery."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def assistant(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))
    loader = importlib.machinery.SourceFileLoader("assistant_under_test", str(root / "ytmusic-assistant"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(__import__("sys").modules, loader.name, module)
    loader.exec_module(module)
    return module


def playlist(pid, title):
    return {"playlistId": pid, "title": title}


def test_unreadable_playlist_skips_its_title_but_other_groups_continue(assistant, capsys, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLbad", "Shared"), playlist("PLshared", "Shared"),
        playlist("PLfirst", "Independent"), playlist("PLduplicate", "Independent")
    ]
    valid = {"tracks": [{"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [
        {"tracks": [{"title": "missing video id"}]}, 
        {"tracks": [{"title": "missing video id"}]},
        {"tracks": [{"title": "missing video id"}]},
        valid, valid, valid
    ]
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)

    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    with pytest.raises(assistant.AssistantError, match="scan incomplete"):
        assistant.delete_duplicate_playlists(
            yt, SimpleNamespace(dry_run=True, yes=True)
        )

    output = capsys.readouterr().out
    assert "Independent" in output
    assert "Shared" not in output
    assert "Readable playlists:            3/4" in output
    assert "Same-title groups excluded:    1" in output
    assert "Deletion candidates:           1" in output
    assert "INCOMPLETE: previewed 1 duplicate playlist deletion(s)" in output
    assert results[0][0] == "duplicate_playlists"
    assert results[0][1]["incomplete"] is True
    assert results[0][1]["candidates"] == 1
    assert results[0][1]["unreadable_details"][0]["playlist_id"] == "PLbad"
    yt.delete_playlist.assert_not_called()


def test_transient_playlist_read_failure_is_retried(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [playlist("PLone", "Solo")]
    valid = {"tracks": [{"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [RuntimeError("temporary"), valid]
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True)
    )
    assert yt.get_playlist.call_count == 2


def test_unreadable_playlist_is_never_deleted(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLbad", "Same"), playlist("PLcopy", "Same")
    ]
    yt.get_playlist.return_value = {"tracks": None, "isEditable": True}
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    with pytest.raises(assistant.AssistantError, match="scan incomplete"):
        assistant.delete_duplicate_playlists(
            yt, SimpleNamespace(dry_run=False, yes=True)
        )
    yt.delete_playlist.assert_not_called()
    assert results[0][1]["incomplete"] is True
    assert results[0][1]["checked_playlists"] == 0
    assert results[0][1]["unreadable_playlists"] == 2
