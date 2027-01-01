"""Download summary and retry regression tests using only synthetic catalogue data."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl


def options(**kwargs):
    defaults = dict(dry_run=False, yes=True, convert_mp3=False,
                    prefer_m4a=False, playlist_directory=False,
                    overwrite_tags=False, verbose_downloads=False)
    return SimpleNamespace(**(defaults | kwargs))


def test_failure_reason_is_compact_and_does_not_expose_raw_output():
    assert dl.download_failure_reason("HTTP Error 429: token=private", 1) == "rate limited (HTTP 429)"
    assert dl.download_failure_reason("ERROR: unknown secret content", 17) == "yt-dlp exit code 17"


def test_partial_artifacts_are_destination_specific(tmp_path):
    (tmp_path / "Song.webm.part").touch()
    assert dl.partial_download_present(tmp_path, "Song")
    assert not dl.partial_download_present(tmp_path, "Other")
    (tmp_path / "Song.webm.part").unlink()
    (tmp_path / "Song.m4a").touch()
    assert not dl.partial_download_present(tmp_path, "Song")


def test_retry_file_roundtrip(tmp_path):
    args = options(prefer_m4a=True, playlist_directory=True)
    target = {"kind": "album", "id": "MPREb_test", "requested_artist": "Test Artist",
              "track_ids": ["b" * 11], "unresolved": [], "rebuild_manifest": False}
    path = dl.write_retry_file(tmp_path, [target, target], "original", args)
    assert path.stat().st_mode & 0o777 == 0o600
    new_args = options()
    targets, fmt = dl.read_retry_file(path, new_args)
    assert targets == [target]
    assert fmt == "original"
    assert new_args.prefer_m4a and new_args.playlist_directory


def test_invalid_retry_cannot_supply_destination_or_command(tmp_path):
    path = dl.write_retry_file(tmp_path, [{"kind": "song", "id": "a" * 11, "track_ids": ["a" * 11]}], "original", options())
    data = json.loads(path.read_text())
    data["targets"][0]["folder"] = "/etc"
    path.write_text(json.dumps(data))
    with pytest.raises(dl.DownloadError, match="Invalid or unreadable"):
        dl.read_retry_file(path, options())


def test_summary_counts_unique_destinations(tmp_path, capsys):
    row = {"title": "Test Song", "artists": [{"name": "Artist"}]}
    job = dl.DownloadJob(row, tmp_path, "Test Song", status="failed",
                         reason="network timeout", attempts=2, resumed=True)
    (tmp_path / "Test Song.webm.part").touch()
    other = dl.DownloadJob({"title": "Other"}, tmp_path, "Other", status="skipped")
    assert dl.print_download_summary({"one": job, "two": other}, [("Album", "Unavailable")])
    output = capsys.readouterr().out
    assert "0 downloaded | 1 skipped | 1 failed | 0 not completed" in output
    assert "1 with partial data retained | 1 resume candidates | 1 retried" in output
    assert "Test Song" in output and "network timeout" in output
    assert "Unavailable [Album]: unavailable in catalogue" in output


@pytest.fixture
def fake_download(monkeypatch, tmp_path):
    music = tmp_path / "Music" / "Album"
    music.mkdir(parents=True)
    rows = [{"title": "Good", "videoId": "a" * 11},
            {"title": "Bad", "videoId": "b" * 11}]
    target = {"kind": "album", "id": "MPREb_test"}
    monkeypatch.setattr(dl, "download_targets", Mock(return_value=[target]))
    monkeypatch.setattr(dl, "resolve", Mock(return_value=("album", "Album", target["id"], rows, [])))
    monkeypatch.setattr(dl, "music_location", lambda yt, row: (music, row["title"]))
    monkeypatch.setattr(dl, "ensure_ytdlp_current", Mock(return_value="yt-dlp"))
    monkeypatch.setattr(dl, "downloader_js_runtime", Mock(return_value=[]))
    monkeypatch.setattr(dl, "repair_existing_filename", Mock())
    monkeypatch.setattr(dl, "find_audio", lambda folder, filename, fmt, row, **kwargs: (
        folder / (filename + ".webm") if (folder / (filename + ".webm")).exists() else None))
    monkeypatch.setattr(dl, "find_intact_audio", lambda folder, filename, fmt, **kwargs: (
        folder / (filename + ".webm") if (folder / (filename + ".webm")).exists() else None))
    monkeypatch.setattr(dl, "audio_integrity", Mock(return_value=(True, 123)))
    monkeypatch.setattr(dl, "duration_matches", Mock(return_value=True))
    tagger = Mock()
    tagger.failed = 0
    monkeypatch.setattr(dl, "MusicMetadataTagger", Mock(return_value=tagger))
    monkeypatch.setattr(dl, "MusicGenreResolver", Mock())
    monkeypatch.setattr(dl, "write_album_m3u", Mock())
    return music, tmp_path / "config", target


def test_failed_download_then_retry_reuses_existing_files(fake_download, monkeypatch, capsys):
    music, config, target = fake_download
    state = {"fail": True}

    def transfer(cmd, folder, config):
        if cmd[-1].endswith("b" * 11):
            if state["fail"]:
                (folder / "Bad.webm.part").touch()
                return SimpleNamespace(returncode=1, retry_events=2, reason="network timeout")
            (folder / "Bad.webm.part").unlink()
            (folder / "Bad.webm").touch()
        else:
            (folder / "Good.webm").touch()
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    retry = next(config.glob("download-resume-*.json"))
    recipe = json.loads(retry.read_text())
    assert recipe["version"] == 3
    assert recipe["targets"] == [dict(target, track_ids=["b" * 11], unresolved=[], rebuild_manifest=False)]
    assert "a" * 11 not in retry.read_text()
    output = capsys.readouterr().out
    assert "1 downloaded | 0 skipped | 1 failed" in output
    assert "network timeout" in output
    assert "1 with partial data retained" in output
    state["fail"] = False
    dl.download(Mock(), Mock(), f'Download retry file "{retry}"', options(), Mock(), config)
    output = capsys.readouterr().out
    assert "1 downloaded | 0 skipped | 0 failed" in output
    assert "1 other entries for manifest context only" in output
    assert "1 resume candidates" in output
    assert not list(config.glob("download-resume-*.json"))
    assert dl.download_with_auth_fallback.call_count == 3
    assert dl.write_album_m3u.call_args.args[2] == [music / "Good.webm", music / "Bad.webm"]


def test_resume_checkpoint_exists_before_transfer_and_survives_interrupt(fake_download, monkeypatch):
    _, config, target = fake_download
    def interrupt():
        paths = dl.find_resume_files(config)
        assert len(paths) == 1
        data = json.loads(paths[0].read_text())
        assert data["targets"][0]["track_ids"] == ["a" * 11, "b" * 11]
        assert paths[0].stat().st_mode & 0o777 == 0o600
        raise KeyboardInterrupt
    monkeypatch.setattr(dl, "ensure_ytdlp_current", interrupt)
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    assert len(dl.find_resume_files(config)) == 1


def test_resume_before_local_discovery_and_preview(tmp_path, monkeypatch):
    config = tmp_path / "config"
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(dl, "local_album_targets", interrupt)
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Complete all albums",
                    options(select_albums=True, recheck=True), Mock(), config)
    path, = dl.find_resume_files(config)
    args = options()
    targets, fmt = dl.read_retry_file(path, args)
    assert targets == [] and fmt == "original"
    assert args.resume_minimum == 1 and args.resume_canonical
    assert args.select_albums and args.recheck
    before = path.read_bytes()
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), f'Download retry file "{path}"',
                    options(dry_run=True), Mock(), config)
    assert path.read_bytes() == before
    assert dl.find_resume_files(config) == [path]


def test_resume_discovery_ignores_unsafe_and_invalid_files(tmp_path):
    target = {"kind": "song", "id": "a" * 11, "track_ids": ["a" * 11]}
    path = dl.write_resume_checkpoint(tmp_path, [target], "original", options())
    (tmp_path / "download-resume-link.json").symlink_to(path)
    (tmp_path / "download-resume-invalid.json").write_text("null")
    (tmp_path / "download-resume-invalid.json").chmod(0o600)
    assert dl.find_resume_files(tmp_path) == [path]
    path.chmod(0o644)
    assert not dl.find_resume_files(tmp_path)


def test_dry_run_never_writes_retry_file(fake_download, monkeypatch):
    _, config, _ = fake_download
    writer = Mock()
    monkeypatch.setattr(dl, "write_retry_file", writer)
    monkeypatch.setattr(dl, "write_resume_checkpoint", writer)
    dl.download(Mock(), Mock(), "Download album", options(dry_run=True), Mock(), config)
    writer.assert_not_called()
    dl.ensure_ytdlp_current.assert_not_called()
    assert not config.exists()


def test_retry_on_runtime_failure(fake_download, monkeypatch, capsys):
    _, config, target = fake_download
    monkeypatch.setattr(dl, "downloader_js_runtime", Mock(side_effect=dl.DownloadError("missing runtime")))
    with pytest.raises(dl.DownloadError, match="missing runtime"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    output = capsys.readouterr().out
    assert "2 not completed" in output
    assert json.loads(next(config.glob("download-resume-*.json")).read_text())["targets"] == [dict(target, track_ids=["a" * 11, "b" * 11], unresolved=[], rebuild_manifest=True)]


def test_catalogue_unavailable_names_are_retained(fake_download, monkeypatch, capsys):
    _, config, target = fake_download
    dl.resolve.return_value = ("album", "Album", target["id"], [], ["Unavailable song"])
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    assert "Unavailable song [Album]: unavailable in catalogue" in capsys.readouterr().out
    assert next(config.glob("download-resume-*.json")).is_file()


@pytest.mark.parametrize("dedicated, warning", [(False, True), (True, False)])
def test_playlist_layout_warning_in_preview(fake_download, capsys, monkeypatch, tmp_path, dedicated, warning):
    _, config, target = fake_download
    dl.resolve.return_value = ("playlist", "My Mix", target["id"],
                               [{"title": "Good", "videoId": "a" * 11}], [])
    monkeypatch.setattr(dl, "playlist_directory", lambda title: tmp_path / title)
    dl.download(Mock(), Mock(), "Download my playlist",
                options(dry_run=True, playlist_directory=dedicated), Mock(), config)
    output = capsys.readouterr().out
    assert ("Warning: playlist tracks will be stored by artist/album" in output) is warning
    if warning:
        assert "--playlist-directory" in output
    dl.ensure_ytdlp_current.assert_not_called()


def test_playlist_layout_warning_precedes_confirmation(fake_download, capsys):
    _, config, target = fake_download
    dl.resolve.return_value = ("playlist", "My Mix", target["id"],
                               [{"title": "Good", "videoId": "a" * 11}], [])
    def decline(prompt):
        assert "Use --playlist-directory" in capsys.readouterr().out
        return "n"
    dl.download(Mock(), Mock(), "Download my playlist", options(yes=False), decline, config)
    dl.ensure_ytdlp_current.assert_not_called()


def test_playlist_layout_warning_with_yes(fake_download, capsys, monkeypatch):
    _, config, target = fake_download
    dl.resolve.return_value = ("playlist", "My Mix", target["id"],
                               [{"title": "Good", "videoId": "a" * 11}], [])
    def check_before_transfer():
        assert "Use --playlist-directory" in capsys.readouterr().out
        raise dl.DownloadError("stop before transfer")
    monkeypatch.setattr(dl, "ensure_ytdlp_current", check_before_transfer)
    with pytest.raises(dl.DownloadError, match="stop before transfer"):
        dl.download(Mock(), Mock(), "Download my playlist", options(yes=True), Mock(), config)


def test_targeted_retry_never_downloads_unlisted_track(fake_download, monkeypatch, capsys):
    music, config, target = fake_download
    retry = dl.write_retry_file(config, [dict(target, track_ids=["b" * 11])], "original", options())
    def transfer(cmd, folder, config):
        assert cmd[-1].endswith("b" * 11)
        (folder / "Bad.webm").touch()
        return SimpleNamespace(returncode=0, retry_events=0)
    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), f'Download retry file "{retry}"', options(), Mock(), config)
    dl.download_with_auth_fallback.assert_called_once()
    dl.write_album_m3u.assert_not_called()
    dl.MusicMetadataTagger.return_value.apply.assert_called_once()
    assert "Manifest retained" in capsys.readouterr().out
    recipes = list(config.glob("download-resume-*.json"))
    assert json.loads(recipes[0].read_text())["targets"] == [
        dict(target, track_ids=[], unresolved=[], rebuild_manifest=True)]


def test_retry_unavailable_keeps_only_original_scope():
    target = {"track_ids": ["b" * 11, "c" * 11], "unresolved": ["Unknown"]}
    rows = [{"videoId": "a" * 11}]
    unavailable = [{"title": "Bad", "videoId": "b" * 11},
                   {"title": "New", "videoId": "d" * 11}]
    result = dl.retry_unavailable(target, rows, unavailable)
    assert [dl.unavailable_id(entry) for entry in result] == ["b" * 11, "c" * 11, None]
    assert dl.unavailable_title(result[-1]) == "Unknown"


def test_legacy_retry_file_is_still_readable(tmp_path, capsys):
    path = tmp_path / "legacy.json"
    target = {"kind": "album", "id": "MPREb_test"}
    path.write_text(json.dumps({"version": 1, "format": "original", "targets": [target],
                                "options": {flag: False for flag in dl.RETRY_FLAGS}}))
    targets, fmt = dl.read_retry_file(path, options())
    assert targets == [target]
    assert fmt == "original"
    assert "Legacy retry file" in capsys.readouterr().err


def test_pending_tracks_are_counted_not_printed(tmp_path, capsys, monkeypatch):
    captured = Mock()
    monkeypatch.setattr(dl, "record_json_result", captured)
    jobs = {str(i): dl.DownloadJob({"title": f"Pending song {i}"}, tmp_path, str(i),
                                  status="pending", reason="deferred by download throttle")
            for i in range(50)}
    jobs["failed"] = dl.DownloadJob({"title": "Failed song"}, tmp_path, "failed",
                                    status="failed", reason="network timeout")
    assert dl.print_download_summary(jobs, [], interrupted=True)
    output = capsys.readouterr().out
    assert "50 not completed" in output and "Pending song" not in output
    assert "Failed song" in output
    summary = captured.call_args.args[1]
    assert summary["files"]["pending"] == 50 and len(summary["issues"]) == 1


def test_restriction_stops_subprocess_without_authentication(tmp_path, monkeypatch):
    gate = dl.DownloadThrottle()
    monkeypatch.setattr(dl._download_worker, "throttle", gate, raising=False)
    monkeypatch.setattr(dl, "VERBOSE_DOWNLOADS", False)
    process = Mock()
    process.__enter__ = Mock(return_value=process)
    process.__exit__ = Mock(return_value=False)
    process.stdout = iter(["WARNING: [youtube] HTTP Error 429: Too Many Requests\n",
                           "ERROR: Sign in to confirm your age\n"])
    process.wait.return_value = -15
    spawn = Mock(return_value=process)
    auth = Mock()
    monkeypatch.setattr(dl.subprocess, "Popen", spawn)
    monkeypatch.setattr(dl, "downloader_authentication", auth)
    result = dl.download_with_auth_fallback(["yt-dlp"], tmp_path, tmp_path)
    assert result.returncode and result.reason == "rate limited (HTTP 429)"
    assert gate.rate_limits == 1 and gate.limit == 1 and not gate.stopped
    assert gate.cooldown > dl.time.monotonic() and gate.active == 0
    process.terminate.assert_called_once()
    spawn.assert_called_once()
    auth.assert_not_called()


def test_bot_challenge_stops_queue(tmp_path, monkeypatch):
    gate = dl.DownloadThrottle()
    monkeypatch.setattr(dl._download_worker, "throttle", gate, raising=False)
    process = Mock()
    process.__enter__ = Mock(return_value=process)
    process.__exit__ = Mock(return_value=False)
    process.stdout = iter(["ERROR: [youtube] Sign in to confirm you’re not a bot.\n"])
    process.wait.return_value = -15
    monkeypatch.setattr(dl.subprocess, "Popen", Mock(return_value=process))
    auth = Mock()
    monkeypatch.setattr(dl, "downloader_authentication", auth)
    result = dl.download_with_auth_fallback(["yt-dlp"], tmp_path, tmp_path)
    assert result.reason == "bot verification required" and gate.stopped
    assert gate.restriction_details()["stop_reason"] == "bot verification required"
    assert not gate.acquire()
    auth.assert_not_called()


def test_throttle_cooldown_and_single_worker(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(dl, "DOWNLOAD_COOLDOWN", 0.02)
    monkeypatch.setattr(dl, "DOWNLOAD_START_SPACING", 0)
    gate = dl.DownloadThrottle()
    assert gate.acquire()
    gate.limited()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(gate.acquire)
        try:
            assert gate.limit == 1 and not future.done()
            gate.release()
            assert future.result(timeout=2)
            assert dl.time.monotonic() >= gate.cooldown
            gate.release()
            gate.limited()
            assert gate.stopped and not gate.acquire()
        finally:
            gate.stop()


def test_throttle_restriction_details(monkeypatch):
    monkeypatch.setattr(dl.time, "monotonic", lambda: 10.0)
    gate = dl.DownloadThrottle()
    gate.limited()
    assert gate.restriction_details()["stop_reason"] == "HTTP 429 cooldown still active"
    assert gate.restriction_details()["cooldown_remaining_seconds"] == dl.DOWNLOAD_COOLDOWN
    gate.limited()
    gate.stop()
    assert gate.restriction_details()["stop_reason"] == "repeated HTTP 429 rate limiting"
    assert gate.restriction_details()["rate_limits"] == 2


def test_saved_download_cooldown_survives_restart(tmp_path, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(dl.time, "time", lambda: now[0])
    gate = dl.DownloadThrottle(tmp_path)
    assert gate.stop("bot verification required")
    assert not gate.stop("bot verification required")
    resumed = dl.DownloadThrottle(tmp_path)
    assert resumed.stopped and not resumed.acquire()
    assert resumed.restriction_details()["stop_reason"] == "saved bot verification required cooldown active"
    assert 0 < resumed.restriction_details()["cooldown_remaining_seconds"] <= dl.DOWNLOAD_BOT_COOLDOWN
    now[0] += dl.DOWNLOAD_BOT_COOLDOWN + 1
    assert not dl.DownloadThrottle(tmp_path).stopped


def test_restriction_parser():
    assert dl.download_restriction("[download] Got error: HTTP Error 429: Too Many Requests") == "rate limited (HTTP 429)"
    assert dl.download_restriction("WARNING: [youtube] HTTP 429") == "rate limited (HTTP 429)"
    assert dl.download_restriction("[youtube] Downloading Too Many Requests") is None
    assert not dl.show_download_output("ERROR: Interrupted by user")


def test_stopped_queue_keeps_unfinished_tracks_in_retry(fake_download, monkeypatch, capsys):
    _, config, target = fake_download
    rows = [{"title": f"Track {i}", "videoId": str(i).zfill(11)} for i in range(12)]
    dl.resolve.return_value = ("album", "Album", target["id"], rows, [])
    def restricted(cmd, folder, config):
        dl._download_worker.throttle.stop("bot verification required")
        return SimpleNamespace(returncode=1, retry_events=0, reason="bot verification required")
    fetch = Mock(side_effect=restricted)
    monkeypatch.setattr(dl, "download_with_auth_fallback", fetch)
    record = Mock()
    monkeypatch.setattr(dl, "record_json_result", record)
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    report = next(call.args[1] for call in record.call_args_list if call.args[0] == "download_throttle")
    assert report["stop_reason"] == "bot verification required"
    assert 0 < report["cooldown_remaining_seconds"] <= dl.DOWNLOAD_BOT_COOLDOWN
    assert report["deferred_tracks"] == 12
    assert report["deferred_manifests"] == 1
    assert 1 <= fetch.call_count <= dl.DOWNLOAD_WORKERS
    output = capsys.readouterr().out
    assert "12 not completed" in output and "Track 11 [Album]" not in output
    assert "Download queue deferred: bot verification required" in output
    assert "Continuing local collection processing" in output
    assert "Run stopped before all processing completed" not in output
    assert json.loads(next(config.glob("download-resume-*.json")).read_text())["targets"] == [
        dict(target, track_ids=[row["videoId"] for row in rows], unresolved=[], rebuild_manifest=True)]
    dl.write_album_m3u.assert_not_called()
    dl.MusicMetadataTagger.assert_not_called()


def test_restricted_resume_skips_deferred_manifest_context(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    target = dict(target, track_ids=[bad["videoId"]], unresolved=[], rebuild_manifest=True)
    (music / "Good.webm").write_bytes(b"synthetic audio")
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False),
                              "album", "Album", target["id"],
                              [(good, music, "Good"), (bad, music, "Bad")], [])
        dl.resume_save_checked(work, bad, music, "Bad", "original", None)
        work.put("phase", "current", {"name": "Downloading tracks"})
    dl.DownloadThrottle(config).stop("bot verification required")
    dl.resolve.side_effect = AssertionError("saved plan must not be resolved again")
    probe = Mock(side_effect=AssertionError("deferred manifest does not need context probes"))
    monkeypatch.setattr(dl, "find_audio", probe)
    monkeypatch.setattr(dl, "find_intact_audio", probe)
    fetch = Mock(side_effect=AssertionError("saved cooldown blocks transfers"))
    monkeypatch.setattr(dl, "download_with_auth_fallback", fetch)
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    probe.assert_not_called()
    fetch.assert_not_called()
    dl.ensure_ytdlp_current.assert_not_called()
    dl.write_album_m3u.assert_not_called()
    dl.MusicMetadataTagger.assert_not_called()
    assert json.loads(recipe.read_text())["targets"][0]["track_ids"] == [bad["videoId"]]


def test_tagged_audio_replacement_retires_only_unlinked_inode(tmp_path):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    config.mkdir()
    with dl.AudioTagCache(root=root, config=config) as cache:
        for keep_alias in (False, True):
            path = root / ("shared.webm" if keep_alias else "single.webm")
            path.write_bytes(b"old audio")
            stamp = cache.stamp(path)
            cache.tags(path, lambda: {"title": "Original"})
            if keep_alias:
                alias = root / "alias.webm"
                alias.hardlink_to(path)
            temporary = root / ".replacement.webm"
            temporary.write_bytes(b"new audio")
            cache.replace_tagged_audio(temporary, path)
            cache.tags(path, lambda: {"title": "New"})
            old = cache.db.execute(
                "SELECT title FROM audio_tags WHERE root=? AND device=? AND inode=?",
                (str(root), *stamp[:2])).fetchone()
            assert bool(old) == keep_alias
        assert cache.db.execute("SELECT COUNT(*) FROM audio_tags").fetchone()[0] == 3


def test_download_populates_actual_tag_cache_before_network_tagging(fake_download, monkeypatch, tmp_path):
    import sqlite3
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    (music / "Good.webm").write_bytes(b"existing audio")
    original_which = dl.shutil.which
    monkeypatch.setattr(dl.shutil, "which", lambda name: "ffprobe" if name == "ffprobe" else original_which(name))
    monkeypatch.setattr(dl, "genre_probe", lambda path, ffprobe: {
        "streams": [{"codec_type": "audio"}],
        "format": {"tags": {"title": path.stem, "artist": "Embedded artist"}}})

    def transfer(cmd, folder, config):
        (folder / "Bad.webm").write_bytes(b"downloaded audio")
        dl._download_worker.throttle.limited()
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    dl.MusicMetadataTagger.assert_not_called()
    with sqlite3.connect(config / "audio-tags.sqlite3") as db:
        assert db.execute("SELECT title, artist FROM audio_tags ORDER BY title").fetchall() == [
            ("Bad", "Embedded artist"), ("Good", "Embedded artist")]


def test_restricted_run_finishes_local_manifest_and_retains_metadata(fake_download, monkeypatch, capsys):
    music, config, target = fake_download
    (music / "Good.webm").write_bytes(b"synthetic audio")

    def transfer(cmd, folder, config):
        (folder / "Bad.webm").write_bytes(b"synthetic audio")
        dl._download_worker.throttle.limited()
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    record = Mock()
    monkeypatch.setattr(dl, "record_json_result", record)
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    dl.MusicMetadataTagger.assert_not_called()
    dl.write_album_m3u.assert_called_once()
    assert dl.write_album_m3u.call_args.args[2] == [music / "Good.webm", music / "Bad.webm"]
    report = next(call.args[1] for call in record.call_args_list if call.args[0] == "download_throttle")
    assert report["stop_reason"] == "HTTP 429 cooldown still active"
    assert report["deferred_tracks"] == 0 and report["deferred_processing_entries"] == 2
    recipe = json.loads(next(config.glob("download-resume-*.json")).read_text())
    assert recipe["targets"][0]["track_ids"] == ["a" * 11, "b" * 11]
    assert recipe["targets"][0]["rebuild_manifest"] is False
    assert "Track processing deferred: 2 entries" in capsys.readouterr().out


def test_resume_checkpoint_write_failure_stops_before_audio_changes(fake_download, monkeypatch):
    _, config, _ = fake_download
    monkeypatch.setattr(dl, "write_resume_checkpoint", Mock(side_effect=OSError("disk full")))
    with pytest.raises(dl.DownloadError, match="without a valid resume checkpoint"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    dl.ensure_ytdlp_current.assert_not_called()
    dl.repair_existing_filename.assert_not_called()


def test_resumed_discovery_saves_selection_in_same_file_before_resolution(fake_download, monkeypatch):
    _, config, target = fake_download
    path = dl.write_resume_checkpoint(config, [], "original", options(), minimum=1)
    monkeypatch.setattr(dl, "local_album_targets", Mock(return_value=[target]))
    def interrupted(*args, **kwargs):
        assert dl.find_resume_files(config) == [path]
        assert json.loads(path.read_text())["targets"] == [target]
        raise KeyboardInterrupt
    monkeypatch.setattr(dl, "resolve", interrupted)
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), f'Download retry file "{path}"', options(), Mock(), config)
    assert dl.find_resume_files(config) == [path]


def test_declined_resume_retains_checkpoint(fake_download):
    _, config, target = fake_download
    path = dl.write_resume_checkpoint(config, [target], "original", options())
    before = path.read_bytes()
    dl.download(Mock(), Mock(), f'Download retry file "{path}"',
                options(yes=False), Mock(return_value="n"), config)
    assert path.read_bytes() == before
    assert dl.find_resume_files(config) == [path]
    dl.ensure_ytdlp_current.assert_not_called()


def test_invalid_checkpoint_update_preserves_previous_recipe(tmp_path):
    target = {"kind": "song", "id": "a" * 11}
    path = dl.write_resume_checkpoint(tmp_path, [target], "original", options())
    before = path.read_bytes()
    with pytest.raises(OSError, match="Invalid resume checkpoint recipe"):
        dl.write_resume_checkpoint(tmp_path, [{"kind": "song", "id": "invalid"}],
                                   "original", options(), path=path)
    assert path.read_bytes() == before
    assert dl.find_resume_files(tmp_path) == [path]



@pytest.mark.parametrize("targeted_retry", [False, True])
def test_bad_catalogue_target_does_not_abort_remaining_downloads(fake_download, monkeypatch, capsys, targeted_retry):
    music, config, good = fake_download
    bad = {"kind": "album", "id": "MPREb_bad"}
    if targeted_retry:
        bad.update(track_ids=["c" * 11], unresolved=["Unavailable"], rebuild_manifest=True)
        good = dict(good, track_ids=["a" * 11, "b" * 11])
    targets = [bad, good]
    monkeypatch.setattr(dl, "download_targets", Mock(return_value=targets))
    rows = [{"title": "Good", "videoId": "a" * 11},
            {"title": "Bad", "videoId": "b" * 11}]
    class Catalogue:
        def get_album(self, ident):
            raise KeyError("private response data")
    yt = Catalogue()

    def resolve(client, target, args, confirm):
        if target["id"] == bad["id"]:
            dl.api(client.get_album, target["id"])
        return "album", "Album", target["id"], rows, []

    monkeypatch.setattr(dl, "resolve", resolve)
    for row in rows:
        (music / (row["title"] + ".webm")).touch()
    fetch = Mock(side_effect=AssertionError("Existing audio must not be downloaded"))
    monkeypatch.setattr(dl, "download_with_auth_fallback", fetch)
    command = "Download albums"
    if targeted_retry:
        path = dl.write_resume_checkpoint(config, targets, "original", options())
        command = f'Download retry file "{path}"'
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(yt, Mock(), command, options(), Mock(), config)
    path, = dl.find_resume_files(config)
    expected = bad if not targeted_retry else dict(bad)
    assert json.loads(path.read_text())["targets"] == [expected]
    output = capsys.readouterr().out
    assert "Deferred album MPREb_bad" in output and "KeyError" in output
    assert "private response data" not in output
    assert "2 skipped" in output
    dl.write_album_m3u.assert_called_once()
    fetch.assert_not_called()


def test_all_target_resolutions_fail_without_audio_changes(fake_download, monkeypatch):
    _, config, target = fake_download
    monkeypatch.setattr(dl, "resolve", Mock(side_effect=dl.DownloadError("Catalogue request failed (KeyError)")))
    with pytest.raises(dl.DownloadError, match="No targets could be resolved"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    path, = dl.find_resume_files(config)
    assert json.loads(path.read_text())["targets"] == [target]
    dl.ensure_ytdlp_current.assert_not_called()
    dl.repair_existing_filename.assert_not_called()


def test_resolution_failure_dry_run_does_not_change_checkpoint(fake_download, monkeypatch):
    _, config, target = fake_download
    path = dl.write_resume_checkpoint(config, [target], "original", options())
    before = path.read_bytes()
    monkeypatch.setattr(dl, "resolve", Mock(side_effect=dl.DownloadError("Catalogue request failed (KeyError)")))
    with pytest.raises(dl.DownloadError, match="No targets could be resolved"):
        dl.download(Mock(), Mock(), f'Download retry file "{path}"',
                    options(dry_run=True), Mock(), config)
    assert path.read_bytes() == before
    dl.ensure_ytdlp_current.assert_not_called()



def test_resume_work_journal_survives_torn_tail_and_excludes_concurrent_writer(tmp_path):
    recipe = dl.write_resume_checkpoint(tmp_path, [{"kind": "song", "id": "a" * 11}],
                                        "original", options())
    with dl.ResumeWork(recipe) as work:
        work.put("phase", "current", {"name": "Resolving targets"})
        journal = work.path
        assert journal.stat().st_mode & 0o777 == 0o600
        with pytest.raises(dl.ResumeWorkError, match="invalid, busy or inaccessible"):
            with dl.ResumeWork(recipe):
                pytest.fail("A concurrent resume must not acquire the journal")
    before = journal.read_bytes()
    with journal.open("ab") as stream:
        stream.write(b'[1,"phase"')
    with dl.ResumeWork(recipe) as work:
        assert work.get("phase", "current") == {"name": "Resolving targets"}
        assert journal.read_bytes() == before
    dl.remove_resume_file(recipe, tmp_path, dl.resume_file_identity(recipe, tmp_path))
    assert not recipe.exists() and not journal.exists()


def test_resume_journal_rejects_symlink_and_corrupt_complete_record(tmp_path):
    recipe = dl.write_resume_checkpoint(tmp_path, [{"kind": "song", "id": "a" * 11}],
                                        "original", options())
    journal = dl.resume_work_path(recipe)
    original = tmp_path / "unrelated"
    original.write_bytes(b"untouched")
    journal.symlink_to(original)
    with pytest.raises(dl.ResumeWorkError):
        with dl.ResumeWork(recipe):
            pass
    assert original.read_bytes() == b"untouched"
    journal.unlink()
    journal.write_bytes(b'not JSON\n')
    journal.chmod(0o600)
    with pytest.raises(dl.ResumeWorkError):
        with dl.ResumeWork(recipe):
            pass
    assert journal.read_bytes() == b'not JSON\n'
    assert recipe.exists()


def test_resume_reuses_completed_target_plan_without_catalogue_request(fake_download, monkeypatch, tmp_path, capsys):
    music, config, first = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    second = {"kind": "album", "id": "MPREb_second"}
    monkeypatch.setattr(dl, "download_targets", Mock(return_value=[first, second]))
    good = {"title": "Good", "videoId": "a" * 11, "artists": [{"name": "Artist"}],
            "secret": "must not be serialized"}
    other = {"title": "Bad", "videoId": "b" * 11}
    dl.resolve.side_effect = [
        ("album", "Album", first["id"], [good], []),
        KeyboardInterrupt(),
    ]
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    recipe, = dl.find_resume_files(config)
    journal = dl.resume_work_path(recipe)
    assert b"must not be serialized" not in journal.read_bytes()
    assert json.loads(recipe.read_text())["targets"] == [first, second]
    for row in (good, other):
        (music / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
    def resolve_only_second(yt, target, args, confirm):
        assert target["id"] == second["id"]
        return "album", "Second", second["id"], [other], []
    dl.resolve.reset_mock()
    dl.resolve.side_effect = resolve_only_second
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    assert dl.resolve.call_count == 1
    assert "restored 1/2 saved plans" in capsys.readouterr().err
    assert not recipe.exists() and not journal.exists()


def test_resume_journal_plan_preserves_track_only_scope_and_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    folder = tmp_path / "Music" / "Artist" / "Album"
    folder.mkdir(parents=True)
    target = {"kind": "album", "id": "MPREb_album"}
    rows = [{"title": "A", "videoId": "a" * 11}, {"title": "B", "videoId": "b" * 11}]
    recipe = dl.write_resume_checkpoint(tmp_path, [target], "original", options())
    key = dl.resume_plan_key(target, False, False)
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, key, "album", "Album", target["id"],
                              [(row, folder, row["title"]) for row in rows], [])
        narrow = dict(target, track_ids=["b" * 11], rebuild_manifest=True)
        plan = dl.restore_resolved_plan(work, key, narrow)
        assert [row["videoId"] for row, _, _ in plan[2]] == ["a" * 11, "b" * 11]
        assert plan[4]["track_ids"] == ["b" * 11]
        data = work.get("resolved-target", key)
        data = dict(data, entries=[[rows[0], ["..", "outside"], "A"]])
        work.put("resolved-target", key, data)
        assert dl.restore_resolved_plan(work, key, target) is None


def test_processed_journal_skips_only_fresh_validated_destination(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    rows = [{"title": "Good", "videoId": "a" * 11}, {"title": "Bad", "videoId": "b" * 11}]
    for row in rows:
        (music / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        key = dl.resume_processed_key(target, rows[0], music, "Good", False, False)
        audio = music / "Good.webm"
        dl.save_processed_audio(work, key, music, audio)
        assert dl.saved_processed_audio(work, key, music, audio)
        assert not dl.saved_processed_audio(work, key, music, music / "Bad.webm")
        plan_key = dl.resume_plan_key(target, False, False)
        dl.save_resolved_plan(work, plan_key, "album", "Album", target["id"],
                              [(row, music, row["title"]) for row in rows], [])
    # Simulate a hard stop after the first track's journal record but before
    # the ordinary pending-ID recipe was narrowed.
    dl.resolve.side_effect = AssertionError("saved plan must not be fetched again")
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    applied = dl.MusicMetadataTagger.return_value.apply.call_args_list
    assert len(applied) == 1 and applied[0].args[1]["videoId"] == "b" * 11
    assert not recipe.exists()


def test_dry_run_does_not_open_or_change_work_journal(fake_download, monkeypatch):
    _, config, target = fake_download
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        work.put("phase", "current", {"name": "Checking tracks"})
    journal = dl.resume_work_path(recipe)
    before = journal.read_bytes()
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(dry_run=True), Mock(), config)
    assert journal.read_bytes() == before



def test_resume_skips_completed_resolution_check_and_transfer_phases(fake_download, monkeypatch, tmp_path, capsys):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    rows = [{"title": "Good", "videoId": "a" * 11}, {"title": "Bad", "videoId": "b" * 11}]
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        work.put("phase", "plan", ["Selecting targets", "Resolving targets", "Checking tracks",
                                  "Downloading tracks", "Processing audio"])
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False),
                              "album", "Album", target["id"],
                              [(row, music, row["title"]) for row in rows], [])
        for row in rows:
            audio = music / (row["title"] + ".webm")
            audio.write_bytes(b"synthetic audio")
            dl.resume_save_checked(work, row, music, row["title"], "original", audio)
        work.put("phase", "current", {"name": "Processing audio"})
    dl.resolve.side_effect = AssertionError("completed catalogue phase must not run")
    monkeypatch.setattr(dl, "find_audio", Mock(side_effect=AssertionError("completed check phase must not run")))
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    dl.ensure_ytdlp_current.assert_not_called()
    dl.find_audio.assert_not_called()
    dl.resolve.assert_not_called()
    assert dl.MusicMetadataTagger.return_value.apply.call_count == 2
    output = capsys.readouterr().err
    for phase in ("Selecting targets", "Resolving targets", "Checking tracks", "Downloading tracks"):
        assert f"skipping completed phase — {phase}" in output
    assert not recipe.exists()


def test_saved_queue_decision_rechecks_destination_before_transfer(fake_download, monkeypatch, tmp_path, capsys):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    row = {"title": "Good", "videoId": "a" * 11}
    audio = music / "Good.webm"
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False), "album",
                              "Album", target["id"], [(row, music, "Good")], [])
        dl.resume_save_checked(work, row, music, "Good", "original", None)
        assert dl.resume_checked_audio(work, row, music, "Good", "original") is False
    # The file appeared after the saved negative check. The transfer worker
    # must still inspect it and avoid any network transfer.
    audio.write_bytes(b"synthetic audio")
    finder = Mock(return_value=audio)
    monkeypatch.setattr(dl, "find_audio", finder)
    downloader = Mock(side_effect=AssertionError("existing file must not be downloaded"))
    monkeypatch.setattr(dl, "download_with_auth_fallback", downloader)
    dl.resolve.side_effect = AssertionError("completed resolution must not run")
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    finder.assert_called_once()
    downloader.assert_not_called()
    assert "skipping completed phase — Checking tracks" in capsys.readouterr().err
    assert not recipe.exists()


def test_saved_check_invalidates_modified_audio(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    row = {"title": "Good", "videoId": "a" * 11}
    audio = music / "Good.webm"
    audio.write_bytes(b"synthetic audio")
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.resume_save_checked(work, row, music, "Good", "original", audio)
        assert dl.resume_checked_audio(work, row, music, "Good", "original") == audio
        audio.write_bytes(b"changed audio size")
        assert dl.resume_checked_audio(work, row, music, "Good", "original") is None


def test_unavailable_saved_target_is_resolved_again(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    row = {"title": "Good", "videoId": "a" * 11}
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    key = dl.resume_plan_key(target, False, False)
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, key, "album", "Album", target["id"],
                              [(row, music, "Good")], [{"title": "Unavailable", "videoId": "b" * 11}])
        assert dl.restore_resolved_plan(work, key, target) is None
        assert dl.restore_resolved_plan(work, key, dict(target, track_ids=["b" * 11])) is None
        assert dl.restore_resolved_plan(work, key, dict(target, track_ids=["a" * 11])) is not None


def test_resume_transfer_prioritizes_saved_work_and_retains_unresolved_targets(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    missing = {"kind": "album", "id": "MPREb_missing", "track_ids": ["c" * 11],
               "unresolved": [], "rebuild_manifest": True}
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    other = {"title": "Other", "videoId": "c" * 11}
    recipe = dl.write_resume_checkpoint(config, [target, missing], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False), "album",
                              "Album", target["id"], [(good, music, "Good")],
                              [{"title": "Bad", "videoId": "b" * 11}])
        dl.resume_save_checked(work, good, music, "Good", "original", None)
        work.put("phase", "current", {"name": "Downloading tracks"})

    def transfer(cmd, folder, config):
        row = next(row for row in (good, bad, other) if cmd[-1].endswith(row["videoId"]))
        (folder / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    dl.resolve.side_effect = AssertionError("saved transfer work must run first")
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    dl.resolve.assert_not_called()
    assert (music / "Good.webm").is_file()
    targets = json.loads(recipe.read_text())["targets"]
    assert targets[0]["track_ids"] == ["b" * 11]
    assert targets[1] == missing

    # Once the available saved work is done, unavailable-only and missing
    # targets must get another live resolution instead of being deferred forever.
    dl.resolve.side_effect = [
        ("album", "Album", target["id"], [good, bad], []),
        ("album", "Other", missing["id"], [other], []),
    ]
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    assert [call.args[1]["id"] for call in dl.resolve.call_args_list] == [target["id"], missing["id"]]
    assert (music / "Bad.webm").is_file() and (music / "Other.webm").is_file()
    assert not recipe.exists()


def test_earlier_named_target_plans_are_saved_when_last_id_becomes_known(fake_download, monkeypatch, tmp_path):
    music, config, first = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    second = {"kind": "album", "id": "MPREb_second"}
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    dl.download_targets.return_value = [{"kind": "album", "title": "First"},
                                        {"kind": "album", "title": "Second"}]
    dl.resolve.side_effect = [("album", "First", first["id"], [good], []),
                              ("album", "Second", second["id"], [bad], [])]
    dl.ensure_ytdlp_current.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    recipe, = dl.find_resume_files(config)
    targets, _ = dl.read_retry_file(recipe, options())
    with dl.ResumeWork(recipe) as work:
        assert work.get("phase", "current") == {"name": "Downloading tracks"}
        for target in targets:
            assert dl.restore_resolved_plan(work, dl.resume_plan_key(target, False, False), target) is not None
        assert len(targets) == 2


def test_transfer_queue_membership_and_position_survive_reopen(fake_download, monkeypatch, tmp_path, capsys):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False), "album",
                              "Album", target["id"], [(good, music, "Good"), (bad, music, "Bad")], [])
        dl.resume_save_checked(work, good, music, "Good", "original", None)
        audio = music / "Good.webm"
        audio.write_bytes(b"synthetic audio")
        dl.resume_save_checked(work, good, music, "Good", "original", audio)
        dl.resume_save_checked(work, bad, music, "Bad", "original", None)
        work.put("phase", "current", {"name": "Downloading tracks"})
    with dl.ResumeWork(recipe) as work:
        assert dl.resume_was_queued(work, good, music, "Good", "original")
        assert dl.resume_checked_audio(work, good, music, "Good", "original") == audio
    restored = []
    original = dl.Progress.restore_completed

    def observe(progress, count):
        if progress.title == "Downloading tracks":
            restored.append((count, progress.total))
        original(progress, count)

    monkeypatch.setattr(dl.Progress, "restore_completed", observe)
    dl.resolve.side_effect = AssertionError("saved target must not be resolved again")

    def transfer(cmd, folder, config):
        assert cmd[-1].endswith("b" * 11)
        (folder / "Bad.webm").write_bytes(b"synthetic audio")
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    assert restored == [(1, 2)]
    assert "restored 1 completed transfer decisions" in capsys.readouterr().err
    assert dl.download_with_auth_fallback.call_count == 1
    assert not recipe.exists()


def test_interrupt_checkpoints_completed_workers_before_main_wait_returns(fake_download, monkeypatch, tmp_path):
    import concurrent.futures

    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    def transfer(cmd, folder, config):
        name = "Good" if cmd[-1].endswith("a" * 11) else "Bad"
        (folder / (name + ".webm")).write_bytes(b"synthetic audio")
        return SimpleNamespace(returncode=0, retry_events=0)

    def interrupted_wait(futures, **kwargs):
        for future in futures:
            future.result()
        raise KeyboardInterrupt

    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    monkeypatch.setattr(concurrent.futures, "wait", interrupted_wait)
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    recipe, = dl.find_resume_files(config)
    with dl.ResumeWork(recipe) as work:
        for name, vid in (("Good", "a" * 11), ("Bad", "b" * 11)):
            row = {"title": name, "videoId": vid}
            assert dl.resume_checked_audio(work, row, music, name, "original") == music / (name + ".webm")
            assert dl.resume_was_queued(work, row, music, name, "original")


def test_missing_frozen_index_does_not_restart_discovery(tmp_path, monkeypatch):
    recipe = dl.write_resume_checkpoint(tmp_path, [{"kind": "album", "id": "MPREb_album"}],
                                        "original", options(), canonical=True)
    monkeypatch.setattr(dl, "local_album_tracks", Mock(side_effect=AssertionError("must not scan")))
    monkeypatch.setattr(dl, "resume_library_stamp", Mock(side_effect=AssertionError("must not scan")))
    with dl.ResumeWork(recipe) as work:
        index = {}
        assert dl.resume_scan_result(work, tmp_path / "Music", preview=True,
                                     reuse_index=index, frozen=True) == ({}, {}, {})
        assert index == {}
    dl.local_album_tracks.assert_not_called()
    dl.resume_library_stamp.assert_not_called()


def test_restored_progress_counts_are_not_observed_throughput():
    progress = dl.Progress("Downloading tracks", 20)
    progress.restore_completed(8)
    progress.started = 0
    assert progress.rate_text(10) == ""
    assert progress.eta_text(10) == ""
    progress.completed += 2
    assert progress.rate_text(10) == "12.0/min"
    assert progress.eta_text(10) == "ETA~00:00:50"


def test_partial_discovery_remains_pending_after_known_downloads_finish(fake_download, monkeypatch, tmp_path):
    music, config, first = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    second = {"kind": "album", "id": "MPREb_second"}
    for name in ("Good", "Bad", "Other"):
        (music / (name + ".webm")).write_bytes(b"synthetic audio")
    recipe = dl.write_resume_checkpoint(config, [], "original", options(), minimum=2)

    def partial(yt, model, minimum, args, confirm, **kwargs):
        args.resume_discovery_failed = True
        return [first]

    monkeypatch.setattr(dl, "local_album_targets", partial)
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    args = options()
    targets, _ = dl.read_retry_file(recipe, args)
    assert targets == [] and args.resume_minimum == 2
    with dl.ResumeWork(recipe) as work:
        assert work.get("phase", "completed-discovery-targets") == [first["id"]]

    monkeypatch.setattr(dl, "local_album_targets", Mock(return_value=[first, second]))
    dl.resolve.reset_mock()

    def resolve_second(yt, target, args, confirm):
        assert target == second
        return "album", "Other", second["id"], [{"title": "Other", "videoId": "c" * 11}], []

    dl.resolve.side_effect = resolve_second
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    dl.resolve.assert_called_once()
    assert not recipe.exists()


def test_resume_restores_unchanged_audio_without_repeated_probes(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    rows = [{"title": "Good", "videoId": "a" * 11},
            {"title": "Bad", "videoId": "b" * 11}]
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False),
                              "album", "Album", target["id"],
                              [(row, music, row["title"]) for row in rows], [])
        for row in rows:
            audio = music / (row["title"] + ".webm")
            audio.write_bytes(b"synthetic audio")
            dl.resume_save_checked(work, row, music, row["title"], "original", audio)
        work.put("phase", "current", {"name": "Processing audio"})

    monkeypatch.setattr(dl, "audio_integrity", Mock(side_effect=AssertionError("unchanged audio must not be decoded again")))
    dl.resolve.side_effect = AssertionError("saved catalogue must not be resolved again")
    monkeypatch.setattr(dl, "find_audio", Mock(side_effect=AssertionError("verified audio must not be rechecked")))
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    dl.audio_integrity.assert_not_called()
    dl.find_audio.assert_not_called()
    dl.ensure_ytdlp_current.assert_not_called()
    assert not recipe.exists()


def test_fresh_track_checks_overlap_across_albums(fake_download, monkeypatch, tmp_path):
    import threading

    music, config, first = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    second = {"kind": "album", "id": "MPREb_second"}
    rows = [{"title": "Good", "videoId": "a" * 11},
            {"title": "Bad", "videoId": "b" * 11}]
    dl.download_targets.return_value = [first, second]
    dl.resolve.side_effect = [
        ("album", "First", first["id"], rows[:1], []),
        ("album", "Second", second["id"], rows[1:], []),
    ]
    for row in rows:
        (music / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
    barrier = threading.Barrier(2, timeout=5)

    def repair(folder, title):
        assert threading.current_thread() is threading.main_thread()

    def find(folder, filename, fmt, row, *, repair=True):
        assert not repair
        assert threading.current_thread() is not threading.main_thread()
        barrier.wait()
        return folder / (filename + ".webm")

    monkeypatch.setattr(dl, "repair_existing_filename", Mock(side_effect=repair))
    monkeypatch.setattr(dl, "find_audio", Mock(side_effect=find))
    dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    assert dl.find_audio.call_count == 2
    assert dl.repair_existing_filename.call_count == 2
    dl.ensure_ytdlp_current.assert_not_called()
    assert not dl.find_resume_files(config)


def test_known_target_resolution_overlaps_with_isolated_clients(fake_download, monkeypatch):
    import threading

    _, config, first = fake_download
    second = {"kind": "album", "id": "MPREb_second"}
    dl.download_targets.return_value = [first, second]
    barrier = threading.Barrier(2, timeout=5)
    clients = []
    closes = []

    def factory():
        assert threading.current_thread() is threading.main_thread()
        client = object()
        clients.append(client)
        close = Mock()
        closes.append(close)
        return client, close

    yt = SimpleNamespace(_assistant_read_factory=factory)

    def resolve(client, target, args, confirm):
        assert client in clients
        assert threading.current_thread() is not threading.main_thread()
        barrier.wait()
        row = {"title": target["id"], "videoId": ("a" if target == first else "b") * 11}
        return "album", target["id"], target["id"], [row], []

    monkeypatch.setattr(dl, "resolve", Mock(side_effect=resolve))
    dl.download(yt, Mock(), "Download album", options(dry_run=True), Mock(), config)
    assert len(clients) == 2
    assert len({call.args[0] for call in dl.resolve.call_args_list}) == 2
    for close in closes:
        close.assert_called_once()
    assert not dl.find_resume_files(config)


def test_manifest_context_checks_overlap_without_tagging_unselected_tracks(fake_download, monkeypatch, tmp_path):
    import threading

    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    rows = [{"title": "Good", "videoId": "a" * 11},
            {"title": "Bad", "videoId": "b" * 11},
            {"title": "Other", "videoId": "c" * 11}]
    for row in rows:
        (music / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
    narrow = dict(target, track_ids=["b" * 11], unresolved=[], rebuild_manifest=True)
    recipe = dl.write_resume_checkpoint(config, [narrow], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False),
                              "album", "Album", target["id"],
                              [(row, music, row["title"]) for row in rows], [])
        dl.resume_save_checked(work, rows[1], music, "Bad", "original", music / "Bad.webm")
        work.put("phase", "current", {"name": "Processing audio"})
    barrier = threading.Barrier(2, timeout=5)

    def find(folder, filename, fmt, row, *, repair=True):
        assert not repair and filename in ("Good", "Other")
        assert threading.current_thread() is not threading.main_thread()
        # The selected audio must have been processed before context probes.
        dl.MusicMetadataTagger.return_value.apply.assert_called_once()
        barrier.wait()
        return folder / (filename + ".webm")

    monkeypatch.setattr(dl, "find_audio", Mock(side_effect=find))
    dl.resolve.side_effect = AssertionError("saved catalogue must not be resolved again")
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    assert dl.find_audio.call_count == 2
    dl.MusicMetadataTagger.return_value.apply.assert_called_once()
    assert dl.MusicMetadataTagger.return_value.apply.call_args.args[1]["videoId"] == "b" * 11
    assert dl.write_album_m3u.call_args.args[2] == [music / (row["title"] + ".webm") for row in rows]
    assert not recipe.exists()


def test_interrupted_parallel_track_checks_keep_completed_decisions(fake_download, monkeypatch, tmp_path):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    audio = music / "Good.webm"
    audio.write_bytes(b"synthetic audio")

    def find(folder, filename, fmt, row, *, repair=True):
        assert not repair
        if filename == "Bad":
            raise KeyboardInterrupt
        return audio

    monkeypatch.setattr(dl, "find_audio", Mock(side_effect=find))
    with pytest.raises(KeyboardInterrupt):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    recipe, = dl.find_resume_files(config)
    with dl.ResumeWork(recipe) as work:
        assert dl.resume_checked_audio(work, {"title": "Good", "videoId": "a" * 11},
                                       music, "Good", "original") == audio
        assert dl.resume_checked_audio(work, {"title": "Bad", "videoId": "b" * 11},
                                       music, "Bad", "original") is None
    dl.ensure_ytdlp_current.assert_not_called()


@pytest.mark.parametrize("interrupt_at", ["revalidation", "stale-check"])
def test_interrupted_earlier_replay_preserves_later_checkpoint(
        fake_download, monkeypatch, tmp_path, capsys, interrupt_at):
    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    rows = [good, bad]
    narrow = dict(target, track_ids=[row["videoId"] for row in rows],
                  unresolved=[], rebuild_manifest=False)
    recipe = dl.write_resume_checkpoint(config, [narrow], "original", options())
    for row in rows:
        (music / (row["title"] + ".webm")).write_bytes(b"synthetic audio")
    with dl.ResumeWork(recipe) as work:
        work.put("phase", "plan", ["Selecting targets", "Resolving targets",
                                  "Checking tracks", "Downloading tracks", "Processing audio"])
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False),
                              "album", "Album", target["id"],
                              [(row, music, row["title"]) for row in rows], [])
        for row in rows:
            dl.resume_save_checked(work, row, music, row["title"], "original", None)
            dl.resume_save_checked(work, row, music, row["title"], "original",
                                   music / (row["title"] + ".webm"))
        dl.save_processed_audio(work, dl.resume_processed_key(target, good, music, "Good", False, False),
                                music, music / "Good.webm")
        dl.resume_finish_phase(work, "Downloading tracks", "original-scope", {"ready": 2})
        work.put("phase", "current", {"name": "Processing audio"})
    original_recipe = recipe.read_bytes()
    identity = dl.resume_file_identity(recipe, config)
    dl.resolve.side_effect = AssertionError("saved plan must not be resolved again")
    probe = dl.AudioTagCache.stamp
    finder = dl.find_audio

    if interrupt_at == "revalidation":
        def interrupted_probe(path):
            if path.name == "Bad.webm":
                raise KeyboardInterrupt
            return probe(path)
        monkeypatch.setattr(dl.AudioTagCache, "stamp", staticmethod(interrupted_probe))
    else:
        (music / "Bad.webm").write_bytes(b"changed synthetic audio")
        monkeypatch.setattr(dl, "find_audio", Mock(side_effect=KeyboardInterrupt))

    # Repeated interruptions must not progressively roll back saved work.
    for _ in range(2):
        with pytest.raises(KeyboardInterrupt):
            dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
        assert recipe.read_bytes() == original_recipe
        assert dl.resume_file_identity(recipe, config) == identity
        with dl.ResumeWork(recipe) as work:
            assert work.get("phase", "current") == {"name": "Processing audio"}
            assert dl.resume_phase_result(work, "Downloading tracks", "original-scope") == {"ready": 2}
            assert dl.saved_processed_audio(
                work, dl.resume_processed_key(target, good, music, "Good", False, False),
                music, music / "Good.webm")
            assert dl.resume_was_queued(work, good, music, "Good", "original")
        assert "previous checkpoint and later phase work retained" in capsys.readouterr().err

    monkeypatch.setattr(dl.AudioTagCache, "stamp", staticmethod(probe))
    monkeypatch.setattr(dl, "find_audio", finder)
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    dl.MusicMetadataTagger.return_value.apply.assert_called_once()
    assert dl.MusicMetadataTagger.return_value.apply.call_args.args[1]["videoId"] == bad["videoId"]
    dl.ensure_ytdlp_current.assert_not_called()
    assert not recipe.exists()


def test_saved_phase_high_water_only_advances_while_live_phase_can_go_back(tmp_path, monkeypatch):
    recipe = dl.write_resume_checkpoint(tmp_path, [{"kind": "album", "id": "MPREb_test"}],
                                        "original", options())
    live = Mock()
    monkeypatch.setattr(dl.Progress, "start_phase", live)
    with dl.ResumeWork(recipe) as work:
        # Legacy journals without a phase plan use the same forward ordering.
        dl.resume_start_phase(work, "Downloading tracks", phase_rate=True)
        dl.resume_start_phase(work, "Resolving targets", phase_rate=True)
        assert work.get("phase", "current") == {"name": "Downloading tracks"}
        live.assert_called_with("Resolving targets", phase_rate=True)
        dl.resume_start_phase(work, "Processing audio", phase_rate=True)
        assert work.get("phase", "current") == {"name": "Processing audio"}
    with dl.ResumeWork(recipe) as work:
        dl.resume_start_phase(work, "Checking tracks", phase_rate=True)
        assert work.get("phase", "current") == {"name": "Processing audio"}


@pytest.mark.parametrize("width,height,encoding", [(160, 40, "utf-8"), (79, 24, "utf-8"),
                                                  (55, 40, "ascii"), (20, 6, "ascii")])
def test_download_phase_layout_shows_only_current_phase(monkeypatch, width, height, encoding):
    phases = ("Resolving targets", "Checking tracks", "Downloading tracks", "Processing audio")
    progress = dl.Progress("Checking tracks", 10, stack_items=True)
    progress.stream = SimpleNamespace(encoding=encoding, isatty=lambda: False)
    progress.started = dl.time.monotonic()
    progress.completed = 4
    monkeypatch.setattr(progress, "collection_lines", lambda *args, **kwargs: [])
    with dl.Progress.operation(reset=True):
        dl.Progress.plan_phases(phases)
        dl.Progress.start_phase("Checking tracks")
        dl.Progress.remember_diagnostic("Warning: phase diagnostic")
        with progress.activity("worker"):
            lines = progress.render_lines(width, height)
            assert len(lines) == height
            assert all(dl.terminal_cells(line) <= width for line in lines)
            assert "ytmusic-assistant" in lines[0] or width < 24
            joined = "\n".join(lines)
            assert "Downloading tracks" not in joined
            assert "Processing audio" not in joined
            assert "Resolving targets" not in joined
            if width >= 55:
                assert "Checking tracks" in joined
                assert "worker" in joined
                assert "phase diagnostic" in joined
                assert "Overall" in lines[-1] or "P" in lines[-1]


def test_session_records_ordinary_messages_and_preserves_spacing(monkeypatch):
    import io

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    stdout, stderr = Terminal(), Terminal()
    monkeypatch.setattr(dl.sys, "stdout", stdout)
    monkeypatch.setattr(dl.sys, "stderr", stderr)
    root = dl.Progress("Ready")
    with dl.Progress.operation(reset=True), io.StringIO() as output:
        monkeypatch.setattr(dl.Progress, "_session_root", root)
        monkeypatch.setattr(dl.Progress, "_current", root)
        root.deferred_terminal_output = output
        dl.progress_print("  Album     12")
        dl.status_print("warning", "Test warning")
        dl.status_print("success", "Finished")
        history = dl.Progress._operation.diagnostics
        assert history[0] == "  Album     12"
        assert sum("Test warning" in row for row in history) == 1
        assert "Finished" in history[-1]
        assert stdout.getvalue() == "" and stderr.getvalue() == ""
        assert len(output.getvalue().splitlines()) == 3


@pytest.mark.parametrize("interrupt", [False, True])
def test_session_input_restores_terminal_and_does_not_log_answer(monkeypatch, interrupt):
    import io
    import select
    import termios
    from collections import deque

    class Terminal(io.StringIO):
        encoding = "utf-8"
        def fileno(self):
            return 7
        def isatty(self):
            return True

    terminal = Terminal()
    root = dl.Progress("Ready")
    root.stream = terminal
    monkeypatch.setattr(root, "_render", Mock())
    monkeypatch.setattr(dl.sys, "stdin", terminal)
    monkeypatch.setattr(dl.sys, "stdout", terminal)
    monkeypatch.setattr(dl.sys, "stderr", terminal)
    monkeypatch.setattr(dl.Progress, "start_keys", Mock())
    monkeypatch.setattr(dl.Progress, "stop_keys", Mock())
    original = [0, 0, 0, termios.ICANON | termios.ECHO | termios.ISIG, 0, 0, [0] * 32]
    monkeypatch.setattr(termios, "tcgetattr", lambda fd: [*original[:6], list(original[6])])
    changed = Mock()
    monkeypatch.setattr(termios, "tcsetattr", changed)
    incoming = deque(bytes([byte]) for byte in (b"secret\x03" if interrupt else b"qy\x7fes\r"))
    monkeypatch.setattr(dl.os, "read", lambda fd, size: incoming.popleft())
    monkeypatch.setattr(select, "select", lambda *args: ([7], [], []))
    with dl.Progress.operation(reset=True), io.StringIO() as output:
        monkeypatch.setattr(dl.Progress, "_session_root", root)
        monkeypatch.setattr(dl.Progress, "_current", root)
        root.deferred_terminal_output = output
        if interrupt:
            with pytest.raises(KeyboardInterrupt):
                dl.progress_input("Continue?")
        else:
            assert dl.progress_input("Continue?") == "qes"
        assert dl.Progress._operation.prompt_question is None
        assert dl.Progress._paused == 0
        assert dl.Progress._operation.diagnostics == ["⠿ Continue?"]
        assert "qes" not in output.getvalue() and "secret" not in output.getvalue()
        assert changed.call_args.args[2] == original


def test_session_exit_replays_full_transcript_and_sets_final_status(monkeypatch):
    import io

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    stdout, stderr = Terminal(), Terminal()
    monkeypatch.setattr(dl.sys, "stdout", stdout)
    monkeypatch.setattr(dl.sys, "stderr", stderr)
    monkeypatch.setattr(dl.Progress, "session_available", classmethod(lambda cls: True))
    monkeypatch.setattr(dl.Progress, "enabled", True)
    monkeypatch.setattr(dl.Progress, "_current", None)
    monkeypatch.setattr(dl.Progress, "_operation", None)
    monkeypatch.setattr(dl.Progress, "_visible", False)
    monkeypatch.setattr(dl.Progress, "_session_root", None)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("YTMUSIC_PROGRESS", raising=False)
    monkeypatch.setattr(dl.Progress, "start_keys", Mock())
    monkeypatch.setattr(dl.Progress, "stop_keys", Mock())
    monkeypatch.setattr(dl.Progress, "_tick", lambda self: None)
    monkeypatch.setattr(dl.Progress, "_render", lambda self, *, force=False: None)

    def operation():
        dl.progress_print("Preview row")
        dl.status_print("failure", "Test failure", file=stderr)
        return 1
    assert dl.Progress.run_terminal(operation) == 1
    report, log = stdout.getvalue().split("<", 1)
    assert "Exited (exit 1)" in report
    records = ("<" + log).splitlines()
    assert len(records) == 2
    assert records[0].startswith("<14>1 ") and records[0].endswith(" stdout - Preview row")
    assert records[1].startswith("<11>1 ") and "stderr - " in records[1]
    assert records[1].endswith("Error: Test failure")
    assert stderr.getvalue() == ""
    assert dl.Progress._session_root is None and dl.Progress._current is None


def test_session_prompt_rows_keep_question_and_edit_cursor():
    with dl.Progress.operation(reset=True):
        overall = dl.Progress._operation
        overall.prompt_question = "Proceed? [y/N]"
        overall.prompt_value = "yes"
        overall.prompt_cursor = 1
        current = dl.Progress("Ready")
        rows = current.prompt_lines(40, 4)
        assert rows[0] == "Proceed? [y/N]"
        assert rows[1].startswith("> y") and rows[1].endswith("es")
        assert len(rows) == 2
        assert len(current.prompt_lines(20, 1)) == 1


def test_default_graph_sample_interval_is_one_second():
    import argparse
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    assert parser.parse_args([]).graph_interval == 1.0
    assert parser.parse_args(["--graph-interval", "5"]).graph_interval == 5.0


def test_dashboard_stats_refresh_interval_is_shared_and_retains_busy_cache(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: now[0])
    def stats(count):
        return dict(cached_audio_records=count, song_title_credit_pairs=count,
                    album_credit_title_year_groups=1, artist_names=1, distinct_genres=1)
    collection = Mock(side_effect=[stats(10), stats(12), None, {}])
    taste = Mock(side_effect=[{"prose": "Rock"}, {"prose": "Jazz"}, None, {}])
    monkeypatch.setattr(dl, "collection_progress_snapshot", collection)
    monkeypatch.setattr(dl, "taste_progress_snapshot", taste)
    parent = dl.Progress("Checking tracks")
    child = dl.Progress("Processing audio")
    interval = dl.Progress.STATS_REFRESH_SECONDS
    with dl.Progress.operation(reset=True):
        assert parent.collection_lines(50, 40) == []
        collection.assert_not_called()
        assert "Audio records: 10" in "\n".join(parent.collection_lines(120, 40))
        now[0] += interval - 1
        assert "Rock" in "\n".join(child.collection_lines(120, 40))
        assert collection.call_count == taste.call_count == 1
        now[0] += 1
        lines = "\n".join(child.collection_lines(120, 40))
        assert "Audio records: 12" in lines and "Jazz" in lines
        now[0] += interval
        assert "Audio records: 12" in "\n".join(parent.collection_lines(120, 40))
        assert "Jazz" in "\n".join(child.collection_lines(120, 40))
        assert collection.call_count == taste.call_count == 3
        now[0] += interval
        assert parent.collection_lines(120, 40) == []
        assert collection.call_count == taste.call_count == 4


def test_nested_phase_diagnostics_do_not_clear_live_frame(monkeypatch):
    import io

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    stdout, stderr = Terminal(), Terminal()
    monkeypatch.setattr(dl.sys, "stdout", stdout)
    monkeypatch.setattr(dl.sys, "stderr", stderr)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(dl, "VERBOSE_DOWNLOADS", False)
    monkeypatch.setattr(dl.Progress, "clear", Mock())
    phase = dl.Progress("Processing audio")
    phase.stream = stderr
    child = dl.Progress("Tags: Album")
    child.stream = stderr
    child.parent = phase
    monkeypatch.setattr(dl.Progress, "_current", phase)

    with dl.Progress.operation(reset=True):
        dl.Progress.plan_phases(("Downloading tracks", "Processing audio"))
        with phase.defer_transfer_output():
            monkeypatch.setattr(dl.Progress, "_current", child)
            dl.progress_print("WARNING: provider warning")
            dl.progress_print("MusicBrainz: unavailable", file=stderr)
            dl.progress_print("Manifest saved")
            assert "WARNING: provider warning" in dl.Progress._operation.diagnostics
            assert "⠿ MusicBrainz: unavailable" in dl.Progress._operation.diagnostics
            assert stdout.getvalue() == stderr.getvalue() == ""
            dl.Progress.clear.assert_not_called()
            monkeypatch.setattr(dl.Progress, "_current", phase)
        assert stdout.getvalue().count("provider warning") == 1
        assert "Manifest saved" in stdout.getvalue()
        assert stderr.getvalue() == "⠿ MusicBrainz: unavailable\n"
        dl.Progress.clear.assert_called_once()
        assert phase.deferred_terminal_output is None


def test_transfers_wait_for_all_parallel_checks(fake_download, monkeypatch, tmp_path):
    import threading

    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    first_started = threading.Event()
    second_checked = threading.Event()
    first_checked = threading.Event()
    transfer_started = threading.Event()
    original_find = dl.find_audio

    def find(folder, filename, fmt, row, *, repair=True):
        if not repair:
            if filename == "Good":
                first_started.set()
                assert second_checked.wait(5)
                assert not transfer_started.wait(0.2)
                result = original_find(folder, filename, fmt, row, repair=repair)
                first_checked.set()
                return result
            assert first_started.wait(5)
            result = original_find(folder, filename, fmt, row, repair=repair)
            second_checked.set()
            return result
        return original_find(folder, filename, fmt, row, repair=repair)

    def transfer(cmd, folder, config):
        assert first_checked.is_set() and second_checked.is_set()
        transfer_started.set()
        filename = "Good" if cmd[-1].endswith("a" * 11) else "Bad"
        (folder / (filename + ".webm")).write_bytes(b"synthetic audio")
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl, "find_audio", find)
    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    assert transfer_started.is_set()
    assert dl.download_with_auth_fallback.call_count == 2
    assert dl.write_album_m3u.call_args.args[2] == [music / "Good.webm", music / "Bad.webm"]
    assert not dl.find_resume_files(config)


def test_saved_pending_transfer_waits_for_positive_revalidation(fake_download, monkeypatch, tmp_path):
    import threading

    music, config, target = fake_download
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    good = {"title": "Good", "videoId": "a" * 11}
    bad = {"title": "Bad", "videoId": "b" * 11}
    audio = music / "Good.webm"
    audio.write_bytes(b"synthetic audio")
    recipe = dl.write_resume_checkpoint(config, [target], "original", options())
    with dl.ResumeWork(recipe) as work:
        dl.save_resolved_plan(work, dl.resume_plan_key(target, False, False), "album",
                              "Album", target["id"], [(good, music, "Good"), (bad, music, "Bad")], [])
        dl.resume_save_checked(work, good, music, "Good", "original", audio)
        dl.resume_save_checked(work, bad, music, "Bad", "original", None)
        work.put("phase", "current", {"name": "Downloading tracks"})
    revalidated = threading.Event()
    downloading = threading.Event()

    original_stamp = dl.AudioTagCache.stamp

    def verify(path):
        if path == audio and not revalidated.is_set():
            assert not downloading.wait(0.2)
            revalidated.set()
        return original_stamp(path)

    def transfer(cmd, folder, config):
        assert cmd[-1].endswith("b" * 11)
        assert revalidated.is_set()
        downloading.set()
        (folder / "Bad.webm").write_bytes(b"synthetic audio")
        return SimpleNamespace(returncode=0, retry_events=0)

    monkeypatch.setattr(dl.AudioTagCache, "stamp", staticmethod(verify))
    monkeypatch.setattr(dl, "download_with_auth_fallback", Mock(side_effect=transfer))
    dl.resolve.side_effect = AssertionError("saved plan must not be resolved again")
    dl.download(Mock(), Mock(), f'Download retry file "{recipe}"', options(), Mock(), config)
    assert downloading.is_set()
    dl.download_with_auth_fallback.assert_called_once()
    assert not recipe.exists()
