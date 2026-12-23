"""Regression tests for safe duplicate-playlist discovery."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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


def playlist(pid, title, **extra):
    return {"playlistId": pid, "title": title, **extra}


def test_unreadable_playlist_does_not_block_other_content_groups(assistant, capsys, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLbad", "Shared"), playlist("PLshared", "Shared"),
        playlist("PLfirst", "Independent"), playlist("PLduplicate", "Independent")
    ]
    valid = {"tracks": [{"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [
        {"tracks": [{"title": "missing video id"}]},
        {"tracks": [{"title": "missing video id"}]},
        {"tracks": [{"title": "missing video id"}]},
        {"tracks": [{"videoId": "zzzzzzzzzzz"}], "isEditable": True},
        valid, valid
    ]
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)

    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True)
    )

    output = capsys.readouterr().out
    assert "Independent" in output
    assert "Shared" not in output
    assert "Readable playlists:            3/4" in output
    assert "Unreadable playlists not compared: 1" in output
    assert "Deletion candidates:           1" in output
    assert "INCOMPLETE: previewed 1 candidate deletion(s) from readable playlists" in output
    assert results[0][0] == "duplicate_playlists"
    assert results[0][1]["incomplete"] is True
    assert results[0][1]["candidates"] == 1
    assert results[0][1]["unreadable_details"][0]["playlist_id"] == "PLbad"
    yt.delete_playlist.assert_not_called()

def test_transient_playlist_read_failure_is_retried(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [playlist("PLone", "Solo")]
    valid = {"tracks": [{"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [RuntimeError("temporary"), valid]
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True)
    )
    assert yt.get_playlist.call_count == 2


def test_unreadable_playlist_is_never_deleted(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLbad", "Same"), playlist("PLcopy", "Same")
    ]
    yt.get_playlist.return_value = {"tracks": None, "isEditable": True}
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=False, yes=True)
    )
    yt.delete_playlist.assert_not_called()
    assert results[0][1]["incomplete"] is True
    assert results[0][1]["checked_playlists"] == 0
    assert results[0][1]["unreadable_playlists"] == 2
    assert results[0][1]["candidates"] == 0
    assert results[0][1]["deleted"] == 0

def test_identical_contents_match_across_titles_and_track_order(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "Road Trip"),
        playlist("PLcopy", "Completely Different Name"),
    ]
    first = {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}], "isEditable": False}
    second = {"tracks": [{"videoId": "lmnopqrstuv"}, {"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [first, second]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Keep more complete: Road Trip [PLfirst]" in output
    assert "Delete duplicate: Completely Different Name [PLcopy]" in output
    assert "Deletion candidates:           1" in output


def test_duplicate_comparison_preserves_repeated_track_counts(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "One"), playlist("PLsecond", "Two"),
        playlist("PLthird", "Three"),
    ]
    tracks = [
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "abcdefghijk"},
                    {"videoId": "lmnopqrstuv"}], "isEditable": False},
        {"tracks": [{"videoId": "lmnopqrstuv"}, {"videoId": "abcdefghijk"},
                    {"videoId": "abcdefghijk"}], "isEditable": True},
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}],
         "isEditable": True},
    ]
    yt.get_playlist.side_effect = tracks
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Delete duplicate: Two [PLsecond]" in output
    assert "Delete duplicate: Three [PLthird]" in output
    assert "Deletion candidates:           2" in output


def test_title_changes_do_not_invalidate_content_duplicate_evidence(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.side_effect = [
        [playlist("PLfirst", "Original title", owned=True), playlist("PLcopy", "Copy title", owned=True)],
        [playlist("PLfirst", "Renamed keeper", owned=True), playlist("PLcopy", "Renamed copy", owned=True)],
        [],
    ]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_playlist.side_effect = [tracks, tracks, tracks, tracks]
    yt.delete_playlist.return_value = {"status": "STATUS_SUCCEEDED"}
    monkeypatch.setattr(assistant, "record_json_result", lambda *args: None)
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True))
    yt.delete_playlist.assert_called_once_with("PLcopy")



def test_playlist_titles_are_not_required_for_duplicate_detection(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        {"playlistId": "PLfirst"}, {"playlistId": "PLcopy"},
    ]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}], "isEditable": True}
    yt.get_playlist.side_effect = [tracks, tracks]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Keep: (untitled) [PLfirst]" in output
    assert "Delete duplicate: (untitled) [PLcopy]" in output


def test_owned_playlists_are_editable_without_get_playlist_is_editable(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "Keeper", owned=True),
        playlist("PLcopy", "Duplicate", owned=True),
    ]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_playlist.side_effect = [tracks, tracks]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Delete duplicate: Duplicate [PLcopy]" in output
    assert "Non-owned copies skipped:      0" in output
    assert "Deletion candidates:           1" in output


def test_explicitly_non_owned_duplicate_is_not_deleted(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "Keeper", owned=True),
        playlist("PLcopy", "Saved copy", owned=False),
    ]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_playlist.side_effect = [tracks, tracks]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Skip non-owned duplicate: Saved copy [PLcopy]" in output
    assert "Deletion candidates:           0" in output



def test_strict_subset_is_duplicate_of_more_complete_playlist(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLshort", "Short version", owned=True),
        playlist("PLfull", "Full version", owned=True),
    ]
    yt.get_playlist.side_effect = [
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}]},
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"},
                    {"videoId": "zzzzzzzzzzz"}]},
    ]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Keep more complete: Full version [PLfull]" in output
    assert "Delete duplicate: Short version [PLshort]" in output
    assert "Deletion candidates:           1" in output


def test_subset_comparison_preserves_repeated_track_multiplicity(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLshort", "Short", owned=True),
        playlist("PLfull", "Full", owned=True),
    ]
    yt.get_playlist.side_effect = [
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "abcdefghijk"}]},
        {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}]},
    ]
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=True, yes=True))
    output = capsys.readouterr().out
    assert "Delete duplicate: Short [PLshort]" not in output
    assert "Deletion candidates:           0" in output


def test_subset_deletion_rechecks_inclusion_and_ownership(assistant, monkeypatch):
    yt = Mock()
    yt.get_library_playlists.side_effect = [
        [playlist("PLshort", "Short", owned=True), playlist("PLfull", "Full", owned=True)],
        [playlist("PLshort", "Short", owned=True), playlist("PLfull", "Full", owned=True)],
        [],
    ]
    short = {"tracks": [{"videoId": "abcdefghijk"}]}
    full = {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}]}
    yt.get_playlist.side_effect = [short, full, full, short]
    yt.delete_playlist.return_value = {"status": "STATUS_SUCCEEDED"}
    monkeypatch.setattr(assistant, "record_json_result", lambda *args: None)
    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True))
    yt.delete_playlist.assert_called_once_with("PLshort")



def test_incomplete_scan_deletes_candidates_from_readable_playlists(assistant, monkeypatch, capsys):
    yt = Mock()
    library = [
        playlist("PLshort", "Short", owned=True),
        playlist("PLfull", "Full", owned=True),
        playlist("PLunreadable", "Unreadable", owned=True),
    ]
    yt.get_library_playlists.side_effect = [library, library, []]
    short = {"tracks": [{"videoId": "abcdefghijk"}]}
    full = {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}]}
    unreadable = {"tracks": None}
    yt.get_playlist.side_effect = [short, full, unreadable, unreadable, unreadable, full, short]
    yt.delete_playlist.return_value = {"status": "STATUS_SUCCEEDED"}
    reports = []
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: reports.append(data))
    monkeypatch.setattr(assistant, "status_print", lambda *args, **kwargs: None)

    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=False, yes=True)
    )

    yt.delete_playlist.assert_called_once_with("PLshort")
    assert reports[0]["incomplete"] is True
    assert reports[0]["candidates"] == 1
    assert reports[0]["deleted"] == 1
    assert reports[0]["verified"] is True
    assert reports[0]["status"] == "incomplete"
    output = capsys.readouterr().out
    assert "INCOMPLETE:" in output
    assert "deleted and verified 1 candidate playlist(s) from readable playlists" in output

def test_incomplete_dry_run_returns_summary_without_deleting(assistant, monkeypatch, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLshort", "Short", owned=True),
        playlist("PLfull", "Full", owned=True),
        playlist("PLunreadable", "Unreadable", owned=True),
    ]
    short = {"tracks": [{"videoId": "abcdefghijk"}]}
    full = {"tracks": [{"videoId": "abcdefghijk"}, {"videoId": "lmnopqrstuv"}]}
    unreadable = {"tracks": None}
    yt.get_playlist.side_effect = [short, full, unreadable, unreadable, unreadable]
    monkeypatch.setattr(assistant.time, "sleep", lambda _: None)
    monkeypatch.setattr(assistant, "status_print", lambda *args, **kwargs: None)

    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True)
    )

    yt.delete_playlist.assert_not_called()
    assert "INCOMPLETE:" in capsys.readouterr().out



def test_tail_tolerance_matches_only_small_ordered_suffix_differences(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "Original", owned=True),
        playlist("PLsecond", "Slightly different ending", owned=True),
    ]
    prefix = ["abcdefghijk", "lmnopqrstuv", "zzzzzzzzzzz",
              "11111111111", "22222222222", "33333333333"]
    first = {"tracks": [{"videoId": value} for value in prefix + ["44444444444", "55555555555"]]}
    second = {"tracks": [{"videoId": value} for value in prefix + ["66666666666"]]}
    yt.get_playlist.side_effect = [first, second]
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True, duplicate_playlist_tolerance=3)
    )
    output = capsys.readouterr().out
    assert "Keep more complete: Original [PLfirst]" in output
    assert "Delete near-duplicate (trailing differences <= 3 tracks): Slightly different ending [PLsecond]" in output
    assert "Tail-tolerance matches:        1 (limit 3)" in output
    assert "Deletion candidates:           1" in output


def test_tail_tolerance_does_not_hide_interior_track_differences(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "First", owned=True),
        playlist("PLsecond", "Second", owned=True),
    ]
    first_ids = ["abcdefghijk", "lmnopqrstuv", "zzzzzzzzzzz",
                 "11111111111", "22222222222", "33333333333", "44444444444"]
    second_ids = ["abcdefghijk", "lmnopqrstuv", "xxxxxxxxxxx",
                  "11111111111", "22222222222", "33333333333", "44444444444"]
    yt.get_playlist.side_effect = [
        {"tracks": [{"videoId": value} for value in first_ids]},
        {"tracks": [{"videoId": value} for value in second_ids]},
    ]
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True, duplicate_playlist_tolerance=3)
    )
    output = capsys.readouterr().out
    assert "Delete near-duplicate" not in output
    assert "Deletion candidates:           0" in output


def test_zero_tail_tolerance_disables_near_duplicate_matching(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "First", owned=True),
        playlist("PLsecond", "Second", owned=True),
    ]
    prefix = ["abcdefghijk", "lmnopqrstuv", "zzzzzzzzzzz",
              "11111111111", "22222222222", "33333333333"]
    yt.get_playlist.side_effect = [
        {"tracks": [{"videoId": value} for value in prefix + ["44444444444"]]},
        {"tracks": [{"videoId": value} for value in prefix + ["55555555555"]]},
    ]
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True, duplicate_playlist_tolerance=0)
    )
    output = capsys.readouterr().out
    assert "Deletion candidates:           0" in output


def test_tail_tolerance_rechecked_before_deletion(assistant, monkeypatch):
    yt = Mock()
    library = [playlist("PLfirst", "Keeper", owned=True),
               playlist("PLsecond", "Near duplicate", owned=True)]
    yt.get_library_playlists.side_effect = [library, library, []]
    prefix = ["abcdefghijk", "lmnopqrstuv", "zzzzzzzzzzz",
              "11111111111", "22222222222", "33333333333"]
    first = {"tracks": [{"videoId": value} for value in prefix + ["44444444444", "55555555555"]]}
    second = {"tracks": [{"videoId": value} for value in prefix + ["66666666666"]]}
    yt.get_playlist.side_effect = [first, second, first, second]
    yt.delete_playlist.return_value = {"status": "STATUS_SUCCEEDED"}
    monkeypatch.setattr(assistant, "record_json_result", lambda *args: None)
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=False, yes=True, duplicate_playlist_tolerance=3)
    )
    yt.delete_playlist.assert_called_once_with("PLsecond")



def test_tail_tolerance_caps_combined_unmatched_tracks(assistant, capsys):
    yt = Mock()
    yt.get_library_playlists.return_value = [
        playlist("PLfirst", "First", owned=True),
        playlist("PLsecond", "Second", owned=True),
    ]
    prefix = ["abcdefghijk", "lmnopqrstuv", "zzzzzzzzzzz",
              "11111111111", "22222222222", "33333333333"]
    first = {"tracks": [{"videoId": value} for value in prefix + ["44444444444", "55555555555"]]}
    second = {"tracks": [{"videoId": value} for value in prefix + ["66666666666"]]}
    yt.get_playlist.side_effect = [first, second]
    assistant.delete_duplicate_playlists(
        yt, SimpleNamespace(dry_run=True, yes=True, duplicate_playlist_tolerance=2)
    )
    output = capsys.readouterr().out
    assert "Delete near-duplicate" not in output
    assert "Deletion candidates:           0" in output


def test_rejected_delete_response_is_nonfatal_and_later_candidates_continue(assistant, monkeypatch):
    yt = Mock()
    library = [
        playlist("PLkeep", "Keeper", owned=True),
        playlist("PLfirst", "First copy", owned=True),
        playlist("PLsecond", "Second copy", owned=True),
    ]
    yt.get_library_playlists.side_effect = [
        library, library, library, library,
        [library[0], library[1]],
    ]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_playlist.side_effect = [tracks, tracks, tracks, tracks, tracks, tracks, tracks]
    yt.delete_playlist.side_effect = [
        {"status": "STATUS_FAILED"},
        {"status": "STATUS_SUCCEEDED"},
    ]
    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    monkeypatch.setattr(assistant, "status_print", lambda *args, **kwargs: None)

    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True))

    assert [call.args[0] for call in yt.delete_playlist.call_args_list] == [
        "PLfirst", "PLsecond"
    ]
    report = results[0][1]
    assert report["deleted"] == 1
    assert report["failed_deletions"] == [
        {"playlist_id": "PLfirst", "response_status": "STATUS_FAILED"}
    ]


def test_unexpected_delete_response_is_accepted_when_library_confirms_absence(assistant, monkeypatch):
    yt = Mock()
    library = [
        playlist("PLkeep", "Keeper", owned=True),
        playlist("PLcopy", "Copy", owned=True),
    ]
    yt.get_library_playlists.side_effect = [library, library, []]
    tracks = {"tracks": [{"videoId": "abcdefghijk"}]}
    yt.get_playlist.side_effect = [tracks, tracks, tracks, tracks]
    yt.delete_playlist.return_value = {"status": "UNEXPECTED_STATUS"}
    results = []
    monkeypatch.setattr(assistant, "record_json_result", lambda kind, data: results.append((kind, data)))
    monkeypatch.setattr(assistant, "status_print", lambda *args, **kwargs: None)

    assistant.delete_duplicate_playlists(yt, SimpleNamespace(dry_run=False, yes=True))

    assert yt.delete_playlist.call_count == 1
    assert results[0][1]["deleted"] == 1
    assert results[0][1]["failed_deletions"] == []
