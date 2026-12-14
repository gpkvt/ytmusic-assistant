"""The complete live pager becomes one chronological stdout syslog transcript."""
import io
import re
import sys
import time
from types import SimpleNamespace

import pytest

from ytmusic_download import Progress, SessionMessageHistory, progress_print, status_print


@pytest.fixture
def session(monkeypatch):
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    root = Progress("Ready")
    root.started = time.monotonic()
    root.stream = stderr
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
    with SessionMessageHistory() as history:
        overall.diagnostics = history
        yield root, overall, stdout, stderr


def test_log_has_capture_timestamp_severity_and_original_stream(session, monkeypatch):
    root, overall, stdout, stderr = session
    monkeypatch.setattr(time, "time", lambda: 1767225600.123456)
    progress_print("first\n\nsecond")
    status_print("warning", "Warning: test", file=sys.stderr)
    status_print("failure", "failed on stdout")
    status_print("success", "done")
    progress_print("ordinary diagnostic", file=sys.stderr)
    monkeypatch.setattr(time, "time", lambda: 1767225605.0)
    root.flush_session_log()
    lines = stdout.getvalue().splitlines()
    assert len(lines) == 7
    assert [int(re.match(r"<(\d+)>", line)[1]) for line in lines] == [14, 14, 14, 12, 11, 13, 14]
    assert all("2026-01-01T00:00:00.123456Z - ytmusic-assistant " in line for line in lines)
    assert lines[0].endswith(" stdout - first")
    assert lines[1].endswith(" stdout - ")
    assert lines[3].endswith(" stderr - ⠿ Warning: test")
    assert " stdout - " in lines[4] and "failed on stdout" in lines[4]
    assert lines[6].endswith(" stderr - ⠿ ordinary diagnostic")
    assert "\x1b" not in stdout.getvalue()
    assert stderr.getvalue() == ""
    root.flush_session_log()
    assert stdout.getvalue().splitlines() == lines


def test_full_log_preserves_partial_output_and_unwrapped_lines(session):
    root, overall, stdout, stderr = session
    progress_print("partial", end="")
    progress_print(" continuation")
    progress_print("音楽" * 2500)
    root.flush_session_log()
    lines = stdout.getvalue().splitlines()
    assert len(lines) == 2
    assert lines[0].endswith(" stdout - partial continuation")
    assert lines[1].endswith(" stdout - " + "音楽" * 2500)
    assert stderr.getvalue() == ""


def test_live_overflow_stays_in_pager_until_exit(session):
    root, overall, stdout, stderr = session
    progress_print("\n".join(f"line {i}" for i in range(100)))
    overall.prompt_question = "Proceed?"
    progress_print("Proceed?", file=sys.stderr)
    root._render(force=True)
    assert stdout.getvalue() == ""
    assert len(overall.diagnostics) == 101
    assert len(root.drawn_lines) == 8
    assert "Proceed?" in root.drawn_lines[-3]
    assert "Overall progress" in root.drawn_lines[-1]
    Progress.finish_session_prompt()
    root.session_exit_code = 0
    root.session_status = "done"
    root.thread = SimpleNamespace(join=lambda: None)
    root.__exit__(None)
    records = [line for line in stdout.getvalue().splitlines() if line.startswith("<")]
    assert len(records) == 101
    assert records[0].endswith(" stdout - line 0")
    assert records[-1].endswith(" stderr - ⠿ Proceed?")
    assert stdout.getvalue().count("exit 0") == 1


def test_log_boundary_before_native_output_prevents_duplicates(session):
    root, overall, stdout, stderr = session
    progress_print("before JSON")
    root.flush_session_log()
    stdout.write('{"value": 1}\n')
    progress_print("after JSON")
    root.flush_session_log()
    lines = stdout.getvalue().splitlines()
    assert len(lines) == 3
    assert lines[0].endswith(" stdout - before JSON")
    assert lines[1] == '{"value": 1}'
    assert lines[2].endswith(" stdout - after JSON")
