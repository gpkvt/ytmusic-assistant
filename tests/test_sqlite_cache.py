"""SQLite metadata cache and process lock tests using synthetic audio tags."""
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def test_cache_persists_and_invalidates(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.webm"
    audio.write_bytes(b"synthetic audio")
    probe = Mock(return_value={"title": "Track", "artist": "Artist", "genre": "Rock", "custom": "tag"})
    with dl.AudioTagCache(root=root, config=config) as cache:
        assert cache.tags(audio, probe)["genre"] == "Rock"
    with dl.AudioTagCache(root=root, config=config) as cache:
        tags = cache.tags(audio, probe)
        assert tags["custom"] == "tag"
        tags["genre"] = "Caller edit"
        assert cache.tags(audio, probe)["genre"] == "Rock"
    probe.assert_called_once()
    audio.write_bytes(b"changed")
    probe.return_value = {"title": "New title"}
    with dl.AudioTagCache(root=root, config=config) as cache:
        assert cache.tags(audio, probe)["title"] == "New title"
    assert probe.call_count == 2
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        assert db.execute("SELECT title FROM audio_tags").fetchall() == [("New title",)]
    assert (config / "audio-tags.sqlite3").stat().st_mode & 0o777 == 0o600
    assert (config / "sqlite-write.lock").stat().st_mode & 0o777 == 0o600


def test_preview_does_not_create_cache(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.mp3"
    audio.write_bytes(b"synthetic")
    probe = Mock(return_value={"title": "Track"})
    with dl.AudioTagCache(root=root, config=config, preview=True) as cache:
        cache.tags(audio, probe)
        cache.tags(audio, probe)
    probe.assert_called_once()
    assert not config.exists()


def test_preview_reuses_existing_cache(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.mp3"
    audio.write_bytes(b"synthetic")
    probe = Mock(return_value={"title": "Track"})
    with dl.AudioTagCache(root=root, config=config) as cache:
        cache.tags(audio, probe)
    database = config / "audio-tags.sqlite3"
    before = database.read_bytes()
    with dl.AudioTagCache(root=root, config=config, preview=True) as cache:
        assert cache.tags(audio, probe)["title"] == "Track"
        probe.assert_called_once()
        audio.write_bytes(b"changed")
        probe.return_value = {"title": "New"}
        assert cache.tags(audio, probe)["title"] == "New"
    assert database.read_bytes() == before


def test_hardlinks_and_relative_playlist_paths(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    (root / "Playlists").mkdir()
    audio = root / "Track.webm"
    audio.write_bytes(b"synthetic")
    alias = root / "Copy.webm"
    os.link(audio, alias)
    probe = Mock(return_value={"title": "Track"})
    with dl.AudioTagCache(root=root, config=config) as cache:
        cache.tags(audio, probe)
        cache.tags(alias, probe)
        cache.tags(root / "Playlists" / ".." / "Track.webm", probe)
    probe.assert_called_once()
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 1


def test_scan_prunes_removed_files(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.webm"
    audio.write_bytes(b"synthetic")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", Mock(return_value={
        "format": {"tags": {"title": "Track"}}, "streams": [{"codec_type": "audio"}]}))
    args = SimpleNamespace(dry_run=False)
    dl.refresh_tag_cache(args, root=root, config=config)
    audio.unlink()
    dl.refresh_tag_cache(args, root=root, config=config)
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 0


def test_lock_reentrant_and_released_after_exception(tmp_path):
    config = tmp_path / "config"
    with pytest.raises(RuntimeError):
        with dl.sqlite_write_lock(config):
            with dl.sqlite_write_lock(config):
                raise RuntimeError("interrupted")
    inode = (config / "sqlite-write.lock").stat().st_ino
    with dl.sqlite_write_lock(config, timeout=0):
        assert (config / "sqlite-write.lock").stat().st_ino == inode


def test_lock_excludes_other_processes(tmp_path):
    script = (
        "import sys; from ytmusic_download import sqlite_write_lock; "
        "from pathlib import Path\n"
        "with sqlite_write_lock(Path(sys.argv[1]), timeout=0): print('acquired')"
    )
    command = [sys.executable, "-c", script, str(tmp_path)]
    with dl.sqlite_write_lock(tmp_path):
        blocked = subprocess.run(command, capture_output=True, text=True, timeout=5)
        assert blocked.returncode != 0
        assert "SQLite write lock busy" in blocked.stderr
    released = subprocess.run(command, capture_output=True, text=True, timeout=5)
    assert released.returncode == 0
    assert "acquired" in released.stdout


def test_transaction_rolls_back(tmp_path):
    db = dl.open_sqlite_cache(tmp_path / "test.sqlite3", ["CREATE TABLE IF NOT EXISTS t (x INTEGER)"])
    try:
        with pytest.raises(RuntimeError):
            with dl.sqlite_write(db, tmp_path):
                db.execute("INSERT INTO t VALUES (1)")
                raise RuntimeError("rollback")
        assert db.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0
        with dl.sqlite_write(db, tmp_path):
            db.execute("INSERT INTO t VALUES (2)")
        assert db.execute("SELECT x FROM t").fetchall() == [(2,)]
    finally:
        db.close()


def test_cli_refresh_without_auth(assistant, monkeypatch, tmp_path):
    handler = Mock()
    monkeypatch.setattr(assistant, "_refresh_tag_cache", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"),
                                    "--refresh-tag-cache", "--dry-run"])
    assert assistant.main() == 0
    handler.assert_called_once()
