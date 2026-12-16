"""Explicit provider taste requests must never enter generic inference."""
import runpy
import sys
from pathlib import Path

import pytest

from ytmusic_download import DownloadError, limusic_taste_request, listenbrainz_plan


@pytest.mark.parametrize("command", [
    "refresh limusic taste",
    "  Refresh  Limusic TASTE! ",
    "Refresh taste from Limusic",
    "Refresh my Limusic taste",
    "Refresh taste from my Limusic.",
    "'refresh limusic taste'",
    '"Refresh taste from Limusic."',
    "“Refresh Limusic taste”",
])
def test_limusic_recognition(command):
    assert limusic_taste_request(command)


@pytest.mark.parametrize("command", [
    "Refresh taste", "Refresh ListenBrainz taste",
    "Search for Limusic taste", "Export monthly stats from Limusic",
    "Create a playlist named Limusic taste",
])
def test_limusic_does_not_capture_other_commands(command):
    assert not limusic_taste_request(command)


def test_invalid_limusic_refresh_explains_syntax():
    with pytest.raises(DownloadError, match="Refresh Limusic taste"):
        limusic_taste_request("Refresh Limusic musical taste now")


@pytest.mark.parametrize("command", [
    "Refresh ListenBrainz taste",
    "Refresh taste from ListenBrainz",
    "'Refresh taste from my ListenBrainz!'",
])
def test_listenbrainz_equivalent_aliases(command):
    assert listenbrainz_plan(command) == ("combined", 1000)


@pytest.fixture
def assistant(monkeypatch, tmp_path):
    module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))
    namespace = module["main"].__globals__
    monkeypatch.setitem(namespace, "CONFIG", tmp_path)
    return namespace


@pytest.mark.parametrize("words", [
    ["refresh", "limusic", "taste"],
    ["Refresh Limusic taste."],
    ["Refresh taste from Limusic"],
    ['"refresh limusic taste"'],
])
def test_limusic_cli_routes_before_auth_or_model(assistant, monkeypatch, tmp_path, words):
    db = tmp_path / "limusic.sqlite"
    calls = []

    def refresh(config, path, *, preview):
        calls.append((config, path, preview))

    def unexpected(*args, **kwargs):
        pytest.fail("Explicit Limusic refresh must not initialize inference or catalogue auth")

    monkeypatch.setitem(assistant, "refresh_limusic_taste", refresh)
    monkeypatch.setitem(assistant, "request_model", unexpected)
    monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", "--no-progress",
                                     "--dry-run", "--no-resume-notice",
                                     "--limusic-db", str(db), *words])
    assert assistant["main"]() == 0
    assert calls == [(tmp_path, db, True)]


def test_limusic_resume_aliases_use_same_recipe(assistant, tmp_path):
    import argparse
    args = argparse.Namespace(resume=False, clean_resume=False,
                              benchmark_genres=False, complete_albums=None,
                              limusic_db=tmp_path / "limusic.sqlite")
    canonical = assistant["maintenance_resume_recipe"](args, "Refresh Limusic taste")
    alias = assistant["maintenance_resume_recipe"](args, "Refresh taste from Limusic!")
    assert canonical == alias
    assert canonical["kind"] == "taste-limusic"
