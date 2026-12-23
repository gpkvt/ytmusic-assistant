"""Full library playlist listing, without model inference or writes."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant


@pytest.mark.parametrize("command", [
    "List all playlists", "List my playlists", "Show all my playlists",
    "Please show me all of my YouTube Music playlists!",
    "Display playlists", "list playlists",
])
def test_list_all_without_ai(assistant, command, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": f"Playlist {i}", "playlistId": f"PL{i}"} for i in range(65)
    ]
    model = Mock()
    assistant.execute(yt, model, command, SimpleNamespace(dry_run=True, yes=False))
    yt.get_library_playlists.assert_called_once_with(limit=None)
    model.ask.assert_not_called()
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    output = capsys.readouterr().out.splitlines()
    assert output == [f"Playlist {i}" for i in range(65)] + ["Total playlists: 65"]


@pytest.mark.parametrize("command", [
    'List playlists from "/tmp/spotify.zip"',
    "List songs in my playlists",
    "Show playlists by Muse",
    "Download all playlists",
])
def test_listing_does_not_intercept_other_commands(assistant, command):
    assert not assistant.is_playlist_listing(command)


def test_empty_library(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    assistant.list_library_playlists(yt)
    assert capsys.readouterr().out == "Total playlists: 0\n"


def test_duplicate_titles_are_preserved(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Same", "playlistId": "PL1"},
        {"title": "Same", "playlistId": "PL2"},
    ]
    assistant.list_library_playlists(yt)
    assert capsys.readouterr().out == "Same\nSame\nTotal playlists: 2\n"


@pytest.mark.parametrize("response", [None, {}, [{"title": "Valid"}, None], [{"title": ""}]])
def test_malformed_library_not_reported_as_complete(assistant, response, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = response
    with pytest.raises(assistant.AssistantError, match="could not verify the full list"):
        assistant.list_library_playlists(yt)
    assert capsys.readouterr().out == ""


def test_api_error_does_not_expose_credentials(assistant):
    yt = Mock()
    yt.get_library_playlists.side_effect = RuntimeError("secret request")
    with pytest.raises(assistant.AssistantError, match="Could not list playlists") as exc:
        assistant.list_library_playlists(yt)
    assert "secret request" not in str(exc.value)


def test_model_list_fallback(assistant, capsys):
    yt, model = Mock(), Mock()
    yt.get_library_playlists.return_value = [{"title": "Fallback"}]
    model.ask.return_value = {"action": "list"}
    assistant.execute(yt, model, "Which playlists do I have?", SimpleNamespace(dry_run=False, yes=False))
    yt.get_library_playlists.assert_called_once_with(limit=None)
    assert capsys.readouterr().out == "Fallback\nTotal playlists: 1\n"


def test_numbered_listing_assigns_one_based_ids_and_json(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Same", "playlistId": "PL1"},
        {"title": "Same", "playlistId": "PL2"},
        {"title": "Third", "playlistId": "PL3"},
    ]
    assistant.execute(yt, Mock(), "List playlists with numeric IDs", SimpleNamespace(dry_run=True, yes=False))
    assert capsys.readouterr().out.splitlines() == ["   1  Same", "   2  Same", "   3  Third", "Total playlists: 3"]
    assert assistant.is_playlist_listing_with_ids("Show my YouTube Music playlists with IDs")
    assert not assistant.is_playlist_listing_with_ids("List playlists from /tmp/export.zip")
