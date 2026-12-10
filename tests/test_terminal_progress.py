"""Terminal progress stays optional, multiline and separate from stdout."""
import io
import threading
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import ytmusic_download as dl


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def terminal(monkeypatch):
    stream = Terminal()
    # Keep pytest's own stderr capture independent of the simulated terminal.
    monkeypatch.setattr(dl, "sys", SimpleNamespace(stderr=stream, stdout=dl.sys.stdout))
    monkeypatch.setattr(dl.Progress, "enabled", True)
    monkeypatch.delenv("YTMUSIC_PROGRESS", raising=False)
    monkeypatch.setenv("TERM", "xterm")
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
        assert "2/4 50%" in terminal.getvalue()
        assert "00:01:05" in terminal.getvalue()
        assert "Artist — Album — Song" in terminal.getvalue()
    assert not bar.thread.is_alive()


def test_unknown_total_and_nested_phases(terminal):
    with dl.Progress("Scan") as outer:
        outer.advance()
        with dl.Progress("Hashing", 2) as inner:
            inner.advance()
            inner._render()
            assert "1/2 50%" in terminal.getvalue()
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
