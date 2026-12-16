# Installation and setup

## Requirements

The assistant is primarily intended for Linux.

Required software:

| Component | Purpose |
|-----------|---------|
| Python 3.11+ | Assistant runtime; CI matrix targets Python 3.11–3.14 |
| Python venv | Isolated Python dependencies |
| ytmusicapi | YouTube Music API access |
| yt-dlp | Audio downloads |
| FFmpeg | Validation, conversion and metadata |
| ffprobe | Audio metadata inspection |
| llama.cpp | Local language model inference |
| Node.js 22+ or Deno 2.3+ | YouTube JavaScript challenge support |
| GGUF model | Natural-language processing |
| GNU Make (optional) | Installation and development shortcuts |

A Google account with access to YouTube Music is required for authenticated playlist management. Listing playlists in a local Spotify Account data export requires neither a Google account nor Spotify authorization.

YouTube Music Premium is not required for basic functionality. Some audio formats and catalogue content may require an eligible Premium account.

## Manual page

`make install` and `make update` install the section 1 manual, including command examples, in `${XDG_DATA_HOME:-$HOME/.local/share}/man/man1/ytmusic-assistant.1`. Debian packages install it under `/usr/share/man/man1` instead. Read it offline:

```bash
man ytmusic-assistant
```

If your manual search path does not include the per-user data directory, use:

```bash
man -M "${XDG_DATA_HOME:-$HOME/.local/share}/man" ytmusic-assistant
```

The `man` reader is optional; the installer does not require a formatter. `make install-dry-run` reports both documentation and completion destinations without writing files. Runtime-only setup does not install these assets.

## Zsh tab completion

`make install`, `make update` and direct source installs place `_ytmusic-assistant` in `${XDG_DATA_HOME:-$HOME/.local/share}/zsh/site-functions`. Add the following to `~/.zshrc` before its existing `compinit` invocation (or add both lines if you do not already initialize completion):

```zsh
fpath=("${XDG_DATA_HOME:-$HOME/.local/share}/zsh/site-functions" $fpath)
autoload -Uz compinit && compinit
```

Debian packages install the completion in `/usr/share/zsh/vendor-completions`, normally already on `fpath`. Restart Zsh after installation. If an existing completion cache does not discover it, remove that cache or run `compinit -D` in the current shell.

The installer does not change shell configuration or require Zsh to be installed. Completion uses static command templates and native Zsh option, choice and file/directory completion; it does not start the assistant, read its account credentials or call external services. For music requests, complete a quoted request prefix and then add any required title, artist, playlist or other argument yourself.

## Installation

### Debian package (versioned releases)

Download the `.deb` and `SHA256SUMS` for the same version from the repository's [Releases](https://github.com/gpkvt/ytmusic-assistant/releases) page. Check the package hash against the published checksum. For the initial 0.1.0 release, from the download directory:

```bash
sha256sum ytmusic-assistant_0.1.0_all.deb
grep 'ytmusic-assistant_0.1.0_all.deb' SHA256SUMS
sudo apt install ./ytmusic-assistant_0.1.0_all.deb
```

Prepare or update your per-user Python dependencies, JavaScript runtime and local AI model as your normal user:

```bash
ytmusic-assistant-setup
/usr/bin/ytmusic-assistant --version
```

The setup command accepts the installer options, including `--model small`, `--skip-browser-setup` and `--dry-run`; it always skips APT and leaves application files and launchers under package-manager control. The package requires Python 3.11+ and the listed system dependencies. It does not bundle a model, llama.cpp binaries, Python wheels or an installed JavaScript runtime. First-time setup may need internet access and compilation. Configuration, models and the per-user runtime are shared with the existing source installation. If `~/.local/bin/ytmusic-assistant` shadows the Debian launcher, use `/usr/bin/ytmusic-assistant` explicitly; no existing launcher is overwritten.

### Source tarball

Download the matching release archive and checksums, verify the archive's hash, then extract and run the existing installer:

```bash
sha256sum ytmusic-assistant-0.1.0.tar.gz
grep 'ytmusic-assistant-0.1.0.tar.gz' SHA256SUMS
tar -xzf ytmusic-assistant-0.1.0.tar.gz
cd ytmusic-assistant-0.1.0
bash install.sh
```

Compare both checksum outputs before installing or extracting. Replace the sample version with the actual release version. The tarball contains tracked project sources, including the MkDocs sources; it is not an offline dependency bundle.

### Automated installation (recommended)

From a complete repository checkout, run as your normal user:

```bash
bash install.sh
```

The installer targets APT-based Linux distributions with Python 3.11 or newer (for example Debian 12+, Ubuntu 24.04+ and corresponding Pop!_OS releases). It uses sudo only for system packages, installs or upgrades Python requirements in the existing virtual environment, checks FFmpeg and ffprobe, reuses a compatible Node.js/Deno runtime or downloads Node.js 22 into the application directory, and reuses a compatible llama.cpp installation or builds the pinned v1.1.1 release for CPU inference. A local compatibility wrapper supports separate llama-cli and llama-server binaries. Automatic Node.js downloads support x86-64 and ARM64; other architectures need an existing supported JavaScript runtime.

The installer downloads one official Qwen2.5 Instruct GGUF model when no model is configured. The default is the 3B Q4_K_M model (2.1 GB); the 1.5B Q4_K_M model (1.12 GB) is available for lower-memory machines. Downloaded models are verified against the publisher's SHA-256 digest; Node.js archives are checked against the official release checksum manifest. Existing configured models are reused, with a GGUF header check. Allow additional disk space for the Python environment, system packages and a possible llama.cpp source build, as well as RAM for model inference and compilation. GPU-specific builds are not installed automatically; existing compatible GPU-enabled llama.cpp installations can be reused.

#### Preview without installing packages, downloading or writing files

```bash
bash install.sh --dry-run
```

#### Smaller model

```bash
bash install.sh --model small
```

#### Reuse an existing model (explicitly select a different model if configured)

```bash
bash install.sh --model /absolute/path/to/model.gguf
```

#### Use existing system packages, on APT or other Linux distributions

```bash
bash install.sh --skip-system
```

#### Use a different installed Python or limit compilation parallelism

```bash
PYTHON=python3.12 BUILD_JOBS=2 bash install.sh
```

When using a custom Python executable, its virtual-environment support must already be installed. If the existing configured model is missing or invalid, use --model to select a replacement. Re-running the installer preserves authentication, configuration, cached knowledge and downloaded music; it updates the application and Python dependencies. It does not modify shell startup files. Add ~/.local/bin to your PATH if necessary.

The installer performs dependency, syntax and CLI help checks and discovers current-user browser profiles for Chrome, Chromium, Firefox, Vivaldi and Mullvad Browser. When no `browser.json` exists and the installer is interactive, it offers to import YouTube Music request headers using ytmusicapi with hidden input. Existing authentication is preserved. Discovery checks cookie-store file presence only; it does not read or decrypt cookies, select an account automatically or log in to a service. See the authentication section below. Spotify app setup and MusicBrainz contact configuration are optional.

#### Discover browser profiles without installing anything

```bash
bash install.sh --find-browsers
```

#### Skip discovery and the authentication prompt

```bash
bash install.sh --skip-browser-setup
```

Discovery checks standard current-user locations (including supported Snap, Flatpak and common portable Mullvad Browser layouts). Custom locations and private browsing sessions may not have a discoverable store. A discovered store does not establish that the account is signed in to YouTube Music.

For GNU Make users, the corresponding commands are:

```bash
make install-dry-run
make install
```

#### Or explicitly select a smaller model

```bash
make install MODEL=small
```

### Manual installation

The steps below remain available if you prefer to set up components manually.

### 1. Install system dependencies

On Debian, Ubuntu and Pop!_OS:

```bash
sudo apt update
sudo apt install python3 python3-venv ffmpeg nodejs
```

Install llama.cpp using your distribution's package manager, if available.

The assistant expects the following commands to work:

```bash
llama server --help
llama cli --help
```

Some distributions instead provide `llama-server` and `llama-cli` as separate executables. The built-in launcher currently expects the combined `llama` executable; use an already running compatible local server or adapt the launcher if your installation differs.

Install Node.js 22 or newer, or Deno 2.3 or newer, as required by the current downloader. The distribution's nodejs package may be too old; use the automated installer above or install a supported runtime separately.

Check the available runtime:

```bash
node --version
```

Alternatively:

```bash
nodejs --version
```

### 2. Create the application directories

```bash
mkdir -p ~/.local/share/ytmusic-assistant
mkdir -p ~/.local/bin
mkdir -p ~/.config/ytmusic-assistant

chmod 700 ~/.config/ytmusic-assistant
```

### 3. Create the Python virtual environment

```bash
python3 -m venv ~/.local/share/ytmusic-assistant/venv
```

Install the Python dependencies from the repository root:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install -r requirements.txt
```

The virtual environment keeps application dependencies separate from system Python packages.

No root privileges are required for Python dependency installation.

### 4. Install the application files

From the directory containing the application source:

```bash
install -m 755 ytmusic-assistant \
    ~/.local/share/ytmusic-assistant/ytmusic-assistant

install -m 644 ytmusic_download.py \
    ~/.local/share/ytmusic-assistant/ytmusic_download.py
install -m 644 VERSION ~/.local/share/ytmusic-assistant/VERSION
install -m 644 PR_NUMBER ~/.local/share/ytmusic-assistant/PR_NUMBER
```

Install any additional Python modules supplied with the application into the same directory.

### 5. Create the launcher

```bash
cat > ~/.local/bin/ytmusic-assistant <<'EOF'
#!/bin/sh

export PATH="$HOME/.local/share/ytmusic-assistant/bin:$HOME/.local/bin:$PATH"
exec "$HOME/.local/share/ytmusic-assistant/venv/bin/python" \
    "$HOME/.local/share/ytmusic-assistant/ytmusic-assistant" "$@"
EOF

chmod 755 ~/.local/bin/ytmusic-assistant
```

Ensure `~/.local/bin` is included in your PATH.

For Zsh:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

For Bash:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Verify the installation:

```bash
ytmusic-assistant --help
```

## Local language model setup

The assistant uses a local GGUF language model through llama.cpp. The automated installer supplies a model and a compatible launcher when necessary; manual setup is only needed if you want to configure your own model or backend.

Natural-language processing runs locally. Internet access is still required for YouTube Music, downloads and optional MusicBrainz lookups.

### Recommended models

| Model | Approximate GGUF size | Use case |
|-------|----------------------|----------|
| Qwen2.5 1.5B Instruct Q4_K_M | 1.1 GB | Fast, lightweight |
| Qwen2.5 3B Instruct Q4_K_M | 2 GB | Better instruction following |
| Qwen3.5 4B Q4_K_M | 3 GB | More complex music requests |
| Qwen2.5 7B Instruct Q4_K_M | 4.7 GB | Improved reasoning |

Actual model sizes and runtime memory requirements depend on the GGUF file, context length and inference settings.

Smaller models are suitable for basic requests. Larger models generally handle complex playlist requests, structured output and musical classifications more reliably.

### Obtain a GGUF model

GGUF models are available from Hugging Face:

- https://huggingface.co/Qwen
- https://huggingface.co/models?search=Qwen%20GGUF

llama.cpp:

- https://github.com/ggml-org/llama.cpp

Download a compatible GGUF model from a trusted publisher.

A dedicated model directory can be created with:

```bash
mkdir -p ~/.local/share/ytmusic-assistant/models
```

Models do not need to be stored in this directory.

Existing GGUF models used by other local applications can be reused without creating another copy.

### Configure the model

Store the absolute path to the model in:

```text
~/.config/ytmusic-assistant/model-path
```

Example:

```bash
printf '%s\n' \
    "$HOME/.local/share/ytmusic-assistant/models/Qwen3.5-4B-Q4_K_M.gguf" \
    > ~/.config/ytmusic-assistant/model-path
```

To reuse an existing model:

```bash
printf '%s\n' \
    "$HOME/.local/share/pyinfra-manager/models/qwen2.5-1.5b-instruct-q4_k_m.gguf" \
    > ~/.config/ytmusic-assistant/model-path
```

Verify that the configured file exists:

```bash
test -r "$(cat ~/.config/ytmusic-assistant/model-path)" \
    && echo "Model available"
```

### Test llama.cpp

Test the model independently. Include the installer-managed binary directory on PATH when testing outside the assistant launcher:

```bash
export PATH="$HOME/.local/share/ytmusic-assistant/bin:$HOME/.local/bin:$PATH"
llama cli \
    -m "$(cat ~/.config/ytmusic-assistant/model-path)" \
    -p "Return the names of three rock bands." \
    -n 100
```

The assistant automatically starts its local model backend when required.

A permanently running inference server is not necessary.

### Select the backend

The default backend is `auto`. It starts a local server when needed, or can reuse a healthy configured local endpoint. An automatically started server is stopped when the assistant exits.

```bash
ytmusic-assistant --backend auto
```

Use `server` to connect to an already running llama.cpp server (this mode does not start one):

```bash
ytmusic-assistant --backend server --server http://127.0.0.1:8080
```

The endpoint must be a local HTTP address (`localhost`, `127.0.0.1` or `::1`). The CLI backend can be used as an alternative:

```bash
ytmusic-assistant --backend cli
```

An alternative model can be selected for an individual invocation:

```bash
ytmusic-assistant \
    --model /path/to/another-model.gguf \
    "Create a playlist with alternative rock"
```

Use `ytmusic-assistant --help` to verify which backend and model options are supported by the installed version.

If no model path is supplied or saved, the assistant searches the home directory, standard model directories and `HF_HOME` (if set) for GGUF files, preferring Qwen and smaller files. It may prompt for a model in interactive terminals. Set `YTMUSIC_MODEL` or `--model PATH` to avoid discovery. The default model timeout is 180 seconds; use `--timeout SECONDS` if needed.

## YouTube Music authentication

The assistant uses authenticated browser request headers through ytmusicapi.

It does not require your Google password, a Google Cloud project or a manually created API key.

### 1. Open YouTube Music

Visit:

https://music.youtube.com/

Sign in to the Google account whose music library you want to manage.

### 2. Open browser developer tools

In Firefox, Mullvad Browser or Chromium:

1. Press `F12`.
2. Open the **Network** tab.
3. Reload YouTube Music.
4. Open your library or an existing playlist.
5. Find an authenticated request to `youtubei/v1/browse` or another authenticated YouTube Music API endpoint.

The request should be sent to `music.youtube.com`.

### 3. Copy the request headers

In Firefox or Mullvad Browser:

1. Select the authenticated network request.
2. Open the **Headers** tab.
3. Find **Request Headers**.
4. Enable the **Raw** view.
5. Copy the request headers.

In Chromium-based browsers, use the request's Headers panel and copy the raw request headers where available.

Depending on the browser and session, the headers may include:

```text
Cookie: ...
Authorization: ...
X-Goog-AuthUser: ...
User-Agent: ...
```

Copy the actual authenticated request headers, not these placeholder values.

Response headers are not suitable for authentication.

### 4. Import the browser session

Run:

```bash
cd ~/.config/ytmusic-assistant

~/.local/share/ytmusic-assistant/venv/bin/ytmusicapi browser
```

Paste the copied request headers when prompted.

Finish the input using `Ctrl+D`.

The resulting authentication file should be:

```text
~/.config/ytmusic-assistant/browser.json
```

Restrict its permissions:

```bash
chmod 600 ~/.config/ytmusic-assistant/browser.json
```

### 5. Test authentication

```bash
~/.local/share/ytmusic-assistant/venv/bin/python - <<'PY'
from pathlib import Path
from ytmusicapi import YTMusic

auth = Path.home() / ".config/ytmusic-assistant/browser.json"
yt = YTMusic(str(auth))

playlists = yt.get_library_playlists(limit=5)

print("Authentication successful")

for playlist in playlists:
    print("-", playlist.get("title", "Unknown playlist"))
PY
```

If authentication fails, obtain fresh request headers from the browser and repeat the import.

### Download authentication

Audio downloads normally use an unauthenticated yt-dlp connection first.

If authentication is required, the assistant can reuse cookies from `browser.json` for an authenticated retry.

Temporary cookie files are created with restricted permissions and cleaned up on normal process exit.

The downloader reads `browser.json` from the application configuration directory even if `--auth` points to a different file for playlist operations.

There is no need to maintain a separate permanent Netscape-format cookie file.

### Private browsing and Mullvad Browser

Browser-cookie extraction may not work with private browsing sessions because cookies may not be stored in the browser's persistent cookie database.

Importing authenticated request headers directly through ytmusicapi avoids this problem.

A browser session must nevertheless contain valid authentication cookies.

### Authentication security

Treat `browser.json` like a password.

It can contain credentials that grant access to your authenticated Google session.

- Never commit it to Git.
- Never publish it in bug reports.
- Never share its contents in screenshots.
- Restrict access to your user account.
- Do not copy it to untrusted systems.
- Refresh the imported session when authentication expires.

To revoke access, review the corresponding Google account session and remove the local authentication file.

## Updating the application

For a Debian installation, install the newer `.deb` using APT, then run `ytmusic-assistant-setup` as your normal user to refresh runtime dependencies if needed. For a source tarball, extract the new archive and run `bash install.sh --skip-system` from it. Neither method removes existing authentication, models or music.

From an existing checkout, review local changes, pull updates and rerun the installer:

```bash
git pull --ff-only
make update
```

Without GNU Make, run `bash install.sh --skip-system` instead. For system dependency changes, use `make install` or `bash install.sh`.

For a manual application-only update:

```bash
git pull --ff-only
install -m 755 ytmusic-assistant ~/.local/share/ytmusic-assistant/ytmusic-assistant
install -m 644 ytmusic_download.py ~/.local/share/ytmusic-assistant/ytmusic_download.py
install -m 644 VERSION ~/.local/share/ytmusic-assistant/VERSION
install -m 644 PR_NUMBER ~/.local/share/ytmusic-assistant/PR_NUMBER
~/.local/share/ytmusic-assistant/venv/bin/python -m pip install -r requirements.txt
ytmusic-assistant --help
```

This leaves the existing configuration and downloaded music in place. See [CHANGELOG.md](https://github.com/gpkvt/ytmusic-assistant/blob/main/CHANGELOG.md) for recorded changes.

## Uninstallation

For a Debian installation, remove the package with `sudo apt remove ytmusic-assistant`. Package removal does not delete your personal runtime, configuration or music. The following commands apply to a source installation or optional manual cleanup of per-user files.

Remove the application launcher:

```bash
rm -f ~/.local/bin/ytmusic-assistant
```

Remove the application directory, including its Python virtual environment:

```bash
rm -rf ~/.local/share/ytmusic-assistant
```

This also removes models, locally installed runtimes and llama.cpp source/build files stored inside that directory. Models located elsewhere are not removed.

To additionally remove authentication, cached musical knowledge and application configuration:

```bash
rm -rf ~/.config/ytmusic-assistant
```

The music library under `~/Music/` is not removed by these commands.
