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
    monkeypatch.setattr("ytmusic_download.collection_progress_snapshot", lambda: {})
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
    root.message_layout(100, 20, [])
    capacity = root._stdout_height - 1
    assert root.scroll_diagnostics("home")
    def stdout_page():
        return [line for _, line in root.session_stream_page(False, capacity)]
    assert stdout_page() == lines[:capacity]
    progress_print("new line")
    assert stdout_page() == lines[:capacity]
    assert root.scroll_diagnostics("end")
    assert stdout_page()[-1] == "new line"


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
    assert "".join(overall.diagnostics[:]) == "⠿ " + question
    rows = root.render_lines(100, 20)
    assert len(rows) == 20
    assert "1" in rows[-2]
    assert "Overall progress" in rows[-1]
    assert root.scroll_diagnostics("home")


def test_final_overflow_prints_full_log_below_summary(session, monkeypatch):
    root, overall, stdout, stderr = session
    lines = [f"report line {i}" for i in range(40)]
    progress_print("\n".join(lines))
    progress_print("Error: example", file=sys.stderr)
    root.session_status = "done"
    root.session_exit_code = 0
    root.thread = SimpleNamespace(join=lambda: None)
    monkeypatch.setattr(root, "_render", lambda **kwargs: pytest.fail("unexpected final live frame"))
    root.__exit__(None)
    output = stdout.getvalue().splitlines()
    records = [line for line in output if line.startswith("<")]
    assert len(records) == 41
    assert [line.split(" stdout - ", 1)[1] for line in records[:-1]] == lines
    assert records[-1].startswith("<11>1 ") and " stderr - " in records[-1]
    assert "Overall progress" in "\n".join(output[:output.index(records[0])])
    assert "report line" not in stderr.getvalue()
    assert stdout.getvalue().count("exit 0") == 1


def test_question_appears_once_and_answer_clears_live_pane(session, monkeypatch):
    root, overall, _, _ = session
    progress_print("Preview first")
    progress_print("Preview second")
    overall.prompt_question = "Proceed?"
    progress_print("Proceed?", file=sys.stderr)
    overall.prompt_value = "yes"
    overall.prompt_cursor = 3
    rows = root.render_lines(100, 20)
    assert rows.count("⠿ Proceed?") == 1
    assert rows[-3] == "⠿ Proceed?"
    assert "yes" in rows[-2]
    Progress.finish_session_prompt()
    rows = root.render_lines(100, 20)
    assert not any("Preview" in row or "Proceed?" in row or "yes" in row for row in rows)
    assert overall.diagnostics[:] == ["Preview first", "Preview second", "⠿ Proceed?"]
    assert root.scroll_diagnostics("page_up")
    assert "⠿ Proceed?" in root.render_lines(100, 20)
    assert root.scroll_diagnostics("end")
    assert "⠿ Proceed?" not in root.render_lines(100, 20)
    progress_print("New work")
    assert "New work" in root.render_lines(100, 20)
    assert "Preview first" not in root.render_lines(100, 20)
    monkeypatch.setattr(root, "terminal_width", lambda: 10)
    root.prepare_message_history(10)
    assert "".join(root.diagnostic_lines(10, 20, capacity=10)) == "New work"


def test_repeated_prompt_clears_each_preview_without_losing_history(session):
    root, overall, _, _ = session
    for question in ("First?", "Second?"):
        progress_print("Options for " + question)
        overall.prompt_question = question
        progress_print(question, file=sys.stderr)
        assert root.render_lines(100, 20).count("⠿ " + question) == 1
        Progress.finish_session_prompt()
        assert "⠿ " + question not in root.render_lines(100, 20)
    assert overall.diagnostics[:] == [
        "Options for First?", "⠿ First?", "Options for Second?", "⠿ Second?"]


@pytest.mark.parametrize("code,status", [(0, "done"), (1, "stopped"), (130, "interrupted")])
def test_final_status_is_only_in_summary_panel(session, code, status):
    root, overall, _, _ = session
    progress_print("Result")
    root.session_exit_code = code
    root.session_status = status
    rows = root.render_lines(100, 20)
    assert len(rows) < 20
    assert not any("Result" in row for row in rows)
    assert sum(f"exit {code}" in row for row in rows) == 1
    assert "Overall progress" in "\n".join(rows)
    assert "Ready" not in "\n".join(rows)


def test_fitting_output_is_written_once_to_final_stdout(session):
    root, overall, stdout, stderr = session
    progress_print("Short report")
    root.session_exit_code = 0
    root.session_status = "done"
    root.thread = SimpleNamespace(join=lambda: None)
    root.__exit__(None)
    assert stdout.getvalue().count("Short report") == 1
    assert stdout.getvalue().count("exit 0") == 1
    assert "Short report" not in stderr.getvalue()
    assert "exit 0" not in stderr.getvalue()


def test_final_summary_replaces_graph_beside_stats_and_wraps(session, monkeypatch):
    root, overall, stdout, stderr = session
    root.session_exit_code = 1
    root.session_status = "stopped"
    overall.result_summary = "Detailed result: " + "many items, " * 18 + "last item"
    monkeypatch.setattr(root, "final_collection_lines", lambda *args, **kwargs: ["Music collection (cached)", "Songs: 100", "Albums: 20", "Artists: 12"])
    progress_print("Done")
    root.write_final_report(120, 40)
    output = stdout.getvalue()
    lines = output.splitlines()
    assert "Music collection (cached)" in lines[1] and "Detailed result" in lines[1]
    assert "Songs: 100" in lines[2]
    assert "Albums: 20" in lines[3]
    assert "Artists: 12" in lines[4]
    assert "last item" in output and output.count("exit 1") == 1
    assert lines[-1].endswith(" stdout - Done")
    assert "Avg" not in output and "Peak" not in output
    assert stderr.getvalue() == ""


def test_shell_commands_print_pending_log_once(session):
    from ytmusic_download import command_summary, complete_command_result

    root, overall, stdout, stderr = session
    progress_print("first result")
    command_summary("First command")
    complete_command_result(0)
    progress_print("second result", file=sys.stderr)
    command_summary("Second command")
    complete_command_result(1)
    records = [line for line in stdout.getvalue().splitlines() if line.startswith("<")]
    assert len(records) == 2
    assert records[0].endswith(" stdout - first result")
    assert records[1].endswith(" stderr - ⠿ second result")
    assert stdout.getvalue().count("First command") == 1
    assert stdout.getvalue().count("Second command") == 1
    assert stdout.getvalue().count("exit 0") == 1
    assert stdout.getvalue().count("exit 1") == 1
    assert len(overall.diagnostics.offsets) == 2
    assert root.session_exit_code is None
    assert stderr.getvalue() == ""


def test_nested_completion_is_not_an_application_message(session):
    root, overall, _, _ = session
    phase = Progress("Read cache")
    phase.parent = root
    phase.stream = root.stream
    phase.thread = SimpleNamespace(join=lambda: None)
    phase.shown = True
    Progress._current = phase
    try:
        phase.__exit__(None)
        assert Progress._current is root
        assert overall.diagnostics[:] == []
    finally:
        Progress._current = root
