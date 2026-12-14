import io
import sys
import time

import pytest

from ytmusic_download import Progress, progress_print, status_print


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
    monkeypatch.setattr(root, "terminal_height", lambda: 8)
    monkeypatch.setattr(root, "sample_throughput", lambda: None)
    monkeypatch.setattr(root, "dashboard_lines", lambda *args: [])
    monkeypatch.setattr(root, "dashboard_layout", lambda *args: ([], None, 0, 0))
    return root, overall, stdout, stderr


def test_overflow_replays_only_new_excess_and_preserves_streams(session):
    root, overall, stdout, stderr = session
    progress_print("first\nsecond\n\nfourth")
    progress_print("fifth", file=sys.stderr)
    assert overall.diagnostics == ["first", "second", "", "fourth", "⠿ fifth"]
    root.spill_session_output(3)
    assert stdout.getvalue() == "first\nsecond\n"
    assert stderr.getvalue() == ""
    root.spill_session_output(3)
    assert stdout.getvalue() == "first\nsecond\n"
    progress_print("sixth")
    root.spill_session_output(3)
    assert stdout.getvalue() == "first\nsecond\n\n"
    root.spill_session_output(1)
    assert stdout.getvalue() == "first\nsecond\n\nfourth\n"
    assert stderr.getvalue() == "⠿ fifth\n"
    root.flush_deferred_output()
    assert stdout.getvalue() == "first\nsecond\n\nfourth\nsixth\n"
    assert stderr.getvalue() == "⠿ fifth\n"
    root.flush_deferred_output()
    assert stdout.getvalue().count("sixth") == 1


def test_overflow_does_not_split_partial_output_line(session):
    root, _, stdout, _ = session
    progress_print("partial", end="")
    root.spill_session_output(0)
    assert stdout.getvalue() == ""
    progress_print(" continuation")
    root.spill_session_output(0)
    assert stdout.getvalue() == "partial continuation\n"


def test_warning_is_recorded_once_and_replayed_once(session):
    root, overall, _, stderr = session
    status_print("warning", "Warning: test", file=sys.stderr)
    assert overall.diagnostics == ["⠿ Warning: test"]
    root.spill_session_output(0)
    output = stderr.getvalue()
    assert "Warning: test" in output
    root.flush_deferred_output()
    assert stderr.getvalue() == output


def test_render_spills_overflow_before_prompt(session):
    root, overall, stdout, _ = session
    progress_print("\n".join(f"line {i}" for i in range(10)))
    overall.prompt_question = "Proceed?"
    progress_print("Proceed?", file=sys.stderr)
    _, _, capacity, _ = root.message_layout(100, 8, [])
    root._render(force=True)
    assert root.session_archived_rows == 11 - capacity
    assert stdout.getvalue().startswith("line 0\n")
    assert len(root.drawn_lines) == 8
    assert "Proceed?" in root.drawn_lines[-3]
    assert "Overall progress" in root.drawn_lines[-1]


def test_scrolled_back_view_does_not_trigger_terminal_scroll(session):
    root, overall, stdout, _ = session
    progress_print("\n".join(f"line {i}" for i in range(10)))
    overall.diagnostic_offset = 2
    root._render(force=True)
    assert stdout.getvalue() == ""
    assert root.session_archived_rows == 0
