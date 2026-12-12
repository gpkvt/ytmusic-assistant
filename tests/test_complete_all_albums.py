from pathlib import Path
from types import SimpleNamespace
import os

import pytest

import ytmusic_download as download


def row(**overrides):
    data = {
        "title": "Song", "artists": [{"name": "Artist"}],
        "album_download_title": "Album", "completion_track_position": 2,
        "completion_disc": 1, "completion_multidisc": False,
        "completion_album_artists": ["Artist"], "duration_seconds": 180,
    }
    return dict(data, **overrides)


@pytest.fixture
def local(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    folder = root / "Artist" / "Album"
    tags = {}
    index = {}
    key = download.completion_identity("Album", "Song", ["Artist"])

    def add(relative, payload=b"same bytes", **overrides):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        tags[path] = dict(title="Song", artist="Artist", album="Album",
                          album_artist="Artist", track="2/12", **overrides)
        index.setdefault(key, []).append(path)
        return path

    monkeypatch.setattr(download.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(download, "genre_probe", lambda path, _: {"format": {"tags": tags[path]}})
    monkeypatch.setattr(download, "audio_integrity", lambda path: (True, 180.0))
    return root, folder, index, add, tags


@pytest.mark.parametrize("command", ["Complete all albums", "Download all albums", "Complete all local albums in my library!"])
def test_all_album_command(command):
    assert download.is_download_request(command)
    assert download.complete_all_albums_request(command)
    assert download.local_album_request(command) == 1
    assert download.local_album_request("Download albums with at least 3 local songs") == 3


def test_reuse_missing_album_and_preserve_playlist_path(local):
    root, folder, index, add, _ = local
    source = add("Playlist/Song.webm")
    playlist = source.parent / "Playlist.m3u"
    playlist.write_text("./Song.webm\n")
    canonical = download.completion_reuse(root, row(), folder, "Song", "original", index)
    assert canonical == folder / "Song.webm"
    assert canonical.samefile(source)
    assert playlist.read_text() == "./Song.webm\n"
    assert download.completion_relink(root, canonical, row(), index) == (0, 1, 0)


def test_relink_byte_identical_existing_copy_only(local):
    root, folder, index, add, _ = local
    same = add("Playlist/Song.webm")
    different = add("Other/Song.webm", b"different")
    canonical = add("Artist/Album/Song.webm")
    assert not same.samefile(canonical)
    assert download.completion_relink(root, canonical, row(), index) == (1, 0, 1)
    assert same.samefile(canonical)
    assert different.read_bytes() == b"different"
    assert not different.samefile(canonical)


def test_reuse_refuses_ambiguous_distinct_recordings(local):
    root, folder, index, add, _ = local
    first = add("A/Song.webm")
    second = add("B/Song.webm", b"different")
    assert download.completion_reuse(root, row(), folder, "Song", "original", index) is None
    assert not folder.exists()
    assert first.read_bytes() != second.read_bytes()


@pytest.mark.parametrize("tag,value", [("album", "Other"), ("album_artist", "Other"),
                                      ("artist", "Artist; Guest"), ("track", "3"), ("disc", "2")])
def test_revalidate_local_metadata(local, tag, value):
    root, folder, index, add, tags = local
    source = add("Playlist/Song.webm")
    tags[source][tag] = value
    assert download.completion_reuse(root, row(), folder, "Song", "original", index) is None
    assert not folder.exists()


def test_refuse_missing_duration_or_multidisc_number(local):
    root, folder, index, add, _ = local
    add("Playlist/Song.webm")
    assert download.completion_reuse(root, row(duration_seconds=None), folder, "Song", "original", index) is None
    assert download.completion_reuse(root, row(completion_multidisc=True), folder, "Song", "original", index) is None
    assert not folder.exists()


def test_format_and_permissions_and_no_clobber(local):
    root, folder, index, add, _ = local
    source = add("Playlist/Song.webm")
    assert download.completion_reuse(root, row(), folder, "Song", "mp3", index) is None
    canonical = add("Artist/Album/Song.webm")
    os.chmod(source, 0o600)
    os.chmod(canonical, 0o644)
    assert download.completion_relink(root, canonical, row(), index) == (0, 0, 1)
    assert download.completion_reuse(root, row(), folder, "Song", "original", index) is None
    assert not source.samefile(canonical)


def test_reuse_refuses_symlinked_destination(local, tmp_path):
    root, folder, index, add, _ = local
    add("Playlist/Song.webm")
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "Artist").symlink_to(outside, target_is_directory=True)
    assert download.completion_reuse(root, row(), folder, "Song", "original", index) is None
    assert not list(outside.iterdir())
