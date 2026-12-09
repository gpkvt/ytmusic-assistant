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
    assert records(run(config, "Search database audio_tags title:Muse", capsys)) == []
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
