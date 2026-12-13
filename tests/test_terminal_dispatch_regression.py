"""Regression coverage for command dispatch across the terminal-session split."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("command", ["number", "sync-flag", "sync-request"])
@pytest.mark.parametrize("mode", [[], ["--no-progress"], ["--json"]])
def test_offline_startup_dispatch(tmp_path, command, mode):
    home = tmp_path / "home"
    music = home / "Music"
    music.mkdir(parents=True)
    destination = tmp_path / "destination"
    destination.mkdir()
    config = tmp_path / "config"
    config.mkdir()
    # Numbering requires ffprobe discovery, but an empty library needs no
    # actual probes. Fail if an unexpected invocation occurs.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    ffprobe = bin_dir / "ffprobe"
    ffprobe.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    ffprobe.chmod(0o700)
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(config),
               PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
               YTMUSIC_METRICS="0")
    if command == "number":
        args = ["--number-album-tracks"]
    else:
        args = ["--source", str(music), "--destination", str(destination)]
        args += ["--sync-mp3"] if command == "sync-flag" else ["Copy music as MP3"]
    result = subprocess.run(
        [sys.executable, str(ROOT / "ytmusic-assistant"), "--dry-run",
         "--no-resume-notice", *mode, *args],
        cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "NameError" not in result.stderr
    if mode == ["--json"]:
        assert isinstance(json.loads(result.stdout), dict)
    assert not list(music.iterdir())
    assert not list(destination.iterdir())
