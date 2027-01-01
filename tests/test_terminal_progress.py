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
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 24)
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
            assert len(rows) == 3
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
              "Removing superseded filenames", "短い名前", "A" * 300]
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


@pytest.mark.parametrize("width,height,visible", [(160, 30, 29), (79, 30, 29),
                                                    (160, 18, 17), (79, 2, 1),
                                                    (79, 1, 0), (160, 1, 0)])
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
    assert len(progress.render_lines(160, 40)) == 25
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
    ("info", "⠿", ">", "97"),
    ("success", "✓", "+", "32"),
    ("warning", "⠿", "!", "33"),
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
    printer.assert_called_once_with("× Error: example", file=tty, flush=True,
                                    _diagnostic_recorded=True)


def test_operation_survives_sequential_and_nested_phases(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress.operation():
        with dl.Progress("Scanning") as scan:
            clock[0] += 10
            lines = scan.render_lines(160, 24)
            assert len(lines) == 24 and "Scanning" in lines[17]
            assert lines[-1].startswith(scan.indicator() + " Overall progress")
            assert "0 phases" in lines[-1] and "00:00:10" in lines[-1]
        with dl.Progress("Checking tracks", 4, stack_items=True) as check:
            check.note("Album — Artist — Track")
            check.advance()
            clock[0] += 5
            lines = check.render_lines(160, 24)
            assert "1 phases" in lines[-1] and "00:00:15" in lines[-1]
            assert "Checking tracks" in lines[17] and "25%" in lines[17]
            assert "Album — Artist — Track" in lines[18]
            assert "Album" not in lines[17] and "Album" not in lines[-1]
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
            assert "70%" in lines[-1] and "50%" in lines[17]
            assert "Album A" in lines[18] and "Album B" in lines[19]
            assert len(transfer.render_lines(79, 3)) == 3
            assert "Downloading tracks" in transfer.render_lines(160, 1)[0]
            transfer._render()
            assert transfer.drawn_rows == 24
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



def test_unknown_length_rate_and_footer(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    with dl.Progress.operation():
        dl.Progress.plan_phases(("Scanning", "Matching", "Downloading"))
        dl.Progress.start_phase("Scanning")
        with dl.Progress("Reading local tags", stack_items=True) as phase:
            phase.note("Artist — Album")
            phase.advance(120)
            clock[0] += 60
            lines = phase.render_lines(120, 10)
            assert "120 processed" in lines[7] and "2.0/s" in lines[7]
            assert lines[7].endswith("00:01:00")
            assert "Artist — Album" in lines[8]
            assert "Overall phase 1/3" in lines[-1] and "phase 2.0/s" in lines[-1]
            assert "00:01:00" in lines[-1]
            assert "   0/   3   0%" in lines[-1]
            assert "ETA" not in lines[7] + lines[-1]
            narrow = phase.render_lines(48, 3)
            assert "2.0/s" in narrow[0] and narrow[0].endswith("00:01:00")
        dl.Progress.start_phase("Matching")
        with dl.Progress("Matching loose songs") as phase:
            phase.advance(3)
            clock[0] += 30
            assert "6.0/min" in phase.prefix(120)
            footer = phase.render_lines(120, 10)[-1]
            assert "Overall phase 2/3" in footer and "   1/   3  33%" in footer
            assert "ETA" not in footer
        dl.Progress.start_phase("Downloading")
        dl.Progress.plan_overall(20)
        with dl.Progress("Downloading tracks", 20, track_overall=True) as phase:
            phase.advance(5)
            clock[0] += 10
            lines = phase.render_lines(160, 10)
            assert "Overall work P3/3" in lines[-1]
            assert "25%" in lines[-1] and "00:01:40" in lines[-1]
            assert "ETA~00:00:30" in lines[7] and "ETA~00:00:30" in lines[-1]


def test_unknown_worker_rate_is_updated(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    from concurrent.futures import ThreadPoolExecutor

    with dl.Progress("Providers") as root, ThreadPoolExecutor(max_workers=1) as pool:
        def work():
            with dl.Progress("Reading tracks") as worker:
                clock[0] += 60
                worker.advance(120)
                return next(iter(root.activities.values()))[0]

        assert "2.0/s" in root.submit(pool, "Provider", work).result(timeout=5)


def test_diagnostics_reserve_sixteen_lines_and_keep_footer_last(terminal):
    with dl.Progress.operation():
        with dl.Progress("Checking tracks", 20, stack_items=True) as phase:
            phase.note_rows([f"Track {i}" for i in range(50)])
            lines = phase.render_lines(120, 24)
            assert len(lines) == 24
            assert lines[1:17] == [""] * 16
            assert "Checking tracks" in lines[17]
            for i in range(20):
                dl.Progress.remember_diagnostic(f"Error {i}")
            lines = phase.render_lines(120, 24)
            assert lines[1:17] == [f"Error {i}" for i in range(4, 20)]
            assert len(lines) <= 24
            assert "Checking tracks" in lines[17]
            assert "Overall progress" in lines[-1]
            assert len(dl.Progress._operation.diagnostics) == 20
            small = phase.render_lines(120, 5)
            assert len(small) <= 5 and "Overall progress" in small[-1]
            assert small[1] == "Error 19"
            assert "Checking tracks" in small[2]
            assert "Checking tracks" in phase.render_lines(120, 1)[0]


def test_task_column_expands_without_changing_other_fields(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    title = "A deliberately long artist and album name with 日本語 characters and an extended edition"
    bar = dl.Progress(title, 4000)
    bar.started = clock[0]
    bar.completed = 1000
    clock[0] += 60
    narrow, wide, wider = (bar.prefix(width) for width in (120, 160, 240))
    assert dl.terminal_cells(narrow.split("[", 1)[0]) > 39
    assert dl.terminal_cells(wide.split("[", 1)[0]) > dl.terminal_cells(narrow.split("[", 1)[0])
    assert dl.terminal_cells(wider.split("[", 1)[0]) > dl.terminal_cells(wide.split("[", 1)[0])
    assert wide.split("[", 1)[1] == wider.split("[", 1)[1]
    assert "ETA~00:03:00" in wide and "16.7/s" in wide
    assert title in wider
    assert all(dl.terminal_cells(line) <= width for line, width in zip((narrow, wide, wider), (120, 160, 240)))


def test_full_width_indeterminate_title_and_worker_rows(monkeypatch):
    monkeypatch.setattr(dl.time, "monotonic", lambda: 160.0)
    title = "Scanning " + "日本語" * 40
    phase = dl.Progress(title)
    phase.started = 100.0
    phase.completed = 120
    phase.item = "Current artist — album"
    lines = phase.render_lines(240, 24)
    assert len(lines) == 2
    assert "2.0/s" in lines[0] and lines[0].endswith("00:01:00")
    assert dl.terminal_cells(lines[0]) == 240
    assert lines[1].endswith("Current artist — album")
    assert "Current artist" not in lines[0]
    assert dl.terminal_cells(phase.prefix(120)) <= 120


def test_footer_stays_at_bottom_when_items_and_diagnostics_change(terminal, monkeypatch):
    height = [24]
    monkeypatch.setattr(dl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: height[0])
    with dl.Progress.operation():
        dl.Progress.plan_overall(100)
        with dl.Progress("Checking tracks", 20, stack_items=True) as phase:
            for count in (0, 7, 1, 50, 0):
                phase.note_rows([f"Track {i}" for i in range(count)])
                dl.Progress.remember_diagnostic(f"Warning {count}")
                lines = phase.render_lines(120, height[0])
                assert len(lines) == height[0]
                assert "Checking tracks" in lines[17]
                assert "Overall planned work" in lines[23]
                phase._render()
                assert phase.drawn_rows == height[0]
            # Identical frames produce no output. A changed item is drawn
            # in place without clearing unchanged headers or adding newlines.
            with dl.Progress._lock:
                monkeypatch.setattr(phase, "indicator", lambda status=None: "*")
                monkeypatch.setattr(dl.Progress._operation, "indicator", lambda status=None: "*")
                phase._render()
                before = len(terminal.getvalue())
                phase._render()
                assert terminal.getvalue()[before:] == ""
                phase.note_rows(["Changed item"])
                phase._render()
                redraw = terminal.getvalue()[before:]
                assert "Changed item" in redraw
                assert "\x1b[2K" not in redraw and "\n" not in redraw
                assert "Overall planned work" not in redraw
                assert "Checking tracks" not in redraw
                assert redraw.endswith("\x1b[5B\r")
            height[0] = 8
            phase._render()
            assert phase.drawn_rows == 8
            assert "Overall planned work" in phase.render_lines(120, 8)[7]
        with dl.Progress("Downloading tracks", 10) as phase:
            phase._render()
            assert phase.drawn_rows == 8
            assert "Overall planned work" in phase.render_lines(120, 8)[7]


def test_footer_frame_clears_for_permanent_messages(terminal, capsys):
    with dl.Progress.operation(), dl.Progress("Scanning") as phase:
        phase._render()
        assert phase.drawn_rows == 24
        dl.progress_print("Permanent log")
        assert phase.drawn_rows == 0
        assert not dl.Progress._visible
        assert "Permanent log" in capsys.readouterr().out
        phase._render()
        assert phase.drawn_rows == 24
        assert "Overall progress" in phase.render_lines(120, 24)[-1]


def test_collection_header_only_on_large_viewport_and_read_once(terminal, monkeypatch):
    from unittest.mock import Mock

    snapshot = Mock(return_value={
        "cached_audio_records": 12345, "song_title_credit_pairs": 12000,
        "album_credit_title_year_groups": 987, "artist_names": 654, "distinct_genres": 42,
    })
    monkeypatch.setattr(dl, "collection_progress_snapshot", snapshot)
    with dl.Progress.operation(), dl.Progress("Checking tracks") as phase:
        assert len(phase.render_lines(120, 24)) == 24
        assert not any("Music collection" in line for line in phase.render_lines(71, 40))
        snapshot.assert_not_called()
        lines = phase.render_lines(120, 32)
        assert len(lines) == 32
        assert lines[1].startswith("Music collection (cached local metadata)")
        assert " ╎ Processing rate / minute" in lines[1]
        assert "12,345" in lines[2] and "12,000" in lines[2]
        assert "987" in lines[3] and "654" in lines[3] and "42" in lines[3]
        assert lines[4].startswith("─") and "┴" in lines[4]
        assert lines[5] == ""
        assert "Checking tracks" in lines[6]
        assert lines[15:31] == [""] * 16
        assert "Overall progress" in lines[-1]
        phase.note("Artist — Album")
        dl.Progress.remember_diagnostic("Error 1")
        lines = phase.render_lines(120, 40)
        assert lines[23] == "Error 1"
        assert lines[5] == ""
        assert "Checking tracks" in lines[6] and "Artist — Album" in lines[7]
        assert "Overall progress" in lines[39]
        assert "Music collection" not in "\n".join(phase.render_lines(120, 24))
        snapshot.assert_called_once_with()


def test_collection_snapshot_reads_existing_default_library_only(tmp_path, monkeypatch):
    import sqlite3

    monkeypatch.setattr(dl.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    config = tmp_path / "config" / "ytmusic-assistant"
    assert dl.collection_progress_snapshot() == {}
    assert not config.exists()
    config.mkdir(parents=True)
    path = config / "audio-tags.sqlite3"
    with sqlite3.connect(path) as db:
        for statement in dl.AUDIO_TAG_SCHEMA:
            db.execute(statement)
        def record(root, inode, title, artist, album, genre):
            return (str(root), 1, inode, 100, 1, 1, "song.webm", "{}", title, artist,
                    artist, album, genre, "2024", "1", "1", 1.0)
        db.executemany("INSERT INTO audio_tags VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
            record(tmp_path / "Music", 1, "Song A", "Artist", "Album", "Rock"),
            record(tmp_path / "Music", 2, "Song B", "Artist", "Album", "Pop"),
            record(tmp_path / "Other", 3, "Other", "Other", "Other", "Jazz"),
        ])
    original = path.read_bytes()
    assert dl.collection_progress_snapshot() == {
        "cached_audio_records": 2, "artist_names": 1, "song_title_credit_pairs": 2,
        "album_credit_title_year_groups": 1, "distinct_genres": 2,
    }
    assert path.read_bytes() == original
    path.unlink()
    path.write_text("invalid database")
    # Unreadable is distinct from empty, so the last good snapshot is retained.
    assert dl.collection_progress_snapshot() is None


def test_missing_collection_snapshot_is_not_retried_each_redraw(terminal, monkeypatch):
    from unittest.mock import Mock

    snapshot = Mock(return_value={})
    monkeypatch.setattr(dl, "collection_progress_snapshot", snapshot)
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        for _ in range(3):
            lines = phase.render_lines(120, 40)
            assert "Processing rate / minute" in lines[1]
            assert lines[23:39] == [""] * 16
            assert lines[8] == ""
            assert "Work" in lines[9]
            assert "Overall progress" in lines[-1]
    snapshot.assert_called_once_with()


def test_throughput_graph_measures_intervals_and_keeps_footer(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Scanning") as phase:
        lines = phase.render_lines(120, 32)
        assert "Collecting samples" in lines[2]
        phase.advance(10)
        clock[0] += 5
        lines = phase.render_lines(120, 32)
        assert "Avg 120.0/min" in lines[2]
        assert [row[-1] for row in lines[3:7]] == ["⢸"] * 4
        assert all(len(row) == 120 for row in lines[3:7])
        assert lines[8] == ""
        assert "Scanning" in lines[9]
        assert lines[10:31] == [""] * 21
        phase.advance(5)
        clock[0] += 5
        lines = phase.render_lines(120, 32)
        assert "Avg 60.0/min" in lines[2]
        assert [row[-1] for row in lines[3:7]] == ["⡇"] * 2 + ["⣿"] * 2
        clock[0] += 5
        lines = phase.render_lines(120, 32)
        assert "Avg 0.0/min" in lines[2]
        assert [row[-2:] for row in lines[3:7]] == ["⢸ "] * 2 + ["⢸⡇", "⢸⣇"]
        assert len(lines) == 32 and "Overall progress" in lines[-1]
        assert lines[19:31] == [""] * 12
        monkeypatch.setattr(dl.Progress, "RATE_HISTORY_SIZE", 60)
        for _ in range(70):
            clock[0] += 5
            phase.render_lines(120, 24)
        assert len(dl.Progress._operation.rate_samples) == 60
    with dl.Progress.operation(), dl.Progress("Other") as phase:
        assert not dl.Progress._operation.rate_samples


def test_default_history_fills_available_plot_width(terminal, monkeypatch):
    import argparse
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    assert parser.parse_args([]).graph_history == 4096
    monkeypatch.setattr(dl.Progress, "RATE_HISTORY_SIZE", parser.parse_args([]).graph_history)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        overall = dl.Progress._operation
        overall.rate_samples[:] = [100] * 1000
        for style in ("braille", "ascii"):
            monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", style)
            for width in (112, 160, 240, 400):
                rows, start, offset, height = phase.dashboard_layout(width, 50)
                assert offset > 0
                assert len(rows[start + height - 1][offset:]) == width - offset
                assert rows[start + height - 1][offset:] == ("⣿" if style == "braille" else "#") * (width - offset)
        overall.rate_samples[:] = [100] * 2
        monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", "braille")
        rows, start, offset, height = phase.dashboard_layout(240, 50)
        assert rows[start + height - 1][offset:].rstrip("⣿").strip() == ""
        assert rows[start + height - 1].endswith(" ⣿")


def test_dashboard_stacks_when_not_wide_enough(terminal, monkeypatch):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    with dl.Progress.operation(), dl.Progress("Checking tracks") as phase:
        lines = phase.render_lines(80, 32)
        assert "Music collection" in lines[1]
        assert lines[4] == "─" * 80
        assert "Processing rate / minute" in lines[5]
        assert lines[12] == ""
        assert "Checking tracks" in lines[13]
        assert len(lines) == 32 and "Overall progress" in lines[-1]
        assert all(dl.terminal_cells(line) <= 80 for line in lines)


def test_overall_bar_reverses_colors_only_on_footer(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation(), dl.Progress("Checking", 10, track_overall=True) as phase:
        dl.Progress.plan_overall(10)
        phase.advance(5)
        lines = phase.render_lines(120, 24)
        active = phase.styled_line(lines[17], header=True)
        footer = phase.styled_line(lines[-1], header=True, overall=True)
        assert "\x1b[32m" in active and "\x1b[7;" not in active
        assert "\x1b[7;32m" in footer and "\x1b[7;37m" in footer
        assert footer.startswith("\x1b[7m") and footer.endswith("\x1b[K\x1b[0m")
        assert footer.count("\x1b[0m") == 1
        phase._render()
        assert "\x1b[7;32m" in terminal.getvalue().split("\n")[-1]
        monkeypatch.setenv("NO_COLOR", "1")
        assert phase.styled_line(lines[-1], header=True, overall=True) == lines[-1]



def test_throughput_resets_for_each_phase_and_nested_scope(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation():
        dl.Progress.plan_phases(("First", "Second"))
        with dl.Progress("First") as first:
            first.advance(10)
            clock[0] += 5
            first.render_lines(120, 32)
            assert dl.Progress._operation.rate_samples == [120]
            with dl.Progress("Nested") as inner:
                assert not dl.Progress._operation.rate_samples
                inner.advance(5)
                clock[0] += 5
                inner.render_lines(120, 32)
                assert dl.Progress._operation.rate_samples == [60]
            assert not dl.Progress._operation.rate_samples
            first.advance(15)
            clock[0] += 5
            first.render_lines(120, 32)
            assert dl.Progress._operation.rate_samples == [180]
        with dl.Progress("Second") as second:
            lines = second.render_lines(120, 32)
            assert "Collecting samples" in lines[2]
            assert any(row.rstrip().endswith("⢸") for row in lines[3:7])
            assert all(row.endswith(" " * 5) for row in lines[3:7])
            second.advance(1)
            clock[0] += 5
            lines = second.render_lines(120, 32)
            assert "Peak 12.0/min" in lines[2]
            assert "Overall phase 2/2" in lines[-1]
            assert "   1/   2  50%" in lines[-1]


def test_download_phase_history_survives_nested_and_repeated_items(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 5)
    stages = ("Selecting releases", "Resolving targets", "Checking tracks",
              "Downloading tracks", "Processing audio")
    with dl.Progress.operation(), dl.Progress("Preparing downloads") as outer:
        dl.Progress.plan_phases(stages)
        overall = dl.Progress._operation
        for stage in stages:
            dl.Progress.start_phase(stage, phase_rate=True)
            assert overall.rate_samples == []
            token = overall.rate_scope
            for index in range(3):
                with dl.Progress(f"{stage}: album {index}", 2, phase_rate=True) as album:
                    assert overall.rate_scope is token
                    album.advance()
                    with dl.Progress("Nested catalogue work", 20) as nested:
                        nested.advance(20)
                        assert overall.rate_scope is token
                        clock[0] += 5
                        nested.render_lines(120, 32)
                        assert overall.rate_samples == [12] + [24] * index
                    album.advance()
                assert overall.rate_scope is token
                outer.render_lines(120, 32)
                assert overall.rate_sample_count == 1
            dl.Progress.start_phase(stage, phase_rate=True)
            assert overall.rate_scope is token
            assert overall.rate_samples == [12, 24, 24]
        # Speed changes retain both completed and in-flight phase history.
        archived = [phase[:] for phase in overall.rate_previous_phases]
        started = overall.rate_sample_started
        dl.Progress.adjust_graph(b"+")
        assert overall.rate_samples == [12, 24, 24]
        assert overall.rate_previous_phases == archived
        assert overall.rate_sample_count == 1
        assert overall.rate_sample_started == started
        assert overall.rate_scope is token


def test_rate_plot_scale_resists_spikes_without_changing_samples():
    scale = dl.Progress.rate_plot_scale
    assert scale([]) == 0
    assert scale([0] * 100) == 0
    assert scale([100, 50]) == 100
    assert scale([2500] * 4 + [25000]) == 5000
    assert scale([2500, 0] * 20 + [25000]) == 5000
    assert scale([2500] * 60 + [25000] * 60) == 25000
    assert scale([2500] * 20) == 2500


@pytest.mark.parametrize("style,cells", [("braille", 3), ("ascii", 6)])
def test_graph_clips_outliers_but_preserves_raw_peak_and_archived_bars(terminal, monkeypatch, style, cells):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", style)
    with dl.Progress.operation(), dl.Progress("Outer") as phase:
        dl.Progress.plan_phases(("First", "Second"))
        dl.Progress.start_phase("First", phase_rate=True)
        overall = dl.Progress._operation
        measured = [2500] * 5 + [25000]
        overall.rate_samples[:] = measured
        lines = phase.throughput_lines(49, plot_rows=4)
        assert "cap 5000" in lines[0]
        assert "Avg 25,000.0/min | Peak 25,000.0/min" in lines[1]
        assert overall.rate_samples == measured
        plot = lines[-4:]
        # Ordinary samples fill the lower half, while the spike reaches the top.
        assert all(row[-cells:-1].strip() == "" for row in plot[:2])
        assert all(row[-1] != " " for row in plot)
        assert all(row[-cells:].strip() for row in plot[2:])
        assert all(row[-cells:-1].strip() for row in plot[2:])
        dl.Progress.start_phase("Second", phase_rate=True)
        assert overall.rate_previous_phases == [[0.5] * 5 + [1.0]]
        overall.rate_samples[:] = [1000, 1000]
        next_lines = phase.throughput_lines(49, plot_rows=4)
        assert "cap " not in next_lines[0]
        assert "Peak 1,000.0/min" in next_lines[1]
        new_cells = 1 if style == "braille" else 2
        for before, after in zip(plot, next_lines[-4:]):
            assert after[-new_cells-5:-new_cells] == " " * 5
            assert after[-new_cells-5-cells:-new_cells-5] == before[-cells:]


def test_logical_phase_graph_preserves_scale_and_five_column_gap(terminal, monkeypatch):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl.Progress, "RATE_HISTORY_SIZE", 60)
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 5)
    with dl.Progress.operation(), dl.Progress("Outer") as outer:
        dl.Progress.plan_phases(("First", "Second"))
        dl.Progress.start_phase("First", phase_rate=True)
        overall = dl.Progress._operation
        overall.rate_samples[:] = [100, 50]
        dl.Progress.start_phase("Second", phase_rate=True)
        assert overall.rate_samples == []
        assert overall.rate_previous_phases == [[1, 0.5]]
        overall.rate_samples[:] = [10, 5]
        for style, columns in (("braille", 1), ("ascii", 2)):
            monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", style)
            plot = outer.throughput_lines(60, plot_rows=4)[-4:]
            bottom = plot[-1]
            assert bottom[-columns-5:-columns] == " " * 5
            assert bottom[-columns-6] != " "
            assert bottom[-1] != " "
            assert "Peak 10.0/min" in outer.throughput_lines(60, plot_rows=4)[1]
        dl.Progress.adjust_graph(b"+")
        assert overall.rate_previous_phases == [[1, 0.5]]
        assert overall.rate_samples == [10, 5]


def test_planned_phase_handoff_keeps_allocated_frame(terminal, monkeypatch):
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 40)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Outer") as outer:
        dl.Progress.plan_phases(("First", "Second"))
        with dl.Progress("First") as first:
            first._render()
            assert dl.Progress._visible
        before = len(terminal.getvalue())
        with dl.Progress("Second") as second:
            second._render()
            assert second.drawn_rows == 40
        outer._render()
        redraw = terminal.getvalue()[before:]
        assert "\x1b[2K" not in redraw and "\n" not in redraw
        assert dl.Progress._visible


def test_multiline_rate_chart_ascii_fallback():
    from types import SimpleNamespace
    with dl.Progress.operation():
        phase = dl.Progress("Work")
        phase.stream = SimpleNamespace(encoding="ascii")
        dl.Progress._operation.rate_samples[:] = [120, 60, 0]
        rows = phase.throughput_lines(12)
        assert len(rows) == 6
        assert rows[2:] == [" " * 9 + "#  ", " " * 9 + "#  ",
                            " " * 9 + "## ", " " * 9 + "##."]
        assert all(row.isascii() and len(row) <= 12 for row in rows)



def test_phase_count_footer_uses_reverse_video_and_no_eta(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation():
        dl.Progress.plan_phases(("First", "Second", "Third"))
        with dl.Progress("Second") as phase:
            footer = phase.render_lines(120, 24)[-1]
            assert "Overall phase 2/3" in footer and "33%" in footer
            assert "ETA" not in footer
            styled = phase.styled_line(footer, header=True, overall=True)
            assert "\x1b[7;32m" in styled and "\x1b[7;37m" in styled


def test_cached_taste_prose_in_terminal_dashboard(terminal, monkeypatch):
    from unittest.mock import Mock
    snapshot = Mock(return_value={"prose": "Leading genres include Rock and Jazz. Prominent artists include Artist A."})
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl, "taste_progress_snapshot", snapshot)
    with dl.Progress.operation(), dl.Progress("Checking") as phase:
        phase.render_lines(120, 24)
        snapshot.assert_not_called()
        for width in (80, 120, 160):
            lines = phase.render_lines(width, 32)
            assert len(lines) == 32
            assert "Musical taste (cached):" in "\n".join(lines)
            assert "Rock" in "\n".join(lines) and "Jazz" in "\n".join(lines)
            assert "Overall progress" in lines[-1]
            assert all(dl.terminal_cells(line) <= width for line in lines)
        snapshot.assert_called_once_with()


def test_taste_progress_snapshot_is_read_only(tmp_path, monkeypatch):
    import json
    import sqlite3
    monkeypatch.setattr(dl.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    config = tmp_path / "config" / "ytmusic-assistant"
    assert dl.taste_progress_snapshot() == {}
    assert not config.exists()
    config.mkdir(parents=True)
    path = config / "taste.sqlite3"
    with sqlite3.connect(path) as db:
        for statement in dl.TASTE_SCHEMA:
            db.execute(statement)
        db.execute("INSERT INTO taste_profiles VALUES (?, ?, ?, ?, ?)",
                   ("limusic", "all-time", None, 0,
                    json.dumps({"music_entries": 2, "top_genres": [{"name": "Rock", "count": 2}]})))
    original = path.read_bytes()
    result = dl.taste_progress_snapshot()
    assert result["prose"] == "Leading genres include Rock."
    assert result["tags"][0] == ("Genres", [("Rock", 100.0)])
    assert result["consumption"] == [{"label": "Limusic (all-time)", "count": 2, "unit": "music plays"}]
    assert path.read_bytes() == original
    assert not (config / "sqlite-write.lock").exists()



@pytest.mark.parametrize("planned", [False, True])
def test_entire_overall_footer_is_inverted_and_padded(terminal, monkeypatch, planned):
    import re
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(dl.time, "monotonic", lambda: 100.0)
    with dl.Progress.operation(), dl.Progress("Scanning") as phase:
        if planned:
            dl.Progress.plan_overall(10)
            dl.Progress.advance_overall(5)
        for width in (48, 120, 200):
            plain = phase.render_lines(width, 24)[-1]
            styled = phase.styled_line(plain, header=True, overall=True, width=width)
            assert styled.startswith("\x1b[7m")
            assert styled.endswith("\x1b[K\x1b[0m")
            assert styled.count("\x1b[0m") == 1
            visible = re.sub(r"\x1b\[[0-9;]*[mK]", "", styled)
            assert visible.rstrip() == plain.rstrip()
            assert dl.terminal_cells(visible) == width
        with dl.Progress._lock:
            phase._render()
            before = len(terminal.getvalue())
            if planned:
                dl.Progress.advance_overall(1)
            else:
                dl.Progress._operation.completed += 1
            phase._render()
            redraw = terminal.getvalue()[before:]
            assert "\x1b[7m" in redraw
            assert "\x1b[K\x1b[0m\x1b[K" not in redraw
            assert "\n" not in redraw
        monkeypatch.setenv("NO_COLOR", "1")
        assert phase.styled_line(plain, header=True, overall=True, width=200) == plain



def test_taste_cloud_consumption_respects_dashboard_budget(terminal, monkeypatch):
    from unittest.mock import Mock
    snapshot = Mock(return_value={
        "prose": "Leading genres include Rock and Jazz. Prominent artists include Artist A.",
        "tags": [("Genres", [("Rock", 100), ("Jazz", 60)]),
                 ("Artists", [("Artist A", 90), ("Artist B", 40)]),
                 ("Songs", [("Song A — Artist A", 80)]),
                 ("Albums", [("Album A — Artist A", 70)])],
        "consumption": [
            {"label": "Last.fm (all-time)", "count": 10000, "unit": "scrobbles", "distinct_songs": 500},
            {"label": "Limusic (all-time)", "count": 2000, "unit": "music plays", "listening_hours": 100.5},
            {"label": "ListenBrainz (recent sample)", "count": 500, "unit": "listens"},
        ],
    })
    monkeypatch.setattr(dl, "taste_progress_snapshot", snapshot)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    with dl.Progress.operation(), dl.Progress("Checking tracks") as phase:
        phase.note("Current item")
        dl.Progress.remember_diagnostic("Error 1")
        for width, height in ((80, 32), (80, 50), (120, 32), (160, 50)):
            lines = phase.render_lines(width, height)
            joined = "\n".join(lines)
            assert len(lines) == height and all(dl.terminal_cells(line) <= width for line in lines)
            assert "Music collection" in joined
            # The stacked graph leaves room for collection totals only at 80x32.
            if (width, height) != (80, 32):
                assert "10,000 scrobbles" in joined and "2,000 music plays" in joined
                assert "500 listens" in joined and "100.5 h recorded" in joined
                assert "Genre tags (0–100)" in joined and "Artist tags (0–100)" in joined
                assert "Rock" in joined
            assert "Checking tracks" in joined and "Current item" in joined
            assert "Overall progress" in lines[-1]
            assert lines.index("Error 1") == height - 17
            end = 1 + len(phase.dashboard_lines(width, height))
            assert lines[end] == ""
            assert "Checking tracks" in lines[end + 1]
        snapshot.assert_called_once_with()



def test_braille_rate_chart_uses_two_samples_per_cell_and_color(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        dl.Progress._operation.rate_samples[:] = [100, 25, 50, 0, 100]
        rows = phase.throughput_lines(2)
        assert len(rows) == 6
        # The oldest of five samples falls outside the two-cell/four-sample window.
        assert [row for row in rows[2:]] == [" ⢸", " ⢸", "⢸⢸", "⣿⣸"]
        assert phase.styled_line("left | ⣿", graph=(7, 0)) == "left | \x1b[35m⣿\x1b[0m"
        monkeypatch.setenv("NO_COLOR", "1")
        assert phase.styled_line("left | ⣿", graph=(7, 0)) == "left | ⣿"


def test_progress_options_and_live_adjustments(terminal, monkeypatch):
    import argparse
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    for name in ("RATE_SAMPLE_SECONDS", "RATE_HISTORY_SIZE", "REFRESH_SECONDS", "GRAPH_STYLE",
                 "RATE_GRAPH_ROWS", "GRAPH_ALIGN", "KEYS_ENABLED", "MOUSE_ENABLED"):
        monkeypatch.setattr(dl.Progress, name, getattr(dl.Progress, name))
    args = parser.parse_args(["--graph-interval", "2", "--graph-history", "20",
                              "--progress-refresh", "0.5", "--graph-style", "ascii",
                              "--graph-height", "6"])
    dl.Progress.configure_options(args)
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        phase.advance(5)
        clock[0] += 1
        phase.render_lines(120, 32)
        assert not dl.Progress._operation.rate_samples
        clock[0] += 1
        lines = phase.render_lines(120, 32)
        assert "(2s samples)" in lines[1]
        assert "150.0/min" in lines[2] and lines[3][-1] == "#"
        dl.Progress.adjust_graph(b"-")
        assert dl.Progress.RATE_SAMPLE_SECONDS == 1.9
        assert dl.Progress._operation.rate_samples == [150]
        phase.advance(2)
        clock[0] += 2
        assert "60.0/min" in phase.render_lines(120, 32)[2]
        for key in (b"[", b"]", b"<", b">", b",", b".", b"h", b"H", b"a", b"g", b"="):
            assert not dl.Progress.adjust_graph(key)
        assert dl.Progress.RATE_HISTORY_SIZE == 20
        assert dl.Progress.REFRESH_SECONDS == 0.5
        assert phase.dashboard_layout(120, 32)[3] == 6
        assert not dl.Progress.GRAPH_ALIGN
        assert dl.Progress.GRAPH_STYLE == "ascii"
        dl.Progress.adjust_graph(b"+")
        assert dl.Progress.RATE_SAMPLE_SECONDS == 2
        assert len(phase.render_lines(120, 32)) == 32


@pytest.mark.parametrize("argv", [
    ["--graph-interval", "0"], ["--graph-interval", "nan"],
    ["--graph-history", "241"], ["--graph-history", "1.5"],
    ["--progress-refresh", "inf"], ["--graph-style", "invalid"],
    ["--graph-height", "1"], ["--graph-height", "13"], ["--graph-height", "3.5"],
])
def test_invalid_progress_options(argv):
    import argparse
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(argv)
    assert exc.value.code == 2


def test_progress_keys_opt_out_and_tty_restore(terminal, monkeypatch):
    import os
    import pty
    import termios
    from types import SimpleNamespace
    master, slave = pty.openpty()
    try:
        original = termios.tcgetattr(slave)
        stream = SimpleNamespace(isatty=lambda: True, fileno=lambda: slave)
        monkeypatch.setattr(dl.sys, "stdin", stream)
        monkeypatch.setattr(dl.sys, "stderr", stream)
        monkeypatch.setattr(dl.os, "tcgetpgrp", lambda fd: os.getpgrp())
        monkeypatch.setattr(dl.Progress, "KEYS_ENABLED", False)
        monkeypatch.setattr(dl.Progress, "MOUSE_ENABLED", False)
        with dl.Progress.operation():
            dl.Progress.start_keys()
            assert dl.Progress._key_state is None
            monkeypatch.setattr(dl.Progress, "KEYS_ENABLED", True)
            dl.Progress.start_keys()
            flags = termios.tcgetattr(slave)[3]
            assert not flags & (termios.ICANON | termios.ECHO)
            assert flags & termios.ISIG == original[3] & termios.ISIG
            dl.Progress.stop_keys()
            assert termios.tcgetattr(slave) == original
            dl.Progress.start_keys()
        assert dl.Progress._key_state is None
        assert termios.tcgetattr(slave) == original
    finally:
        dl.Progress.stop_keys()
        os.close(master)
        os.close(slave)


def test_dashboard_uses_fixed_height_and_preserves_workers(terminal, monkeypatch):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        for height in (32, 40, 60):
            rows, start, offset, graph_height = phase.dashboard_layout(120, height)
            assert start == 2 and offset == 0
            assert graph_height == 4
            assert len(rows) == 7
            lines = phase.render_lines(120, height)
            assert lines[8] == ""
            assert "Work" in lines[9]
        phase.note_rows([f"Worker {i}" for i in range(12)])
        lines = phase.render_lines(120, 40)
        assert len(lines) == 40
        assert all(f"Worker {i}" in "\n".join(lines) for i in range(12))
        assert lines[-1].find("Overall progress") >= 0
        assert phase.dashboard_layout(120, 40)[3] == 4
        assert lines[8] == ""
        assert "Work" in lines[9] and "Worker 0" in lines[10]


def test_single_line_taste_tags_omit_daily_counts(terminal, monkeypatch):
    categories = [("Genres", [(f"Genre {i}", 100 - i) for i in range(10)]),
                  ("Artists", [(f"Artist {i}", 90 - i) for i in range(10)])]
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {
        "tags": categories,
        "daily": [("2026-12-12", {"Last.fm": 15, "Limusic": 10}),
                  ("2026-12-11", {"ListenBrainz": 20})],
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        tags = phase.taste_tag_lines(categories, 60)
        assert len(tags) == 2
        assert tags[0].startswith("Genre tags") and "Genre 0" in tags[0]
        assert tags[1].startswith("Artist tags") and "Artist 0" in tags[1]
        assert "Genre 9" not in tags[0] and "Artist 9" not in tags[1]
        assert all(dl.terminal_cells(row) <= 60 for row in tags)
        for width, height in ((80, 32), (120, 32), (160, 60)):
            lines = phase.render_lines(width, height)
            joined = "\n".join(lines)
            assert "Daily UTC" not in joined
            assert "Genre tags" in joined and "Artist tags" in joined
            assert joined.count("Genre tags") == joined.count("Artist tags") == 1
            assert len(lines) == height
            assert all(dl.terminal_cells(line) <= width for line in lines)
            assert "Overall progress" in lines[-1]


def test_tag_cloud_takes_priority_over_daily_rows(terminal, monkeypatch):
    daily = [(f"2026-12-{day:02d}", {"Last.fm": day}) for day in range(12, 5, -1)]
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {
        "prose": "Leading genre is Rock.",
        "tags": [("Genres", [("Rock", 100)]), ("Artists", [("Artist", 90)]),
                 ("Songs", [("Song", 80)]), ("Albums", [("Album", 70)])],
        "consumption": [
            {"label": "Last.fm (recent)", "count": 100, "unit": "scrobbles"},
            {"label": "ListenBrainz (recent sample)", "count": 50, "unit": "listens"},
            {"label": "Limusic (all-time)", "count": 30, "unit": "music plays"},
        ],
        "daily": daily,
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        phase.note("Current item")
        narrow = phase.collection_lines(80, 32, max_rows=11)
        assert not any(row.startswith("Daily UTC") for row in narrow)
        assert any(row.startswith("Musical taste") for row in narrow)
        for category in ("Genre", "Artist", "Song", "Album"):
            assert any(row.startswith(category + " tags") for row in narrow)
        wide = "\n".join(phase.render_lines(160, 50))
        assert "Daily UTC" not in wide
        assert all(category + " tags" in wide for category in ("Genre", "Artist", "Song", "Album"))
        assert dl.Progress._operation.taste_snapshot["daily"] == daily


def test_dashboard_sections_and_graph_key_legend(terminal, monkeypatch):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {
        "consumption": [{"label": "Last.fm (recent)", "count": 100, "unit": "scrobbles"}],
        "daily": [("2026-12-12", {"Last.fm": 15}), ("2026-12-11", {"Last.fm": 20})],
        "prose": "Leading genre is Rock.",
        "tags": [("Genres", [("Rock", 100)])],
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        rows = phase.collection_lines(80, 50)
        assert [i for i, row in enumerate(rows) if not row] == [3, 5, 7]
        assert "Rock" in rows[6] and "Genre tags" in rows[8]
        assert not any(row.startswith("Daily UTC") for row in rows)
        compact = phase.collection_lines(80, 32, max_rows=7)
        assert [row for row in compact if row] == [row for row in rows if row]
        with monkeypatch.context() as m:
            # Simulate the already-tested foreground-TTY opt-in state.
            m.setattr(dl.Progress, "_key_state", (0, None))
            for width in (80, 112, 160):
                dashboard, start, offset, plot_height = phase.dashboard_layout(width, 50)
                assert plot_height == (4 if width < 112 else len(dashboard) - start - 1)
                assert "[-] 1000ms [+]" in dashboard[start - 1]
                assert "Collecting samples" in dashboard[start - 1]
                assert "Full-width history" not in "\n".join(dashboard)
                assert "Hist [[" not in "\n".join(dashboard)
                assert "Draw [<]" not in "\n".join(dashboard)
                assert all(dl.terminal_cells(row) <= width for row in dashboard)
            m.setattr(dl.Progress, "GRAPH_STYLE", "off")
            dashboard, start, offset, plot_height = phase.dashboard_layout(120, 50)
            assert start is None and plot_height == 0
            assert "[-]" not in "\n".join(dashboard)


def test_progress_mouse_mode_restored_on_stop_and_exit(terminal, monkeypatch):
    import os
    import pty
    import termios
    from types import SimpleNamespace
    master, slave = pty.openpty()
    try:
        original = termios.tcgetattr(slave)
        stream = SimpleNamespace(isatty=lambda: True, fileno=lambda: slave,
                                 write=terminal.write, flush=terminal.flush)
        monkeypatch.setattr(dl.sys, "stdin", stream)
        monkeypatch.setattr(dl.sys, "stderr", stream)
        monkeypatch.setattr(dl.os, "tcgetpgrp", lambda fd: os.getpgrp())
        monkeypatch.setattr(dl.Progress, "KEYS_ENABLED", True)
        monkeypatch.setattr(dl.Progress, "MOUSE_ENABLED", True)
        with dl.Progress.operation():
            dl.Progress.start_keys()
            assert dl.Progress._mouse_active
            assert "\x1b[?1000h\x1b[?1006h" in terminal.getvalue()
            dl.Progress.stop_keys()
            assert not dl.Progress._mouse_active
            assert dl.Progress._key_state is None
            assert termios.tcgetattr(slave) == original
            assert terminal.getvalue().endswith("\x1b[?1006l\x1b[?1000l")
            dl.Progress.start_keys()
            assert dl.Progress._mouse_active
        assert not dl.Progress._mouse_active
        assert dl.Progress._key_state is None
        assert termios.tcgetattr(slave) == original
        assert terminal.getvalue().endswith("\x1b[?1006l\x1b[?1000l")
    finally:
        dl.Progress.stop_keys()
        os.close(master)
        os.close(slave)


def test_default_graph_controls_on_pty_without_flags(terminal, monkeypatch):
    import argparse
    import os
    import pty
    import select
    import termios
    from types import SimpleNamespace
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    for name in ("RATE_SAMPLE_SECONDS", "RATE_HISTORY_SIZE", "REFRESH_SECONDS", "GRAPH_STYLE",
                 "RATE_GRAPH_ROWS", "GRAPH_ALIGN", "KEYS_ENABLED", "MOUSE_ENABLED"):
        monkeypatch.setattr(dl.Progress, name, getattr(dl.Progress, name))
    dl.Progress.configure_options(parser.parse_args(["--no-progress-mouse"]))
    assert dl.Progress.KEYS_ENABLED and not dl.Progress.MOUSE_ENABLED
    dl.Progress.configure_options(parser.parse_args(["--no-progress-keys"]))
    assert not dl.Progress.KEYS_ENABLED and not dl.Progress.MOUSE_ENABLED
    dl.Progress.configure_options(parser.parse_args([]))
    assert dl.Progress.KEYS_ENABLED and dl.Progress.MOUSE_ENABLED

    master, slave = pty.openpty()
    try:
        original = termios.tcgetattr(slave)
        stream = SimpleNamespace(isatty=lambda: True, fileno=lambda: slave,
                                 write=terminal.write, flush=terminal.flush)
        monkeypatch.setattr(dl.sys, "stdin", stream)
        monkeypatch.setattr(dl.sys, "stderr", stream)
        monkeypatch.setattr(dl.os, "tcgetpgrp", lambda fd: os.getpgrp())
        monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 40)
        monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
        with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
            phase._render()
            assert dl.Progress._key_state is not None and dl.Progress._mouse_active
            assert "[-] 1000ms [+]" in terminal.getvalue()
            assert "\x1b[?1000h\x1b[?1006h" in terminal.getvalue()
            os.write(master, b"-")
            assert select.select([slave], [], [], 1)[0]
            assert phase.poll_keys()
            assert dl.Progress.RATE_SAMPLE_SECONDS == 0.9
            phase._render()
            assert "[-] 900ms [+]" in terminal.getvalue()
            y, x = next(cell for cell, key in phase._refresh_targets.items() if key == b"+")
            dashboard, start, _, _ = phase.dashboard_layout(120, 40)
            assert y == start + 1
            assert "[-] 900ms [+]" in phase.drawn_lines[y - 1]
            os.write(master, f"\x1b[<0;{x};{y}M".encode())
            assert select.select([slave], [], [], 1)[0]
            assert phase.poll_keys()
            assert dl.Progress.RATE_SAMPLE_SECONDS == 1
            phase._render()
            assert "[-] 1000ms [+]" in terminal.getvalue()
        assert dl.Progress._key_state is None and not dl.Progress._mouse_active
        assert termios.tcgetattr(slave) == original
    finally:
        dl.Progress.stop_keys()
        os.close(master)
        os.close(slave)


def test_graph_refresh_controls_and_mouse_events(terminal, monkeypatch):
    import argparse
    parser = argparse.ArgumentParser()
    dl.Progress.add_options(parser)
    for name in ("RATE_SAMPLE_SECONDS", "RATE_HISTORY_SIZE", "REFRESH_SECONDS", "GRAPH_STYLE",
                 "RATE_GRAPH_ROWS", "GRAPH_ALIGN", "KEYS_ENABLED", "MOUSE_ENABLED",
                 "_mouse_active", "_key_buffer"):
        monkeypatch.setattr(dl.Progress, name, getattr(dl.Progress, name))
    dl.Progress.configure_options(parser.parse_args([]))
    assert dl.Progress.KEYS_ENABLED and dl.Progress.MOUSE_ENABLED
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 40)
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        phase._render()
        control = phase.refresh_control_line()
        phase._refresh_targets = phase.refresh_targets(["heading", "stats ╎ Avg 123/min | Peak 456/min | " + control + "   "], 8)
        assert len(phase._refresh_targets) == 6
        phase.drawn_rows, phase.drawn_width = 40, 120
        assert dl.Progress._visible
        monkeypatch.setattr(dl.Progress, "_mouse_active", True)
        (y, x) = next(cell for cell, key in phase._refresh_targets.items() if key == b"-")
        event = f"\x1b[<0;{x};{y}M".encode()
        assert not phase.handle_progress_input(event[:5])
        assert phase.handle_progress_input(event[5:])
        assert dl.Progress.RATE_SAMPLE_SECONDS == 0.9
        assert not phase.handle_progress_input(b",")
        assert dl.Progress.REFRESH_SECONDS == 0.125
        assert not phase.handle_progress_input(event[:-1] + b"m")
        assert not phase.handle_progress_input(b"\x1b[<0;1;1M")
        assert not phase.handle_progress_input(b"\x1b[1;5A")
        assert dl.Progress.REFRESH_SECONDS == 0.125
        assert phase.handle_progress_input(b"+")
        assert dl.Progress.RATE_SAMPLE_SECONDS == 1
        assert "[-] 1000ms [+]" in phase.refresh_control_line()
        monkeypatch.setattr(dl.Progress, "_mouse_active", False)
        assert not phase.handle_progress_input(event)
        assert dl.Progress.REFRESH_SECONDS == 0.125


def test_aligned_graph_and_active_phase_are_stable(terminal, monkeypatch):
    from unittest.mock import Mock
    snapshot = Mock(return_value={
        "consumption": [{"label": "Last.fm (recent)", "count": 100, "unit": "scrobbles"}],
        "daily": [("2026-12-12", {"Last.fm": 15}), ("2026-12-11", {"Last.fm": 20})],
        "prose": "Leading genre is Rock.",
        "tags": [("Genres", [("Rock", 100)])],
    })
    monkeypatch.setattr(dl, "taste_progress_snapshot", snapshot)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    with dl.Progress.operation(), dl.Progress("Checking tracks") as phase:
        for height in (32, 50, 80):
            stats = phase.collection_lines(160, height, display_width=80,
                                           max_rows=height - phase.diagnostic_capacity(height) - 6)
            assert "" in stats
            dl.Progress._operation.rate_samples[:] = [100]
            dashboard, start, offset, plot_height = phase.dashboard_layout(160, height)
            assert offset == 83 and start == 2
            assert len(dashboard) == len(stats) + 1 == start + plot_height + 1
            assert all(row.endswith("⢸") for row in dashboard[start:-1])
            for count in (0, 3, 20, 0):
                phase.note_rows([f"Worker {i}" for i in range(count)])
                dl.Progress.remember_diagnostic(f"Warning {count}")
                lines = phase.render_lines(160, height)
                assert len(lines) == height
                assert lines[len(dashboard) + 1] == ""
                assert "Checking tracks" in lines[len(dashboard) + 2]
                if count:
                    assert "Worker 0" in lines[len(dashboard) + 3]
                assert "Warning" in "\n".join(lines[-17:-1])
                assert "Overall progress" in lines[-1]
        snapshot.assert_called_once_with()


def test_graph_control_strip_all_buttons_and_live_values(terminal, monkeypatch):
    for name in ("RATE_SAMPLE_SECONDS", "RATE_HISTORY_SIZE", "REFRESH_SECONDS", "GRAPH_STYLE",
                 "RATE_GRAPH_ROWS", "GRAPH_ALIGN", "_mouse_active", "_key_buffer"):
        monkeypatch.setattr(dl.Progress, name, getattr(dl.Progress, name))
    monkeypatch.setattr(dl.Progress, "RATE_HISTORY_SIZE", 240)
    monkeypatch.setattr(dl.Progress, "RATE_GRAPH_ROWS", 4)
    monkeypatch.setattr(dl.Progress, "GRAPH_ALIGN", True)
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", "braille")
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 40)
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        phase._render()
        assert dl.Progress._visible
        assert phase.drawn_rows == 40 and phase.drawn_width == 120
        monkeypatch.setattr(dl.Progress, "_mouse_active", True)

        def click(key):
            rows = ["Avg 123/min | Peak 456/min | " + phase.refresh_control_line()]
            assert all(len(line) <= 49 for line in rows)
            phase._refresh_targets = phase.refresh_targets(rows)
            y, x = next(cell for cell, action in phase._refresh_targets.items() if action == key)
            assert phase.handle_progress_input(f"\x1b[<0;{x};{y}M".encode())

        monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 5)
        click(b"-")
        assert dl.Progress.RATE_SAMPLE_SECONDS == 4.9
        click(b"+")
        assert dl.Progress.RATE_SAMPLE_SECONDS == 5
        assert not phase.refresh_targets([phase.refresh_control_line()[:-1]])
        assert dl.Progress.GRAPH_ALIGN and dl.Progress.RATE_GRAPH_ROWS == 4
        assert dl.Progress.RATE_HISTORY_SIZE == 240
        assert dl.Progress.GRAPH_STYLE == "braille"
        monkeypatch.setattr(dl.Progress, "_mouse_active", False)


def test_inline_controls_preserve_peak_and_use_two_header_rows(terminal, monkeypatch):
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        with monkeypatch.context() as m:
            m.setattr(dl.Progress, "_key_state", (0, None))
            overall = dl.Progress._operation
            overall.rate_samples[:] = [2500] * 5 + [25000]
            for width in (49, 80, 160):
                rows = phase.throughput_lines(width, plot_rows=4)
                assert len(rows) == 6
                assert "cap 5000" in rows[0]
                assert "Avg 25,000.0" in rows[1] and "Peak 25,000.0" in rows[1]
                assert rows[1].endswith("[-] 1000ms [+]")
                assert "Full-width history" not in rows[1]
                targets = phase.refresh_targets(rows)
                assert len(targets) == 6 and {row for row, _ in targets} == {2}
                for (row, column), key in targets.items():
                    assert rows[row - 1][column - 1] in "[]+-"
                assert not phase.refresh_targets([rows[1][:-1]])
                m.delenv("NO_COLOR", raising=False)
                styled = phase.styled_line(rows[1], control_offset=0)
                assert "\x1b[1;36m[-]\x1b[0m" in styled
                assert "\x1b[1;36m[+]\x1b[0m" in styled
                m.setenv("NO_COLOR", "1")


def test_dashboard_open_dividers_and_control_coordinates(terminal, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {
        "cached_audio_records": 10, "song_title_credit_pairs": 9,
        "album_credit_title_year_groups": 2, "artist_names": 3, "distinct_genres": 4,
    })
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {
        "prose": "Leading artists include Björk and 東京.",
        "tags": [("Artists", [("東京", 100)])],
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        with monkeypatch.context() as m:
            m.setattr(dl.Progress, "_key_state", (0, None))
            for width in (72, 80, 112, 160):
                rows, start, offset, plot_height = phase.dashboard_layout(width, 50)
                assert rows[0].startswith("Music collection")
                assert rows[-1].startswith("─") and rows[-1].endswith("─")
                assert not any(row.startswith(("│", "╎", "┌", "└")) or
                               row.endswith(("│", "╎", "┐", "┘")) for row in rows)
                assert all(dl.terminal_cells(row) == width for row in rows)
                assert start + plot_height == len(rows) - 1
                targets = phase.refresh_targets(rows, offset)
                assert set(targets.values()) == {b"-", b"+"}
                for (y, x), key in targets.items():
                    assert y == start
                    assert dl.progress_width(rows[y - 1], x)[-1] in "[]+-"
                if width >= 112:
                    assert "┴" in rows[-1]
                    assert all(dl.progress_width(row, offset).endswith(" ╎ ") for row in rows[:-1])
                else:
                    assert sum(row == "─" * width for row in rows) == 2
            m.setattr(phase, "stream", SimpleNamespace(encoding="ascii"))
            rows, start, offset, plot_height = phase.dashboard_layout(120, 50)
            assert rows[0].startswith("Music collection") and rows[-1].endswith("-")
            assert "+" in rows[-1]
            assert all(dl.progress_width(row, offset).endswith(" | ") for row in rows[:-1])
            assert set(phase.refresh_targets(rows, offset).values()) == {b"-", b"+"}
        monkeypatch.delenv("NO_COLOR")
        assert phase.styled_line("│⣿│", graph=(1, 0, 1)) == "│\x1b[35m⣿\x1b[0m│"


def test_daily_aggregate_retains_only_recent_observed_utc_days(monkeypatch):
    from datetime import datetime, timezone
    now = int(datetime(2026, 12, 12, 12, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(dl.time, "time", lambda: now)
    data = dl.summarize_taste([
        ("Song", ["Artist"], "Album", 2, None, now),
        ("Song", ["Artist"], "Album", 1, None, now - 86400),
        ("Song", ["Artist"], "Album", 1, None, now - 7 * 86400),
        ("Song", ["Artist"], "Album", 1, None),
        ("", ["Artist"], "Album", 1, None, now),
        ("Song", ["Artist"], "Album", 1, None, now + 86400),
    ], lambda *_: [])
    assert data["daily_utc_end"] == "2026-12-12"
    assert data["daily_music_entries_utc"] == {"2026-12-11": 1, "2026-12-12": 2}


def test_limusic_daily_summary_counts_music_not_excluded_media(monkeypatch):
    import json
    import sqlite3
    from datetime import datetime, timezone
    now = int(datetime(2026, 12, 12, 12, tzinfo=timezone.utc).timestamp())
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE listens(video_id TEXT, played_at INTEGER, secs INTEGER)")
        db.execute("CREATE TABLE listen_songs(video_id TEXT, song_json TEXT)")
        db.executemany("INSERT INTO listen_songs VALUES (?, ?)", [
            ("a", json.dumps({"title": "Song", "artists": "Artist"})),
            ("b", json.dumps({"title": "Episode", "artists": "Artist", "is_episode": True})),
        ])
        db.executemany("INSERT INTO listens VALUES (?, ?, ?)", [
            ("a", now - 1, 120), ("a", now - 2, 120), ("a", now - 86400, 120),
            ("b", now - 1, 120), ("a", now - 7 * 86400, 120),
        ])
        assert dl.limusic_daily_summary(db, now)["daily_music_entries_utc"] == {
            "2026-12-11": 1, "2026-12-12": 2}


def test_application_header_fits_and_preserves_fixed_footer(terminal, monkeypatch):
    monkeypatch.setattr(dl, "application_version", lambda: "0.1.0+pr.123")
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase:
        with dl.Progress._lock, monkeypatch.context() as m:
            m.setattr(dl.Progress, "_key_state", (0, None))
            for width, height in ((120, 40), (80, 24), (45, 10), (18, 4), (120, 3)):
                phase.note("Current item")
                lines = phase.render_lines(width, height)
                assert len(lines) == height
                assert all(dl.terminal_cells(line) <= width for line in lines)
                assert "00:" in lines[-1]
                assert any("Work" in line for line in lines[:-1])
                if height >= 4:
                    assert lines[0].startswith("ytmusic")
                    assert dl.terminal_cells(lines[0]) == width
                if width >= 80 and height >= 4:
                    assert lines[0].startswith("ytmusic-assistant 0.1.0+pr.123")
                    assert lines[0].endswith("Strg+C or q to quit")
            m.setattr(dl.Progress, "_key_state", None)
            assert phase.render_lines(120, 24)[0].endswith("Strg+C to quit")


def test_quit_key_requests_normal_interrupt_even_without_graph(terminal, monkeypatch):
    import signal
    from unittest.mock import Mock
    kill = Mock()
    monkeypatch.setattr(dl.os, "kill", kill)
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", "off")
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        phase.handle_progress_input(b"\x1bq")
        phase.handle_progress_input(b"\x1bOq")
        assert not phase.handle_progress_input(b"+")
        kill.assert_not_called()
        phase.handle_progress_input(b"qq")
        kill.assert_called_once_with(dl.os.getpid(), signal.SIGINT)
        assert not dl.Progress._key_buffer



def test_application_header_inverts_full_width_like_footer(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        phase._render()
        plain = phase.render_lines(120, 24)[0]
        expected = "\x1b[7m" + plain + "\x1b[K\x1b[0m"
        assert phase.drawn_lines[0] == expected
        assert dl.terminal_cells(plain) == 120
        assert phase.drawn_lines[-1].startswith("\x1b[7m")
        assert not phase.drawn_lines[13].startswith("\x1b[7m")
        # A compact row also fills all usable cells, even if its text is short.
        assert phase.styled_line("app", app_header=True, width=8) == "\x1b[7mapp     \x1b[K\x1b[0m"
        monkeypatch.setenv("NO_COLOR", "1")
        phase._render()
        assert phase.drawn_lines[0] == plain
        monkeypatch.delenv("NO_COLOR")
        monkeypatch.setenv("TERM", "dumb")
        assert phase.styled_line(plain, app_header=True, width=120) == plain


def test_graph_average_uses_complete_actual_intervals(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 5)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        overall = dl.Progress._operation
        # A burst followed by idle time is one interval average.
        clock[0] += 1
        phase.advance(100)
        phase.sample_throughput()
        assert overall.rate_samples == []
        clock[0] += 4
        phase.sample_throughput()
        assert overall.rate_samples == [1200]
        assert "Avg 1,200.0/min" in phase.throughput_lines(120)[1]
        # An interval delayed by the scheduler uses actual elapsed seconds.
        clock[0] += 2
        phase.advance(20)
        clock[0] += 4
        phase.sample_throughput()
        assert overall.rate_samples == [1200, 200]
        assert "Avg 200.0/min | Peak 1,200.0/min" in phase.throughput_lines(120)[1]
        # Redraws cannot create samples or turn a partial interval into a rate.
        phase.sample_throughput()
        assert len(overall.rate_samples) == 2
        clock[0] += 5
        phase.sample_throughput()
        assert overall.rate_samples == [1200, 200, 0]
        assert "Avg 0.0/min" in phase.throughput_lines(120)[1]


@pytest.mark.parametrize("status,message,expected,printed", [
    ("warning", "example", "Warning: example", "⠿ example"),
    ("warning", "Warning: example", "Warning: example", "⠿ Warning: example"),
    ("warning", "WARNING: warning: example", "Warning: example", "⠿ Warning: example"),
    ("warning", "  warning: WARNING: warning: example", "Warning: example", "⠿ Warning: example"),
    ("warning", "example contains warning: details", "Warning: example contains warning: details", "⠿ example contains warning: details"),
    ("failure", "Error: error: example", "Error: example", "× Error: example"),
    ("failure", "Failed: example", "Error: Failed: example", "× Failed: example"),
])
def test_status_print_does_not_duplicate_severity(terminal, status, message, expected, printed):
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        output = io.StringIO()
        dl.status_print(status, message, file=output)
        assert output.getvalue() == printed + "\n"
        assert dl.Progress._operation.diagnostics == [expected]
        marker = "⠿" if status == "warning" else "×"
        assert marker + " " + expected in phase.render_lines(120, 24)


def test_warning_error_markers_in_live_and_permanent_output(terminal, monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        dl.status_print("warning", "Warning: example", file=terminal)
        dl.progress_print("ERROR: provider failure", file=terminal)
        dl.progress_print("ordinary diagnostic", file=terminal)
        assert "\x1b[33m⠿\x1b[0m Warning: example\n" in terminal.getvalue()
        assert "\x1b[31m×\x1b[0m ERROR: provider failure\n" in terminal.getvalue()
        assert dl.Progress._operation.diagnostics == [
            "⠿ Warning: example", "× ERROR: provider failure", "⠿ ordinary diagnostic"]
        phase._render()
        assert phase.drawn_lines[1] == "\x1b[33m⠿\x1b[0m Warning: example"
        assert phase.drawn_lines[2] == "\x1b[31m×\x1b[0m ERROR: provider failure"
        assert phase.drawn_lines[3] == "\x1b[97m⠿\x1b[0m ordinary diagnostic"
        monkeypatch.setenv("NO_COLOR", "1")
        phase._render()
        assert phase.drawn_lines[1] == "⠿ Warning: example"
        assert phase.drawn_lines[2] == "× ERROR: provider failure"
        redirected = io.StringIO()
        dl.progress_print("WARNING: provider detail", file=redirected)
        assert redirected.getvalue() == "WARNING: provider detail\n"


@pytest.mark.parametrize("start,keys,expected", [
    (0.25, b"+++--", [0.3, 0.4, 0.5, 0.4, 0.3]),
    (0.3, b"--++", [0.25, 0.25, 0.3, 0.4]),
    (0.35, b"+--+", [0.4, 0.3, 0.25, 0.3]),
    (1.05, b"-+", [1.0, 1.1]),
    (59.95, b"++--", [60, 60, 59.9, 59.8]),
    (4.1, b"+-", [4.2, 4.1]),
])
def test_graph_interval_controls_snap_to_grid(monkeypatch, start, keys, expected):
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", start)
    for key, interval in zip(keys, expected):
        assert dl.Progress.adjust_graph(bytes([key]))
        assert dl.Progress.RATE_SAMPLE_SECONDS == interval


def test_graph_interval_change_preserves_inflight_rate(terminal, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(dl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dl.Progress, "RATE_SAMPLE_SECONDS", 1)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        overall = dl.Progress._operation
        phase.advance(10)
        clock[0] += 1
        phase.sample_throughput()
        assert overall.rate_samples == [600]
        phase.advance(6)
        clock[0] += 0.5
        started = overall.rate_sample_started
        assert dl.Progress.adjust_graph(b"+")
        assert overall.rate_samples == [600]
        assert overall.rate_sample_count == 6
        assert overall.rate_sample_started == started
        phase.sample_throughput()
        assert overall.rate_samples == [600]
        assert dl.Progress.adjust_graph(b"-")
        assert dl.Progress.adjust_graph(b"-")
        clock[0] += 0.5
        phase.sample_throughput()
        assert overall.rate_samples == [600, 360]
        assert "Avg 360.0/min | Peak 600.0/min" in phase.throughput_lines(120)[1]



@pytest.mark.parametrize("width,style", [(160, "braille"), (80, "ascii"), (120, "off")])
def test_terminal_taste_tags_colored_without_changing_layout(terminal, monkeypatch, width, style):
    import re
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", style)
    monkeypatch.setattr(dl.Progress, "terminal_width", lambda self: width)
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 50)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    monkeypatch.setattr(dl, "taste_progress_snapshot", lambda: {
        "tags": [("Genres", [("Rock", 100), ("Jazz", 20)]),
                 ("Artists", [("Björk", 100)]),
                 ("Songs", [("Song", 100)]),
                 ("Albums", [("Album", 100)])],
    })
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        phase._render()
        colored = phase.drawn_lines[:]
        for category, name, color in (("Genre", "Rock", "31"), ("Artist", "Björk", "31"),
                                      ("Song", "Song", "31"), ("Album", "Album", "31")):
            row = next(line for line in colored if line.startswith(category + " tags"))
            assert f"\x1b[1;{color}m{name} " in row
        genre = next(line for line in colored if line.startswith("Genre tags"))
        assert "\x1b[34mJazz " in genre
        if style != "off" and width >= 112:
            assert "\x1b[0m" in genre.split("╎")[0]
            assert "\x1b[" not in genre.split("╎")[0].split("\x1b[0m")[-1]
        monkeypatch.setenv("NO_COLOR", "1")
        phase._render()
        for row in phase.drawn_lines:
            if " tags (0" in row:
                assert "\x1b[" not in row
                original = next(line for line in colored if line.startswith(row.split(" tags")[0] + " tags"))
                assert re.sub(r"\x1b\[[0-9;]*m", "", original) == row


@pytest.mark.parametrize("category", ["Genre", "Artist", "Song", "Album"])
@pytest.mark.parametrize("symbol", ["█", "#"])
def test_tag_color_depends_only_on_displayed_weight(terminal, monkeypatch, category, symbol):
    monkeypatch.delenv("NO_COLOR")
    with dl.Progress("Work") as phase, dl.Progress._lock:
        prefix = f"{category} tags (0-100): "
        tags = [f"Tag{i} {symbol * i} {i * 20}" for i in range(1, 6)]
        line = prefix + "  ".join(tags)
        colors = ("34", "36", "32", "1;33", "1;31")
        expected = prefix + "  ".join(
            f"\x1b[{color}m{tag}\x1b[0m" for color, tag in zip(colors, tags))
        assert phase.styled_line(line, tag_width=120) == expected
        monkeypatch.setenv("TERM", "dumb")
        assert phase.styled_line(line, tag_width=120) == line


def test_diagnostic_scrollback_holds_position_and_returns_live(terminal, monkeypatch):
    monkeypatch.setattr(dl.Progress, "GRAPH_STYLE", "off")
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        for i in range(40):
            dl.Progress.remember_diagnostic(f"Warning {i}")
        assert phase.diagnostic_lines(120, 24) == [f"Warning {i}" for i in range(24, 40)]
        assert not phase.handle_progress_input(b"\x1b[5")
        assert phase.handle_progress_input(b"~")
        assert phase.diagnostic_lines(120, 24) == [f"Warning {i}" for i in range(8, 24)]
        for i in range(40, 45):
            dl.Progress.remember_diagnostic(f"Warning {i}")
        assert phase.diagnostic_lines(120, 24) == [f"Warning {i}" for i in range(8, 24)]
        assert phase.handle_progress_input(b"\x1b[A")
        assert phase.diagnostic_lines(120, 24)[0] == "Warning 7"
        assert phase.handle_progress_input(b"\x1b[B")
        assert phase.diagnostic_lines(120, 24)[0] == "Warning 8"
        with monkeypatch.context() as m:
            m.setattr(dl.Progress, "_key_state", (0, None))
            header = phase.application_header(120, 24)
            assert "Diag 9-24/45" in header and "PgUp/PgDn End" in header
        assert phase.handle_progress_input(b"\x1b[F")
        assert phase.diagnostic_lines(120, 24) == [f"Warning {i}" for i in range(29, 45)]
        dl.Progress.remember_diagnostic("Warning 45")
        assert phase.diagnostic_lines(120, 24)[-1] == "Warning 45"


def test_diagnostic_history_cap_and_resize(terminal, monkeypatch):
    monkeypatch.setattr(dl.Progress, "DIAGNOSTIC_HISTORY_SIZE", 20)
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        for i in range(30):
            dl.Progress.remember_diagnostic(f"Error {i}")
        overall = dl.Progress._operation
        assert len(overall.diagnostics) == 20
        assert phase.handle_progress_input(b"\x1b[H")
        assert phase.diagnostic_lines(120, 24)[0] == "Error 10"
        dl.Progress.remember_diagnostic("Error 30")
        assert phase.diagnostic_lines(120, 24)[0] == "Error 11"
        assert len(phase.diagnostic_lines(120, 5)) == 1
        assert len(phase.diagnostic_lines(120, 24)) == 16
        assert phase.handle_progress_input(b"\x1b[6~")
        assert phase.diagnostic_lines(120, 24)[-1] == "Error 30"
    with dl.Progress.operation():
        assert not dl.Progress._operation.diagnostics
        assert dl.Progress._operation.diagnostic_offset == 0


@pytest.mark.parametrize("height", [24, 50])
def test_mouse_wheel_scrolls_only_diagnostic_rows(terminal, monkeypatch, height):
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: height)
    monkeypatch.setattr(dl, "collection_progress_snapshot", lambda: {})
    with dl.Progress.operation(), dl.Progress("Work") as phase, dl.Progress._lock:
        for i in range(30):
            dl.Progress.remember_diagnostic(f"Warning {i}")
        phase._render()
        start, end = phase._diagnostic_region
        with monkeypatch.context() as m:
            m.setattr(dl.Progress, "_mouse_active", True)
            assert not phase.handle_progress_input(b"\x1b[<64;1;1M")
            assert phase.handle_progress_input(f"\x1b[<64;1;{start}M".encode())
            assert phase.diagnostic_lines(120, height)[-1] == "Warning 28"
            assert not phase.handle_progress_input(f"\x1b[<65;1;{end}m".encode())
            assert phase.handle_progress_input(f"\x1b[<65;1;{end}M".encode())
            assert phase.diagnostic_lines(120, height)[-1] == "Warning 29"


def test_command_summary_appears_once_in_final_panel(terminal, monkeypatch, capsys):
    monkeypatch.setattr(dl.Progress, "session_available", classmethod(lambda cls: True))
    monkeypatch.setattr(dl.Progress, "terminal_width", lambda self: 200)
    monkeypatch.setattr(dl.Progress, "terminal_height", lambda self: 40)
    monkeypatch.setattr(dl.Progress, "final_collection_lines", lambda self, *args, **kwargs: ["Music collection (cached)", "Songs: 10", "Albums: 2", "Artists: 1"])
    summary = "Resume cleanup: checkpoints: 2 | journals: 2 | removed_checkpoints: 2 | removed_journals: 2 | skipped: 0 | failed: 0"
    def run():
        dl.command_summary(summary)
        root = dl.Progress._session_root
        assert root is not None
        root.session_exit_code = 0
        root.session_status = "done"
        lines = root.render_lines(200, 40)
        assert "Music collection (cached)" in lines[1]
        assert "(exit 0)" in "\n".join(lines)
        assert not root._operation.diagnostics.offsets
        assert "Resume cleanup" in lines[1]
        return 0
    assert dl.Progress.run_terminal(run) == 0
    output = capsys.readouterr().out
    assert output.count("Resume cleanup:") == 1
    assert "failed: 0" in output


def test_command_summary_plain_output_preserved(capsys):
    dl.command_summary("Test summary: 2 completed")
    assert capsys.readouterr().out == "Test summary: 2 completed\n"
