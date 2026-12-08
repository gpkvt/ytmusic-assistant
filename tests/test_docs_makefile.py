"""Documentation targets must not install into system Python."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(shutil.which("make") is None, reason="GNU Make unavailable")
def test_documentation_targets_use_dedicated_venv(tmp_path):
    shutil.copyfile(Path(__file__).resolve().parents[1] / "Makefile", tmp_path / "Makefile")
    fake = tmp_path / "base-python"
    fake.write_text(
        '#!/bin/sh\n'
        'set -eu\n'
        'printf "base:%s\\n" "$*" >> calls\n'
        '[ "$*" = "-m venv .venv-docs" ]\n'
        'mkdir -p .venv-docs/bin\n'
        'cat > .venv-docs/bin/python <<\'PY\'\n'
        '#!/bin/sh\n'
        'printf "venv:%s\\n" "$*" >> calls\n'
        'PY\n'
        'chmod +x .venv-docs/bin/python\n'
    )
    fake.chmod(0o755)
    command = ["make", "--no-print-directory", f"PYTHON={fake}"]
    def run(target):
        return subprocess.run(command + [target], cwd=tmp_path, capture_output=True, text=True, timeout=10)
    missing = run("docs-build")
    assert missing.returncode != 0
    assert "make docs-deps first" in missing.stderr
    for target in ("docs-deps", "docs-build", "docs-serve"):
        result = run(target)
        assert result.returncode == 0, result.stderr
    assert (tmp_path / "calls").read_text().splitlines() == [
        "base:-m venv .venv-docs",
        "venv:-m pip install -r requirements-docs.txt",
        "venv:-m mkdocs build --strict",
        "venv:-m mkdocs serve --dev-addr 127.0.0.1:8000",
    ]
    (tmp_path / "site").mkdir()
    result = run("docs-clean")
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "site").exists()
    assert (tmp_path / ".venv-docs/bin/python").exists()
