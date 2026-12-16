"""ListenBrainz taste imports using synthetic history and mocked API responses."""
import json
import zipfile
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def listen(title="Song", stamp=10):
    return {"listened_at": stamp, "track_metadata": {
        "track_name": title, "artist_name": "Artist", "release_name": "Album"}}


def feedback(score, identity, title="Song", *, metadata=True):
    row = {"score": score, "user_id": "test-user", "recording_msid": identity}
    if metadata:
        row["track_metadata"] = listen(title)["track_metadata"]
    return row


def page(rows, offset=0, total=None):
    return {"feedback": rows, "offset": offset, "count": len(rows),
            "total_count": len(rows) if total is None else total}


def saved(config):
    with dl.inspect_connection(config, "taste.sqlite3") as db:
        return {row["scope"]: json.loads(row["summary"])
                for row in db.execute("SELECT scope, summary FROM taste_profiles")}


@pytest.fixture
def account(monkeypatch):
    monkeypatch.setenv("LISTENBRAINZ_USER", "test-user")
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)


@pytest.mark.parametrize("command, expected", [
    ("Refresh ListenBrainz taste", ("combined", 1000)),
    ("Refresh taste from the last 500 ListenBrainz tracks", ("recent", 500)),
    ("Refresh taste from all my loved tracks on ListenBrainz", ("loved", None)),
    ("Refresh taste from all my hated tracks on ListenBrainz", ("hated", None)),
    ("Refresh taste from ListenBrainz export", ("export-history", None)),
])
def test_commands(command, expected):
    assert dl.listenbrainz_plan(command) == expected
    assert dl.listenbrainz_plan("Refresh Limusic taste") is None


def test_reject_unbounded_live_history():
    with pytest.raises(dl.DownloadError):
        dl.listenbrainz_plan("Refresh taste from the last 1001 ListenBrainz tracks")


def test_combined_preserves_repeats_and_soft_negative_artist_evidence(tmp_path, monkeypatch, account):
    fetch = Mock(side_effect=[
        {"payload": {"count": 2, "user_id": "test-user", "listens": [listen(stamp=11), listen()]}},
        page([feedback(1, "a", "Favorite")], total=2),
        page([feedback(1, "b", metadata=False)], offset=1, total=2),
        page([feedback(-1, "c", "Unwanted")]),
    ])
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    dl.refresh_listenbrainz_taste(tmp_path, ("combined", 1000))
    profiles = saved(tmp_path)
    assert profiles["recent"]["top_songs"][0]["count"] == 2
    assert profiles["recent"]["music_entries"] == 2
    assert profiles["loved"]["feedback_entries"] == 2
    assert profiles["loved"]["feedback_without_metadata"] == 1
    assert profiles["loved"]["music_entries"] == 1
    hints = dl.taste_context(tmp_path)
    assert hints["listenbrainz_loved"]["top_songs"] == [{"name": "Favorite", "artist": "Artist"}]
    assert hints["listenbrainz_hated"] == {
        "top_songs": [{"name": "Unwanted", "artist": "Artist"}],
        "artist_penalties": [{"name": "Artist", "penalty_percent": 5}]}
    assert fetch.call_args_list[2].args[1]["offset"] == 1


def test_artist_penalties_count_distinct_songs_not_recording_variants(tmp_path, monkeypatch, account):
    fetch = Mock(return_value=page([
        feedback(-1, "a", "One"), feedback(-1, "b", "One"),
        feedback(-1, "c", "Two"), feedback(-1, "d", "Three"),
        feedback(-1, "e", "Four"), feedback(-1, "f", "Five"),
        feedback(-1, "g", "Six"),
    ]))
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    dl.refresh_listenbrainz_taste(tmp_path, ("hated", None))
    profile = saved(tmp_path)["hated"]
    assert profile["feedback_entries"] == 7
    assert profile["distinct_songs"] == 6
    assert profile["top_artists"] == [{"name": "Artist", "count": 6}]
    assert dl.artist_dislike_penalties(profile) == [{"name": "Artist", "penalty_percent": 25}]


def test_empty_feedback_replaces_old_preference(tmp_path, monkeypatch, account):
    fetch = Mock(side_effect=[page([feedback(-1, "a")]), page([])])
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    dl.refresh_listenbrainz_taste(tmp_path, ("hated", None))
    assert "listenbrainz_hated" in dl.taste_context(tmp_path)
    dl.refresh_listenbrainz_taste(tmp_path, ("hated", None))
    assert "listenbrainz_hated" not in dl.taste_context(tmp_path)


def test_failed_combined_does_not_replace_snapshots(tmp_path, monkeypatch, account):
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(return_value=page([feedback(1, "a")])))
    dl.refresh_listenbrainz_taste(tmp_path, ("loved", None))
    original = saved(tmp_path)
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(side_effect=[
        {"payload": {"count": 1, "user_id": "test-user", "listens": [listen()]}},
        page([]),
        dl.DownloadError("Interrupted request"),
    ]))
    with pytest.raises(dl.DownloadError):
        dl.refresh_listenbrainz_taste(tmp_path, ("combined", 1000))
    assert saved(tmp_path) == original


def test_changing_feedback_page_rejected(tmp_path, monkeypatch, account):
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(side_effect=[
        page([feedback(1, "a")], total=2), page([feedback(1, "a")], offset=1, total=2)]))
    with pytest.raises(dl.DownloadError, match="Malformed or changing"):
        dl.refresh_listenbrainz_taste(tmp_path, ("loved", None))
    assert not (tmp_path / "taste.sqlite3").exists()


def test_export_cli_dry_run_and_import(assistant, tmp_path, monkeypatch):
    archive = tmp_path / "history.zip"
    config = tmp_path / "config"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("listens/2025/01.jsonl", json.dumps(listen()) + "\n")
        z.writestr("listens/2025/02.jsonl", json.dumps(listen(stamp=20)) + "\n")
        z.writestr("../ignored.jsonl", "invalid")
    monkeypatch.setattr(assistant, "CONFIG", config)
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(side_effect=AssertionError("network forbidden")))
    args = ["ytmusic-assistant", "--listenbrainz-file", str(archive),
            "Refresh taste from ListenBrainz export"]
    monkeypatch.setattr("sys.argv", [args[0], "--dry-run", *args[1:]])
    assert assistant.main() == 0
    assert not config.exists()
    monkeypatch.setattr("sys.argv", args)
    assert assistant.main() == 0
    assert saved(config)["export-history"]["music_entries"] == 2
    assert not (tmp_path.parent / "ignored.jsonl").exists()


def test_bad_export_never_publishes_partial_history(tmp_path):
    archive = tmp_path / "history.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("listens/2025/01.jsonl", json.dumps(listen()) + "\nnot JSON\n")
    with pytest.raises(dl.DownloadError, match="Invalid or oversized"):
        dl.refresh_listenbrainz_taste(tmp_path, ("export-history", None), archive)
    assert not (tmp_path / "taste.sqlite3").exists()


def test_malformed_live_history_fails(tmp_path, monkeypatch, account):
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(return_value={
        "payload": {"count": 1, "user_id": "other-user", "listens": [listen()]}}))
    with pytest.raises(dl.DownloadError, match="Malformed"):
        dl.refresh_listenbrainz_taste(tmp_path, ("recent", 1))
    assert not (tmp_path / "taste.sqlite3").exists()


def test_private_config_persists_live_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    path = tmp_path / "listenbrainz.json"
    original = json.dumps({"username": "test-user", "token": "synthetic-token"})
    path.write_text(original)
    path.chmod(0o600)
    fetch = Mock(return_value=page([]))
    monkeypatch.setattr(dl, "listenbrainz_get", fetch)
    dl.refresh_listenbrainz_taste(tmp_path, ("loved", None), preview=True)
    assert fetch.call_args.args[2] == "synthetic-token"
    assert path.read_text() == original
    assert not (tmp_path / "taste.sqlite3").exists()


def test_config_environment_overrides_and_account_isolation(tmp_path, monkeypatch):
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    path = tmp_path / "listenbrainz.json"
    path.write_text(json.dumps({"username": "test-user", "token": "saved-token"}))
    path.chmod(0o600)
    assert dl.read_listenbrainz_config(tmp_path) == ("test-user", "saved-token")
    monkeypatch.setenv("LISTENBRAINZ_USER", "other-user")
    assert dl.read_listenbrainz_config(tmp_path) == ("other-user", None)
    monkeypatch.setenv("LISTENBRAINZ_TOKEN", "override-token")
    assert dl.read_listenbrainz_config(tmp_path) == ("other-user", "override-token")
    monkeypatch.setenv("LISTENBRAINZ_TOKEN", "")
    assert dl.read_listenbrainz_config(tmp_path) == ("other-user", None)


@pytest.mark.parametrize("kind", ["permissions", "symlink", "hardlink", "malformed"])
def test_unsafe_config_is_rejected_without_disclosing_token(tmp_path, monkeypatch, kind):
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    path = tmp_path / "listenbrainz.json"
    target = tmp_path / "target" if kind == "symlink" else path
    target.write_text(json.dumps({"username": "test-user", "token": "secret-synthetic"}))
    target.chmod(0o600)
    if kind == "permissions":
        path.chmod(0o644)
    elif kind == "symlink":
        path.symlink_to(target)
    elif kind == "hardlink":
        (tmp_path / "other").hardlink_to(path)
    else:
        path.write_text("invalid secret-synthetic")
    with pytest.raises(dl.DownloadError) as error:
        dl.read_listenbrainz_config(tmp_path)
    assert "secret-synthetic" not in str(error.value)


def test_daily_counts_from_live_and_zip(tmp_path, monkeypatch, account):
    from datetime import datetime, timezone
    now = int(datetime(2026, 12, 12, 12, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(dl.time, "time", lambda: now)
    rows = [listen(stamp=now - 1), listen(stamp=now - 2), listen(stamp=now - 86400)]
    monkeypatch.setattr(dl, "listenbrainz_get", Mock(return_value={
        "payload": {"count": len(rows), "user_id": "test-user", "listens": rows}}))
    dl.refresh_listenbrainz_taste(tmp_path, ("recent", 100))
    archive = tmp_path / "history.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("listens/2026/12.jsonl", "\n".join(map(json.dumps, rows)) + "\n")
    dl.refresh_listenbrainz_taste(tmp_path, ("export-history", None), archive)
    for scope in ("recent", "export-history"):
        assert saved(tmp_path)[scope]["daily_music_entries_utc"] == {
            "2026-12-11": 1, "2026-12-12": 2}
