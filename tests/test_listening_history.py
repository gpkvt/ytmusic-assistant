"""Offline regression tests for full listening-history downloads and dislike safety."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant


@pytest.fixture
def listening(assistant, monkeypatch, tmp_path):
    import ytmusic_listening as module
    monkeypatch.setattr(module, "limusic_database_path",
                        lambda: tmp_path / "missing-limusic.sqlite")
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    return module


def settings(**overrides):
    args = {"dry_run": True, "yes": True, "playlist_directory": False,
            "lastfm_file": None, "listenbrainz_file": None, "limusic_db": None}
    args.update(overrides)
    return SimpleNamespace(**args)


def song(title, ident, status=None):
    row = {"title": title, "videoId": ident,
           "artists": [{"name": "Recording Artist"}],
           "album": {"name": "Actual Album"}}
    if status:
        row["likeStatus"] = status
    return row


@pytest.mark.parametrize("command", [
    "Download all songs I have ever listened to",
    "Download all songs I've ever listened to (except dislikes)",
    "download all my listening history",
    "Get the tracks I have ever listened to except disliked songs",
])
def test_command_recognized(listening, command):
    assert listening.listening_history_request(command)


@pytest.mark.parametrize("command", [
    "Download all my liked songs", "Download all albums by Artist",
    "Remove disliked songs", "Refresh taste",
])
def test_unrelated_commands_not_intercepted(listening, command):
    assert not listening.listening_history_request(command)


def test_disliked_history_excluded_before_any_download(listening, tmp_path):
    yt = SimpleNamespace(
        get_history=lambda: [song("First Song", "AbCdEfGhIj0"),
                             song("Disliked Song", "AbCdEfGhIj1")],
        get_library_songs=lambda limit=None: [song("Disliked Song", "AbCdEfGhIj1", "DISLIKE")])
    result = []
    def download(*args, **kwargs):
        result.append((args, kwargs))
        return 0
    code = listening.download_listening_history(
        yt, settings(), tmp_path, lambda: iter(()), download)
    assert code == 0
    assert len(result) == 1
    assert result[0][0][1] is None  # No local model.
    assert result[0][1]["targets_override"] == [{"kind": "song", "id": "AbCdEfGhIj0"}]
    assert result[0][0][3].dry_run


def test_dislike_from_second_source_excludes_youtube_song(listening, tmp_path, monkeypatch):
    from ytmusic_download import orphan_song_key
    config = tmp_path / "config"
    config.mkdir()
    zipfile = tmp_path / "listenbrainz.zip"
    denied = orphan_song_key("Disliked Song", ["Recording Artist"])
    monkeypatch.setattr(listening, "_listenbrainz_history",
        lambda *args: ({}, 0, {denied}, set(), []))
    yt = SimpleNamespace(
        get_history=lambda: [song("Disliked Song", "AbCdEfGhIj1")],
        get_library_songs=lambda limit=None: [])
    called = Mock()
    code = listening.download_listening_history(
        yt, settings(listenbrainz_file=zipfile), config, lambda: iter(()), called)
    assert code == 0
    called.assert_not_called()


def test_lastfm_album_evidence_and_no_model(listening, tmp_path):
    yt = SimpleNamespace(
        get_history=lambda: [], get_library_songs=lambda limit=None: [],
        search=lambda query, filter, limit: [
            song("Track", "AbCdEfGhIj2"),
            dict(song("Track", "AbCdEfGhIj3"), album={"name": "Other Album"})])
    called = Mock(return_value=0)
    args = settings(lastfm_file=tmp_path / "history.csv")
    code = listening.download_listening_history(
        yt, args, tmp_path / "config",
        lambda: (row for row in [("Track", ["Recording Artist"], "Actual Album")]),
        called)
    assert code == 0
    assert called.call_args.kwargs["targets_override"] == [
        {"kind": "song", "id": "AbCdEfGhIj2"}]
    assert called.call_args.args[1] is None


def test_unmatched_recording_does_not_download(listening, tmp_path):
    yt = SimpleNamespace(
        get_history=lambda: [], get_library_songs=lambda limit=None: [],
        search=lambda query, filter, limit: [song("Different Track", "AbCdEfGhIj2")])
    called = Mock()
    with pytest.raises(listening.DownloadError, match="No matching YouTube Music songs"):
        listening.download_listening_history(
            yt, settings(lastfm_file=tmp_path / "history.csv"), tmp_path / "config",
            lambda: (row for row in [("Track", ["Recording Artist"], "Actual Album")]),
            called)
    called.assert_not_called()


def test_ambiguous_song_editions_are_not_guessed(listening, tmp_path):
    yt = SimpleNamespace(
        get_history=lambda: [], get_library_songs=lambda limit=None: [],
        search=lambda query, filter, limit: [
            song("Track", "AbCdEfGhIj2"), song("Track", "AbCdEfGhIj3")])
    called = Mock()
    with pytest.raises(listening.DownloadError, match="No matching YouTube Music songs"):
        listening.download_listening_history(
            yt, settings(lastfm_file=tmp_path / "history.csv"), tmp_path / "config",
            lambda: (row for row in [("Track", ["Recording Artist"], "Actual Album")]),
            called)
    called.assert_not_called()


def test_configured_feedback_failure_blocks_download(listening, tmp_path):
    def fail(*args, **kwargs):
        raise RuntimeError("no response")
    yt = SimpleNamespace(get_history=lambda: [song("Safe Song", "AbCdEfGhIj0")],
                         get_library_songs=fail)
    called = Mock()
    with pytest.raises(listening.DownloadError, match="Catalogue request failed"):
        listening.download_listening_history(
            yt, settings(), tmp_path, lambda: iter(()), called)
    called.assert_not_called()


def test_full_listenbrainz_pagination_does_not_stop_after_ten_pages(listening, monkeypatch):
    import ytmusic_download as engine
    all_events = [(stamp, f"Song {stamp}", ["Artist"], "", None)
                  for stamp in range(11001, 0, -1)]
    def page(user, token, count, cutoff):
        return [row for row in all_events if row[0] < cutoff][:count]
    monkeypatch.setattr(engine, "listenbrainz_listen_page", page)
    rows = list(engine._listenbrainz_window("someone", None, 1, 12000,
                                            max_pages=20))
    assert len(rows) == 11001
    with pytest.raises(engine.DownloadError, match="ten-page live query limit"):
        list(engine._listenbrainz_window("someone", None, 1, 12000))


def test_fixed_private_resume_scope(listening, tmp_path):
    from ytmusic_download import operation_resume_recipe, operation_resume_command
    saved_auth = tmp_path / "account.json"
    recipe = operation_resume_recipe(
        "listening-download",
        settings(lastfm_file=tmp_path / "lastfm.csv"),
        history_auth=str(saved_auth.absolute()))
    assert operation_resume_command(recipe) == "Download all songs I have ever listened to"
    assert recipe["options"]["history_auth"] == str(saved_auth.absolute())
    assert recipe["options"]["lastfm_file"] == str((tmp_path / "lastfm.csv").absolute())
    with pytest.raises(listening.DownloadError):
        operation_resume_command({"version": 1, "kind": "listening-download", "options": {}})
