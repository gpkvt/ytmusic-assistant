"""Negative lookup cache is not a download inventory."""
import sqlite3

import ytmusic_download as dl


def test_exclusion_lifecycle(tmp_path, monkeypatch):
    clock = [1000000]
    monkeypatch.setattr(dl.time, "time", lambda: clock[0])
    config = tmp_path / "config"
    cache = dl.AlbumExclusions(config, 1, "all")
    assert not config.exists()
    cache.remember("album", "Artist", "Release", "no_qualifying_release")
    cache.remember("album", "Other", "Album", "insufficient_overlap", "old")
    cache.remember("loose", "Artist", "Song", "lookup_failed")
    cache.remember("ranking", "Artist", "Album", "ranking_failed", "group")
    reopened = dl.AlbumExclusions(config, 1, "all")
    assert reopened.skip("album", "ARTIST", "release")
    assert reopened.skip("album", "Other", "Album", "old")
    assert not reopened.skip("album", "Other", "Album", "new")
    assert reopened.skip("loose", "Artist", "Song")
    assert reopened.skip("ranking", "Artist", "Album", "group")
    assert not reopened.skip("ranking", "Artist", "Album", "new group")
    assert not dl.AlbumExclusions(config, 2, "all").skip("album", "Artist", "Release")
    assert not dl.AlbumExclusions(config, 1, "threshold").skip("album", "Artist", "Release")
    clock[0] += 3601
    assert not reopened.skip("loose", "Artist", "Song")
    assert not reopened.skip("ranking", "Artist", "Album", "group")
    assert reopened.skip("album", "Artist", "Release")
    fresh = dl.AlbumExclusions(config, 1, "all", recheck=True)
    assert not fresh.skip("album", "Artist", "Release")
    fresh.resolved("album", "Artist", "Release")
    assert not dl.AlbumExclusions(config, 1, "all").skip("album", "Artist", "Release")
    clock[0] += 7 * 86400
    assert not dl.AlbumExclusions(config, 1, "all").skip("album", "Other", "Album", "old")


def test_preview_preserves_cache(tmp_path):
    config = tmp_path / "new"
    preview = dl.AlbumExclusions(config, 1, "all", preview=True, recheck=True)
    preview.remember("album", "Artist", "Release", "no_qualifying_release")
    assert not config.exists()
    actual = dl.AlbumExclusions(config, 1, "all")
    actual.remember("album", "Artist", "Release", "no_qualifying_release")
    database = config / dl.ALBUM_EXCLUSION_DB
    before = database.read_bytes()
    preview = dl.AlbumExclusions(config, 1, "all", preview=True, recheck=True)
    preview.resolved("album", "Artist", "Release")
    preview.remember("album", "Other", "Album", "no_qualifying_release")
    assert database.read_bytes() == before
    assert dl.AlbumExclusions(config, 1, "all").skip("album", "Artist", "Release")


def test_corrupt_database_fails_open(tmp_path):
    (tmp_path / dl.ALBUM_EXCLUSION_DB).write_bytes(b"not sqlite")
    cache = dl.AlbumExclusions(tmp_path, 1, "all")
    assert not cache.enabled
    assert not cache.skip("album", "Artist", "Release")
    cache.remember("album", "Artist", "Release", "no_qualifying_release")
    assert (tmp_path / dl.ALBUM_EXCLUSION_DB).read_bytes() == b"not sqlite"


def test_exclusion_table_is_inspectable(tmp_path, capsys):
    cache = dl.AlbumExclusions(tmp_path, 1, "all")
    cache.remember("album", "Artist", "Release", "no_qualifying_release")
    capsys.readouterr()
    request = dl.database_request("Browse database album_exclusions")
    assert request[:2] == ("browse", "album_exclusions")
    with sqlite3.connect(tmp_path / dl.ALBUM_EXCLUSION_DB) as db:
        assert db.execute("SELECT artist,title,reason FROM album_exclusions").fetchall() == [
            ("artist", "release", "no_qualifying_release")]
    assert "album_exclusions" in dl.INSPECT_TABLES
