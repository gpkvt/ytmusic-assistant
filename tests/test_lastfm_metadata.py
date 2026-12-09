"""Last.fm metadata regression tests, entirely mocked."""
import json
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def config(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    file = tmp_path / "lastfm.json"
    file.write_text(json.dumps({"username": "synthetic", "api_key": "a" * 32}), encoding="utf-8")
    file.chmod(0o600)
    return file


def response(scope="album", artist="Artist", title="Album", names=("Indie Rock", "my favourites", "Shoegaze")):
    attrs = {"artist": artist}
    if scope == "album":
        attrs["album"] = title
    return {"toptags": {"@attr": attrs, "tag": [{"name": n, "count": 10} for n in names]}}


@pytest.fixture
def resolver(tmp_path, monkeypatch):
    # Never use the real user's shared provider state in mocked API tests.
    runtime = tmp_path / "provider-rates"
    runtime.mkdir(mode=0o700)
    monkeypatch.setattr(dl, "provider_runtime_directory", lambda: runtime)
    config(tmp_path)
    model = Mock()
    model.genre_model_identity = "synthetic"
    obj = dl.MusicGenreResolver(model, config=tmp_path)
    yield obj
    obj.close()


def test_album_cache_and_provenance(resolver, tmp_path):
    resolver.lastfm_request = Mock(return_value=response())
    resolver.entity_genre = Mock(side_effect=AssertionError("MusicBrainz should not run"))
    assert resolver.resolve({}, {"album": "Album", "artist": "Artist"}) == ("Indie Rock; Shoegaze", "lastfm-album")
    resolver.model.ask.assert_not_called()
    with_cache = dl.MusicGenreResolver(None, config=tmp_path)
    try:
        with_cache.lastfm_request = Mock(side_effect=AssertionError("cache should be used"))
        assert with_cache.lastfm_genre("album", "album", "artist") == "Indie Rock; Shoegaze"
        evidence = with_cache.db.execute("SELECT confidence, evidence FROM genre_evidence").fetchall()
        assert any(c == "community-tags" and json.loads(e)["provider"] == "Last.fm" for c, e in evidence)
        assert all("a" * 32 not in e and "my favourites" not in e for _, e in evidence)
    finally:
        with_cache.close()


def test_artist_is_hint(resolver):
    resolver.lastfm_request = Mock(side_effect=[response(names=()), response("artist", names=("Rock",))])
    resolver.entity_genre = Mock(return_value="")
    resolver.model.ask.return_value = {"genres": ["Ambient"]}
    assert resolver.resolve({}, {"album": "Album", "artist": "Artist"}) == ("Ambient", "local-ai-assisted")
    assert resolver.model.ask.call_args.args[1]["artist_genre_evidence"] == ["Rock"]


def test_reject_mismatch(resolver):
    resolver.lastfm_request = Mock(return_value=response(artist="Other"))
    assert resolver.lastfm_genre("album", "Album", "Artist") == ""
    assert resolver.lastfm_incomplete
    assert resolver.lastfm_outcome == "identity mismatch"
    assert resolver.db.execute("SELECT count(*) FROM genres").fetchone()[0] == 0


def test_empty_cache_expires(resolver):
    resolver.lastfm_request = Mock(return_value=response(names=("not a genre",)))
    assert not resolver.lastfm_genre("album", "Album", "Artist")
    key, source = resolver.db.execute("SELECT key, source FROM genres").fetchone()
    assert source == "lastfm-no-tags"
    resolver.db.execute("UPDATE genres SET checked=0")
    assert resolver.cached(key) is None


def test_rate_limit_has_no_retry_or_credential_logging(resolver, monkeypatch, capsys):
    import urllib.request
    opener = Mock()
    opener.open.side_effect = HTTPError("https://example.invalid/?key=secret", 429, "secret", {}, None)
    monkeypatch.setattr(urllib.request, "build_opener", Mock(return_value=opener))
    assert not resolver.lastfm_genre("album", "Album", "Artist")
    assert resolver.lastfm_outcome == "request failed"
    assert not resolver.lastfm_genre("artist", "Artist", "Artist")
    assert resolver.lastfm_outcome == "skipped (cooldown)"
    opener.open.assert_called_once()
    assert resolver.lastfm_offline
    assert "secret" not in capsys.readouterr().err
    assert resolver.db.execute("SELECT count(*) FROM genres").fetchone()[0] == 0


def test_preview_does_not_create_database(tmp_path):
    config(tmp_path)
    resolver = dl.MusicGenreResolver(None, config=tmp_path, preview=True)
    try:
        resolver.lastfm_request = Mock(return_value=response())
        assert resolver.lastfm_genre("album", "Album", "Artist")
    finally:
        resolver.close()
    assert not (tmp_path / "genres.sqlite3").exists()
    assert not (tmp_path / "sqlite-write.lock").exists()


def test_opt_out_and_symlink(tmp_path):
    file = config(tmp_path)
    data = json.loads(file.read_text())
    data["metadata"] = False
    file.write_text(json.dumps(data))
    resolver = dl.MusicGenreResolver(None, config=tmp_path, preview=True)
    try:
        resolver.lastfm_request = Mock(side_effect=AssertionError("opt-out"))
        assert not resolver.lastfm_genre("album", "Album", "Artist")
    finally:
        resolver.close()
    file.rename(tmp_path / "other.json")
    file.symlink_to(tmp_path / "other.json")
    with pytest.raises(dl.DownloadError):
        dl.read_lastfm_config(tmp_path)


def test_cache_command_offline_history_deduplicates(assistant, tmp_path, monkeypatch):
    file = tmp_path / "history.csv"
    file.write_text("artist,title,album\nArtist,One,Album\nArtist,Two,Album\n")
    mock = Mock()
    mock.lastfm_key = "synthetic"
    mock.lastfm_offline = False
    mock.lastfm_incomplete = False
    mock.lastfm_genre.return_value = "Rock"
    mock.lastfm_outcome = "recognized genres"
    factory = Mock(return_value=mock)
    monkeypatch.setattr(assistant, "MusicGenreResolver", factory)
    monkeypatch.setattr(assistant, "lastfm_live", Mock(side_effect=AssertionError("CSV only")))
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--lastfm-file", str(file), "--dry-run",
                                    "Cache the last 20 Last.fm tracks"])
    assert assistant.main() == 0
    assert mock.lastfm_genre.call_count == 2
    assert factory.call_args.kwargs["preview"] is True
    mock.close.assert_called_once()


def test_pro_required_error_disables_further_requests(resolver, monkeypatch, capsys):
    import urllib.request
    opener = Mock()
    opener.open.return_value.__enter__ = Mock(return_value=Mock(read=Mock(return_value=b'{"error":33,"message":"private response"}')))
    opener.open.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(urllib.request, "build_opener", Mock(return_value=opener))
    assert not resolver.lastfm_genre("album", "Album", "Artist")
    assert not resolver.lastfm_genre("artist", "Artist", "Artist")
    opener.open.assert_called_once()
    err = capsys.readouterr().err
    assert "Pro access required" in err
    assert "private response" not in err



def test_cache_command_reports_genres_and_failed_entities(assistant, resolver, monkeypatch, capsys):
    resolver.lastfm_request = Mock(side_effect=[
        response("artist", "Artist", names=("Rock",)),
        response("album", "Artist", "Album", names=("Indie Rock",)),
        response("artist", "Empty", names=("not a genre",)),
        response("artist", "Different"),
        {},
    ])
    monkeypatch.setattr(assistant, "lastfm_live", lambda count: [
        ("Song", ["Artist"], "Album"),
        ("Song", ["Empty"], ""),
        ("Song", ["Mismatch"], ""),
        ("Song", ["Malformed"], ""),
    ])
    monkeypatch.setattr(assistant, "MusicGenreResolver", lambda *args, **kwargs: resolver)
    # Keep the fixture-owned connection available for assertions, then restore close.
    close = resolver.close
    monkeypatch.setattr(resolver, "close", Mock())
    notes = Mock()
    monkeypatch.setattr(assistant, "progress_note", notes)
    args = SimpleNamespace(lastfm_file=None, dry_run=False)
    with pytest.raises(assistant.AssistantError, match="Successful entries retained"):
        assistant.execute_lastfm(None, None, ("cache", None, "Loved"), args, None)
    labels = [call.args[0] for call in notes.call_args_list]
    assert "Artist — Rock" in labels
    assert "Artist — Album — Indie Rock" in labels
    assert "Empty — no recognized genres" in labels
    assert "Mismatch — identity mismatch" in labels
    assert "Malformed — malformed response" in labels
    assert all("Artist — Artist" not in label for label in labels)
    captured = capsys.readouterr()
    assert "2 of 5 entities with recognized genres" in captured.out
    assert "identity mismatch: 1" in captured.out
    assert "malformed response: 1" in captured.out
    assert "no recognized genres: 1" in captured.out
    assert "Mismatch — identity mismatch" in captured.err
    assert "Malformed — malformed response" in captured.err
    assert resolver.db.execute("SELECT count(*) FROM genres").fetchone()[0] == 3
    monkeypatch.setattr(resolver, "close", close)


def test_cache_command_unavailable_and_cached_are_not_errors(assistant, resolver, monkeypatch, capsys):
    resolver.lastfm_request = Mock(side_effect=[
        response("artist", "Cached", names=("Rock",)),
        response("artist", "Empty", names=()),
    ])
    assert resolver.lastfm_genre("artist", "Cached", "Cached") == "Rock"
    assert resolver.lastfm_genre("artist", "Empty", "Empty") == ""
    # Simulate another run with the persisted cache and an unavailable entity.
    resolver.lastfm_results.clear()

    def unavailable(*args):
        resolver.lastfm_outcome = "entity unavailable"
        return None

    resolver.lastfm_request = Mock(side_effect=unavailable)
    monkeypatch.setattr(assistant, "lastfm_live", lambda count: [
        ("Song", ["Cached"], ""), ("Song", ["Empty"], ""), ("Song", ["Unavailable"], ""),
    ])
    monkeypatch.setattr(assistant, "MusicGenreResolver", lambda *args, **kwargs: resolver)
    close = resolver.close
    monkeypatch.setattr(resolver, "close", Mock())
    assistant.execute_lastfm(None, None, ("cache", None, "Loved"),
                             SimpleNamespace(lastfm_file=None, dry_run=False), None)
    resolver.lastfm_request.assert_called_once_with("artist", "Unavailable", "Unavailable")
    output = capsys.readouterr().out
    assert "1 of 3 entities with recognized genres" in output
    assert "cached genres: 1" in output
    assert "cached without genres: 1" in output
    assert "entity unavailable: 1" in output
    assert not resolver.lastfm_incomplete
    assert not resolver.lastfm_offline
    assert resolver.db.execute("SELECT count(*) FROM genres").fetchone()[0] == 2
    monkeypatch.setattr(resolver, "close", close)


def test_lastfm_unknown_entity_does_not_trigger_cooldown(resolver, monkeypatch):
    import urllib.request
    opener = Mock()
    opener.open.return_value.__enter__ = Mock(return_value=Mock(read=Mock(return_value=b'{"error":6}')))
    opener.open.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(urllib.request, "build_opener", Mock(return_value=opener))
    assert not resolver.lastfm_genre("artist", "Missing", "Missing")
    assert resolver.lastfm_outcome == "entity unavailable"
    assert not resolver.lastfm_offline
    assert not resolver.lastfm_incomplete
    assert resolver.lastfm_cooldown == 0
    assert resolver.db.execute("SELECT count(*) FROM genres").fetchone()[0] == 0
