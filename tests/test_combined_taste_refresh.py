import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from threading import Barrier, current_thread, main_thread, Event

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
    assert [c.args[2][1] for c in app.execute_lastfm.call_args_list] == [10000, None]
    assert all(c.args[3] is options for c in app.execute_lastfm.call_args_list)
    app.refresh_listenbrainz_taste.assert_called_once_with(app.CONFIG, ("combined", 10000), None, preview=True)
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
    assert [c.args[2][1] for c in app.execute_lastfm.call_args_list] == [10000, "all"]
    app.refresh_listenbrainz_taste.assert_called_once_with(app.CONFIG, ("export-history", None), archive, preview=False)
    app.refresh_limusic_taste.assert_called_once_with(app.CONFIG, db, preview=False)


def test_interrupt_discards_unfinished_worker_snapshots(app, monkeypatch):
    import ytmusic_download as download

    configure_all(app)
    monkeypatch.setattr(app, "default_worker_count", lambda limit: limit)
    all_started = Barrier(3)
    publish = Mock()
    monkeypatch.setattr(app, "save_taste_profiles", publish)

    def interrupted(*a, **kw):
        all_started.wait(timeout=5)
        download.save_taste_profiles(app.CONFIG, [("lastfm-live", "recent", 10000, {})])
        raise KeyboardInterrupt

    def wait_for_cancel(*a, **kw):
        all_started.wait(timeout=5)
        cancel = download._taste_worker.state[0]
        assert cancel.wait(5)
        download.check_taste_cancelled()

    app.execute_lastfm.side_effect = interrupted
    app.refresh_listenbrainz_taste.side_effect = wait_for_cancel
    app.refresh_limusic_taste.side_effect = wait_for_cancel
    with pytest.raises(KeyboardInterrupt):
        app.refresh_all_taste(args())
    publish.assert_not_called()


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


def test_services_overlap_and_only_main_thread_publishes(app, monkeypatch):
    import ytmusic_download as download

    configure_all(app)
    monkeypatch.setattr(app, "default_worker_count", lambda limit: limit)
    overlap = Barrier(3)
    published = []

    def stage(service, scope, count):
        assert current_thread() is not main_thread()
        download.save_taste_profiles(app.CONFIG, [(service, scope, count, {})], preview=True)

    def lastfm(yt, model, plan, options, confirm):
        if plan[1] == 10000:
            overlap.wait(timeout=5)
        stage("lastfm-live", str(plan[1]), plan[1])

    def listenbrainz(config, plan, path, *, preview):
        overlap.wait(timeout=5)
        stage("listenbrainz", "recent", plan[1])

    def limusic(config, path, *, preview):
        overlap.wait(timeout=5)
        stage("limusic", "all-time", None)

    def publish(config, profiles, *, preview):
        assert current_thread() is main_thread()
        assert preview
        published.extend(profiles)

    app.execute_lastfm.side_effect = lastfm
    app.refresh_listenbrainz_taste.side_effect = listenbrainz
    app.refresh_limusic_taste.side_effect = limusic
    monkeypatch.setattr(app, "save_taste_profiles", publish)
    app.refresh_all_taste(args(dry_run=True))
    assert len(published) == 4
    assert {row[0] for row in published} == {"lastfm-live", "listenbrainz", "limusic"}
    assert not (app.CONFIG / "taste.sqlite3").exists()


def test_bounded_listenbrainz_recent_sample_exceeds_one_page(monkeypatch, tmp_path):
    import ytmusic_download as download

    events = [(stamp, "Song", ["Artist"], "Album", None)
              for stamp in range(1200, 0, -1)]
    pages = []

    def page(user, token, count, cutoff):
        pages.append((count, cutoff))
        return [event for event in events if event[0] < cutoff][:count]

    monkeypatch.setattr(download, "listenbrainz_listen_page", page)
    monkeypatch.setattr(download, "read_listenbrainz_config", lambda _: ("user", None))
    monkeypatch.setattr(download, "taste_genre_lookup", lambda _: lambda *_: ())
    save = Mock()
    monkeypatch.setattr(download, "save_taste_profiles", save)
    download.refresh_listenbrainz_taste(tmp_path, ("recent", 10000), preview=True)
    profile = save.call_args.args[1][0]
    assert profile[:3] == ("listenbrainz", "recent", 10000)
    assert profile[3]["music_entries"] == 1200
    assert profile[3]["bounded_live_sample"]
    assert len(pages) == 2


def test_full_listenbrainz_loved_collection_exceeds_1000(monkeypatch):
    import ytmusic_download as download

    def get(endpoint, params, token):
        offset = params["offset"]
        rows = [{"recording_msid": str(i), "score": 1, "user_id": "user",
                 "track_metadata": {"track_name": f"Song {i}", "artist_name": "Artist"}}
                for i in range(offset, min(offset + params["count"], 1201))]
        return {"feedback": rows, "total_count": 1201, "offset": offset, "count": len(rows)}

    monkeypatch.setattr(download, "listenbrainz_get", get)
    result = download.listenbrainz_feedback("user", None, 1, lambda *_: ())
    assert result["music_entries"] == result["feedback_entries"] == 1201


def test_worker_progress_names_include_phase_and_count(monkeypatch):
    import io
    import ytmusic_download as download

    monkeypatch.setattr(download.Progress, "enabled", False)
    root = download.Progress("Taste", 3)
    root.stream = io.StringIO()
    with root.activity("Last.fm"):
        with download.Progress("Last.fm loved tracks") as phase:
            phase.advance(12)
            phase.note("Artist — Song")
            assert "Last.fm — loved tracks (12 processed) — Artist — Song" in root.activities[next(iter(root.activities))]
    assert not root.activities


def test_cancelled_worker_cannot_stage(tmp_path):
    import ytmusic_download as download

    cancel = Event()
    with download.collect_taste_profiles(cancel) as pending:
        cancel.set()
        with pytest.raises(download.DownloadError, match="interrupted"):
            download.save_taste_profiles(tmp_path, [], preview=True)
    assert not pending
