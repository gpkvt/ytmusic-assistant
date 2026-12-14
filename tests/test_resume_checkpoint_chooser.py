"""Interactive selection of automatic download and maintenance checkpoints."""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import ytmusic_download as download


def checkpoints(tmp_path):
    args = SimpleNamespace()
    older = download.write_resume_checkpoint(
        tmp_path, [{"kind": "song", "id": "abcdefghijk"}], "original", args)
    newer = download.write_operation_resume(
        tmp_path, download.operation_resume_recipe("missing-metadata", args))
    os.utime(older, ns=(1_700_000_000_000_000_000,) * 2)
    os.utime(newer, ns=(1_700_000_100_000_000_000,) * 2)
    return older, newer


def test_resume_lists_both_types_and_selects_older(tmp_path, capsys):
    older, newer = checkpoints(tmp_path)
    malformed = tmp_path / "operation-resume-broken.json"
    malformed.write_text("invalid")
    malformed.chmod(0o600)
    manual = tmp_path / "download-retry-manual.json"
    manual.write_text("{}")
    unsafe = tmp_path / "download-resume-symlink.json"
    unsafe.symlink_to(older)
    confirm = Mock(side_effect=["wrong", "3", "2"])
    choice, found = download.choose_resume(tmp_path, interactive=True, confirm=confirm)
    assert found and choice[1] == older and choice[2] is None
    assert confirm.call_count == 3
    output = capsys.readouterr().err
    assert output.index(newer.name) < output.index(older.name)
    assert "Add missing metadata" in output
    assert "Download: 1 target(s)" in output
    assert malformed.name not in output
    assert manual.name not in output
    assert unsafe.name not in output
    assert older.exists() and newer.exists()


def test_enter_and_noninteractive_choose_newest(tmp_path):
    older, newer = checkpoints(tmp_path)
    choice, found = download.choose_resume(tmp_path, interactive=True, confirm=lambda _: "")
    assert found and choice[1] == newer and choice[2]["kind"] == "missing-metadata"
    confirm = Mock(side_effect=AssertionError("must not prompt"))
    choice, found = download.choose_resume(tmp_path, interactive=False, confirm=confirm)
    assert found and choice[1] == newer
    confirm.assert_not_called()


@pytest.mark.parametrize("confirm", [lambda _: "0", Mock(side_effect=EOFError)])
def test_cancel_retains_every_checkpoint(tmp_path, confirm):
    older, newer = checkpoints(tmp_path)
    before = {path: path.read_bytes() for path in (older, newer)}
    assert download.choose_resume(tmp_path, interactive=True, confirm=confirm) == (None, True)
    assert all(path.read_bytes() == data for path, data in before.items())


def test_no_checkpoints_does_not_prompt(tmp_path):
    confirm = Mock(side_effect=AssertionError("must not prompt"))
    assert download.choose_resume(tmp_path, interactive=True, confirm=confirm) == (None, False)
    confirm.assert_not_called()


def test_selection_rejects_removed_checkpoint(tmp_path):
    older, newer = checkpoints(tmp_path)
    def confirm(_):
        older.unlink()
        return "2"
    with pytest.raises(download.DownloadError, match="changed or disappeared"):
        download.choose_resume(tmp_path, interactive=True, confirm=confirm)
    assert newer.exists()
