"""Local Spotify account-data import and merge regression tests."""
import json
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from test_playlist_verification import assistant


A = "aaaaaaaaaaa"
B = "bbbbbbbbbbb"
C = "ccccccccccc"


def entry(name="Song", artist="Artist", album="Album"):
    return {"track": {"trackName": name, "artistName": artist, "albumName": album}}


def payload(name="Mix", items=None):
    return {"playlists": [{"name": name, "items": [entry()] if items is None else items}]}


def song(vid, title="Song", album="Album"):
    return {"videoId": vid, "title": title, "artists": [{"name": "Artist"}],
            "album": {"name": album}}


def destination(tracks, privacy="UNLISTED"):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Mix", "playlistId": "PLtest"}]
    yt.get_playlist.return_value = {"tracks": tracks, "privacy": privacy, "isEditable": True}
    yt.search.return_value = [song(A)]
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    return yt


@pytest.mark.parametrize("kind", ["json", "directory", "zip"])
def test_export_read(assistant, tmp_path, kind):
    data = json.dumps(payload(items=[entry(), {"episode": {}}, entry()]))
    if kind == "json":
        path = tmp_path / "Playlist1.json"
        path.write_text(data)
    elif kind == "directory":
        path = tmp_path / "account data"
        path.mkdir()
        (path / "Playlist1.json").write_text(data)
        (path / "Userdata.json").write_text("not parsed")
    else:
        path = tmp_path / "export.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr("Spotify Account Data/Playlist1.json", data)
            archive.writestr("Spotify Account Data/Userdata.json", "not parsed")
    assert assistant.read_spotify_export(str(path)) == [
        ("Mix", [("Song", ["Artist"], "Album"),
                 ("(unavailable or non-music item)", [], ""),
                 ("Song", ["Artist"], "Album")])
    ]


def test_list_without_authentication(assistant, tmp_path, capsys, monkeypatch):
    path = tmp_path / "Playlist1.json"
    path.write_text(json.dumps(payload()))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "absent"),
                                    f'List playlists from "{path}"'])
    assert assistant.main() == 0
    assert "Mix (1 entries)" in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["dry-run", "cancel"])
def test_merge_preview_and_cancel(assistant, mode):
    yt = destination([song(B, "Other")])
    assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"], "Album")],
                                     SimpleNamespace(dry_run=mode == "dry-run", yes=False),
                                     Mock(return_value="n"), private=True, preserve_repeats=True)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


def test_merge_unlisted_preserves_existing_and_repeat_counts(assistant):
    yt = destination([song(B, "Other"), song(A)])
    old = yt.get_playlist.return_value
    new = dict(old, tracks=old["tracks"] + [song(A)])
    yt.get_playlist.side_effect = [old, old, new]
    assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"], "Album")] * 2,
                                     SimpleNamespace(dry_run=False, yes=True), Mock(),
                                     private=True, preserve_repeats=True)
    yt.create_playlist.assert_not_called()
    yt.edit_playlist.assert_not_called()
    yt.remove_playlist_items.assert_not_called()
    yt.add_playlist_items.assert_called_once_with("PLtest", [A], duplicates=True)


def test_repeat_import_is_noop(assistant):
    yt = destination([song(A), song(A)])
    assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"], "Album")] * 2,
                                     SimpleNamespace(dry_run=False, yes=True), Mock(),
                                     private=True, preserve_repeats=True)
    yt.add_playlist_items.assert_not_called()
    yt.create_playlist.assert_not_called()


def test_private_import_never_merges_into_public(assistant):
    yt = destination([], privacy="PUBLIC")
    with pytest.raises(assistant.AssistantError, match="private or unlisted"):
        assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"], "Album")],
                                         SimpleNamespace(dry_run=False, yes=True), Mock(), private=True)
    yt.add_playlist_items.assert_not_called()
    yt.edit_playlist.assert_not_called()


def test_ambiguous_destinations_are_rejected(assistant):
    yt = destination([])
    yt.get_library_playlists.return_value *= 2
    with pytest.raises(assistant.AssistantError, match="Multiple destination"):
        assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"])],
                                         SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


def test_album_preference_and_new_private_playlist(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.search.return_value = [song(B, album="Wrong album"), song(A)]
    yt.create_playlist.return_value = "PLtest"
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    yt.get_playlist.return_value = {"tracks": [song(A)]}
    assistant.import_playlist_tracks(yt, "Mix", [("Song", ["Artist"], "Album")],
                                     SimpleNamespace(dry_run=False, yes=True), Mock(),
                                     private=True, preserve_repeats=True)
    yt.create_playlist.assert_called_once_with("Mix", "", privacy_status="PRIVATE", video_ids=[])
    yt.add_playlist_items.assert_called_once_with("PLtest", [A], duplicates=True)


def test_bulk_preview(assistant, tmp_path):
    path = tmp_path / "Playlist1.json"
    path.write_text(json.dumps(payload()))
    yt = destination([song(B, "Other")])
    assistant.execute(yt, Mock(), f'Import all playlists from "{path}"',
                      SimpleNamespace(dry_run=True, yes=True), Mock())
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


def test_uneditable_spotify_destination_creates_suffix_copy(assistant, tmp_path, capsys):
    path = tmp_path / "Playlist1.json"
    path.write_text(json.dumps(payload()))
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Mix", "playlistId": "PLtest"}]
    yt.get_playlist.side_effect = lambda pid, limit=None: (
        {"tracks": [], "privacy": "PRIVATE", "isEditable": False}
        if pid == "PLtest" else {"tracks": [song(A)]}
    )
    yt.search.return_value = [song(A)]
    yt.create_playlist.return_value = "PLnew"
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    assistant.import_spotify_export(
        yt, ("single", "Mix", str(path), None),
        SimpleNamespace(dry_run=False, yes=True), Mock()
    )
    yt.create_playlist.assert_called_once_with(
        "Mix (Spotify)", "", privacy_status="PRIVATE", video_ids=[]
    )
    yt.add_playlist_items.assert_called_once_with("PLnew", [A], duplicates=True)
    assert "importing as: Mix (Spotify)" in capsys.readouterr().err


def test_duplicate_library_titles_create_spotify_suffix_copy(assistant, tmp_path, capsys):
    path = tmp_path / "Playlist1.json"
    path.write_text(json.dumps(payload()))
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Mix", "playlistId": "PLfirst"},
        {"title": "Mix", "playlistId": "PLsecond"},
    ]
    yt.search.return_value = [song(A)]
    yt.create_playlist.return_value = "PLnew"
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    yt.get_playlist.return_value = {"tracks": [song(A)]}
    assistant.import_spotify_export(
        yt, ("single", "Mix", str(path), None),
        SimpleNamespace(dry_run=False, yes=True), Mock()
    )
    yt.get_playlist.assert_called_once_with("PLnew", limit=None)
    yt.create_playlist.assert_called_once_with(
        "Mix (Spotify)", "", privacy_status="PRIVATE", video_ids=[]
    )
    assert "Multiple existing playlists share this title" in capsys.readouterr().err


def test_malformed_export_rejected(assistant, tmp_path):
    path = tmp_path / "Playlist1.json"
    path.write_text('{"playlists":[{"name":"Mix"}]}')
    with pytest.raises(assistant.AssistantError, match="Malformed"):
        assistant.read_spotify_export(str(path))


@pytest.mark.parametrize(("suffix", "operation"), [
    ("", "all"),
    (" rename duplicates", "all-rename"),
    (" update existing", "all-update"),
    (" rename duplicates and update existing", "all-rename-update"),
])
def test_bulk_export_options(assistant, suffix, operation):
    assert assistant.gdpr_plan(f'Import all playlists from "export.zip"{suffix}') == (
        operation, None, "export.zip", None)
