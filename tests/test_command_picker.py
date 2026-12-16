"""Startup command picker tests without authenticated accounts or model processes."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as dl
from test_playlist_verification import assistant


def invoke(assistant, monkeypatch, tmp_path, answers, *options):
    monkeypatch.setattr(assistant, "CONFIG", tmp_path)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys, "argv", ["ytmusic-assistant", "--no-progress", *options])
    prompt = Mock(side_effect=answers)
    monkeypatch.setattr(assistant, "input", prompt)
    return assistant.main(), prompt


def select(assistant, category, label):
    for number, (title, entries) in enumerate(assistant.COMMAND_PICKER, 1):
        if title == category:
            for index, (entry, _, _) in enumerate(entries, 1):
                if entry == label:
                    return [str(number), str(index)]
    pytest.fail(f"Missing picker entry: {category} / {label}")


def test_picker_offline_status_without_model_or_auth(assistant, monkeypatch, tmp_path, capsys):
    model = Mock(side_effect=AssertionError("Must not start inference"))
    monkeypatch.setattr(assistant, "Model", model)
    monkeypatch.setitem(sys.modules, "ytmusicapi", None)
    answers = select(assistant, "Musical taste", "Show taste status") + ["0"]
    code, _ = invoke(assistant, monkeypatch, tmp_path / "missing", answers, "--no-resume")
    assert code == 0
    model.assert_not_called()
    assert "Command picker" in capsys.readouterr().out
    assert not (tmp_path / "missing").exists()


def test_picker_freeform_and_flag_selection_keep_startup_options(assistant, monkeypatch, tmp_path):
    captured = []
    def dispatch(args, parser):
        captured.append((list(args.command), args.download_artwork, args.dry_run, args.yes))
        # The regular dispatcher may modify selected options.
        args.command.append("changed")
        return 0
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    answers = select(assistant, "Library maintenance", "Download missing artwork")
    answers += ["Search for Muse", "0"]
    code, _ = invoke(assistant, monkeypatch, tmp_path, answers,
                     "--no-resume", "--dry-run", "--yes")
    assert code == 0
    assert captured == [([], True, True, True), (["Search for Muse"], False, True, True)]


@pytest.mark.parametrize("category,label,value,command,flag,expected", [
    ("Catalogue search", "Search albums", "Muse", ["Search albums for Muse"], None, None),
    ("Playlists and recommendations", "Create from liked songs", "Top 25 Rock",
     ["Create a Top 25 Rock playlist using my liked songs"], None, None),
    ("Library maintenance", "Complete albums with a minimum song count", "3", [], "complete_albums", 3),
    ("Status, databases and tools", "Copy music as MP3", "/tmp/music files", [], "destination", Path("/tmp/music files")),
    ("Musical taste", "Import ListenBrainz history ZIP", "/tmp/history.zip",
     ["Refresh taste from ListenBrainz export"], "listenbrainz_file", Path("/tmp/history.zip")),
])
def test_picker_collects_parameters(assistant, monkeypatch, tmp_path, category, label, value, command, flag, expected):
    dispatch = Mock(return_value=0)
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    answers = select(assistant, category, label) + [value, "0"]
    code, _ = invoke(assistant, monkeypatch, tmp_path, answers, "--no-resume", "--dry-run")
    assert code == 0
    dispatch.assert_called_once()
    selected = dispatch.call_args.args[0]
    assert selected.command == command
    if flag:
        assert getattr(selected, flag) == expected
    if flag == "destination":
        assert selected.sync_mp3


def test_picker_cancel_and_invalid_numbers_do_not_dispatch(assistant, monkeypatch, tmp_path):
    dispatch = Mock(side_effect=AssertionError("Must not dispatch"))
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    answers = ["999", "-1"] + select(assistant, "Catalogue search", "Search songs") + ["", "0", "0"]
    code, _ = invoke(assistant, monkeypatch, tmp_path, answers, "--no-resume")
    assert code == 0
    dispatch.assert_not_called()


def test_picker_eof_exits_without_work(assistant, monkeypatch, tmp_path):
    dispatch = Mock(side_effect=AssertionError("Must not dispatch"))
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, _ = invoke(assistant, monkeypatch, tmp_path, [EOFError], "--no-resume")
    assert code == 0
    dispatch.assert_not_called()


def test_picker_continues_after_argument_error(assistant, monkeypatch, tmp_path):
    dispatch = Mock(side_effect=[SystemExit(2), 0])
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, _ = invoke(assistant, monkeypatch, tmp_path, ["Search for Muse", "Show Taste status", "0"],
                     "--no-resume", "--dry-run")
    assert code == 0
    assert dispatch.call_count == 2


def test_picker_interrupted_command_exits(assistant, monkeypatch, tmp_path):
    dispatch = Mock(return_value=130)
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, prompt = invoke(assistant, monkeypatch, tmp_path, ["Search for Muse"], "--no-resume")
    assert code == 130
    assert prompt.call_count == 1


def test_picker_reuses_model_and_closes_it(assistant, monkeypatch, tmp_path):
    model = Mock(ready=True)
    constructor = Mock(return_value=model)
    monkeypatch.setattr(assistant, "Model", constructor)
    def dispatch(args, parser):
        assert assistant.request_model(args) is model
        return 0
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, _ = invoke(assistant, monkeypatch, tmp_path,
                     ["Search for Muse", "Search for Radiohead", "0"], "--no-resume")
    assert code == 0
    constructor.assert_called_once()
    model.close.assert_called_once()


def test_explicit_command_bypasses_picker(assistant, monkeypatch, tmp_path):
    dispatch = Mock(return_value=0)
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, prompt = invoke(assistant, monkeypatch, tmp_path, [], "--no-resume", "Show Taste status")
    assert code == 0
    dispatch.assert_called_once()
    prompt.assert_not_called()


@pytest.mark.parametrize("cancel", [True, False])
def test_resume_chooser_precedes_picker(assistant, monkeypatch, tmp_path, cancel):
    checkpoint = dl.write_resume_checkpoint(tmp_path,
        [{"kind": "song", "id": "abcdefghijk"}], "original", SimpleNamespace())
    before = checkpoint.read_bytes()
    dispatch = Mock(return_value=0)
    monkeypatch.setattr(assistant, "_run_main_impl", dispatch)
    code, prompt = invoke(assistant, monkeypatch, tmp_path, ["0", "0"] if cancel else [""])
    assert code == 0
    if cancel:
        dispatch.assert_not_called()
        assert prompt.call_count == 2
    else:
        dispatch.assert_called_once()
        assert dispatch.call_args.args[0].command[0].startswith("Download retry file ")
        assert prompt.call_count == 1
    assert checkpoint.read_bytes() == before
