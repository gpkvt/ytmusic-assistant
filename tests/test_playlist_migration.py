"""Offline local playlist migration; all fixtures are synthetic files."""
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def audio(root, relative, content=b"synthetic audio"):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def playlist(root, name, entries, directory="Playlists"):
    path = root / directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#EXTM3U\n" + "\n".join(entries) + "\n", encoding="utf-8")
    return path


def migrate(root, command, *, dry_run=False, yes=True, confirm=None):
    dl.migrate_playlist(dl.playlist_migration_request(command),
                        SimpleNamespace(dry_run=dry_run, yes=yes),
                        confirm or Mock(), root=root)


def test_latest_moves_files_and_removes_empty_directories(tmp_path):
    root = tmp_path / "Music"
    a = audio(root, "Artist/Album/First.m4a")
    b = audio(root, "Other/Album/Second.webm")
    old = playlist(root, "Old.m3u", ["../Missing.mp3"])
    selected = playlist(root, "New.m3u8", ["../Artist/Album/First.m4a",
                                           "../Other/Album/Second.webm",
                                           "../Artist/Album/First.m4a"])
    os.utime(old, ns=(100, 100))
    os.utime(selected, ns=(200, 200))
    migrate(root, "Migrate latest playlist")
    assert old.is_file()
    assert not selected.exists()
    assert not a.exists() and not b.exists()
    assert not (root / "Artist").exists()
    assert not (root / "Other").exists()
    assert (root / "New/First.m4a").read_bytes() == b"synthetic audio"
    assert (root / "New/New.m3u8").read_text().splitlines() == [
        "#EXTM3U", "./First.m4a", "./Second.webm", "./First.m4a"]


def test_named_lowercase_directory_and_same_filename_collision(tmp_path):
    root = tmp_path / "Music"
    a = audio(root, "Artist/Album/Song.m4a", b"first")
    b = audio(root, "Other/Album/Song.m4a", b"second")
    source = playlist(root, "My Mix.m3u8", [f"#EXTINF:42,Artist - Song", str(a), str(b)],
                      directory="playlists")
    existing = audio(root, "My Mix/Song.m4a", b"unrelated")
    migrate(root, 'Migrate playlist "My Mix"')
    assert existing.read_bytes() == b"unrelated"
    assert (root / "My Mix/Song (2).m4a").read_bytes() == b"first"
    assert (root / "My Mix/Song (3).m4a").read_bytes() == b"second"
    assert not source.exists()
    assert (root / "My Mix/My Mix.m3u8").read_text().splitlines() == [
        "#EXTM3U", "#EXTINF:42,Artist - Song", "./Song (2).m4a", "./Song (3).m4a"]


def test_shared_album_track_retained(tmp_path):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Shared.m4a")
    unrelated = audio(root, "Artist/Album/Unrelated.m4a", b"other")
    album = playlist(root, "Album.m3u", ["./Shared.m4a"], directory="Artist/Album")
    central = playlist(root, "Mix.m3u8", ["../Artist/Album/Shared.m4a"])
    migrate(root, 'Migrate playlist "Mix.m3u8"')
    assert track.is_file() and unrelated.is_file() and album.is_file()
    assert not central.exists()
    assert not (root / "Playlists").exists()
    assert (root / "Mix/Shared.m4a").read_bytes() == track.read_bytes()


@pytest.mark.parametrize("dry_run", [True, False])
def test_preview_and_cancel_do_not_write(tmp_path, dry_run):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Track.m4a")
    source = playlist(root, "Mix.m3u8", ["../Artist/Album/Track.m4a"])
    migrate(root, "Migrate playlist Mix", dry_run=dry_run, yes=False,
            confirm=Mock(return_value="n"))
    assert track.is_file() and source.is_file()
    assert not (root / "Mix").exists()


@pytest.mark.parametrize("entry", ["../../Outside.m4a", "../Missing.m4a", "https://example.invalid/audio"])
def test_invalid_entry_aborts_before_any_write(tmp_path, entry):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Track.m4a")
    audio(tmp_path, "Outside.m4a")
    source = playlist(root, "Mix.m3u8", ["../Artist/Album/Track.m4a", entry])
    with pytest.raises(dl.DownloadError):
        migrate(root, "Migrate latest playlist")
    assert track.is_file() and source.is_file()
    assert not (root / "Mix").exists()


def test_symlink_traversal_rejected(tmp_path):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Track.m4a")
    (root / "Link").symlink_to(tmp_path, target_is_directory=True)
    source = playlist(root, "Mix.m3u8", ["../Link/../Artist/Album/Track.m4a"])
    with pytest.raises(dl.DownloadError, match="symbolic links"):
        migrate(root, "Migrate latest playlist")
    assert track.is_file() and source.is_file()
    assert not (root / "Mix").exists()


def test_existing_different_manifest_refused(tmp_path):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Track.m4a")
    source = playlist(root, "Mix.m3u8", ["../Artist/Album/Track.m4a"])
    destination = playlist(root, "Mix.m3u8", ["./Other.m4a"], directory="Mix")
    with pytest.raises(dl.DownloadError, match="different destination playlist"):
        migrate(root, "Migrate playlist Mix")
    assert track.is_file() and source.is_file()
    assert destination.read_text() == "#EXTM3U\n./Other.m4a\n"


def test_resume_with_prepared_destination(tmp_path):
    root = tmp_path / "Music"
    track = audio(root, "Artist/Album/Track.m4a")
    source = playlist(root, "Mix.m3u8", ["../Artist/Album/Track.m4a"])
    target = audio(root, "Mix/Track.m4a")
    destination = playlist(root, "Mix.m3u8", ["./Track.m4a"], directory="Mix")
    migrate(root, "Migrate playlist Mix")
    assert not source.exists() and not track.exists()
    assert target.is_file() and destination.is_file()
    assert not (root / "Mix/Track (2).m4a").exists()


def test_ambiguous_name_requires_filename(tmp_path):
    root = tmp_path / "Music"
    playlist(root, "Mix.m3u", ["../Missing.m4a"])
    playlist(root, "Mix.m3u8", ["../Missing.m4a"])
    with pytest.raises(dl.DownloadError, match="Ambiguous"):
        migrate(root, "Migrate playlist Mix")


def test_offline_cli_without_auth(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    audio(root, "Artist/Album/Track.m4a")
    playlist(root, "Mix.m3u8", ["../Artist/Album/Track.m4a"])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--dry-run", "--auth",
                                    str(tmp_path / "missing.json"), "Migrate playlist Mix"])
    assert assistant.main() == 0
    assert not (root / "Mix").exists()


@pytest.mark.parametrize("command", [
    "Migrate playlist besonders",
    "Migrate besonders playlist",
    'Migrate "My Mix" playlist',
    'Migrate playlist "My Mix"',
])
def test_migration_word_orders(command):
    expected = "My Mix" if "My Mix" in command else "besonders"
    assert dl.playlist_migration_request(command) == ("named", expected)


@pytest.mark.parametrize("command", ["Migrate", "Migrate playlist", "Migrate something"])
def test_invalid_migration_never_falls_through_to_model(command):
    with pytest.raises(dl.DownloadError, match="Migration syntax"):
        dl.playlist_migration_request(command)


def test_suffix_migration_cli_without_auth(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    audio(root, "Artist/Album/Track.m4a")
    playlist(root, "besonders.m3u8", ["../Artist/Album/Track.m4a"])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--dry-run", "--auth",
                                    str(tmp_path / "missing.json"), "Migrate besonders playlist"])
    assert assistant.main() == 0
    assert not (root / "besonders").exists()
