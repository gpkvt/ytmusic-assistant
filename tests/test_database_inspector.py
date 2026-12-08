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
    return capsys.readouterr().out


def records(output):
    return [json.loads(line) for line in output.splitlines() if line.startswith("{")]


def test_inspect_counts_columns_and_missing_tables(config, capsys):
    output = run(config, "Inspect databases", capsys)
    assert "audio_tags (audio-tags.sqlite3): 4 rows" in output
    assert "release_years (release-years.sqlite3): 1 rows" in output
    assert "genre_evidence: database not created" in output
    assert "Columns: title, artist" in output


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
    assert "More results: repeat with --db-offset 2" in first
    assert "More results" not in second
    assert {r["title"] for r in records(first)}.isdisjoint(r["title"] for r in records(second))
    assert {p.name: p.read_bytes() for p in config.iterdir()} == before


def test_missing_cache_is_not_created(tmp_path, capsys):
    config = tmp_path / "absent"
    assert "database not created" in run(config, "Inspect databases", capsys)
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
