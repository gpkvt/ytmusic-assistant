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
    assert (output.parent / "index.html").is_file()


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


@pytest.mark.parametrize("current,previous,expected", [
    ({"a": 3}, {}, "n/a"),
    ({}, {"a": 2}, "n/a"),
    ({}, {}, "n/a"),
    ({"a": 3}, {"b": 2}, "0.0%"),
    ({"a": 3, "b": 1}, {"a": 2, "c": 1}, "33.3%"),
    ({"a": 3}, {"a": 2}, "100.0%"),
])
def test_period_overlap_distinguishes_missing_and_disjoint(current, previous, expected):
    value, detail = reports.period_overlap(current, previous)
    assert value == expected
    if expected == "n/a":
        assert "No comparable" in detail
    else:
        assert "shared /" in detail and "current" in detail and "previous" in detail


def test_small_positive_overlap_does_not_round_to_zero():
    current = {"shared": 2}
    previous = {str(i): 1 for i in range(2000)}
    previous["shared"] = 1
    assert reports.period_overlap(current, previous)[0] == "<0.1%"


def test_report_bars_and_missing_previous_period():
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    stamp = int(datetime(2026, 1, 2, tzinfo=timezone.utc).timestamp())
    current.add((stamp, "Song", ["Artist"], "Album", 60), timezone.utc, lambda *args: ["rock"])
    page = reports.render_report("yearly", "2026", "Limusic", "UTC", date(2025, 1, 1),
                                 date(2026, 1, 1), date(2027, 1, 1), True, previous, current)
    assert ".rail .bar-svg{height:8px}" in page
    assert '<rect x="0" y="0" width="100.0000" height="100" fill="#74e0bd"/>' in page
    assert "0 recorded music plays" in page
    assert "No previous-period music data" in page
    assert "No usable music records in the previous period" in page
    assert '<span>Artist overlap</span><strong>n/a</strong>' in page
    assert '<span>Track overlap</span><strong>n/a</strong>' in page
    assert '<span>Artists not heard last period</span><strong>n/a</strong>' in page


def test_report_overlap_counts_when_both_periods_have_music():
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    for stats, year, artists in ((previous, 2025, ["Shared", "Old"]),
                                 (current, 2026, ["Shared", "New"])):
        stamp = int(datetime(year, 1, 2, tzinfo=timezone.utc).timestamp())
        for artist in artists:
            stats.add((stamp, "Song", [artist], "", 60), timezone.utc, lambda *args: ())
    page = reports.render_report("yearly", "2026", "Limusic", "UTC", date(2025, 1, 1),
                                 date(2026, 1, 1), date(2027, 1, 1), True, previous, current)
    assert '<span>Artist overlap</span><strong>33.3%</strong>' in page
    assert "1 shared / 3 combined; 2 current, 2 previous" in page
    assert "Previous-period observed music dates: 2025-01-02" in page


def test_limusic_artist_identity_overlap_across_years(tmp_path):
    path = tmp_path / "limusic.sqlite"
    before = int(datetime(2025, 6, 1, tzinfo=timezone.utc).timestamp())
    after = int(datetime(2026, 6, 1, tzinfo=timezone.utc).timestamp())
    songs = [
        ("old", {"title": "Old song", "artists": "Old name", "artist_runs": [{"text": "Old name", "id": "UCsame"}]}),
        ("new", {"title": "New song", "artists": "New name", "artist_runs": [{"text": "New name", "id": "UCsame"}]}),
        ("local", {"title": "Local song", "artists": "New name; Guest", "video_id": "LOCAL:example"}),
    ]
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE listens(video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs(video_id TEXT PRIMARY KEY, song_json TEXT)")
        db.executemany("INSERT INTO listen_songs VALUES (?,?)", [(key, json.dumps(song)) for key, song in songs])
        db.executemany("INSERT INTO listens VALUES (?,?,?)", [("old", before, 60), ("new", after, 60), ("local", after, 60)])
    original = path.read_bytes()
    previous, current = reports.summarize_periods(
        reports.limusic_events(path, before, after + 1, artist_identity=True),
        timezone.utc, after, lambda *args: ())
    assert reports.period_overlap(current.artists, previous.artists)[0] == "100.0%"
    assert len(current.artists) == 1 and sum(current.artists.values()) == 2
    assert path.read_bytes() == original


def test_ambiguous_names_do_not_merge_distinct_ids():
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    for stats, ident in ((previous, "UCone"), (current, "UCtwo")):
        stats.add((100, "Song", ["Same name"], "", 60, [("Same name", ident)]),
                  timezone.utc, lambda *args: ())
    reports.reconcile_artists(previous, current)
    assert reports.period_overlap(current.artists, previous.artists)[0] == "0.0%"


def test_report_uses_shared_bar_grid():
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    for i in range(12):
        current.add((100, "Song", ["Artist A" if i < 10 else "Artist B"], "", 60),
                    timezone.utc, lambda *args: ())
    page = reports.render_report("yearly", "1970", "Limusic", "UTC", date(1969, 1, 1),
                                 date(1970, 1, 1), date(1971, 1, 1), False, previous, current)
    assert '.barlist{display:grid;grid-template-columns:minmax(0,2fr) minmax(36px,1fr) max-content' in page
    assert '.barrow{display:contents}' in page
    assert '<div class="barlist">' in page
    assert '<rect x="0" y="0" width="100.0000" height="100" fill="#74e0bd"/>' in page
    assert '<rect x="0" y="0" width="20.0000" height="100" fill="#74e0bd"/>' in page


@pytest.mark.parametrize("kind,label", [("weekly", "2024-W48"), ("monthly", "2024-11"), ("yearly", "2024")])
def test_listenbrainz_report_plan(kind, label):
    assert reports.report_plan(f"Export {kind} stats website for {label} from ListenBrainz") == (kind, label, "listenbrainz")


def lb_listen(stamp, artist="Artist", title="Song"):
    return {"listened_at": stamp, "track_metadata": {
        "artist_name": artist, "track_name": title, "release_name": "Album"}}


def lb_page(rows):
    return {"payload": {"user_id": "test-user", "count": len(rows), "listens": rows}}


def test_listenbrainz_zip_report_cli(assistant, monkeypatch, tmp_path):
    import zipfile
    from unittest.mock import Mock
    import ytmusic_download as dl
    source = tmp_path / "history.zip"
    split = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp())
    end = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("listens/2023/12.jsonl", json.dumps(lb_listen(split - 1, "<artist>")) + "\n")
        archive.writestr("listens/2024/01.jsonl", "\n".join(json.dumps(lb_listen(t, "<artist>"))
                         for t in (split, split + 3600)) + "\n")
        archive.writestr("listens/2025/01.jsonl", json.dumps(lb_listen(end, "Excluded")) + "\n")
        archive.writestr("../ignored.jsonl", "invalid")
    output = tmp_path / "report.html"
    config = tmp_path / "config"
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no local model")))
    monkeypatch.setattr(dl, "read_listenbrainz_config", Mock(side_effect=AssertionError("no credentials")))
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(side_effect=AssertionError("no network")))
    args = ["ytmusic-assistant", "--listenbrainz-file", str(source), "--stats-timezone", "UTC",
            "--stats-output", str(output), "Export yearly stats website for 2024 from ListenBrainz"]
    monkeypatch.setattr("sys.argv", [args[0], "--dry-run", *args[1:]])
    assert assistant.main() == 0
    assert not output.exists() and not config.exists()
    monkeypatch.setattr("sys.argv", args)
    assert assistant.main() == 0
    page = output.read_text()
    assert '<div class="hero">2</div>' in page
    assert "ListenBrainz ZIP" in page and "Listens" in page
    assert "&lt;artist&gt;" in page and "<artist>" not in page
    assert "Excluded — Song" not in page
    assert "100.0%" in page and "1 shared / 1 combined" in page
    assert "Actual listening time unavailable" in page
    assert output.stat().st_mode & 0o777 == 0o600
    assert not config.exists()


def test_listenbrainz_window_preserves_page_boundary_repeats(monkeypatch, tmp_path):
    import ytmusic_download as dl
    from unittest.mock import Mock
    monkeypatch.setattr(dl, "read_listenbrainz_config", lambda _: ("test-user", None))
    # The first full page ends mid-second. Re-read all listens at that second
    # rather than advancing an exclusive cursor past it.
    first = [lb_listen(199)] * 999 + [lb_listen(150)]
    second = [lb_listen(150)] * 3 + [lb_listen(100), lb_listen(99)]
    fetch = Mock(side_effect=[lb_page(first), lb_page(second)])
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    events = list(dl.listenbrainz_window(tmp_path, 100, 200))
    assert len(events) == 1003
    assert [event[0] for event in events[-4:]] == [150, 150, 150, 100]
    assert [call.args[1] for call in fetch.call_args_list] == [
        {"count": 1000, "max_ts": 200}, {"count": 1000, "max_ts": 151}]


def test_listenbrainz_live_report_cap_and_boundary_errors(monkeypatch, tmp_path):
    import ytmusic_download as dl
    from unittest.mock import Mock
    monkeypatch.setattr(dl, "read_listenbrainz_config", lambda _: ("test-user", None))
    fetch = Mock(side_effect=[lb_page([lb_listen(199)] * 999 + [lb_listen(150)]), lb_page([])])
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    with pytest.raises(DownloadError, match="changed at a page boundary"):
        list(dl.listenbrainz_window(tmp_path, 100, 200))
    # Full pages with a progressing cursor, but never reaching the start.
    def descending(endpoint, params, token):
        cutoff = params["max_ts"]
        return lb_page([lb_listen(cutoff - i) for i in range(1, 1001)])
    fetch = Mock(side_effect=descending)
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    with pytest.raises(DownloadError, match="ten-page"):
        list(dl.listenbrainz_window(tmp_path, 100, 20000))
    assert fetch.call_count == 10


def test_listenbrainz_yearly_requires_zip(tmp_path):
    args = SimpleNamespace(stats_timezone="UTC", stats_output=tmp_path / "report.html",
                           lastfm_file=None, limusic_db=None, dry_run=False)
    with pytest.raises(DownloadError, match="require --listenbrainz-file"):
        reports.export_report(tmp_path, ("yearly", "2024", "listenbrainz"), args, None)
    assert not args.stats_output.exists()


def test_listenbrainz_monthly_live_report(tmp_path, monkeypatch):
    from unittest.mock import Mock
    since = int(datetime(2024, 10, 1, tzinfo=timezone.utc).timestamp())
    split = int(datetime(2024, 11, 1, tzinfo=timezone.utc).timestamp())
    until = int(datetime(2024, 12, 1, tzinfo=timezone.utc).timestamp())
    live = Mock(side_effect=lambda config, start, end: iter([
        (split - 1, "Song", ["Artist"], "Album", None),
        (split, "Song", ["Artist"], "Album", None)]))
    monkeypatch.setattr(reports, "listenbrainz_window", live)
    args = SimpleNamespace(stats_timezone="UTC", stats_output=tmp_path / "report.html", dry_run=False)
    reports.export_report(tmp_path, ("monthly", "2024-11", "listenbrainz"), args, None)
    live.assert_called_once_with(tmp_path, since, until)
    assert '<div class="hero">1</div>' in args.stats_output.read_text()


@pytest.mark.parametrize("command", [
    "Export monthly stats website from listenbrainz for all months",
    "Export monthly stats website for all months from ListenBrainz",
])
def test_all_listenbrainz_months_plan(command):
    assert reports.report_plan(command) == ("monthly", "all", "listenbrainz")


def test_all_listenbrainz_months_without_zip(assistant, monkeypatch, tmp_path):
    import ytmusic_download as dl
    from unittest.mock import Mock
    config = tmp_path / "config"
    output = tmp_path / "reports"
    config.mkdir()
    credentials = config / "listenbrainz.json"
    credentials.write_text(json.dumps({"username": "test-user", "token": "synthetic-token"}))
    credentials.chmod(0o600)
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    def stamp(month):
        return int(datetime(2024, month, 5, tzinfo=timezone.utc).timestamp())
    fetch = Mock(return_value=lb_page([lb_listen(stamp(2)), lb_listen(stamp(1))]))
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no model")))
    monkeypatch.setattr(reports, "listenbrainz_export_events", Mock(side_effect=AssertionError("no ZIP")))
    args = ["ytmusic-assistant", "--stats-timezone", "UTC", "--stats-output", str(output),
            "Export monthly stats website from listenbrainz for all months"]
    monkeypatch.setattr("sys.argv", [args[0], "--dry-run", *args[1:]])
    assert assistant.main() == 0
    assert not output.exists()
    monkeypatch.setattr("sys.argv", args)
    assert assistant.main() == 0
    assert fetch.call_count == 2
    assert all(call.args[2] == "synthetic-token" for call in fetch.call_args_list)
    jan = output / "listenbrainz-live-monthly-2024-01.html"
    feb = output / "listenbrainz-live-monthly-2024-02.html"
    assert sorted(output.glob("listenbrainz-*.html")) == [jan, feb]
    assert "earliest observed month may be incomplete" in jan.read_text()
    assert "Previous observed: 1 (coverage limited)" in feb.read_text()
    assert '<div class="hero">1</div>' in feb.read_text()
    assert "synthetic-token" not in feb.read_text()
    assert feb.stat().st_mode & 0o777 == 0o600


def test_listenbrainz_recent_sample_stops_at_page_cap(monkeypatch, tmp_path):
    import ytmusic_download as dl
    from unittest.mock import Mock
    monkeypatch.setattr(dl, "read_listenbrainz_config", lambda _: ("test-user", None))
    def descending(endpoint, params, token):
        cutoff = params["max_ts"]
        return lb_page([lb_listen(cutoff - i) for i in range(1, 1001)])
    fetch = Mock(side_effect=descending)
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    events = list(dl.listenbrainz_window(tmp_path, 1, 20000, recent_sample=True))
    assert fetch.call_count == 10
    assert len(events) == 9990
    assert [row[0] for row in events] == list(range(19999, 10009, -1))
    # The final deferred second is excluded rather than counted as complete.
    fetch.reset_mock()
    with pytest.raises(DownloadError, match="ten-page"):
        list(dl.listenbrainz_window(tmp_path, 1, 20000))


def test_all_listenbrainz_months_one_pass_private_and_resumable(assistant, monkeypatch, tmp_path):
    import zipfile
    from unittest.mock import Mock
    import ytmusic_download as dl
    source = tmp_path / "history.zip"
    config = tmp_path / "config"
    def stamp(month, day=1, hour=0):
        return int(datetime(2024, month, day, hour, tzinfo=timezone.utc).timestamp())
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("listens/2024/01.jsonl", json.dumps(lb_listen(stamp(1, 31, 23))) + "\n")
        archive.writestr("listens/2024/02.jsonl", json.dumps(lb_listen(stamp(2, 2))) + "\n")
        archive.writestr("listens/2024/04.jsonl", json.dumps(lb_listen(stamp(4))) + "\n")
    reader = Mock(wraps=reports.listenbrainz_export_events)
    monkeypatch.setattr(reports, "listenbrainz_export_events", reader)
    monkeypatch.setattr(dl, "read_listenbrainz_config", Mock(side_effect=AssertionError("no credentials")))
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(side_effect=AssertionError("no network")))
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no model")))
    output = tmp_path / "reports"
    args = ["ytmusic-assistant", "--listenbrainz-file", str(source),
            "--stats-timezone", "Europe/Amsterdam", "--stats-output", str(output),
            "Export monthly stats website from listenbrainz for all months"]
    monkeypatch.setattr("sys.argv", [args[0], "--dry-run", *args[1:]])
    assert assistant.main() == 0
    assert not output.exists() and not config.exists()
    assert reader.call_count == 1
    monkeypatch.setattr("sys.argv", args)
    assert assistant.main() == 0
    assert reader.call_count == 2
    feb = output / "listenbrainz-zip-monthly-2024-02.html"
    apr = output / "listenbrainz-zip-monthly-2024-04.html"
    assert sorted(output.glob("listenbrainz-*.html")) == [feb, apr]
    assert '<div class="hero">2</div>' in feb.read_text()
    assert "No comparable previous-period entries" in apr.read_text()
    assert feb.stat().st_mode & 0o777 == 0o600
    feb.write_text("keep existing report")
    apr.unlink()
    assert assistant.main() == 0
    assert feb.read_text() == "keep existing report" and apr.exists()


def test_all_listenbrainz_months_invalid_zip_publishes_nothing(tmp_path):
    import zipfile
    source = tmp_path / "history.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("listens/2024/01.jsonl", json.dumps(lb_listen(1704067200)) + "\n")
        archive.writestr("listens/2024/02.jsonl", "invalid\n")
    args = SimpleNamespace(stats_timezone="UTC", listenbrainz_file=source, dry_run=False)
    with pytest.raises(DownloadError, match="Invalid or oversized"):
        reports.export_report(tmp_path / "config", ("monthly", "all", "listenbrainz"), args, None)
    assert not (tmp_path / "config").exists()


def test_overview_indexes_legacy_and_current_reports(tmp_path, monkeypatch):
    from unittest.mock import Mock
    directory = tmp_path / "stats"
    directory.mkdir()
    zone = timezone.utc
    before, current = reports.PeriodStats(), reports.PeriodStats()
    current.add((1704067200, "Song", ["Artist"], "Album", None), zone, lambda *_: [])
    previous, start, end = date(2023, 12, 1), date(2024, 1, 1), date(2024, 2, 1)
    legacy = reports.render_report("monthly", "2024-01", "Last.fm CSV", "UTC", previous,
                                   start, end, False, before, current)
    legacy = legacy.replace('<nav><a href="index.html">All listening reports</a></nav>', "")
    old = directory / "old & report.html"
    old.write_text(legacy)
    new = directory / "new.html"
    new.write_text(reports.render_report("monthly", "2024-01", "ListenBrainz live sample", "UTC",
                                        previous, start, end, True, before, current))
    cloud = directory / "taste.html"
    cloud.write_text(reports.render_taste_cloud([{
        "source": "limusic", "scope": "all-time", "checked": 0,
        "summary": {"music_entries": 1, "top_artists": [{"name": "Artist", "count": 1}]},
    }]))
    (directory / "unrelated.html").write_text("<html>Unrelated</html>")
    (directory / "linked.html").symlink_to(old)
    original = old.read_bytes()
    output = directory / "index.html"
    monkeypatch.setattr(reports, "listenbrainz_window", Mock(side_effect=AssertionError("no network")))
    args = SimpleNamespace(stats_output=directory, dry_run=True)
    plan = reports.report_plan("Export stats overview website")
    reports.export_report(tmp_path, plan, args, None)
    assert not output.exists()
    args.dry_run = False
    reports.export_report(tmp_path, plan, args, None)
    page = output.read_text()
    assert "2 exported reports" in page
    assert "Music taste tag cloud" in page
    assert 'href="./taste.html"' in page
    assert "1 cached profiles" in page
    assert 'role="region" aria-labelledby="monthly-heading" tabindex="0"' in page
    assert page.count('scope="col"') == 10
    assert 'scope="col" class="num">Plays</th>' in page
    assert "thead th{position:sticky;top:0;" in page
    assert ".scroll{overflow:auto;max-height:70vh;" in page
    assert "border-collapse:separate;border-spacing:0" in page
    assert "border-right:1px solid #405052" in page
    assert ".report-row>*:nth-child(even)" in page
    assert page.count('<tr class="report-row">') == 2
    assert 'href="./old%20%26%20report.html"' in page
    assert 'href="./new.html"' in page
    assert "Last.fm CSV" in page and "ListenBrainz live sample" in page
    assert "Partial period, Bounded sample" in page
    assert "unrelated.html" not in page and "linked.html" not in page
    assert "<td class=\"num\">1</td>" in page
    assert old.read_bytes() == original
    assert output.stat().st_mode & 0o777 == 0o600
    new.unlink()
    reports.export_report(tmp_path, plan, args, None)
    assert "1 exported reports" in output.read_text()
    assert "new.html" not in output.read_text()


def test_overview_does_not_replace_unrelated_index(tmp_path):
    directory = tmp_path / "stats"
    directory.mkdir()
    output = directory / "index.html"
    output.write_text("personal website")
    with pytest.raises(DownloadError, match="unrelated index"):
        reports.export_overview(directory)
    assert output.read_text() == "personal website"


def test_overview_cli_bypasses_model_and_auth(assistant, monkeypatch, tmp_path):
    from unittest.mock import Mock
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no model")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "Export stats overview website"])
    assert assistant.main() == 0
    assert (tmp_path / "config" / "stats" / "index.html").is_file()


@pytest.mark.parametrize("source,normalized", [("Last.fm", "lastfm"), ("lastfm", "lastfm"),
                                               ("Limusic", "limusic"), ("ListenBrainz", "listenbrainz")])
@pytest.mark.parametrize("template", ["Export monthly stats website from {} for all months",
                                     "Generate monthly stats HTML for all months from {}"])
def test_all_months_service_parity(source, normalized, template):
    assert reports.report_plan(template.format(source)) == ("monthly", "all", normalized)


def test_all_lastfm_months_live_cli(assistant, monkeypatch, tmp_path):
    from unittest.mock import Mock
    config = tmp_path / "config"
    output = tmp_path / "reports"
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("no model")))
    def stamp(month):
        return int(datetime(2024, month, 5, tzinfo=timezone.utc).timestamp())
    fetch = Mock(side_effect=lambda *args, **kwargs: iter([
        (stamp(4), "Song", ["Artist"], "Album", None),
        (stamp(2), "Song", ["Artist"], "Album", None),
        (stamp(1), "Song", ["Artist"], "Album", None)]))
    monkeypatch.setattr(assistant, "iter_lastfm_live", fetch)
    args = ["ytmusic-assistant", "--stats-timezone", "UTC", "--stats-output", str(output),
            "Export monthly stats website from last.fm for all months"]
    monkeypatch.setattr("sys.argv", [args[0], "--dry-run", *args[1:]])
    assert assistant.main() == 0
    assert not output.exists()
    assert fetch.call_count == 1
    monkeypatch.setattr("sys.argv", args)
    assert assistant.main() == 0
    assert fetch.call_count == 2
    assert all(call.args == ("all",) and call.kwargs["window"][0] == 1
               for call in fetch.call_args_list)
    assert sorted(p.name for p in output.glob("lastfm-*.html")) == [
        "lastfm-monthly-2024-01.html", "lastfm-monthly-2024-02.html", "lastfm-monthly-2024-04.html"]
    feb = output / "lastfm-monthly-2024-02.html"
    assert '<span>Artist overlap</span><strong>100.0%</strong>' in feb.read_text()
    assert "No comparable previous-period entries" in (output / "lastfm-monthly-2024-04.html").read_text()
    assert "3 exported reports" in (output / "index.html").read_text()
    feb.write_text("preserved")
    assert assistant.main() == 0
    assert feb.read_text() == "preserved"


def test_all_lastfm_months_csv_without_network(tmp_path):
    source = tmp_path / "history.csv"
    source.write_text("artist,title,timestamp\nArtist,Song,2024-01-31T23:59:00Z\n"
                      "Artist,Song,2024-02-01T00:00:00Z\n")
    args = SimpleNamespace(stats_timezone="Europe/Amsterdam", lastfm_file=source, dry_run=False)
    def forbidden(*args):
        pytest.fail("No network")
    config = tmp_path / "config"
    reports.export_report(config, ("monthly", "all", "lastfm"), args, forbidden)
    directory = config / "stats"
    assert sorted(p.name for p in directory.glob("lastfm-*.html")) == ["lastfm-csv-monthly-2024-02.html"]
    assert '<div class="hero">2</div>' in (directory / "lastfm-csv-monthly-2024-02.html").read_text()


def test_all_limusic_months_reconcile_each_pair_without_double_counts(tmp_path):
    path = tmp_path / "limusic.sqlite"
    def stamp(month):
        return int(datetime(2024, month, 5, tzinfo=timezone.utc).timestamp())
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE listens(video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs(video_id TEXT PRIMARY KEY, song_json TEXT)")
        for i, name in enumerate(("Old name", "New name", "New name"), 1):
            ident = str(i)
            song = {"title": "Song", "artists": name,
                    "artist_runs": [{"text": name, "id": "UCsame"}]}
            db.execute("INSERT INTO listen_songs VALUES (?,?)", (ident, json.dumps(song)))
            db.execute("INSERT INTO listens VALUES (?,?,?)", (ident, stamp(i), 3600))
    original = path.read_bytes()
    args = SimpleNamespace(stats_timezone="UTC", limusic_db=path, dry_run=False)
    def forbidden(*args):
        pytest.fail("No network")
    config = tmp_path / "config"
    reports.export_report(config, ("monthly", "all", "limusic"), args, forbidden)
    directory = config / "stats"
    for month in (2, 3):
        page = (directory / f"limusic-monthly-2024-{month:02d}.html").read_text()
        assert '<span>Artist overlap</span><strong>100.0%</strong>' in page
        assert '<span>Artists</span><strong>1</strong>' in page
        assert '<span>Listening time</span><strong>1.0 h</strong>' in page
        assert '<div class="hero">1</div>' in page
    assert path.read_bytes() == original


def test_all_months_failed_history_does_not_publish(tmp_path):
    def interrupted(*args):
        yield (1704067200, "Song", ["Artist"], "", None)
        raise DownloadError("history failed")
    args = SimpleNamespace(stats_timezone="UTC", dry_run=False)
    with pytest.raises(DownloadError, match="history failed"):
        reports.export_report(tmp_path, ("monthly", "all", "lastfm"), args, interrupted)
    assert not (tmp_path / "stats").exists()


@pytest.mark.parametrize("source,flag", [("lastfm", "limusic_db"), ("limusic", "lastfm_file"),
                                         ("listenbrainz", "lastfm_file")])
def test_all_months_reject_wrong_source_file(tmp_path, source, flag):
    args = SimpleNamespace(stats_timezone="UTC", dry_run=False, **{flag: tmp_path / "wrong"})
    with pytest.raises(DownloadError, match="source matching"):
        reports.export_report(tmp_path, ("monthly", "all", source), args, None)
    assert not (tmp_path / "stats").exists()


@pytest.mark.parametrize("source", ["Last.fm", "Last.fm CSV", "Limusic", "ListenBrainz",
                                   "ListenBrainz ZIP", "ListenBrainz live sample"])
@pytest.mark.parametrize("kind,label,start,end,previous_start", [
    ("weekly", "2024-W01", date(2024, 1, 1), date(2024, 1, 8), date(2023, 12, 25)),
    ("monthly", "2024-01", date(2024, 1, 1), date(2024, 2, 1), date(2023, 12, 1)),
    ("yearly", "2024", date(2024, 1, 1), date(2025, 1, 1), date(2023, 1, 1)),
])
def test_report_svg_bar_geometry_all_sources_and_periods(source, kind, label, start, end, previous_start):
    import re
    from xml.etree import ElementTree
    before, current = reports.PeriodStats(), reports.PeriodStats()
    for hour, artist, count in [(0, "A", 5), (1, "B", 1)]:
        stamp = int(datetime(2024, 1, 1, hour, tzinfo=timezone.utc).timestamp())
        for _ in range(count):
            current.add((stamp, "Song", [artist], "", None), timezone.utc, lambda *args: ())
    page = reports.render_report(kind, label, source, "UTC", previous_start,
                                 start, end, False, before, current)
    svg = [ElementTree.fromstring(x) for x in re.findall(r"<svg\b.*?</svg>", page)]
    assert svg and 'style="width:' not in page and 'style="height:' not in page
    assert all(x.attrib["viewBox"] == "0 0 100 100" for x in svg)
    fills = [(x.attrib["height"], x[-1].attrib) for x in svg]
    horizontal = [float(rect["width"]) for height, rect in fills if height == "8"]
    vertical = [(float(rect["y"]), float(rect["height"])) for height, rect in fills if height == "132"]
    assert {0, 20, 100}.issubset(horizontal)
    assert {(100, 0), (80, 20), (0, 100)}.issubset(vertical)
    assert all(0 <= y <= 100 and 0 <= h <= 100 and abs(y + h - 100) < 0.0002 for y, h in vertical)
    assert all(rect["fill"] == "#74e0bd" for _, rect in fills)



@pytest.mark.parametrize("source", ["Last.fm CSV", "Last.fm", "Limusic", "ListenBrainz", "ListenBrainz live sample"])
def test_period_taste_prose_all_sources(source):
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    current.add((1704067200, "Song & More", ["Artist <one>"], "Album", None),
                timezone.utc, lambda *_: ["Rock"])
    html = reports.render_report("monthly", "2024-01", source, "UTC", date(2023, 12, 1),
                                 date(2024, 1, 1), date(2024, 2, 1), False, previous, current)
    prose = html.split("<h3>Musical taste this period</h3>", 1)[1].split("</section>", 1)[0]
    assert "Rock" in prose and "Song &amp; More" in prose and "Artist &lt;one&gt;" in prose
    assert "100.0%" in prose
    assert "No comparable previous-period artist data" in prose
    assert "limited" in reports.period_taste_prose(current, previous, comparison_limited=True)
    assert "unavailable" in reports.period_taste_prose(previous, current)


@pytest.mark.parametrize("source", ["Last.fm", "Last.fm CSV", "ListenBrainz", "ListenBrainz ZIP",
                                    "ListenBrainz live sample", "Limusic"])
@pytest.mark.parametrize("kind,label,end", [("weekly", "2024-W01", date(2024, 1, 8)),
                                           ("monthly", "2024-01", date(2024, 2, 1)),
                                           ("yearly", "2024", date(2025, 1, 1))])
def test_free_ranking_sizes_include_all_observed_items(source, kind, label, end):
    import base64
    import hashlib
    import re

    previous, current = reports.PeriodStats(), reports.PeriodStats()
    for i in range(37):
        artist = f"Artist {i:02d}"
        album = f"Album {i:02d}"
        title = "</script><script>alert(1)</script>" if i == 36 else f"Track {i:02d}"
        for _ in range(i + 1):
            current.add((1704067200, title, [artist], album, None),
                        timezone.utc, lambda *_: [f"Genre {i:02d}"])
    page = reports.render_report(kind, label, source, "UTC", date(2023, 12, 1),
                                 date(2024, 1, 1), end, False, previous, current)
    data = json.loads(re.search(r'<script type="application/json" id="ranking-data">(.*?)</script>',
                                page, re.S).group(1))
    assert set(data) == {"artist", "album", "track", "genre"}
    for category, rows in data.items():
        assert len(rows) == 37
        assert [row[1] for row in rows] == list(range(37, 0, -1))
        section = page.split(f'<section data-ranking="{category}">', 1)[1].split("</section>", 1)[0]
        assert 'min="1" max="37" step="1" value="10"' in section
        assert 'class="ranking-all">All</button>' in section
        assert section.count('class="barrow"') == 10
    assert "</script><script>alert(1)</script>" not in page
    assert "</script><script>alert(1)</script>" in data["track"][0][0]
    script = re.search(r'<script>(.*?)</script>', page, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    assert f"script-src 'sha256-{digest}'" in page
    assert script == reports.RANKING_SCRIPT


def test_large_ranking_report_stays_in_overview(tmp_path):
    previous, current = reports.PeriodStats(), reports.PeriodStats()
    current.add((1704067200, "Song", ["Artist"], "Album", None), timezone.utc, lambda *_: ())
    page = reports.render_report("monthly", "2024-01", "Last.fm", "UTC", date(2023, 12, 1),
                                 date(2024, 1, 1), date(2024, 2, 1), False, previous, current)
    # Pad the inert payload to exercise the index reader's bounded-prefix path.
    page = page.replace('id="ranking-data">', 'id="ranking-data">' + " " * (2 * 1024 * 1024), 1)
    path = tmp_path / "large.html"
    path.write_text(page, encoding="utf-8")
    info = reports.overview_report(path)
    assert info["plays"] == 1 and info["Artists"] == 1
    unrelated = tmp_path / "unrelated.html"
    unrelated.write_text("x" * (2 * 1024 * 1024 + 1), encoding="utf-8")
    assert reports.overview_report(unrelated) is None
    with pytest.raises(ValueError):
        reports.read_report_html(path)
