#!/usr/bin/env bash
# Install the assistant into its existing per-user Linux layout.
set -euo pipefail
umask 077

usage() {
    cat <<'HELP'
Usage: bash install.sh [--model small|balanced|PATH] [--skip-system] [--skip-browser-setup] [--runtime-only] [--dry-run]
       bash install.sh --find-browsers
  small       Qwen2.5 1.5B Instruct Q4_K_M (1.12 GB)
  balanced    Qwen2.5 3B Instruct Q4_K_M (2.1 GB; default)
  PATH        Use an existing GGUF model instead of downloading one
  --skip-system  Do not run APT; prerequisites must already be installed
  --dry-run      Print the installation plan without changing anything
  --find-browsers       List detected browser profiles with cookie stores; do not install
  --skip-browser-setup Skip browser discovery and authentication prompt
  --runtime-only Prepare per-user dependencies and model without installing application files or launcher
Environment: PYTHON (Python 3.11+ executable), BUILD_JOBS (default 2)
HELP
}
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
model_choice=; skip_system=0; dry_run=0; find_only=0; skip_browser=0; runtime_only=0
while (($#)); do
    case "$1" in
        --model) (($# >= 2)) && [[ -n "$2" && "$2" != --* ]] || die '--model requires a value'; model_choice=$2; shift 2 ;;
        --skip-system) skip_system=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --find-browsers) find_only=1; shift ;;
        --skip-browser-setup) skip_browser=1; shift ;;
        --runtime-only) runtime_only=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
root=$(cd -- "$(dirname -- "$0")" && pwd)
app="$HOME/.local/share/ytmusic-assistant"
config="${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant"
userbin="$HOME/.local/bin"
man_dir="${XDG_DATA_HOME:-$HOME/.local/share}/man/man1"
zsh_completions="${XDG_DATA_HOME:-$HOME/.local/share}/zsh/site-functions"
python=${PYTHON:-python3}
jobs=${BUILD_JOBS:-2}
[[ "$jobs" =~ ^[1-9][0-9]*$ ]] || die 'BUILD_JOBS must be a positive integer'
# Inspect file metadata only. Never read or decrypt browser cookie databases.
find_browser_profiles() {
    "$1" - <<'BROWSER_DISCOVERY'
import json
import os
import stat
from pathlib import Path

home = Path.home().resolve()
config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
chrome = Path(os.environ.get("CHROME_CONFIG_HOME") or config)
uid = os.getuid()


def owned(path, kind):
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(home):
            return None
        info = resolved.stat()
        if info.st_uid == uid and kind(info.st_mode):
            return resolved
    except (OSError, RuntimeError):
        pass
    return None


def children(path, pattern="*"):
    directory = owned(path, stat.S_ISDIR)
    if directory is not None:
        try:
            return sorted(directory.glob(pattern))
        except OSError:
            pass
    return []


roots = {
    "Chrome": [chrome / name for name in ("google-chrome", "google-chrome-beta", "google-chrome-unstable")]
        + [home / ".var/app/com.google.Chrome/config/google-chrome"],
    "Chromium": [chrome / "chromium", home / "snap/chromium/common/chromium",
                 home / "snap/chromium/current/.config/chromium",
                 home / ".var/app/org.chromium.Chromium/config/chromium"],
    "Firefox": [home / ".mozilla/firefox", config / "mozilla/firefox",
                home / "snap/firefox/common/.mozilla/firefox",
                home / ".var/app/org.mozilla.firefox/.mozilla/firefox"],
    "Vivaldi": [config / "vivaldi", config / "vivaldi-snapshot",
                home / "snap/vivaldi/common/.config/vivaldi",
                home / "snap/vivaldi/current/.config/vivaldi",
                home / ".var/app/com.vivaldi.Vivaldi/config/vivaldi"],
    "Mullvad Browser": [home / ".mullvad/mullvadbrowser", home / ".mullvad-browser",
                        home / ".mullvad-browser/.mullvad/mullvadbrowser",
                        config / "mullvad-browser", config / "mullvad/mullvadbrowser",
                        home / ".local/share/mullvad-browser",
                        home / ".var/app/net.mullvad.MullvadBrowser/.mullvad-browser/.mullvad/mullvadbrowser"],
}
if os.environ.get("CHROME_USER_DATA_DIR"):
    roots["Chrome"].append(Path(os.environ["CHROME_USER_DATA_DIR"]))
for base in (home, home / "Downloads", home / "Applications", home / ".local/share"):
    for folder in children(base, "mullvad-browser*"):
        roots["Mullvad Browser"].append(folder / "Browser/TorBrowser/Data/Browser")

found = set()
print("Browser profiles with cookie stores (presence only; sign-in not verified):")
for browser, locations in roots.items():
    stores = ("cookies.sqlite",) if browser in ("Firefox", "Mullvad Browser") else ("Network/Cookies", "Cookies")
    for root in locations:
        for profile in [root, *children(root), *children(root / "Profiles")]:
            directory = owned(profile, stat.S_ISDIR)
            if directory is None or (browser, directory) in found:
                continue
            if any(owned(directory / store, stat.S_ISREG) is not None for store in stores):
                found.add((browser, directory))
                print(f"  {browser}: {json.dumps(str(directory))}")
if not found:
    print("  None found in standard current-user locations.")
print("Custom profiles and private browsing sessions may not have a discoverable store.")
BROWSER_DISCOVERY
}

# Use the supported ytmusicapi request-header setup, only after explicit consent.
setup_browser_auth() {
    "$venv" -c '
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import termios

config = Path(sys.argv[1])
target = config / "browser.json"
if os.path.lexists(target):
    print("Existing YouTube Music authentication preserved.")
    sys.exit(0)
print("In your signed-in browser, visit https://music.youtube.com/.")
print("Open Developer Tools > Network, reload, and copy request headers from a successful POST /browse request.")
print("Paste the headers here, then press Ctrl+D on an empty line (input hidden).", flush=True)
fd = sys.stdin.fileno()
original = termios.tcgetattr(fd)
settings = termios.tcgetattr(fd)
settings[3] &= ~(termios.ECHO | termios.ECHONL)
try:
    termios.tcsetattr(fd, termios.TCSANOW, settings)
    raw = sys.stdin.read()
finally:
    termios.tcsetattr(fd, termios.TCSANOW, original)
    print()
if not raw.strip():
    print("No headers supplied; authentication setup skipped.")
    sys.exit(0)
fd, name = tempfile.mkstemp(prefix=".browser-setup-", dir=config)
os.close(fd)
try:
    from ytmusicapi import setup
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        setup(filepath=name, headers_raw=raw)
    if not Path(name).stat().st_size:
        raise ValueError
    os.chmod(name, 0o600)
    os.link(name, target)
    print("YouTube Music authentication saved (0600); verify with List my playlists.")
except FileExistsError:
    print("Existing YouTube Music authentication preserved.")
except Exception:
    print("Could not import request headers; follow docs/installation.md authentication instructions.", file=sys.stderr)
    sys.exit(1)
finally:
    Path(name).unlink(missing_ok=True)
' "$config"
}

if ((dry_run)); then
    printf 'Application: %s\nConfiguration: %s\nLauncher: %s\n' "$app" "$config" "$userbin/ytmusic-assistant"
    printf 'System packages: %s\n' "$( ((skip_system)) && echo skipped || echo APT )"
    printf 'Python: %s; reuse or create virtual environment\n' "$python"
    printf 'Application files: %s\n' "$( ((runtime_only)) && echo unchanged || echo install )"
    if (( ! runtime_only )); then
        printf 'Manual page: %s\n' "$man_dir/ytmusic-assistant.1"
        printf 'Zsh completion: %s\n' "$zsh_completions/_ytmusic-assistant"
    fi
    printf 'Reuse compatible JavaScript runtime and llama.cpp, or install missing components\nModel: %s\n' "${model_choice:-reuse configured model or download balanced}"
    printf 'Browser setup: %s\n' "$( ((skip_browser)) && echo skipped || echo discover-and-offer-authentication )"
    exit 0
fi
if ((find_only)); then
    command -v "$python" >/dev/null || die "Missing Python interpreter: $python"
    find_browser_profiles "$python"
    exit 0
fi
[[ "$EUID" != 0 ]] || die 'Run as your normal user, not with sudo; APT alone uses sudo.'
[[ "$(uname -s)" == Linux ]] || die 'Linux is required.'
for f in ytmusic-assistant ytmusic_download.py ytmusic_listening.py ytmusic_reports.py sync_mp3.py requirements.txt VERSION PR_NUMBER; do
    [[ -f "$root/$f" ]] || die "Missing repository file: $f (run from a complete checkout)."
done
if (( ! runtime_only )); then
    [[ -f "$root/man/ytmusic-assistant.1" ]] || die 'Missing manual page (run from a complete checkout).'
    [[ -f "$root/completions/_ytmusic-assistant" ]] || die 'Missing Zsh completion (run from a complete checkout).'
fi
if (( ! skip_system )); then
    command -v apt-get >/dev/null || die 'Automatic system packages require APT; use --skip-system on other distributions.'
    command -v sudo >/dev/null || die 'sudo is required for APT installation.'
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv ffmpeg git curl ca-certificates build-essential cmake libcurl4-openssl-dev pkg-config xz-utils
fi
for tool in "$python" ffmpeg ffprobe curl sha256sum realpath; do
    command -v "$tool" >/dev/null || die "Missing prerequisite: $tool"
done
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die 'Python 3.11+ required; use a newer distribution or set PYTHON to an installed supported interpreter.'
mkdir -p "$app/bin" "$app/models" "$userbin" "$config"
chmod 700 "$config"
export PATH="$app/bin:$userbin:$PATH"
if [[ ! -x "$app/venv/bin/python" ]]; then
    "$python" -m venv "$app/venv"
fi
venv="$app/venv/bin/python"
"$venv" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die 'Existing virtual environment uses Python older than 3.11; move it aside and rerun.'
"$venv" -m pip install --upgrade -r "$root/requirements.txt"

fetch() { curl --fail --location --retry 3 --connect-timeout 20 --proto '=https' --proto-redir '=https' "$@"; }
work=$(mktemp -d "$app/.install.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
runtime_ok() {
    command -v "$1" >/dev/null && "$1" --version 2>/dev/null | "$venv" -c 'import re,sys; m=re.search(r"(\d+)\.(\d+)\.(\d+)",sys.stdin.read()); sys.exit(not m or tuple(map(int,m.groups())) < tuple(map(int,sys.argv[1:])))' "$2" "$3" "$4"
}
if ! runtime_ok deno 2 3 0 && ! runtime_ok node 22 0 0 && ! runtime_ok nodejs 22 0 0; then
    case "$(uname -m)" in x86_64) arch=x64 ;; aarch64|arm64) arch=arm64 ;; *) die 'Install Node.js 22+ or Deno 2.3+ manually on this architecture.' ;; esac
    base=https://nodejs.org/dist/latest-v22.x
    fetch "$base/SHASUMS256.txt" -o "$work/SHASUMS256.txt"
    archive=$(awk -v arch="$arch" '$2 ~ ("^node-v22[.][0-9]+[.][0-9]+-linux-" arch "[.]tar[.]xz$") {print $2}' "$work/SHASUMS256.txt")
    [[ "$archive" =~ ^node-v22\.[0-9]+\.[0-9]+-linux-(x64|arm64)\.tar\.xz$ ]] || die 'Could not identify official Node.js archive.'
    version=${archive%%-linux-*}; version=${version#node-}
    fetch "https://nodejs.org/dist/$version/$archive" -o "$work/$archive"
    (cd "$work"; awk -v file="$archive" '$2 == file {print}' SHASUMS256.txt | sha256sum -c -)
    tar -xJf "$work/$archive" -C "$work" -- "${archive%.tar.xz}/bin/node"
    install -m 755 "$work/${archive%.tar.xz}/bin/node" "$app/bin/node"
    runtime_ok node 22 0 0 || die 'Installed Node.js failed its version check.'
fi

if ! (command -v llama >/dev/null && llama server --help >/dev/null 2>&1 && llama cli --help >/dev/null 2>&1); then
    cli=$(command -v llama-cli || true); server=$(command -v llama-server || true)
    if [[ -z "$cli" || -z "$server" ]] || ! "$cli" --help >/dev/null 2>&1 || ! "$server" --help >/dev/null 2>&1; then
        for tool in git cmake c++; do command -v "$tool" >/dev/null || die "Missing llama.cpp build prerequisite: $tool"; done
        src="$app/llama.cpp-v1.1.1"
        if [[ ! -d "$src" ]]; then
            git clone --depth 1 --branch v1.1.1 https://github.com/ggml-org/llama.cpp.git "$src"
        fi
        [[ "$(git -C "$src" describe --tags --exact-match HEAD)" == v1.1.1 ]] || die 'Unexpected llama.cpp source version; inspect the source directory.'
        cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_SERVER=ON
        cmake --build "$src/build" --config Release --parallel "$jobs" --target llama-cli llama-server
        cli="$src/build/bin/llama-cli"; server="$src/build/bin/llama-server"
    fi
    printf '#!/usr/bin/env bash\ncase "$1" in\n  cli) shift; exec %q "$@" ;;\n  server) shift; exec %q "$@" ;;\n  *) echo "Usage: llama {cli|server}" >&2; exit 2 ;;\nesac\n' "$cli" "$server" > "$work/llama"
    install -m 755 "$work/llama" "$app/bin/llama"
fi
llama cli --help >/dev/null 2>&1 && llama server --help >/dev/null 2>&1 || die 'llama.cpp executable checks failed.'

valid_model() { [[ -f "$1" && -r "$1" && "$(head -c 4 -- "$1")" == GGUF ]]; }
if [[ -z "$model_choice" && -f "$config/model-path" ]]; then
    model=$(cat "$config/model-path")
    valid_model "$model" || die 'Configured model is missing or invalid; rerun with --model small, balanced or a valid GGUF path.'
else
    case "${model_choice:-balanced}" in
        small) family=1.5B; size=1.5b; hash=6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e ;;
        balanced) family=3B; size=3b; hash=626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d ;;
        *) model=$(realpath -e -- "$model_choice") || die 'Model path does not exist.'; valid_model "$model" || die 'Expected a readable GGUF model.'; family= ;;
    esac
    if [[ -n "$family" ]]; then
        name="qwen2.5-$size-instruct-q4_k_m.gguf"
        model="$app/models/$name"
        if [[ -e "$model" ]]; then
            printf '%s  %s\n' "$hash" "$model" | sha256sum -c - || die 'Existing model checksum differs; move it aside or choose a different model.'
        else
            fetch "https://huggingface.co/Qwen/Qwen2.5-$family-Instruct-GGUF/resolve/main/$name" -o "$work/$name"
            printf '%s  %s\n' "$hash" "$work/$name" | sha256sum -c -
            mv -- "$work/$name" "$model"
        fi
    fi
    model=$(realpath -e -- "$model")
    setting=$(mktemp "$config/.model-path.XXXXXXXX")
    printf '%s\n' "$model" > "$setting"
    mv -- "$setting" "$config/model-path"
fi

"$venv" -m pip check
if (( ! runtime_only )); then
    install -m 755 "$root/ytmusic-assistant" "$app/ytmusic-assistant"
    install -m 644 "$root/ytmusic_download.py" "$app/ytmusic_download.py"
    install -m 644 "$root/ytmusic_listening.py" "$app/ytmusic_listening.py"
    install -m 644 "$root/ytmusic_reports.py" "$app/ytmusic_reports.py"
    install -m 644 "$root/sync_mp3.py" "$app/sync_mp3.py"
    install -m 644 "$root/VERSION" "$app/VERSION"
    install -m 644 "$root/PR_NUMBER" "$app/PR_NUMBER"
    cat > "$work/launcher" <<'LAUNCHER'
#!/bin/sh
app="$HOME/.local/share/ytmusic-assistant"
export PATH="$app/bin:$HOME/.local/bin:$PATH"
exec "$app/venv/bin/python" "$app/ytmusic-assistant" "$@"
LAUNCHER
    install -m 755 "$work/launcher" "$userbin/ytmusic-assistant"
    mkdir -p "$man_dir" "$zsh_completions"
    install -m 644 "$root/man/ytmusic-assistant.1" "$man_dir/ytmusic-assistant.1"
    install -m 644 "$root/completions/_ytmusic-assistant" "$zsh_completions/_ytmusic-assistant"
    "$venv" -m py_compile "$app/ytmusic-assistant" "$app/ytmusic_download.py" "$app/ytmusic_listening.py" "$app/ytmusic_reports.py" "$app/sync_mp3.py"
    "$userbin/ytmusic-assistant" --help >/dev/null
    printf '\nInstallation complete. Model: %s\n' "$model"
    "$userbin/ytmusic-assistant" --version
    printf 'Launcher: %s\n' "$userbin/ytmusic-assistant"
    printf 'If needed, add ~/.local/bin to your shell PATH.\n'
    printf 'Manual page: %s\n' "$man_dir/ytmusic-assistant.1"
    printf 'Read with man ytmusic-assistant (or man -M "%s" ytmusic-assistant).\n' "${man_dir%/man1}"
    printf 'Zsh completion: %s\n' "$zsh_completions/_ytmusic-assistant"
    printf '%s\n' 'If needed, put fpath=("${XDG_DATA_HOME:-$HOME/.local/share}/zsh/site-functions" $fpath) before compinit in ~/.zshrc.'
else
    "$venv" "$root/ytmusic-assistant" --help >/dev/null
    printf '\nRuntime setup complete. Model: %s\n' "$model"
fi
if (( ! skip_browser )); then
    find_browser_profiles "$venv" || printf 'Browser profile discovery failed; use manual authentication setup.\n' >&2
    if [[ ! -e "$config/browser.json" && ! -L "$config/browser.json" && -t 0 && -t 1 ]]; then
        printf 'Set up YouTube Music authentication now using request headers? [y/N] '
        if read -r answer && [[ "$answer" =~ ^([yY]|[yY][eE][sS])$ ]]; then
            setup_browser_auth || printf 'Authentication not configured; installation is otherwise complete.\n' >&2
        fi
    fi
fi
if [[ ! -f "$config/browser.json" ]]; then
    printf 'YouTube Music login is still required: see docs/installation.md, YouTube Music authentication.\n'
fi
printf 'Optional Spotify app authorization and MusicBrainz contact: see docs/.\n'
