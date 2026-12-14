import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as music


@pytest.mark.parametrize("command", ["add missing metadata", "Add missing metadata:",
                                     "Fill in missing tags in my library",
                                     "Complete all missing audio metadata"])
def test_missing_metadata_grammar(command):
    assert music.missing_metadata_request(command)
    assert not music.missing_metadata_request("Add songs to my playlist")
    assert not music.missing_metadata_request("Refresh genres")


def candidate(**changes):
    return dict({"videoId": "abcdefghijk", "title": "Track",
                 "artists": [{"name": "Artist"}],
                 "album": {"id": "MPREb_release", "name": "Album"},
                 "duration_seconds": 180}, **changes)


def release(**changes):
    return dict({"title": "Album", "artists": [{"name": "Artist"}], "year": "2020",
                 "tracks": [dict(candidate(), trackNumber=1, discNumber=1)]}, **changes)


def test_matching_requires_release_title_credits_duration_and_unique_identity():
    yt = Mock()
    entry = {"path": Path("Track.webm"), "tags": {"title": "Track", "artist": "Artist", "album": "Album"},
             "duration": 180}
    yt.search.return_value = [candidate(), candidate(title="Track (live)"),
                              candidate(videoId="zzzzzzzzzzz", duration_seconds=200),
                              candidate(videoId="yyyyyyyyyyy", album={"id": "MPREb_other", "name": "Other"}),
                              candidate(videoId="xxxxxxxxxxx", artists=[{"name": "Other"}])]
    assert music.metadata_search_match(yt, entry) == candidate()
    yt.search.return_value = [candidate(), candidate(videoId="zzzzzzzzzzz")]
    assert music.metadata_search_match(yt, entry) is None
    yt.search.return_value = [candidate(duration_seconds=None)]
    assert music.metadata_search_match(yt, entry) is None


def test_verified_release_fields_and_existing_tags_are_preserved():
    current = {"title": "Track", "artist": "Artist", "album": "Album", "genre": "Rock"}
    expected, _ = music.metadata_from_match(candidate(), release(), current)
    assert music.missing_metadata_updates(current, expected) == {
        "album_artist": "Artist", "date": "2020", "track": "1", "disc": "1"}
    assert music.metadata_from_match(candidate(), release(year="2021"), dict(current, date="2020")) == ({}, {})
    assert music.metadata_from_match(candidate(), release(tracks=[]), current) == ({}, {})
    assert music.metadata_from_match(candidate(), release(), dict(current, track="2")) == ({}, {})
    assert music.missing_metadata_updates({"artist": "Artist", "date": "1980"},
                                          {"artist": "Artist; Guest", "date": "2020"}) == {}


@pytest.fixture
def library(tmp_path, monkeypatch):
    root, config = tmp_path / "Music", tmp_path / "config"
    root.mkdir()
    path = root / "Track.webm"
    path.write_bytes(b"original audio")
    tags = {"title": "Track", "artist": "Artist", "album": "Album",
            "album_artist": "Artist", "genre": "Rock", "track": "1", "disc": "1"}
    data = {"format": {"duration": "180", "tags": tags},
            "streams": [{"codec_type": "audio"}]}
    monkeypatch.setattr(music.Progress, "enabled", False)
    monkeypatch.setattr(music.shutil, "which", lambda name: name)
    monkeypatch.setattr(music, "genre_probe", lambda path, ffprobe: data)
    yt = Mock()
    yt.search.return_value = [candidate()]
    yt.get_album.return_value = release()
    return root, config, path, tags, data, yt


@pytest.mark.parametrize("dry_run", [True, False])
def test_preview_or_decline_never_writes(library, monkeypatch, capsys, dry_run):
    root, config, path, _, _, yt = library
    write = Mock(side_effect=AssertionError("unexpected write"))
    monkeypatch.setattr(music, "replace_missing_metadata", write)
    confirm = Mock(return_value="n")
    model = Mock()
    music.add_missing_library_metadata(yt, model, SimpleNamespace(dry_run=dry_run, yes=False),
                                       confirm, root=root, config=config)
    assert path.read_bytes() == b"original audio"
    assert not config.exists()
    output = capsys.readouterr().out
    assert "planned: 1" in output
    if dry_run:
        assert "Track.webm: date=2020" in output
    else:
        assert "date=2020" not in output
        assert "Track.webm:" not in output
        assert "Planned fields: date: 1" in output
        assert "Use --dry-run" in output
    write.assert_not_called()
    assert confirm.call_count == (0 if dry_run else 1)
    model.ask.assert_not_called()


def test_hardlinked_file_is_not_looked_up_or_written(library, capsys):
    root, config, path, _, _, yt = library
    alias = root / "Alias.webm"
    alias.hardlink_to(path)
    music.add_missing_library_metadata(yt, Mock(), SimpleNamespace(dry_run=True, yes=False),
                                       root=root, config=config)
    assert "skipped_hardlinks: 2" in capsys.readouterr().out
    yt.search.assert_not_called()
    assert path.samefile(alias)


def test_staged_write_rejects_changed_unrelated_tags(library, monkeypatch):
    root, config, path, tags, original, _ = library
    verified = {"format": {"duration": "180", "tags": dict(tags, date="2020", title="Wrong")},
                "streams": [{"codec_type": "audio"}]}
    def run(command, **kwargs):
        Path(command[-1]).write_bytes(b"staged audio")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(music.subprocess, "run", run)
    monkeypatch.setattr(music, "genre_probe", lambda path, ffprobe: verified)
    with music.AudioTagCache(root=root, config=config, preview=True) as cache:
        with pytest.raises(music.DownloadError, match="Unrelated metadata"):
            music.replace_missing_metadata(path, {"date": "2020"}, original, "ffmpeg", "ffprobe",
                                           cache=cache, stamp=cache.stamp(path))
    assert path.read_bytes() == b"original audio"
    assert list(root.iterdir()) == [path]


def test_staged_write_refuses_hidden_existing_tag(library):
    root, config, path, tags, original, _ = library
    original["streams"][0]["tags"] = {"year": "1980"}
    original["format"]["tags"] = dict(tags, date="unknown")
    with music.AudioTagCache(root=root, config=config, preview=True) as cache:
        with pytest.raises(music.DownloadError, match="must not be overwritten"):
            music.replace_missing_metadata(path, {"date": "2020"}, original, "ffmpeg", "ffprobe",
                                           cache=cache, stamp=cache.stamp(path))
    assert path.read_bytes() == b"original audio"


def test_dispatch_bypasses_playlist_model(monkeypatch):
    assistant = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ytmusic-assistant"))
    repair = Mock()
    monkeypatch.setitem(assistant["execute"].__wrapped__.__globals__, "_add_missing_library_metadata", repair)
    model, yt = Mock(), Mock()
    args = SimpleNamespace(dry_run=True, yes=False)
    assistant["execute"](yt, model, "Add missing metadata", args)
    repair.assert_called_once()
    model.ask.assert_not_called()


@pytest.mark.parametrize("relative,tags,expected", [
    ("Artist/Album/Track.webm", {}, {"title": "Track", "artist": "Artist", "album": "Album"}),
    ("Artist/Album/01-03 - Track.webm", {}, {"title": "Track", "artist": "Artist", "album": "Album"}),
    ("Playlist/Track.webm", {}, {"title": "Track"}),
    ("Track.webm", {}, {"title": "Track"}),
    ("Artist/Singles/Track.webm", {}, {"title": "Track", "artist": "Artist"}),
    ("Various Artists/Compilation/Track.webm", {}, {"title": "Track", "album": "Compilation"}),
    ("Artist/Album/Track.webm", {"title": "Existing", "artist": "Actual", "album": "Album"}, {}),
    ("Artist/Album/Track.webm", {"album": "Different"}, {"title": "Track"}),
])
def test_filesystem_metadata_first(tmp_path, relative, tags, expected):
    assert music.metadata_from_path(tmp_path, tmp_path / relative, tags) == expected


def test_sanitized_filesystem_names_match_catalogue(tmp_path):
    path = tmp_path / "Artist" / "Album_" / "Track_.webm"
    local = music.metadata_from_path(tmp_path, path, {})
    row = candidate(title="Track?", album={"id": "MPREb_release", "name": "Album?"})
    yt = Mock()
    yt.search.return_value = [row]
    assert music.metadata_search_match(yt, dict(path=path, tags={}, effective=local,
                                               local=local, duration=180)) == row


def test_filesystem_only_repair_does_not_query_catalogue(library, monkeypatch, capsys):
    root, config, path, tags, original, yt = library
    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)
    path.rename(folder / path.name)
    tags.pop("title")
    tags.pop("artist")
    tags.pop("album")
    tags["date"] = "2020"
    music.add_missing_library_metadata(yt, Mock(), SimpleNamespace(dry_run=True, yes=False),
                                       root=root, config=config)
    yt.search.assert_not_called()
    yt.get_album.assert_not_called()
    output = capsys.readouterr().out
    assert "filesystem_fields: 3" in output
    assert "title=Track [filesystem]" in output
    assert "artist=Artist [filesystem]" in output
    assert "album=Album [filesystem]" in output
