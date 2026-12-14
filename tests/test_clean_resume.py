import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ytmusic_download as music


def private(path, data=b"checkpoint"):
    path.write_bytes(data)
    path.chmod(0o600)
    return path


@pytest.fixture
def config(tmp_path):
    directory = tmp_path / "config"
    directory.mkdir()
    return directory


@pytest.mark.parametrize("command", ["clean resume", "Clear all resume files", "Clean resume checkpoints"])
def test_command(command):
    assert music.clean_resume_request(command)
    assert not music.clean_resume_request("Resume downloads")


@pytest.mark.parametrize("dry_run", [True, False])
def test_preview_and_decline_leave_everything_unchanged(config, dry_run):
    recipe = private(config / "download-resume-one.json")
    journal = private(config / "download-resume-one.work.jsonl")
    confirm = Mock(return_value="n")
    music.clean_resume(config, SimpleNamespace(dry_run=dry_run, yes=False), confirm)
    assert sorted(config.iterdir()) == sorted([recipe, journal])
    assert confirm.call_count == (0 if dry_run else 1)


def test_confirmed_cleanup_removes_only_managed_state(config):
    recipe = private(config / "download-resume-one.json")
    journal = private(config / "download-resume-one.work.jsonl")
    orphan = private(config / "download-resume-orphan.work.jsonl")
    invalid = private(config / "download-resume-invalid.json", b"malformed")
    retry = private(config / "download-retry-manual.json")
    cache = private(config / "audio-tags.sqlite3")
    cooldown = private(config / "download-cooldown.json")
    audio = private(config / "download-resume-one.webm")
    music.clean_resume(config, SimpleNamespace(dry_run=False, yes=True))
    assert not any(path.exists() for path in (recipe, journal, orphan, invalid))
    assert all(path.read_bytes() == b"checkpoint" for path in (retry, cache, cooldown, audio))
    assert (config / "download-resume-cleanup.lock").exists()


def test_unsafe_pair_retained(config):
    recipe = private(config / "download-resume-one.json")
    target = private(config / "important.json")
    journal = config / "download-resume-one.work.jsonl"
    journal.symlink_to(target)
    with pytest.raises(music.DownloadError, match="incomplete"):
        music.clean_resume(config, SimpleNamespace(dry_run=False, yes=True))
    assert recipe.exists() and journal.is_symlink() and target.exists()


def test_active_download_prevents_cleanup(config):
    recipe = private(config / "download-resume-one.json")
    with music.resume_cleanup_lock(config):
        with pytest.raises(music.DownloadError, match="incomplete"):
            music.clean_resume(config, SimpleNamespace(dry_run=False, yes=True))
    assert recipe.exists()


def test_legacy_journal_lock_prevents_removal(config):
    recipe = private(config / "download-resume-one.json")
    journal = private(config / "download-resume-one.work.jsonl")
    with journal.open("rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(music.DownloadError, match="incomplete"):
            music.clean_resume(config, SimpleNamespace(dry_run=False, yes=True))
    assert recipe.exists() and journal.exists()


def test_changed_recipe_or_new_journal_retained(config):
    recipe = private(config / "download-resume-one.json")
    journal = config / "download-resume-one.work.jsonl"
    def confirm(_):
        private(journal)
        return "yes"
    with pytest.raises(music.DownloadError, match="incomplete"):
        music.clean_resume(config, SimpleNamespace(dry_run=False, yes=False), confirm)
    assert recipe.exists() and journal.exists()


def test_missing_directory_is_not_created(tmp_path):
    config = tmp_path / "missing"
    music.clean_resume(config, SimpleNamespace(dry_run=False, yes=True))
    assert not config.exists()


@pytest.mark.parametrize("command", [["--clean-resume"], ["Clean resume"]])
def test_offline_cli_and_json(tmp_path, command):
    config = tmp_path / "config" / "ytmusic-assistant"
    config.mkdir(parents=True)
    recipe = private(config / "download-resume-one.json")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(root / "ytmusic-assistant"), *command, "--yes", "--json"],
        env=dict(os.environ, XDG_CONFIG_HOME=str(config.parent), HOME=str(tmp_path), YTMUSIC_METRICS="0"),
        cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert isinstance(json.loads(result.stdout), dict)
    assert not recipe.exists()
