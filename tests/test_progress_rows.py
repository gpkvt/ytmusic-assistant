"""Shared multi-row terminal progress regression tests."""
import io
import re
from unittest.mock import Mock

import ytmusic_download as dl


def test_align_rows_after_timer_and_sanitize():
    progress = dl.Progress("Classifying genres", 20)
    progress.stream = io.StringIO()
    progress.note_rows(["Artist A — Song A — Rock", "Artist B\n\x1b[2J — Song B — Jazz"])
    rows = progress.render_lines(160, 24)
    assert len(rows) == 3
    assert "Classifying genres" in rows[0] and "Artist" not in rows[0]
    offset = rows[1].index("Artist A")
    assert rows[2].index("Artist B") == offset
    assert "\x1b" not in rows[2] and "\n" not in rows[2]
    assert all(len(line) <= 160 for line in rows)


def test_narrow_terminal_stacks_and_caps_rows():
    progress = dl.Progress("Classifying genres", 20)
    progress.stream = io.StringIO()
    progress.note_rows([f"Artist {i} — Song {i}" for i in range(12)])
    rows = progress.render_lines(60, 5)
    assert len(rows) == 5
    assert "more active" in rows[-1]
    assert all(len(line) <= 60 for line in rows)


def test_clear_entire_block_before_logging(monkeypatch):
    progress = dl.Progress("Working")
    progress.stream = io.StringIO()
    progress.note_rows(["One", "Two", "Three"])
    monkeypatch.setattr(progress, "terminal_width", lambda: 160)
    monkeypatch.setattr(progress, "terminal_height", lambda: 24)
    monkeypatch.setattr(dl.Progress, "_current", progress)
    monkeypatch.setattr(dl.Progress, "_visible", False)
    progress._render()
    assert progress.drawn_rows == 4
    dl.Progress.clear()
    assert progress.stream.getvalue().count("\x1b[1A") == 3
    assert progress.drawn_rows == 0
    assert not dl.Progress._visible
    progress.note_rows([])
    progress._render()
    assert progress.drawn_rows == 1


def test_worker_rows_remain_visible_during_status_updates():
    progress = dl.Progress("Downloading", 8)
    progress.stream = io.StringIO()
    progress.note_rows(["Artist A — Song A", "Artist B — Song B"])
    progress.note("Downloaded another song")
    rows = progress.render_lines(160, 24)
    assert len(rows) == 4
    assert "Downloaded another song" in rows[1]
    assert "Artist A" in rows[2] and "Artist B" in rows[3]
    progress.note_rows(["Artist B — Song B"])
    assert "Artist B" in progress.render_lines(160, 24)[2]
    progress.note_rows([])
    rows = progress.render_lines(160, 24)
    assert len(rows) == 2 and "Downloaded another song" in rows[1]
