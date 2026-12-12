import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def load_assistant():
    loader = importlib.machinery.SourceFileLoader(
        "taste_refresh_assistant", str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture
def app(tmp_path, monkeypatch):
    module = load_assistant()
    monkeypatch.setattr(module, "CONFIG", tmp_path)
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    monkeypatch.setattr(module, "limusic_database_path", lambda: tmp_path / "limusic.sqlite")
    for name in ("execute_lastfm", "refresh_listenbrainz_taste", "refresh_limusic_taste", "record_json_result"):
        monkeypatch.setattr(module, name, Mock())
    return module


def args(**values):
    return SimpleNamespace(**{"dry_run": False, **values})


def configure_all(app):
    for name in ("lastfm.json", "listenbrainz.json", "limusic.sqlite"):
        (app.CONFIG / name).touch()


@pytest.mark.parametrize("command", ["Refresh taste", "refresh Taste status", "Refresh taste from all services!"])
def test_combined_aliases(app, command):
    assert app.all_taste_request(command)
    assert not app.all_taste_request("Show Taste status")
    assert not app.all_taste_request("Refresh taste from all my Last.fm tracks")


def test_all_services_and_dry_run(app):
    configure_all(app)
    options = args(dry_run=True)
    app.refresh_all_taste(options)
    assert [c.args[2][1] for c in app.execute_lastfm.call_args_list] == [1000, None]
    assert all(c.args[3] is options for c in app.execute_lastfm.call_args_list)
    app.refresh_listenbrainz_taste.assert_called_once_with(app.CONFIG, ("combined", 1000), None, preview=True)
    app.refresh_limusic_taste.assert_called_once_with(app.CONFIG, None, preview=True)
    assert [row["status"] for row in app.record_json_result.call_args.args[1]["services"]] == ["previewed"] * 3


def test_missing_sources_and_partial_failure(app):
    (app.CONFIG / "lastfm.json").touch()
    (app.CONFIG / "limusic.sqlite").touch()
    app.execute_lastfm.side_effect = app.AssistantError("Unavailable")
    with pytest.raises(app.AssistantError, match="Some taste refreshes failed"):
        app.refresh_all_taste(args())
    app.refresh_listenbrainz_taste.assert_not_called()
    app.refresh_limusic_taste.assert_called_once()
    assert [row["status"] for row in app.record_json_result.call_args.args[1]["services"]] == ["failed", "skipped", "refreshed"]


def test_no_sources(app):
    with pytest.raises(app.AssistantError, match="No configured taste sources"):
        app.refresh_all_taste(args())
    app.execute_lastfm.assert_not_called()
    app.refresh_listenbrainz_taste.assert_not_called()
    app.refresh_limusic_taste.assert_not_called()


def test_offline_overrides(app, tmp_path):
    csv, archive, db = (tmp_path / name for name in ("history.csv", "history.zip", "custom.sqlite"))
    app.refresh_all_taste(args(lastfm_file=csv, listenbrainz_file=archive, limusic_db=db))
    assert [c.args[2][1] for c in app.execute_lastfm.call_args_list] == [1000, "all"]
    app.refresh_listenbrainz_taste.assert_called_once_with(app.CONFIG, ("export-history", None), archive, preview=False)
    app.refresh_limusic_taste.assert_called_once_with(app.CONFIG, db, preview=False)


def test_interrupt_stops_remaining_sources(app):
    configure_all(app)
    app.execute_lastfm.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        app.refresh_all_taste(args())
    app.refresh_listenbrainz_taste.assert_not_called()
    app.refresh_limusic_taste.assert_not_called()


def test_incompatible_flags(app):
    with pytest.raises(app.AssistantError, match="standalone"):
        app.refresh_all_taste(args(db_limit=10))
    app.execute_lastfm.assert_not_called()


def test_cli_bypasses_model(app, monkeypatch):
    monkeypatch.setattr(app, "refresh_all_taste", Mock())
    monkeypatch.setattr(app, "begin_request_metrics", Mock())
    monkeypatch.setattr(app, "finish_request_metrics", Mock())
    monkeypatch.setattr(app, "Model", Mock(side_effect=AssertionError("Unexpected inference")))
    monkeypatch.setattr(app.sys, "argv", ["ytmusic-assistant", "Refresh taste"])
    assert app._main() == 0
    app.refresh_all_taste.assert_called_once()
    app.Model.assert_not_called()
