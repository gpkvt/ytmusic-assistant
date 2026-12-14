from pathlib import Path
from types import SimpleNamespace
import json
import runpy
import sys
import subprocess
import os

import pytest

import ytmusic_download as music


def args(**extra):
    return SimpleNamespace(**dict({"dry_run": False, "yes": False}, **extra))


def test_interrupted_operation_reuses_file_and_retires_on_success(tmp_path):
    recipe = music.operation_resume_recipe("genres", args(genre_batch_size=16))
    track = tmp_path / "Track.webm"
    track.write_bytes(b"audio")
    config = tmp_path / "config"

    def interrupted():
        music.operation_file_complete(track, "genre-refresh")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        music.run_resumable_operation(config, recipe, args(), interrupted)
    [(stamp, path, restored)] = music.find_operation_resumes(config)
    assert restored == recipe
    assert path.with_suffix(".work.jsonl").exists()
    assert path.stat().st_mode & 0o077 == 0

    def continued():
        assert music.operation_file_done(track, "genre-refresh")
        track.write_bytes(b"changed")
        assert not music.operation_file_done(track, "genre-refresh")
        return 0

    assert music.run_resumable_operation(config, recipe, args(), continued, path=path) == 0
    assert music.find_operation_resumes(config) == []
    assert not path.with_suffix(".work.jsonl").exists()


def test_preview_never_creates_checkpoint(tmp_path):
    config = tmp_path / "missing"
    recipe = music.operation_resume_recipe("artwork", args())
    assert music.run_resumable_operation(config, recipe, args(dry_run=True), lambda: 0) == 0
    assert not config.exists()


def test_failed_operation_and_declined_resume_retain_checkpoint(tmp_path):
    recipe = music.operation_resume_recipe("number-tracks", args())
    assert music.run_resumable_operation(tmp_path, recipe, args(), lambda: 1) == 1
    [(_, path, _)] = music.find_operation_resumes(tmp_path)

    def declined():
        music.record_json_result("maintenance", {"cancelled": True})
        return 0

    assert music.run_resumable_operation(tmp_path, recipe, args(), declined, path=path) == 0
    assert path.exists()


@pytest.mark.parametrize("recipe", [
    {"version": 1, "kind": "arbitrary", "options": {}},
    {"version": 1, "kind": "genres", "options": {"auth": "/tmp/private"}},
    {"version": 1, "kind": "sync", "options": {"destination": "relative"}},
    {"version": 1, "kind": "sync", "options": {"destination": "/tmp/music", "workers": 1025}},
    {"version": 1, "kind": "report", "options": {"report_kind": "monthly", "source_kind": "lastfm", "period": "2026; command"}},
])
def test_unrecognized_or_unsafe_recipes_rejected(recipe):
    with pytest.raises(music.DownloadError):
        music.operation_resume_command(recipe)


def test_audio_tag_journal_only_restores_complete_allowlisted_tags(tmp_path):
    recipe = music.operation_resume_recipe("missing-metadata", args())
    stamp = [1, 2, 3, 4, 5]
    def first():
        work = music.operation_resume_work()
        music.operation_save_tags(work, stamp, {"title": "Track", "artist": "Artist"})
        music.operation_save_tags(work, [1, 2, 3, 4, 6], {"title": "Track", "comment": "unprojected"})
        return 1
    music.run_resumable_operation(tmp_path, recipe, args(), first)
    [(_, path, _)] = music.find_operation_resumes(tmp_path)
    def second():
        work = music.operation_resume_work()
        assert music.operation_saved_tags(work, stamp) == {"title": "Track", "artist": "Artist"}
        assert music.operation_saved_tags(work, [1, 2, 3, 4, 6]) is None
        return 0
    music.run_resumable_operation(tmp_path, recipe, args(), second, path=path)


def test_positive_catalogue_results_reused_failed_results_retried(tmp_path):
    recipe = music.operation_resume_recipe("missing-metadata", args())
    calls = []
    def lookup(_, item):
        calls.append(item)
        if item == 2:
            raise music.DownloadError("Unavailable")
        return {"title": "Track", "videoId": "abcdefghijk"}

    def process():
        return list(music.operation_catalogue_results(object(), [1, 2], "Lookup",
                    lookup, str, "test", lambda item: item))
    def first():
        results = process()
        assert isinstance(results[1][1], music.DownloadError)
        return 1
    music.run_resumable_operation(tmp_path, recipe, args(), first)
    [(_, path, _)] = music.find_operation_resumes(tmp_path)
    def second():
        assert process()[0][1]["title"] == "Track"
        return 1
    music.run_resumable_operation(tmp_path, recipe, args(), second, path=path)
    assert calls == [1, 2, 2]


def test_clean_resume_includes_maintenance_journals(tmp_path):
    recipe = music.operation_resume_recipe("genres", args())
    music.run_resumable_operation(tmp_path, recipe, args(), lambda: 1)
    [(_, path, _)] = music.find_operation_resumes(tmp_path)
    music.clean_resume(tmp_path, args(yes=True))
    assert not path.exists()
    assert not path.with_suffix(".work.jsonl").exists()


def test_cli_resume_offline_tag_cache(tmp_path):
    config = tmp_path / "config" / "ytmusic-assistant"
    config.mkdir(parents=True)
    (tmp_path / "Music").mkdir()
    recipe = music.operation_resume_recipe("tag-cache", args())
    music.run_resumable_operation(config, recipe, args(), lambda: 1)
    [(_, path, _)] = music.find_operation_resumes(config)
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(root / "ytmusic-assistant"), "--resume", "--dry-run", "--json"],
        env=dict(os.environ, XDG_CONFIG_HOME=str(config.parent), HOME=str(tmp_path), YTMUSIC_METRICS="0"),
        cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert isinstance(json.loads(result.stdout), dict)
    assert path.exists()
