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
def test_session_keeps_fixed_stdout_and_flexible_stderr(frame, monkeypatch, dashboard, workers):
    phase, overall = frame
    phase.rows = tuple(f"Worker {i}" for i in range(workers))
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: dashboard)
    monkeypatch.setattr(phase, "dashboard_layout", lambda *args: (dashboard, None, 0, 0))
    lines = phase.render_lines(120, 40)
    work_start = 1 + len(dashboard)
    start = work_start + 16 + 1
    capacity = 39 - start
    assert len(lines) == 40
    assert "Working" in lines[work_start]
    assert all(f"Worker {i}" in lines[work_start + 1 + i] for i in range(workers))
    assert all(not row for row in lines[work_start + 1 + workers:start - 1])
    assert lines[start - 1] == "─" * 120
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
        body = height - first - 2
        stdout_rows = min(16, body - min(4, max(1, body // 3)))
        capacity = body - stdout_rows
        assert all(not row for row in lines[first:first + stdout_rows])
        assert lines[-2 - capacity:-2] == overall.diagnostics[-capacity:]
        assert lines.count("Proceed?") == 1


def test_non_session_retains_sixteen_row_limit(frame, monkeypatch):
    phase, overall = frame
    monkeypatch.setattr(Progress, "_session_root", None)
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: [])
    lines = phase.render_lines(120, 40)
    assert len(lines) == 40
    assert lines[1:17] == overall.diagnostics[-16:]
    assert "Working" in lines[17]


@pytest.mark.parametrize("height", [2, 3, 4, 5, 6, 10, 20, 24, 40, 100])
def test_message_capacity_respects_viewport(frame, monkeypatch, height):
    phase, overall = frame
    phase.rows = tuple(f"Worker {i}" for i in range(100))
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: [])
    lines = phase.render_lines(120, height)
    work, phase_start, capacity, start = phase.message_layout(120, height, [])
    assert len(lines) == height
    assert 0 <= phase._stdout_height <= 16
    assert capacity >= 0
    assert start + capacity == height - 1
    assert "Working" in lines[phase_start]
    if height >= 23:
        assert phase._stdout_height == 16
        assert capacity == height - 19
    if capacity:
        assert lines[start:-1] == overall.diagnostics[-capacity:]


def test_empty_stdout_stays_reserved_during_work_but_not_final_report(frame, monkeypatch):
    phase, overall = frame
    monkeypatch.setattr(phase, "dashboard_lines", lambda *args: [])
    overall.diagnostics = []
    lines = phase.render_lines(120, 40)
    assert lines[17] == "─" * 120
    assert lines[18:-1] == [""] * 21
    overall.diagnostics = [f"Final {i}" for i in range(30)]
    monkeypatch.setattr(phase, "final_collection_lines", lambda *args, **kwargs: ["Music collection (cached)", "Songs: unavailable", "Albums: unavailable", "Artists: unavailable"])
    phase.session_exit_code = 0
    phase.session_status = "done"
    lines = phase.render_lines(120, 40)
    assert len(lines) < 16
    assert not any("Final " in row for row in lines)
    assert sum("exit 0" in row for row in lines) == 1
