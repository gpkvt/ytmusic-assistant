"""Offline local playlist cleanup, preservation and resume regression tests."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import ytmusic_download as dl


def options(preview=False, yes=True):
    return SimpleNamespace(dry_run=preview, yes=yes)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_cleanup_preserves_audio_links_remote_and_playlist_encoding(tmp_path, encoding):
    root = tmp_path / "Music"
    root.mkdir()
    audio = root / "song.webm"
    audio.write_bytes(b"audio")
    hardlink = root / "survivor.webm"
    os.link(audio, hardlink)
    audio.unlink()
    (root / "dangling.webm").symlink_to(root / "absent.webm")
    (root / "outside.webm").symlink_to(tmp_path / "missing.webm")
    manifest = root / "Mix.m3u8"
    source = ("#EXTM3U\r\n#EXTINF:1,Missing\r\nabsent.webm\r\n"
              "#EXTINF:1,Survives\r\nsurvivor.webm\r\n"
              "#EXTINF:1,Dangling\r\ndangling.webm\r\n"
              "survivor.webm\r\nhttps://example.invalid/song\r\n"
              "../outside.webm\r\noutside.webm\r\n# comment\r\n")
    manifest.write_bytes(source.encode(encoding))
    assert dl.cleanup_local_playlists(options(True), root=root) == 0
    assert manifest.read_bytes() == source.encode(encoding)
    assert not list(tmp_path.glob(".ytmusic-playlist-cleanup-*"))
    assert dl.cleanup_local_playlists(options(), root=root) == 0
    expected = source.replace("#EXTINF:1,Missing\r\nabsent.webm\r\n", "").replace(
        "#EXTINF:1,Dangling\r\ndangling.webm\r\n", "")
    assert manifest.read_bytes() == expected.encode(encoding)
    assert hardlink.read_bytes() == b"audio"
    assert (root / "dangling.webm").is_symlink()
    backup = next(tmp_path.glob(".ytmusic-playlist-cleanup-*/playlists/Mix.m3u8"))
    assert backup.read_bytes() == source.encode(encoding)
    assert dl.cleanup_local_playlists(options(), root=root) == 0


def test_restored_audio_after_confirmation_is_retained(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()
    manifest = root / "Mix.m3u"
    manifest.write_text("#EXTM3U\nmissing.webm\n")

    def confirm(_):
        (root / "missing.webm").write_bytes(b"restored")
        return "yes"

    assert dl.cleanup_local_playlists(options(yes=False), confirm, root=root) == 1
    assert manifest.read_text() == "#EXTM3U\nmissing.webm\n"
    assert not list(tmp_path.glob(".ytmusic-playlist-cleanup-*"))


def test_audio_restored_during_publication_is_retained(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    manifest = root / "Mix.m3u"
    manifest.write_text("missing.webm\n")
    publish = dl.backup_and_update_delete_playlist

    def restore_before_publish(root, path, plan, backup, *, before_publish=None):
        def restore():
            (root / "missing.webm").write_bytes(b"restored")
            before_publish()
        publish(root, path, plan, backup, before_publish=restore)

    monkeypatch.setattr(dl, "backup_and_update_delete_playlist", restore_before_publish)
    assert dl.cleanup_local_playlists(options(), root=root) == 1
    assert manifest.read_text() == "missing.webm\n"
    assert (root / "missing.webm").read_bytes() == b"restored"


def test_linked_manifest_and_declined_cleanup_are_retained(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()
    manifest = root / "Mix.m3u"
    manifest.write_text("missing.webm\n")
    os.link(manifest, root / "Alias.m3u")
    independent = root / "Other.m3u"
    independent.write_text("missing.webm\n")
    assert dl.cleanup_local_playlists(options(yes=False), lambda _: "no", root=root) == 0
    assert independent.read_text() == "missing.webm\n"
    assert dl.cleanup_local_playlists(options(), root=root) == 0
    assert independent.read_bytes() == b""
    assert manifest.read_text() == "missing.webm\n"
    assert (root / "Alias.m3u").read_text() == "missing.webm\n"


def test_resume_cannot_add_newly_missing_entries_or_playlists(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    first, second = root / "A.m3u", root / "B.m3u"
    first.write_text("missing.webm\n")
    second.write_text("missing.webm\npresent.webm\n")
    (root / "present.webm").write_bytes(b"audio")

    class Work:
        saved = None

        def get(self, kind, key):
            assert (kind, key) == ("operation-unit", ["playlist-cleanup-plan"])
            return self.saved

        def put(self, kind, key, value):
            assert (kind, key) == ("operation-unit", ["playlist-cleanup-plan"])
            self.saved = value

    work = Work()
    monkeypatch.setattr(dl, "operation_resume_work", lambda: work)
    publish = dl.backup_and_update_delete_playlist

    def fail_second(root, path, plan, backup, **kwargs):
        if path == second:
            raise OSError("test interrupted publication")
        publish(root, path, plan, backup, **kwargs)

    monkeypatch.setattr(dl, "backup_and_update_delete_playlist", fail_second)
    assert dl.cleanup_local_playlists(options(), root=root) == 1
    assert first.read_bytes() == b""
    assert second.read_text() == "missing.webm\npresent.webm\n"
    (root / "present.webm").unlink()
    new = root / "C.m3u"
    new.write_text("missing.webm\n")
    monkeypatch.setattr(dl, "backup_and_update_delete_playlist", publish)
    assert dl.cleanup_local_playlists(options(), root=root) == 0
    assert second.read_text() == "present.webm\n"
    assert new.read_text() == "missing.webm\n"


def test_recognizer_and_resume_recipe():
    assert dl.playlist_cleanup_request("Playlist cleanup")
    assert dl.playlist_cleanup_request("Clean up local playlists")
    assert not dl.playlist_cleanup_request("Delete playlist My Mix")
    recipe = dl.operation_resume_recipe("playlist-cleanup", options())
    assert dl.operation_resume_command(recipe) == "Playlist cleanup"
