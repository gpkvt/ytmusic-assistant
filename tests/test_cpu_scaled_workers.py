import argparse
import concurrent.futures
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

import ytmusic_download as music


@pytest.mark.parametrize(("cores", "limit", "expected"), [
    (1, None, 1), (12, None, 12), (12, 4, 4), (12, 0, 1),
])
def test_affinity_worker_count(monkeypatch, cores, limit, expected):
    monkeypatch.setattr(music.os, "sched_getaffinity", lambda _: set(range(cores)))
    monkeypatch.setattr(music.os, "cpu_count", lambda: 64)
    assert music.default_worker_count(limit) == expected


@pytest.mark.parametrize(("reported", "expected"), [(8, 8), (None, 1)])
def test_cpu_count_fallback(monkeypatch, reported, expected):
    def unavailable(_):
        raise OSError("affinity unavailable")
    monkeypatch.setattr(music.os, "sched_getaffinity", unavailable)
    monkeypatch.setattr(music.os, "cpu_count", lambda: reported)
    assert music.default_worker_count() == expected


@pytest.mark.parametrize(("items", "override", "expected"), [
    (list(range(12)), None, 6), ([1, 2], None, 2),
    (list(range(12)), 3, 3), ([], None, 1),
])
def test_ordered_parallel_pool_default(monkeypatch, items, override, expected):
    monkeypatch.setattr(music.os, "sched_getaffinity", lambda _: set(range(6)))
    monkeypatch.setattr(music.Progress, "enabled", False)
    real = concurrent.futures.ThreadPoolExecutor
    sizes = []

    def pool(*args, **kwargs):
        sizes.append(kwargs["max_workers"])
        return real(*args, **kwargs)

    monkeypatch.setattr(concurrent.futures, "ThreadPoolExecutor", pool)
    assert list(music.parallel_results(items, "Test", lambda item: item * 2,
                                       workers=override)) == [(i, i * 2) for i in items]
    assert sizes == [expected]


def test_catalogue_workers_use_separate_clients(monkeypatch):
    monkeypatch.setattr(music.os, "sched_getaffinity", lambda _: set(range(6)))
    monkeypatch.setattr(music.Progress, "enabled", False)
    created, closed = [], []

    def factory():
        client = object()
        created.append(client)
        return client, lambda: closed.append(client)

    yt = SimpleNamespace(_assistant_read_factory=factory)
    result = list(music.catalogue_results(
        yt, range(10), "Test catalogue", lambda client, item: (client, item)))
    assert len(created) == 6
    assert set(closed) == set(created)
    assert [value[1] for _, value in result] == list(range(10))
    assert all(value[0] in created for _, value in result)


@pytest.mark.parametrize(("cores", "expected"), [(1, 1), (16, 2)])
def test_download_safety_ceiling(monkeypatch, cores, expected):
    monkeypatch.setattr(music.os, "sched_getaffinity", lambda _: set(range(cores)))
    assert music.DownloadThrottle().limit == expected


@pytest.mark.parametrize(("cores", "expected"), [(12, 12), (2048, 1024)])
def test_mp3_default_and_explicit_override(monkeypatch, cores, expected):
    monkeypatch.setattr(music.os, "sched_getaffinity", lambda _: set(range(cores)))
    module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "sync_mp3.py"))
    parser = argparse.ArgumentParser()
    module["add_copy_options"](parser, standalone=True)
    assert parser.parse_args([]).workers == expected
    assert parser.parse_args(["-j", "16"]).workers == 16
    main = argparse.ArgumentParser()
    module["add_copy_options"](main)
    assert main.parse_args([]).workers is None
    assert main.parse_args(["--workers", "16"]).workers == 16
