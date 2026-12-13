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



def test_album_discovery_resume_reuses_lookup_results_and_release_choices(monkeypatch, tmp_path):
    songs = {"one": {"artist"}, "two": {"artist"}}
    monkeypatch.setattr(dl, "local_album_tracks", lambda _, **kw: (
        songs, {("artist", "album"): ("Artist", "Album")}, {}))
    yt = Mock()
    yt.search.return_value = [searchrow("Album", "MPREa"), searchrow("Album", "MPREb")]
    yt.get_album.side_effect = lambda ident: release("Album", ["One", "Two"])
    rank = Mock(side_effect=lambda model, albums, count, criterion, artist: [albums[0]])
    monkeypatch.setattr(dl, "rank_artist_albums", rank)
    args = SimpleNamespace(select_albums=False)
    recipe = dl.write_resume_checkpoint(tmp_path, [], "original", args, minimum=2)
    with dl.ResumeWork(recipe) as work:
        args.resume_work = work
        selected = dl.local_album_targets(yt, Mock(), 2, args, input, root=tmp_path)
    assert yt.search.call_count == 1 and yt.get_album.call_count == 2 and rank.call_count == 1
    yt.search.side_effect = AssertionError("saved search must not be repeated")
    yt.get_album.side_effect = AssertionError("saved release must not be fetched again")
    rank.side_effect = AssertionError("saved choice must not be ranked again")
    monkeypatch.setattr(dl, "local_album_tracks", Mock(side_effect=AssertionError("completed scan must not run")))
    monkeypatch.setattr(dl, "resume_search_results", Mock(side_effect=AssertionError("completed searches must not run")))
    monkeypatch.setattr(dl, "progress_iter", Mock(side_effect=AssertionError("completed ranking must not run")))
    with dl.ResumeWork(recipe) as work:
        args.resume_work = work
        assert dl.local_album_targets(yt, Mock(), 2, args, input, root=tmp_path) == selected
        assert sum(phase == "phase-complete" for phase, _ in work.records) == 4


def test_local_scan_resume_reuses_only_unchanged_file_stamps(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    audio = root / "One.webm"
    audio.write_bytes(b"synthetic audio")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    probe = Mock(return_value={"format": {"tags": {
        "title": "One", "artist": "Artist", "album": "Album", "comment": "private text"}},
        "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(dl, "genre_probe", probe)
    recipe = dl.write_resume_checkpoint(tmp_path / "config", [], "original",
                                        SimpleNamespace(), minimum=1)
    with dl.ResumeWork(recipe) as work:
        assert dl.local_album_tracks(root, preview=True, work=work)[0] == {"one": {"artist"}}
    assert probe.call_count == 1
    assert b"private text" not in dl.resume_work_path(recipe).read_bytes()
    with dl.ResumeWork(recipe) as work:
        assert dl.local_album_tracks(root, preview=True, work=work)[0] == {"one": {"artist"}}
    assert probe.call_count == 1
    audio.write_bytes(b"changed audio size")
    with dl.ResumeWork(recipe) as work:
        dl.local_album_tracks(root, preview=True, work=work)
    assert probe.call_count == 2



def test_resume_enters_only_interrupted_release_selection(tmp_path, monkeypatch, capsys):
    scanner = Mock(return_value=({"one": {"artist"}, "two": {"artist"}},
                                {("artist", "album"): ("Artist", "Album")}, {}))
    monkeypatch.setattr(dl, "local_album_tracks", scanner)
    yt = Mock()
    yt.search.return_value = [searchrow("Album", "MPREa"), searchrow("Album", "MPREb")]
    yt.get_album.side_effect = lambda ident: release("Album", ["One", "Two"])
    rank = Mock(side_effect=KeyboardInterrupt)
    monkeypatch.setattr(dl, "rank_artist_albums", rank)
    args = SimpleNamespace(select_albums=False)
    recipe = dl.write_resume_checkpoint(tmp_path, [], "original", args, minimum=2)
    with dl.ResumeWork(recipe) as work:
        args.resume_work = work
        with pytest.raises(KeyboardInterrupt):
            dl.local_album_targets(yt, Mock(), 2, args, input, root=tmp_path)
        assert work.get("phase", "current") == {"name": "Selecting releases"}
        assert sum(phase == "phase-complete" for phase, _ in work.records) == 3
    scanner.side_effect = AssertionError("completed scan must not run again")
    monkeypatch.setattr(dl, "resume_search_results", Mock(side_effect=AssertionError("completed search phase must not run")))
    rank.side_effect = lambda model, albums, count, criterion, artist: [next(a for a in albums if a["id"] == "MPREa")]
    with dl.ResumeWork(recipe) as work:
        args.resume_work = work
        assert dl.local_album_targets(yt, Mock(), 2, args, input, root=tmp_path) == [{"kind": "album", "id": "MPREa"}]
    assert scanner.call_count == 1
    assert rank.call_count == 2
    output = capsys.readouterr().out
    for name in ("Scanning local audio", "Matching loose songs", "Checking candidate albums"):
        assert f"skipping completed phase — {name}" in output


def test_saved_scan_invalidates_when_library_changes(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    audio = root / "One.webm"
    audio.write_bytes(b"synthetic audio")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    probe = Mock(return_value={"format": {"tags": {
        "title": "One", "artist": "Artist", "album": "Album"}},
        "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(dl, "genre_probe", probe)
    scanner = Mock(wraps=dl.local_album_tracks)
    monkeypatch.setattr(dl, "local_album_tracks", scanner)
    recipe = dl.write_resume_checkpoint(tmp_path / "config", [], "original", SimpleNamespace(), minimum=1)
    with dl.ResumeWork(recipe) as work:
        first = dl.resume_scan_result(work, root, preview=True)
    with dl.ResumeWork(recipe) as work:
        assert dl.resume_scan_result(work, root, preview=True) == first
    assert scanner.call_count == 1 and probe.call_count == 1
    audio.write_bytes(b"changed audio size")
    with dl.ResumeWork(recipe) as work:
        assert dl.resume_scan_result(work, root, preview=True) == first
    assert scanner.call_count == 2 and probe.call_count == 2


def test_canonical_resume_uses_frozen_index_without_library_traversal(tmp_path, monkeypatch):
    root = tmp_path / "Music"
    root.mkdir()
    audio = root / "One.webm"
    audio.write_bytes(b"synthetic audio")
    monkeypatch.setattr(dl.shutil, "which", lambda n: n)
    monkeypatch.setattr(dl, "genre_probe", lambda *_: {"format": {"tags": {
        "title": "One", "artist": "Artist", "album": "Album"}},
        "streams": [{"codec_type": "audio"}]})
    args = SimpleNamespace()
    recipe = dl.write_resume_checkpoint(tmp_path / "config", [], "original", args,
                                        minimum=1, canonical=True)
    first = {}
    with dl.ResumeWork(recipe) as work:
        dl.resume_scan_result(work, root, preview=True, reuse_index=first)
    assert first == {("album", "one", ("artist",)): [audio]}
    audio.unlink()
    monkeypatch.setattr(dl, "local_album_tracks", Mock(side_effect=AssertionError("completed scan must not run")))
    monkeypatch.setattr(dl, "resume_library_stamp", Mock(side_effect=AssertionError("frozen index must not walk library")))
    restored = {}
    with dl.ResumeWork(recipe) as work:
        dl.resume_scan_result(work, root, preview=True, reuse_index=restored, frozen=True)
    assert restored == first
    # Saved index entries are only candidates; deleted files cannot be reused.
    row = {"title": "One", "artists": [{"name": "Artist"}], "album_download_title": "Album",
           "completion_track_position": 1, "completion_disc": 1, "completion_album_artists": ["Artist"],
           "duration_seconds": 120}
    assert list(dl.completion_candidates(root, row, restored)) == []
