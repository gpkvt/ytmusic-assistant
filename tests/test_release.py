"""Version and package tests; never install packages or use network services."""
import gzip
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
    expected = (ROOT / "VERSION").read_text().strip() + "+pr." + (ROOT / "PR_NUMBER").read_text().strip()
    assert result.stdout.strip() == "ytmusic-assistant " + expected
    for script, option in (("ytmusic-assistant", "--help"), ("sync_mp3.py", "--version")):
        result = subprocess.run([sys.executable, str(ROOT / script), option],
                                env=env, capture_output=True, text=True, timeout=10)
        assert result.returncode == 0, result.stderr
        assert script + " " + expected in result.stdout
    assert not (tmp_path / "config").exists()


def test_version_metadata_legacy_and_invalid(tmp_path, monkeypatch):
    import ytmusic_download as dl
    monkeypatch.setattr(dl, "__file__", str(tmp_path / "ytmusic_download.py"))
    assert dl.application_version() == "unknown"
    (tmp_path / "VERSION").write_text("1.2.3\n")
    assert dl.application_version() == "1.2.3"
    for invalid in ("0", "012", "not a PR", "1\n2"):
        (tmp_path / "PR_NUMBER").write_text(invalid)
        assert dl.application_version() == "1.2.3"
    (tmp_path / "PR_NUMBER").write_text("123\n")
    assert dl.application_version() == "1.2.3+pr.123"


@pytest.mark.skipif(any(shutil.which(tool) is None for tool in ("git", "dpkg-deb", "tar", "gzip", "sha256sum")),
                    reason="Release build tools unavailable")
def test_release_artifacts(tmp_path):
    version = (ROOT / "VERSION").read_text().strip()
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("VERSION", "PR_NUMBER", "LICENSE", "README.md", "AGENTS.md", "CHANGELOG.md", "Makefile",
                 "install.sh", "ytmusic-assistant", "ytmusic_download.py", "ytmusic_listening.py", "ytmusic_reports.py", "sync_mp3.py", "requirements.txt",
                 "completions/_ytmusic-assistant", "man/ytmusic-assistant.1",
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
    assert (share / "ytmusic_listening.py").read_bytes() == (ROOT / "ytmusic_listening.py").read_bytes()
    assert (extracted / "usr/bin/ytmusic-assistant-setup").is_file()
    assert (extracted / "usr/share/doc/ytmusic-assistant/copyright").read_bytes() == (ROOT / "LICENSE").read_bytes()
    completion = extracted / "usr/share/zsh/vendor-completions/_ytmusic-assistant"
    assert completion.read_bytes() == (ROOT / "completions/_ytmusic-assistant").read_bytes()
    manual = extracted / "usr/share/man/man1/ytmusic-assistant.1.gz"
    assert gzip.decompress(manual.read_bytes()) == (ROOT / "man/ytmusic-assistant.1").read_bytes()
    pr = (ROOT / "PR_NUMBER").read_text().strip()
    assert (share / "PR_NUMBER").read_text().strip() == pr
    assert run(sys.executable, str(share / "ytmusic-assistant"), "--version").stdout.strip() == "ytmusic-assistant " + version + "+pr." + pr
    with tarfile.open(archive, "r:gz") as tar:
        names = tar.getnames()
        assert f"ytmusic-assistant-{version}/VERSION" in names
        assert f"ytmusic-assistant-{version}/ytmusic_listening.py" in names
        assert f"ytmusic-assistant-{version}/PR_NUMBER" in names
        assert f"ytmusic-assistant-{version}/LICENSE" in names
        assert f"ytmusic-assistant-{version}/completions/_ytmusic-assistant" in names
        assert f"ytmusic-assistant-{version}/man/ytmusic-assistant.1" in names
        assert not any(name.endswith("/browser.json") for name in names)
    run("bash", "-c", "cd dist && sha256sum -c SHA256SUMS")
    (repo / "VERSION").write_text("invalid\n")
    assert run("bash", "scripts/build-release.sh", check=False).returncode != 0
