"""Library-driven album selection without real catalogue or music files."""
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def track(name, artist="Artist", vid="a"):
    return {"title": name, "artists": [{"name": artist}], "videoId": vid * 11}


def release(title, names, artist="Artist", kind="Album"):
    return {"title": title, "artists": [{"name": artist}], "type": kind,
            "tracks": [track(name, artist, chr(97 + i)) for i, name in enumerate(names)]}


def searchrow(title, ident, artist="Artist"):
    return {"title": title, "browseId": ident, "artists": [{"name": artist}]}


@pytest.mark.parametrize("command", ["Download albums with at least 3 local songs",
                                    "Download every album that has at least 3 songs in ~/Music",
                                    "Download all albums with at least 3 tracks in my library"])
def test_parse(command):
    assert dl.local_album_request(command) == 3


@pytest.mark.parametrize("command", ["Download albums with at least 0 local songs",
                                    "Download albums with at least many local songs"])
def test_invalid_threshold(command):
    with pytest.raises(dl.DownloadError):
        dl.local_album_request(command)


def test_scan_counts_titles_not_paths(tmp_path, monkeypatch):
    folder = tmp_path / "Artist" / "Album"
    folder.mkdir(parents=True)
    a = folder / "One.webm"
    a.write_bytes(b"synthetic")
    os.link(a, folder / "Copy.webm")
    (folder / "One.mp3").write_bytes(b"other encoding")
    (folder / "Two.webm").write_bytes(b"synthetic")
    (folder / "Three.webm.part").write_bytes(b"partial")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    def probe(path, _):
        return {"format": {"tags": {"title": "One" if path.stem == "Copy" else path.stem, "artist": "Artist", "album": "Album"}},
                "streams": [{"codec_type": "audio"}]}
    monkeypatch.setattr(dl, "genre_probe", probe)
    songs, seeds, loose = dl.local_album_tracks(tmp_path)
    assert songs == {"one": {"artist"}, "two": {"artist"}}
    # Copy.webm sorts first, so use embedded title rather than filename in real files.
    assert seeds == {("artist", "album"): ("Artist", "Album")}
    assert not loose


def test_overlap_requires_matching_artist_and_unique_title():
    data = release("Album", ["One", "One", "Two", "Three"])
    data["tracks"][2]["artists"] = [{"name": "Other"}]
    data["tracks"][3]["isAvailable"] = False
    assert dl.local_album_overlap(data, {"one": {"artist"}, "two": {"artist"}, "three": {"artist"}}) == {"one"}


def test_rank_competing_releases_and_keep_independent_albums(monkeypatch, tmp_path):
    songs = {name: {"artist"} for name in ("one", "two", "three", "four")}
    seeds = {("artist", "album"): ("Artist", "Album"), ("artist", "other"): ("Artist", "Other")}
    monkeypatch.setattr(dl, "local_album_tracks", lambda _, **kwargs: (songs, seeds, {}))
    yt = Mock()
    yt.search.side_effect = lambda query, **kw: (
        [searchrow("Album", "MPREa"), searchrow("Album", "MPREb"), searchrow("Album", "MPREwrong")]
        if query == "Artist Album" else [searchrow("Other", "MPREc")])
    data = {"MPREa": release("Album", ["One", "Two"]),
            "MPREb": release("Album", ["One", "Two", "Extra"]),
            "MPREwrong": release("Album", ["One", "Two"], "Other Artist"),
            "MPREc": release("Other", ["Three", "Four"])}
    yt.get_album.side_effect = data.__getitem__
    rank = Mock(side_effect=lambda model, albums, count, criterion, artist:
                [next(a for a in albums if a["id"] == "MPREb")])
    monkeypatch.setattr(dl, "rank_artist_albums", rank)
    selected = dl.local_album_targets(yt, Mock(), 2, SimpleNamespace(select_albums=False), input, root=tmp_path)
    assert {t["id"] for t in selected} == {"MPREb", "MPREc"}
    rank.assert_called_once()


def test_loose_song_discovery_and_threshold(monkeypatch, tmp_path):
    songs = {"one": {"artist"}, "two": {"artist"}}
    loose = {("artist", "one"): ("Artist", "One"), ("artist", "two"): ("Artist", "Two")}
    monkeypatch.setattr(dl, "local_album_tracks", lambda _, **kwargs: (songs, {}, loose))
    yt = Mock()
    yt.search.side_effect = lambda query, filter, **kw: (
        [dict(track(query.split()[-1]), album={"id": "MPREa", "name": "Album"})]
        if filter == "songs" else [])
    yt.get_album.return_value = release("Album", ["One", "Two"])
    assert dl.local_album_targets(yt, Mock(), 2, SimpleNamespace(select_albums=False), input, root=tmp_path) == [{"kind": "album", "id": "MPREa"}]
    yt.get_album.assert_called_once()


def test_dry_run_uses_standard_download_pipeline(monkeypatch, tmp_path):
    selected = [{"kind": "album", "id": "MPREa"}]
    monkeypatch.setattr(dl, "local_album_targets", Mock(return_value=selected))
    resolver = Mock(return_value=("album", "Album", "MPREa", [], []))
    monkeypatch.setattr(dl, "resolve", resolver)
    monkeypatch.setattr(dl, "download_targets", Mock(side_effect=AssertionError("unexpected AI parser")))
    args = SimpleNamespace(dry_run=True, yes=True)
    dl.download(Mock(), Mock(), "Download albums with at least 2 local songs", args, input, tmp_path)
    assert resolver.call_args.args[1] == selected[0]
    assert not list(tmp_path.iterdir())


def test_cli_rejects_zero_before_auth(assistant, monkeypatch):
    monkeypatch.setattr("sys.argv", ["ytmusic-assistant", "--complete-albums", "0"])
    with pytest.raises(SystemExit) as exc:
        assistant.main()
    assert exc.value.code == 2
