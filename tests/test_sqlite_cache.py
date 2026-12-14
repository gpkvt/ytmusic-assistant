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


def test_parallel_tag_probes_keep_cache_on_caller_thread(tmp_path, monkeypatch):
    import threading
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    first, second = root / "One.webm", root / "Two.webm"
    first.write_bytes(b"synthetic one")
    second.write_bytes(b"synthetic two")
    alias = root / "Alias.webm"
    os.link(first, alias)
    barrier = threading.Barrier(2)
    calls = []

    def probe(path, _):
        calls.append(path)
        barrier.wait(timeout=5)
        return {"format": {"tags": {"title": path.stem}}, "streams": [{"codec_type": "audio"}]}

    monkeypatch.setattr(dl, "genre_probe", probe)
    with dl.AudioTagCache(root=root, config=config) as cache:
        rows = list(dl.iter_audio_tags(cache, [first, second, alias], "ffprobe", "Probe"))
        assert [path for path, _, _ in rows] == [first, second, alias]
        assert all(error is None for _, _, error in rows)
        assert cache.misses == 2 and cache.hits == 1
    assert set(calls) == {first, second}
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 2
    with dl.AudioTagCache(root=root, config=config, preview=True) as cache:
        rows = list(dl.iter_audio_tags(cache, [first, second, alias], "ffprobe", "Probe"))
        assert all(error is None for _, _, error in rows)
        assert cache.hits == 3
    assert len(calls) == 2


def test_parallel_probe_rejects_changed_file(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.webm"
    audio.write_bytes(b"original")
    def probe(path, _):
        path.write_bytes(b"changed while reading")
        return {"format": {"tags": {"title": "stale"}}, "streams": [{"codec_type": "audio"}]}
    monkeypatch.setattr(dl, "genre_probe", probe)
    with dl.AudioTagCache(root=root, config=config) as cache:
        rows = list(dl.iter_audio_tags(cache, [audio], "ffprobe", "Probe"))
        assert isinstance(rows[0][2], dl.DownloadError)
        assert cache.db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 0


def test_expected_stamp_cannot_cache_prefetched_tags_after_change(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    audio = root / "Track.webm"
    audio.write_bytes(b"old")
    with dl.AudioTagCache(root=root, config=config) as cache:
        stamp = cache.stamp(audio)
        audio.write_bytes(b"new content")
        probe = Mock(return_value={"title": "Old"})
        with pytest.raises(dl.DownloadError, match="changed"):
            cache.tags(audio, probe, expected_stamp=stamp)
        probe.assert_not_called()
        assert cache.db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 0


def test_cached_audio_identity_reads_use_cpu_workers(tmp_path, monkeypatch):
    import threading

    root = tmp_path / "Music"
    root.mkdir()
    paths = [root / f"{index}.webm" for index in range(4)]
    for path in paths:
        path.write_bytes(b"synthetic audio")
    monkeypatch.setattr(dl.os, "sched_getaffinity", lambda _: {0, 1})
    barrier = threading.Barrier(2)
    workers = set()
    owner = threading.get_ident()
    with dl.AudioTagCache(root=root, preview=True) as cache:
        for path in paths:
            cache.session[cache.stamp(path)] = {"title": path.stem}
        eligible = cache.eligible
        lookup = cache.lookup_cached

        def check(path):
            if threading.get_ident() != owner:
                workers.add(threading.get_ident())
                barrier.wait(timeout=5)
            return eligible(path)

        def lookup_on_owner(stamp):
            assert threading.get_ident() == owner
            return lookup(stamp)

        monkeypatch.setattr(cache, "eligible", check)
        monkeypatch.setattr(cache, "lookup_cached", lookup_on_owner)
        probe = Mock(side_effect=AssertionError("cache hits must not probe audio"))
        monkeypatch.setattr(dl, "genre_probe", probe)
        rows = list(dl.iter_audio_tags(cache, paths, "ffprobe", "Probe"))
        assert [path for path, _, _ in rows] == paths
        assert all(error is None for _, _, error in rows)
        assert cache.hits == len(paths)
        assert len(workers) == 2
        probe.assert_not_called()


def test_audio_scan_checkpoints_one_durable_group_and_restores(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    paths = [root / f"{index}.webm" for index in range(4)]
    for path in paths:
        path.write_bytes(b"synthetic audio")
    monkeypatch.setattr(dl.os, "sched_getaffinity", lambda _: {0, 1})
    probe = Mock(side_effect=lambda path, _: {"format": {"tags": {"title": path.stem}},
                                               "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(dl, "genre_probe", probe)
    recipe = tmp_path / "operation-resume-test.json"
    with dl.ResumeWork(recipe) as work:
        monkeypatch.setattr(dl, "operation_resume_work", lambda: work)
        with monkeypatch.context() as scoped:
            sync = Mock(wraps=dl.os.fsync)
            scoped.setattr(dl.os, "fsync", sync)
            with dl.AudioTagCache(root=root, preview=True) as cache:
                rows = list(dl.iter_audio_tags(cache, paths, "ffprobe", "Probe"))
                assert all(error is None for _, _, error in rows)
            assert sync.call_count == 1
        assert probe.call_count == 4
    with dl.ResumeWork(recipe) as work:
        monkeypatch.setattr(dl, "operation_resume_work", lambda: work)
        with dl.AudioTagCache(root=root, preview=True) as cache:
            rows = list(dl.iter_audio_tags(cache, paths, "ffprobe", "Probe"))
            assert [tags["title"] for _, tags, error in rows if error is None] == ["0", "1", "2", "3"]
            assert cache.hits == 4
        assert probe.call_count == 4
    paths[1].write_bytes(b"changed synthetic audio")
    with dl.ResumeWork(recipe) as work:
        monkeypatch.setattr(dl, "operation_resume_work", lambda: work)
        with dl.AudioTagCache(root=root, preview=True) as cache:
            rows = list(dl.iter_audio_tags(cache, paths, "ffprobe", "Probe"))
            assert all(error is None for _, _, error in rows)
        assert probe.call_count == 5


def test_local_audio_discovery_preserves_order_and_excludes_links(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()
    for folder in ("z", "a", ".hidden"):
        (root / folder).mkdir()
        (root / folder / "song.webm").write_bytes(b"audio")
    (root / "top.webm").write_bytes(b"audio")
    (root / "link.webm").symlink_to(root / "top.webm")
    (root / "linked-dir").symlink_to(root / "a", target_is_directory=True)
    (root / "not-audio.txt").write_text("text")
    assert [str(path.relative_to(root)) for path in dl.local_audio_paths(root)] == [
        "top.webm", "a/song.webm", "z/song.webm"]
