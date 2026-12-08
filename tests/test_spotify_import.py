"""Mocked Spotify playlist import tests; no OAuth browser or live API."""
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from test_playlist_verification import assistant


PID = "A" * 22
OTHER = "B" * 22
VIDEO = "abcdefghijk"
BASE = "https://api.spotify.com/v1/"
URL = "https://open.spotify.com/playlist/" + PID + "?si=example"


@pytest.mark.parametrize("command, expected", [
    ('Import private Spotify playlist "My Mix" as "Copy"', ("My Mix", "Copy", True, True)),
    ('Import Spotify playlist "My Mix"', ("My Mix", None, True, False)),
    ("Import this Spotify playlist: " + URL, (URL, None, False, False)),
    ("Import private Spotify playlist " + URL, (URL, None, False, True)),
    ("Import Spotify playlist spotify:playlist:" + PID, ("spotify:playlist:" + PID, None, False, False)),
    ('Import "/tmp/music.csv" as "Copy"', ("/tmp/music.csv", "Copy", False, False)),
])
def test_import_syntax(assistant, command, expected):
    assert assistant.import_plan(command) == expected


def test_private_name_lookup_and_pagination(assistant, monkeypatch):
    auth = Mock(return_value="test-token")
    api = Mock(side_effect=[
        {"items": [{"id": OTHER, "name": "Other"}], "next": "ignored"},
        {"items": [{"id": PID, "name": "My Mix"}], "next": None},
        {"name": "My Mix", "public": False, "collaborative": False},
        {"items": [{"item": {"name": "First", "artists": [{"name": "Artist"}]}}], "next": "ignored"},
        {"items": [{"track": {"name": "Second", "artists": [{"name": "Artist"}]}}], "next": None},
    ])
    monkeypatch.setattr(assistant, "spotify_authorize", auth)
    monkeypatch.setattr(assistant, "spotify_json", api)
    assert assistant.read_spotify("my mix", by_name=True) == (
        "My Mix", [("First", ["Artist"]), ("Second", ["Artist"])], True
    )
    auth.assert_called_once_with()
    assert api.call_args_list == [
        call(BASE + "me/playlists?limit=50&offset=0", "test-token"),
        call(BASE + "me/playlists?limit=50&offset=1", "test-token"),
        call(BASE + "playlists/" + PID + "?fields=name,public,collaborative", "test-token"),
        call(BASE + "playlists/" + PID + "/items?limit=50&offset=0", "test-token"),
        call(BASE + "playlists/" + PID + "/items?limit=50&offset=1", "test-token"),
    ]


@pytest.mark.parametrize("items, message", [
    ([], "not found"),
    ([{"id": PID, "name": "Mix"}, {"id": OTHER, "name": "Mix"}], "Multiple"),
])
def test_name_lookup_rejects_missing_or_ambiguous(assistant, monkeypatch, items, message):
    api = Mock(return_value={"items": items, "next": None})
    monkeypatch.setattr(assistant, "spotify_json", api)
    with pytest.raises(assistant.AssistantError, match=message):
        assistant.spotify_playlist_by_name("Mix", "token")
    api.assert_called_once()


@pytest.mark.parametrize("meta, private", [
    ({"public": True, "collaborative": False}, False),
    ({"public": False, "collaborative": False}, True),
    ({"public": True, "collaborative": True}, True),
    ({"public": None, "collaborative": False}, True),
    ({}, True),
])
def test_source_visibility_and_missing_tracks(assistant, monkeypatch, meta, private):
    monkeypatch.setattr(assistant, "spotify_authorize", Mock(return_value="token"))
    monkeypatch.setattr(assistant, "spotify_json", Mock(side_effect=[
        dict(meta, name="Mix"),
        {"items": [{"item": None}, None, {"item": {"type": "episode", "name": "Podcast"}}], "next": None},
    ]))
    assert assistant.read_spotify(PID) == (
        "Mix", [("(unavailable Spotify track)", []), ("(unavailable Spotify track)", []), ("Podcast", [])], private
    )


@pytest.mark.parametrize("page", [None, {"items": None}, {"items": [], "next": "another"}])
def test_bad_pagination(assistant, monkeypatch, page):
    monkeypatch.setattr(assistant, "spotify_json", Mock(return_value=page))
    with pytest.raises(assistant.AssistantError):
        list(assistant.spotify_pages(BASE + "me/playlists", "token"))


@pytest.mark.parametrize("source_private, explicit_private, expected", [
    (True, False, "PRIVATE"),
    (False, True, "PRIVATE"),
    (False, False, "UNLISTED"),
])
def test_import_destination_visibility(assistant, monkeypatch, source_private, explicit_private, expected):
    reader = Mock(return_value=("Mix", [("Song", ["Artist"])], source_private))
    monkeypatch.setattr(assistant, "read_spotify", reader)
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.search.return_value = [{"videoId": VIDEO, "title": "Song", "artists": [{"name": "Artist"}]}]
    yt.create_playlist.return_value = "PLtest"
    yt.get_playlist.return_value = {"tracks": [{"videoId": VIDEO}]}
    assistant.convert_playlist(yt, URL, None, SimpleNamespace(dry_run=False, yes=True), Mock(), private=explicit_private)
    reader.assert_called_once_with(PID, by_name=False)
    yt.create_playlist.assert_called_once_with("Mix", "", privacy_status=expected, video_ids=[VIDEO])


@pytest.mark.parametrize("dry_run", [True, False])
def test_private_import_preview_and_cancel(assistant, monkeypatch, dry_run):
    monkeypatch.setattr(assistant, "read_spotify", Mock(return_value=("Mix", [("Song", ["Artist"])], True)))
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.search.return_value = [{"videoId": VIDEO, "title": "Song", "artists": [{"name": "Artist"}]}]
    confirm = Mock(return_value="n")
    assistant.convert_playlist(yt, "Mix", None, SimpleNamespace(dry_run=dry_run, yes=False), confirm, spotify_named=True)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    if dry_run:
        confirm.assert_not_called()
    else:
        confirm.assert_called_once_with("Create this private playlist with matched tracks only? [y/N] ")


def test_denied_spotify_access_never_writes(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "read_spotify", Mock(side_effect=assistant.AssistantError("denied")))
    yt = Mock()
    with pytest.raises(assistant.AssistantError, match="denied"):
        assistant.convert_playlist(yt, URL, None, SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


@pytest.mark.parametrize("endpoint, operation", [
    ("https://accounts.spotify.com/api/token", "OAuth token exchange"),
    (BASE + "me/playlists?limit=50&offset=0", "library lookup"),
    (BASE + "playlists/" + PID + "?fields=name", "playlist metadata"),
    (BASE + "playlists/" + PID + "/items?limit=50&offset=0", "playlist contents"),
])
def test_spotify_http_error_identifies_operation(assistant, monkeypatch, endpoint, operation):
    import io
    from urllib.error import HTTPError

    error = HTTPError(endpoint, 403, "Forbidden", {}, io.BytesIO(
        b'{"error":{"status":403,"message":"User not on allowlist; secret-token@example.invalid"}}'
    ))
    opener = Mock()
    opener.open.side_effect = error
    monkeypatch.setattr(assistant, "build_opener", Mock(return_value=opener))
    with pytest.raises(assistant.AssistantError) as exc:
        assistant.spotify_json(endpoint, token="secret-token")
    message = str(exc.value)
    assert "HTTP 403 during " + operation in message
    assert "Spotify reports an account allowlist restriction." in message
    assert "secret-token" not in message
    assert PID not in message
    opener.open.assert_called_once()


@pytest.mark.parametrize("code, body, expected", [
    (403, b'{"error":{"message":"Premium required"}}', "Premium subscription requirement"),
    (403, b'{"error":{"message":"Insufficient scope"}}', "insufficient permissions"),
    (403, b"<html>Forbidden</html>", "library lookup"),
    (403, b'{"error":{"message":"secret-token"}}', "library lookup"),
    (429, b'{"error":{"reason":"QUOTA_EXCEEDED"}}', "Developer-account API quota exceeded"),
])
def test_spotify_error_details_are_safe(assistant, monkeypatch, code, body, expected):
    import io
    from urllib.error import HTTPError

    endpoint = BASE + "me/playlists"
    opener = Mock()
    opener.open.side_effect = HTTPError(endpoint, code, "Error", {}, io.BytesIO(body))
    monkeypatch.setattr(assistant, "build_opener", Mock(return_value=opener))
    with pytest.raises(assistant.AssistantError) as exc:
        assistant.spotify_json(endpoint, token="secret-token")
    assert expected in str(exc.value)
    assert "secret-token" not in str(exc.value)
    opener.open.assert_called_once()
