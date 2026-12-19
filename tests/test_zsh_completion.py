"""Keep native offline Zsh completion synchronized with the CLI and helpers."""
import ast
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPLETION = ROOT / "completions/_ytmusic-assistant"


def test_all_cli_options_are_completed():
    expected = {"-h", "--help"}
    for path, function in (("ytmusic-assistant", "_main"),
                           ("ytmusic_download.py", "add_options"),
                           ("sync_mp3.py", "add_copy_options")):
        tree = ast.parse((ROOT / path).read_text())
        node = next(n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef) and n.name == function)
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            if call.func.attr != "add_argument":
                continue
            flags = [arg.value for arg in call.args
                     if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                     and arg.value.startswith("-")]
            expected.update(flags)
            if any(k.arg == "action" and isinstance(k.value, ast.Attribute)
                   and k.value.attr == "BooleanOptionalAction" for k in call.keywords):
                expected.update("--no-" + f[2:] for f in flags if f.startswith("--"))
    source = COMPLETION.read_text()
    specs = source.split("\n_arguments ", 1)[1].split("\n", 1)[1]
    actual = set(re.findall(r"(?<![\w-])(?:--[a-z][a-z0-9-]+|-[a-z])(?=[^\w-]|$)", specs))
    assert actual == expected


def test_completion_has_native_choices_and_request_templates():
    source = COMPLETION.read_text()
    assert source.startswith("#compdef ytmusic-assistant\n")
    for entry in ("(auto server cli)", "(braille ascii off)", "_directories",
                  "_files", "Search for", "Download all albums by",
                  "Delete local playlist", "Clean resume", "Refresh taste",
                  "Copy music as MP3", "Export monthly stats website from ListenBrainz"):
        assert entry in source


@pytest.mark.skipif(shutil.which("zsh") is None, reason="Zsh unavailable")
def test_zsh_syntax():
    subprocess.run(["zsh", "-n", str(COMPLETION)], check=True)
