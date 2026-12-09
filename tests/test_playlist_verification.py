"""Regression tests for post-write playlist verification (no live API calls)."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest


@pytest.fixture
def assistant(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))
    loader = importlib.machinery.SourceFileLoader("assistant_under_test", str(root / "ytmusic-assistant"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(__import__("sys").modules, loader.name, module)
    loader.exec_module(module)
    return module


def track(video_id):
    return {"videoId": video_id, "title": video_id, "artists": [{"name": "Test artist"}]}


def detail(*ids):
    return {"tracks": [track(v) for v in ids], "isEditable": True}


def test_verify_creation_in_requested_order(assistant, capsys):
    yt = Mock()
    yt.get_playlist.return_value = detail("first", "second")
    assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    yt.get_playlist.assert_called_once_with("PLtest", limit=None)
    assert "Verified 2 of 2 created tracks" in capsys.readouterr().out
    yt.add_playlist_items.assert_not_called()


def test_verify_append_allows_existing_tracks(assistant, capsys):
    yt = Mock()
    yt.get_playlist.return_value = detail("existing", "new")
    assistant.verify_write(yt, "PLtest", ["new"])
    assert "Verified 1 of 1 additions" in capsys.readouterr().out


@pytest.mark.parametrize("actual", [("second", "first"), ("first",), ("first", "second", "extra")])
def test_creation_mismatch(assistant, actual):
    yt = Mock()
    yt.get_playlist.return_value = detail(*actual)
    with pytest.raises(assistant.AssistantError, match="inspect the playlist before retrying"):
        assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    yt.get_playlist.assert_called_once_with("PLtest", limit=None)
    yt.create_playlist.assert_not_called()


def test_append_partial_write(assistant):
    yt = Mock()
    yt.get_playlist.return_value = detail("existing", "first")
    with pytest.raises(assistant.AssistantError, match="Some additions could not be verified"):
        assistant.verify_write(yt, "PLtest", ["first", "second"])
    yt.add_playlist_items.assert_not_called()


@pytest.mark.parametrize("response", [None, {}, {"tracks": None}, {"tracks": [None]}, {"tracks": [{"videoId": []}]}])
def test_malformed_readback(assistant, response):
    yt = Mock()
    yt.get_playlist.return_value = response
    with pytest.raises(assistant.AssistantError, match="could not be verified"):
        assistant.verify_write(yt, "PLtest", ["new"])


def test_failed_readback_does_not_expose_api_details_or_retry(assistant):
    yt = Mock()
    yt.get_playlist.side_effect = RuntimeError("sensitive API detail")
    with pytest.raises(assistant.AssistantError, match="inspect the playlist before retrying") as err:
        assistant.verify_write(yt, "PLtest", ["new"])
    assert "sensitive" not in str(err.value)
    yt.get_playlist.assert_called_once_with("PLtest", limit=None)
    yt.add_playlist_items.assert_not_called()
    yt.create_playlist.assert_not_called()


def test_readback_cancellation_propagates(assistant):
    yt = Mock()
    yt.get_playlist.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        assistant.verify_write(yt, "PLtest", ["new"])


def test_create_playlist_calls_real_verification(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = []
    yt.create_playlist.return_value = "PLtest"
    yt.get_playlist.return_value = detail("new")
    monkeypatch.setattr(assistant, "select_liked", Mock(return_value=[track("new")]))
    assistant.create_playlist(yt, Mock(), "create playlist", ("Test", "rock", 1),
                              SimpleNamespace(dry_run=False, yes=True), Mock(), liked=True)
    yt.create_playlist.assert_called_once_with("Test", "", privacy_status="UNLISTED", video_ids=["new"])
    yt.get_playlist.assert_called_once_with("PLtest", limit=None)


def test_append_calls_real_verification(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Test", "playlistId": "PLtest"}]
    yt.get_playlist.side_effect = [detail("existing"), detail("existing"), detail("existing", "new")]
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    monkeypatch.setattr(assistant, "select_liked", Mock(return_value=[track("new")]))
    monkeypatch.setattr(assistant, "dynamic_music_candidates", lambda rows, existing, **kwargs: rows)
    assistant.create_playlist(yt, Mock(), "append", ("Test", "rock", 1),
                              SimpleNamespace(dry_run=False, yes=True), Mock(), liked=True, append=True)
    yt.add_playlist_items.assert_called_once_with("PLtest", ["new"], duplicates=False)
    assert yt.get_playlist.call_args_list == [call("PLtest", limit=None)] * 3


@pytest.mark.parametrize("append", [False, True])
@pytest.mark.parametrize("dry_run", [False, True])
def test_preview_or_cancel_never_writes(assistant, monkeypatch, append, dry_run):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Test", "playlistId": "PLtest"}] if append else []
    yt.get_playlist.return_value = detail("existing")
    monkeypatch.setattr(assistant, "select_liked", Mock(return_value=[track("new")]))
    confirm = Mock(return_value="n")
    assistant.create_playlist(yt, Mock(), "request", ("Test", "rock", 1),
                              SimpleNamespace(dry_run=dry_run, yes=False), confirm, liked=True, append=append)
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    assert yt.get_playlist.call_count == int(append)
    if dry_run:
        confirm.assert_not_called()


def test_configure_catalogue_reads_browser_only(assistant):
    from types import SimpleNamespace
    client = SimpleNamespace()
    assistant.configure_catalogue_reads(client, '{"access_token":"synthetic"}', Mock())
    assert not hasattr(client, "_assistant_read_factory")
    constructor = Mock()
    assistant.configure_catalogue_reads(client, '{"Cookie":"synthetic","Authorization":"SAPISIDHASH synthetic"}', constructor)
    worker, close = client._assistant_read_factory()
    try:
        assert worker is constructor.return_value
        assert constructor.call_args.kwargs["requests_session"] is not None
    finally:
        close()
