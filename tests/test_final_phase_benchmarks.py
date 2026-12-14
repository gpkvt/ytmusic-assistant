"""Final dashboard phase timing is independent of graph sampling."""
import io
import sys
import time

import pytest

import ytmusic_download as dl


@pytest.fixture
def operation(monkeypatch):
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    overall = dl.Progress("Overall progress")
    overall.application_label = "ytmusic-assistant test"
    overall.started = 100.0
    overall.stream = stderr
    overall.stats_refreshed_at = 100.0
    overall.collection_snapshot = dict(cached_audio_records=1300, song_title_credit_pairs=1234,
                                       album_credit_title_year_groups=57, artist_names=42,
                                       distinct_genres=17)
    overall.taste_snapshot = dict(
        prose="Rock and pop are leading genres.",
        consumption=[dict(label="Last.fm", count=4321, unit="scrobbles")],
        daily=[("2026-12-13", {"Last.fm": 15})],
        tags=[("Genres", [("Rock", 100)]), ("Artists", [("Example Artist", 80)]),
              ("Songs", [("Example Song", 60)]), ("Albums", [("Example Album", 40)])],
    )
    monkeypatch.setattr(dl, "collection_progress_snapshot",
                        lambda: overall.collection_snapshot or {})
    monkeypatch.setattr(dl, "taste_progress_snapshot",
                        lambda: overall.taste_snapshot or {})
    root = dl.Progress("Ready")
    root.stream = stderr
    monkeypatch.setattr(dl.Progress, "_operation", overall)
    monkeypatch.setattr(dl.Progress, "_session_root", root)
    monkeypatch.setattr(dl.Progress, "_current", root)
    monkeypatch.setattr(dl.Progress, "_visible", False)
    monkeypatch.setattr(dl.Progress, "_key_state", None)
    with dl.SessionMessageHistory() as history:
        overall.diagnostics = history
        yield root, overall, clock, stdout, stderr


def test_phase_benchmarks_count_fresh_work_only(operation):
    root, overall, clock, _, _ = operation
    dl.Progress.plan_phases(("Discovery", "Check", "Transfer", "Finish"))
    dl.Progress.mark_restored_phase("Discovery")
    dl.Progress.start_phase("Check", phase_rate=True)
    primary = dl.Progress("Checking tracks", phase_rate=True)
    primary.rate_phase_scope = overall.rate_phase_scope
    primary.stream = root.stream
    primary.restore_completed(20)
    primary.advance(10)
    auxiliary = dl.Progress("Probe")
    auxiliary.stream = root.stream
    auxiliary.advance(999)
    clock[0] += 5
    dl.Progress.start_phase("Transfer")
    transfer = dl.Progress("Transfer")
    transfer.stream = root.stream
    dl.Progress._current = transfer
    transfer.advance(4)
    clock[0] += 10
    overall.finish_phase_benchmark()
    rows = overall.phase_benchmarks
    assert rows[0]["restored"] and not rows[0]["visited"]
    assert rows[1]["count"] == 10 and rows[1]["seconds"] == 5
    assert rows[2]["count"] == 4 and rows[2]["seconds"] == 10
    assert not rows[3]["visited"]
    report = "\n".join(overall.phase_benchmark_lines(80))
    assert "restored (not timed)" in report
    assert "120.0/min" in report and "24.0/min" in report
    assert "not run" in report and "999" not in report


def test_repeated_phase_visits_and_unsampled_work(operation):
    root, overall, clock, _, _ = operation
    dl.Progress.plan_phases(("First", "Second"))
    dl.Progress.start_phase("First")
    clock[0] += .2
    dl.Progress.start_phase("Second")
    clock[0] += .3
    dl.Progress.start_phase("First")
    clock[0] += .4
    overall.finish_phase_benchmark()
    assert overall.phase_benchmarks[0]["seconds"] == pytest.approx(.6)
    assert overall.phase_benchmarks[1]["seconds"] == pytest.approx(.3)
    assert "/min" not in "\n".join(overall.phase_benchmark_lines(80))


def test_full_final_layout_and_scrollback(operation):
    root, overall, clock, stdout, stderr = operation
    names = tuple(f"Phase {i:02}" for i in range(25))
    dl.Progress.plan_phases(names)
    for name in names:
        dl.Progress.start_phase(name)
        clock[0] += 1
    overall.result_summary = "Playlist cleanup: 24 removed | 8 updated"
    live = root.dashboard_lines(160, 45)
    live_stats = [line.split(" ╎ ", 1)[0] for line in live[:-1]]
    root.session_exit_code = 0
    root.session_status = "done"
    dl.progress_print("Example warning", file=sys.stderr)
    root.write_final_report(160, 45)
    output = stdout.getvalue().splitlines()
    assert "Music collection (cached local metadata)" in output[1] and "Playlist cleanup:" in output[1]
    assert "Songs (title/credits): 1,234" in output[2] and "24 removed | 8 updated" in output[2]
    assert "Albums: 57" in output[3] and "Artists: 42" in output[3] and "exit 0" in output[3]
    assert "Phase benchmarks" in output[4]
    assert [line.split(" ╎ ", 1)[0] for line in output[1:1 + len(live_stats)]] == live_stats
    assert len(output) > 25
    assert all(any(name in line for line in output[:-1]) for name in names)
    assert output[-1].startswith("<14>1 ") and " stderr - " in output[-1]
    assert "Example warning" in output[-1]
    assert any("Genres: 17" in line for line in output)
    assert any("Musical taste" in line for line in output)
    assert any("Last.fm: 4,321 scrobbles" in line for line in output)
    assert not any("Daily UTC" in line for line in output)
    assert any("Genre tags" in line and "Rock" in line for line in output)
    assert all(any(category + " tags" in line for line in output)
               for category in ("Artist", "Song", "Album"))
    assert stderr.getvalue() == ""


def test_direct_scope_benchmark_ignores_nested_count(operation):
    root, overall, clock, _, _ = operation
    scope = dl.Progress("Catalogue")
    scope.stream = root.stream
    overall.phase_benchmarks.append(overall.new_phase_benchmark(scope.title))
    overall.begin_phase_benchmark(0, owner=scope)
    dl.Progress._current = scope
    scope.advance(5)
    nested = dl.Progress("Auxiliary")
    nested.stream = root.stream
    dl.Progress._current = nested
    nested.advance(50)
    clock[0] += 2
    overall.finish_phase_benchmark()
    assert overall.phase_benchmarks[0]["count"] == 5
    assert "150.0/min" in "\n".join(overall.phase_benchmark_lines(80))


def test_narrow_stacked_layout_and_unavailable_counts(operation, monkeypatch):
    root, overall, _, _, _ = operation
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    overall.stats_refreshed_at = None
    overall.collection_snapshot = None
    root.session_exit_code = 130
    root.session_status = "interrupted"
    dl.Progress.plan_phases(("A rather long phase name that wraps",))
    rows, offset = root.final_report_layout(32, 8)
    lines = [line for line, _ in rows]
    assert offset == 0
    assert not any("Songs:" in line or "Artists:" in line for line in lines)
    assert not any("Music collection" in line for line in lines)
    assert sum("exit 130" in line for line in lines) == 1
    assert any("not run" in line for line in lines)
    assert all(dl.terminal_cells(line) <= 32 for line in lines)


def test_peak_is_independent_of_graph_reset_and_durations_are_proportional(operation, monkeypatch):
    root, overall, clock, _, _ = operation
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 1.0)
    dl.Progress.plan_phases(("First", "Second"))
    dl.Progress.start_phase("First", phase_rate=True)
    primary = dl.Progress("Primary", phase_rate=True)
    primary.rate_phase_scope = overall.rate_phase_scope
    primary.stream = root.stream
    primary.advance(10)
    clock[0] += 1
    root.sample_throughput()
    overall.rate_samples.clear()
    primary.advance(2)
    clock[0] += 1
    dl.Progress.start_phase("Second")
    clock[0] += 6
    overall.finish_phase_benchmark()
    rows = overall.phase_benchmarks
    assert rows[0]["peak"] == 600
    assert rows[1]["peak"] is None
    text = "\n".join(overall.phase_benchmark_lines(80))
    assert "Avg 360.0/min" in text
    assert "Peak 600.0/min" in text
    assert "25%" in text and "75%" in text


def test_interrupted_last_phase_and_unstarted_phase(operation):
    root, overall, clock, stdout, stderr = operation
    dl.Progress.plan_phases(("Finished", "Interrupted", "Unstarted"))
    dl.Progress.start_phase("Finished")
    clock[0] += 1
    dl.Progress.start_phase("Interrupted")
    clock[0] += 2
    root.session_exit_code = 130
    root.write_final_report(120, 10)
    assert overall.phase_benchmarks[1]["outcome"] == "interrupted"
    text = stdout.getvalue()
    assert "interrupted" in text
    assert "not run" in text
    assert text.count("exit 130") == 1
    assert stderr.getvalue() == ""


def test_final_graph_disabled_retains_full_width_stats(operation, monkeypatch):
    root, overall, _, _, _ = operation
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", "off")
    live = root.dashboard_lines(160, 45)
    root.session_exit_code = 0
    rows, offset = root.final_report_layout(160, 45)
    assert offset == 0
    assert [line for line, _ in rows[1:1 + len(live)]] == live
    assert any(kind == "summary" and "exit 0" in line for line, kind in rows)
