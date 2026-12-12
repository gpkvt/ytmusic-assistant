from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import importlib.machinery
import importlib.util
import os

import pytest

import ytmusic_download as download


def options(preview=False, yes=True):
    return SimpleNamespace(dry_run=preview, yes=yes)


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    tags = {}

    def add(relative, track="1/12", disc=None, title=None, album=None):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic audio " + os.fsencode(path.name))
        data = {"album": album or path.parent.name, "title": title or path.stem}
        if track is not None:
            data["track"] = track
        if disc is not None:
            data["disc"] = disc
        tags[path.stat().st_ino] = data
        return path

    def fake_tags(cache, paths, ffprobe, label, describe):
        for path in paths:
            yield path, tags[path.stat().st_ino], None

    monkeypatch.setattr(download, "iter_audio_tags", fake_tags)
    monkeypatch.setattr(download.shutil, "which", lambda _: "/usr/bin/ffprobe")
    return root, add


@pytest.mark.parametrize("value,expected", [("3/12", (3, 12)), (" 02 ", (2, None)),
                                          ("0", (None, None)), ("4/3", (None, None)),
                                          ("1/0", (None, None)), ("one", (None, None))])
def test_track_tag_number(value, expected):
    assert download.track_tag_number(value) == expected


def test_numbered_tracks_and_playlists_are_idempotent(library, tmp_path):
    root, add = library
    a = add("Artist/Album/First.webm", track="1/12")
    b = add("Artist/Album/Second.mp3", track="2/12")
    numeric = add("Artist/Album/03 - A real title.m4a", track="3/12")
    custom = add("Artist/Album/My custom name.flac", track="4/12", title="Original title")
    unknown = add("Artist/Album/Unknown.ogg", track=None)
    loose = add("Dedicated playlist/Other.webm", album="Album")
    album_list = a.parent / "Album.m3u"
    album_list.write_bytes(b"\xef\xbb\xbf#EXTM3U\r\n#EXTINF:12,Artist - First\r\n./First.webm\r\n./Second.mp3\r\n./First.webm\r\nhttps://example.test/stream\r\n")
    central = root / "Playlists" / "mix.m3u8"
    central.parent.mkdir()
    central.write_text("../Artist/Album/First.webm\n" + str(b) + "\n" + a.as_uri() + "\n", encoding="utf-8")
    inode, original_bytes = a.stat().st_ino, a.read_bytes()
    preview = album_list.read_bytes()
    download.rename_album_tracks(options(preview=True), root=root, config=tmp_path / "config")
    assert a.exists() and b.exists() and album_list.read_bytes() == preview
    assert not (tmp_path / "config").exists()
    download.rename_album_tracks(options(), root=root, config=tmp_path / "config")
    first = a.with_name("01 - First.webm")
    second = b.with_name("02 - Second.mp3")
    assert not a.exists() and not b.exists()
    assert first.stat().st_ino == inode and first.read_bytes() == original_bytes
    assert numeric.with_name("03 - 03 - A real title.m4a").exists()
    assert custom.with_name("04 - My custom name.flac").exists()
    assert unknown.exists() and loose.exists()
    assert album_list.read_bytes() == preview.replace(b"./First.webm", b"./01 - First.webm").replace(
        b"./Second.mp3", b"./02 - Second.mp3")
    assert central.read_text() == "../Artist/Album/01 - First.webm\n" + str(second) + "\n" + first.as_uri() + "\n"
    before = sorted(root.rglob("*"))
    download.rename_album_tracks(options(), root=root, config=tmp_path / "config")
    assert sorted(root.rglob("*")) == before


def test_multidisc_and_wide_track_numbers(library):
    root, add = library
    one = add("Artist/Double/First.flac", track="1/12", disc="1/2")
    two = add("Artist/Double/Second.flac", track="1/12", disc="2/2")
    unknown = add("Artist/Double/Unknown.flac", track="2/12")
    big = add("Artist/Collection/A.flac", track="1/120")
    download.rename_album_tracks(options(), root=root)
    assert one.with_name("01-01 - First.flac").exists()
    assert two.with_name("02-01 - Second.flac").exists()
    assert unknown.exists()
    assert big.with_name("001 - A.flac").exists()


def test_collision_and_declined_confirmation(library):
    root, add = library
    a = add("Artist/Album/First.webm")
    collision = add("Artist/Album/01 - First.webm", title="First")
    b = add("Artist/Album/Other.webm", track="2")
    confirm = Mock(return_value="n")
    download.rename_album_tracks(options(yes=False), confirm, root=root)
    confirm.assert_called_once()
    assert a.exists() and b.exists()
    download.rename_album_tracks(options(), root=root)
    assert a.exists() and collision.exists()
    assert b.with_name("02 - Other.webm").exists()


def test_unsafe_playlist_blocks_rename(library):
    root, add = library
    a = add("Artist/Album/First.webm")
    bad = root / "bad.m3u8"
    bad.write_bytes(b"\xff")
    with pytest.raises(download.DownloadError, match="Unsupported playlist text encoding"):
        download.rename_album_tracks(options(), root=root)
    assert a.exists() and not a.with_name("01 - First.webm").exists()


def test_interrupted_playlist_publication_retains_old_paths_and_resumes(library, monkeypatch):
    root, add = library
    a = add("Artist/Album/First.webm")
    manifest = a.parent / "Album.m3u"
    manifest.write_text("./First.webm\n")
    target = a.with_name("01 - First.webm")
    with monkeypatch.context() as patch:
        patch.setattr(download.os, "replace", Mock(side_effect=OSError("test")))
        with pytest.raises(download.DownloadError, match="incomplete"):
            download.rename_album_tracks(options(), root=root)
    assert a.exists() and target.exists() and a.samefile(target)
    assert manifest.read_text() == "./First.webm\n"
    download.rename_album_tracks(options(), root=root)
    assert not a.exists() and target.exists()
    assert manifest.read_text() == "./01 - First.webm\n"


def test_numbered_audio_candidate_requires_matching_tags(tmp_path, monkeypatch):
    a = tmp_path / "01 - First.webm"
    b = tmp_path / "02 - First.webm"
    a.write_bytes(b"a")
    b.write_bytes(b"b")
    monkeypatch.setattr(download.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(download, "genre_probe", lambda path, _: {
        "format": {"tags": {"title": "First", "track": "1" if path == a else "3"}}})
    assert download.audio_candidates(tmp_path, "First", "original", repair=False) == [a]
    monkeypatch.setattr(download, "genre_probe", lambda path, _: {
        "format": {"tags": {"title": "First", "track": "1" if path == a else "2"}}})
    assert download.audio_candidates(tmp_path, "First", "original", repair=False) == []


@pytest.mark.parametrize("command", ["Rename album tracks", "Rename all songs by track number",
                                    "Number album tracks", "Prefix all album tracks"])
def test_track_filename_request(command):
    assert download.track_filename_request(command)


def test_cli_bypasses_model_and_auth(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader(
        "number_tracks_assistant", str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    app = importlib.util.module_from_spec(spec)
    loader.exec_module(app)
    monkeypatch.setattr(app, "CONFIG", tmp_path)
    monkeypatch.setattr(app, "Model", Mock(side_effect=AssertionError("no model")))
    maintenance = Mock()
    monkeypatch.setattr(app, "_rename_album_tracks", maintenance)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--number-album-tracks", "--dry-run"])
    assert app.main() == 0
    maintenance.assert_called_once()
    assert maintenance.call_args.args[0].dry_run


def test_linked_unrelated_playlist_does_not_block_numbering(library):
    root, add = library
    song = add("Artist/Album/First.webm")
    loose = add("besonders/Other.webm", album="Another album")
    manifest = loose.parent / "besonders.m3u"
    manifest.write_text("./Other.webm\n")
    alias = manifest.with_name("copy.m3u")
    alias.hardlink_to(manifest)
    symbolic = manifest.with_name("link.m3u")
    symbolic.symlink_to(manifest)
    download.rename_album_tracks(options(), root=root)
    assert song.with_name("01 - First.webm").exists() and not song.exists()
    assert manifest.samefile(alias) and symbolic.is_symlink()
    assert manifest.read_text() == "./Other.webm\n"


def test_linked_playlist_protects_only_affected_tracks(library):
    root, add = library
    first = add("Artist/Album/First.webm")
    second = add("Artist/Album/Second.webm", track="2")
    manifest = first.parent / "shared.m3u"
    manifest.write_text("./First.webm\n")
    alias = manifest.with_name("copy.m3u")
    alias.hardlink_to(manifest)
    normal = first.parent / "Album.m3u"
    normal.write_text("./First.webm\n./Second.webm\n")
    download.rename_album_tracks(options(), root=root)
    assert first.exists() and not first.with_name("01 - First.webm").exists()
    assert second.with_name("02 - Second.webm").exists() and not second.exists()
    assert alias.samefile(manifest)
    assert normal.read_text() == "./First.webm\n./02 - Second.webm\n"


def test_symbolic_audio_reference_protects_only_affected_tracks(library):
    root, add = library
    first = add("Artist/Album/First.webm")
    second = add("Artist/Album/Second.webm", track="2")
    alias = root / "linked.webm"
    alias.symlink_to(first)
    manifest = root / "mix.m3u"
    manifest.write_text("./linked.webm\n")
    download.rename_album_tracks(options(), root=root)
    assert alias.exists() and first.exists()
    assert second.with_name("02 - Second.webm").exists()


@pytest.mark.parametrize("encoding,bom", [("cp1252", b""), ("utf-16-le", b"\xff\xfe"),
                                         ("utf-16-be", b"\xfe\xff")])
def test_legacy_playlist_encoding_preserved(library, encoding, bom):
    root, add = library
    song = add("Artist/Album/Grüße.webm")
    manifest = song.parent / "Album.m3u"
    text = "#EXTM3U\r\n./Grüße.webm\r\n"
    manifest.write_bytes(bom + text.encode(encoding))
    download.rename_album_tracks(options(), root=root)
    assert song.with_name("01 - Grüße.webm").exists()
    assert not song.exists()
    assert manifest.read_bytes() == bom + text.replace("./Grüße", "./01 - Grüße").encode(encoding)


def test_external_playlist_symlink_stops_with_specific_reason(library, tmp_path):
    root, add = library
    song = add("Artist/Album/First.webm")
    external = tmp_path / "external.m3u"
    external.write_text(str(song) + "\n")
    (root / "link.m3u").symlink_to(external)
    with pytest.raises(download.DownloadError, match="Playlist symlink points outside"):
        download.rename_album_tracks(options(), root=root)
    assert song.exists()
    assert not song.with_name("01 - First.webm").exists()


def test_remote_file_share_is_unchanged(library):
    root, add = library
    song = add("Artist/Album/First.webm")
    manifest = song.parent / "Album.m3u"
    manifest.write_text("file://server/share/song.mp3\n./First.webm\n")
    download.rename_album_tracks(options(), root=root)
    assert manifest.read_text() == "file://server/share/song.mp3\n./01 - First.webm\n"
