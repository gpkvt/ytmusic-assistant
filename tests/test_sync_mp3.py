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


@pytest.mark.parametrize("workers", [1, 4, 16])
def test_parallel_worker_limit_and_outcomes(tmp_path, monkeypatch, workers):
    import threading

    source = tmp_path / "source"
    root = tmp_path / "target"
    pending = [(source / f"{i}.flac", root / f"{i}.mp3")
               for i in range(workers * 2)]
    lock = threading.Lock()
    barrier = threading.Barrier(workers, timeout=10)
    running = peak = 0

    def fake_transfer(path, target, root, identity, quality, stop, progress):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        try:
            if int(path.stem) < workers:
                barrier.wait()
            if int(path.stem) == 0:
                raise RuntimeError("conversion failed")
            return int(path.stem) != 1
        finally:
            with lock:
                running -= 1

    monkeypatch.setattr(sync_mp3, "transfer", fake_transfer)
    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    progress = sync_mp3.Progress("test", len(pending))
    copied, skipped, failures = sync_mp3.sync_pending(
        pending, source, root, (1, 2), 2, workers, progress)
    assert peak == workers
    assert (copied, skipped) == (len(pending) - 2, 1)
    assert len(failures) == 1 and "conversion failed" in failures[0]
    assert not progress.activities


def test_mount_loss_stops_queuing(tmp_path, monkeypatch):
    source = tmp_path / "source"
    root = tmp_path / "target"
    pending = [(source / f"{i}.flac", root / f"{i}.mp3") for i in range(32)]
    started = []

    def lost(path, *args):
        started.append(path)
        raise sync_mp3.MountChanged("mount lost")

    monkeypatch.setattr(sync_mp3, "transfer", lost)
    progress = sync_mp3.Progress("test", len(pending))
    with pytest.raises(sync_mp3.MountChanged):
        sync_mp3.sync_pending(pending, source, root, (1, 2), 2, 4, progress)
    assert 1 <= len(started) <= 4
    assert not progress.activities


@pytest.mark.parametrize("workers", ["0", "-1", "1025", "invalid"])
def test_worker_cli_bounds(workers):
    with pytest.raises(SystemExit) as exc:
        sync_mp3.main(["--workers", workers])
    assert exc.value.code == 2


def test_cancelled_transfer_does_not_publish(tmp_path, monkeypatch):
    import threading

    source = tmp_path / "source.flac"
    root = tmp_path / "target"
    root.mkdir()
    target = root / "album" / "track.mp3"
    stop = threading.Event()

    def cancel_conversion(source, output, quality):
        output.write_bytes(b"fixture")
        stop.set()

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", cancel_conversion)
    with pytest.raises(sync_mp3.CancelledError):
        sync_mp3.transfer(source, target, root, (1, 2), 2, stop=stop)
    assert not list(root.iterdir())


def test_worker_upper_bound_without_spawning_1024_threads(tmp_path, monkeypatch):
    source = tmp_path / "source"
    root = tmp_path / "target"
    pending = [(source / "track.flac", root / "track.mp3")]
    monkeypatch.setattr(sync_mp3, "transfer", lambda *args: True)
    assert sync_mp3.worker_count("1024") == 1024
    assert sync_mp3.DEFAULT_WORKERS == 4
    assert sync_mp3.sync_pending(
        pending, source, root, (1, 2), 2, 1024,
        sync_mp3.Progress("test", 1)) == (1, 0, [])
    with pytest.raises(ValueError):
        sync_mp3.sync_pending(
            pending, source, root, (1, 2), 2, 1025,
            sync_mp3.Progress("test", 1))


def test_worker_creation_failure_is_actionable(tmp_path, monkeypatch):
    source = tmp_path / "source"
    root = tmp_path / "target"
    pending = [(source / "track.flac", root / "track.mp3")]
    progress = sync_mp3.Progress("test", 1)

    def fail(*args, **kwargs):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(progress, "submit", fail)
    with pytest.raises(RuntimeError, match="retry with fewer workers"):
        sync_mp3.sync_pending(pending, source, root, (1, 2), 2, 1024, progress)
    assert not progress.activities


def test_distinct_tracks_publish_concurrently(tmp_path, monkeypatch):
    import threading
    from pathlib import Path

    source = tmp_path / "source"
    root = tmp_path / "target"
    root.mkdir()
    pending = [(source / f"{i}.flac", root / "Album" / f"{i}.mp3")
               for i in range(4)]
    publishing = threading.Barrier(4, timeout=10)

    def convert(path, output, quality):
        output.write_bytes(path.name.encode())

    def move(args):
        assert args[:3] == ["gio", "move", "--no-clobber"]
        staged, target = map(Path, args[-2:])
        assert staged.parent == target.parent
        # A global publication lock would prevent this barrier from completing.
        publishing.wait()
        staged.rename(target)
        return ""

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    monkeypatch.setattr(sync_mp3, "command", move)
    assert sync_mp3.sync_pending(
        pending, source, root, (1, 2), 2, 4,
        sync_mp3.Progress("test", 4)) == (4, 0, [])
    assert len(list((root / "Album").iterdir())) == 4
    for path, target in pending:
        assert target.read_bytes() == path.name.encode()


def test_parallel_sync_rejects_duplicate_destination(tmp_path):
    source = tmp_path / "source"
    root = tmp_path / "target"
    pending = [(source / "A.flac", root / "A.mp3"),
               (source / "a.opus", root / "a.mp3")]
    with pytest.raises(ValueError, match="Duplicate sync destination"):
        sync_mp3.sync_pending(pending, source, root, (1, 2), 2, 4,
                              sync_mp3.Progress("test", 2))


def test_external_target_appears_at_publication(tmp_path, monkeypatch):
    from pathlib import Path

    source = tmp_path / "source.flac"
    root = tmp_path / "target"
    root.mkdir()
    target = root / "track.mp3"

    def convert(path, output, quality):
        output.write_bytes(b"new")

    def move(args):
        assert args[:3] == ["gio", "move", "--no-clobber"]
        Path(args[-1]).write_bytes(b"existing")
        raise RuntimeError("destination exists")

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    monkeypatch.setattr(sync_mp3, "command", move)
    assert not sync_mp3.transfer(source, target, root, (1, 2), 2)
    assert target.read_bytes() == b"existing"
    assert list(root.iterdir()) == [target]
