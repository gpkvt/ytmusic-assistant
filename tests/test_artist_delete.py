"""Artist deletion is explicit, offline, scoped and recoverable."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import runpy

import pytest
import ytmusic_download as dl


def args(*, dry_run=False, yes=True):
    return SimpleNamespace(dry_run=dry_run, yes=yes)


@pytest.mark.parametrize("command", ["delete all Example Artist songs",
                                   "Delete all songs by Example Artist",
                                   "remove all songs by Example Artist"])
def test_explicit_delete_grammar(command):
    assert dl.delete_artist_request(command) == "Example Artist"
    assert dl.delete_artist_request("delete album Example Artist") is None
    recipe = dl.operation_resume_recipe("artist-delete", args(), artist="Example Artist")
    assert dl.operation_resume_command(recipe) == "Delete all songs by Example Artist"
    with pytest.raises(dl.DownloadError):
        dl.operation_resume_recipe("artist-delete", args())


def test_exact_credit_and_conservative_filesystem_fallback(tmp_path):
    track = tmp_path / "Example Artist" / "Album" / "Song.webm"
    matches = lambda tags: dl.delete_artist_matches(tmp_path, track, tags, "example artist")
    assert matches({"artist": "EXAMPLE Artist"})
    assert matches({"artist": "Other; Example Artist"})
    assert not matches({"artist": "Example Artist Tribute"})
    assert not matches({"artist": "Other", "album_artist": "Example Artist"})
    assert matches({"album": "Album"})
    assert not matches({"album": "Different"})
    assert not dl.delete_artist_matches(tmp_path, tmp_path / "Example Artist" / "Song.webm",
                                        {}, "Example Artist")


@pytest.fixture
def library(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    folder = root / "Example Artist" / "Album"
    folder.mkdir(parents=True)
    first, second = folder / "First.webm", folder / "Second.webm"
    other = root / "Other.webm"
    for path in (first, second, other):
        path.write_bytes(path.name.encode())
    playlist = root / "mix.m3u8"
    playlist.write_bytes(b"#EXTM3U\r\n#EXTINF:42,First\r\nExample Artist/Album/First.webm\r\n"
                         b"# keep this comment\r\nOther.webm\r\nExample Artist/Album/First.webm\r\n")
    tags = lambda path: {"title": path.stem,
                         "artist": "Other Artist" if path == other else "Example Artist"}
    monkeypatch.setattr(dl, "genre_probe", lambda path, _: {
        "format": {"tags": tags(path)}, "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(dl.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(dl.Progress, "enabled", False)
    return root, config, first, second, other, playlist


def test_preview_and_decline_leave_everything_unchanged(library, capsys):
    root, config, first, second, other, playlist = library
    original = playlist.read_bytes()
    confirm = Mock(return_value="n")
    for preview in (True, False):
        assert dl.delete_artist_songs("Example Artist", args(dry_run=preview, yes=False),
                                      confirm, root=root, config=config) == 0
        assert first.exists() and second.exists() and other.exists()
        assert playlist.read_bytes() == original
        assert not config.exists()
        assert not list(root.parent.glob(".ytmusic-deleted-*"))
    assert confirm.call_count == 1
    assert "2 files" in capsys.readouterr().out


def test_quarantine_updates_only_target_entries_and_retains_backups(library):
    root, config, first, second, other, playlist = library
    original = playlist.read_bytes()
    assert dl.delete_artist_songs("Example Artist", args(), root=root, config=config) == 0
    [quarantine] = root.parent.glob(".ytmusic-deleted-*")
    assert not first.exists() and not second.exists() and other.exists()
    for path in (first, second):
        assert (quarantine / "audio" / path.relative_to(root)).read_bytes() == path.name.encode()
    assert (quarantine / "playlists" / playlist.name).read_bytes() == original
    assert playlist.read_bytes() == b"#EXTM3U\r\n# keep this comment\r\nOther.webm\r\n"


def test_linked_playlist_protects_only_affected_song(library):
    root, config, first, second, other, playlist = library
    alias = root / "linked.m3u8"
    alias.hardlink_to(playlist)
    original = playlist.read_bytes()
    assert dl.delete_artist_songs("Example Artist", args(), root=root, config=config) == 0
    assert first.exists() and not second.exists() and other.exists()
    assert playlist.samefile(alias) and playlist.read_bytes() == original


def test_malformed_playlist_blocks_before_any_mutation(library):
    root, config, first, second, other, playlist = library
    (root / "broken.m3u8").write_bytes(b"\xff\x00")
    with pytest.raises(dl.DownloadError, match="Cannot safely inspect playlist"):
        dl.delete_artist_songs("Example Artist", args(), root=root, config=config)
    assert first.exists() and second.exists()
    assert not list(root.parent.glob(".ytmusic-deleted-*"))


def test_confirmation_change_aborts_before_playlist_update(library):
    root, config, first, second, other, playlist = library
    original = playlist.read_bytes()
    def confirm(_):
        first.write_bytes(b"changed")
        return "y"
    assert dl.delete_artist_songs("Example Artist", args(yes=False), confirm,
                                  root=root, config=config) == 1
    assert first.read_bytes() == b"changed" and second.exists()
    assert playlist.read_bytes() == original
    assert not list(root.parent.glob(".ytmusic-deleted-*"))


def test_resume_never_adds_new_artist_files(library, monkeypatch):
    root, config, first, second, other, playlist = library
    recipe = dl.operation_resume_recipe("artist-delete", args(), artist="Example Artist")
    original_move = dl.orphan_move
    moved = []
    def interrupt(*values):
        if moved:
            raise KeyboardInterrupt
        original_move(*values)
        moved.append(values[1])
    with monkeypatch.context() as scoped:
        scoped.setattr(dl, "orphan_move", interrupt)
        with pytest.raises(KeyboardInterrupt):
            dl.run_resumable_operation(config, recipe, args(), lambda:
                dl.delete_artist_songs("Example Artist", args(), root=root, config=config))
    [(_, checkpoint, _)] = dl.find_operation_resumes(config)
    added = first.parent / "New.webm"
    added.write_bytes(b"new")
    assert dl.run_resumable_operation(config, recipe, args(), lambda:
        dl.delete_artist_songs("Example Artist", args(), root=root, config=config), path=checkpoint) == 0
    assert not first.exists() and not second.exists()
    assert added.read_bytes() == b"new" and other.exists()
    assert not dl.find_operation_resumes(config)


def test_dispatch_bypasses_model_and_catalogue(monkeypatch):
    assistant = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))
    delete = Mock(return_value=0)
    monkeypatch.setitem(assistant["execute"].__wrapped__.__globals__, "_delete_artist_songs", delete)
    yt, model = Mock(), Mock()
    assert assistant["execute"](yt, model, "Delete all Example Artist songs", args()) == 0
    delete.assert_called_once()
    assert not yt.mock_calls and not model.mock_calls


def test_delete_local_playlist_only_keeps_audio(library):
    root, config, first, second, other, playlist = library
    original = playlist.read_bytes()
    assert dl.delete_playlist_request('Delete playlist "mix"') == "mix"
    assert dl.delete_local_playlist("mix", args(dry_run=True), root=root, config=config) == 0
    assert playlist.read_bytes() == original
    assert not list(root.parent.glob(".ytmusic-deleted-playlist-*"))
    assert dl.delete_local_playlist("mix", args(), root=root, config=config) == 0
    assert not playlist.exists() and first.exists() and second.exists() and other.exists()
    [quarantine] = root.parent.glob(".ytmusic-deleted-playlist-*")
    assert (quarantine / playlist.name).read_bytes() == original


def test_delete_playlist_rejects_ambiguous_names(library):
    root, config, first, second, other, playlist = library
    duplicate = first.parent / playlist.name
    duplicate.write_bytes(playlist.read_bytes())
    with pytest.raises(dl.DownloadError, match="ambiguous"):
        dl.delete_local_playlist("mix", args(), root=root, config=config)
    assert playlist.exists() and duplicate.exists()
    assert dl.delete_local_playlist(str(duplicate.relative_to(root)), args(), root=root, config=config) == 0
    assert playlist.exists() and not duplicate.exists() and first.exists()


def test_playlist_delete_refuses_linked_or_changed_manifest(library):
    root, config, first, second, other, playlist = library
    alias = root / "alias.m3u8"
    alias.hardlink_to(playlist)
    with pytest.raises(dl.DownloadError, match="linked"):
        dl.delete_local_playlist("mix", args(), root=root, config=config)
    alias.unlink()
    def confirm(_):
        playlist.write_bytes(b"Other.webm\n")
        return "y"
    with pytest.raises(dl.DownloadError, match="changed"):
        dl.delete_local_playlist("mix", args(yes=False), confirm, root=root, config=config)
    assert playlist.exists() and first.exists()
