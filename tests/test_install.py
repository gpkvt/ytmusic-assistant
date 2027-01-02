"""Installer tests use isolated homes and mocked dependencies; no network or sudo."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"


@pytest.fixture
def env(tmp_path):
    result = os.environ.copy()
    result.update(HOME=str(tmp_path / "home"), XDG_CONFIG_HOME=str(tmp_path / "config"),
                  XDG_DATA_HOME=str(tmp_path / "data"), PYTHON=sys.executable, BUILD_JOBS="2")
    return result


def run_install(script, env, *args):
    return subprocess.run(["bash", str(script), *args], env=env, text=True,
                          capture_output=True, timeout=30)


def test_installer_syntax():
    subprocess.run(["bash", "-n", str(INSTALLER)], check=True)


def test_help(env):
    result = run_install(INSTALLER, env, "--help")
    assert result.returncode == 0
    assert "--model" in result.stdout
    assert not Path(env["HOME"]).exists()


def test_dry_run_does_not_create_directories(env):
    result = run_install(INSTALLER, env, "--dry-run", "--skip-system", "--model", "small")
    assert result.returncode == 0
    assert "Model: small" in result.stdout
    assert "System packages: skipped" in result.stdout
    assert f"Manual page: {env['XDG_DATA_HOME']}/man/man1/ytmusic-assistant.1" in result.stdout
    assert f"Zsh completion: {env['XDG_DATA_HOME']}/zsh/site-functions/_ytmusic-assistant" in result.stdout
    assert not Path(env["XDG_DATA_HOME"]).exists()
    assert not Path(env["HOME"]).exists()
    assert not Path(env["XDG_CONFIG_HOME"]).exists()


@pytest.mark.parametrize("args", [("--model",), ("--unknown",), ("--model", "--dry-run")])
def test_bad_arguments(env, args):
    result = run_install(INSTALLER, env, *args)
    assert result.returncode != 0
    assert not Path(env["HOME"]).exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="Installer refuses root execution")
def test_install_and_reinstall_preserve_config(tmp_path, env):
    repo = tmp_path / "repo"
    repo.mkdir()
    script = repo / "install.sh"
    shutil.copyfile(INSTALLER, script)
    (repo / "ytmusic-assistant").write_text('print("help")\n')
    (repo / "ytmusic_download.py").write_text("# mocked application\n")
    (repo / "requirements.txt").write_text("")
    (repo / "ytmusic_reports.py").write_text("# mocked reports\n")
    (repo / "ytmusic_listening.py").write_text("# mocked listening history\n")
    (repo / "sync_mp3.py").write_text("# mocked MP3 helper\n")
    (repo / "man").mkdir()
    shutil.copyfile(INSTALLER.parent / "man/ytmusic-assistant.1", repo / "man/ytmusic-assistant.1")
    (repo / "completions").mkdir()
    shutil.copyfile(INSTALLER.parent / "completions/_ytmusic-assistant", repo / "completions/_ytmusic-assistant")
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    shutil.copyfile(INSTALLER.parent / "VERSION", repo / "VERSION")
    shutil.copyfile(INSTALLER.parent / "PR_NUMBER", repo / "PR_NUMBER")
    config = Path(env["XDG_CONFIG_HOME"]) / "ytmusic-assistant"
    config.mkdir(parents=True)
    model = tmp_path / "existing model.gguf"
    model.write_bytes(b"GGUFdummy")
    (config / "model-path").write_text(str(model) + "\n")
    (config / "browser.json").write_text("mock authentication\n")
    tools = tmp_path / "tools"
    tools.mkdir()

    def executable(name, contents):
        path = tools / name
        path.write_text(contents)
        path.chmod(0o755)
        return path

    for name in ("ffmpeg", "ffprobe", "llama"):
        executable(name, "#!/bin/sh\nexit 0\n")
    executable("node", "#!/bin/sh\necho v22.1.0\n")
    # Unexpected network or package-manager access must fail.
    for name in ("curl", "sudo", "apt-get", "git", "cmake"):
        executable(name, "#!/bin/sh\nexit 99\n")
    fake_python = executable("fake-python", """#!/bin/bash
if [[ "$1 $2" == '-m venv' ]]; then
    mkdir -p "$3/bin"
    cp "$0" "$3/bin/python"
    exit 0
fi
if [[ "$1 $2" == '-m pip' ]]; then exit 0; fi
exec "$TEST_REAL_PYTHON" "$@"
""")
    env.update(PATH=str(tools) + os.pathsep + env["PATH"],
               PYTHON=str(fake_python), TEST_REAL_PYTHON=sys.executable)
    for _ in range(2):
        result = run_install(script, env, "--skip-system")
        assert result.returncode == 0, result.stderr
        assert "Installation complete." in result.stdout
        assert (config / "browser.json").read_text() == "mock authentication\n"
        assert (config / "model-path").read_text() == str(model) + "\n"
        assert (config.stat().st_mode & 0o777) == 0o700
        launcher = Path(env["HOME"]) / ".local/bin/ytmusic-assistant"
        assert os.access(launcher, os.X_OK)
        completion = Path(env["XDG_DATA_HOME"]) / "zsh/site-functions/_ytmusic-assistant"
        assert completion.read_bytes() == (repo / "completions/_ytmusic-assistant").read_bytes()
        manual = Path(env["XDG_DATA_HOME"]) / "man/man1/ytmusic-assistant.1"
        assert manual.read_bytes() == (repo / "man/ytmusic-assistant.1").read_bytes()
        assert manual.stat().st_mode & 0o777 == 0o644
        assert not (Path(env["HOME"]) / ".zshrc").exists()
        assert (Path(env["HOME"]) / ".local/share/ytmusic-assistant/ytmusic_listening.py").read_bytes() == (repo / "ytmusic_listening.py").read_bytes()
        assert (Path(env["HOME"]) / ".local/share/ytmusic-assistant/VERSION").read_text() == (repo / "VERSION").read_text()
        assert (Path(env["HOME"]) / ".local/share/ytmusic-assistant/PR_NUMBER").read_text() == (repo / "PR_NUMBER").read_text()



@pytest.mark.parametrize("browser, relative", [
    ("Chrome", ".config/google-chrome/Default/Network/Cookies"),
    ("Chromium", ".config/chromium/Profile 2/Cookies"),
    ("Firefox", ".mozilla/firefox/test.default-release/cookies.sqlite"),
    ("Vivaldi", ".config/vivaldi/Default/Network/Cookies"),
    ("Mullvad Browser", ".mullvad/mullvadbrowser/test.default-release/cookies.sqlite"),
    ("Mullvad Browser", "Downloads/mullvad-browser/Browser/TorBrowser/Data/Browser/profile.default/cookies.sqlite"),
    ("Firefox", "snap/firefox/common/.mozilla/firefox/test.default/cookies.sqlite"),
    ("Chromium", ".var/app/org.chromium.Chromium/config/chromium/Default/Network/Cookies"),
])
def test_find_browser_profiles(env, browser, relative):
    home = Path(env["HOME"])
    env["XDG_CONFIG_HOME"] = str(home / ".config")
    env.pop("CHROME_CONFIG_HOME", None)
    env.pop("CHROME_USER_DATA_DIR", None)
    store = home / relative
    store.parent.mkdir(parents=True)
    store.write_bytes(b"mock-only-not-a-real-cookie-database")
    result = run_install(INSTALLER, env, "--find-browsers")
    assert result.returncode == 0, result.stderr
    assert browser + ":" in result.stdout
    assert "sign-in not verified" in result.stdout
    assert "mock-only" not in result.stdout + result.stderr
    assert store.read_bytes() == b"mock-only-not-a-real-cookie-database"
    assert not (home / ".local/share/ytmusic-assistant").exists()
    assert not (home / ".config/ytmusic-assistant").exists()


def test_find_browser_profiles_skips_external_symlinks(tmp_path, env):
    home = Path(env["HOME"])
    external = tmp_path / "other-profile"
    external.mkdir()
    (external / "cookies.sqlite").touch()
    root = home / ".mozilla/firefox"
    root.mkdir(parents=True)
    (root / "external.default").symlink_to(external, target_is_directory=True)
    result = run_install(INSTALLER, env, "--find-browsers")
    assert result.returncode == 0, result.stderr
    assert "None found" in result.stdout
    assert str(external) not in result.stdout


def test_find_browser_profiles_without_home(env):
    result = run_install(INSTALLER, env, "--find-browsers")
    assert result.returncode == 0, result.stderr
    assert "None found" in result.stdout
    assert not Path(env["HOME"]).exists()


def test_skip_browser_setup_preview(env):
    result = run_install(INSTALLER, env, "--dry-run", "--skip-browser-setup")
    assert result.returncode == 0
    assert "Browser setup: skipped" in result.stdout
    assert not Path(env["HOME"]).exists()


@pytest.mark.skipif(shutil.which("make") is None, reason="GNU Make unavailable")
def test_make_install_preview_and_runtime_only(env):
    result = subprocess.run(["make", "-C", str(INSTALLER.parent), "install-dry-run"],
                            env=env, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "Manual page:" in result.stdout and "Zsh completion:" in result.stdout
    runtime = run_install(INSTALLER, env, "--dry-run", "--runtime-only")
    assert runtime.returncode == 0, runtime.stderr
    assert "Manual page:" not in runtime.stdout and "Zsh completion:" not in runtime.stdout
    assert not Path(env["XDG_DATA_HOME"]).exists()


@pytest.mark.skipif(shutil.which("make") is None, reason="GNU Make unavailable")
def test_make_install_pulls_a_checkout_before_installing(tmp_path):
    shutil.copyfile(INSTALLER.parent / "Makefile", tmp_path / "Makefile")
    (tmp_path / "install.sh").write_text('echo "installer $*" >> calls\n')
    tools = tmp_path / "tools"
    tools.mkdir()
    git = tools / "git"
    git.write_text('#!/bin/sh\necho "git $*" >> calls\nexit "${GIT_STATUS:-0}"\n')
    git.chmod(0o755)
    calls = tmp_path / "calls"

    def make(*args, **extra):
        calls.unlink(missing_ok=True)
        env = {"PATH": f"{tools}:{os.environ['PATH']}", **extra}
        result = subprocess.run(["make", "--no-print-directory", *args], cwd=tmp_path, env=env,
                                text=True, capture_output=True, timeout=10)
        return result.returncode, calls.read_text().splitlines()

    assert make("install") == (0, ["installer "])  # Release archive without .git
    (tmp_path / ".git").mkdir()
    assert make("install", "MODEL=small") == (0, ["git pull --ff-only", "installer --model small"])
    assert make("install", "UPDATE=0") == (0, ["installer "])
    assert make("update") == (0, ["installer --skip-system"])
    status, commands = make("install", GIT_STATUS="1")
    assert status != 0 and commands == ["git pull --ff-only"]
