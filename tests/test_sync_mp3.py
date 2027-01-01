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
    monkeypatch.setattr(sync_mp3, "mount_record", lambda fd: (123, "ext4"))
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
    assert sync_mp3.DEFAULT_WORKERS == sync_mp3.default_worker_count(1024)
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

    def move(staged, target):
        assert staged.parent == target.parent
        # A global publication lock would prevent this barrier from completing.
        publishing.wait()
        staged.rename(target)
        return ""

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    monkeypatch.setattr(sync_mp3, "publish_staged", move)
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
    source = tmp_path / "source.flac"
    root = tmp_path / "target"
    root.mkdir()
    target = root / "track.mp3"

    def convert(path, output, quality):
        output.write_bytes(b"new")

    real_publish = sync_mp3.publish_staged

    def move(staged, target):
        target.write_bytes(b"existing")
        real_publish(staged, target)

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    monkeypatch.setattr(sync_mp3, "publish_staged", move)
    assert not sync_mp3.transfer(source, target, root, (1, 2), 2)
    assert target.read_bytes() == b"existing"
    assert list(root.iterdir()) == [target]


def test_native_publish_and_no_replace(tmp_path):
    staged = tmp_path / ".ytmusic-sync-track.part"
    target = tmp_path / "Track with spaces ä.mp3"
    staged.write_bytes(b"new")
    sync_mp3.publish_staged(staged, target)
    assert not staged.exists()
    assert target.read_bytes() == b"new"

    staged.write_bytes(b"replacement")
    with pytest.raises(FileExistsError):
        sync_mp3.publish_staged(staged, target)
    assert staged.read_bytes() == b"replacement"
    assert target.read_bytes() == b"new"

    directory = tmp_path / "Directory.mp3"
    directory.mkdir()
    with pytest.raises(FileExistsError):
        sync_mp3.publish_staged(staged, directory)
    assert staged.read_bytes() == b"replacement"
    assert list(directory.iterdir()) == []


def test_native_rename_unsupported_falls_back_to_gio(tmp_path, monkeypatch):
    import ctypes
    import errno

    staged = tmp_path / "staged.part"
    target = tmp_path / "track.mp3"
    calls = []

    def unsupported(*args):
        ctypes.set_errno(errno.EINVAL)
        return -1

    monkeypatch.setattr(sync_mp3, "renameat2_function", lambda: unsupported)
    monkeypatch.setattr(sync_mp3, "gio_move_noreplace",
                        lambda *args: calls.append(args))
    sync_mp3.publish_staged(staged, target)
    assert calls == [(staged, target)]


@pytest.mark.parametrize("code", [13, 5, 17])
def test_native_rename_other_errors_do_not_fall_back(tmp_path, monkeypatch, code):
    import ctypes

    def fail(*args):
        ctypes.set_errno(code)
        return -1

    def unexpected(*args):
        pytest.fail("Unsafe fallback after a real rename error")

    monkeypatch.setattr(sync_mp3, "renameat2_function", lambda: fail)
    monkeypatch.setattr(sync_mp3, "gio_move_noreplace", unexpected)
    with pytest.raises(OSError) as exc:
        sync_mp3.publish_staged(tmp_path / "staged.part", tmp_path / "track.mp3")
    assert exc.value.errno == code


def test_real_libgio_move_and_collision(tmp_path):
    try:
        sync_mp3.gio_library()
    except RuntimeError as error:
        pytest.skip(str(error))
    staged = tmp_path / "staged.part"
    target = tmp_path / "track.mp3"
    staged.write_bytes(b"new")
    # Verify the actual C ABI on a local fixture; production requires SMB.
    with pytest.raises(RuntimeError, match="did not resolve"):
        sync_mp3.gio_move_noreplace(staged, target)
    assert staged.exists() and not target.exists()
    sync_mp3.gio_move_noreplace(staged, target, expected_scheme="file")
    assert not staged.exists() and target.read_bytes() == b"new"
    staged.write_bytes(b"replacement")
    with pytest.raises(FileExistsError):
        sync_mp3.gio_move_noreplace(staged, target, expected_scheme="file")
    assert staged.read_bytes() == b"replacement"
    assert target.read_bytes() == b"new"


def test_mount_record_reads_proc_without_subprocess(tmp_path, monkeypatch):
    import os

    def unexpected(*args, **kwargs):
        pytest.fail("Mount detection must not spawn a subprocess")

    monkeypatch.setattr(sync_mp3.subprocess, "run", unexpected)
    fd = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
    try:
        mount_id, fstype = sync_mp3.mount_record(fd)
    finally:
        os.close(fd)
    assert mount_id > 0 and fstype


def test_mount_identity_includes_mount_id(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_mp3, "mount_record", lambda fd: (123, "cifs"))
    first = sync_mp3.mounted_identity(tmp_path)
    monkeypatch.setattr(sync_mp3, "mount_record", lambda fd: (124, "cifs"))
    second = sync_mp3.mounted_identity(tmp_path)
    assert first[1:] == second[1:]
    assert first != second


def test_publish_error_does_not_leave_staging_or_target(tmp_path, monkeypatch):
    source = tmp_path / "track.flac"
    root = tmp_path / "destination"
    root.mkdir()
    target = root / "track.mp3"

    def convert(path, output, quality):
        output.write_bytes(b"fixture")

    def fail(staged, target):
        raise RuntimeError("native move unavailable")

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    monkeypatch.setattr(sync_mp3, "publish_staged", fail)
    with pytest.raises(RuntimeError, match="native move unavailable"):
        sync_mp3.transfer(source, target, root, (1, 2), 2)
    assert list(root.iterdir()) == []


def test_generic_destination_mount_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_mp3, "mount_record", lambda fd: (123, "ext4"))
    identity = sync_mp3.directory_identity(tmp_path)
    assert identity[0] == 123 and identity[3] == "ext4"
    sync_mp3.require_mount(tmp_path, identity)
    monkeypatch.setattr(sync_mp3, "mount_record", lambda fd: (124, "ext4"))
    with pytest.raises(sync_mp3.MountChanged):
        sync_mp3.require_mount(tmp_path, identity)


def test_generic_copy_local_directory(tmp_path, monkeypatch):
    from types import SimpleNamespace
    source, target = tmp_path / "source", tmp_path / "destination"
    source.mkdir()
    target.mkdir()
    (source / "song.mp3").write_bytes(b"synthetic audio")
    monkeypatch.setattr(sync_mp3, "validate_mp3", lambda path: None)
    monkeypatch.setattr(sync_mp3.shutil, "which", lambda tool: tool)
    args = SimpleNamespace(source=source, destination=target, require_smb=False,
                           workers=1, quality=None, dry_run=True, yes=True)
    assert sync_mp3.run_sync(args) == 0
    assert not list(target.iterdir())
    args.dry_run = False
    assert sync_mp3.run_sync(args) == 0
    assert (target / "song.mp3").read_bytes() == b"synthetic audio"
    (source / "song.mp3").write_bytes(b"changed")
    assert sync_mp3.run_sync(args) == 0
    assert (target / "song.mp3").read_bytes() == b"synthetic audio"


def test_casefold_conflicts_get_stable_distinct_outputs(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    for name in ("Song.flac", "song.webm", "SONG.opus", "Other.mp3"):
        (source / name).write_bytes(name.encode())
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 0 and len(pending) == 4
    outputs = {path.name: target.name for path, target in pending}
    assert len({name.casefold() for name in outputs.values()}) == 4
    assert sum("[case-" in name for name in outputs.values()) == 2
    assert outputs["Other.mp3"] == "Other.mp3"
    assert {path.name: target.name for path, target in sync_mp3.plan(source, root)[0]} == outputs
    for path, target in pending:
        target.write_bytes(path.read_bytes())
    assert sync_mp3.plan(source, root) == ([], 4, [])
    assert {target.name: target.read_bytes() for _, target in pending} == {
        name: source_name.encode() for source_name, name in outputs.items()}


def test_existing_case_variant_is_not_overwritten(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    (source / "Title.flac").write_bytes(b"first")
    (source / "title.webm").write_bytes(b"second")
    existing = root / "title.mp3"
    existing.write_bytes(b"preserved")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 1 and len(pending) == 1
    path, target = pending[0]
    assert path.name == "Title.flac"
    assert "[case-" in target.name
    assert existing.read_bytes() == b"preserved"
    target.write_bytes(b"first")
    assert sync_mp3.plan(source, root) == ([], 2, [])


def test_casefold_directory_alias_and_existing_file(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    (source / "Artist" / "Album").mkdir(parents=True)
    (source / "artist" / "album").mkdir(parents=True)
    (root / "ARTIST" / "ALBUM").mkdir(parents=True)
    (source / "Artist" / "Album" / "Existing.flac").write_bytes(b"source")
    (source / "artist" / "album" / "New.webm").write_bytes(b"new")
    (root / "ARTIST" / "ALBUM" / "EXISTING.MP3").write_bytes(b"preserved")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 1
    assert pending == [(source / "artist" / "album" / "New.webm",
                        root / "ARTIST" / "ALBUM" / "New.mp3")]


def test_extension_case_variants_remain_distinct(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    (source / "Track.MP3").write_bytes(b"one")
    (source / "Track.mp3").write_bytes(b"two")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 0 and len(pending) == 2
    assert len({target.name.casefold() for _, target in pending}) == 2
    assert all("[case-" in target.name for _, target in pending)
    for path, target in pending:
        target.write_bytes(path.read_bytes())
    assert sync_mp3.plan(source, root) == ([], 2, [])


def test_casefold_transfer_rechecks_new_existing_file(tmp_path, monkeypatch):
    source = tmp_path / "song.flac"
    root = tmp_path / "destination"
    root.mkdir()
    target = root / "Song.mp3"
    other_case = root / "SONG.MP3"

    def convert(source, output, quality):
        output.write_bytes(b"new")
        other_case.write_bytes(b"existing")

    monkeypatch.setattr(sync_mp3, "mounted_identity", lambda root: (1, 2))
    monkeypatch.setattr(sync_mp3, "convert", convert)
    assert not sync_mp3.transfer(source, target, root, (1, 2), 2)
    assert other_case.read_bytes() == b"existing"
    assert list(root.iterdir()) == [other_case]


def test_casefold_conflict_reserves_natural_output_names(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    (source / "A.flac").write_bytes(b"one")
    (source / "a.webm").write_bytes(b"two")
    relative = sync_mp3.conflict_relative(sync_mp3.Path("a.mp3"), sync_mp3.Path("a.webm"), set())
    (source / relative).write_bytes(b"third")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 0 and len(pending) == 3
    assert len({target.name.casefold() for _, target in pending}) == 3
    assert any(path.name == relative.name and target.name == relative.name
               for path, target in pending)


def test_ambiguous_casefold_destination_is_preserved(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    (source / "Track.flac").write_bytes(b"audio")
    (root / "TRACK.MP3").write_bytes(b"one")
    (root / "track.mp3").write_bytes(b"two")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not pending and skipped == 0
    assert len(failures) == 1 and "Ambiguous case-insensitive destination" in failures[0]
    assert (root / "TRACK.MP3").read_bytes() == b"one"
    assert (root / "track.mp3").read_bytes() == b"two"


def test_casefold_directory_alias_with_same_filename_is_stable(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    (source / "Artist" / "Album").mkdir(parents=True)
    (source / "artist" / "album").mkdir(parents=True)
    (root / "artist" / "album").mkdir(parents=True)
    first = source / "Artist" / "Album" / "Track.flac"
    second = source / "artist" / "album" / "Track.flac"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 0 and len(pending) == 2
    assert all(target.parent == root / "artist" / "album" for _, target in pending)
    assert all("[case-" in target.name for _, target in pending)
    assert len({target.name.casefold() for _, target in pending}) == 2
    for path, target in pending:
        target.write_bytes(path.read_bytes())
    assert sync_mp3.plan(source, root) == ([], 2, [])
    assert {target.read_bytes() for _, target in pending} == {b"first", b"second"}


def test_exact_destination_spelling_is_not_ambiguous(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    for path in (source / "Abba" / "New.mp3", source / "Song.mp3", root / "Abba" / "x.mp3",
                 root / "ABBA" / "y.mp3", root / "Song.mp3", root / "SONG.mp3"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"audio")
    assert sync_mp3.plan(source, root) == (
        [(source / "Abba" / "New.mp3", root / "Abba" / "New.mp3")], 1, [])


def test_eszett_is_not_a_case_variant_of_ss(tmp_path):
    source, root = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    root.mkdir()
    (source / "Masse.mp3").write_bytes(b"one")
    (root / "Maße.mp3").write_bytes(b"two")
    assert sync_mp3.plan(source, root) == ([(source / "Masse.mp3", root / "Masse.mp3")], 0, [])
    (source / "Maße.mp3").write_bytes(b"two")
    (source / "ÄRGER.mp3").write_bytes(b"three")
    (source / "ärger.flac").write_bytes(b"four")
    pending, skipped, failures = sync_mp3.plan(source, root)
    assert not failures and skipped == 1
    assert len(pending) == 3
    assert sum("[case-" in target.name for _, target in pending) == 1


def test_case_conflicts_copy_both_and_rerun_cleanly(tmp_path, monkeypatch):
    from types import SimpleNamespace
    source, target = tmp_path / "source", tmp_path / "destination"
    source.mkdir()
    target.mkdir()
    (source / "Song.mp3").write_bytes(b"first")
    (source / "SONG.mp3").write_bytes(b"second")
    monkeypatch.setattr(sync_mp3, "validate_mp3", lambda path: None)
    monkeypatch.setattr(sync_mp3.shutil, "which", lambda tool: tool)
    args = SimpleNamespace(source=source, destination=target, require_smb=False,
                           workers=2, quality=None, dry_run=False, yes=True)
    assert sync_mp3.run_sync(args) == 0
    copied = {path.name: path.read_bytes() for path in target.iterdir()}
    assert sorted(copied.values()) == [b"first", b"second"]
    assert len({name.casefold() for name in copied}) == 2
    assert sync_mp3.run_sync(args) == 0
    assert {path.name: path.read_bytes() for path in target.iterdir()} == copied
