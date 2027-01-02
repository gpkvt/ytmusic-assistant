"""Personal DJ playlists from saved taste, without accounts, network or inference."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def song(title, artist, **extra):
    video_id = (title + artist).replace(" ", "")[:11].ljust(11, "_")
    return {"videoId": video_id, "title": title, "artists": [{"name": artist}], **extra}


class Catalogue:
    """Two musical worlds: favorites F0-F2 (rock) and F3-F5 (jazz) have disjoint radios."""
    def __init__(self, liked=6, history=(), extra=()):
        self.liked = [song(f"Fav {i}", f"F{i}") for i in range(liked)]
        self.history, self.extra = list(history), list(extra)
        self.library, self.contents, self.searches, self.broken = [], {}, [], set()

    def get_library_playlists(self, limit):
        return [dict(row) for row in self.library]

    def get_playlist(self, pid, limit=None):
        if pid in self.broken:
            raise RuntimeError("private provider detail")
        return {"tracks": list(self.liked if pid == "LM" else self.contents[pid])}

    def get_history(self):
        if "history" in self.broken:
            raise RuntimeError("private provider detail")
        return self.history

    def search(self, query, filter, limit):
        self.searches.append(query)
        return [song("Taste Song", "Taster")] if "Taster" in query else []

    def get_watch_playlist(self, videoId, radio, limit):
        assert radio is True
        if videoId in self.broken:
            raise RuntimeError("private provider detail")
        world = "jazz" if videoId[:4] in ("Fav3", "Fav4", "Fav5") else "rock"
        return {"tracks": [song(f"{world} {i:02}", f"{world}{i // 2}") for i in range(40)] + self.extra}

    def create_playlist(self, title, description, privacy_status, video_ids):
        assert privacy_status == "UNLISTED"
        pid = f"PL{len(self.library)}"
        self.library.append({"title": title, "playlistId": pid})
        self.contents[pid] = [{"videoId": video_id, "title": video_id, "artists": [{"name": "x"}]}
                              for video_id in video_ids]
        return pid


@pytest.fixture
def dj(assistant, tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))

    def run(yt, plan=(2, 10), answer="y", **options):
        args = SimpleNamespace(**{"dry_run": False, "yes": False, **options})
        confirm = Mock(return_value=answer)
        assistant.personal_dj(yt, plan, args, confirm)
        return results[-1][1], confirm
    run.results = results
    return run


@pytest.mark.parametrize("command,plan", [
    ("Be my DJ", (3, 25)), ("be my personal dj!", (3, 25)), ("Start my DJ", (3, 25)),
    ("Be my DJ with 2 playlists of 40 songs", (2, 40)), ("Be my DJ with 30 tracks each", (3, 30)),
    ("Create my DJ playlists", (3, 25)), ("Create 5 DJ playlists with 10 songs each", (5, 10)),
    ("be my dj, but make long playlists", (3, 50)), ("Be my DJ with 2 long playlists", (2, 50)),
    ("Be my DJ and make them longer!", (3, 50)), ("Create 4 long DJ playlists", (4, 50)),
    ("Be my DJ with long playlists of 40 songs", (3, 40)), ("Be my DJ, but with 30 songs", (3, 30)),
    ("Create a DJ playlist", None), ("Create my DJ playlist", None), ("Create a DJ Shadow playlist", None),
    ("Add songs by DJ Shadow to my DJ playlist", None), ("Download playlist DJ", None),
])
def test_request_recognition(assistant, command, plan):
    assert assistant.dj_request(command) == plan


@pytest.mark.parametrize("command", ["Be my DJ with 0 playlists", "Be my DJ with 6 playlists", "Be my DJ with 9 songs",
                                     "Create 2 DJ playlists with 51 songs"])
def test_request_bounds(assistant, command):
    with pytest.raises(assistant.AssistantError, match="1–5 playlists"):
        assistant.dj_request(command)


@pytest.mark.parametrize("command", ["Be my DJ, but only jazz", "Start my DJ with short playlists"])
def test_unsupported_wording_gets_a_hint(assistant, command):
    with pytest.raises(assistant.AssistantError, match="with long playlists"):
        assistant.dj_request(command)


def test_creates_coherent_mostly_new_unlisted_playlists(dj):
    yt = Catalogue()
    outcome, confirm = dj(yt)
    confirm.assert_called_once()
    rock, jazz = outcome["playlists"]
    assert [row["title"] for row in yt.library] == [rock["title"], jazz["title"]]
    for item, world, favorites in ((rock, "rock", {"Fav 0", "Fav 1", "Fav 2"}), (jazz, "jazz", {"Fav 3", "Fav 4", "Fav 5"})):
        assert item["title"].startswith("DJ ") and item["playlist_id"]
        assert len(item["tracks"]) == 10
        assert [track["familiar"] for track in item["tracks"]] == [True, False, False, False, False] * 2
        assert {track["title"] for track in item["tracks"] if track["familiar"]} <= favorites
        assert all(track["title"].startswith(world) for track in item["tracks"] if not track["familiar"])
        names = [track["artists"][0] for track in item["tracks"]]
        assert max(map(names.count, names)) <= 2
        assert all(left != right for left, right in zip(names, names[1:]))


@pytest.mark.parametrize("options,answer,cancelled", [({"dry_run": True, "yes": True}, "y", False), ({}, "", True)])
def test_preview_and_cancel_do_not_write(dj, options, answer, cancelled):
    yt = Catalogue()
    yt.create_playlist = Mock(side_effect=AssertionError("Must not write"))
    outcome, confirm = dj(yt, answer=answer, **options)
    assert outcome["cancelled"] is cancelled
    assert outcome["preview"] is bool(options)
    assert confirm.called is cancelled


def test_dislikes_known_editions_and_earlier_dj_songs_are_not_offered_as_new(dj, assistant):
    hated = {"music_entries": 1, "distinct_artists": 1, "top_artists": [], "top_albums": [], "top_genres": [],
             "top_songs": [{"name": "rock 00", "artist": "rock0", "count": 1}]}
    dl.save_taste_profiles(assistant.CONFIG, [("listenbrainz", "hated", None, hated)])
    yt = Catalogue(liked=3, history=[song("rock 02", "rock1", likeStatus="DISLIKE"), song("rock 04", "rock2")],
                   extra=[song("rock 06 (Remastered 2011)", "rock3")])
    yt.library = [{"title": "DJ 2026-01-01: F0", "playlistId": "PLold"}, {"title": "DJ Shadow", "playlistId": "PLother"}]
    yt.contents["PLold"] = [song("rock 06", "rock3")]
    outcome, _ = dj(yt, plan=(1, 50), dry_run=True)
    tracks = {track["title"]: track["familiar"] for track in outcome["playlists"][0]["tracks"]}
    assert not {"rock 00", "rock 02", "rock 06", "rock 06 (Remastered 2011)"} & set(tracks)
    assert tracks["rock 04"] is True
    assert tracks["rock 01"] is False


def test_artist_penalty_lowers_rank_without_ban(assistant):
    radio = [song(f"T{i}", "Penalized" if i == 0 else f"A{i}") for i in range(10)]
    def order(penalties):
        return [track["title"] for track, _ in
                assistant.dj_set([(song("Seed", "S"), radio)], 20, set(), set(), penalties)]
    assert order({})[:3] == ["Seed", "T0", "T1"]
    titles = order({"penalized": 25})
    assert titles[:3] == ["Seed", "T1", "T2"] and "T0" in titles


def test_saved_taste_is_matched_in_the_catalogue(dj, assistant):
    loved = {"music_entries": 2, "distinct_artists": 2, "top_artists": [], "top_albums": [], "top_genres": [],
             "top_songs": [{"name": "Taste Song", "artist": "Taster", "count": 2},
                           {"name": "Missing", "artist": "Nobody", "count": 1}]}
    dl.save_taste_profiles(assistant.CONFIG, [("lastfm-live", "loved", None, loved)])
    yt = Catalogue(liked=0)
    outcome, _ = dj(yt, plan=(1, 10), dry_run=True)
    assert outcome["playlists"][0]["based_on"] == ["Taste Song — Taster"]
    assert sorted(yt.searches) == ["Nobody Missing", "Taster Taste Song"]


def test_served_favorites_rotate_to_the_end(assistant):
    songs = [song(f"Fav {i}", f"F{i}") for i in range(3)]
    seeds = assistant.dj_seeds([songs], set(), {assistant.dj_key(songs[0])}, 3)
    assert [row["title"] for row in seeds] == ["Fav 1", "Fav 2", "Fav 0"]


def test_video_rows_use_song_counterpart(assistant):
    video = song("Clip", "A", videoType="MUSIC_VIDEO_TYPE_OMV")
    audio = song("Song", "A", videoType="MUSIC_VIDEO_TYPE_ATV")
    assert assistant.dj_songs([dict(video, counterpart=audio), video, None, {"title": "x"}]) == [audio]
    assert assistant.dj_songs(None) == []


def test_partial_provider_failures_continue_without_details(dj, capsys):
    yt = Catalogue()
    yt.broken = {"history", yt.liked[0]["videoId"]}
    outcome, _ = dj(yt, dry_run=True)
    assert len(outcome["playlists"]) == 2
    error = capsys.readouterr().err
    assert "Could not read listening history" in error
    assert "1 of 6 song radios" in error
    assert "private provider detail" not in error


def test_no_taste_or_no_radios_fails_without_writes(dj, assistant):
    with pytest.raises(assistant.AssistantError, match="Not enough musical taste"):
        dj(Catalogue(liked=0))
    yt = Catalogue()
    yt.broken = {row["videoId"] for row in yt.liked}
    with pytest.raises(assistant.AssistantError, match="No new songs"):
        dj(yt)
    assert not yt.library


def test_uncertain_write_stops_and_keeps_earlier_playlist(dj, assistant):
    yt = Catalogue()
    create = yt.create_playlist
    yt.create_playlist = Mock(side_effect=lambda *a, **k: create(*a, **k) if not yt.library else (_ for _ in ()).throw(OSError()))
    with pytest.raises(assistant.AssistantError, match="not confirmed"):
        dj(yt, plan=(3, 10), yes=True)
    assert yt.create_playlist.call_count == 2
    assert [bool(item["playlist_id"]) for item in dj.results[-1][1]["playlists"]] == [True, False]


def test_title_created_during_selection_blocks_writes(dj, assistant):
    yt = Catalogue()
    reads = []
    def library(limit):
        reads.append(1)
        return [] if len(reads) == 1 else [{"title": planned, "playlistId": "PLnew"}]
    planned = dj(Catalogue(), dry_run=True)[0]["playlists"][0]["title"]
    yt.get_library_playlists = library
    yt.create_playlist = Mock()
    with pytest.raises(assistant.AssistantError, match="appeared during selection"):
        dj(yt)
    yt.create_playlist.assert_not_called()


def test_names_are_distinct_and_keep_date_and_artists(dj, assistant):
    yt = Catalogue()
    first, _ = dj(yt)
    yt.contents = {pid: [] for pid in yt.contents}
    second, _ = dj(yt)
    titles = [item["title"] for outcome in (first, second) for item in outcome["playlists"]]
    names = []
    for title in titles:
        assert assistant.DJ_TITLE.match(title)
        name, favorites = title.split(": ", 1)[1].split(" – ")
        adjective, noun = name.split()
        assert adjective in assistant.DJ_NAMES[0] and noun in assistant.DJ_NAMES[1]
        assert favorites in ("F0, F1, F2", "F3, F4, F5")
        names.append({adjective, noun})
    assert len(set(titles)) == len(set(map(frozenset, names))) == 4
    assert not names[0] & names[1] and not names[2] & names[3]


def test_same_day_titles_are_numbered_when_names_run_out(dj, assistant, monkeypatch):
    monkeypatch.setattr(assistant, "dj_name", lambda seed, titles, used: "Neon Echoes")
    yt = Catalogue()
    first, _ = dj(yt)
    yt.contents = {pid: [] for pid in yt.contents}
    second, _ = dj(yt)
    assert [item["title"] for item in second["playlists"]] == [item["title"] + " (2)" for item in first["playlists"]]


def test_cli_dispatch_needs_no_model(assistant, tmp_path, monkeypatch):
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    auth.chmod(0o600)
    yt = Catalogue()
    monkeypatch.setitem(sys.modules, "ytmusicapi", SimpleNamespace(YTMusic=lambda *a: yt))
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(assistant, "Model", Mock(side_effect=AssertionError("Must not start inference")))
    monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", "--no-progress", "--yes", "--auth", str(auth),
                                      "Be my DJ with 2 playlists of 10 songs"])
    assert assistant.main() == 0
    assert len(yt.library) == 2


def test_download_options_are_rejected(dj, assistant):
    with pytest.raises(assistant.AssistantError, match="remove download options"):
        dj(Catalogue(), convert_mp3=True)
