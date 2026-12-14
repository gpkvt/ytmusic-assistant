"""Instrumental replacement is local, conservative and recoverable."""
import os
from pathlib import Path
from types import SimpleNamespace
import json

import pytest

import ytmusic_download as dl


def options(preview=False, yes=True):
    return SimpleNamespace(dry_run=preview, yes=yes)


@pytest.mark.parametrize("command", ["Replace instrumental versions",
    "replace instrumental version with normal song", "Replace all instrumental tracks in local playlists"])
def test_explicit_replacement_grammar(command):
    assert dl.instrumental_replacement_request(command)
    assert not dl.instrumental_replacement_request("Download an instrumental song")
    assert dl.operation_resume_command(
        dl.operation_resume_recipe("instrumental-replacement", options())) == "Replace instrumental versions"


@pytest.mark.parametrize("title", ["Song (Instrumental)", "Song [Instrumental Version]",
                                 "Song - Instrumental Mix", "Song – Instrumental Edit"])
def test_explicit_variant_matching(title):
    assert dl.instrumental_track_key({"title": title, "artist": "Artist"}, instrumental=True) == ("song", "artist")
    assert dl.instrumental_track_key({"title": title, "artist": "Artist"}) is None
    assert dl.instrumental_track_key({"title": "Song", "artist": "Artist"}) == ("song", "artist")
    assert dl.instrumental_track_key({"title": "Instrumental", "artist": "Artist"}, instrumental=True) is None
    assert dl.instrumental_track_key({"title": "Song", "artist": "Unknown Artist"}) is None
    assert dl.instrumental_track_key({"title": "Song", "artist": "Artist", "album": "Karaoke"}) is None
    assert dl.instrumental_track_key({"title": "Song (Live) (Instrumental)", "artist": "Artist"}, instrumental=True) is None


@pytest.fixture
def library(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    original = root / "Song.webm"
    instrumental = root / "Song (Instrumental).webm"
    other = root / "Other.webm"
    foreign = root / "foreign.webm"
    tags = {}
    for path, title, artist, album in [
        (original, "Song", "Artist", "Album"),
        (instrumental, "Song (Instrumental)", "Artist", "Album"),
        (other, "Other", "Artist", "Album"),
        (foreign, "Song", "Other Artist", "Album"),
    ]:
        path.write_bytes(path.name.encode())
        tags[path] = {"title": title, "artist": artist, "album": album}

    monkeypatch.setattr(dl, "genre_probe", lambda path, _: {
        "format": {"tags": tags[path]}, "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(dl, "audio_integrity", lambda path: (path.is_file(), 123.0))
    monkeypatch.setattr(dl.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(dl.Progress, "enabled", False)
    playlist = root / "Mix.m3u8"
    source = ("#EXTM3U\r\n#EXTINF:42,Instrumental\r\nSong (Instrumental).webm\r\n"
              "# comment\r\n#EXTINF:20,Other\r\nOther.webm\r\n"
              "Song (Instrumental).webm\r\nhttps://example.invalid/track\r\n")
    playlist.write_bytes(source.encode())
    return root, config, original, instrumental, other, foreign, playlist, tags, source


def test_preview_then_replace_preserves_audio_and_repeated_entries(library):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library
    assert dl.replace_instrumental_playlists(options(True), root=root, config=config) == 0
    assert playlist.read_bytes() == source.encode()
    assert not config.exists()
    assert not list(root.parent.glob(".ytmusic-instrumental-replacement-*"))
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0
    expected = source.replace("#EXTINF:42,Instrumental\r\n", "").replace(
        "Song (Instrumental).webm", "Song.webm")
    assert playlist.read_bytes() == expected.encode()
    for path in (original, instrumental, other, foreign):
        assert path.read_bytes() == path.name.encode()
    backup = next(root.parent.glob(".ytmusic-instrumental-replacement-*/playlists/Mix.m3u8"))
    assert backup.read_bytes() == source.encode()
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0


def test_distinct_ambiguous_normal_versions_are_retained(library):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library
    duplicate = root / "another.webm"
    duplicate.write_bytes(b"other recording")
    tags[duplicate] = tags[original].copy()
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0
    assert playlist.read_bytes() == source.encode()
    assert not list(root.parent.glob(".ytmusic-instrumental-replacement-*"))


def test_hardlink_alias_is_not_a_distinct_recording(library):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library
    alias = root / "z-alias.webm"
    os.link(original, alias)
    tags[alias] = tags[original].copy()
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0
    assert "Song (Instrumental).webm" not in playlist.read_text()
    assert original.samefile(alias)


def test_same_album_preferred_and_missing_version_retained(library):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library
    foreign_version = root / "different-album.webm"
    foreign_version.write_bytes(b"other recording")
    tags[foreign_version] = {"title": "Song", "artist": "Artist", "album": "Different"}
    unresolved = root / "Unmatched (Instrumental).webm"
    unresolved.write_bytes(b"no regular version")
    tags[unresolved] = {"title": "Unmatched (Instrumental)", "artist": "Artist"}
    playlist.write_text("Song (Instrumental).webm\nUnmatched (Instrumental).webm\n")
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0
    assert playlist.read_text() == "Song.webm\nUnmatched (Instrumental).webm\n"


def test_replacement_changed_after_confirmation_is_not_published(library):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library

    def confirm(_):
        original.write_bytes(b"changed recording")
        return "yes"

    assert dl.replace_instrumental_playlists(options(yes=False), confirm, root=root, config=config) == 1
    assert playlist.read_bytes() == source.encode()
    assert not list(root.parent.glob(".ytmusic-instrumental-replacement-*"))


def test_resume_does_not_expand_frozen_playlist_scope(library, monkeypatch):
    root, config, original, instrumental, other, foreign, playlist, tags, source = library
    second = root / "Z.m3u"
    second.write_text("Song (Instrumental).webm\n")

    class Work:
        def __init__(self):
            self.rows = {}

        def get(self, kind, key):
            return self.rows.get((kind, json.dumps(key)))

        def put(self, kind, key, value):
            self.rows[(kind, json.dumps(key))] = value

        def put_many(self, rows):
            for kind, key, value in rows:
                self.put(kind, key, value)

    work = Work()
    monkeypatch.setattr(dl, "operation_resume_work", lambda: work)
    publish = dl.backup_and_update_delete_playlist

    def fail_second(root, path, plan, backup, **kwargs):
        if path == second:
            raise OSError("test interrupted publication")
        publish(root, path, plan, backup, **kwargs)

    monkeypatch.setattr(dl, "backup_and_update_delete_playlist", fail_second)
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 1
    assert "Song (Instrumental).webm" not in playlist.read_text()
    assert second.read_text() == "Song (Instrumental).webm\n"
    newly_added = root / "New.m3u"
    newly_added.write_text("Song (Instrumental).webm\n")
    monkeypatch.setattr(dl, "backup_and_update_delete_playlist", publish)
    assert dl.replace_instrumental_playlists(options(), root=root, config=config) == 0
    assert second.read_text() == "Song.webm\n"
    assert newly_added.read_text() == "Song (Instrumental).webm\n"
