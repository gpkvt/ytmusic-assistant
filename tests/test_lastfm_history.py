"""Last.fm import tests; no live services or personal account data."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant


@pytest.mark.parametrize(("command", "expected"), [
    ("Download all my liked songs on last.fm", ("download", None, "Last.fm Loved Tracks")),
    ("Create a playlist based on the last 25 last.fm tracks", ("create", 25, "Last.fm Recent 25")),
    ('Create a playlist from my loved tracks on Last.fm as "Favorites"', ("create", None, "Favorites")),
    ("List the last 5 tracks from Last.fm", ("list", 5, "Last.fm Recent 5")),
])
def test_lastfm_command_parsing(assistant, command, expected):
    assert assistant.lastfm_plan(command) == expected
    assert assistant.lastfm_plan("Download album Showbiz by Muse") is None


def test_free_csv_listing_without_credentials(assistant, monkeypatch, tmp_path, capsys):
    source = tmp_path / "recent.csv"
    source.write_text("artist,title,album\nArtist,New song,Album\nArtist,Old song,Album\n", encoding="utf-8")
    monkeypatch.setattr(assistant, "lastfm_live", Mock(side_effect=AssertionError("API must not be used")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--lastfm-file", str(source),
                                    "List the last 1 Last.fm tracks"])
    assert assistant.main() == 0
    captured = capsys.readouterr()
    assert "New song" in captured.out
    assert "Old song" not in captured.out


def test_recent_history_excludes_now_playing_and_preserves_repeats(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    song = {"name": "Song", "artist": {"#text": "Artist"}, "album": {"#text": "Album"}}
    fetch = Mock(side_effect=[
        {"recenttracks": {"track": [dict(song, **{"@attr": {"nowplaying": "true"}}), song],
                          "@attr": {"page": "1", "totalPages": "2"}}},
        {"recenttracks": {"track": [song], "@attr": {"page": "2", "totalPages": "2"}}},
    ])
    monkeypatch.setattr(assistant, "lastfm_page", fetch)
    assert assistant.lastfm_live(2) == [("Song", ["Artist"], "Album")] * 2
    assert fetch.call_count == 2
    assert fetch.call_args_list[0].args[-1] == fetch.call_args_list[1].args[-1]


def test_all_loved_tracks_are_paginated(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    def page(method, user, key, page, cutoff):
        assert method == "user.getLovedTracks" and cutoff is None
        return {"lovedtracks": {"track": [{"name": f"Song {page}", "artist": {"name": "Artist"}}],
                                "@attr": {"page": str(page), "totalPages": "2"}}}
    monkeypatch.setattr(assistant, "lastfm_page", page)
    assert assistant.lastfm_live(None) == [("Song 1", ["Artist"], ""), ("Song 2", ["Artist"], "")]


def test_bad_page_does_not_import_partial_history(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant, "lastfm_page", lambda *args: {"recenttracks": {
        "track": [], "@attr": {"page": "1", "totalPages": "2"}}})
    with pytest.raises(assistant.AssistantError, match="Malformed"):
        assistant.lastfm_live(5)


def test_private_playlist_preserves_recent_occurrences(assistant, monkeypatch):
    tracks = [("Song", ["Artist"], "Album")] * 2
    monkeypatch.setattr(assistant, "lastfm_live", lambda count: tracks)
    importer = Mock()
    monkeypatch.setattr(assistant, "import_playlist_tracks", importer)
    yt, model, confirm = Mock(), Mock(), Mock()
    args = SimpleNamespace(lastfm_file=None, dry_run=True)
    assistant.execute_lastfm(yt, model, ("create", 2, "Recent"), args, confirm)
    importer.assert_called_once_with(yt, "Recent", tracks, args, confirm, private=True, preserve_repeats=True)
    model.ask.assert_not_called()


def test_download_uses_verified_ids_and_existing_pipeline(assistant, monkeypatch):
    tracks = [("Song", ["Artist"], "Album"), ("Missing", ["Artist"], "")]
    monkeypatch.setattr(assistant, "lastfm_live", lambda count: tracks)
    downloader = Mock()
    monkeypatch.setattr(assistant, "_download_audio", downloader)
    yt, model, confirm = Mock(), Mock(), Mock()
    yt.search.return_value = [
        {"videoId": "abcdefghijk", "title": "Song", "artists": [{"name": "Artist"}],
         "album": {"name": "Album"}},
        {"videoId": "12345678901", "title": "Song", "artists": [{"name": "Wrong Artist"}],
         "album": {"name": "Album"}},
    ]
    args = SimpleNamespace(lastfm_file=None, dry_run=True)
    assistant.execute_lastfm(yt, model, ("download", None, "Loved"), args, confirm)
    downloader.assert_called_once_with(yt, model, "Download Last.fm tracks", args, confirm,
                                      assistant.CONFIG, targets_override=[{"kind": "song", "id": "abcdefghijk"}])
    yt.create_playlist.assert_not_called()
    model.ask.assert_not_called()


def test_invalid_csv_is_rejected(assistant, tmp_path):
    source = tmp_path / "invalid.csv"
    source.write_text("artist,title\nArtist,\n", encoding="utf-8")
    with pytest.raises(assistant.AssistantError, match="incomplete"):
        assistant.lastfm_csv(source, None)


def test_private_config_permissions(assistant, monkeypatch, tmp_path):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    config = tmp_path / "lastfm.json"
    config.write_text('{"username":"test","api_key":"' + "a" * 32 + '"}')
    config.chmod(0o644)
    with pytest.raises(assistant.AssistantError, match="chmod 600"):
        assistant.lastfm_config()
    config.chmod(0o600)
    assert assistant.lastfm_config() == ("test", "a" * 32)


def test_cli_refresh_taste_from_csv(assistant, monkeypatch, tmp_path, capsys):
    source = tmp_path / "recent.csv"
    source.write_text("artist,title,album\nArtist,Song,Album\nArtist,Song,Album\n")
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(assistant, "lastfm_live", Mock(side_effect=AssertionError("no live API")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--lastfm-file", str(source),
                                    "Refresh taste from the last 2 Last.fm tracks"])
    assert assistant.main() == 0
    assert "Saved taste" in capsys.readouterr().out
    assert (tmp_path / "config" / "taste.sqlite3").is_file()


@pytest.mark.parametrize("command", [
    "Refresh taste from all my Last.fm tracks",
    "Refresh taste from all Last.fm scrobbles",
    "Refresh taste from all my tracks on Last.fm",
    "Refresh taste from my full Last.fm listening history",
    "Refresh taste from all my Last.fm history",
])
def test_all_history_taste_parsing(assistant, command):
    assert assistant.lastfm_plan(command) == ("refresh", "all", "Last.fm All-time History")


def test_invalid_lastfm_taste_is_not_sent_to_model(assistant):
    with pytest.raises(assistant.AssistantError, match="Refresh taste from all my Last.fm tracks"):
        assistant.lastfm_plan("Refresh taste from random Last.fm tracks")


def test_all_history_streams_all_pages_without_loved_mixup(assistant, monkeypatch):
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    song = {"name": "Song", "artist": {"#text": "Artist"}, "album": {"#text": "Album"}}
    fetch = Mock(side_effect=[
        {"recenttracks": {"track": [dict(song, **{"@attr": {"nowplaying": "true"}}), song],
                          "@attr": {"page": "1", "totalPages": "2"}}},
        {"recenttracks": {"track": [song], "@attr": {"page": "2", "totalPages": "2"}}},
    ])
    monkeypatch.setattr(assistant, "lastfm_page", fetch)
    entries = assistant.iter_lastfm_live("all")
    fetch.assert_not_called()
    assert list(entries) == [("Song", ["Artist"], "Album")] * 2
    assert fetch.call_count == 2
    assert all(call.args[0] == "user.getRecentTracks" and call.kwargs == {"limit": 200}
               for call in fetch.call_args_list)
    assert fetch.call_args_list[0].args[-1] == fetch.call_args_list[1].args[-1]
    assert isinstance(fetch.call_args_list[0].args[-1], int)


def test_all_history_csv_cli_bypasses_model_and_auth(assistant, monkeypatch, tmp_path, capsys):
    import json
    import sqlite3
    source = tmp_path / "history.csv"
    source.write_text("artist,title,album\nArtist,Song,Album\nArtist,Song,Album\n", encoding="utf-8")
    config = tmp_path / "config"
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no local model")))
    monkeypatch.setattr(assistant, "lastfm_config", Mock(side_effect=AssertionError("no API")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"),
                                    "--lastfm-file", str(source), "Refresh taste from all my Last.fm tracks"])
    assert assistant.main() == 0
    assert "Saved taste: lastfm-csv / all-time" in capsys.readouterr().out
    with sqlite3.connect(config / "taste.sqlite3") as db:
        scope, count, summary = db.execute("SELECT scope, requested_count, summary FROM taste_profiles").fetchone()
    assert (scope, count) == ("all-time", None)
    assert json.loads(summary)["music_entries"] == 2


def test_all_history_failed_later_page_preserves_previous_snapshot(assistant, monkeypatch, tmp_path):
    import ytmusic_download as dl
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    dl.refresh_lastfm_taste(tmp_path, [("Old song", ["Artist"], "")],
                            local_csv=False, count="all")
    database = tmp_path / "taste.sqlite3"
    before = database.read_bytes()
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    monkeypatch.setattr(assistant, "lastfm_page", Mock(side_effect=[
        {"recenttracks": {"track": [{"name": "New", "artist": {"#text": "Artist"}}],
                          "@attr": {"page": "1", "totalPages": "2"}}},
        assistant.AssistantError("Last.fm request failed"),
    ]))
    with pytest.raises(assistant.AssistantError, match="Last.fm request failed"):
        assistant.execute_lastfm(None, None, ("refresh", "all", "History"),
                                 SimpleNamespace(lastfm_file=None, dry_run=False), Mock())
    assert database.read_bytes() == before


def test_all_history_csv_dry_run_does_not_save(assistant, monkeypatch, tmp_path):
    source = tmp_path / "history.csv"
    source.write_text("artist,title\nArtist,Song\n", encoding="utf-8")
    config = tmp_path / "config"
    monkeypatch.setattr(assistant, "CONFIG", config)
    assistant.execute_lastfm(None, None, ("refresh", "all", "History"),
                             SimpleNamespace(lastfm_file=source, dry_run=True), Mock())
    assert not (config / "taste.sqlite3").exists()


def test_dated_csv_and_live_taste_refresh(assistant, monkeypatch, tmp_path):
    import json
    import sqlite3
    from datetime import datetime, timezone
    now = int(datetime(2026, 12, 12, 12, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(assistant.time, "time", lambda: now)
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    csv = tmp_path / "history.csv"
    csv.write_text("artist,title,uts\nArtist,Song," + str(now - 1) +
                   "\nArtist,Song," + str(now - 86400) + "\nArtist,Undated,\n")
    assistant.execute_lastfm(None, None, ("refresh", "all", "History"),
                             SimpleNamespace(lastfm_file=csv, dry_run=False), Mock())
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    monkeypatch.setattr(assistant, "lastfm_page", Mock(return_value={
        "recenttracks": {"track": [
            {"name": "Song", "artist": {"#text": "Artist"}, "date": {"uts": str(now - 1)}},
            {"name": "Song", "artist": {"#text": "Artist"}, "date": {"uts": str(now - 86400)}},
            {"name": "Song", "artist": {"#text": "Artist"}, "@attr": {"nowplaying": "true"}},
        ], "@attr": {"page": "1", "totalPages": "1"}}
    }))
    assistant.execute_lastfm(None, None, ("refresh", 5, "Recent"),
                             SimpleNamespace(lastfm_file=None, dry_run=False), Mock())
    with sqlite3.connect(assistant.CONFIG / "taste.sqlite3") as db:
        data = {source: json.loads(summary)
                for source, summary in db.execute("SELECT source, summary FROM taste_profiles")}
    for source in ("lastfm-csv", "lastfm-live"):
        assert data[source]["daily_music_entries_utc"] == {"2026-12-11": 1, "2026-12-12": 1}
    assert data["lastfm-csv"]["music_entries"] == 3
    assert data["lastfm-live"]["music_entries"] == 2
