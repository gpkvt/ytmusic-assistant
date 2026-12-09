"""Film/game source and soundtrack selection tests; no live services."""
import json
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant


@pytest.mark.parametrize(("command", "expected"), [
    ("Download soundtracks of my favourite movies on Letterboxd", ("download", "letterboxd", "favorites", None)),
    ("List soundtracks of movies rated at least 4 stars on Letterboxd", ("list", "letterboxd", "rated", 4)),
    ("Download soundtracks of my 25 most played Steam games", ("download", "steam", "most-played", 25)),
    ("List soundtracks of my owned Steam games", ("list", "steam", "owned", None)),
])
def test_command_parser(assistant, command, expected):
    assert assistant.soundtrack_plan(command) == expected
    assert assistant.soundtrack_plan("Download album Showbiz by Muse") is None


def test_letterboxd_zip_only_reads_selected_member(assistant, tmp_path):
    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("likes/films.csv", "Date,Name,Year,Letterboxd URI\n2026-01-01,Film,2020,example\n2026-01-01,Film,2020,example\n")
        archive.writestr("ratings.csv", "Name,Year,Rating\nFilm,2020,4.5\nOther,2010,2\n")
        archive.writestr("../outside", "not extracted")
    assert assistant.letterboxd_films(source, "liked", None) == [("Film", "2020", "")]
    assert assistant.letterboxd_films(source, "rated", 4) == [("Film", "2020", "")]
    assert list(tmp_path.iterdir()) == [source]
    with pytest.raises(assistant.AssistantError, match="profile.csv"):
        assistant.letterboxd_films(source, "favorites", None)


def test_letterboxd_duplicate_zip_member_rejected(assistant, tmp_path):
    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("ratings.csv", "Name,Year,Rating\nFilm,2020,5\n")
        with pytest.warns(UserWarning):
            archive.writestr("ratings.csv", "Name,Year,Rating\nOther,2020,5\n")
    with pytest.raises(assistant.AssistantError, match="ambiguous"):
        assistant.letterboxd_films(source, "rated", 4)


def test_steam_snapshot_ranks_playtime(assistant, tmp_path, monkeypatch):
    file = tmp_path / "games.json"
    file.write_text(json.dumps({"response": {"game_count": 3, "games": [
        {"appid": 1, "name": "First", "playtime_forever": 5},
        {"appid": 2, "name": "Second", "playtime_forever": 50},
        {"appid": 3, "name": "Never", "playtime_forever": 0},
    ]}}))
    monkeypatch.setattr(assistant, "steam_owned_games", Mock(side_effect=AssertionError("local only")))
    assert assistant.steam_games(file, "most-played", 2) == [("Second", "", "2"), ("First", "", "1")]
    with pytest.raises(assistant.AssistantError, match="selected"):
        assistant.steam_games(file, "favorites", None)


def test_steam_inaccessible_response(assistant):
    with pytest.raises(assistant.AssistantError, match="inaccessible"):
        assistant.steam_game_rows({"response": {}})


@pytest.mark.parametrize(("album", "matches"), [
    ("Film (Original Motion Picture Soundtrack)", True),
    ("Film: Original Score", True),
    ("Film OST", True),
    ("Film II Original Soundtrack", False),
    ("Film Original Soundtrack Covers", False),
    ("Filmmaker Soundtrack", False),
    ("Film", False),
])
def test_title_matching(assistant, album, matches):
    assert assistant.soundtrack_title_matches("Film", album) == matches


def test_catalogue_rechecks_album_details(assistant):
    yt = Mock()
    yt.search.return_value = [
        {"title": "Film OST", "browseId": "MPRE_good"},
        {"title": "Film OST", "browseId": "MPRE_wrong"},
        {"title": "Film II OST", "browseId": "MPRE_sequel"},
    ]
    good = {"title": "Film OST", "artists": [{"name": "Composer"}], "tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_album.side_effect = lambda ident: good if ident == "MPRE_good" else dict(good, title="Wrong OST")
    assert [row["id"] for row in assistant.soundtrack_candidates(yt, "Film", "2020")] == ["MPRE_good"]


@pytest.mark.parametrize(("dry_run", "choice", "downloads"), [(True, "", False), (False, "q", False), (False, "", False), (False, "1,2", True)])
def test_selection_and_preview(assistant, monkeypatch, dry_run, choice, downloads):
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: [("Film", "2020", "")])
    monkeypatch.setattr(assistant, "soundtrack_candidates", lambda *args: [
        {"id": "MPRE_one", "title": "Film OST", "artist": "Composer", "year": "2020", "track_count": 10},
        {"id": "MPRE_two", "title": "Film Score", "artist": "Composer", "year": "2020", "track_count": 20},
    ])
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    confirm = Mock(return_value=choice)
    args = SimpleNamespace(letterboxd_file=None, dry_run=dry_run, yes=True)
    assistant.execute_soundtracks(Mock(), Mock(), ("download", "letterboxd", "liked", None), args, confirm)
    if dry_run:
        confirm.assert_not_called()
    if downloads:
        assert handler.call_args.kwargs["targets_override"] == [{"kind": "album", "id": "MPRE_one"}, {"kind": "album", "id": "MPRE_two"}]
    else:
        handler.assert_not_called()


def test_local_source_listing_before_authentication(assistant, tmp_path, monkeypatch, capsys):
    source = tmp_path / "favorites.csv"
    source.write_text("Name,AppID\nExample game,42\n")
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--steam-file", str(source),
                                    "--auth", str(tmp_path / "missing.json"),
                                    "List soundtracks of my favorite Steam games"])
    assert assistant.main() == 0
    assert "Example game" in capsys.readouterr().out


def test_invalid_choice_never_downloads(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: [("Film", "2020", "")])
    monkeypatch.setattr(assistant, "soundtrack_candidates", lambda *args: [
        {"id": "MPRE_one", "title": "Film OST", "artist": "Composer", "year": "2020", "track_count": 10}])
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    with pytest.raises(assistant.AssistantError, match="Invalid soundtrack selection"):
        assistant.execute_soundtracks(Mock(), Mock(), ("download", "letterboxd", "liked", None),
                                      SimpleNamespace(dry_run=False, yes=True), lambda _: "2")
    handler.assert_not_called()


def test_create_soundtrack_plan(assistant):
    assert assistant.soundtrack_plan('Create a playlist from soundtracks of my favourite Steam games as "Scores"') == (
        "create", "steam", "favorites", None, "Scores")
    assert assistant.soundtrack_plan('Create a playlist from soundtracks of movies rated at least 4 stars on Letterboxd') == (
        "create", "letterboxd", "rated", 4, "Letterboxd Soundtracks")
    with pytest.raises(assistant.AssistantError, match="destination"):
        assistant.soundtrack_plan('Download soundtracks of my favorite Steam games as "Scores"')


def test_pinned_letterboxd_favorites_from_export(assistant, tmp_path, capsys):
    source = tmp_path / "export.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("profile.csv", 'Username,Email Address,Favorite Films\nexample,private@example.invalid,"https://boxd.it/b, https://boxd.it/a, https://boxd.it/missing"\n')
        archive.writestr("watched.csv", "Name,Year,Letterboxd URI\nFirst,2001,https://boxd.it/a\nSecond,2002,https://boxd.it/b\nNot a favorite,2000,https://boxd.it/c\n")
        archive.writestr("likes/films.csv", "Name,Year,Letterboxd URI\nOther,2000,https://boxd.it/d\n")
    assert assistant.letterboxd_films(source, "favorites", None) == [("Second", "2002", ""), ("First", "2001", "")]
    captured = capsys.readouterr()
    assert "1 pinned films" in captured.err
    assert "private@example.invalid" not in captured.err + captured.out
    assert list(tmp_path.iterdir()) == [source]


def test_empty_pinned_favorites(assistant, tmp_path):
    (tmp_path / "profile.csv").write_text("Username,Favorite Films\nexample,\n")
    assert assistant.letterboxd_films(tmp_path, "favorites", None) == []


def test_steam_collection_tags(assistant, tmp_path, monkeypatch, capsys):
    source = tmp_path / "sharedconfig.vdf"
    source.write_text(r'''
    "UserRoamingConfigStore" {
      "Software" { "Valve" { "Steam" { "apps" {
        "42" { "tags" { "0" "favorite" "0" "Scores" } }
        "43" { "tags" { "0" "Scores" } }
        "44" { "tags" { "0" "other" } }
        "45" { "tags" { "0" "favorite" } }
      } } } }
    }
    ''')
    games = tmp_path / "owned.json"
    games.write_text(json.dumps({"response": {"game_count": 3, "games": [
        {"appid": 42, "name": "First"}, {"appid": 43, "name": "Second"}, {"appid": 44, "name": "Other"}
    ]}}))
    monkeypatch.setattr(assistant, "steam_owned_games", Mock(side_effect=AssertionError("local only")))
    assert assistant.steam_games(games, "favorites", None, collections=source) == [("First", "", "42")]
    assert "1 collection AppIDs" in capsys.readouterr().err
    assert assistant.steam_games(games, "favorites", None, collections=source, collection="Scores") == [
        ("First", "", "42"), ("Second", "", "43")]


@pytest.mark.parametrize("data", ['"root" {', '#include "private.vdf"', '"root" { "tags" }'])
def test_invalid_steam_collections(assistant, tmp_path, data):
    source = tmp_path / "sharedconfig.vdf"
    source.write_text(data)
    with pytest.raises(assistant.AssistantError):
        assistant.steam_collection_ids(source)


def test_soundtrack_playlist_uses_exact_album_ids(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.get_album.return_value = {
        "title": "Film OST", "artists": [{"name": "Composer"}],
        "tracks": [
            {"videoId": "abcdefghijk", "title": "Theme"},
            {"videoId": "abcdefghijl", "title": "Theme"},
            {"videoId": "abcdefghijk", "title": "Theme"},
            {"videoId": "abcdefghijm", "title": "Unavailable", "isAvailable": False},
        ],
    }
    yt.create_playlist.return_value = "PLsynthetic"
    yt.get_playlist.return_value = {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "abcdefghijl"}]}
    assistant.import_soundtrack_albums(yt, "Scores", [{"id": "MPRE_one", "title": "Film OST", "artist": "Composer"}],
                                      SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.search.assert_not_called()
    yt.create_playlist.assert_called_once_with("Scores", "", privacy_status="PRIVATE",
                                               video_ids=["abcdefghijk", "abcdefghijl"])
    yt.get_playlist.assert_called_once_with("PLsynthetic", limit=None)


def test_soundtrack_playlist_rejects_public_destination(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Scores", "playlistId": "PLsynthetic"}]
    yt.get_playlist.return_value = {"isEditable": True, "privacy": "PUBLIC", "tracks": []}
    with pytest.raises(assistant.AssistantError, match="private or unlisted"):
        assistant.import_soundtrack_albums(yt, "Scores", [], SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


def test_soundtrack_playlist_cancel_and_dry_run(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: [("Film", "2020", "")])
    monkeypatch.setattr(assistant, "soundtrack_candidates", lambda *args: [
        {"id": "MPRE_one", "title": "Film OST", "artist": "Composer", "year": "2020", "track_count": 10}])
    handler = Mock()
    monkeypatch.setattr(assistant, "import_soundtrack_albums", handler)
    plan = ("create", "letterboxd", "favorites", None, "Scores")
    confirm = Mock(return_value="1")
    assistant.execute_soundtracks(Mock(), Mock(), plan, SimpleNamespace(dry_run=True, yes=True), confirm)
    handler.assert_not_called()
    confirm.assert_not_called()
    assistant.execute_soundtracks(Mock(), Mock(), plan, SimpleNamespace(dry_run=False, yes=True), lambda _: "q")
    handler.assert_not_called()
    yt = Mock()
    args = SimpleNamespace(dry_run=False, yes=True)
    assistant.execute_soundtracks(yt, Mock(), plan, args, confirm)
    assert handler.call_args.args[0:2] == (yt, "Scores")
    assert handler.call_args.args[2][0]["id"] == "MPRE_one"


def test_soundtrack_playlist_rechecks_album(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.get_album.return_value = {"title": "Wrong album", "artists": [{"name": "Composer"}], "tracks": []}
    with pytest.raises(assistant.AssistantError, match="changed since discovery"):
        assistant.import_soundtrack_albums(yt, "Scores", [{"id": "MPRE_one", "title": "Film OST", "artist": "Composer"}],
                                          SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
