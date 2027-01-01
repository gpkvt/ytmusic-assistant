"""Shared pytest configuration."""
import sys

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem):
    """Keep the ``terminal`` fixture's stderr installed while the test runs.

    Pytest's output capture replaces sys.stderr again between fixture setup and
    the test body, which silently disables live progress without ``-s``.
    """
    stream = pyfuncitem.funcargs.get("terminal")
    if stream is None:
        return (yield)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "stderr", stream)
        return (yield)


@pytest.fixture(autouse=True)
def restore_progress_enabled():
    """In-process CLI runs with --no-progress must not disable later tests."""
    import ytmusic_download as download

    enabled = download.Progress.enabled
    yield
    download.Progress.enabled = enabled
