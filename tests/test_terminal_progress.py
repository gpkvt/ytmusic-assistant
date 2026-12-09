"""Terminal progress stays optional, single-line and separate from stdout."""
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
