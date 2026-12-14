"""Conservative local audio cleanup with recoverable publication."""
from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3

import pytest
import ytmusic_download as dl


def test_reasons_protect_album_playlist_loved_and_ambiguous_feedback(tmp_path):
    root = tmp_path
    loose = root / "Singles" / "Song.webm"
    album = root / "Artist" / "Album" / "Song.webm"
    tags = {"title": "Song", "artist": "Artist"}
    key = dl.orphan_local_identity(tags)
    counts = {key: 1}
    def reasons(path, tags, paths=(), keys=(), lb=None, lm=None, loved=()):
        return dl.orphan_reasons(root, path, tags, counts, paths, keys, lb or {}, lm or {}, loved)
    assert reasons(loose, tags) == ("no-album-or-playlist",)
    assert not reasons(album, tags)
    tagged = dict(tags, album="Album")
    assert not reasons(album, tagged, lb={key: {"another release"}})
    assert reasons(album, tagged, lb={key: {"album"}}) == ("listenbrainz-dislike",)
    assert reasons(album, tagged, lm={key: {"album"}}) == ("limusic-cached-dislike",)
    assert not reasons(album, tagged, paths={album}, lb={key: {"album"}})
    assert not reasons(loose, tags, loved={key})
    assert not reasons(loose, tags, keys={key})
    counts[key] = 2
    assert not reasons(album, tagged, lb={key: {"album"}})
    assert not reasons(loose, dict(tags, artist="Unknown"))


def test_playlist_references_include_utf16_and_symlink_alias(tmp_path):
    song = tmp_path / "song.webm"
    song.write_bytes(b"audio")
    alias = tmp_path / "alias.webm"
    alias.symlink_to(song)
    (tmp_path / "list.m3u8").write_text("#EXTM3U\nalias.webm\n", encoding="utf-16")
    assert dl.orphan_playlist_references(tmp_path, [song]) == {song}


def test_malformed_playlist_blocks_cleanup(tmp_path):
    song = tmp_path / "song.webm"
    song.write_bytes(b"audio")
    (tmp_path / "broken.m3u8").write_bytes(b"\xff\x00")
    with pytest.raises(dl.DownloadError, match="Cannot safely inspect playlist"):
        dl.orphan_playlist_references(tmp_path, [song])


def test_limusic_only_explicit_cached_ratings_and_local_paths(tmp_path):
    db_path = tmp_path / "limusic.sqlite"
    with sqlite3.connect(db_path) as db:
        db.executescript("""
            CREATE TABLE listens(video_id TEXT, played_at INTEGER, secs INTEGER);
            CREATE TABLE listen_songs(video_id TEXT, song_json TEXT);
            CREATE TABLE local_playlist_tracks(video_id TEXT, song_json TEXT);
            CREATE TABLE playlist_track(playlist_id TEXT, video_id TEXT);
        """)
        for video, title, rating in (("abcdefghijk", "Bad", "dislike"),
                                     ("bcdefghijkl", "Good", "like"),
                                     ("cdefghijklm", "Neutral", "indifferent")):
            db.execute("INSERT INTO listen_songs VALUES (?, ?)",
                       (video, json.dumps(dict(title=title, artists="Artist", album="Album", rating=rating))))
        db.execute("INSERT INTO local_playlist_tracks VALUES (?, ?)",
                   ("LOCAL:" + str(tmp_path / "keep.webm"), "{}"))
        db.execute("INSERT INTO playlist_track VALUES (?, ?)", ("playlist", "bcdefghijkl"))
    paths, keys, disliked, loved, available = dl.orphan_limusic_evidence(db_path)
    assert available and paths == {tmp_path / "keep.webm"}
    assert keys == loved == {dl.orphan_song_key("Good", ["Artist"])}
    assert disliked == {dl.orphan_song_key("Bad", ["Artist"]): {"album"}}


def test_quarantine_keeps_original_bytes_and_rejects_changed_files(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()
    quarantine = tmp_path / "quarantine"
    quarantine.mkdir(mode=0o700)
    song = root / "song.webm"
    song.write_bytes(b"original")
    stamp = dl.orphan_audio_stamp(root, song)
    dl.orphan_move(root, song, stamp, quarantine)
    assert not song.exists()
    assert (quarantine / song.name).read_bytes() == b"original"
    song.write_bytes(b"new")
    with pytest.raises(dl.DownloadError, match="changed"):
        dl.orphan_move(root, song, stamp, quarantine)
    assert song.read_bytes() == b"new"


def test_preview_is_read_only(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    song = root / "song.webm"
    song.write_bytes(b"audio")
    tags = {"title": "Song", "artist": "Artist"}
    monkeypatch.setattr(dl, "iter_audio_tags", lambda *a, **k: iter([(song, tags, None)]))
    monkeypatch.setattr(dl.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(dl, "orphan_limusic_evidence", lambda _: (set(), set(), {}, set(), False))
    monkeypatch.setattr(dl, "orphan_listenbrainz_feedback", lambda _: ({}, set(), False))
    monkeypatch.setattr(dl, "orphan_move", lambda *a: pytest.fail("preview attempted to move audio"))
    args = SimpleNamespace(dry_run=True, yes=True, limusic_db=None)
    assert dl.remove_orphan_files(args, root=root, config=tmp_path / "config") == 0
    assert song.exists()
    assert not list(tmp_path.glob(".ytmusic-orphans-*"))
    assert not (tmp_path / "config").exists()


def test_resume_recipe_is_allowlisted():
    args = SimpleNamespace(limusic_db=None)
    recipe = dl.operation_resume_recipe("orphans", args)
    assert dl.operation_resume_command(recipe) == "Remove orphan files"
    assert dl.orphan_cleanup_request("Remove orphan files")
    assert dl._OPERATION_FLAGS["orphans"] == "remove_orphan_files"
