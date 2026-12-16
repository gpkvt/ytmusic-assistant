"""Additive local/YouTube Music sync, with no live account or downloads."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_playlist_verification import assistant

LOCAL = {"videoId": "abcdefghijk", "title": "Local", "artists": [{"name": "Artist"}],
         "album": {"name": "Album"}}
REMOTE = {"videoId": "lmnopqrstuv", "title": "Remote", "artists": [{"name": "Artist"}],
          "album": {"name": "Album"}}


def setup(assistant, monkeypatch, tmp_path):
    root = tmp_path / "Music"
    audio = root / "Artist" / "Album"
    audio.mkdir(parents=True)
    (audio / "Local.webm").write_bytes(b"local")
    path = root / "Playlists" / "Mix.m3u8"
    path.parent.mkdir()
    original = b"#EXTM3U\n# keep me\n../Artist/Album/Local.webm\n"
    path.write_bytes(original)
    (audio / "Album.m3u").write_text("./Local.webm\n")
    tracks = [REMOTE, REMOTE]
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Mix", "playlistId": "PLmix"}]
    yt.get_playlist.side_effect = lambda *a, **k: {
        "title": "Mix", "tracks": list(tracks), "isEditable": True, "privacy": "UNLISTED"}
    yt.search.return_value = [LOCAL]
    def add(pid, ids, duplicates):
        assert pid == "PLmix" and duplicates
        tracks.extend(LOCAL for vid in ids if vid == LOCAL["videoId"])
        return {"status": "STATUS_SUCCEEDED"}
    yt.add_playlist_items.side_effect = add
    def download(*a, **kw):
        assert kw["targets_override"] == [{"kind": "song", "id": REMOTE["videoId"]}]
        p = audio / "Remote.webm"
        p.write_bytes(b"remote")
        kw["audio_results"][REMOTE["videoId"]] = p
    monkeypatch.setattr(assistant, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(assistant.shutil, "which", lambda name: "/mock/ffprobe")
    monkeypatch.setattr(assistant, "genre_probe", lambda p, *a, **k: {
        "format": {"tags": {"title": Path(p).stem, "artist": "Artist", "album": "Album"}}})
    downloader = Mock(side_effect=download)
    monkeypatch.setattr(assistant, "_download_audio", downloader)
    return root, path, original, yt, downloader


def test_two_way_union_and_idempotency(assistant, monkeypatch, tmp_path):
    root, path, original, yt, download = setup(assistant, monkeypatch, tmp_path)
    args = SimpleNamespace(dry_run=False, yes=True)
    assistant.sync_library_playlists(yt, args, Mock(), root=root)
    assert path.read_bytes() == original + b"../Artist/Album/Remote.webm\n" * 2
    assert list(tmp_path.glob(".ytmusic-playlist-sync-backup-*/Playlists/Mix.m3u8"))[0].read_bytes() == original
    yt.add_playlist_items.assert_called_once()
    download.assert_called_once()
    yt.add_playlist_items.reset_mock()
    download.reset_mock()
    assistant.sync_library_playlists(yt, args, Mock(), root=root)
    yt.add_playlist_items.assert_not_called()
    download.assert_not_called()


@pytest.mark.parametrize("preview", [True, False])
def test_preview_or_cancel(assistant, monkeypatch, tmp_path, preview):
    root, path, original, yt, download = setup(assistant, monkeypatch, tmp_path)
    assistant.sync_library_playlists(yt, SimpleNamespace(dry_run=preview, yes=False),
                                     lambda _: "n", root=root)
    assert path.read_bytes() == original
    download.assert_not_called()
    yt.add_playlist_items.assert_not_called()
    yt.create_playlist.assert_not_called()


def test_source_changed_after_approval(assistant, monkeypatch, tmp_path):
    root, path, original, yt, download = setup(assistant, monkeypatch, tmp_path)
    def confirm(_):
        path.write_bytes(original + b"# changed\n")
        return "y"
    with pytest.raises(assistant.AssistantError, match="changed"):
        assistant.sync_library_playlists(yt, SimpleNamespace(dry_run=False, yes=False),
                                         confirm, root=root)
    yt.add_playlist_items.assert_not_called()


def test_occurrence_union(assistant):
    up, down = assistant.sync_playlist_delta([LOCAL, LOCAL, REMOTE], [LOCAL, REMOTE, REMOTE])
    assert up == [LOCAL]
    assert down == [REMOTE]


def test_conflicting_release(assistant):
    yt = Mock()
    wrong = dict(LOCAL, album={"name": "Other"})
    yt.search.return_value = [wrong]
    assert assistant.sync_match_local(yt, ("Local", ["Artist"], "Album"), [wrong]) is None


def test_manifest_encoding_and_no_clobber(assistant, tmp_path):
    path = tmp_path / "Mix.m3u"
    raw = "#EXTM3U\r\n# Comment\r\n".encode("utf-16")
    payload = assistant.sync_manifest_payload(raw, path, [tmp_path / "#track.webm"])
    assert payload.startswith(raw)
    assert payload.decode("utf-16").endswith("./#track.webm\r\n")
    assistant.sync_new_manifest(tmp_path, path, payload)
    with pytest.raises(assistant.AssistantError, match="already exists"):
        assistant.sync_new_manifest(tmp_path, path, b"wrong")
    assert path.read_bytes() == payload


def test_request(assistant):
    assert assistant.bidirectional_playlist_request("Sync playlists bidirectionally with YouTube Music")
    assert not assistant.bidirectional_playlist_request("Add all local playlists to YouTube Music")
