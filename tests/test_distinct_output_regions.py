"""The live layout keeps stdout and stderr separate and retains both histories."""

import io
import sys
import time

import pytest

from ytmusic_download import Progress, SessionMessageHistory, progress_print, terminal_status_marker


@pytest.fixture
def screen(monkeypatch):
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    overall = Progress("Overall progress")
    overall.application_label = "ytmusic-assistant test"
    overall.started = time.monotonic()
    root = Progress("Working")
    root.started = overall.started
    root.stream = stderr
    root.deferred_terminal_output = io.StringIO()
    monkeypatch.setattr(Progress, "_session_root", root)
    monkeypatch.setattr(Progress, "_operation", overall)
    monkeypatch.setattr(Progress, "_current", root)
    monkeypatch.setattr(Progress, "_visible", False)
    monkeypatch.setattr(Progress, "_key_state", None)
    monkeypatch.setattr(root, "terminal_width", lambda: 120)
    monkeypatch.setattr(root, "terminal_height", lambda: 52)
    monkeypatch.setattr(root, "sample_throughput", lambda: None)
    dashboard = ["Stats"] * 13 + ["─" * 120]
    monkeypatch.setattr(root, "dashboard_lines", lambda *args: dashboard)
    monkeypatch.setattr(root, "dashboard_layout", lambda *args: (dashboard, None, 0, 0))
    with SessionMessageHistory() as history:
        overall.diagnostics = history
        yield root, overall, stdout, stderr


def test_output_regions_do_not_mix_streams(screen):
    root, overall, _, _ = screen
    root.rows = ("Worker one", "Worker two")
    progress_print("Output report")
    progress_print("Diagnostic notice", file=sys.stderr)
    progress_print("Warning: provider fallback")
    rows = root.render_lines(120, 52)
    assert len(rows) == 52
    assert rows[14] == "─" * 120
    assert "Working" in rows[15]
    assert "Worker one" in rows[16]
    assert "Worker two" in rows[17]
    assert "Output report" in rows[15:31]
    assert rows[31] == "─" * 120
    assert rows[32:51][-2:] == ["⠿ Diagnostic notice", "⠿ Warning: provider fallback"]
    assert not any("Diagnostic notice" in row or "provider fallback" in row for row in rows[15:31])
    assert "Output report" not in rows[32:51]
    assert "Overall progress" in rows[-1]
    assert overall.diagnostics[:] == ["Output report", "⠿ Diagnostic notice", "Warning: provider fallback"]


def test_stderr_uses_remaining_height_and_full_history(screen):
    root, overall, _, _ = screen
    for i in range(50):
        progress_print(f"out {i}")
        progress_print(f"err {i}", file=sys.stderr)
    rows = root.render_lines(120, 52)
    assert rows[32:51] == [f"⠿ err {i}" for i in range(31, 50)]
    assert root._stdout_height == 16
    assert rows[31] == "─" * 120
    taller = root.render_lines(120, 72)
    assert taller[31] == rows[31]
    assert taller[32:71] == [f"⠿ err {i}" for i in range(11, 50)]
    assert len(overall.diagnostics) == 100
    assert root.scroll_diagnostics("home")
    page = root.render_lines(120, 52)
    assert "out 0" in page[15:31]
    assert "⠿ err 0" in page[32:51]
    assert root.scroll_diagnostics("end")
    assert root.render_lines(120, 52)[50] == "⠿ err 49"


def test_reflow_preserves_stream_index():
    with SessionMessageHistory() as history:
        history.resize(4)
        history.append("abcdefgh", stderr=False)
        history.append("error here", stderr=True)
        history.append("last", stderr=False)
        assert [row for _, row in history.stream_page(False, 10)] == ["abcd", "efgh", "last"]
        assert [row for _, row in history.stream_page(True, 10)] == ["erro", "r he", "re"]
        history.resize(20)
        assert [row for _, row in history.stream_page(False, 10)] == ["abcdefgh", "last"]
        assert [row for _, row in history.stream_page(True, 10)] == ["error here"]


def test_static_marker_matches_spinner_cell():
    stream = io.StringIO()
    root = Progress("Working")
    root.stream = stream
    assert terminal_status_marker("info", stream, styled=False) == "⠿"
    assert terminal_status_marker("warning", stream, styled=False) == "⠿"
    assert len(root.indicator()) == 1
