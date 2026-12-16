"""Local aggregate listening preferences are hints, not new catalogue identities."""
import json
from unittest.mock import Mock

import ytmusic_download as dl
from test_playlist_verification import assistant


def summary(name):
    return {"music_entries": 1, "distinct_artists": 1,
            "top_artists": [{"name": name, "count": 1}],
            "top_songs": [{"name": "Song", "artist": name, "count": 1}],
            "top_albums": [], "top_genres": [{"name": "Rock", "count": 1}]}


def test_missing_profile_does_not_create_cache(tmp_path):
    config = tmp_path / "config"
    assert dl.taste_context(config) == {}
    assert not config.exists()


def test_source_scope_latest_snapshot_and_loved_priority(tmp_path):
    dl.save_taste_profiles(tmp_path, [
        ("lastfm-live", "loved", None, summary("Old")),
        ("lastfm-csv", "loved", None, summary("Favorite")),
        ("lastfm-live", "recent", 100, summary("Recent")),
        ("limusic", "all-time", None, summary("Played"))])
    with dl.inspect_connection(tmp_path, "taste.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM taste_profiles").fetchone()[0] == 4
    hints = dl.taste_context(tmp_path)
    assert list(hints) == ["lastfm_loved", "lastfm_recent", "limusic_all_time"]
    assert hints["lastfm_loved"]["top_artists"] == ["Favorite"]
    assert hints["lastfm_loved"]["top_songs"] == [{"name": "Song", "artist": "Favorite"}]
    assert "count" not in json.dumps(hints)


def test_taste_hints_bound_and_sanitize(tmp_path):
    data = summary("Artist")
    data["top_artists"] = [{"name": "Artist\n\x1b[2J"}] * 30
    data["top_songs"] = [{"name": "Unknown", "path": "/private/file"}]
    dl.save_taste_profiles(tmp_path, [("limusic", "all-time", None, data)])
    result = dl.taste_context(tmp_path)["limusic_all_time"]
    assert len(result["top_artists"]) == 10
    assert "\x1b" not in result["top_artists"][0]
    assert "top_songs" not in result


def test_recommendations_receive_loved_hints(assistant, tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    dl.save_taste_profiles(tmp_path, [("lastfm-csv", "loved", None, summary("Favorite"))])
    candidates = [{"videoId": "12345678901", "title": "Song", "artists": [{"name": "Favorite"}]}]
    model = Mock()
    model.ask.return_value = {"indices": [1]}
    assert assistant.choose(model, candidates, 1, [], "Jazz from 1990") == candidates
    prompt, data = model.ask.call_args.args
    assert "stronger evidence" in prompt
    assert "never override" in prompt
    assert data["request"] == "Jazz from 1990"
    assert data["personal_taste"]["lastfm_loved"]["top_artists"] == ["Favorite"]


def test_no_taste_maintains_original_prompt(assistant):
    data = {"request": "Rock"}
    assert assistant.personal_music_prompt("Select", data, {}) == ("Select", data)


def test_all_time_history_is_separate_from_recent_and_loved(tmp_path):
    dl.save_taste_profiles(tmp_path, [
        ("lastfm-live", "loved", None, summary("Loved")),
        ("lastfm-live", "recent", 100, summary("Recent")),
        ("lastfm-csv", "all-time", None, summary("All-time")),
    ])
    hints = dl.taste_context(tmp_path)
    assert list(hints) == ["lastfm_loved", "lastfm_recent", "lastfm_all_time"]
    assert hints["lastfm_all_time"]["top_artists"] == ["All-time"]


def test_limusic_dislikes_reach_model_as_song_and_soft_artist_hints(assistant, tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    data = summary("Artist")
    data["distinct_disliked_artist_songs"] = True
    dl.save_taste_profiles(tmp_path, [("limusic", "hated", None, data)])
    candidates = [{"videoId": "12345678901", "title": "Song", "artists": [{"name": "Artist"}]}]
    model = Mock()
    model.ask.return_value = {"indices": [1]}
    assert assistant.choose(model, candidates, 1, [], "Explicitly requested Song by Artist") == candidates
    prompt, data = model.ask.call_args.args
    assert "Limusic cached disliked songs" in prompt
    assert "never ban entire artists or genres" in prompt
    assert "strongest penalty" in prompt
    assert "explicit positive song preferences outweigh artist penalties" in prompt
    assert "never override" in prompt
    assert data["personal_taste"]["limusic_hated"] == {
        "top_songs": [{"name": "Song", "artist": "Artist"}],
        "artist_penalties": [{"name": "Artist", "penalty_percent": 5}]}
