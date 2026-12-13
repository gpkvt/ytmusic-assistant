import io
import time

import pytest

from ytmusic_download import Progress


@pytest.fixture
def frame(monkeypatch):
    overall = Progress("Overall progress")
    overall.application_label = "ytmusic-assistant test"
    overall.started = time.monotonic()
    overall.diagnostics = [f"Message {i:03}" for i in range(100)]
    phase = Progress("Working")
    phase.started = overall.started
    phase.stream = io.StringIO()
    overall.stream = phase.stream
    monkeypatch.setattr(Progress, "_operation", overall)
    monkeypatch.setattr(Progress, "_session_root", phase)
    monkeypatch.setattr(Progress, "_current", phase)
    monkeypatch.setattr(Progress, "_visible", False)
    monkeypatch.setattr(Progress, "_paused", 0)
    monkeypatch.setattr(Progress, "_key_state", None)
    monkeypatch.setattr(Progress, "_mouse_active", False)
    monkeypatch.setattr(phase, "terminal_width", lambda: 120)
    monkeypatch.setattr(phase, "terminal_height", lambda: 40)
    monkeypatch.setattr(phase, "sample_throughput", lambda: None)
    return phase, overall


@pytest.mark.parametrize("dashboard", [[], ["Stats", "Graph", "---"]])
@pytest.mark.parametrize("workers", [0, 3])
def test_session_uses_all_spare_rows(frame, monkeypatch, dashboard, workers):
    phase, overall = frame
    phase.rows = tuple(f"Worker {i}" for i in range(workers))
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: dashboard)
    monkeypatch.setattr(phase, "dashboard_layout", lambda *args: (dashboard, None, 0, 0))
    lines = phase.render_lines(120, 40)
    start = 1 + len(dashboard) + bool(dashboard) + 1 + workers
    capacity = 39 - start
    assert len(lines) == 40
    assert capacity > 12
    assert lines[start:39] == overall.diagnostics[-capacity:]
    assert "Overall progress" in lines[-1]
    phase._render()
    assert phase._diagnostic_region == (start + 1, 39)
    assert phase.scroll_diagnostics("page_up")
    assert overall.diagnostic_offset == capacity
    assert phase.render_lines(120, 40)[start:39] == overall.diagnostics[-2 * capacity:-capacity]


@pytest.mark.parametrize("height", [2, 3, 10, 40])
def test_prompt_keeps_editor_above_footer(frame, monkeypatch, height):
    phase, overall = frame
    overall.prompt_question = "Proceed?"
    overall.diagnostics.append("Proceed?")
    overall.prompt_value = "yes"
    overall.prompt_cursor = 3
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: [])
    lines = phase.render_lines(120, height)
    assert len(lines) == height
    assert "yes" in lines[-2]
    assert "Overall progress" in lines[-1]
    if height > 2:
        assert lines[-3] == "Proceed?"
    if height >= 10:
        first = int(height >= 4)
        capacity = height - first - 2
        assert lines[first:-2] == overall.diagnostics[-capacity:]
        assert lines.count("Proceed?") == 1


def test_non_session_retains_twelve_row_limit(frame, monkeypatch):
    phase, overall = frame
    monkeypatch.setattr(Progress, "_session_root", None)
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: [])
    lines = phase.render_lines(120, 40)
    assert len(lines) == 40
    assert lines[1:13] == overall.diagnostics[-12:]
    assert "Working" in lines[13]
