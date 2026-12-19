"""Read-only local cache inspection; no real user data or network access."""
import json
import sqlite3
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


@pytest.fixture
def config(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    with dl.AudioTagCache(root=root, config=config) as cache:
        for index, (artist, title, genre) in enumerate((
            ("Muse", "Sunburn", "Rock"), ("Björk", "Jóga", "Electronic"),
            ("Muse", "Muscle Museum", "Rock"), ("Other", "100%_literal", "Pop"),
        )):
            path = root / f"{index}.mp3"
            path.write_bytes(b"synthetic audio")
            tags = {"artist": artist, "title": title, "genre": genre, "album": "Album"}
            cache.tags(path, lambda: tags)
    db = dl.open_sqlite_cache(config / "release-years.sqlite3", (
        "CREATE TABLE release_years (id TEXT PRIMARY KEY, year INTEGER, checked REAL)",))
    with dl.sqlite_write(db, config):
        db.execute("INSERT INTO release_years VALUES ('example', 1999, 0)")
    db.close()
    return config


def run(config, command, capsys, **kwargs):
    dl.inspect_database(dl.database_request(command), config, **kwargs)
    captured = capsys.readouterr()
    assert captured.err == ""
    # Parse the entire stdout stream, not just lines that look like JSON.
    return json.loads(captured.out, parse_constant=lambda value: pytest.fail(f"Invalid JSON constant: {value}"))


def records(output):
    return output["rows"]


def test_inspect_counts_columns_and_missing_tables(config, capsys):
    output = run(config, "Inspect databases", capsys)
    assert output["action"] == "inspect"
    tables = {row["table"]: row for row in output["tables"]}
    assert tables["audio_tags"]["row_count"] == 4
    assert tables["release_years"]["row_count"] == 1
    assert tables["genre_evidence"]["status"] == "missing_database"
    assert tables["genre_evidence"]["row_count"] is None
    assert tables["audio_tags"]["columns"][:2] == ["title", "artist"]


def test_search_unicode_and_field_filter(config, capsys):
    assert [row["title"] for row in records(run(config, "Search database audio-tags artist:BJÖRK", capsys))] == ["Jóga"]
    assert [row["title"] for row in records(run(config, "Search database audio_tags title:Muse", capsys))] == ["Muscle Museum"]
    assert records(run(config, "Search database audio_tags title:BJÖRK", capsys)) == []
    assert len(records(run(config, "Search database audio_tags artist:MUSE", capsys))) == 2


def test_literal_wildcards_and_sql_injection(config, capsys):
    assert len(records(run(config, "Search database audio_tags title:%_", capsys))) == 1
    assert records(run(config, "Search database audio_tags title:' OR 1=1 --", capsys)) == []
    assert len(records(run(config, "Search database release_years checked:0", capsys))) == 1


def test_pagination_and_no_database_writes(config, capsys):
    before = {p.name: p.read_bytes() for p in config.iterdir()}
    first = run(config, "Browse database audio_tags", capsys, limit=2)
    second = run(config, "Browse database audio_tags", capsys, limit=2, offset=2)
    assert first["has_more"] is True
    assert first["next_offset"] == 2
    assert first["count"] == 2
    assert second["has_more"] is False
    assert second["next_offset"] is None
    assert {r["title"] for r in records(first)}.isdisjoint(r["title"] for r in records(second))
    assert {p.name: p.read_bytes() for p in config.iterdir()} == before


def test_missing_cache_is_not_created(tmp_path, capsys):
    config = tmp_path / "absent"
    assert all(row["status"] == "missing_database" for row in run(config, "Inspect databases", capsys)["tables"])
    empty = run(config, "Browse database audio_tags", capsys)
    assert empty["status"] == "missing_database" and empty["rows"] == []
    assert not config.exists()


def test_refuse_symlink(tmp_path):
    target = tmp_path / "target"
    target.touch()
    (tmp_path / "audio-tags.sqlite3").symlink_to(target)
    with pytest.raises(dl.DownloadError, match="Unsafe database"):
        dl.inspect_database(dl.database_request("Browse database audio_tags"), tmp_path)


@pytest.mark.parametrize("command", ["Browse database sqlite_schema", "Search database audio_tags",
                                     "Search database genres artist:Muse", "Inspect database ../browser.json",
                                     "Search database audio_tags title:"])
def test_invalid_commands(command):
    with pytest.raises(dl.DownloadError):
        dl.database_request(command)


@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_invalid_pagination(config, kwargs):
    with pytest.raises(dl.DownloadError):
        dl.inspect_database(dl.database_request("Browse database audio_tags"), config, **kwargs)


def test_cli_runs_without_auth(assistant, monkeypatch, tmp_path):
    handler = Mock()
    monkeypatch.setattr(assistant, "_inspect_database", handler)
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"),
                                    "--db-limit", "5", "--db-offset", "10",
                                    "Search database audio_tags artist:Muse"])
    assert assistant.main() == 0
    handler.assert_called_once_with(("search", "audio_tags", "artist", "Muse"),
                                    tmp_path / "config", limit=5, offset=10)


def test_conflicting_maintenance_rejected(assistant, monkeypatch):
    handler = Mock()
    monkeypatch.setattr(assistant, "_inspect_database", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--refresh-tag-cache", "Inspect databases"])
    assert assistant.main() == 1
    handler.assert_not_called()


def test_empty_results_and_nested_json(config, capsys):
    empty = run(config, "Search database audio_tags title:does-not-exist", capsys)
    assert empty["status"] == "ok" and empty["rows"] == []
    assert empty["count"] == 0 and empty["next_offset"] is None
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        db.execute("UPDATE audio_tags SET tags_json=? WHERE title='Sunburn'",
                   ('{"nested":[NaN,Infinity,-Infinity,1e999],"text":"\\u001b[31m"}',))
    result = run(config, "Search database audio_tags title:Sunburn", capsys)
    assert result["rows"][0]["tags_json"] == {
        "nested": [None, None, None, None], "text": "\x1b[31m"}
    assert result["field"] == "title" and result["query"] == "Sunburn"


def test_cli_error_uses_stderr_only(assistant, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "Search database audio_tags invalid:query"])
    assert assistant.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Unknown search field" in captured.err


def test_cli_emits_only_json(assistant, monkeypatch, config, capsys):
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "Browse database audio_tags"])
    assert assistant.main() == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert len(json.loads(captured.out)["rows"]) == 4


def test_catalogue_status_counts(config, capsys):
    before = {p.name: p.read_bytes() for p in config.iterdir()}
    result = run(config, "Catalog status", capsys)
    assert result["section"] == "catalogue"
    tables = {row["table"]: row for row in result["tables"]}
    assert tables["audio_tags"]["stats"] == {
        "cached_audio_records": 4, "artist_names": 3,
        "song_title_credit_pairs": 4, "album_credit_title_year_groups": 3,
        "distinct_genres": 3,
    }
    assert tables["genres"]["stats"] is None
    assert {p.name: p.read_bytes() for p in config.iterdir()} == before


def test_technical_status_metadata_and_artwork(config, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dl.Path, "home", lambda: tmp_path)
    folder = tmp_path / "Music" / "Muse" / "Album"
    folder.mkdir(parents=True)
    (folder / "cover.jpg").write_bytes(b"presence only")
    (folder.parent / "artist.source.json").write_text("{}")
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        db.execute("UPDATE audio_tags SET path='Muse/Album/Sunburn.mp3' WHERE title='Sunburn'")
    result = run(config, "Technical status", capsys)
    stats = next(row["stats"] for row in result["tables"] if row["table"] == "audio_tags")
    assert stats["metadata"]["title"]["percent"] == 100
    assert stats["metadata"]["date"]["percent"] == 0
    assert stats["artwork"]["album_covers"]["present"] == 1
    assert stats["artwork"]["artist_photos"]["missing"] == 1
    assert not (config / "request-metrics.sqlite3").exists()


def test_status_missing_caches(tmp_path, capsys):
    config = tmp_path / "absent"
    result = run(config, "Music status", capsys)
    assert all(row["status"] == "missing_database" and row["stats"] is None
               for row in result["tables"])
    assert not config.exists()


def test_request_metrics_aggregate(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("YTMUSIC_METRICS", raising=False)
    clock = iter([0, 1, 3, 5, 10, 12])
    with monkeypatch.context() as patch:
        patch.setattr(dl.time, "monotonic", lambda: next(clock))
        dl.begin_request_metrics(True)
        with dl.measured_request("lastfm_tags"):
            pass
        with pytest.raises(ValueError):
            with dl.measured_request("lastfm_tags"):
                raise ValueError
    dl.finish_request_metrics(tmp_path)
    dl.begin_request_metrics(True)
    with monkeypatch.context() as patch:
        patch.setattr(dl.time, "monotonic", lambda: next(clock))
        with dl.measured_request("lastfm_tags"):
            pass
    dl.finish_request_metrics(tmp_path)
    result = run(tmp_path, "Technical status", capsys)
    rows = next(row["stats"]["actions"] for row in result["tables"] if row["table"] == "request_metrics")
    assert rows[0]["attempts"] == 3 and rows[0]["observations"] == 2
    assert rows[0]["elapsed_seconds"] == 7
    assert rows[0]["attempts_per_minute"] == 20.0
    assert rows[0]["interval_count"] == 1
    assert rows[0]["average_interval_seconds"] == 3.0
    assert rows[0]["minimum_interval_seconds"] == 3.0
    assert rows[0]["average_duration_seconds"] == 1.6667
    assert rows[0]["outcomes"] == {"completed": 2, "error": 1}


def test_request_metrics_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("YTMUSIC_METRICS", "0")
    dl.begin_request_metrics(True)
    with dl.measured_request("lastfm_tags"):
        pass
    dl.finish_request_metrics(tmp_path)
    assert not (tmp_path / "request-metrics.sqlite3").exists()
    monkeypatch.delenv("YTMUSIC_METRICS")
    dl.begin_request_metrics(False)
    with dl.measured_request("local_ai_cli"):
        pass
    dl.finish_request_metrics(tmp_path)
    assert not (tmp_path / "request-metrics.sqlite3").exists()


def test_cli_status_without_auth(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "missing")
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"), "Music status"])
    assert assistant.main() == 0
    assert json.loads(capsys.readouterr().out)["action"] == "status"


def test_genre_status_sources_and_distinct_tags(config, capsys):
    with sqlite3.connect(config / "genres.sqlite3") as db:
        db.execute("CREATE TABLE genres (key TEXT PRIMARY KEY, genre TEXT NOT NULL, source TEXT NOT NULL, checked REAL NOT NULL)")
        db.executemany("INSERT INTO genres VALUES (?, ?, ?, 0)", [
            (json.dumps(["lastfm-tags", "artist", "muse", "muse"]), "Rock; Alternative Rock", "lastfm-artist"),
            (json.dumps(["album-genre-v3", "album", ["muse"], "1999"]), "rock; Electronic", "local-ai"),
            (json.dumps(["lastfm-tags", "album", "unknown", "muse"]), "", "lastfm-no-tags"),
            ("malformed", "Rock", "unknown"),
        ])
    result = run(config, "Catalog status", capsys)
    stats = next(row["stats"] for row in result["tables"] if row["table"] == "genres")
    assert stats["distinct_genres"] == 3
    assert stats["classified_artist_keys"] == stats["classified_album_keys"] == 1
    assert stats["empty_records"] == stats["unrecognized_keys"] == 1
    assert stats["records_by_source"]["local-ai"] == 1


def test_cli_status_pagination_rejected(assistant, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--db-limit", "25", "Music status"])
    assert assistant.main() == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "Status does not support pagination" in captured.err


@pytest.mark.parametrize("command", ["Show Music status", "Show Technical status", "Show Catalog status",
                                     "Show Catalogue status", "Show Database status"])
def test_human_status_missing(config, command, capsys):
    before = {p.name: p.read_bytes() for p in config.iterdir()}
    dl.inspect_database(dl.database_request(command), config)
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "Distinct artist names" in captured.out
    assert "Songs (title + credits)" in captured.out
    assert "Cache not created yet." in captured.out
    assert "Personal listening" in captured.out
    assert not captured.out.startswith("{")
    assert {p.name: p.read_bytes() for p in config.iterdir()} == before


def test_human_technical_report(config, capsys):
    dl.inspect_database(dl.database_request("Show Technical status"), config)
    report = capsys.readouterr().out
    assert "Metadata completeness" in report
    assert "100.0%  4/4" in report
    assert "Artwork coverage" in report
    assert "Configured request spacing" in report
    assert "n/a" in report


def test_human_report_sanitizes_source_labels(config, capsys):
    with sqlite3.connect(config / "genres.sqlite3") as db:
        db.execute("CREATE TABLE genres (key TEXT PRIMARY KEY, genre TEXT NOT NULL, source TEXT NOT NULL, checked REAL NOT NULL)")
        db.execute("INSERT INTO genres VALUES (?, ?, ?, 0)", ("test", "Rock", "source\x1b[31m\nbad"))
    dl.inspect_database(dl.database_request("Show Catalog status"), config)
    report = capsys.readouterr().out
    assert "\x1b" not in report
    assert "source [31m bad" in report


def test_cli_human_status_without_auth(assistant, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "missing")
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"), "Show Music status"])
    assert assistant.main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Music status\n")
    assert captured.err == ""


def test_cli_human_status_pagination_rejected(assistant, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--db-offset", "0", "Show Music status"])
    assert assistant.main() == 1
    assert capsys.readouterr().out == ""


def test_taste_refresh_and_read_only_status(config, capsys):
    dl.refresh_lastfm_taste(config, [("Sunburn", ["Muse"], "Album"),
                                    ("Sunburn", ["MUSE"], "Album"),
                                    ("Jóga", ["Björk"], "Album")],
                            local_csv=True, count=3)
    capsys.readouterr()
    result = run(config, "Taste status", capsys)
    profile = result["tables"][0]["stats"]["profiles"][0]
    assert profile["source"] == "lastfm-csv"
    assert profile["summary"]["music_entries"] == 3
    assert profile["summary"]["distinct_artists"] == 2
    assert profile["summary"]["top_artists"][0]["count"] == 2
    assert profile["summary"]["top_songs"][0] == {"name": "Sunburn", "artist": "Muse", "count": 2}
    assert profile["summary"]["genre_coverage"]["present"] == 3
    assert profile["summary"]["top_genres"][0] == {"name": "rock", "count": 2}
    assert "taste_profiles" not in [row["table"] for row in run(config, "Technical status", capsys)["tables"]]
    before = (config / "taste.sqlite3").read_bytes()
    dl.inspect_database(dl.database_request("Show Music status"), config)
    assert "Personal listening taste" in capsys.readouterr().out
    assert (config / "taste.sqlite3").read_bytes() == before


def test_lastfm_taste_count_basis_and_repeat_scrobbles(config, capsys):
    import re

    loved = [("Loved song", ["Artist"], "Album")]
    history = [("Repeated song", ["Artist"], "Album"),
               ("Other song", ["Artist"], "Album"),
               ("REPEATED SONG", ["ARTIST"], "Other album")]
    dl.refresh_lastfm_taste(config, iter(loved), local_csv=False, count=None)
    dl.refresh_lastfm_taste(config, iter(history), local_csv=False, count="all")
    dl.refresh_lastfm_taste(config, iter(history[:2]), local_csv=False, count=2)
    capsys.readouterr()
    payload = run(config, "Taste status", capsys)
    profiles = {p["scope"]: p["summary"] for p in payload["tables"][0]["stats"]["profiles"]}
    assert profiles["loved"]["top_songs"][0]["count"] == 1
    assert profiles["all-time"]["top_songs"][0]["count"] == 2
    assert profiles["all-time"]["music_entries"] == 3
    assert profiles["all-time"]["distinct_songs"] == 2
    before = json.dumps(payload, sort_keys=True)
    db_before = (config / "taste.sqlite3").read_bytes()
    report = dl.format_status_report(payload)
    assert "Loved songs (sample):" in report
    assert re.search(r"Artist - Loved song +Loved$", report, re.M)
    assert "Top songs (scrobbles):" in report
    assert re.search(r"Artist - Repeated song +2$", report, re.M)
    assert report.count("No repeated song identities in this snapshot") == 1
    assert json.dumps(payload, sort_keys=True) == before
    assert (config / "taste.sqlite3").read_bytes() == db_before


def test_rank_all_loved_tracks_by_history_and_preserve_unmatched_hints(config, capsys):
    # The most-played favorite is outside the former alphabetic top ten.
    loved = [(f"Song {i:02}", ["Artist"], "Album") for i in range(13)]
    loved.append(("Zulu", ["ZZZ"], "Album"))
    history = [(f"Song {i:02}", ["Artist"], "Album") for i in range(11)]
    history += [("ZULU", ["zzz"], "Different album")] * 5
    history += [("Not loved", ["Other"], "Album")] * 8
    dl.refresh_lastfm_loved_taste(config, iter(loved), iter(history), preview=True)
    assert not (config / "taste.sqlite3").exists()
    dl.refresh_lastfm_loved_taste(config, iter(loved), iter(history))
    capsys.readouterr()
    payload = run(config, "Taste status", capsys)
    profiles = {p["scope"]: p["summary"] for p in payload["tables"][0]["stats"]["profiles"]}
    favorites = profiles["loved"]
    assert favorites["music_entries"] == 14
    assert favorites["top_songs"][0] == {"name": "Zulu", "artist": "ZZZ", "count": 1, "scrobbles": 5}
    assert favorites["top_artists"][0] == {"name": "Artist", "count": 13}
    assert favorites["loved_history_entries"] == 24
    assert favorites["loved_songs_with_observed_scrobbles"] == 12
    assert favorites["loved_songs_without_observed_scrobbles"] == 2
    assert len(favorites["top_songs"]) == 10
    assert [item["name"] for item in favorites["unmatched_loved_songs"]] == ["Song 11", "Song 12"]
    assert profiles["all-time"]["top_songs"][0]["name"] == "Not loved"
    assert profiles["all-time"]["top_songs"][0]["count"] == 8
    before = (config / "taste.sqlite3").read_bytes()
    hints = dl.taste_context(config)["lastfm_loved"]["top_songs"]
    assert hints[0] == {"name": "Zulu", "artist": "ZZZ"}
    assert len(hints) == 10
    assert [item["name"] for item in hints[-2:]] == ["Song 11", "Song 12"]
    assert all(set(item) == {"name", "artist"} for item in hints)
    report = dl.format_status_report(payload)
    assert "Most-played loved songs (observed scrobbles)" in report
    assert "Loved songs without observed plays" in report
    assert (config / "taste.sqlite3").read_bytes() == before


def test_loved_ranking_failed_history_preserves_both_profiles(config):
    loved = [("Favorite", ["Artist"], "Album")]
    dl.refresh_lastfm_loved_taste(config, loved, iter(loved))
    before = (config / "taste.sqlite3").read_bytes()

    def failed_history():
        yield loved[0]
        raise dl.DownloadError("History interrupted")

    with pytest.raises(dl.DownloadError, match="History interrupted"):
        dl.refresh_lastfm_loved_taste(config, loved, failed_history())
    assert (config / "taste.sqlite3").read_bytes() == before


def test_loved_ranking_without_history_keeps_preferences(config, capsys):
    loved = [("Favorite", ["Artist"], "Album")]
    dl.refresh_lastfm_taste(config, iter(loved), local_csv=False, count="all")
    dl.refresh_lastfm_loved_taste(config, loved, iter(()))
    captured = capsys.readouterr()
    assert "previous all-time taste preserved" in captured.err
    payload = run(config, "Taste status", capsys)
    profiles = {p["scope"]: p["summary"] for p in payload["tables"][0]["stats"]["profiles"]}
    assert profiles["all-time"]["music_entries"] == 1
    assert profiles["loved"]["top_songs"][0]["scrobbles"] == 0
    assert profiles["loved"]["loved_songs_without_observed_scrobbles"] == 1
    assert dl.taste_context(config)["lastfm_loved"]["top_songs"] == [{"name": "Favorite", "artist": "Artist"}]


def test_live_loved_refresh_dispatch(assistant, config, monkeypatch, capsys):
    from types import SimpleNamespace

    loved = [("Favorite", ["Artist"], "Album")]
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "lastfm_live", Mock(return_value=loved))

    def history(count, *, dated=False):
        assert count == "all" and dated
        yield (1704067200, *loved[0], None)
        yield (1704067201, *loved[0], None)

    monkeypatch.setattr(assistant, "iter_lastfm_live", history)
    assistant.execute_lastfm(None, None, ("refresh", None, "Loved"),
                             SimpleNamespace(lastfm_file=None, dry_run=False), None)
    assistant.lastfm_live.assert_called_once_with(None)
    capsys.readouterr()
    profiles = {p["scope"]: p["summary"] for p in run(config, "Taste status", capsys)["tables"][0]["stats"]["profiles"]}
    assert profiles["loved"]["top_songs"][0]["scrobbles"] == 2
    assert profiles["all-time"]["music_entries"] == 2


def test_limusic_direct_stats(config, tmp_path, capsys):
    path = tmp_path / "limusic.sqlite"
    now = int(dl.time.time())
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE listens (id INTEGER PRIMARY KEY, video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs (video_id TEXT PRIMARY KEY, song_json TEXT)")
        db.executemany("INSERT INTO listen_songs VALUES (?, ?)", [
            ("song", json.dumps({"title": "Sunburn", "artists": "Muse", "album": "Album"})),
            ("podcast", json.dumps({"title": "Podcast", "artists": "Host", "is_episode": True})),
        ])
        db.executemany("INSERT INTO listens VALUES (?, ?, ?, ?)", [
            (1, "song", now - 100, 120), (2, "song", now - 40 * 86400, 50),
            (3, "podcast", now - 50, 900),
        ])
    before = path.read_bytes()
    dl.refresh_limusic_taste(config, path, preview=True)
    assert not (config / "taste.sqlite3").exists()
    dl.refresh_limusic_taste(config, path)
    assert path.read_bytes() == before
    capsys.readouterr()
    profiles = {p["scope"]: p["summary"] for p in run(config, "Taste status", capsys)["tables"][0]["stats"]["profiles"]}
    assert profiles["all-time"]["playback_events"] == 3
    assert profiles["all-time"]["listening_seconds"] == 1070
    assert profiles["all-time"]["music_entries"] == 2
    assert profiles["last-30-days"]["music_entries"] == 1
    assert profiles["last-30-days"]["excluded_playback_events"] == 1


def test_limusic_cached_dislikes_are_soft_artist_evidence_not_plays(config, tmp_path, capsys):
    import ytmusic_reports as reports

    path = tmp_path / "limusic.sqlite"
    now = int(dl.time.time())

    def song(title, rating=None, **extra):
        return json.dumps({"title": title, "artists": "Muse", "album": "Album",
                           "rating": rating, **extra})

    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE listens (id INTEGER PRIMARY KEY, video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs (video_id TEXT PRIMARY KEY, song_json TEXT)")
        db.executemany("INSERT INTO listen_songs VALUES (?, ?)", [
            ("AAAAAAAAAAA", song("Avoid me", "DISLIKE")),
            ("BBBBBBBBBBB", song("Avoid me", "dislike")),
            ("CCCCCCCCCCC", song("Conflicting", "DISLIKE")),
            ("DDDDDDDDDDD", song("Conflicting", "LIKE")),
            ("EEEEEEEEEEE", song("Neutral", "INDIFFERENT")),
            ("FFFFFFFFFFF", song("Unrated")),
            ("GGGGGGGGGGG", song("Podcast", "DISLIKE", is_episode=True)),
            ("HHHHHHHHHHH", json.dumps({"rating": "DISLIKE"})),
            ("LOCAL:/test/file.mp3", song("Local", "DISLIKE")),
        ])
        db.executemany("INSERT INTO listens VALUES (?, ?, ?, ?)", [
            (1, "AAAAAAAAAAA", now - 100, 120), (2, "AAAAAAAAAAA", now - 80, 90),
            (3, "EEEEEEEEEEE", now - 50, 80),
        ])
    before = path.read_bytes()
    dl.refresh_limusic_taste(config, path, preview=True)
    assert not (config / "taste.sqlite3").exists()
    dl.refresh_limusic_taste(config, path)
    assert path.read_bytes() == before
    capsys.readouterr()
    profiles = run(config, "Taste status", capsys)["tables"][0]["stats"]["profiles"]
    scopes = {p["scope"]: p["summary"] for p in profiles}
    disliked = scopes["hated"]
    assert disliked["music_entries"] == 1
    assert disliked["top_songs"] == [{"name": "Avoid me", "artist": "Muse", "count": 1}]
    assert disliked["feedback_entries"] == 5
    assert disliked["feedback_without_metadata"] == 2
    assert disliked["conflicting_feedback"] == 1
    assert disliked["playback_events"] is None
    assert disliked["listening_seconds"] is None
    assert disliked["top_artists"] == [{"name": "Muse", "count": 1}]
    assert disliked["distinct_disliked_artist_songs"] is True
    assert not any(disliked[k] for k in ("top_albums", "top_genres"))
    assert scopes["all-time"]["music_entries"] == 3
    assert scopes["all-time"]["listening_seconds"] == 290
    assert dl.taste_context(config)["limusic_hated"] == {
        "top_songs": [{"name": "Avoid me", "artist": "Muse"}],
        "artist_penalties": [{"name": "Muse", "penalty_percent": 5}]}
    assert reports.cached_consumption_rows(profiles)[0]["count"] == 3
    adjusted, _ = reports.overall_taste_clouds(profiles)
    original, _ = reports.overall_taste_clouds([p for p in profiles if p["scope"] != "hated"])
    assert dict(adjusted["top_artists"][0]) == {"Muse": 95.0}
    assert dict(original["top_artists"][0]) == {"Muse": 100.0}
    assert all(adjusted[key] == original[key] for key in ("top_songs", "top_albums", "top_genres"))
    html = reports.render_taste_cloud(profiles)
    assert "Limusic · Cached disliked songs" in html
    assert "Playback-time ratings may be stale or incomplete" in html
    assert "Cached disliked songs, not plays" in html
    assert "Soft artist penalties" in html

    # A subsequent refresh with no eligible dislikes must replace old hints.
    with sqlite3.connect(path) as db:
        db.execute("UPDATE listen_songs SET song_json=? WHERE video_id IN (?, ?)",
                   (song("Avoid me", "INDIFFERENT"), "AAAAAAAAAAA", "BBBBBBBBBBB"))
    dl.refresh_limusic_taste(config, path, preview=True)
    assert "limusic_hated" in dl.taste_context(config)
    dl.refresh_limusic_taste(config, path)
    assert "limusic_hated" not in dl.taste_context(config)


def test_limusic_unknown_schema_not_modified(tmp_path):
    path = tmp_path / "limusic.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE accounts (secret TEXT)")
    before = path.read_bytes()
    with pytest.raises(dl.DownloadError, match="Unsupported Limusic"):
        dl.refresh_limusic_taste(tmp_path / "config", path)
    assert path.read_bytes() == before
    assert not (tmp_path / "config").exists()


def test_status_metrics_share_one_display_column(config, capsys):
    import re
    import unicodedata

    long_artist = "日本語" * 20
    dl.refresh_lastfm_taste(config, [
        (long_artist, [long_artist], "Album"),
        ("Cafe\u0301", ["Björk"], "Album"),
        ("Sunburn", ["Muse"], "Album"),
    ], local_csv=True, count=3)
    capsys.readouterr()
    payload = run(config, "Music status", capsys)
    before = json.dumps(payload, sort_keys=True)
    report = dl.format_status_report(payload)
    assert json.dumps(payload, sort_keys=True) == before

    # Compare visible cell offsets, not Python character indices. Percentages
    # (including n/a), counts, timestamps and spacing settings share a column.
    rows = []
    for line in report.splitlines():
        match = re.fullmatch(r"( {2,4}\S.*?)( {2,})(\S.*)", line)
        if match:
            key, padding, value = match.groups()
            column = sum(0 if unicodedata.combining(char)
                         else 2 if unicodedata.east_asian_width(char) in ("W", "F")
                         else 1 for char in key + padding)
            rows.append((key, value, column))
    assert len(rows) >= 20
    assert len({column for _, _, column in rows}) == 1
    assert any("Cached audio records" in key and value == "4" for key, value, _ in rows)
    assert any(value.startswith("100.0%  ") for _, value, _ in rows)
    assert any(value.startswith("n/a") for _, value, _ in rows)
    assert any("Refreshed (UTC)" in key for key, _, _ in rows)
    assert any("日本語" in key and key.endswith("…") for key, _, _ in rows)
    assert any("Cafe\u0301" in key for key, _, _ in rows)
    assert any("Musicbrainz metadata" in key and value == "2.0 s" for key, value, _ in rows)


def test_status_indent_and_compact_width():
    payload = {"section": "technical", "tables": [
        {"table": "genre_evidence", "row_count": 2, "stats": {
            "records_by_confidence": {"high": 2}}},
        {"table": "release_years", "row_count": 1, "stats": {
            "identifiers_with_year": 1}},
    ]}
    lines = dl.format_status_report(payload).splitlines()
    first = next(line for line in lines if "Evidence records" in line)
    nested = next(line for line in lines if line.strip().startswith("high"))
    last = next(line for line in lines if "Identifiers with year" in line)
    assert first.startswith("  Evidence records")
    assert nested.startswith("    high")
    assert first.rindex("2") == nested.rindex("2") == last.rindex("1")
    assert first.rindex("2") == len("  Identifiers with year") + 2


def test_single_failed_attempt_is_not_a_rate(tmp_path, monkeypatch, capsys):
    from urllib.error import HTTPError
    monkeypatch.delenv("YTMUSIC_METRICS", raising=False)
    dl.begin_request_metrics(True)
    with monkeypatch.context() as patch:
        clock = iter([1.0, 1.192])
        patch.setattr(dl.time, "monotonic", lambda: next(clock))
        with pytest.raises(HTTPError):
            with dl.measured_request("musicbrainz_metadata"):
                raise HTTPError("https://musicbrainz.org/", 503, "busy", {}, None)
    dl.finish_request_metrics(tmp_path)
    payload = run(tmp_path, "Technical status", capsys)
    row = next(table["stats"]["actions"][0] for table in payload["tables"]
               if table["table"] == "request_metrics")
    assert row["attempts"] == 1
    assert row["attempts_per_minute"] is None
    assert row["average_duration_seconds"] == 0.192
    assert row["outcomes"] == {"http_503": 1}
    assert row["configured_maximum_attempts_per_minute"] == 30
    assert "HTTP 503" in dl.format_status_report(payload)


def test_legacy_metric_counts_are_preserved(tmp_path, monkeypatch, capsys):
    import sqlite3
    monkeypatch.delenv("YTMUSIC_METRICS", raising=False)
    with sqlite3.connect(tmp_path / "request-metrics.sqlite3") as db:
        db.execute(dl.REQUEST_METRICS_SCHEMA[0])
        db.execute("INSERT INTO request_metrics VALUES ('musicbrainz_metadata',1,1,0.192,1000)")
    payload = run(tmp_path, "Technical status", capsys)
    row = next(table["stats"]["actions"][0] for table in payload["tables"]
               if table["table"] == "request_metrics")
    assert row["legacy_attempts"] == 1
    assert row["attempts_per_minute"] is None
    assert row["average_duration_seconds"] is None
    assert row["outcomes"] == {}
    dl.begin_request_metrics(True)
    with dl.measured_request("musicbrainz_metadata"):
        pass
    dl.finish_request_metrics(tmp_path)
    payload = run(tmp_path, "Technical status", capsys)
    row = next(table["stats"]["actions"][0] for table in payload["tables"]
               if table["table"] == "request_metrics")
    assert row["attempts"] == 2 and row["legacy_attempts"] == 1
    assert row["measured_attempts"] == 1
    assert row["attempts_per_minute"] is None


def test_provider_slots_share_pacing_and_cooldown(tmp_path, monkeypatch):
    from urllib.error import HTTPError
    now = [1000.0]
    monkeypatch.setattr(dl, "provider_runtime_directory", lambda: tmp_path)
    monkeypatch.setattr(dl.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(dl.time, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    with dl.provider_request_slot("musicbrainz"):
        pass
    with dl.provider_request_slot("musicbrainz"):
        assert now[0] == 1002
        pass
    with pytest.raises(HTTPError):
        with dl.provider_request_slot("musicbrainz"):
            raise HTTPError("https://musicbrainz.org/", 503, "busy", {"Retry-After": "600"}, None)
    with pytest.raises(dl.ProviderDeferred):
        with dl.provider_request_slot("musicbrainz"):
            pytest.fail("Cooldown must prevent network work")
    with dl.provider_request_slot("lastfm"):
        pass
    now[0] += 601
    with dl.provider_request_slot("musicbrainz"):
        pass


def test_provider_state_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "provider_runtime_directory", lambda: tmp_path)
    path = tmp_path / "musicbrainz.json"
    path.write_text("invalid")
    path.chmod(0o600)
    with pytest.raises(dl.ProviderDeferred):
        with dl.provider_request_slot("musicbrainz"):
            pytest.fail("Corrupt state must not bypass pacing")
