"""Verify the offline manual without authentication or provider access."""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "man/ytmusic-assistant.1"


def test_manual_examples_match_documented_requests():
    source = MANUAL.read_text()
    assert source.startswith(".TH YTMUSIC-ASSISTANT 1 ")
    assert ".SH EXAMPLES" in source
    examples = source.replace(r"\-", "-").replace(r"\(aq", "'").replace(r"\(dq", '"')
    docs = (ROOT / "docs/commands.md").read_text()
    commands = [line for line in examples.split(".SH EXAMPLES", 1)[1].split(".SH FILES", 1)[0].splitlines()
                if line.startswith("ytmusic-assistant ")]
    assert len(commands) >= 100
    for command in commands:
        assert command in docs, command
    for request in ("Sync playlists bidirectionally with YouTube Music",
                    "Add all local playlists to YouTube Music",
                    "Remove orphan files", "Playlist cleanup",
                    "Replace instrumental versions", "Refresh ListenBrainz taste",
                    "Export yearly stats website", "Download all albums by",
                    "Search database audio_tags", "Copy music as MP3"):
        assert request in examples


@pytest.mark.skipif(shutil.which("groff") is None, reason="Optional roff formatter unavailable")
def test_manual_formats():
    result = subprocess.run(["groff", "-Tutf8", "-man", str(MANUAL)],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "EXAMPLES" in result.stdout.replace("\b", "") or "bidirectionally" in result.stdout
