#!/usr/bin/env bash
# Install the assistant into its existing per-user Linux layout.
set -euo pipefail
umask 077

usage() {
    cat <<'HELP'
Usage: bash install.sh [--model small|balanced|PATH] [--skip-system] [--dry-run]
  small       Qwen2.5 1.5B Instruct Q4_K_M (1.12 GB)
  balanced    Qwen2.5 3B Instruct Q4_K_M (2.1 GB; default)
  PATH        Use an existing GGUF model instead of downloading one
  --skip-system  Do not run APT; prerequisites must already be installed
  --dry-run      Print the installation plan without changing anything
Environment: PYTHON (Python 3.11+ executable), BUILD_JOBS (default 2)
HELP
}
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
model_choice=; skip_system=0; dry_run=0
while (($#)); do
    case "$1" in
        --model) (($# >= 2)) && [[ -n "$2" && "$2" != --* ]] || die '--model requires a value'; model_choice=$2; shift 2 ;;
        --skip-system) skip_system=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
root=$(cd -- "$(dirname -- "$0")" && pwd)
app="$HOME/.local/share/ytmusic-assistant"
config="${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant"
userbin="$HOME/.local/bin"
python=${PYTHON:-python3}
jobs=${BUILD_JOBS:-2}
[[ "$jobs" =~ ^[1-9][0-9]*$ ]] || die 'BUILD_JOBS must be a positive integer'
if ((dry_run)); then
    printf 'Application: %s\nConfiguration: %s\nLauncher: %s\n' "$app" "$config" "$userbin/ytmusic-assistant"
    printf 'System packages: %s\n' "$( ((skip_system)) && echo skipped || echo APT )"
    printf 'Python: %s; reuse or create virtual environment\n' "$python"
    printf 'Reuse compatible JavaScript runtime and llama.cpp, or install missing components\nModel: %s\n' "${model_choice:-reuse configured model or download balanced}"
    exit 0
fi
[[ "$EUID" != 0 ]] || die 'Run as your normal user, not with sudo; APT alone uses sudo.'
[[ "$(uname -s)" == Linux ]] || die 'Linux is required.'
for f in ytmusic-assistant ytmusic_download.py requirements.txt; do
    [[ -f "$root/$f" ]] || die "Missing repository file: $f (run from a complete checkout)."
done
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

install -m 755 "$root/ytmusic-assistant" "$app/ytmusic-assistant"
install -m 644 "$root/ytmusic_download.py" "$app/ytmusic_download.py"
cat > "$work/launcher" <<'LAUNCHER'
#!/bin/sh
app="$HOME/.local/share/ytmusic-assistant"
export PATH="$app/bin:$HOME/.local/bin:$PATH"
exec "$app/venv/bin/python" "$app/ytmusic-assistant" "$@"
LAUNCHER
install -m 755 "$work/launcher" "$userbin/ytmusic-assistant"
"$venv" -m py_compile "$app/ytmusic-assistant" "$app/ytmusic_download.py"
"$venv" -m pip check
"$userbin/ytmusic-assistant" --help >/dev/null
printf '\nInstallation complete. Model: %s\n' "$model"
printf 'Launcher: %s\n' "$userbin/ytmusic-assistant"
printf 'If needed, add ~/.local/bin to your shell PATH.\n'
if [[ ! -f "$config/browser.json" ]]; then
    printf 'YouTube Music login is still required: see README.md, YouTube Music authentication.\n'
fi
printf 'Optional Spotify app authorization and MusicBrainz contact: see README.md.\n'
