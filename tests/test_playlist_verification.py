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




def test_verify_creation_accepts_same_tracks_in_different_order(assistant, capsys):
    yt = Mock()
    yt.get_playlist.return_value = detail("second", "first")
    assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    output = capsys.readouterr().out
    assert "Verified 2 of 2 created tracks" in output
    assert "different track order" in output
    yt.get_playlist.assert_called_once_with("PLtest", limit=None)


def test_creation_mismatch_reports_missing_and_unexpected_ids(assistant):
    yt = Mock()
    yt.get_playlist.return_value = detail("first", "extra", "extra")
    with pytest.raises(assistant.AssistantError) as err:
        assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    assert "missing: second ×1" in str(err.value)
    assert "unexpected: extra ×2" in str(err.value)

def test_verify_append_allows_existing_tracks(assistant, capsys):
    yt = Mock()
    yt.get_playlist.return_value = detail("existing", "new")
    assistant.verify_write(yt, "PLtest", ["new"])
    assert "Verified 1 of 1 additions" in capsys.readouterr().out


@pytest.mark.parametrize("actual", [("first",), ("first", "second", "extra")])
def test_creation_contents_mismatch(assistant, actual):
    yt = Mock()
    yt.get_playlist.return_value = detail(*actual)
    with pytest.raises(assistant.AssistantError, match="inspect the playlist before retrying"):
        assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    assert yt.get_playlist.call_count == 3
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
    with pytest.raises(assistant.AssistantError, match="Could not read back"):
        assistant.verify_write(yt, "PLtest", ["new"])
    assert yt.get_playlist.call_count == 3


def test_failed_readback_does_not_expose_api_details_or_retry(assistant):
    yt = Mock()
    yt.get_playlist.side_effect = RuntimeError("sensitive API detail")
    with pytest.raises(assistant.AssistantError, match="inspect the playlist before retrying") as err:
        assistant.verify_write(yt, "PLtest", ["new"])
    assert "sensitive" not in str(err.value)
    assert yt.get_playlist.call_count == 3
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


@pytest.mark.parametrize(("wording", "query", "model_hint", "expected"), [
    ("the rapper Test artist", "", None, "Hip Hop"),
    ("the rapper Test artist", "", ["invalid"], "Hip Hop"),
    ("the jazz pianist Test artist", "", "Jazz", "Jazz"),
    ("Test artist", "", None, None),
    ("the rapper Test artist", "jazz", "", None),
])
def test_playlist_ranking_uses_genre_hint_without_relaxing_artist(
    assistant, monkeypatch, capsys, wording, query, model_hint, expected,
):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Test", "playlistId": "PLtest"}]
    yt.get_playlist.return_value = detail()
    yt.search.return_value = [
        track("verified001"),
        dict(track("unrelated01"), artists=[{"name": "Other artist"}]),
    ]
    model = Mock()
    model.ask.side_effect = [
        dict(action="add", playlist="Test", artist="Test artist", count=25,
             query=query, genre_hint=model_hint),
        {"indices": [1]},
    ]
    monkeypatch.setattr(assistant, "interpret_music_era", Mock(return_value=[]))
    monkeypatch.setattr(assistant, "taste_context", Mock(return_value={}))
    command = f"Add 25 songs from {wording} to my playlist Test"
    assistant.execute(yt, model, command, SimpleNamespace(dry_run=True, yes=False))

    ranking_data = model.ask.call_args.args[1]
    assert ranking_data.get("inferred_genre") == expected
    assert ranking_data["request"] == command
    assert len(ranking_data["candidates"]) == 1
    search = " ".join(filter(None, ["Test artist", query]))
    yt.search.assert_called_once_with(search, filter="songs", limit=30)
    yt.add_playlist_items.assert_not_called()
    assert ("Inferred genre hint:" in capsys.readouterr().out) == bool(expected)


def named_track(number, title, views=None, artist="Test artist"):
    return dict(track(f"{number:011}"), title=title, views=views, artists=[{"name": artist}])


def test_popularity_prefers_originals_and_independently_ranked_remix(assistant):
    original = named_track(1, "Song", "300K")
    remaster = named_track(2, "Song (2020 Remaster)", "1.2M")
    rework = named_track(3, "Song (Artist Remix)", "500K")
    unranked = named_track(4, "Song - Another Remix (2024 Remaster)", "2M")
    other_hit = named_track(5, "Other hit", "1M")
    different_artist = named_track(6, "Song", "700K", artist="Other artist")
    existing = named_track(7, "Other hit - Live", artist="Test artist")
    candidates = [unranked, remaster, rework, original, other_hit, different_artist]
    views = {row["videoId"]: assistant.catalogue_views(row["views"]) for row in candidates}
    top = {rework["videoId"]: 0, original["videoId"]: 1}

    rank = assistant.rank_successful_songs
    assert rank(candidates, [], top, views) == [other_hit, different_artist, original, rework]
    assert rank(candidates, [existing], top, views) == [different_artist, original, rework]
    assert rank(candidates, [original, rework], top, views) == [other_hit, different_artist]
    assert rank([unranked, rework], [original], top, views) == [rework]
    assert rank(candidates, [], {}, views) == [other_hit, different_artist, original]


@pytest.mark.parametrize(("value", "expected"), [
    ("2.5M views", 2_500_000), ("4,500 views", 4_500), ("12K", 12_000),
    (0, 0), (False, None), ("10,2M", None), ("1e8", None),
])
def test_catalogue_views(assistant, value, expected):
    assert assistant.catalogue_views(value) == expected


@pytest.mark.parametrize("dry_run", [True, False])
def test_popular_artist_addition_ranks_full_preview_and_rechecks_versions(
    assistant, monkeypatch, capsys, dry_run,
):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Test", "playlistId": "PLtest"}]
    hits = [named_track(i, f"Song {i}", i * 100) for i in range(1, 26)]
    colliding = named_track(30, "Song 25 (Live)")
    remaster = named_track(31, "Song 24 (Remastered)", "5M")
    wrong_artist = named_track(32, "Unrelated", "7M", artist="Other artist")
    top_playlist = "PLtop"
    artist_id = "UC" + "a" * 22
    yt.get_playlist.side_effect = [
        {"tracks": []}, {"tracks": [hits[23]]},
        {"tracks": [colliding]}, {"tracks": [colliding, *hits[:24]]},
    ]
    yt.get_artist.return_value = {"songs": {"browseId": "VL" + top_playlist, "results": [hits[23]]}}
    yt.search.side_effect = [
        [{"artist": "Test artist", "browseId": artist_id}], [remaster, wrong_artist, *hits],
    ]
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    model = Mock()
    model.ask.return_value = dict(action="add", playlist="Test", artist="Test artist", count=25, query="")
    monkeypatch.setattr(assistant, "interpret_music_era", Mock(return_value=[]))
    confirm = Mock(return_value="y")
    assistant.execute(yt, model, "Add 25 of the most successful songs from the rapper Test artist to my playlist Test",
                      SimpleNamespace(dry_run=dry_run, yes=False), confirm)

    yt.get_artist.assert_called_once_with(artist_id)
    assert yt.search.call_args_list == [
        call("Test artist", filter="artists", limit=20),
        call("Test artist", filter="songs", limit=60),
    ]
    assert yt.get_playlist.call_args_list[1] == call(top_playlist, limit=60)
    model.ask.assert_called_once()
    output = capsys.readouterr().out
    assert "Selected 25 of 25" in output
    assert output.index("Song 25 —") < output.index("Song 24 —") < output.index("Song 1 —")
    assert "Remastered" not in output and "Unrelated" not in output
    if dry_run:
        confirm.assert_not_called()
        yt.add_playlist_items.assert_not_called()
    else:
        yt.add_playlist_items.assert_called_once_with(
            "PLtest", [item["videoId"] for item in reversed(hits[:24])], duplicates=False,
        )


def test_merge_playlist_plan_requires_two_quoted_names(assistant):
    assert assistant.merge_playlist_plan('Merge playlist "Source Mix" into playlist "Target Mix"') == ("Source Mix", "Target Mix")
    assert assistant.merge_playlist_plan("Merge Source Mix into Target Mix") is None


def test_merge_playlists_adds_only_missing_occurrences_and_verifies(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Source", "playlistId": "PLsource"},
        {"title": "Destination", "playlistId": "PLdest"},
    ]
    yt.get_playlist.side_effect = [
        detail("track000001"),
        detail("track000001", "track000001", "track000002"),
        detail("track000001"),
        detail("track000001", "track000001", "track000002"),
    ]
    yt.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
    assistant.merge_playlists(
        yt, "Source", "Destination",
        SimpleNamespace(dry_run=False, yes=True), Mock(),
    )
    yt.add_playlist_items.assert_called_once_with(
        "PLdest", ["track000001", "track000002"], duplicates=True,
    )
    assert "Merged and verified 2 track occurrence(s)" in capsys.readouterr().out


def test_merge_playlists_preview_never_writes(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Source", "playlistId": "PLsource"},
        {"title": "Destination", "playlistId": "PLdest"},
    ]
    yt.get_playlist.side_effect = [detail("track000001"), detail()]
    assistant.merge_playlists(
        yt, "Source", "Destination",
        SimpleNamespace(dry_run=True, yes=False), Mock(),
    )
    yt.add_playlist_items.assert_not_called()


def test_merge_playlists_rejects_noneditable_destination(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Source", "playlistId": "PLsource"},
        {"title": "Destination", "playlistId": "PLdest"},
    ]
    yt.get_playlist.return_value = {"tracks": [], "isEditable": False}
    with pytest.raises(assistant.AssistantError, match="not editable"):
        assistant.merge_playlists(
            yt, "Source", "Destination",
            SimpleNamespace(dry_run=True, yes=False), Mock(),
        )
    yt.add_playlist_items.assert_not_called()


def test_merge_playlist_plan_accepts_numeric_references(assistant):
    assert assistant.merge_playlist_plan("Merge playlist 2 into playlist 5") == ("2", "5")
    assert assistant.merge_playlist_plan('Merge playlist "Road Trip" into playlist 3') == ("Road Trip", "3")
    assert assistant.merge_playlist_plan('Merge playlist 0 into playlist 3') is None


def test_merge_playlists_resolves_one_based_numeric_ids(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Source", "playlistId": "PLsource"},
        {"title": "Destination", "playlistId": "PLdest"},
    ]
    yt.get_playlist.side_effect = [detail("track000001"), detail(), detail(), detail("track000001")]
    assistant.merge_playlists(yt, "1", "2", SimpleNamespace(dry_run=True, yes=False), Mock())
    assert "Source: Source" in capsys.readouterr().out
    yt.add_playlist_items.assert_not_called()


def test_merge_playlist_numeric_reference_out_of_range(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = [{"title": "Only", "playlistId": "PL1"}]
    with pytest.raises(assistant.AssistantError, match="out of range"):
        assistant.merge_playlists(yt, "2", "1", SimpleNamespace(dry_run=True, yes=False), Mock())
    yt.get_playlist.assert_not_called()


def test_duplicate_playlist_request_is_explicit(assistant):
    assert assistant.duplicate_playlist_request("Delete duplicate playlists")
    assert assistant.duplicate_playlist_request("Remove all duplicate YouTube Music playlists")
    assert not assistant.duplicate_playlist_request("Delete playlist duplicates from local files")


def test_delete_duplicate_playlists_previews_exact_title_and_track_copies(assistant, capsys):
    yt = Mock()
    first = {"title": "Road Trip", "playlistId": "PLfirst"}
    second = {"title": "Road Trip", "playlistId": "PLsecond"}
    distinct = {"title": "Favorites", "playlistId": "PLthird"}
    yt.get_library_playlists.side_effect = [[first, second, distinct]]
    yt.get_playlist.side_effect = [detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK"), detail("LMNOPQRSTUV")]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=False), Mock())
    output = capsys.readouterr().out
    assert "Keep: Road Trip [PLfirst]" in output
    assert "Delete duplicate: Road Trip [PLsecond]" in output
    assert "would delete 1 duplicate" in output
    yt.delete_playlist.assert_not_called()


def test_delete_duplicate_playlists_rechecks_and_verifies(assistant, capsys):
    yt = Mock()
    first = {"title": "Road Trip", "playlistId": "PLfirst"}
    second = {"title": "Road Trip", "playlistId": "PLsecond"}
    yt.get_library_playlists.side_effect = [[first, second], [first, second], [first]]
    yt.get_playlist.side_effect = [detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK")]
    yt.delete_playlist.return_value = "STATUS_SUCCEEDED"
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True), Mock())
    assert yt.delete_playlist.call_args_list == [call("PLsecond")]
    assert "Deleted and verified 1 duplicate" in capsys.readouterr().out


def test_delete_duplicate_playlists_preserves_different_contents(assistant):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"title": "Road Trip", "playlistId": "PLfirst"},
        {"title": "Road Trip", "playlistId": "PLsecond"},
    ]
    yt.get_playlist.side_effect = [detail("ABCDEFGHIJK"), detail("LMNOPQRSTUV")]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.delete_playlist.assert_not_called()


def test_delete_duplicate_playlists_stops_on_uncertain_delete(assistant):
    yt = Mock()
    first = {"title": "Road Trip", "playlistId": "PLfirst"}
    second = {"title": "Road Trip", "playlistId": "PLsecond"}
    yt.get_library_playlists.side_effect = [[first, second], [first, second]]
    yt.get_playlist.side_effect = [detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK")]
    yt.delete_playlist.return_value = "STATUS_UNKNOWN"
    with pytest.raises(assistant.AssistantError, match="did not confirm"):
        assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.delete_playlist.assert_called_once_with("PLsecond")

def test_delete_duplicate_playlists_stops_if_title_changes_after_preview(assistant):
    yt = Mock()
    first = {"title": "Road Trip", "playlistId": "PLfirst"}
    second = {"title": "Road Trip", "playlistId": "PLsecond"}
    changed_second = {"title": "New Playlist", "playlistId": "PLsecond"}
    yt.get_library_playlists.side_effect = [[first, second], [first, changed_second]]
    yt.get_playlist.side_effect = [detail("ABCDEFGHIJK"), detail("ABCDEFGHIJK")]
    with pytest.raises(assistant.AssistantError, match="titles changed"):
        assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True), Mock())
    yt.delete_playlist.assert_not_called()



def test_verify_creation_retries_transient_read_error(assistant, monkeypatch, capsys):
    yt = Mock()
    yt.get_playlist.side_effect = [RuntimeError("temporary"), detail("first", "second")]
    sleeps = []
    monkeypatch.setattr(assistant.time, "sleep", sleeps.append)
    assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    assert yt.get_playlist.call_count == 2
    assert sleeps == [0.5]
    assert "Verified 2 of 2 created tracks" in capsys.readouterr().out


def test_verify_creation_retries_eventually_consistent_contents(assistant, monkeypatch, capsys):
    yt = Mock()
    yt.get_playlist.side_effect = [
        detail("first"),
        detail("first", "second"),
    ]
    sleeps = []
    monkeypatch.setattr(assistant.time, "sleep", sleeps.append)
    assistant.verify_write(yt, "PLtest", ["first", "second"], created=True)
    assert yt.get_playlist.call_count == 2
    assert sleeps == [0.5]
    assert "Verified 2 of 2 created tracks" in capsys.readouterr().out


def test_verify_creation_reports_persistent_readback_failure_without_writing_again(assistant, monkeypatch):
    yt = Mock()
    yt.get_playlist.side_effect = RuntimeError("private API detail")
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    with pytest.raises(assistant.AssistantError, match="Could not read back the created playlist"):
        assistant.verify_write(yt, "PLtest", ["new"], created=True)
    assert yt.get_playlist.call_count == 3
    yt.create_playlist.assert_not_called()
    yt.add_playlist_items.assert_not_called()
