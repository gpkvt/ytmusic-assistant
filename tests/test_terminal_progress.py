"""Terminal progress stays optional, multiline and separate from stdout."""
import io
import threading
from unittest.mock import patch

import pytest

import ytmusic_download as dl


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def terminal(monkeypatch):
    stream = Terminal()
    monkeypatch.setattr(dl.sys, "stderr", stream)
    monkeypatch.setattr(dl.Progress, "enabled", True)
    monkeypatch.delenv("YTMUSIC_PROGRESS", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(dl.Progress, "terminal_width", lambda self: 120)
    yield stream
    assert dl.Progress._current is None
    assert not dl.Progress._visible


def test_known_total_and_elapsed(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress("Matching", 4) as bar:
        bar.note("Artist — Album — Song")
        bar.advance(2)
        clock[0] += 65
        bar._render()
        assert "   2/   4  50%" in terminal.getvalue()
        assert "00:01:05" in terminal.getvalue()
        assert "Artist — Album — Song" in terminal.getvalue()
    assert not bar.thread.is_alive()


def test_unknown_total_and_nested_phases(terminal):
    with dl.Progress("Scan") as outer:
        outer.advance()
        with dl.Progress("Hashing", 2) as inner:
            inner.advance()
            inner._render()
            assert "   1/   2  50%" in terminal.getvalue()
        assert dl.Progress._current is outer
        outer._render()
        assert "1 processed" in terminal.getvalue()


def test_iter_counts_only_completed_items(terminal):
    with dl.Progress("Work", 3) as bar:
        for i in bar.items(range(3), str):
            assert bar.completed == i
        assert bar.completed == 3


def test_prompt_pauses_renderer(terminal):
    with dl.Progress("Work") as bar:
        bar._render()
        def prompt(_):
            before = terminal.getvalue()
            bar._render()
            assert terminal.getvalue() == before
            return "yes"
        with patch("builtins.input", side_effect=prompt):
            assert dl.progress_input("Continue? ") == "yes"
        assert dl.Progress._paused == 0


def test_interrupt_stops_renderer(terminal):
    with pytest.raises(KeyboardInterrupt):
        with dl.Progress("Work") as bar:
            bar._render()
            raise KeyboardInterrupt
    assert not bar.thread.is_alive()


def test_disabled_and_redirected_progress(monkeypatch, terminal):
    monkeypatch.setenv("YTMUSIC_PROGRESS", "0")
    with dl.Progress("Quiet", 3) as bar:
        assert bar.thread is None
    monkeypatch.delenv("YTMUSIC_PROGRESS")
    monkeypatch.setattr(dl.sys, "stderr", io.StringIO())
    with dl.Progress("Redirected") as bar:
        assert bar.thread is None


def test_workers_update_same_scope(terminal):
    with dl.Progress("Downloads", 2) as bar:
        def worker():
            dl.progress_note("New song")
            with dl.Progress("Worker") as nested:
                assert nested.thread is None
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        assert bar.item == "New song"
        assert dl.Progress._current is bar


def test_control_characters_and_width():
    assert dl.progress_text("Song\x1b\nTitle") == "Song Title"
    assert dl.progress_width("日本語abc", 5) == "日本"


def test_stdout_json_is_not_contaminated(terminal, capsys):
    with dl.Progress("Database query") as bar:
        bar._render()
        dl.progress_print('{"rows":[]}')
    assert capsys.readouterr().out == '{"rows":[]}\n'


def test_tracked_workers_keep_independent_rows_and_clear(terminal):
    from concurrent.futures import ThreadPoolExecutor

    ready = threading.Barrier(3)
    release = threading.Event()

    def work(name):
        dl.progress_note("requesting")
        ready.wait(timeout=5)
        assert release.wait(timeout=5)
        return name

    with dl.Progress("Parallel", 2) as progress, ThreadPoolExecutor(max_workers=2) as pool:
        first = progress.submit(pool, "Artist A — Song A", work, "A", count=True)
        second = progress.submit(pool, "Artist B — Song B", work, "B", count=True)
        try:
            ready.wait(timeout=5)
            rows = progress.render_lines(160, 24)
            assert len(rows) == 2
            assert "Artist A — Song A — requesting" in "\n".join(rows)
            assert "Artist B — Song B — requesting" in "\n".join(rows)
            assert progress.completed == 0
        finally:
            release.set()
        assert first.result() == "A" and second.result() == "B"
        assert progress.completed == 2
        assert not progress.activities


def test_parallel_results_preserve_order_and_capture_errors():
    barrier = threading.Barrier(2)
    def work(item):
        barrier.wait(timeout=5)
        if item == 1:
            raise ValueError("synthetic")
        return item * 2
    results = list(dl.parallel_results([1, 2], "Work", work, workers=2, capture_errors=True))
    assert [item for item, _ in results] == [1, 2]
    assert isinstance(results[0][1], ValueError) and results[1][1] == 4


def test_worker_failure_removes_activity(terminal):
    from concurrent.futures import ThreadPoolExecutor
    def work():
        raise ValueError("synthetic")
    with dl.Progress("Failure", 1) as progress, ThreadPoolExecutor(max_workers=1) as pool:
        with pytest.raises(ValueError):
            progress.submit(pool, "Song", work, count=True).result()
        assert not progress.activities
        assert progress.completed == 1


def test_catalogue_workers_use_separate_clients_and_close():
    from types import SimpleNamespace
    main = SimpleNamespace()
    clients = []
    closed = []
    barrier = threading.Barrier(2)
    def factory():
        client = object()
        clients.append(client)
        return client, lambda: closed.append(client)
    main._assistant_read_factory = factory
    def read(client, item):
        barrier.wait(timeout=5)
        return client
    results = list(dl.catalogue_results(main, ["A", "B"], "Search", read))
    assert [item for item, _ in results] == ["A", "B"]
    assert {client for _, client in results} == set(clients)
    assert set(closed) == set(clients)


def test_nested_scope_keeps_parent_worker_visible(terminal):
    from concurrent.futures import ThreadPoolExecutor
    ready = threading.Event()
    release = threading.Event()

    def work():
        dl.progress_note("requesting")
        ready.set()
        assert release.wait(timeout=5)

    with dl.Progress("Outer", 1) as outer, ThreadPoolExecutor(max_workers=1) as pool:
        future = outer.submit(pool, "Artist — Song", work)
        try:
            assert ready.wait(timeout=5)
            with dl.Progress("Checking metadata") as inner:
                inner.note("Album")
                rows = inner.render_lines(160, 24)
                assert any("Artist — Song — requesting" in row for row in rows)
                assert any("Album" in row for row in rows)
        finally:
            release.set()
        future.result()
        assert not outer.activities


@pytest.mark.parametrize("width", [48, 79, 120, 200])
def test_phase_bars_share_display_column(width):
    titles = ["Publishing numbered filenames", "Updating playlist references",
              "Removing superseded filenames", "短い名前", "A" * 100]
    prefixes = []
    for title in titles:
        progress = dl.Progress(title, 6296)
        progress.started = dl.time.monotonic()
        progress.completed = 6296
        prefix = progress.prefix(width)
        assert dl.terminal_cells(prefix) <= width
        assert prefix.endswith("00:00:00")
        assert "6296/6296 100%" in prefix
        prefixes.append(prefix)
    assert len({dl.terminal_cells(prefix.split("[", 1)[0]) for prefix in prefixes}) == 1
    assert "…" in prefixes[-1]


def test_counts_keep_timer_column_stable():
    progress = dl.Progress("Work", 6296)
    progress.started = dl.time.monotonic()
    positions = []
    for completed in (0, 9, 100, 1000, 6296):
        progress.completed = completed
        prefix = progress.prefix(120)
        positions.append(prefix.rfind(" | "))
    assert len(set(positions)) == 1


@pytest.mark.parametrize("width,height,visible", [(160, 30, 30), (79, 30, 29),
                                                    (160, 18, 18), (79, 2, 1),
                                                    (79, 1, 0), (160, 1, 1)])
def test_worker_rows_fill_current_viewport(width, height, visible):
    progress = dl.Progress("Parallel", 100)
    progress.started = dl.time.monotonic()
    progress.rows = tuple(f"Worker {i:03d}" for i in range(100))
    lines = progress.render_lines(width, height)
    assert len(lines) == height
    assert all(dl.terminal_cells(line) <= width for line in lines)
    assert sum("Worker " in line for line in lines) == visible
    if visible:
        assert f"Worker {visible - 1:03d}" in lines[-1]
        assert f"+{100 - visible} more active" in lines[-1]


def test_worker_rows_expand_and_shrink_without_fixed_cap():
    progress = dl.Progress("Parallel", 24)
    progress.started = dl.time.monotonic()
    progress.rows = tuple(f"Worker {i:02d}" for i in range(24))
    assert len(progress.render_lines(160, 14)) == 14
    assert len(progress.render_lines(160, 40)) == 24
    assert len(progress.render_lines(79, 40)) == 25
    assert "more active" not in "\n".join(progress.render_lines(79, 40))
    assert len(progress.render_lines(79, 5)) == 5


def test_modern_progress_animation_and_color(terminal, monkeypatch):
    import re
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress("Downloading", 8) as bar:
        bar.advance(3)
        bar.rows = ("Artist — Song", "Other artist — Other song")
        before = bar.prefix(120)
        clock[0] += 0.125
        after = bar.prefix(120)
        assert before[0] != after[0]
        assert before[1:] == after[1:]
        assert "[━━━━━━──────────]" in after
        plain = bar.render_lines(120, 24)
        assert any("• Artist — Song" in line for line in plain)
        bar._render()
        output = terminal.getvalue()
        assert "\x1b[32m" in output and "\x1b[36m" in output
        styled = bar.styled_line(plain[0], header=True)
        assert re.sub(r"\x1b\[[0-9;]*m", "", styled) == plain[0]
        monkeypatch.setenv("NO_COLOR", "1")
        assert bar.styled_line(plain[0], header=True) == plain[0]
    assert "✓" in terminal.getvalue()


def test_completion_symbols_and_ascii_fallback():
    class AsciiTerminal:
        encoding = "ascii"
        def isatty(self):
            return False
    bar = dl.Progress("Music", 2)
    bar.stream = AsciiTerminal()
    bar.started = dl.time.monotonic()
    bar.completed = 1
    assert "[########--------]" in bar.prefix(120)
    assert bar.prefix(120, status="done").startswith("+ ")
    assert bar.prefix(120, status="stopped").startswith("! ")
    assert bar.prefix(120, status="interrupted").startswith("x ")
    assert bar.styled_line("Grüße", header=True) == "Gr??e"
    bar.stream = None
    assert bar.prefix(120, status="done").startswith("✓ ")
    assert bar.prefix(120, status="interrupted").startswith("× ")


def test_counts_align_across_album_sizes():
    positions = []
    for total in (7, 11, 120, 6296):
        bar = dl.Progress("Album — Artist", total)
        bar.started = dl.time.monotonic()
        bar.completed = total
        line = bar.prefix(120, status="done")
        positions.append((line.index("["), line.index("/"), line.index("%"), line.index(" | ")))
    assert len(set(positions)) == 1


def test_compact_album_plan(capsys):
    from pathlib import Path
    def entries(artist, album, count):
        return [({"videoId": "abcdefghijk", "title": "Track name"}, Path("/music") / artist / album, "Track filename")
                for _ in range(count)]
    dl.print_album_plan([
        ("album", "First album", entries("Artist A", "First album", 7), [], None),
        ("album", "Second album", entries("Artist B", "Second album", 12), [{}], None),
        ("playlist", "My list", entries("Artist C", "Playlist album", 1), [], None),
    ])
    lines = capsys.readouterr().out.splitlines()
    assert "Albums selected (2;" in "\n".join(lines)
    first, second = lines[-2:]
    assert first.split()[:3] == ["7", "0", "0"]
    assert second.split()[:3] == ["12", "1", "0"]
    assert first.index("First album") == second.index("Second album")
    assert "Artist A" in first and "Artist B" in second
    assert "Track name" not in "\n".join(lines)
    assert "Track filename" not in "\n".join(lines)
    assert "My list" not in "\n".join(lines)


@pytest.mark.parametrize("tty,encoding,no_color,term,expected", [
    (True, "utf-8", False, "xterm", "\x1b[31m×\x1b[0m"),
    (True, "utf-8", True, "xterm", "×"),
    (True, "utf-8", False, "dumb", "×"),
    (False, "utf-8", False, "xterm", "×"),
    (True, "ascii", False, "xterm", "\x1b[31mx\x1b[0m"),
    (False, "ascii", False, "xterm", "x"),
])
def test_failure_marker(monkeypatch, tty, encoding, no_color, term, expected):
    from types import SimpleNamespace
    stream = SimpleNamespace(encoding=encoding, isatty=lambda: tty)
    monkeypatch.setenv("TERM", term)
    monkeypatch.delenv("NO_COLOR", raising=False)
    if no_color:
        monkeypatch.setenv("NO_COLOR", "")
    assert dl.terminal_failure_marker(stream) == expected


@pytest.mark.parametrize("status,glyph,fallback,color", [
    ("info", "⬚", ">", "97"),
    ("success", "✓", "+", "32"),
    ("warning", "!", "!", "33"),
    ("failure", "×", "x", "31"),
])
def test_shared_status_markers(monkeypatch, status, glyph, fallback, color):
    from types import SimpleNamespace
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    tty = SimpleNamespace(encoding="utf-8", isatty=lambda: True)
    ascii_tty = SimpleNamespace(encoding="ascii", isatty=lambda: True)
    redirected = SimpleNamespace(encoding="utf-8", isatty=lambda: False)
    assert dl.terminal_status_marker(status, tty) == f"\x1b[{color}m{glyph}\x1b[0m"
    assert dl.terminal_status_marker(status, ascii_tty) == f"\x1b[{color}m{fallback}\x1b[0m"
    assert dl.terminal_status_marker(status, redirected) == glyph
    monkeypatch.setenv("NO_COLOR", "")
    assert dl.terminal_status_marker(status, tty) == glyph
    assert dl.terminal_status_marker(status, ascii_tty) == fallback


def test_status_print_preserves_json_diagnostic_and_progress_safe_path(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    tty = SimpleNamespace(encoding="utf-8", isatty=lambda: True)
    captured = SimpleNamespace(record_result=Mock(), encoding="utf-8", isatty=lambda: False)
    printer = Mock()
    monkeypatch.setattr(dl, "progress_print", printer)
    monkeypatch.setattr(dl.sys, "stdout", captured)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    dl.status_print("failure", "Error: example", file=tty, flush=True)
    printer.assert_called_once_with("× Error: example", file=tty, flush=True)


def test_operation_survives_sequential_and_nested_phases(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress.operation():
        with dl.Progress("Scanning") as scan:
            clock[0] += 10
            lines = scan.render_lines(160, 24)
            assert "Scanning" in lines[0]
            assert lines[-1].startswith(scan.indicator() + " Overall progress")
            assert "0 phases" in lines[-1] and "00:00:10" in lines[-1]
            assert "0.0 phases/min" in lines[-1]
        with dl.Progress("Checking tracks", 4, stack_items=True) as check:
            check.note("Album — Artist — Track")
            check.advance()
            clock[0] += 5
            lines = check.render_lines(160, 24)
            assert "1 phases" in lines[-1] and "00:00:15" in lines[-1]
            assert "4.0 phases/min" in lines[-1]
            assert "Checking tracks" in lines[0] and "25%" in lines[0]
            assert "Album — Artist — Track" in lines[1]
            assert "Album" not in lines[0] and "Album" not in lines[-1]
            with dl.Progress("Nested") as inner:
                assert "00:00:15" in inner.render_lines(160, 24)[-1]
    assert dl.Progress._operation is None


def test_planned_work_is_not_reset_between_phases(terminal):
    with dl.Progress.operation():
        dl.Progress.plan_overall(10)
        with dl.Progress("Checking tracks", 4, track_overall=True) as check:
            check.advance(4)
            assert "40%" in check.render_lines(160, 24)[-1]
        dl.Progress.advance_overall(2)
        with dl.Progress("Downloading tracks", 2, stack_items=True, track_overall=True) as transfer:
            transfer.advance()
            transfer.note_rows(["Album A — Track A", "Album B — Track B"])
            lines = transfer.render_lines(160, 24)
            assert "70%" in lines[-1] and "50%" in lines[0]
            assert "Album A" in lines[1] and "Album B" in lines[2]
            narrow = transfer.render_lines(79, 3)
            assert len(narrow) == 3
            assert "more active" in narrow[1]
            assert "70%" in narrow[-1]
            assert "Downloading tracks" in transfer.render_lines(160, 1)[0]
            transfer._render()
            assert transfer.drawn_rows == 4
            dl.Progress.clear()
            assert transfer.drawn_rows == 0
        with dl.Progress("Finishing", 3, track_overall=True) as finish:
            finish.advance(3)
            assert "100%" in finish.render_lines(160, 24)[-1]


def test_operation_reset_and_interruption(terminal):
    with dl.Progress.operation():
        first = dl.Progress._operation
        with dl.Progress.operation():
            assert dl.Progress._operation is first
        with pytest.raises(KeyboardInterrupt):
            with dl.Progress.operation(reset=True):
                assert dl.Progress._operation is not first
                with dl.Progress("Interrupted") as phase:
                    phase._render()
                    raise KeyboardInterrupt
        assert dl.Progress._operation is first
        assert first.completed == 0
    assert dl.Progress._operation is None


def test_operation_respects_disabled_progress(terminal, monkeypatch):
    monkeypatch.setenv("YTMUSIC_PROGRESS", "0")
    with dl.Progress.operation(), dl.Progress("Disabled", 3) as phase:
        assert phase.thread is None
        phase.advance()
    assert not terminal.getvalue()



def test_indeterminate_processing_rate_uses_actual_completed_items(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress.operation(), dl.Progress("Scanning audio") as phase:
        assert "n/a items/min" in phase.prefix(120)
        clock[0] += 30
        phase.advance(12)
        for width in (48, 79, 120, 160):
            lines = phase.render_lines(width, 10)
            assert "24.0 items/min" in lines[0]
            assert "00:00:30" in lines[0]
            assert "0.0 phases/min" in lines[-1]
            assert "%" not in "".join(lines)
            assert all(dl.terminal_cells(line) <= width for line in lines)
        clock[0] += 30
        assert "12.0 items/min" in phase.prefix(120)


def test_overall_footer_styled_as_header_after_worker_rows(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation(), dl.Progress("Checking tracks", 4, stack_items=True) as phase:
        dl.Progress.plan_overall(8)
        phase.note_rows(["Album A", "Album B"])
        phase.advance(2)
        dl.Progress.advance_overall(2)
        phase._render()
        visible = terminal.getvalue().split("\n\r\x1b[2K")[-1]
        assert "Overall planned work" in visible
        assert "\x1b[36m" in visible and "\x1b[32m" in visible
        assert "Album" not in visible


def test_explicit_stages_and_measured_eta(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress.operation():
        dl.Progress.plan_stages(("Scan library", "Verify albums", "Check tracks", "Download tracks"))
        dl.Progress.stage("Scan library")
        with dl.Progress("Scanning") as scan:
            clock[0] += 15
            with dl.Progress("Reading tags", 4) as nested:
                assert "Overall 1/4 Scan library" in nested.render_lines(160, 24)[-1]
            assert "0 phases" in scan.render_lines(160, 24)[-1]
        dl.Progress.stage("Verify albums")
        with dl.Progress("Matching") as matching:
            assert "Overall 2/4 Verify albums" in matching.render_lines(160, 24)[-1]
            assert "1 phases" in matching.render_lines(160, 24)[-1]
            assert "ETA" not in matching.render_lines(160, 24)[-1]
        dl.Progress.plan_overall(12)
        dl.Progress.stage("Check tracks")
        with dl.Progress("Checking tracks", 4, track_overall=True) as check:
            clock[0] += 30
            check.advance(3)
            footer = check.render_lines(160, 24)[-1]
            assert "Overall 3/4 Check tracks" in footer
            assert "25%" in footer and "ETA ~00:01:30" in footer
        dl.Progress.stage("Download tracks")
        dl.Progress.stage("Check tracks")
        with dl.Progress("Downloading", 8, track_overall=True) as transfer:
            clock[0] += 30
            transfer.advance(3)
            footer = transfer.render_lines(160, 24)[-1]
            assert "Overall 4/4 Download tracks" in footer
            assert "50%" in footer and "ETA ~00:01:00" in footer


def test_recent_errors_reserved_capped_and_footer_stays_last(terminal, monkeypatch):
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 24)
    with dl.Progress.operation(), dl.Progress("Checking tracks", 50, stack_items=True) as phase:
        phase.note_rows([f"Album {index}" for index in range(50)])
        # Twelve rows are reserved even before the first error.
        assert len(phase.render_lines(160, 24)) == 12
        for index in range(20):
            dl.status_print("failure", f"error {index}", file=terminal)
        lines = phase.render_lines(160, 24)
        assert len(lines) == 24
        assert lines[0].find("Checking tracks") >= 0
        assert "Album 0" in lines[1]
        errors = [line for line in lines if line.startswith("× ")]
        assert len(errors) == 12
        assert errors[0] == "× error 8" and errors[-1] == "× error 19"
        assert "Overall progress" in lines[-1]
        small = phase.render_lines(79, 5)
        assert len(small) <= 5 and "Overall progress" in small[-1]
        phase._render()
        assert phase.drawn_rows == 24
    assert dl.Progress._operation is None
