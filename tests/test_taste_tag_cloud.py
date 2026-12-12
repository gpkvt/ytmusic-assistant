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
    assert "background:#111719;color:#edf4f1" in html
    assert "border-top:5px solid #63d8b8" in html
    assert reports.TASTE_CLOUD_MARKER in html
    assert "prefers-color-scheme" not in html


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
    index = output.parent / "index.html"
    assert index.is_file()
    assert 'href="./taste.html"' in index.read_text()
    assert 'href="./index.html"' in output.read_text()
    assert events[-1][1] == {"path": str(output), "preview": False, "profiles": 2,
                             "overview": str(index), "retired_clouds": 0}
    assert (config / "taste.sqlite3").read_bytes() == original
    assert not (config / "sqlite-write.lock").exists()
    with sqlite3.connect(config / "taste.sqlite3") as db:
        data = summary()
        data["music_entries"] = 777
        db.execute("UPDATE taste_profiles SET summary=?", (json.dumps(data),))
    reports.export_report(config, plan, args, unexpected)
    assert "777 music entries" in output.read_text()
    assert sorted(p.name for p in output.parent.glob("*.html")) == ["index.html", "taste.html"]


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


def test_rebuild_indexes_legacy_cloud_and_custom_filenames(tmp_path):
    html = reports.render_taste_cloud([profile("lastfm-live", "loved"), profile("listenbrainz", "hated")])
    html = html.replace(reports.TASTE_CLOUD_MARKER + "\n", "").replace('<a href="./index.html">All reports</a>', "")
    legacy = tmp_path / "old & taste.htm"
    legacy.write_text(html)
    (tmp_path / "linked.html").symlink_to(legacy)
    (tmp_path / "unrelated.html").write_text("<title>Your music taste · Tag cloud</title>")
    subdir = tmp_path / "other"
    subdir.mkdir()
    (subdir / "hidden.html").write_text(html)
    result = reports.export_overview(tmp_path, preview=True)
    assert result["reports"] == 0 and result["taste_clouds"] == 1
    assert not (tmp_path / "index.html").exists()
    result = reports.export_overview(tmp_path)
    assert result["taste_clouds"] == 1
    index = tmp_path / "index.html"
    page = index.read_text()
    assert "Music taste tag cloud" in page
    assert 'href="./old%20%26%20taste.htm"' in page
    assert "2 cached profiles" in page
    assert "linked.html" not in page and "unrelated.html" not in page and "hidden.html" not in page
    assert "Rock &amp; Roll" not in page
    assert legacy.read_text() == html
    legacy.unlink()
    assert reports.export_overview(tmp_path)["taste_clouds"] == 0
    assert 'href="./old%20%26%20taste.htm"' not in index.read_text()


def test_cloud_export_does_not_replace_unrelated_index(tmp_path, monkeypatch):
    config = config_with_profiles(tmp_path)
    index = tmp_path / "index.html"
    index.write_text("Personal website")
    output = tmp_path / "taste.html"
    events = []
    monkeypatch.setattr(reports, "record_json_result", lambda *args: events.append(args))
    reports.export_taste_cloud(config, SimpleNamespace(stats_output=output, dry_run=False))
    assert output.is_file()
    assert index.read_text() == "Personal website"
    assert events[-1][1]["overview"] is None


def test_index_filename_is_reserved(tmp_path):
    with pytest.raises(DownloadError, match="reserved"):
        reports.export_taste_cloud(tmp_path, SimpleNamespace(stats_output=tmp_path / "index.html", dry_run=False))
    assert not list(tmp_path.iterdir())


def test_single_default_cloud_retires_verified_timestamped_exports(tmp_path, monkeypatch):
    config = config_with_profiles(tmp_path)
    directory = config / "stats"
    directory.mkdir()
    original = reports.render_taste_cloud([profile("limusic", "all-time")])
    legacy = original.replace(reports.TASTE_CLOUD_MARKER + "\n", "")
    old = directory / "taste-cloud-20261210T123456Z.html"
    old.write_text(legacy)
    another = directory / "taste-cloud-20261211T123456Z.html"
    another.write_text(legacy)
    unrelated = directory / "taste-cloud-20261209T123456Z.html"
    unrelated.write_text("Personal file")
    custom = directory / "personal-copy.htm"
    custom.write_text(legacy)
    symlink = directory / "taste-cloud-20261208T123456Z.html"
    symlink.symlink_to(custom)
    hardlink = directory / "taste-cloud-20261207T123456Z.html"
    hardlink.hardlink_to(custom)
    managed_custom = directory / "previous-managed.html"
    managed_custom.write_text(original)
    args = SimpleNamespace(dry_run=True)
    reports.export_taste_cloud(config, args)
    assert old.exists() and another.exists()
    assert not (directory / "taste-cloud.html").exists()
    assert not (directory / "index.html").exists()

    args.dry_run = False
    events = []
    monkeypatch.setattr(reports, "record_json_result", lambda *args: events.append(args))
    reports.export_taste_cloud(config, args)
    current = directory / "taste-cloud.html"
    assert current.is_file()
    assert current.stat().st_mode & 0o077 == 0
    assert not old.exists() and not another.exists()
    assert unrelated.read_text() == "Personal file"
    assert custom.read_text() == legacy and symlink.is_symlink() and hardlink.exists()
    assert not managed_custom.exists()
    assert events[-1][1]["retired_clouds"] == 3
    index = directory / "index.html"
    assert index.read_text().count("Open taste tag cloud") == 1
    assert 'href="./taste-cloud.html"' in index.read_text()
    assert 'href="./personal-copy.htm"' not in index.read_text()
    reports.export_taste_cloud(config, args)
    assert events[-1][1]["retired_clouds"] == 0


def test_overview_links_only_one_legacy_cloud_without_deleting(tmp_path):
    import os
    html = reports.render_taste_cloud([profile("limusic", "all-time")])
    html = html.replace(reports.TASTE_CLOUD_MARKER + "\n", "")
    older = tmp_path / "older.html"
    newer = tmp_path / "newer.html"
    older.write_text(html)
    newer.write_text(html)
    os.utime(older, (100, 100))
    os.utime(newer, (200, 200))
    result = reports.export_overview(tmp_path)
    assert result["taste_clouds"] == 1
    index = (tmp_path / "index.html").read_text()
    assert 'href="./newer.html"' in index and 'href="./older.html"' not in index
    assert older.exists() and newer.exists()


def test_refuse_unrelated_cloud_target_and_preserve_legacy(tmp_path):
    config = config_with_profiles(tmp_path)
    output = tmp_path / "taste-cloud.html"
    output.write_text("Unrelated HTML")
    old = tmp_path / "taste-cloud-20261210T123456Z.html"
    old.write_text(reports.render_taste_cloud([profile("limusic", "all-time")]))
    with pytest.raises(DownloadError, match="unrelated taste cloud"):
        reports.export_taste_cloud(config, SimpleNamespace(stats_output=output, dry_run=False))
    assert output.read_text() == "Unrelated HTML"
    assert old.exists()
