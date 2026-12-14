"""System load and shared stderr presentation regressions."""

import io
import json
import sys
from unittest.mock import Mock

import ytmusic_download as download


def test_system_load_header_compacts_and_caches(monkeypatch):
    load = Mock(return_value=(1.25, 2.50, 3.75))
    clock = Mock(return_value=100.0)
    monkeypatch.setattr(download.os, "getloadavg", load, raising=False)
    monkeypatch.setattr(download.time, "monotonic", clock)
    monkeypatch.setattr(download.Progress, "_key_state", None)
    monkeypatch.setattr(download.Progress, "gpu_load", lambda self: ())

    with download.Progress.operation():
        root = download.Progress("Working")
        title = download.Progress._operation.application_label
        hint = "Strg+C to quit"
        wide = root.application_header(120, 24)
        assert wide.endswith("Load 1.25 2.50 3.75 | " + hint)
        assert download.terminal_cells(wide) == 120
        width = download.terminal_cells(title) + 1 + len("Load 1.25 | " + hint)
        compact = root.application_header(width, 24)
        assert compact.endswith("Load 1.25 | " + hint)
        assert root.application_header(12, 24).find("Load") == -1
        assert load.call_count == 1
        clock.return_value += 1
        load.return_value = (4.0, 5.0, 6.0)
        assert "Load 4.00 5.00 6.00" in root.application_header(120, 24)
        assert load.call_count == 2
        clock.return_value += 1
        load.side_effect = OSError("unavailable")
        assert "Load" not in root.application_header(120, 24)


def test_plain_stderr_prefixes_each_nonblank_line_without_double_marking(capsys):
    download.progress_print("one\ntwo\n\n✓ already\n× failed\n→ arrow\nWarning: caution\nError: failure",
                            file=sys.stderr)
    download.progress_print("ordinary stdout")
    result = capsys.readouterr()
    assert result.out == "ordinary stdout\n"
    assert result.err.splitlines() == [
        "⠿⠇ one", "⠿⠇ two", "", "✓ already", "× failed", "→ arrow",
        "⠿⠇ Warning: caution", "× Error: failure",
    ]


def test_existing_ansi_symbol_and_ascii_fallback():
    stream = Mock()
    stream.encoding = "ascii"
    stream.isatty.return_value = False
    assert download.prefix_diagnostic_line("hello", stream, default="info") == "> hello"
    assert download.prefix_diagnostic_line("! warning", stream, default="info") == "! warning"
    marked = "\x1b[32m→\x1b[0m success"
    assert download.prefix_diagnostic_line(marked, stream, default="info") == marked


def test_json_diagnostic_capture_is_not_prefixed(monkeypatch, capsys):
    capture = io.StringIO()
    capture.record_result = lambda *_: None
    capture.record_diagnostic = lambda *args, **kwargs: print(*args, file=capture, **kwargs)
    monkeypatch.setattr(sys, "stdout", capture)
    download.progress_print("diagnostic", file=sys.stderr)
    assert capture.getvalue() == "diagnostic\n"
    assert capsys.readouterr().err == "⠿⠇ diagnostic\n"


def test_session_and_native_replay_use_same_stderr_markers(monkeypatch):
    progress = download.Progress
    with progress.operation():
        root = progress("Working")
        root.stream = sys.stderr
        root.deferred_terminal_output = io.StringIO()
        with monkeypatch.context() as patch:
            patch.setattr(progress, "_current", root)
            patch.setattr(progress, "_session_root", root)
            patch.setattr(root, "terminal_width", lambda: 120)
            download.progress_print("one\ntwo\n✓ already", file=sys.stderr)
            download.progress_print("stdout report")
            rows = root.diagnostic_lines(120, 24, capacity=12)
            assert rows == ["⠿⠇ one", "⠿⠇ two", "✓ already", "stdout report"]
            records = [json.loads(line) for line in root.deferred_terminal_output.getvalue().splitlines()]
            assert [record[0] for record in records] == [True, True, True, False]
            assert [record[1].rstrip("\n") for record in records] == rows
        root.deferred_terminal_output.close()
