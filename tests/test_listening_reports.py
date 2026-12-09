"""Synthetic listening reports; no authenticated accounts or external services."""
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from types import SimpleNamespace
import sqlite3
import json

import pytest

import ytmusic_reports as reports
from ytmusic_download import DownloadError
from test_playlist_verification import assistant


def test_calendar_month_boundary_and_dst():
    zone = ZoneInfo("Europe/Amsterdam")
    result = reports.calendar_period("monthly", "2026-03", zone, datetime(2026, 12, 9, tzinfo=timezone.utc))
    previous, start, end, label, since, split, until, partial = result
    assert (previous, start, end, label) == (date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1), "2026-03")
    assert until - split == 31 * 86400 - 3600 and not partial


def test_default_week_and_invalid_period():
    zone = timezone.utc
    now = datetime(2026, 12, 9, tzinfo=zone)
    assert reports.calendar_period("weekly", None, zone, now)[3] == "2026-W49"
    with pytest.raises(DownloadError):
        reports.calendar_period("weekly", "2026-W99", zone, now)


def test_dated_csv_report_private_and_escaped(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("artist,title,album,timestamp\n<x>,Song,Album,2024-10-31T23:59:00Z\n<x>,Song,Album,2024-11-01T00:00:00Z\n<x>,Song,Album,2024-11-01T01:00:00Z\n", encoding="utf-8")
    config = tmp_path / "config"
    output = tmp_path / "report.html"
    args = SimpleNamespace(stats_timezone="UTC", stats_output=output, lastfm_file=source, limusic_db=None, dry_run=True)
    def forbidden(*args):
        pytest.fail("No network")
    plan = reports.report_plan("Export monthly stats website for 2024-11 from Last.fm")
    reports.export_report(config, plan, args, forbidden)
    assert not output.exists() and not config.exists()
    args.dry_run = False
    reports.export_report(config, plan, args, forbidden)
    page = output.read_text()
    assert "&lt;x&gt;" in page and "<x>" not in page
    assert '<div class="hero">2</div>' in page
    assert "+1 vs previous" in page
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(DownloadError, match="already exists"):
        reports.export_report(config, plan, args, forbidden)


def test_limusic_events_read_only(tmp_path):
    path = tmp_path / "limusic.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE listens(video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs(video_id TEXT PRIMARY KEY, song_json TEXT)")
        db.execute("INSERT INTO listen_songs VALUES (?,?)", ("a", json.dumps({"title":"Song","artists":"Artist"})))
        db.executemany("INSERT INTO listens VALUES (?,?,?)", [("a", 100, 50), ("missing", 101, 80), ("a", 102, 90)])
    before = path.read_bytes()
    assert list(reports.limusic_events(path, 100, 102)) == [(100, "Song", ["Artist"], "", 50), (101, "", [], "", 80)]
    assert path.read_bytes() == before


def test_cli_report_bypasses_model_and_auth(assistant, monkeypatch, tmp_path):
    from unittest.mock import Mock
    source = tmp_path / "history.csv"
    source.write_text("artist,title,timestamp\nArtist,Song,2024-11-15T00:00:00Z\n")
    output = tmp_path / "report.html"
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no local model")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--auth", str(tmp_path / "missing.json"),
                                     "--lastfm-file", str(source), "--stats-output", str(output),
                                     "Export monthly stats website for 2024-11 from Last.fm"])
    assert assistant.main() == 0
    assert output.is_file()


def test_live_window_uses_exclusive_calendar_bounds_and_skips_now_playing(assistant, monkeypatch):
    from unittest.mock import Mock
    monkeypatch.setattr(assistant, "lastfm_config", lambda: ("test-user", "a" * 32))
    song = {"name": "Song", "artist": {"#text": "Artist"}, "album": {"#text": "Album"}}
    def event(stamp):
        return dict(song, date={"uts": str(stamp)})
    page = Mock(return_value={"recenttracks": {"track": [
        dict(song, **{"@attr": {"nowplaying": "true"}}), event(99), event(100), event(199), event(200)
    ], "@attr": {"page": "1", "totalPages": "1"}}})
    monkeypatch.setattr(assistant, "lastfm_page", page)
    assert list(assistant.iter_lastfm_live("all", window=(100, 200))) == [
        (100, "Song", ["Artist"], "Album", None), (199, "Song", ["Artist"], "Album", None)]
    page.assert_called_once_with("user.getRecentTracks", "test-user", "a" * 32, 1, 200, limit=200, since=99)
