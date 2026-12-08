"""Offline hardlink deduplication; no real user library or service access."""
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def file(root, name, data=b"identical bytes"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def run(root, dry=False, yes=True, confirm=input):
    dl.hardlink_library(SimpleNamespace(dry_run=dry, yes=yes), confirm, root=root)


def test_preview_cancel_apply_and_repeat(tmp_path, capsys):
    a = file(tmp_path, "Artist/Album/Track.webm")
    b = file(tmp_path, "Playlist/Track.webm")
    m3u = file(tmp_path, "Playlist/Mix.m3u", b"./Track.webm\n")
    original = b.stat().st_ino
    run(tmp_path, dry=True)
    assert b.stat().st_ino == original
    assert "Would hardlink" in capsys.readouterr().out
    run(tmp_path, yes=False, confirm=lambda _: "n")
    assert b.stat().st_ino == original
    run(tmp_path)
    assert a.samefile(b)
    assert a.read_bytes() == b"identical bytes"
    assert m3u.read_bytes() == b"./Track.webm\n"
    run(tmp_path)
    assert a.stat().st_nlink == 2


def test_different_bytes_modes_and_unsafe_paths_are_not_linked(tmp_path):
    a = file(tmp_path, "a.mp3", b"abc")
    b = file(tmp_path, "b.mp3", b"abd")
    c = file(tmp_path, "c.mp3", b"abc")
    c.chmod(0o600 if a.stat().st_mode & 0o777 != 0o600 else 0o644)
    hidden = file(tmp_path, ".staging/hidden.mp3", b"abc")
    partial = file(tmp_path, "d.part", b"abc")
    link = tmp_path / "link.mp3"
    link.symlink_to(a)
    before = [p.lstat().st_ino for p in (a, b, c, hidden, partial, link)]
    run(tmp_path)
    assert [p.lstat().st_ino for p in (a, b, c, hidden, partial, link)] == before


def test_all_regular_file_types_and_existing_links(tmp_path):
    a = file(tmp_path, "A/cover.jpg")
    b = file(tmp_path, "B/cover.jpg")
    c = tmp_path / "C.jpg"
    os.link(b, c)
    run(tmp_path)
    assert a.samefile(b) and b.samefile(c)
    assert a.stat().st_nlink == 3


def test_extended_attributes_preserved(tmp_path):
    a = file(tmp_path, "a")
    b = file(tmp_path, "b")
    try:
        os.setxattr(a, "user.example", b"keep")
    except OSError:
        pytest.skip("Filesystem does not support user xattrs")
    run(tmp_path)
    assert not a.samefile(b)
    assert os.getxattr(a, "user.example") == b"keep"


def test_revalidation_after_confirmation(tmp_path):
    a = file(tmp_path, "a")
    b = file(tmp_path, "b")
    def confirm(_):
        b.write_bytes(b"changed")
        return "yes"
    with pytest.raises(dl.DownloadError, match="incomplete"):
        run(tmp_path, yes=False, confirm=confirm)
    assert not a.samefile(b)
    assert b.read_bytes() == b"changed"


def test_failed_replace_leaves_original(tmp_path, monkeypatch):
    a = file(tmp_path, "a")
    b = file(tmp_path, "b")
    before = b.stat().st_ino
    monkeypatch.setattr(dl.os, "replace", Mock(side_effect=OSError("test")))
    with pytest.raises(dl.DownloadError, match="incomplete"):
        run(tmp_path)
    assert b.stat().st_ino == before
    assert a.stat().st_nlink == 1
    assert set(p.name for p in tmp_path.iterdir()) == {"a", "b"}


@pytest.mark.parametrize("args", [["--hardlink-identical"], ["--hardlink"], ["Hardlink all identical files"]])
def test_cli_without_auth(assistant, monkeypatch, tmp_path, args):
    handler = Mock()
    monkeypatch.setattr(assistant, "_hardlink_library", handler)
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--dry-run", "--auth",
                                    str(tmp_path / "missing.json"), *args])
    assert assistant.main() == 0
    handler.assert_called_once()
