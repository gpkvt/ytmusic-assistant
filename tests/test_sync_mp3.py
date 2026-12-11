import shutil
import subprocess

import pytest

import sync_mp3


def test_plan_incremental_and_native_preference(tmp_path):
    source = tmp_path / "source"
    target = tmp_path / "target"
    (source / "Artist" / "Album").mkdir(parents=True)
    (target / "Artist" / "Album").mkdir(parents=True)
    album = source / "Artist" / "Album"
    for name in ("One.webm", "Two.flac", "Two.mp3", "Three.opus", "cover.jpg"):
        (album / name).write_bytes(b"fixture")
    (target / "Artist" / "Album" / "One.mp3").write_bytes(b"existing")
    (album / ".partial.mp3").write_bytes(b"partial")
    (album / "Linked.mp3").symlink_to(album / "Two.mp3")
    pending, skipped, failures = sync_mp3.plan(source, target)
    assert skipped == 1
    assert not failures
    assert {p.name: t.name for p, t in pending} == {
        "Two.mp3": "Two.mp3", "Three.opus": "Three.mp3"}
    assert sorted(p.name for p in (target / "Artist" / "Album").iterdir()) == ["One.mp3"]


def test_plan_rejects_conflict_and_unsafe_destination(tmp_path):
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    for name in ("A.flac", "A.opus", "B.mp3"):
        (source / name).write_bytes(b"audio")
    (target / "B.mp3").touch()
    pending, skipped, failures = sync_mp3.plan(source, target)
    assert not pending and skipped == 0 and len(failures) == 2


def test_local_mount_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_mp3, "command", lambda args: "ext4\n")
    with pytest.raises(RuntimeError, match="not on an SMB"):
        sync_mp3.mounted_identity(tmp_path)


def test_dry_run_does_not_create_destination_files(tmp_path, monkeypatch):
    source = tmp_path / "source"
    target = tmp_path / "target"
    (source / "album").mkdir(parents=True)
    target.mkdir()
    (source / "album" / "Track.webm").write_bytes(b"fixture")
    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    assert sync_mp3.main(["--source", str(source), "--destination", str(target),
                         "--dry-run", "--no-progress"]) == 0
    assert list(target.iterdir()) == []


def test_failed_conversion_leaves_no_target(tmp_path, monkeypatch):
    source = tmp_path / "song.flac"
    source.write_bytes(b"invalid")
    root = tmp_path / "destination"
    root.mkdir()
    target = root / "album" / "song.mp3"
    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))

    def fail(*args):
        raise RuntimeError("conversion failed")

    monkeypatch.setattr(sync_mp3, "convert", fail)
    with pytest.raises(RuntimeError, match="conversion failed"):
        sync_mp3.transfer(source, target, root, (1, 2), 2)
    assert not list(root.iterdir())


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                    reason="FFmpeg tools unavailable")
def test_convert_and_preserve_native_mp3(tmp_path):
    source = tmp_path / "source.wav"
    output = tmp_path / "track.mp3"
    copied = tmp_path / "copy.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=0.1", "-metadata", "title=Test",
                    str(source)], check=True)
    sync_mp3.convert(source, output, 2)
    assert sync_mp3.probe(output)["format"]["tags"]["title"] == "Test"
    sync_mp3.convert(output, copied, 2)
    assert copied.read_bytes() == output.read_bytes()
