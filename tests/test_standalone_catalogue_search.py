import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def assistant():
    return runpy.run_path(str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))


@pytest.mark.parametrize(("command", "expected"), [
    ("search for die drei fragezeichen", ("die drei fragezeichen", None)),
    ("Search YouTube Music for Die Drei Fragezeichen", ("Die Drei Fragezeichen", None)),
    ("Search albums for Die Drei Fragezeichen", ("Die Drei Fragezeichen", "albums")),
    ("Please search catalogue for a title", ("a title", None)),
    ("Search database audio_tags artist:example", None),
    ("Add songs to my playlist", None),
])
def test_search_grammar(assistant, command, expected):
    assert assistant["catalogue_search_request"](command) == expected


def test_search_bypasses_ai_and_playlist_writes(assistant, capsys):
    yt = Mock()
    yt.search.return_value = [
        {"resultType": "artist", "artist": "Die drei ???", "browseId": "UCexample"},
        {"resultType": "album", "title": "Example album", "artists": [{"name": "Die drei ???"}],
         "browseId": "MPREb_example", "year": "2026"},
        {"resultType": "song", "title": "Example track", "videoId": "abcdefghijk"},
        {"resultType": "playlist", "title": "Example playlist", "browseId": "VLPLexample"},
        {"resultType": "video", "title": "Invalid ID", "videoId": "https://invalid.test"},
        None,
    ]
    model = Mock()
    assistant["execute"](yt, model, "search for die drei fragezeichen", SimpleNamespace(dry_run=True))
    yt.search.assert_called_once_with("die drei fragezeichen", limit=50)
    assert len(yt.mock_calls) == 1
    assert model.mock_calls == []
    result = capsys.readouterr()
    assert "[artist] Die drei ???" in result.out
    assert "[album] Example album" in result.out
    assert "https://music.youtube.com/browse/MPREb_example" in result.out
    assert "https://music.youtube.com/watch?v=abcdefghijk" in result.out
    assert "https://music.youtube.com/playlist?list=PLexample" in result.out
    assert "invalid.test" not in result.out
    assert "Results: 5" in result.out
    assert "Skipped 1 malformed" in result.err


def test_filtered_empty_search_and_invalid_request(assistant, capsys):
    yt = Mock()
    yt.search.return_value = []
    assistant["execute"](yt, None, "Search albums for example", SimpleNamespace(dry_run=True))
    yt.search.assert_called_once_with("example", limit=50, filter="albums")
    assert "Results: 0" in capsys.readouterr().out
    with pytest.raises(assistant["AssistantError"], match="Search requires"):
        assistant["execute"](yt, None, "Search for", SimpleNamespace(dry_run=True))
    with pytest.raises(assistant["AssistantError"], match="read-only"):
        assistant["execute"](yt, None, "Search for example", SimpleNamespace(dry_run=True, convert_mp3=True))
    assert yt.search.call_count == 1


def test_catalogue_errors_are_sanitized(assistant):
    yt = Mock()
    yt.search.side_effect = ValueError("sensitive provider detail")
    with pytest.raises(assistant["AssistantError"], match="Catalogue request failed") as error:
        assistant["execute"](yt, None, "Search for example", SimpleNamespace(dry_run=True))
    assert "sensitive provider detail" not in str(error.value)
