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
