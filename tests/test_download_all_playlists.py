import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ytmusic_download", ROOT / "ytmusic_download.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


@pytest.mark.parametrize("command", [
    "Download all playlists",
    "download every playlist",
    "Please download all my playlists.",
    "Download playlists",
    "Download my playlists",
    "Download all playlists from my library",
    "Download all playlists from YouTube Music",
    "  download every playlist!  ",
])
def test_all_playlists_request_expands_library_without_ai(command, monkeypatch):
    library = [
        {"playlistId": "PLabc123", "title": "Road trip"},
        {"playlistId": "PLdef456", "title": "Favorites"},
        {"title": "Malformed entry"},
        {"playlistId": "PLabc123", "title": "Road trip duplicate"},
    ]
    yt = Mock()
    yt.get_library_playlists.return_value = library
    monkeypatch.setattr(MODULE, "api", lambda method, **kwargs: method(**kwargs))
    model = Mock()

    result = MODULE.download_targets(yt, model, command, Mock(), Mock())

    assert result == [
        {"kind": "playlist", "id": "PLabc123", "title": "Road trip", "artist": "", "personal": True},
        {"kind": "playlist", "id": "PLdef456", "title": "Favorites", "artist": "", "personal": True},
    ]
    model.ask.assert_not_called()


def test_all_playlists_request_fails_cleanly_when_library_empty(monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    monkeypatch.setattr(MODULE, "api", lambda method, **kwargs: method(**kwargs))

    with pytest.raises(MODULE.DownloadError, match="No playlists found"):
        MODULE.download_targets(yt, Mock(), "Download all playlists", Mock(), Mock())


def test_specific_playlist_still_uses_normal_target_parser(monkeypatch):
    expected = [{"kind": "playlist", "title": "Road trip", "artist": "", "personal": False}]
    monkeypatch.setattr(MODULE, "targets", lambda model, command: expected)

    assert MODULE.download_targets(Mock(), Mock(), "Download playlist Road trip", Mock(), Mock()) == expected


def test_all_playlists_request_does_not_match_unrelated_commands():
    assert not MODULE.all_playlists_request("Download playlist Road trip")
    assert not MODULE.all_playlists_request("Download all albums")


UNNAMED = ["Download playlist", "download my playlist", "Please download the playlist.",
           "Download playlist from my library"]


@pytest.mark.parametrize("command", UNNAMED)
def test_unnamed_playlist_asks_and_never_selects_library(command, monkeypatch):
    monkeypatch.setattr(MODULE.sys, "stdin", Mock(isatty=lambda: True))
    yt, model = Mock(), Mock()
    confirm = Mock(return_value=" Road trip ")
    assert not MODULE.all_playlists_request(command)
    assert MODULE.download_targets(yt, model, command, Mock(), confirm) == [
        {"kind": "playlist", "title": "Road trip", "artist": "", "personal": "my playlist" in command}]
    confirm.assert_called_once()
    yt.get_library_playlists.assert_not_called()
    model.ask.assert_not_called()


def test_unnamed_playlist_accepts_link(monkeypatch):
    monkeypatch.setattr(MODULE.sys, "stdin", Mock(isatty=lambda: True))
    link = "https://music.youtube.com/playlist?list=PLabc123"
    result = MODULE.download_targets(Mock(), Mock(), "Download playlist", Mock(), Mock(return_value=link))
    assert [(row["kind"], row["id"]) for row in result] == [("playlist", "PLabc123")]


@pytest.mark.parametrize("answer", [{"return_value": "  "}, {"side_effect": EOFError}])
def test_unnamed_playlist_cancels(answer, monkeypatch):
    monkeypatch.setattr(MODULE.sys, "stdin", Mock(isatty=lambda: True))
    yt = Mock()
    with pytest.raises(MODULE.DownloadError, match="cancelled"):
        MODULE.download_targets(yt, Mock(), "Download playlist", Mock(), Mock(**answer))
    yt.get_library_playlists.assert_not_called()


@pytest.mark.parametrize("json_output", [False, True])
def test_unnamed_playlist_requires_name_without_prompting(json_output, monkeypatch):
    monkeypatch.setattr(MODULE.sys, "stdin", Mock(isatty=lambda: json_output))
    if json_output:
        monkeypatch.setattr(MODULE.sys, "stdout", Mock(record_result=Mock()))
    yt, confirm = Mock(), Mock()
    with pytest.raises(MODULE.DownloadError, match="No playlist named"):
        MODULE.download_targets(yt, Mock(), "Download playlist", Mock(), confirm)
    confirm.assert_not_called()
    yt.get_library_playlists.assert_not_called()
