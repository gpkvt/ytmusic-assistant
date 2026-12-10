"""Version and package tests; never install packages or use network services."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_available_without_auth(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path / "home"), XDG_CONFIG_HOME=str(tmp_path / "config"))
    result = subprocess.run([sys.executable, str(ROOT / "ytmusic-assistant"), "--version"],
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ytmusic-assistant " + (ROOT / "VERSION").read_text().strip()
    assert not (tmp_path / "config").exists()


@pytest.mark.skipif(any(shutil.which(tool) is None for tool in ("git", "dpkg-deb", "tar", "gzip", "sha256sum")),
                    reason="Release build tools unavailable")
def test_release_artifacts(tmp_path):
    version = (ROOT / "VERSION").read_text().strip()
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("VERSION", "README.md", "AGENTS.md", "CHANGELOG.md", "Makefile",
                 "install.sh", "ytmusic-assistant", "ytmusic_download.py", "ytmusic_reports.py", "requirements.txt",
                 "requirements-docs.txt", "mkdocs.yml", ".gitignore",
                 "docs/index.md", "scripts/build-release.sh", ".github/workflows/release.yml",
                 "tests/test_release.py"):
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)

    def run(*args, check=True):
        return subprocess.run(args, cwd=repo, capture_output=True, text=True, timeout=60, check=check)

    run("git", "init", "-q")
    run("git", "add", ".")
    run("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "Synthetic checkout")
    (repo / "browser.json").write_text("private fixture")
    assert run("bash", "scripts/build-release.sh", "v0.0.0", check=False).returncode != 0
    run("bash", "scripts/build-release.sh", "v" + version)
    deb = repo / "dist" / f"ytmusic-assistant_{version}_all.deb"
    archive = repo / "dist" / f"ytmusic-assistant-{version}.tar.gz"
    assert run("dpkg-deb", "-f", str(deb), "Version").stdout.strip() == version
    assert run("dpkg-deb", "-f", str(deb), "Architecture").stdout.strip() == "all"
    extracted = tmp_path / "package"
    run("dpkg-deb", "-x", str(deb), str(extracted))
    share = extracted / "usr/share/ytmusic-assistant"
    assert (share / "VERSION").read_text().strip() == version
    assert (share / "ytmusic_reports.py").read_bytes() == (repo / "ytmusic_reports.py").read_bytes()
    assert (extracted / "usr/bin/ytmusic-assistant-setup").is_file()
    assert run(sys.executable, str(share / "ytmusic-assistant"), "--version").stdout.strip() == "ytmusic-assistant " + version
    with tarfile.open(archive, "r:gz") as tar:
        names = tar.getnames()
        assert f"ytmusic-assistant-{version}/VERSION" in names
        assert f"ytmusic-assistant-{version}/ytmusic_reports.py" in names
        assert not any(name.endswith("/browser.json") for name in names)
    run("bash", "-c", "cd dist && sha256sum -c SHA256SUMS")
    (repo / "VERSION").write_text("invalid\n")
    assert run("bash", "scripts/build-release.sh", check=False).returncode != 0
