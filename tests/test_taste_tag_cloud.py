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


def test_overall_cloud_balances_services_not_play_counts():
    first = {"music_entries": 100000, "top_artists": [
        {"name": "Shared Artist", "count": 10000}, {"name": "Last.fm Artist", "count": 5000}]}
    second = {"music_entries": 20, "top_artists": [
        {"name": "shared artist", "count": 10}, {"name": "Limusic Artist", "count": 10}]}
    third = {"music_entries": 2, "top_artists": [{"name": "ListenBrainz Artist", "count": 2}]}
    profiles = [profile("lastfm-live", "all-time", first), profile("limusic", "all-time", second),
                profile("listenbrainz", "recent", third)]
    combined, sources = reports.overall_taste_clouds(profiles)
    rows, services = combined["top_artists"]
    scores = {name.casefold(): value for name, value in rows}
    assert services == ("Last.fm", "Limusic", "ListenBrainz")
    assert scores["shared artist"] == pytest.approx(200 / 3)
    assert scores["limusic artist"] == pytest.approx(100 / 3)
    assert scores["listenbrainz artist"] == pytest.approx(100 / 3)
    assert scores["last.fm artist"] == pytest.approx(50 / 3)
    assert len(sources) == 3
    assert reports.overall_taste_clouds(list(reversed(profiles))) == (combined, sources)


def test_overall_chooses_one_history_and_one_loved_profile_per_service():
    def artists(*rows):
        return {"music_entries": 100, "top_artists": [
            {"name": name, "count": count} for name, count in rows]}

    old = profile("lastfm-csv", "all-time", artists(("Old CSV", 100)))
    old["checked"] = 1
    current = profile("lastfm-live", "all-time", artists(("Shared", 10), ("Listening", 5)))
    current["checked"] = 2
    recent = profile("lastfm-live", "recent", artists(("Recent only", 100)))
    recent["checked"] = 3
    loved = profile("lastfm-live", "loved", artists(("Loved only", 5), ("Shared", 5)))
    hated = profile("listenbrainz", "hated", artists(("Hated only", 100)))
    window = profile("limusic", "last-30-days", artists(("Window only", 100)))
    broad = profile("limusic", "all-time", artists(("Shared", 100)))
    combined, sources = reports.overall_taste_clouds([old, current, recent, loved, hated, window, broad])
    rows, services = combined["top_artists"]
    assert dict(rows) == {"Shared": 100.0, "Loved only": 50.0, "Listening": 25.0}
    assert services == ("Last.fm", "Limusic")
    assert len(sources) == 3
    assert not any("CSV" in source or "Recent" in source or "Hated" in source for source in sources)


def test_overall_song_identity_and_membership_and_missing_categories():
    first = {"music_entries": 10, "loved_history_entries": 50, "top_songs": [
        {"name": "Same title", "artist": "Artist A", "count": 1, "scrobbles": 1000},
        {"name": "Same title", "artist": "Artist B", "count": 1, "scrobbles": 0}]}
    second = {"music_entries": 3, "top_songs": [
        {"name": "SAME TITLE", "artist": "artist a", "count": 3}]}
    hated = {"music_entries": 1, "top_songs": [
        {"name": "Hated only", "artist": "Artist C", "count": 1}]}
    profiles = [profile("lastfm-live", "loved", first), profile("listenbrainz", "recent", second),
                profile("listenbrainz", "hated", hated), profile("limusic", "all-time", {"music_entries": 3})]
    combined, _ = reports.overall_taste_clouds(profiles)
    rows, services = combined["top_songs"]
    assert {name.casefold(): score for name, score in rows} == {
        "same title — artist a": 100.0, "same title — artist b": 50.0}
    assert services == ("Last.fm", "ListenBrainz")
    assert combined["top_genres"] == ([], ())
    html = reports.render_taste_cloud(profiles)
    overall = html.split('<article class="profile overall" id="overall">')[1].split("</article>")[0]
    assert "Relative taste score (0–100), not plays" in overall
    assert "<small>100.0</small>" in overall
    assert "Hated only" not in overall
    assert "1,000" not in overall
    assert "No cached tags" in overall
    assert html.index('id="overall"') < html.index('id="profile-1"')
    assert reports.taste_cloud_info(html) == 4


def test_artist_dislikes_are_soft_capped_nonstacking_and_only_affect_artists():
    positive = summary()
    positive["top_artists"] = [{"name": "Artist A", "count": 10},
                               {"name": "Artist B", "count": 9},
                               {"name": "Artist C", "count": 8}]
    limusic = {"music_entries": 12, "distinct_disliked_artist_songs": True,
               "top_artists": [{"name": "artist a", "count": 6},
                               {"name": "Artist B", "count": 1},
                               {"name": "Negative only", "count": 5}]}
    listenbrainz = {"music_entries": 4, "distinct_disliked_artist_songs": True,
                    "top_artists": [{"name": "ARTIST A", "count": 3},
                                    {"name": "Artist B", "count": 1}]}
    source = profile("lastfm-live", "all-time", positive)
    profiles = [source, profile("limusic", "hated", limusic),
                profile("listenbrainz", "hated", listenbrainz)]
    adjusted, _ = reports.overall_taste_clouds(profiles)
    original, _ = reports.overall_taste_clouds([source])
    assert adjusted["top_artists"][0] == [
        ("Artist B", 85.5), ("Artist C", 80.0), ("Artist A", 75.0)]
    assert all(adjusted[key] == original[key] for key in ("top_songs", "top_albums", "top_genres"))
    assert adjusted["top_artists"][1] == ("Last.fm",)
    assert "Soft artist penalties" in reports.render_taste_cloud(profiles)
    assert reports.overall_taste_clouds(list(reversed(profiles)))[0] == adjusted


def test_overall_hated_only_and_empty_profiles():
    profiles = [profile("listenbrainz", "hated"), profile("limusic", "all-time", {"music_entries": 0})]
    combined, sources = reports.overall_taste_clouds(profiles)
    assert not sources
    assert all(rows == [] and services == () for rows, services in combined.values())
    assert "No positive cached profiles available." in reports.render_taste_cloud(profiles)


def test_overall_bounded_leaders_unicode_and_no_duplicate_service_votes():
    first = {"music_entries": 10, "top_genres": [{"name": "ＲＯＣＫ", "count": 10},
                                                  {"name": "rock", "count": 8}]}
    second = {"music_entries": 5, "top_genres": [{"name": "Rock", "count": 5}]}
    combined, _ = reports.overall_taste_clouds([profile("lastfm-live", "recent", first),
                                                profile("listenbrainz", "export-history", second)])
    assert len(combined["top_genres"][0]) == 1
    assert combined["top_genres"][0][0][1] == 100



def test_taste_prose_uses_positive_normalized_leaders_and_escapes(tmp_path):
    profiles = [profile("lastfm-live", "recent"),
                profile("listenbrainz", "hated", {"music_entries": 1, "top_songs": [
                    {"name": "Hated only", "artist": "Artist", "count": 1}]})]
    html = reports.render_taste_cloud(profiles)
    prose = html.split('<p id="taste-prose-v1">', 1)[1].split("</p>", 1)[0]
    assert "Rock &amp; Roll" in prose and "Jazz" in prose
    assert "Song — Artist" in prose and "Album — Artist" in prose
    assert "&lt;script&gt;" in prose and "<script>" not in prose
    assert "Hated only" not in prose
    assert "not summed plays" in prose
    output = tmp_path / "taste-cloud.html"
    output.write_text(html)
    reports.export_overview(tmp_path)
    index = (tmp_path / "index.html").read_text()
    assert "Musical taste in words" in index and "Rock &amp; Roll" in index
    assert "<script>" not in index and "Hated only" not in index
    assert 'class="tag tier-' not in index


def test_taste_prose_missing_positive_evidence():
    combined, _ = reports.overall_taste_clouds([
        profile("listenbrainz", "hated"), profile("limusic", "all-time", {"music_entries": 0})])
    assert reports.overall_taste_prose(combined) == "No positive ranked taste evidence is available in the saved profiles."



def test_cached_consumption_separates_services_and_excludes_feedback():
    profiles = [
        profile("lastfm-live", "recent", {"music_entries": 300}),
        profile("lastfm-csv", "all-time", {"music_entries": 1200, "distinct_songs": 100}),
        profile("lastfm-live", "loved", {"music_entries": 20}),
        profile("listenbrainz", "recent", {"music_entries": 100, "bounded_live_sample": True}),
        profile("listenbrainz", "hated", {"music_entries": 9}),
        profile("limusic", "all-time", {"music_entries": 500, "listening_seconds": 7200}),
        profile("limusic", "last-30-days", {"music_entries": 100, "listening_seconds": 100}),
    ]
    assert reports.cached_consumption_rows(profiles) == [
        {"label": "Last.fm (all-time)", "count": 1200, "unit": "scrobbles", "distinct_songs": 100},
        {"label": "Limusic (all-time)", "count": 500, "unit": "music plays", "listening_hours": 2.0},
        {"label": "ListenBrainz (bounded sample)", "count": 100, "unit": "listens"},
    ]


def test_cached_daily_rows_select_newest_dated_snapshot_and_never_sum():
    def dated(source, scope, checked, counts, end="2026-12-12"):
        result = profile(source, scope, {"daily_utc_end": end,
                                         "daily_music_entries_utc": counts})
        result["checked"] = checked
        return result

    profiles = [
        dated("lastfm-live", "all-time", 1, {"2026-12-12": 20}),
        dated("lastfm-csv", "recent", 2, {"2026-12-12": 10}),
        dated("lastfm-live", "loved", 3, {"2026-12-12": 100}),
        dated("listenbrainz", "recent", 2, {"2026-12-11": 4}),
        dated("limusic", "last-30-days", 1, {"2026-12-12": 5, "2026-12-01": 100}),
        profile("limusic", "all-time"),
    ]
    rows = reports.cached_daily_rows(profiles)
    assert len(rows) == 7
    assert rows[:2] == [
        ("2026-12-12", {"Last.fm": 10, "Limusic": 5}),
        ("2026-12-11", {"ListenBrainz": 4}),
    ]
    assert rows[2:] == [(f"2026-12-{day:02d}", {}) for day in range(10, 5, -1)]
    assert reports.cached_daily_rows([profile("lastfm-live", "all-time")]) == []
