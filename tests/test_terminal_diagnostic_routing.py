"""Regression coverage for permanent diagnostic and transient progress routing."""

import io
import sys
import urllib.error
import urllib.request
from contextlib import nullcontext
from unittest.mock import Mock

import ytmusic_download as download


def test_stderr_and_warning_statuses_do_not_replace_worker(monkeypatch):
    worker = Mock()
    emit = Mock()
    monkeypatch.setattr(download.Progress, "_current", worker)
    monkeypatch.setattr(download, "progress_print", emit)
    monkeypatch.setattr(download, "VERBOSE_DOWNLOADS", False, raising=False)

    download.progress_status("Current track")
    download.progress_status("Starting local model", file=sys.stderr)
    download.progress_status("Warning: provider fallback")
    download.progress_status("Error: provider unavailable")

    worker.note.assert_called_once_with("Current track")
    assert emit.call_count == 3
    assert emit.call_args_list[0].kwargs["file"] is sys.stderr


def test_live_diagnostics_stay_above_footer_without_replacing_current_work(monkeypatch):
    progress = download.Progress
    with progress.operation():
        root = progress("Working")
        root.stream = sys.stderr
        root.item = "Current track"
        with download.SessionMessageHistory() as history, monkeypatch.context() as patch:
            progress._operation.diagnostics = history
            patch.setattr(progress, "_current", root)
            patch.setattr(progress, "_session_root", root)
            patch.setattr(root, "terminal_width", lambda: 120)
            patch.setattr(root, "sample_throughput", lambda: None)
            patch.setattr(root, "dashboard_lines", lambda *_: [])
            patch.setattr(root, "application_header_rows", lambda *_: 1)
            patch.setattr(root, "application_header", lambda *_, **kw: "Application")
            patch.setattr(root, "phase_lines", lambda *_: ["Working", "Current track"])
            patch.setattr(root, "overall_line", lambda *_: "Overall")

            download.status_print("info", "Starting local model: model.gguf", file=sys.stderr)
            download.status_print("warning", "MusicBrainz: HTTP 503; using genre fallback.",
                                  file=sys.stderr)
            download.progress_status("Provider unavailable", file=sys.stderr)
            rows = root.render_lines(120, 24)
            assert root.item == "Current track"
            assert rows[:3] == ["Application", "Working", "Current track"]
            assert all(not row for row in rows[3:17])
            assert rows[17] == "─" * 120
            assert all(not row for row in rows[18:-4])
            assert "Starting local model: model.gguf" in rows[-4]
            assert "MusicBrainz: HTTP 503; using genre fallback." in rows[-3]
            assert "Provider unavailable" in rows[-2]
            assert rows[-1] == "Overall"
            records = [line for _, line in history.syslog_records()]
            assert len(records) == 3
            assert all(" stderr - " in line for line in records)
            assert records[1].startswith("<12>1 ")


def test_standalone_stderr_info_is_retained_once(capsys):
    with download.Progress.operation():
        download.status_print("info", "Starting local model: model.gguf", file=sys.stderr)
        messages = download.Progress._operation.diagnostics
        assert len(messages) == 1
        assert "Starting local model: model.gguf" in messages[0]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Starting local model: model.gguf" in captured.err


def test_musicbrainz_http_fallback_is_stderr(monkeypatch, tmp_path, capsys):
    (tmp_path / "musicbrainz-contact").write_text("test@example.invalid", encoding="utf-8")
    resolver = object.__new__(download.MusicGenreResolver)
    resolver.config = tmp_path
    resolver.requests = {}
    resolver.cooldown = 0

    monkeypatch.setattr(download, "provider_request_slot", lambda *_: nullcontext())
    monkeypatch.setattr(download, "measured_request", lambda *_: nullcontext())
    opener = Mock()
    opener.open.side_effect = urllib.error.HTTPError(
        "https://musicbrainz.org", 503, "Unavailable", {}, io.BytesIO())
    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: opener)

    assert resolver.request("release", {"query": "example"}) == {}
    assert resolver.offline
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "MusicBrainz: HTTP 503; using genre fallback." in captured.err


def test_catalogue_resume_announcements_are_stderr(monkeypatch, capsys):
    # All results are restored; no provider call or real authentication.
    monkeypatch.setattr(download, "catalogue_results", lambda *a, **kw: (item for item in ()))
    saved = {"title": "Example", "tracks": []}
    work = Mock()
    work.get.return_value = saved
    monkeypatch.setattr(download, "operation_resume_work", lambda: work)
    assert list(download.operation_catalogue_results(
        None, ["album"], "Matching catalogue tracks", Mock(), str,
        "metadata-release", str)) == [("album", saved)]
    assert list(download.operation_catalogue_results(
        None, ["album"], "Reading matched releases", Mock(), str,
        "metadata-release", str)) == [("album", saved)]
    work.get.return_value = []
    item = (("artist", "song"), "context")
    assert list(download.resume_search_results(
        None, [item], "Matching loose songs", Mock(), str, work,
        "search", "evidence")) == [(item, [])]

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Matching catalogue tracks: restored 1 saved lookups." in captured.err
    assert "Reading matched releases: restored 1 saved lookups." in captured.err
    assert "Matching loose songs: restored 1/1 saved lookups." in captured.err


def test_resume_phase_and_cache_fallback_diagnostics_are_stderr(capsys, tmp_path):
    download.resume_skip_phase("Reading matched releases")
    cache = download.AudioTagCache(root=tmp_path)
    cache.warn()
    cache.warn()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Resume: skipping completed phase — Reading matched releases." in captured.err
    assert captured.err.count("Audio tag cache unavailable; reading audio directly.") == 1
