import io
import sys
import time
from types import SimpleNamespace

import pytest

from ytmusic_download import Progress, SessionMessageHistory, progress_print


@pytest.fixture
def session(monkeypatch):
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    root = Progress("Ready")
    root.started = time.monotonic()
    root.stream = stderr
    root.deferred_terminal_output = io.StringIO()
    overall = Progress("Overall progress")
    overall.application_label = "ytmusic-assistant test"
    overall.started = root.started
    overall.stream = stderr
    monkeypatch.setattr(Progress, "_session_root", root)
    monkeypatch.setattr(Progress, "_current", root)
    monkeypatch.setattr(Progress, "_operation", overall)
    monkeypatch.setattr(Progress, "_visible", False)
    monkeypatch.setattr(Progress, "_paused", 0)
    monkeypatch.setattr(Progress, "_key_state", None)
    monkeypatch.setattr(Progress, "_mouse_active", False)
    monkeypatch.setattr(root, "terminal_width", lambda: 100)
    monkeypatch.setattr(root, "terminal_height", lambda: 20)
    monkeypatch.setattr(root, "sample_throughput", lambda: None)
    monkeypatch.setattr(root, "dashboard_lines", lambda *args: [])
    monkeypatch.setattr(root, "dashboard_layout", lambda *args: ([], None, 0, 0))
    with SessionMessageHistory() as history:
        overall.diagnostics = history
        yield root, overall, stdout, stderr


def test_history_keeps_every_message_and_blank_row(session):
    root, overall, _, _ = session
    lines = [f"line {i}" for i in range(5000)]
    lines.insert(1, "")
    progress_print("\n".join(lines))
    assert len(overall.diagnostics) == 5001
    assert overall.diagnostics[:3] == ["line 0", "", "line 1"]
    assert overall.diagnostics[-1:] == ["line 4999"]
    _, _, capacity, _ = root.message_layout(100, 20, [])
    assert root.scroll_diagnostics("home")
    assert root.diagnostic_lines(100, 20, capacity=capacity) == lines[:capacity]
    progress_print("new line")
    assert root.diagnostic_lines(100, 20, capacity=capacity) == lines[:capacity]
    assert root.scroll_diagnostics("end")
    assert root.diagnostic_lines(100, 20, capacity=capacity)[-1] == "new line"


def test_reflow_preserves_full_long_and_wide_lines(session, monkeypatch):
    root, overall, _, _ = session
    message = "音楽" * 2500 + " end"
    progress_print(message)
    assert "".join(overall.diagnostics[:]) == message
    monkeypatch.setattr(root, "terminal_width", lambda: 41)
    root.prepare_message_history(41)
    assert "".join(overall.diagnostics[:]) == message
    assert all(len(line) <= 38 for line in overall.diagnostics[:])
    monkeypatch.setattr(root, "terminal_width", lambda: 150)
    root.prepare_message_history(150)
    assert "".join(overall.diagnostics[:]) == message


def test_prompt_keeps_editor_and_full_question_in_history(session):
    root, overall, _, _ = session
    question = "Which album should be selected? " * 100
    overall.prompt_question = question
    overall.prompt_value = "1"
    overall.prompt_cursor = 1
    progress_print(question, file=sys.stderr)
    assert "".join(overall.diagnostics[:]) == question
    rows = root.render_lines(100, 20)
    assert len(rows) == 20
    assert "1" in rows[-2]
    assert "Overall progress" in rows[-1]
    assert root.scroll_diagnostics("home")


def test_final_overflow_leaves_original_report_directly_above_footer(session, monkeypatch):
    root, overall, stdout, stderr = session
    lines = [f"report line {i}" for i in range(40)]
    progress_print("\n".join(lines))
    root.spill_session_output(12)
    root.session_status = "done"
    root.thread = SimpleNamespace(join=lambda: None)
    monkeypatch.setattr(root, "_render", lambda **kwargs: pytest.fail("unexpected final dashboard"))
    root.__exit__(None)
    assert stdout.getvalue() == "\n".join(lines) + "\n"
    assert "Overall progress" in stderr.getvalue()
    assert "report line" not in stderr.getvalue()
