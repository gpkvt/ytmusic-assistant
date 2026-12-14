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


def youtube_row(title, video, rating=None, album="Album"):
    row = {"title": title, "videoId": video, "artists": [{"name": "Artist"}],
           "album": {"name": album}}
    if rating is not None:
        row["likeStatus"] = rating
    return row


class FakeYoutube:
    def __init__(self, history=(), library=(), liked=(), playlists=None):
        self.history = list(history)
        self.library = list(library)
        self.playlists = {"LM": list(liked), **(playlists or {})}

    def get_history(self):
        return self.history

    def get_library_songs(self, limit):
        assert limit is None
        return self.library

    def get_library_playlists(self, limit):
        assert limit is None
        return [{"playlistId": pid} for pid in self.playlists]

    def get_playlist(self, pid, limit):
        assert limit is None
        return {"tracks": self.playlists[pid]}


def test_youtube_feedback_uses_explicit_ratings_and_protects_playlists():
    bad = youtube_row("Bad", "abcdefghijk", "DISLIKE")
    good = youtube_row("Good", "bcdefghijkl", "DISLIKE")
    listed = youtube_row("Listed", "cdefghijklm", "DISLIKE")
    neutral = youtube_row("Neutral", "defghijklmn", "INDIFFERENT")
    missing = youtube_row("Missing", "efghijklmno")
    ambiguous = youtube_row("Ambiguous", "fghijklmnop", "DISLIKE")
    conflicting = youtube_row("Conflict", "ghijklmnopq", "DISLIKE")
    malformed = youtube_row("Malformed", "hijklmnopqr", "DISLIKE")
    malformed["artists"].append({"name": ""})
    yt = FakeYoutube(
        history=[bad, good, listed, neutral, missing, ambiguous, conflicting, malformed],
        library=[bad, youtube_row("Ambiguous", "ijklmnopqrs"),
                 youtube_row("Conflict", "ghijklmnopq", "INDIFFERENT")],
        liked=[youtube_row("Good", "bcdefghijkl")],
        playlists={"PLexample": [listed]},
    )
    disliked, loved, protected = dl.orphan_youtube_evidence(yt)
    key = lambda title: dl.orphan_song_key(title, ["Artist"])
    assert disliked == {key("Bad"): {"album"}}
    assert loved == {key("Good")}
    assert protected == {key("Good"), key("Listed")}


def test_youtube_dislike_matches_release_and_respects_protection(tmp_path):
    tags = {"title": "Song", "artist": "Artist", "album": "Album"}
    key = dl.orphan_local_identity(tags)
    path = tmp_path / "Artist" / "Album" / "Song.webm"
    disliked = {key: {"album"}}
    def reasons(tags, counts=None, protected=(), loved=(), evidence=disliked):
        return dl.orphan_reasons(tmp_path, path, tags, counts or {key: 1}, (),
                                 protected, {}, {}, loved, evidence)
    assert reasons(tags) == ("youtube-music-dislike",)
    assert reasons({"title": "Song", "artist": "Artist"}) == ("youtube-music-dislike",)
    assert not reasons(dict(tags, album="Other"))
    assert not reasons({"title": "Song", "artist": "Artist"}, evidence={key: {"other"}})
    assert not reasons(tags, counts={key: 2})
    assert not reasons(tags, protected={key})
    assert not reasons(tags, loved={key})


def test_youtube_feedback_failure_and_optional_auth(tmp_path):
    assert dl.orphan_youtube_feedback(tmp_path) == ({}, set(), set(), False)
    with pytest.raises(dl.DownloadError, match="auth file missing"):
        dl.orphan_youtube_feedback(tmp_path, tmp_path / "missing.json")
    auth = tmp_path / "browser.json"
    auth.write_text("{}")
    auth.chmod(0o644)
    with pytest.raises(dl.DownloadError, match="Unsafe YouTube Music auth"):
        dl.orphan_youtube_feedback(tmp_path)
    yt = FakeYoutube()
    yt.get_history = lambda: None
    with pytest.raises(dl.DownloadError, match="Invalid YouTube Music"):
        dl.orphan_youtube_evidence(yt)
    def failed():
        raise RuntimeError("sensitive provider detail")
    yt.get_history = failed
    with pytest.raises(dl.DownloadError, match="Catalogue request failed") as exc:
        dl.orphan_youtube_evidence(yt)
    assert "sensitive provider detail" not in str(exc.value)


def test_youtube_preview_does_not_move_album_track(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    song = root / "Artist" / "Album" / "Song.webm"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"audio")
    tags = {"title": "Song", "artist": "Artist", "album": "Album"}
    key = dl.orphan_local_identity(tags)
    monkeypatch.setattr(dl, "iter_audio_tags", lambda *a, **k: iter([(song, tags, None)]))
    monkeypatch.setattr(dl.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(dl, "orphan_limusic_evidence", lambda _: (set(), set(), {}, set(), False))
    monkeypatch.setattr(dl, "orphan_listenbrainz_feedback", lambda _: ({}, set(), False))
    monkeypatch.setattr(dl, "orphan_youtube_feedback", lambda *_: ({key: {"album"}}, set(), set(), True))
    monkeypatch.setattr(dl, "orphan_move", lambda *a: pytest.fail("preview attempted to move audio"))
    results = {}
    monkeypatch.setattr(dl, "record_json_result", lambda kind, result: results.update(result))
    args = SimpleNamespace(dry_run=True, yes=True, limusic_db=None)
    assert dl.remove_orphan_files(args, root=root, config=tmp_path / "config") == 0
    assert results["youtube_music_checked"] is True
    assert results["youtube_music_dislike_candidates"] == 1
    assert song.exists()
    assert not list(tmp_path.glob(".ytmusic-orphans-*"))


def test_youtube_resume_auth_path_is_validated(tmp_path):
    recipe = dl.operation_resume_recipe("orphans", SimpleNamespace(),
                                         orphan_auth=str(tmp_path / "browser.json"))
    assert dl.operation_resume_command(recipe) == "Remove orphan files"
    with pytest.raises(dl.DownloadError, match="Invalid saved operation path"):
        dl.operation_resume_recipe("orphans", SimpleNamespace(), orphan_auth="relative.json")


def test_youtube_playlist_video_id_protects_incomplete_metadata():
    rows = [youtube_row("Protected", "abcdefghijk", "DISLIKE"),
            youtube_row("Loved", "bcdefghijkl", "DISLIKE"),
            youtube_row("Conflicting title", "cdefghijklm", "DISLIKE")]
    yt = FakeYoutube(history=rows, library=[youtube_row("Other title", "cdefghijklm")],
                     liked=[{"videoId": "bcdefghijkl"}],
                     playlists={"PLexample": [{"videoId": "abcdefghijk"}]})
    disliked, loved, protected = dl.orphan_youtube_evidence(yt)
    assert not disliked
    assert dl.orphan_song_key("Loved", ["Artist"]) in loved
    assert dl.orphan_song_key("Protected", ["Artist"]) in protected


def test_youtube_revalidation_protects_newly_liked_track(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    song = root / "Artist" / "Album" / "Song.webm"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"audio")
    tags = {"title": "Song", "artist": "Artist", "album": "Album"}
    key = dl.orphan_local_identity(tags)
    monkeypatch.setattr(dl, "iter_audio_tags", lambda *a, **k: iter([(song, tags, None)]))
    monkeypatch.setattr(dl.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(dl, "orphan_limusic_evidence", lambda _: (set(), set(), {}, set(), False))
    monkeypatch.setattr(dl, "orphan_listenbrainz_feedback", lambda _: ({}, set(), False))
    evidence = iter([({key: {"album"}}, set(), set(), True),
                     ({}, {key}, {key}, True)])
    monkeypatch.setattr(dl, "orphan_youtube_feedback", lambda *_: next(evidence))
    monkeypatch.setattr(dl, "parallel_results",
                        lambda entries, *a, **k: ((entry, True) for entry in entries))
    monkeypatch.setattr(dl, "orphan_move", lambda *a: pytest.fail("protected audio moved"))
    results = {}
    monkeypatch.setattr(dl, "record_json_result", lambda kind, result: results.update(result))
    args = SimpleNamespace(dry_run=False, yes=True, limusic_db=None)
    assert dl.remove_orphan_files(args, root=root, config=tmp_path / "config") == 1
    assert results["changed"] == 1 and results["moved"] == 0
    assert results["youtube_music_dislike_candidates"] == 1
    assert song.exists()
    assert not list(tmp_path.glob(".ytmusic-orphans-*"))


def test_independent_playlist_reference_reads_are_parallel(tmp_path, monkeypatch):
    import threading

    songs = [tmp_path / f"song-{index}.webm" for index in range(2)]
    for index, song in enumerate(songs):
        song.write_bytes(b"audio")
        (tmp_path / f"list-{index}.m3u8").write_text(song.name + "\n")
    monkeypatch.setattr(dl.os, "sched_getaffinity", lambda _: {0, 1})
    barrier = threading.Barrier(2)
    original = dl.rename_playlist_payload
    workers = set()

    def inspect(*args, **kwargs):
        workers.add(threading.get_ident())
        barrier.wait(timeout=5)
        return original(*args, **kwargs)

    monkeypatch.setattr(dl, "rename_playlist_payload", inspect)
    assert dl.orphan_playlist_references(tmp_path, songs) == set(songs)
    assert len(workers) == 2
