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
    retry = next(config.glob("download-retry-*.json"))
    recipe = json.loads(retry.read_text())
    assert recipe["version"] == 2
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
    assert len(list(config.glob("download-retry-*.json"))) == 1
    assert dl.download_with_auth_fallback.call_count == 3
    assert dl.write_album_m3u.call_args.args[2] == [music / "Good.webm", music / "Bad.webm"]


def test_dry_run_never_writes_retry_file(fake_download, monkeypatch):
    _, config, _ = fake_download
    writer = Mock()
    monkeypatch.setattr(dl, "write_retry_file", writer)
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
    assert json.loads(next(config.glob("download-retry-*.json")).read_text())["targets"] == [dict(target, track_ids=["a" * 11, "b" * 11], unresolved=[], rebuild_manifest=True)]


def test_catalogue_unavailable_names_are_retained(fake_download, monkeypatch, capsys):
    _, config, target = fake_download
    dl.resolve.return_value = ("album", "Album", target["id"], [], ["Unavailable song"])
    with pytest.raises(dl.DownloadError, match="Download incomplete"):
        dl.download(Mock(), Mock(), "Download album", options(), Mock(), config)
    assert "Unavailable song [Album]: unavailable in catalogue" in capsys.readouterr().out
    assert next(config.glob("download-retry-*.json")).is_file()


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
    recipes = [p for p in config.glob("download-retry-*.json") if p != retry]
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
    assert "Legacy retry file" in capsys.readouterr().out
