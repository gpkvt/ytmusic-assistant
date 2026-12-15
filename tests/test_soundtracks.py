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
    ("download soundtracks of my steam most played games", ("download", "steam", "most-played", 25)),
    ("Download soundtracks of my most played Steam games", ("download", "steam", "most-played", 25)),
    ("Download soundtracks of my Steam 10 most played games", ("download", "steam", "most-played", 10)),
    ("List soundtracks of my 10 most-played Steam games", ("list", "steam", "most-played", 10)),
    ("List soundtracks of my Steam most played games", ("list", "steam", "most-played", 25)),
    ('Create a playlist from soundtracks of my Steam most played games as "Scores"', ("create", "steam", "most-played", 25, "Scores")),
    ("List soundtracks of my owned Steam games", ("list", "steam", "owned", None)),
    ("get my steam favs", ("download", "steam", "favorites", None)),
    ("get my letterboxd favs", ("download", "letterboxd", "favorites", None)),
    ("get my letterboxd likes", ("download", "letterboxd", "liked", None)),
    ("download my Letterboxd liked films soundtracks", ("download", "letterboxd", "liked", None)),
    ("List soundtracks of my Letterboxd likes", ("list", "letterboxd", "liked", None)),
    ("Get my Letterboxd favs and likes", ("download", "letterboxd", "favorites-and-liked", None)),
    ("Show my Letterboxd likes and favourites", ("list", "letterboxd", "favorites-and-liked", None)),
    ("Download soundtracks of my favorite and liked movies on Letterboxd", ("download", "letterboxd", "favorites-and-liked", None)),
    ('Create a playlist from soundtracks of my liked and favourite films on Letterboxd as "Scores"', ("create", "letterboxd", "favorites-and-liked", None, "Scores")),
    ("Download Steam favourites", ("download", "steam", "favorites", None)),
    ("Show my Letterboxd favorites", ("list", "letterboxd", "favorites", None)),
    ("List my Steam favs", ("list", "steam", "favorites", None)),
    ("download my letterboxd favs soundtracks", ("download", "letterboxd", "favorites", None)),
    ("Download my Steam favorites soundtrack", ("download", "steam", "favorites", None)),
    ("Download soundtracks of my Steam favs", ("download", "steam", "favorites", None)),
    ("Get soundtracks from Letterboxd favourites", ("download", "letterboxd", "favorites", None)),
    ("Show soundtracks for my Letterboxd favorites", ("list", "letterboxd", "favorites", None)),
    ("List my Steam favs soundtracks", ("list", "steam", "favorites", None)),
    ("  DOWNLOAD  MY  LETTERBOXD  FAVS  SOUNDTRACKS  ", ("download", "letterboxd", "favorites", None)),
])
def test_command_parser(assistant, command, expected):
    assert assistant.soundtrack_plan(command) == expected
    assert assistant.soundtrack_plan("Download album Showbiz by Muse") is None
    assert assistant.soundtrack_plan("Get my Steam likes") is None
    assert assistant.soundtrack_plan("Download my Steam favs soundtracks by Muse") is None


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
    good = {"title": "Film OST", "artists": [{"name": "Composer"}],
            "tracks": [{"videoId": f"track{i:06d}"} for i in range(5)]}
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
        {"id": "MPRE_one", "title": "Film OST", "artist": "Composer", "year": "2020", "track_count": 10},
        {"id": "MPRE_two", "title": "Film Score", "artist": "Composer", "year": "2020", "track_count": 20}])
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    with pytest.raises(assistant.AssistantError, match="Invalid soundtrack selection"):
        assistant.execute_soundtracks(Mock(), Mock(), ("download", "letterboxd", "liked", None),
                                      SimpleNamespace(dry_run=False, yes=True), lambda _: "3")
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


@pytest.mark.parametrize(("service", "option", "filename"), [
    ("steam", "steam_file", "favorites.csv"),
    ("steam", "steam_collections_file", "sharedconfig.vdf"),
    ("letterboxd", "letterboxd_file", "letterboxd.zip"),
])
def test_favorites_shortcut_prompts_for_explicit_source(assistant, monkeypatch, tmp_path, capsys, service, option, filename):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    args = SimpleNamespace(json=False)
    confirm = Mock(return_value=str(tmp_path / filename))
    plan = assistant.soundtrack_plan(f"get my {service} favs")
    selected = assistant.soundtrack_source_args(plan, args, confirm)
    assert getattr(selected, option) == tmp_path / filename
    assert not hasattr(args, option)
    confirm.assert_called_once()
    diagnostic = capsys.readouterr().err
    assert (assistant.STEAM_CLOUD_URL if service == "steam" else assistant.LETTERBOXD_EXPORT_URL) in diagnostic
    if service == "steam":
        assert "sharedconfig.vdf" in diagnostic
        assert assistant.STEAM_KEY_URL in diagnostic
    confirm.reset_mock()
    assert assistant.soundtrack_source_args(plan, selected, confirm) is selected
    confirm.assert_not_called()
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(("service", "option"), [
    ("steam", "--steam-file"),
    ("letterboxd", "--letterboxd-file"),
])
@pytest.mark.parametrize("template", ["get my {service} favs", "download my {service} favs soundtracks"])
def test_favorites_missing_source_fails_before_auth_and_model(assistant, monkeypatch, tmp_path, capsys, service, option, template):
    monkeypatch.setattr(assistant, "steam_local_collection_file", lambda: None)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    model = Mock(side_effect=AssertionError("must not initialize AI"))
    monkeypatch.setattr(assistant, "Model", model)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--no-progress",
                                     "--auth", str(tmp_path / "missing.json"),
                                     template.format(service=service)])
    assert assistant.main() == 1
    diagnostic = capsys.readouterr().err
    assert option in diagnostic
    assert (assistant.STEAM_CLOUD_URL if service == "steam" else assistant.LETTERBOXD_EXPORT_URL) in diagnostic
    model.assert_not_called()


@pytest.mark.parametrize(("service", "flag", "filename", "content", "expected"), [
    ("steam", "--steam-file", "favorites.csv", "Name,AppID\nExample game,42\n", "Example game"),
    ("letterboxd", "--letterboxd-file", "favorites.csv", "Name,Year\nExample film,2020\n", "Example film"),
])
def test_shortcut_list_before_authentication(assistant, monkeypatch, tmp_path, capsys, service, flag, filename, content, expected):
    source = tmp_path / filename
    source.write_text(content)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--no-progress", flag, str(source),
                                     "--auth", str(tmp_path / "missing.json"),
                                     f"list my {service} favs"])
    assert assistant.main() == 0
    assert expected in capsys.readouterr().out


@pytest.mark.parametrize("service", ["steam", "letterboxd"])
@pytest.mark.parametrize("template", ["get my {service} favs", "download my {service} favs soundtracks",
                                      "download soundtracks of my {service} favs"])
def test_get_shortcut_routes_to_soundtracks_not_ai(assistant, monkeypatch, tmp_path, service, template):
    handler = Mock()
    monkeypatch.setattr(assistant, "execute_soundtracks", handler)
    fallback = Mock(side_effect=AssertionError("must not invoke AI planning"))
    monkeypatch.setattr(assistant, "_execute_without_download", fallback)
    args = SimpleNamespace(steam_file=tmp_path / "favorites.csv",
                           letterboxd_file=tmp_path / "favorites.csv", dry_run=True)
    yt, model = Mock(), Mock()
    assistant.execute(yt, model, template.format(service=service), args)
    assert handler.call_args.args[:3] == (yt, model, ("download", service, "favorites", None))
    fallback.assert_not_called()


@pytest.mark.parametrize("service", ["steam", "letterboxd"])
def test_json_favorites_source_guidance_without_prompt(assistant, monkeypatch, capsys, service):
    monkeypatch.setattr(assistant, "steam_local_collection_file", lambda: None)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    confirm = Mock(side_effect=AssertionError("JSON must not prompt"))
    plan = assistant.soundtrack_plan(f"get my {service} favs")
    with pytest.raises(assistant.AssistantError, match="Supply --"):
        assistant.soundtrack_source_args(plan, SimpleNamespace(json=True), confirm)
    diagnostic = capsys.readouterr().err
    assert (assistant.STEAM_CLOUD_URL if service == "steam" else assistant.LETTERBOXD_EXPORT_URL) in diagnostic
    confirm.assert_not_called()


def _steam_namespace(added, removed=(), *, key="favorite", label="Favorites", **fields):
    value = {"id": key, "name": label, "added": added, "removed": list(removed), **fields}
    name = "user-collections." + key
    return [name, {"key": name, "value": json.dumps(value)}]


@pytest.mark.parametrize("legacy", [False, True])
def test_configured_steam_favorites_detected_without_prompt(assistant, monkeypatch, tmp_path, capsys, legacy):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    config = tmp_path / "steam.json"
    config.write_text(json.dumps({"steamid": str(76561197960265728 + 123), "api_key": "a" * 32}))
    config.chmod(0o600)
    root = tmp_path / ".local/share/Steam/userdata"
    relative = "7/remote/sharedconfig.vdf" if legacy else "config/cloudstorage/cloud-storage-namespace-1.json"
    source = root / "123" / relative
    source.parent.mkdir(parents=True)
    source.write_text(
        '"UserRoamingConfigStore" { "Software" { "Valve" { "Steam" { "apps" { "42" { "tags" { "0" "favorite" } } } } } } }'
        if legacy else json.dumps([_steam_namespace([42, 43], [43]), _steam_namespace([99], key="hidden")]))
    other = root / "456" / relative
    other.parent.mkdir(parents=True)
    other.write_text("not the configured account")
    monkeypatch.setattr(assistant, "steam_owned_games", Mock(return_value={"response": {"game_count": 2, "games": [
        {"appid": 42, "name": "Favorite"}, {"appid": 99, "name": "Not favorite"}]}}))
    confirm = Mock(side_effect=AssertionError("must not prompt"))
    plan = assistant.soundtrack_plan("list my steam favs")
    args = SimpleNamespace(json=True)
    selected = assistant.soundtrack_source_args(plan, args, confirm)
    assert selected.steam_collections_file == source
    assert not hasattr(args, "steam_collections_file")
    assert assistant.steam_games(None, "favorites", None, collections=source) == [("Favorite", "", "42")]
    confirm.assert_not_called()
    assert "local" in capsys.readouterr().err
    explicit = SimpleNamespace(steam_file=tmp_path / "favorites.csv")
    assert assistant.soundtrack_source_args(plan, explicit, confirm) is explicit


@pytest.mark.parametrize("data", [
    [_steam_namespace([True])],
    [_steam_namespace([42], filterSpec={})],
    [_steam_namespace([42]), _steam_namespace([43])],
    [_steam_namespace([42], key="uc-other", label="Favorites")],
    [["user-collections.favorite", {"key": "user-collections.favorite", "is_deleted": True}]],
])
def test_invalid_or_unavailable_modern_steam_collection(assistant, tmp_path, data):
    source = tmp_path / "collections.json"
    source.write_text(json.dumps(data))
    with pytest.raises(assistant.AssistantError):
        assistant.steam_collection_ids(source)


def test_modern_steam_collection_explicit_custom_name(assistant, tmp_path):
    source = tmp_path / "collections.json"
    source.write_text(json.dumps([_steam_namespace([7]), _steam_namespace([42, 43], [43], key="uc-one", label="Scores")]))
    assert assistant.steam_collection_ids(source, "scores") == {"42"}


def test_steam_cache_prefers_modern_and_rejects_ambiguous_sources(assistant, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(assistant, "steam_credentials", lambda: (str(76561197960265728 + 123), "a" * 32))
    root = tmp_path / ".local/share/Steam"
    account = root / "userdata/123"
    modern = account / "config/cloudstorage/cloud-storage-namespace-1.json"
    legacy = account / "7/remote/sharedconfig.vdf"
    for path in (modern, legacy):
        path.parent.mkdir(parents=True)
        path.write_text("test")
    alias = tmp_path / ".steam/steam"
    alias.parent.mkdir()
    alias.symlink_to(root, target_is_directory=True)
    assert assistant.steam_local_collection_file() == modern
    other = tmp_path / ".var/app/com.valvesoftware.Steam/.local/share/Steam/userdata/123/config/cloudstorage/cloud-storage-namespace-1.json"
    other.parent.mkdir(parents=True)
    other.write_text("distinct cache")
    assert assistant.steam_local_collection_file() is None
    other.unlink()
    modern.unlink()
    modern.symlink_to(legacy)
    assert assistant.steam_local_collection_file() == legacy


@pytest.mark.parametrize("count", ["0", "10001", "9" * 5000])
def test_most_played_invalid_count(assistant, count):
    with pytest.raises(assistant.AssistantError, match="between 1 and 10000"):
        assistant.soundtrack_plan(f"Download soundtracks of my Steam {count} most played games")


def test_steam_most_played_default_routes_without_ai_or_source_prompt(assistant, monkeypatch):
    handler = Mock()
    monkeypatch.setattr(assistant, "execute_soundtracks", handler)
    fallback = Mock(side_effect=AssertionError("must not invoke AI planning"))
    monkeypatch.setattr(assistant, "_execute_without_download", fallback)
    args = SimpleNamespace(dry_run=True)
    yt, model = Mock(), Mock()
    assistant.execute(yt, model, "download soundtracks of my steam most played games", args)
    assert handler.call_args.args[:3] == (yt, model, ("download", "steam", "most-played", 25))
    fallback.assert_not_called()


def test_most_played_default_api_listing(assistant, monkeypatch, tmp_path, capsys):
    games = [{"appid": n, "name": f"Game {n}", "playtime_forever": n} for n in range(1, 31)]
    games.append({"appid": 31, "name": "Unplayed game", "playtime_forever": 0})
    api = Mock(return_value={"response": {"game_count": len(games), "games": games}})
    monkeypatch.setattr(assistant, "steam_owned_games", api)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("must not initialize AI")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--no-progress",
                                     "--auth", str(tmp_path / "missing.json"),
                                     "List soundtracks of my Steam most played games"])
    assert assistant.main() == 0
    api.assert_called_once()
    output = capsys.readouterr().out
    assert "Game 30 [Steam AppID 30]" in output
    assert "Game 6 [Steam AppID 6]" in output
    assert "Game 5 [Steam AppID 5]" not in output
    assert "Unplayed game" not in output


@pytest.mark.parametrize("directory", [False, True])
def test_letterboxd_combined_likes_and_pinned(assistant, tmp_path, directory):
    members = {
        "profile.csv": 'Favorite Films\n"https://boxd.it/a,https://boxd.it/b"\n',
        "watched.csv": "Name,Year,Letterboxd URI\nPinned,2001,https://boxd.it/a\nShared,2002,https://boxd.it/b\nWatched only,2000,https://boxd.it/z\n",
        "likes/films.csv": "Name,Year,Letterboxd URI\nShared,2002,https://boxd.it/b\nLiked only,2003,https://boxd.it/c\nShared,2010,https://boxd.it/d\nLiked only,2003,https://boxd.it/c\n",
        "ratings.csv": "Name,Year,Rating\nRated only,2004,5\n",
    }
    if directory:
        source = tmp_path
        for member, data in members.items():
            path = source / member
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)
    else:
        source = tmp_path / "export.zip"
        with zipfile.ZipFile(source, "w") as archive:
            for member, data in members.items():
                archive.writestr(member, data)
    assert assistant.letterboxd_films(source, "favorites", None) == [
        ("Pinned", "2001", ""), ("Shared", "2002", "")]
    assert assistant.letterboxd_films(source, "liked", None) == [
        ("Shared", "2002", ""), ("Liked only", "2003", ""), ("Shared", "2010", "")]
    assert assistant.letterboxd_films(source, "favorites-and-liked", None) == [
        ("Pinned", "2001", ""), ("Shared", "2002", ""), ("Liked only", "2003", ""), ("Shared", "2010", "")]


@pytest.mark.parametrize(("scope", "mode"), [("likes", "liked"), ("favs and likes", "favorites-and-liked")])
def test_letterboxd_likes_direct_dispatch(assistant, monkeypatch, tmp_path, scope, mode):
    handler = Mock()
    monkeypatch.setattr(assistant, "execute_soundtracks", handler)
    fallback = Mock(side_effect=AssertionError("must not invoke AI planning"))
    monkeypatch.setattr(assistant, "_execute_without_download", fallback)
    args = SimpleNamespace(letterboxd_file=tmp_path / "export.zip", dry_run=True)
    yt, model = Mock(), Mock()
    assistant.execute(yt, model, f"download my letterboxd {scope} soundtracks", args)
    assert handler.call_args.args[:3] == (yt, model, ("download", "letterboxd", mode, None))
    fallback.assert_not_called()


def test_letterboxd_likes_list_without_auth(assistant, monkeypatch, tmp_path, capsys):
    source = tmp_path / "export.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("likes/films.csv", "Name,Year\nLiked only,2003\n")
    model = Mock(side_effect=AssertionError("must not initialize AI"))
    monkeypatch.setattr(assistant, "Model", model)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--no-progress",
                                     "--auth", str(tmp_path / "missing.json"),
                                     "--letterboxd-file", str(source), "list my letterboxd likes"])
    assert assistant.main() == 0
    assert "Liked only (2003)" in capsys.readouterr().out
    model.assert_not_called()


@pytest.mark.parametrize("service", ["steam", "letterboxd"])
@pytest.mark.parametrize("dry_run", [True, False])
@pytest.mark.parametrize("yes", [True, False])
def test_single_soundtrack_download_selection(assistant, monkeypatch, capsys, service, dry_run, yes):
    entries = [("First", "2020", ""), ("Second", "2021", ""), ("Missing", "", "")]
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: entries)
    monkeypatch.setattr(assistant, "steam_games", lambda *args, **kwargs: entries)
    candidate = {"id": "MPRE_one", "title": "Film OST", "artist": "Composer", "year": "2020", "track_count": 10}
    monkeypatch.setattr(assistant, "soundtrack_candidates", lambda yt, title, year, *args: [] if title == "Missing" else [candidate])
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    confirm = Mock(side_effect=AssertionError("must not prompt for one eligible album"))
    args = SimpleNamespace(dry_run=dry_run, yes=yes)
    yt, model = Mock(), Mock()
    assistant.execute_soundtracks(yt, model, ("download", service, "favorites", None), args, confirm)
    confirm.assert_not_called()
    if dry_run:
        handler.assert_not_called()
        assert "Automatically selected" not in capsys.readouterr().out
    else:
        handler.assert_called_once_with(yt, model, "Download selected soundtracks", args, confirm,
                                        assistant.CONFIG, targets_override=[{"kind": "album", "id": "MPRE_one"}])
        assert "Automatically selected" in capsys.readouterr().out


def test_cancel_after_automatic_selection_never_downloads(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: [("First", "", ""), ("Second", "", "")])
    first = {"id": "MPRE_one", "title": "First OST", "artist": "Composer", "year": "", "track_count": 10}
    second = dict(first, id="MPRE_two", title="Second OST")
    third = dict(second, id="MPRE_three", title="Second Score")
    monkeypatch.setattr(assistant, "soundtrack_candidates",
                        lambda yt, title, year, *args: [first] if title == "First" else [second, third])
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    confirm = Mock(return_value="q")
    assistant.execute_soundtracks(Mock(), Mock(), ("download", "letterboxd", "liked", None),
                                  SimpleNamespace(dry_run=False, yes=True), confirm)
    confirm.assert_called_once()
    handler.assert_not_called()


@pytest.mark.parametrize("count", [0, 1, 4, 5, 6])
def test_soundtrack_minimum_distinct_available_tracks(assistant, count):
    yt = Mock()
    yt.search.return_value = [{"title": "Film OST", "browseId": "MPRE_candidate"}]
    tracks = [{"videoId": f"track{i:06d}"} for i in range(count)]
    tracks += [{"videoId": "track999999", "isAvailable": False},
               {"videoId": "invalid"}, {"title": "Missing ID"}, None]
    if count:
        tracks += [tracks[0]] * 5
    yt.get_album.return_value = {"title": "Film OST", "artists": [{"name": "Composer"}], "tracks": tracks}
    results = assistant.soundtrack_candidates(yt, "Film", "")
    if count < 5:
        assert results == []
    else:
        assert len(results) == 1
        assert results[0]["track_count"] == count


@pytest.mark.parametrize("service", ["steam", "letterboxd"])
@pytest.mark.parametrize("dry_run", [True, False])
def test_short_soundtracks_filtered_before_selection(assistant, monkeypatch, capsys, service, dry_run):
    entries = [("Film", "", "")]
    monkeypatch.setattr(assistant, "letterboxd_films", lambda *args: entries)
    monkeypatch.setattr(assistant, "steam_games", lambda *args, **kwargs: entries)
    yt = Mock()
    yt.search.return_value = [{"title": "Film OST", "browseId": "MPRE_short"},
                             {"title": "Film Score", "browseId": "MPRE_full"}]
    yt.get_album.side_effect = lambda ident: {
        "title": "Film OST" if ident == "MPRE_short" else "Film Score",
        "artists": [{"name": "Composer"}],
        "tracks": [{"videoId": f"track{i:06d}"} for i in range(4 if ident == "MPRE_short" else 5)]}
    handler = Mock()
    monkeypatch.setattr(assistant, "_download_audio", handler)
    confirm = Mock(side_effect=AssertionError("must not prompt for one eligible candidate"))
    args = SimpleNamespace(dry_run=dry_run, yes=False)
    assistant.execute_soundtracks(yt, Mock(), ("download", service, "favorites", None), args, confirm)
    confirm.assert_not_called()
    if dry_run:
        handler.assert_not_called()
    else:
        assert handler.call_args.kwargs["targets_override"] == [{"kind": "album", "id": "MPRE_full"}]
    output = capsys.readouterr().out
    assert "Film OST" not in output
    assert "Film Score" in output and "5 available tracks" in output


@pytest.mark.parametrize(("album", "artist", "rank"), [
    ("Film (Original Motion Picture Soundtrack)", "Composer", (True, False, False)),
    ("Film (OST) [Deluxe Edition] [2024 Remastered]", "Composer", (True, True, True)),
    ("Film (Original Score) (Deluxe Edition)", "Composer", (False, True, False)),
    ("Film (Original Soundtrack) (German Version)", "Composer", None),
    ("Film (Original Soundtrack) [French]", "Composer", None),
    ("Film (Original Soundtrack) Japanese Edition", "Composer", None),
    ("Film (Original Soundtrack) (Version française)", "Composer", None),
    ("Film (Original Soundtrack) - Español", "Composer", None),
    ("Film (Original Soundtrack) (Orchestral Version)", "Composer", None),
    ("Film (Original Soundtrack)", "London Philharmonic Orchestra", None),
])
def test_soundtrack_edition_rank(assistant, album, artist, rank):
    assert assistant.soundtrack_edition_rank("Film", album, [artist]) == rank


def test_soundtrack_edition_labels_do_not_match_source_title(assistant):
    assert assistant.soundtrack_edition_rank("The English Patient",
                                             "The English Patient (Original Soundtrack)",
                                             ["Composer"]) == (True, False, False)
    assert assistant.soundtrack_edition_rank("Orchestra",
                                             "Orchestra (Original Soundtrack)",
                                             ["Composer"]) == (True, False, False)


@pytest.mark.parametrize(("albums", "expected"), [
    ([("Original Score (Deluxe Remastered)", 8), ("Original Soundtrack", 6)], [1]),
    ([("Original Soundtrack (Remastered)", 6), ("Original Soundtrack (Deluxe)", 6)], [1]),
    ([("Original Soundtrack (Deluxe)", 9), ("Original Soundtrack (Deluxe Remastered)", 5)], [1]),
    ([("Original Soundtrack (Deluxe Remastered)", 4), ("Original Score", 6)], [1]),
    ([("Original Soundtrack (German Version)", 6), ("Original Score", 6)], [1]),
    ([("Original Soundtrack (Orchestral Version)", 6), ("Original Score", 6)], [1]),
    ([("Original Soundtrack (Deluxe)", 5), ("Original Soundtrack (Deluxe)", 8)], [0, 1]),
    ([("Original Soundtrack (French Version)", 8), ("Original Score (Orchestral Version)", 8)], []),
])
def test_soundtrack_best_edition_tier(assistant, albums, expected):
    yt = Mock()
    rows = [{"title": f"Film ({name})", "browseId": f"MPRE_edition{i}"}
            for i, (name, count) in enumerate(albums)]
    yt.search.return_value = rows
    details = {row["browseId"]: {
        "title": row["title"], "artists": [{"name": "Composer"}],
        "tracks": [{"videoId": f"track{j:06d}"} for j in range(count)],
    } for row, (_, count) in zip(rows, albums)}
    yt.get_album.side_effect = details.__getitem__
    results = assistant.soundtrack_candidates(yt, "Film", "")
    assert [row["id"] for row in results] == [f"MPRE_edition{i}" for i in expected]
    assert all("_edition_rank" not in row for row in results)


@pytest.mark.parametrize(("title", "album", "service", "appid", "matches"), [
    ("The Forest", 'The Forest (Original Soundtrack from the BR-Documentary "Der Nationalpark Bayerischer Wald")', "steam", "242760", False),
    ("Cyberpunk 2077", "Cyberpunk 2077 Radio, Vol. 1 (Original Soundtrack)", "steam", "1091500", True),
    ("Film", "Film II Original Soundtrack", "letterboxd", "", False),
    ("Film", "Film (Original Game Soundtrack)", "letterboxd", "", False),
    ("Portal 2", "Portal 2: Songs to Test By", "steam", "620", True),
    ("Portal 2", "Songs to Test By", "steam", "620", True),
    ("Portal 2", "Songs to Test By", "steam", "999", False),
    ("Portal 2", "Songs to Test By (Portal 2 Soundtrack)", "steam", "620", True),
    ("Portal 2", "Portal 2: Songs to Test By Covers", "steam", "620", False),
])
def test_soundtrack_source_identity(assistant, title, album, service, appid, matches):
    assert assistant.soundtrack_title_matches(title, album, service, appid) == matches


def test_soundtrack_full_album_only_excludes_contained_short_release(assistant, capsys):
    yt = Mock()
    names = ["Original Score", "Original Score EP", "Original Score (Sampler)", "Original Score (Vol. 2)"]
    rows = [{"title": f"Game ({name})", "browseId": f"MPRE_part{i}"} for i, name in enumerate(names)]
    yt.search.return_value = rows
    details = {}
    for i, row in enumerate(rows):
        ids = range(10) if i == 0 else range(5) if i == 1 else range(20, 25) if i == 2 else range(30, 40)
        details[row["browseId"]] = {"title": row["title"], "artists": [{"name": "Composer"}],
                                   "tracks": [{"videoId": f"track{j:06d}"} for j in ids]}
    yt.get_album.side_effect = details.__getitem__
    candidates = assistant.soundtrack_candidates(yt, "Game", "", "steam", "123")
    assert [row["id"] for row in candidates] == ["MPRE_part0", "MPRE_part2", "MPRE_part3"]
    assert "EP/sampler contained in full album: 1" in capsys.readouterr().out


def test_portal_alias_search_uses_appid(assistant):
    yt = Mock()
    yt.search.side_effect = lambda query, **kw: (
        [{"title": "Portal 2: Songs to Test By", "browseId": "MPRE_portal"}]
        if "songs to test by" in query else [])
    yt.get_album.return_value = {"title": "Portal 2: Songs to Test By",
                                 "artists": [{"name": "Composer"}],
                                 "tracks": [{"videoId": f"track{i:06d}"} for i in range(10)]}
    assert [row["id"] for row in assistant.soundtrack_candidates(yt, "Portal 2", "", "steam", "620")] == ["MPRE_portal"]
    assert assistant.soundtrack_candidates(yt, "Portal 2", "", "steam", "621") == []


def test_soundtrack_generic_credit_uses_explicit_album_artist_or_labels_uncertainty(assistant):
    yt = Mock()
    yt.search.return_value = [{"title": "Game OST", "browseId": "MPRE_credit"}]
    details = {"title": "Game OST", "artists": [{"name": "Music"}],
               "tracks": [{"videoId": f"track{i:06d}", "artists": [{"name": "Track artist"}]}
                          for i in range(5)]}
    yt.get_album.return_value = details
    assert assistant.soundtrack_candidates(yt, "Game", "", "steam", "42")[0]["artist"] == "Music (unverified catalogue credit)"
    details["albumArtist"] = {"name": "Actual album artist"}
    assert assistant.soundtrack_candidates(yt, "Game", "", "steam", "42")[0]["artist"] == "Actual album artist"


def test_reverse_soundtrack_title_preserves_edition_exclusions(assistant):
    assert assistant.soundtrack_title_matches("Game", "Orchestral versions (Game OST)", "steam")
    assert assistant.soundtrack_edition_rank("Game", "Orchestral versions (Game OST)", ["Composer"], "steam") is None


@pytest.mark.parametrize("explicit", [False, True])
def test_soundtrack_playlist_rechecks_generic_and_explicit_credits(assistant, explicit):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.search.return_value = [{"title": "Film OST", "browseId": "MPRE_credit"}]
    details = {"title": "Film OST", "artists": [{"name": "Music"}],
               "tracks": [{"videoId": f"track{i:06d}", "title": f"Theme {i}"} for i in range(5)]}
    if explicit:
        details["albumArtist"] = {"name": "Album artist"}
    yt.get_album.return_value = details
    albums = assistant.soundtrack_candidates(yt, "Film", "", "letterboxd")
    yt.create_playlist.return_value = "PLsynthetic"
    yt.get_playlist.return_value = {"tracks": details["tracks"]}
    assistant.import_soundtrack_albums(yt, "Scores", albums,
                                      SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.create_playlist.assert_called_once_with("Scores", "", privacy_status="PRIVATE",
                                               video_ids=[row["videoId"] for row in details["tracks"]])
