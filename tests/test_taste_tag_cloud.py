from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3

import pytest

import ytmusic_reports as reports
from ytmusic_download import DownloadError, TASTE_SCHEMA


def summary():
    return {
        "music_entries": 300,
        "genre_coverage": {"present": 150, "total": 300},
        "top_genres": [{"name": "Rock & Roll", "count": 100}, {"name": "Jazz", "count": 25}],
        "top_artists": [{"name": "<script>alert(1)</script>", "count": 80}],
        "top_songs": [{"name": "Song", "artist": "Artist", "count": 7, "scrobbles": 42}],
        "top_albums": [{"name": "Album", "artist": "Artist", "count": 10}],
    }


def profile(source, scope, data=None):
    return {"source": source, "scope": scope, "checked": 0,
            "requested_count": None, "summary": data if data is not None else summary()}


def config_with_profiles(tmp_path):
    with sqlite3.connect(tmp_path / "taste.sqlite3") as db:
        for statement in TASTE_SCHEMA:
            db.execute(statement)
        for row in (profile("lastfm-live", "recent"), profile("limusic", "all-time")):
            db.execute("INSERT INTO taste_profiles VALUES (?, ?, ?, ?, ?)",
                       (row["source"], row["scope"], row["requested_count"],
                        row["checked"], json.dumps(row["summary"])))
    return tmp_path


@pytest.mark.parametrize("command", ["Generate taste tag cloud as HTML", "Export taste tag cloud",
                                    "Generate music taste tag cloud website"])
def test_plan(command):
    assert reports.report_plan(command) == ("taste-cloud", None, None)


def test_separate_weighted_clouds_and_escaped_metadata():
    html = reports.render_taste_cloud([profile("lastfm-live", "recent"),
                                       profile("limusic", "all-time")])
    assert html.count('class="profile"') == 2
    assert "Rock &amp; Roll" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>" not in html
    assert "font-size:2.80rem" in html and "font-size:1.87rem" in html
    assert "Scrobbles" in html and "Recorded music playback events" in html
    assert "300 music entries" in html
    assert "600 music entries" not in html
    assert "https://" not in html and "http://" not in html


def test_loved_scrobbles_and_negative_songs_are_separate():
    data = summary()
    data["loved_history_entries"] = 100
    html = reports.render_taste_cloud([profile("lastfm-live", "loved", data),
                                       profile("listenbrainz", "hated")])
    assert "Observed scrobbles of loved songs" in html
    assert "<small>42</small>" in html
    negative = html.split('<article class="profile negative"')[1].split("</article>")[0]
    assert "Hated-track entries, not plays" in negative
    assert "<h3>Songs</h3>" in negative
    assert "<h3>Artists</h3>" not in negative
    assert "<h3>Genres</h3>" not in negative
    assert "<h3>Albums</h3>" not in negative


def test_zero_counts_and_limit():
    data = summary()
    data["top_genres"] = [{"name": f"Genre {i}", "count": 0} for i in range(12)]
    rows = reports.taste_cloud_rows(data, "top_genres")
    assert len(rows) == 10
    html = reports.render_taste_cloud([profile("limusic", "all-time", data)])
    assert "font-size:0.94rem" in html
    assert "<small>0</small>" in html


def test_export_read_only_and_private(tmp_path, monkeypatch):
    config = config_with_profiles(tmp_path)
    output = tmp_path / "new" / "taste.html"
    original = (config / "taste.sqlite3").read_bytes()
    events = []
    monkeypatch.setattr(reports, "record_json_result", lambda *args: events.append(args))
    args = SimpleNamespace(stats_output=output, dry_run=True)
    plan = reports.report_plan("Generate taste tag cloud as HTML")

    def unexpected(*args):
        pytest.fail("Live source must not be accessed")

    reports.export_report(config, plan, args, unexpected)
    assert not output.parent.exists()
    assert events[-1][1]["preview"]
    args.dry_run = False
    reports.export_report(config, plan, args, unexpected)
    assert output.is_file()
    assert output.stat().st_mode & 0o077 == 0
    assert events[-1][1] == {"path": str(output), "preview": False, "profiles": 2}
    assert (config / "taste.sqlite3").read_bytes() == original
    assert not (config / "sqlite-write.lock").exists()
    previous = output.read_bytes()
    with pytest.raises(DownloadError, match="already exists"):
        reports.export_report(config, plan, args, unexpected)
    assert output.read_bytes() == previous


def test_missing_cache_is_not_created(tmp_path):
    args = SimpleNamespace(stats_output=tmp_path / "taste.html", dry_run=False)
    with pytest.raises(DownloadError, match="Refresh taste first"):
        reports.export_taste_cloud(tmp_path, args)
    assert not list(tmp_path.iterdir())


def test_invalid_source_options_and_corrupt_counts(tmp_path):
    with pytest.raises(DownloadError, match="source and timezone"):
        reports.export_taste_cloud(tmp_path, SimpleNamespace(lastfm_file=Path("data.csv"), dry_run=True))
    data = summary()
    data["top_genres"][0]["count"] = -1
    with pytest.raises(DownloadError, match="count"):
        reports.render_taste_cloud([profile("limusic", "all-time", data)])
