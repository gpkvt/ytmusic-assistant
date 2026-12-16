"""Local library playlist imports use mocked catalogue access and real manifests."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant

VIDEO = "abcdefghijk"


def manifest(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def library(root):
    root.mkdir()
    audio = root / "Artist" / "Album" / "Song.webm"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"synthetic audio")
    album = manifest(root, "Artist/Album/Album.m3u", "./Song.webm\n")
    mix = manifest(root, "Playlists/Mix.m3u8",
                   "#EXTM3U\n#EXTINF:42,Artist - Song\n../Artist/Album/Song.webm\n"
                   "#EXTINF:42,Artist - Song\n../Artist/Album/Song.webm\n")
    return audio, album, mix


def catalogue(existing=0):
    yt = Mock()
    tracks = [{"videoId": VIDEO}] * existing
    playlists = [{"title": "Mix", "playlistId": "PLmix"}] if existing else []
    yt.get_library_playlists.side_effect = lambda **_: list(playlists)
    yt.get_playlist.side_effect = lambda *_, **__: {
        "tracks": list(tracks), "isEditable": True, "privacy": "UNLISTED"}
    yt.search.return_value = [{"videoId": VIDEO, "title": "Song", "artists": [{"name": "Artist"}]}]
    def create(title, description, privacy_status, video_ids):
        playlists.append({"title": title, "playlistId": "PLmix"})
        tracks.extend({"videoId": vid} for vid in video_ids)
        return "PLmix"
    def add(pid, ids, duplicates):
        tracks.extend({"videoId": vid} for vid in ids)
        return {"status": "STATUS_SUCCEEDED"}
    yt.create_playlist.side_effect = create
    yt.add_playlist_items.side_effect = add
    return yt


@pytest.mark.parametrize("command,expected", [
    ("Add all local playlists to YouTube Music", ("all", None)),
    ("Import local playlists", ("all", None)),
    ("Sync my local playlists to yt-music", ("all", None)),
    ('Add local playlist "My Mix" to YouTube Music', ("single", "My Mix")),
    ('Add local playlist "Playlists/My Mix.m3u8" to YT Music', ("single", "Playlists/My Mix.m3u8")),
    ('Import local playlist "/tmp/Mix.m3u" to YouTube Music', None),
    ('Add songs by Muse to my playlist', None),
])
def test_local_playlist_command(assistant, command, expected):
    assert assistant.local_playlist_import_plan(command) == expected


def test_discovery_excludes_generated_album_manifests(assistant, tmp_path):
    root = tmp_path / "Music"
    audio, album, mix = library(root)
    legacy = manifest(root, "Artist/Album/ytmusic-assistant.m3u8", "./Song.webm\n")
    assert assistant.discover_library_playlists(root, ("all", None)) == ([mix], 2)
    assert assistant.discover_library_playlists(root, ("single", "Artist/Album/Album.m3u")) == ([album], 0)
    assert assistant.discover_library_playlists(root, ("single", "mix")) == ([mix], 0)


@pytest.mark.parametrize("existing", [0, 1, 2])
def test_additive_import_preserves_repeats_and_is_rerunnable(assistant, monkeypatch, tmp_path, existing):
    root = tmp_path / "Music"
    audio, album, mix = library(root)
    before = {path: path.read_bytes() for path in (audio, album, mix)}
    monkeypatch.setattr(assistant.shutil, "which", lambda _: None)
    yt = catalogue(existing)
    args = SimpleNamespace(dry_run=False, yes=True)
    confirm = Mock(side_effect=AssertionError("Already confirmed"))
    record = Mock()
    monkeypatch.setattr(assistant, "record_json_result", record)
    assistant.import_library_playlists(yt, ("all", None), args, confirm, root=root)
    result = record.call_args.args[1]
    assert result["added"] == 2 - existing
    assert result["already_present"] == existing
    assert result["album_manifests_skipped"] == 1
    assert result["created"] == int(existing == 0)
    assert result["merged"] == int(existing == 1)
    if existing < 2:
        yt.add_playlist_items.assert_called_once_with("PLmix", [VIDEO] * (2 - existing), duplicates=True)
    else:
        yt.add_playlist_items.assert_not_called()
    if existing:
        yt.create_playlist.assert_not_called()
    else:
        yt.create_playlist.assert_called_once_with("Mix", "", privacy_status="UNLISTED", video_ids=[])
    yt.reset_mock()
    assistant.import_library_playlists(yt, ("all", None), args, confirm, root=root)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    assert all(path.read_bytes() == data for path, data in before.items())


@pytest.mark.parametrize("dry_run", [True, False])
def test_preview_and_decline_never_write(assistant, monkeypatch, tmp_path, dry_run):
    root = tmp_path / "Music"
    library(root)
    monkeypatch.setattr(assistant.shutil, "which", lambda _: None)
    yt = catalogue()
    confirm = Mock(return_value="n")
    assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=dry_run, yes=False),
                                       confirm, root=root)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    assert confirm.call_count == (0 if dry_run else 1)


def test_duplicate_names_block_bulk_import(assistant, tmp_path):
    root = tmp_path / "Music"
    library(root)
    manifest(root, "Other/Mix.m3u", "../Artist/Album/Song.webm\n")
    yt = catalogue()
    with pytest.raises(assistant.AssistantError, match="share a title"):
        assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=False, yes=True),
                                           Mock(), root=root)
    yt.create_playlist.assert_not_called()
    yt.search.assert_not_called()


def test_reader_uses_tags_and_ignores_external_and_missing_paths(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    audio, _, mix = library(root)
    external = tmp_path / "Outside.webm"
    external.write_bytes(b"private")
    mix.write_text("#EXTINF:42,Wrong - Wrong\n" + audio.as_uri() + "\n" +
                   str(external) + "\nmissing.webm\nhttps://example.invalid/audio\n")
    probe = Mock(return_value={"streams": [{"codec_type": "audio"}],
                               "format": {"tags": {"title": "Song", "artist": "Artist", "album": "Album"}}})
    monkeypatch.setattr(assistant, "genre_probe", probe)
    _, tracks = assistant.read_library_playlist(mix, root, "ffprobe")
    assert tracks[0] == ("Song", ["Artist"], "Album")
    assert all(not entry[1] for entry in tracks[1:])
    probe.assert_called_once_with(audio, "ffprobe")


def test_unreadable_playlist_preflight_stops_all_writes(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    library(root)
    manifest(root, "Other.m3u8", "#EXT-X-VERSION:3\n")
    yt = catalogue()
    with pytest.raises(assistant.AssistantError, match="Cannot safely read playlist"):
        assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=False, yes=True),
                                           Mock(), root=root)
    yt.search.assert_not_called()
    yt.create_playlist.assert_not_called()


def test_ambiguous_remote_destination_stops_before_writes(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    library(root)
    monkeypatch.setattr(assistant.shutil, "which", lambda _: None)
    yt = catalogue()
    yt.get_library_playlists.side_effect = None
    yt.get_library_playlists.return_value = [{"title": "Mix", "playlistId": "PL1"},
                                             {"title": "MIX", "playlistId": "PL2"}]
    with pytest.raises(assistant.AssistantError, match="Multiple destination"):
        assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=False, yes=True),
                                           Mock(), root=root)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()


def test_uncertain_write_stops_and_records_incomplete(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    library(root)
    monkeypatch.setattr(assistant.shutil, "which", lambda _: None)
    yt = catalogue()
    yt.add_playlist_items.side_effect = None
    yt.add_playlist_items.return_value = {"status": "ERROR"}
    record = Mock()
    monkeypatch.setattr(assistant, "record_json_result", record)
    with pytest.raises(assistant.AssistantError, match="partially completed"):
        assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=False, yes=True),
                                           Mock(), root=root)
    assert record.call_args.args[1]["incomplete"] is True
    assert record.call_args.args[1]["added"] == 0
    yt.add_playlist_items.assert_called_once()


def test_source_changed_during_confirmation_blocks_writes(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    _, _, mix = library(root)
    monkeypatch.setattr(assistant.shutil, "which", lambda _: None)
    yt = catalogue()
    def approve(_):
        mix.write_text("#EXTM3U\n")
        return "y"
    with pytest.raises(assistant.AssistantError, match="changed after preview"):
        assistant.import_library_playlists(yt, ("all", None), SimpleNamespace(dry_run=False, yes=False),
                                           approve, root=root)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
