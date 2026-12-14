"""GPU telemetry, pane separation and parallel metadata staging regressions."""

from contextlib import closing
from pathlib import Path
import threading
from unittest.mock import Mock

import pytest
import ytmusic_download as download


def test_gpu_utilization_uses_supported_counters(monkeypatch, tmp_path):
    card = tmp_path / "card0"
    (card / "device").mkdir(parents=True)
    (card / "device" / "gpu_busy_percent").write_text("37\n")
    monkeypatch.setattr(download.Path, "glob", lambda *_: [card])
    monkeypatch.setattr(download.shutil, "which", lambda *_: "/usr/bin/nvidia-smi")
    run = Mock(return_value=Mock(returncode=0, stdout="75\nN/A\n101\n0\n"))
    monkeypatch.setattr(download.subprocess, "run", run)
    assert download.read_gpu_utilization() == (37, 75, 0)
    assert run.call_args.kwargs["timeout"] == 1


def test_gpu_header_and_sampling(monkeypatch):
    progress = download.Progress
    read = Mock(return_value=(75, 12))
    monkeypatch.setattr(download, "read_gpu_utilization", read)
    monkeypatch.setattr(progress, "system_load", lambda self: (1.0, 2.0, 3.0))
    monkeypatch.setattr(download.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(progress, "_key_state", None)
    with progress.operation():
        root = progress("Working")
        root.gpu_load()
        progress._operation.gpu_sampler.join(timeout=3)
        assert not progress._operation.gpu_sampler.is_alive()
        header = root.application_header(120, 24)
        assert "Load 1.00 2.00 3.00 | GPU 75%/12%" in header
        assert header.endswith("Strg+C to quit")
        assert read.call_count == 1
        assert download.terminal_cells(header) == 120


def test_message_separator_geometry(monkeypatch):
    progress = download.Progress
    with progress.operation():
        root = progress("Working")
        monkeypatch.setattr(progress, "_session_root", root)
        monkeypatch.setattr(root, "phase_lines", lambda width, height: ["Working"] + ["Track"] * (height > 1))
        monkeypatch.setattr(root, "unicode_symbols", lambda: True)
        phase, start, capacity, messages = root.message_layout(80, 24, [])
        assert phase[-1] == "─" * 80
        assert capacity == 16
        assert messages == start + len(phase)
        assert messages + capacity == 23
        # A tiny viewport keeps the phase and footer without a divider.
        phase, _, _, _ = root.message_layout(80, 3, [])
        assert "─" * 80 not in phase


def test_parallel_stages_are_cleaned_when_consumer_closes(monkeypatch, tmp_path):
    progress = download.Progress
    monkeypatch.setattr(progress, "enabled", False)
    monkeypatch.setattr(download, "default_worker_count", lambda *_: 2)
    monkeypatch.setattr(download, "genre_probe", lambda *_: {})
    monkeypatch.setattr(download, "genre_probe_tags", lambda data: data)
    barrier = threading.Barrier(2)
    cache = Mock()
    cache.eligible.return_value = True
    cache.stamp.side_effect = download.AudioTagCache.stamp
    plans = []
    for index in range(2):
        path = tmp_path / f"{index}.webm"
        path.write_bytes(b"original")
        plans.append((dict(path=path, stamp=cache.stamp(path), tags={}), {"title": str(index)}))

    def stage(path, *_args, **_kwargs):
        barrier.wait(timeout=3)
        temporary = path.with_suffix(".stage")
        temporary.write_bytes(b"staged")
        return temporary, cache.stamp(temporary)

    monkeypatch.setattr(download, "stage_missing_metadata", stage)
    with closing(download.iter_staged_missing_metadata(plans, tmp_path, "ffmpeg", "ffprobe",
                                                       cache=cache)) as stages:
        plan, staged = next(stages)
        assert plan == plans[0]
        assert isinstance(staged, tuple)
        assert staged[0].exists()
        # Do not consume the second stage, simulating cancellation.
    assert not list(tmp_path.glob("*.stage"))
    assert all(plan[0]["path"].read_bytes() == b"original" for plan in plans)
    cache.replace_tagged_audio.assert_not_called()


def test_publish_rejects_changed_stage_and_original(tmp_path):
    path = tmp_path / "original.webm"
    stage = tmp_path / ".stage.webm"
    path.write_bytes(b"original")
    stage.write_bytes(b"staged")
    cache = Mock()
    cache.eligible.return_value = True
    cache.stamp.side_effect = download.AudioTagCache.stamp
    original_stamp = cache.stamp(path)
    staged = stage, cache.stamp(stage)
    stage.write_bytes(b"changed stage")
    with pytest.raises(download.DownloadError, match="Staged metadata changed"):
        download.publish_missing_metadata(path, staged, cache=cache, stamp=original_stamp)
    staged = stage, cache.stamp(stage)
    path.write_bytes(b"changed original")
    with pytest.raises(download.DownloadError, match="Original changed"):
        download.publish_missing_metadata(path, staged, cache=cache, stamp=original_stamp)
    cache.replace_tagged_audio.assert_not_called()
