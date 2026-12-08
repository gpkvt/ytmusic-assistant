# YouTube Music Assistant

A local, AI-powered command-line assistant for YouTube Music.

Manage playlists, discover music, organize your music collection, download albums and complete discographies, import playlists and enrich audio metadata using natural-language commands.

The assistant uses a locally hosted language model through llama.cpp. No cloud AI service, AI subscription or AI API key is required. Playlist imports from local files, including Spotify Account data (GDPR exports), do not require AI inference.

## Quick start

From a complete repository checkout on Linux, run as your normal user:

```bash
bash install.sh
```

With GNU Make available, `make install` is equivalent. The installer sets up dependencies, llama.cpp and a compatible GGUF model, reusing existing components where possible. See [Installation](#installation) for model selection and supported platforms.

Complete [YouTube Music authentication](#youtube-music-authentication), then try:

```bash
ytmusic-assistant --help
ytmusic-assistant "List my playlists"
ytmusic-assistant --dry-run "Download album Showbiz by Muse"
```

**Migrating from Spotify without Premium?** Request your Account data ZIP and use the [local Spotify export importer](#import-spotify-account-data-no-premium-or-spotify-oauth-required). Listing the export works offline; importing matches tracks against YouTube Music and merges into existing uniquely named editable playlists. Live Spotify API access is optional and subject to Spotify's Premium and app-access requirements.

To update an existing installation, run `git pull --ff-only` followed by `make update` (or `bash install.sh --skip-system`). For local development validation, use `make check`.

## Documentation

- [Installation](#installation), [local AI models](#local-language-model-setup) and [authentication](#youtube-music-authentication)
- [Command-line options](#command-line-options), [complete command and option examples](#complete-command-and-option-examples) and [playlist management](#playlist-management)
- [Spotify Account data imports](#import-spotify-account-data-no-premium-or-spotify-oauth-required) and [direct Spotify setup](#spotify-setup)
- [Audio downloads](#audio-downloads), [metadata](#metadata-management) and [configuration](#configuration-files)
- [Troubleshooting](#troubleshooting), [Makefile shortcuts](#makefile-shortcuts) and [development validation](#development-and-validation)

## Features

### Music and playlist management

- Natural-language commands.
- Create, modify and populate YouTube Music playlists.
- List all playlists in the authenticated library without starting local AI.
- Migrate the latest or a named local M3U/M3U8 playlist into its own folder, preserving shared audio and rewriting relative paths.
- Create unlisted playlists by default; private-source Spotify imports create private destinations unless merging into an existing private or unlisted playlist.
- Discover music based on personal preferences.
- Prefer liked songs when building playlists.
- Find similar artists and songs.
- Create genre-, theme- and decade-based playlists.
- Import M3U, M3U8 and CSV playlists, or authorized Spotify playlists by URL, URI or exact library name.
- Import Spotify Account data from ZIP archives, extracted directories or playlist JSON without Spotify Premium or OAuth.
- List exported playlists offline, import one or all, and preserve intentional repeated tracks in Account data imports.
- Merge imports into uniquely named editable playlists without overwriting tracks, renaming or changing visibility.
- Curate playlists using liked songs and catalogue results.
- Interpret musical eras using local AI and cache catalogue release years.
- Preview changes before applying them.

### Downloads

- Download individual songs, albums and playlists.
- Download complete artist discographies.
- Interactively select multiple albums from an artist's catalogue.
- Select a requested number of releases by year or local AI ranking (e.g. most successful albums).
- Include singles, EPs and different album editions.
- Up to eight simultaneous downloads.
- Prefer native M4A audio when requested.
- Optional MP3 conversion.
- Resume interrupted downloads.
- Validate existing audio files.
- Recover corrupted and incomplete downloads.
- Detect recording-duration discrepancies.
- Attempt to locate matching album recordings.
- Preserve intact audio when a replacement is unavailable.
- Authenticate age-restricted downloads when necessary.
- Automatically update yt-dlp within the application's virtual environment.
- Compact progress by default, with optional full downloader output.
- End-of-run download summary with unique-file counts, partial data, retries, recovery, unavailable entries and compact failure reasons.
- Local retry files for incomplete runs, preserving affected catalogue targets and download settings.

### Music library management

- Organize files by artist and album.
- Preserve different recordings and album editions.
- Generate album and playlist M3U files.
- Optionally download playlists into dedicated directories.
- Correct malformed Unicode filenames.
- Enrich embedded audio metadata.
- Look up genres through MusicBrainz.
- Fall back to local AI-based genre classification.
- Cache genre and release-year information to avoid redundant lookups.
- No persistent download inventory.
- No cross-album download deduplication.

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

## Installation

### Automated installation (recommended)

From a complete repository checkout, run as your normal user:

```bash
bash install.sh
```

The installer targets APT-based Linux distributions with Python 3.11 or newer (for example Debian 12+, Ubuntu 24.04+ and corresponding Pop!_OS releases). It uses sudo only for system packages, installs or upgrades Python requirements in the existing virtual environment, checks FFmpeg and ffprobe, reuses a compatible Node.js/Deno runtime or downloads Node.js 22 into the application directory, and reuses a compatible llama.cpp installation or builds the pinned v1.1.1 release for CPU inference. A local compatibility wrapper supports separate llama-cli and llama-server binaries. Automatic Node.js downloads support x86-64 and ARM64; other architectures need an existing supported JavaScript runtime.

The installer downloads one official Qwen2.5 Instruct GGUF model when no model is configured. The default is the 3B Q4_K_M model (2.1 GB); the 1.5B Q4_K_M model (1.12 GB) is available for lower-memory machines. Downloaded models are verified against the publisher's SHA-256 digest; Node.js archives are checked against the official release checksum manifest. Existing configured models are reused, with a GGUF header check. Allow additional disk space for the Python environment, system packages and a possible llama.cpp source build, as well as RAM for model inference and compilation. GPU-specific builds are not installed automatically; existing compatible GPU-enabled llama.cpp installations can be reused.

```bash
# Preview without installing packages, downloading or writing files
bash install.sh --dry-run

# Smaller model
bash install.sh --model small

# Reuse an existing model (explicitly select a different model if configured)
bash install.sh --model /absolute/path/to/model.gguf

# Use existing system packages, on APT or other Linux distributions
bash install.sh --skip-system

# Use a different installed Python or limit compilation parallelism
PYTHON=python3.12 BUILD_JOBS=2 bash install.sh
```

When using a custom Python executable, its virtual-environment support must already be installed. If the existing configured model is missing or invalid, use --model to select a replacement. Re-running the installer preserves authentication, configuration, cached knowledge and downloaded music; it updates the application and Python dependencies. It does not modify shell startup files. Add ~/.local/bin to your PATH if necessary.

The installer performs dependency, syntax and CLI help checks and discovers current-user browser profiles for Chrome, Chromium, Firefox, Vivaldi and Mullvad Browser. When no `browser.json` exists and the installer is interactive, it offers to import YouTube Music request headers using ytmusicapi with hidden input. Existing authentication is preserved. Discovery checks cookie-store file presence only; it does not read or decrypt cookies, select an account automatically or log in to a service. See the authentication section below. Spotify app setup and MusicBrainz contact configuration are optional.

```bash
# Discover browser profiles without installing anything
bash install.sh --find-browsers

# Skip discovery and the authentication prompt
bash install.sh --skip-browser-setup
```

Discovery checks standard current-user locations (including supported Snap, Flatpak and common portable Mullvad Browser layouts). Custom locations and private browsing sessions may not have a discoverable store. A discovered store does not establish that the account is signed in to YouTube Music.

For GNU Make users, the corresponding commands are:

```bash
make install-dry-run
make install
# Or explicitly select a smaller model:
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

## Usage

Run the assistant with a natural-language request:

```bash
ytmusic-assistant "Create a playlist with 80s rock music"
```

Start interactive mode:

```bash
ytmusic-assistant
```

Display available command-line options:

```bash
ytmusic-assistant --help
```

Use quotation marks around requests containing spaces or shell-special characters.

## Command-line options

| Option | Description |
|--------|-------------|
| `-h`, `--help` | Display available options |
| `--dry-run` | Preview planned actions |
| `--refresh-genres` | Reclassify genre tags recursively under `~/Music/`, without downloads or other tag edits |
| `--hardlink-identical`, `--hardlink` | Explicitly hardlink byte-identical local files under `~/Music/` |
| `--yes` | Accept supported confirmation prompts, including local migrations |
| `--model PATH` | Select a GGUF model for local inference; defaults to `YTMUSIC_MODEL`, saved `model-path` or discovery. With an existing server, the value is its model identifier |
| `--backend {auto,server,cli}` | `auto`: launch a local server as needed (default); `server`: use an existing local server; `cli`: run llama CLI per request |
| `--server URL` | Local HTTP inference endpoint (`YTMUSIC_LLAMA_SERVER` or `http://127.0.0.1:8080`) |
| `--auth PATH` | YouTube Music request-header JSON for API access; defaults to `browser.json` under `$XDG_CONFIG_HOME/ytmusic-assistant` or `~/.config/ytmusic-assistant`; restrict permissions with `chmod 600` |
| `--timeout SECONDS` | Local AI startup and per-request timeout in seconds (default: 180) |
| `--select-albums` | Interactively select artist releases or competing album-completion candidates |
| `--complete-albums N` | Download verified albums with at least N distinct matching local songs |
| `--prefer-m4a` | Prefer native M4A over other audio formats |
| `--convert-mp3` | Create MP3 versions of downloaded audio |
| `--overwrite-tags` | Refresh existing supported metadata |
| `--playlist-directory` | Store playlist tracks in a dedicated directory |
| `--verbose-downloads` | Show complete yt-dlp output and active worker start/end messages |

Compatible options can be combined. The three maintenance flags (`--refresh-genres`, `--hardlink-identical`/`--hardlink`, `--complete-albums`) are mutually exclusive.

The installed application's `--help` output is authoritative if options differ between versions.

## Complete command and option examples

All examples are for Linux. Commands are shown individually, not as a script to execute in full. Replace sample playlist names, local paths, model identifiers and uppercase URL identifiers with your own values. Preview operations with `--dry-run` before applying them. Catalogue operations require configured YouTube Music authentication; direct Spotify imports also require authorized Spotify API access. Natural-language examples cover supported operation families, not every possible phrasing. Local AI interpretation, search results and ranking may vary.

### Every command-line option

| Option | Example |
|---|---|
| `-h` | `ytmusic-assistant -h` |
| `--help` | `ytmusic-assistant --help` |
| `--dry-run` | `ytmusic-assistant --dry-run 'Download album Showbiz by Muse'` |
| `--yes` | `ytmusic-assistant --yes 'Download album Showbiz by Muse'` |
| `--backend auto` | `ytmusic-assistant --backend auto --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--backend server` | `ytmusic-assistant --backend server --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--backend cli` | `ytmusic-assistant --backend cli --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--server URL` | `ytmusic-assistant --backend server --server http://127.0.0.1:8080 --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--model PATH` (local GGUF) | `ytmusic-assistant --model "$HOME/models/model.gguf" --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--model NAME` (existing server) | `ytmusic-assistant --backend server --model 'MODEL_IDENTIFIER' --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--auth PATH` | `ytmusic-assistant --auth "$HOME/.config/ytmusic-assistant/browser.json" 'List all playlists'` |
| `--timeout SECONDS` | `ytmusic-assistant --timeout 300 --dry-run 'Create a Top 20 Indie Rock playlist'` |
| `--playlist-directory` | `ytmusic-assistant --playlist-directory --dry-run 'Download my Indie playlist'` |
| `--overwrite-tags` | `ytmusic-assistant --overwrite-tags --dry-run 'Download album Showbiz by Muse'` |
| `--convert-mp3` | `ytmusic-assistant --convert-mp3 --dry-run 'Download album Showbiz by Muse'` |
| `--prefer-m4a` | `ytmusic-assistant --prefer-m4a --dry-run 'Download album Showbiz by Muse'` |
| `--select-albums` | `ytmusic-assistant --select-albums --dry-run 'Download all albums by Muse'` |
| `--verbose-downloads` | `ytmusic-assistant --verbose-downloads 'Download album Showbiz by Muse'` |
| `--refresh-genres` | `ytmusic-assistant --refresh-genres --dry-run` |
| `--hardlink-identical` | `ytmusic-assistant --hardlink-identical --dry-run` |
| `--hardlink` | `ytmusic-assistant --hardlink --dry-run` |
| `--complete-albums N` | `ytmusic-assistant --complete-albums 3 --dry-run` |

`--refresh-genres`, `--hardlink-identical` (including `--hardlink`) and `--complete-albums` are mutually exclusive. Maintenance flags do not need a positional music request. `--yes` skips supported confirmations, not ambiguity or safety checks. Explicit album selection can still prompt. Model/server options matter only when a command actually uses local AI. The server backend requires an already running local inference server. Examples containing `--dry-run` do not download audio or apply playlist/library changes.

### Interactive mode

```bash
ytmusic-assistant
```

At the `ytmusic>` prompt, enter music requests without shell quoting around the whole request:

```text
List all playlists
Download album Showbiz by Muse
Refresh genres
Hardlink all identical files
Download albums with at least 3 local songs
exit
```

`quit` and Ctrl+D also exit the interactive session. Interactive mode requires YouTube Music authentication at startup; use standalone maintenance commands or standalone export listing for operations that do not require authentication.

### Playlist creation, discovery and additions

```bash
# List the authenticated library; these are equivalent
ytmusic-assistant 'List all playlists'
ytmusic-assistant 'Show my playlists'
ytmusic-assistant 'Display all YouTube Music playlists'

# Create a named, themed playlist (default 20 songs)
ytmusic-assistant --dry-run 'Create an Indie Rock playlist'
# Explicit count with the deterministic Top N creation syntax
ytmusic-assistant --dry-run 'Create a Top 25 Alternative Rock playlist'
# AI-interpreted free-form creation and release-era requests
ytmusic-assistant --dry-run 'Create a playlist with 25 alternative rock songs'
ytmusic-assistant --dry-run 'Create a playlist with rock songs released only between 1980 and 1989'

# Create using liked songs as a starting point
ytmusic-assistant --dry-run 'Create a Top 50 Rock playlist based on my liked songs'
# Restrict the source to liked songs
ytmusic-assistant --dry-run 'Create an 80s playlist using only my liked songs'
# Enrich an existing playlist from liked songs (AI-interpreted)
ytmusic-assistant --dry-run 'Add 10 indie rock songs from my liked songs to my Indie playlist'

# Ordinary artist additions
ytmusic-assistant --dry-run 'Add up to 25 songs by First Aid Kit to my Indie playlist'
# Exact named songs, using the quoted command grammar
ytmusic-assistant --dry-run 'Add 2 songs by "Muse" including "Sunburn" and "Muscle Museum" to my "Indie" playlist'
# Include named songs and fill remaining slots with other suitable tracks
ytmusic-assistant --dry-run 'Add 5 songs by "Muse" like "Sunburn" and "Muscle Museum" to my "Indie" playlist'
# Match the existing playlist's style
ytmusic-assistant --dry-run 'Add 10 songs that match my Indie playlist'
ytmusic-assistant --dry-run 'Add songs similar to First Aid Kit to my Indie playlist'
# Recommendations only: no playlist modification
ytmusic-assistant 'Recommend 5 songs for my Indie playlist'
```

Remove, delete and replacement requests are not supported. New playlist creation, additions and imports are previewed before confirmation unless `--yes` is used. Ordinary addition/recommendation counts are 1–30; themed creation and liked-song append plans support 1–100.

### Playlist imports and conversions

```bash
# Local playlists (use real file paths)
ytmusic-assistant --dry-run 'Import "~/Music/Playlists/My Mix.m3u" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import "~/Music/Playlists/My Mix.m3u8" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import "~/Downloads/tracks.csv" as "Imported CSV"'
# Convert is an alias; to/into are alternatives to as
ytmusic-assistant --dry-run 'Convert local playlist "~/Music/Playlists/My Mix.m3u" to "Imported Mix"'
# Omit a destination to use the source's default title
ytmusic-assistant --dry-run 'Import "~/Downloads/tracks.csv"'

# Live Spotify by URL, URI, or exact quoted library name
ytmusic-assistant --dry-run 'Import Spotify playlist https://open.spotify.com/playlist/PLAYLIST_ID'
ytmusic-assistant --dry-run 'Import Spotify playlist spotify:playlist:PLAYLIST_ID'
ytmusic-assistant --dry-run 'Import Spotify playlist "My Mix" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import private Spotify playlist "My Mix"'
ytmusic-assistant --dry-run 'Import private Spotify playlist https://open.spotify.com/playlist/PLAYLIST_ID'

# Offline Spotify Account data listing: ZIP, extracted directory, JSON
ytmusic-assistant 'List playlists from "~/Downloads/spotify.zip"'
ytmusic-assistant 'List playlists from "~/Downloads/Spotify Account Data"'
ytmusic-assistant 'List playlists from "~/Downloads/Playlist1.json"'
# Import one, optionally specifying a destination
ytmusic-assistant --dry-run 'Import "My Mix" from "~/Downloads/spotify.zip"'
ytmusic-assistant --dry-run 'Import "My Mix" from "~/Downloads/spotify.zip" as "Imported Mix"'
# Import all playlists
ytmusic-assistant --dry-run 'Import all playlists from "~/Downloads/spotify.zip"'
```

Remove `--dry-run` to apply the verified import after confirmation. Imports merge into uniquely named editable destinations; the existing visibility and privacy rules still apply. See [Import playlists](#import-playlists) for setup and supported source formats.

### Audio downloads and album discovery

```bash
# One song, one album, multiple explicitly named albums (AI-interpreted)
ytmusic-assistant --dry-run 'Download song Sunburn by Muse'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse'
ytmusic-assistant --dry-run 'Download albums Showbiz and Absolution by Muse'

# All albums, all releases, or a full discography including singles/EPs
ytmusic-assistant --dry-run 'Download all albums by Muse'
ytmusic-assistant --dry-run 'Download all albums by Muse including singles and EPs'
ytmusic-assistant --dry-run 'Download all releases by Muse'
ytmusic-assistant --dry-run 'Download the complete discography of Muse'
ytmusic-assistant --dry-run 'Download artist Muse'

# Ranked release selection
ytmusic-assistant --dry-run 'Download the 3 most successful albums by Muse'
ytmusic-assistant --dry-run 'Download the 3 most representative albums by Muse'
ytmusic-assistant --dry-run 'Download the 2 latest albums by Muse'
ytmusic-assistant --dry-run 'Download the 2 oldest albums by Muse'
# Choose from the discovered releases, or from the ranked shortlist
ytmusic-assistant --select-albums --dry-run 'Download all albums by Muse'
ytmusic-assistant --select-albums --dry-run 'Download the 5 most successful albums by Muse'

# Personal or public playlist by title; liked songs have a dedicated shortcut
ytmusic-assistant --dry-run 'Download my Indie playlist'
ytmusic-assistant --dry-run 'Download playlist Alternative Rock'
ytmusic-assistant --dry-run 'Download all my liked songs'
ytmusic-assistant --playlist-directory --dry-run 'Download my Indie playlist'

# Direct song links, short links, album browse links and playlist links
ytmusic-assistant --dry-run 'Download https://music.youtube.com/watch?v=VIDEO_ID'
ytmusic-assistant --dry-run 'Download https://youtu.be/VIDEO_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/browse/MPREb_ALBUM_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/playlist?list=OLAK5uy_ALBUM_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/playlist?list=PLAYLIST_ID'
# Multiple explicit links in a single request
ytmusic-assistant --dry-run 'Download https://youtu.be/VIDEO_ID_1 and https://youtu.be/VIDEO_ID_2'

# Retry only unfinished tracks from a saved retry recipe
ytmusic-assistant --dry-run 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
ytmusic-assistant 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
```

`VIDEO_ID` placeholders must be replaced with actual 11-character video IDs. Album and playlist identifiers likewise must come from real catalogue URLs. The local model estimates commercial success for ranked selections; it does not verify sales/chart figures. Retry files restore their saved download format and layout flags. Use the actual retry filename printed after an incomplete run.

### Audio format and metadata combinations

```bash
# Explicit command suffixes override the configured default format
ytmusic-assistant --dry-run 'Download album Showbiz by Muse as original'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse as mp3'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse in m4a'
# Prefer native M4A, or convert to MP3 after downloading
ytmusic-assistant --prefer-m4a --dry-run 'Download album Showbiz by Muse'
ytmusic-assistant --convert-mp3 --dry-run 'Download album Showbiz by Muse'
# Refresh supported tags on existing files during download processing
ytmusic-assistant --overwrite-tags 'Download album Showbiz by Muse'
# Combine compatible download options
ytmusic-assistant --playlist-directory --prefer-m4a --verbose-downloads --dry-run 'Download my Indie playlist'
```

`--convert-mp3` takes precedence over a command format suffix; `--prefer-m4a` is a preference, not a guarantee of native M4A availability. Tag refresh during download processing is broader than the genre-only maintenance command.

### Local music-library maintenance

```bash
# Complete every qualifying album (threshold = distinct matching songs)
ytmusic-assistant --complete-albums 3 --dry-run
ytmusic-assistant --complete-albums 3 --select-albums
ytmusic-assistant --complete-albums 3
ytmusic-assistant --dry-run 'Download every album that has at least 3 songs in ~/Music'

# Migrate a central playlist, either latest or named
ytmusic-assistant --dry-run 'Migrate latest playlist'
ytmusic-assistant --dry-run 'Migrate playlist "My Mix"'
ytmusic-assistant --dry-run 'Migrate "My Mix" playlist'
ytmusic-assistant 'Migrate playlist "My Mix.m3u8"'

# Reclassify genres without deliberately changing other tags
ytmusic-assistant --refresh-genres --dry-run
ytmusic-assistant --refresh-genres
ytmusic-assistant --dry-run 'Refresh genres'
ytmusic-assistant --dry-run 'Overhaul all genres in my library'

# Deduplicate byte-identical complete regular files using hardlinks
ytmusic-assistant --hardlink-identical --dry-run
ytmusic-assistant --hardlink
ytmusic-assistant --dry-run 'Hardlink all identical files in ~/Music'
```

Run genre maintenance before hardlinking: the genre refresher skips multiply linked files. Review each plan separately; avoid concurrent library edits. Album completion requires catalogue authentication, while migration, hardlinking and genre-only refresh work without YouTube Music authentication when invoked directly. Genre inference may use the local model and optional MusicBrainz lookups.

### Installer options

From the repository root:

```bash
bash install.sh -h
bash install.sh --help
bash install.sh
bash install.sh --dry-run
bash install.sh --model small
bash install.sh --model balanced
bash install.sh --model "$HOME/models/model.gguf"
bash install.sh --skip-system
bash install.sh --find-browsers
bash install.sh --skip-browser-setup
PYTHON=python3.12 BUILD_JOBS=4 bash install.sh --dry-run
bash install.sh --skip-system --skip-browser-setup --dry-run
```

Use `--find-browsers` for discovery only; it checks cookie-store presence, not login validity or cookie contents. Model file paths must exist when selected. The normal installer preserves existing authentication and model configuration unless you explicitly select another model.

### Makefile targets and overrides

```bash
make
make help
make install
make install-dry-run
make update
make dev-deps
make syntax
make test
make check
make clean
make install MODEL=small
make install-dry-run MODEL=balanced BUILD_JOBS=4 PYTHON=python3.12
make install MODEL="$HOME/models/model.gguf"
make check PYTHON=python3.12
```

`make update` installs from the current checkout; run `git pull --ff-only` separately if desired. See [Makefile shortcuts](#makefile-shortcuts) for descriptions.

### Application environment variables

```bash
# Select a model for this invocation
YTMUSIC_MODEL="$HOME/models/model.gguf" ytmusic-assistant --dry-run 'Create a Top 20 Rock playlist'
# Connect to an already-running local server
YTMUSIC_LLAMA_SERVER=http://127.0.0.1:8080 ytmusic-assistant --backend server --dry-run 'Create a Top 20 Rock playlist'
# Add a model discovery location (when no explicit/configured model takes precedence)
HF_HOME="$HOME/.cache/huggingface" ytmusic-assistant --dry-run 'Create a Top 20 Rock playlist'
# Use an alternative config directory containing a prepared browser.json
XDG_CONFIG_HOME="$HOME/.config" ytmusic-assistant 'List all playlists'
```

Use [Configuration files](#configuration-files) for persistent settings. Some downloader helpers still use their documented fixed home-directory paths.

## Playlist management

### Create a playlist

```bash
ytmusic-assistant \
    "Create a playlist with 25 alternative rock songs"
```

After creation, the assistant reads the playlist back and verifies the requested track order and contents. For themed additions it checks that each requested new track is present. If verification fails after a write, inspect the destination playlist before retrying; the assistant does not automatically repeat the write.

New playlists are unlisted by default. For a conflicting playlist title, interactive creation can offer adding to the existing playlist, creating a separately named playlist or cancelling. With `--yes`, a conflicting creation request is rejected rather than silently choosing.

### Add songs to an existing playlist

```bash
ytmusic-assistant \
    "Add up to 25 songs by First Aid Kit to my indie playlist"
```

For explicit songs, the assistant resolves titles and artists against the catalogue and aborts the addition if any requested song is missing or ambiguous. Quote song and playlist names where necessary.

### List playlists

```bash
ytmusic-assistant "List all playlists"
ytmusic-assistant "List my playlists"
ytmusic-assistant "Show all my playlists"
```

These commands retrieve the entire authenticated YouTube Music library playlist list (all pages via `get_library_playlists(limit=None)`), print one title per entry in the order returned by YouTube Music, and display the total playlist count. Same-name entries remain separate. No AI inference, confirmation or playlist writes are needed. The list is limited to playlists returned by the authenticated library API, not every public playlist on YouTube. For local Spotify exports, use `List playlists from "path/to/export.zip"` instead.

### Discover similar music

```bash
ytmusic-assistant \
    "Add songs similar to First Aid Kit to my indie playlist"
```

### Use liked songs

```bash
ytmusic-assistant \
    "Create a playlist with 50 of my favorite rock songs"
```

Restrict the selection to liked songs:

```bash
ytmusic-assistant \
    "Create an 80s playlist using only my liked songs"
```

The assistant may supplement liked tracks with catalogue results unless explicitly instructed to use liked songs only.

### Create decade-based playlists

```bash
ytmusic-assistant \
    "Create a playlist with music from the 1980s"
```

The local model interprets the requested musical era, including relative dates and musically relevant adjacent years when appropriate. For a strict date range, explicitly request the release years (for example, `Create a playlist with rock songs released only between 1980 and 1989`). The selected periods are displayed, and candidates are checked against available catalogue release years using a local cache. Uncertain dates may be excluded. If the era cannot be reliably interpreted, the request can fail without playlist changes.

### Import playlists

Use the [Spotify Account data importer](#import-spotify-account-data-no-premium-or-spotify-oauth-required) for migrations without Spotify Premium. Live Spotify imports are optional and require a developer app with Web API access. Local M3U, M3U8 and CSV files also work without Spotify credentials.

Import a local M3U playlist:

```bash
ytmusic-assistant \
    'Import "/home/user/Music/example.m3u" as "Imported music"'
```

Import a Spotify playlist by its link or URI (replace `PLAYLIST_ID` with the actual ID):

```bash
ytmusic-assistant \
    'Import Spotify playlist https://open.spotify.com/playlist/PLAYLIST_ID'
ytmusic-assistant 'Import Spotify playlist spotify:playlist:PLAYLIST_ID'
```

Import an authorized private playlist by exact name, without sharing it or changing its Spotify visibility:

```bash
ytmusic-assistant --dry-run 'Import private Spotify playlist "My Mix"'
ytmusic-assistant 'Import private Spotify playlist "My Mix" as "My Mix on YouTube Music"'
```

The name must be quoted. The assistant looks up the signed-in user's library, including private and collaborative playlists; duplicate names require a URL or URI. The same syntax works with an explicit playlist link instead of a name.

M3U8 and CSV imports are also supported:

```bash
ytmusic-assistant 'Import "/home/user/Music/example.m3u8" as "Imported music"'
ytmusic-assistant 'Import "/home/user/Music/example.csv" as "Imported CSV"'
```

CSV files need a track title and artist column, for example:

```csv
Track Name,Artist Name(s)
Sunburn,Muse
```

CSV imports accept comma, semicolon or tab delimiters. M3U/M3U8 imports use extended playlist metadata or local audio tags when available; HLS streaming manifests are not supported.

The importer matches catalogue track titles and artist credits, reports unmatched entries and previews the planned creation or merge. Live Spotify and ordinary file imports filter duplicates; Spotify Account data imports preserve intentional repeated occurrences. Spotify imports preserve privacy: private, collaborative and unknown-visibility sources produce private YouTube Music playlists; public non-collaborative Spotify sources and ordinary M3U/M3U8/CSV imports remain unlisted by default for new destinations. `Import private Spotify playlist ...` explicitly requests a private destination even for a public source. If a uniquely named editable destination already exists, imports merge into it instead of overwriting or renaming it. Existing tracks and visibility are preserved. Private-source imports can merge into private or unlisted destinations, but not public or unknown-visibility destinations. `--dry-run` previews matches without creating or modifying a playlist. Imports do not require AI inference.

#### Import Spotify Account data (no Premium or Spotify OAuth required)

Request **Account data** at https://www.spotify.com/account/privacy/ and save the supplied ZIP archive outside the repository. Extended streaming history is not required. The importer accepts the ZIP, an extracted directory containing Playlist*.json files, or a single playlist JSON file.

```bash
ytmusic-assistant 'List playlists from "~/Downloads/spotify.zip"'
ytmusic-assistant --dry-run 'Import "My Mix" from "~/Downloads/spotify.zip"'
ytmusic-assistant 'Import "My Mix" from "~/Downloads/spotify.zip"'
ytmusic-assistant 'Import "My Mix" from "~/Downloads/spotify.zip" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import all playlists from "~/Downloads/spotify.zip"'
ytmusic-assistant 'Import all playlists from "~/Downloads/spotify.zip"'
```

Listing works offline without YouTube Music authentication. Imports use the existing YouTube Music authentication and catalogue, but never contact Spotify or require local AI. The parser reads playlist files only, without extracting archives. ZIP and directory scans recognize `Playlist.json` and numbered files such as `Playlist1.json`; an explicitly selected JSON file can have another name. Limits are 64 MiB per playlist JSON file and 256 MiB in total. It supports the Account data `playlists` / `items` / `track` structure with `trackName`, `artistName` and `albumName`. Album metadata is used to prefer matching releases; unmatched tracks and non-music entries are reported. Export files are snapshots, and unsupported schemas are rejected. Keep the export private.

New destinations from Account data are private. Existing uniquely named editable private or unlisted playlists are merged without altering visibility, deleting tracks or renaming. Unlisted playlists can be accessed by people who have the link; use a private destination if that is not acceptable. Existing occurrences are counted so repeated imports do not add extra copies of the same matched video ID; intentional source repeats are preserved. Existing destination order is left to YouTube Music's playlist settings; new tracks are submitted in source order. Ambiguous names, public destinations for private sources, and changes since preview are rejected. Bulk imports prompt for each playlist unless `--yes` is used; empty playlists are skipped. A failure can leave earlier imports completed, so inspect the library before retrying. Duplicate names within the export must be disambiguated before bulk import. To retry a partial import, use the same destination name so already present matched video IDs can be counted rather than imported again.

#### Spotify setup

Direct Spotify imports are optional. They require a Spotify developer app with Web API access and access to the source playlist. If the developer dashboard reports that your app is blocked because the app owner lacks Premium, changing scopes or authorizing again will not resolve that restriction; use an authorized Account data export instead. Register the redirect URI `http://127.0.0.1:8765/callback` in the app settings, then save its client ID (no client secret is needed):

```bash
printf '%s\n' 'YOUR_SPOTIFY_CLIENT_ID' > ~/.config/ytmusic-assistant/spotify-client-id
chmod 600 ~/.config/ytmusic-assistant/spotify-client-id
```

The assistant opens a browser for read-only OAuth authorization using PKCE and a loopback callback. It requests `playlist-read-private` and `playlist-read-collaborative`. Sign in with the account that owns or collaborates on the source playlist and approve access. The access token is kept in memory, not saved to disk. The source Spotify playlist is never modified.

Spotify development-mode apps require the app owner to have Premium, and the importing user must be authorized in the developer dashboard's Users Management allowlist when applicable. Under Spotify's current API restrictions, merely following or viewing someone else's playlist may not grant access to its tracks. If a request returns HTTP 401, 403 or 404, check the signed-in account, granted scopes, app access and playlist ownership/collaboration. Do not make a playlist public to work around an API denial. A local CSV export obtained through authorized means is an alternative and requires no Spotify login.

For repeated 403 errors, check the operation named in the error. `OAuth token exchange` indicates the token request was rejected; `library lookup` means the authorized user's playlist list is inaccessible, independently of the requested playlist name. `Playlist metadata` or `playlist contents` indicates a later, playlist-specific request was refused. The assistant reports recognized Spotify error categories without printing raw responses, tokens, or playlist IDs. Try a direct playlist URL to distinguish a library lookup failure from a playlist-specific failure. No automatic retry is made for access or quota errors.

Official references: [OAuth scopes](https://developer.spotify.com/documentation/web-api/concepts/scopes), [development-mode requirements](https://developer.spotify.com/documentation/web-api/concepts/quota-modes), and [playlist endpoint changes](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide).

## Audio downloads

Only download content that you have permission to download. Follow applicable copyright laws and the terms of the service.

### Download a song

```bash
ytmusic-assistant \
    "Download Sunburn by Muse"
```

### Download an album

```bash
ytmusic-assistant \
    "Download album Showbiz by Muse"
```

### Download multiple albums

```bash
ytmusic-assistant \
    "Download albums Showbiz and Absolution by Muse"
```

### Download a complete discography

```bash
ytmusic-assistant \
    "Download all albums from Metallica"
```

The assistant retrieves available releases from the artist catalogue, including different editions where available.

### Select albums by ranking or release year

```bash
ytmusic-assistant "Download the 3 most successful albums by Muse"
ytmusic-assistant "Download the 2 latest albums by Muse"
ytmusic-assistant "Download the 2 oldest albums by Muse"
```

The assistant discovers real releases from the artist catalogue. Latest/oldest selection sorts releases with known years; other criteria use local AI to rank catalogue entries. AI rankings are estimates, not verified sales or chart statistics. Use `--dry-run` to preview and `--select-albums` to choose from the ranked shortlist. If ranking is invalid, select albums manually instead.

### Interactively select albums

```bash
ytmusic-assistant --select-albums \
    "Download albums from Metallica"
```

Example selection menu:

```text
Available releases by Metallica:

   1. Kill 'Em All (1983)
   2. Ride The Lightning (1984)
   3. Master of Puppets (1986)
   4. ...And Justice for All (1988)
   5. Metallica (1991)
   ...

Select albums:
```

Supported selections:

| Input | Result |
|-------|--------|
| `3` | Select release 3 |
| `1,3,5` | Select multiple releases |
| `1-5` | Select a range |
| `1-5,8,10-12` | Combine ranges and individual releases |
| `all` | Select all releases |
| `*` | Select all releases |
| `q` | Cancel |
| Empty input | Cancel |

The actual catalogue varies by region, availability and account.

Different releases are kept independently selectable, including live recordings, deluxe editions and compilations.

### Download a playlist

```bash
ytmusic-assistant \
    "Download my indie playlist"
```

By default, playlist tracks are stored by artist and album, and the M3U8 file is saved in `~/Music/Playlists/`. The download preview warns about this layout before confirmation, including in dry-run and `--yes` mode.

To store tracks and the M3U together in a dedicated playlist directory:

```bash
ytmusic-assistant --playlist-directory \
    "Download my indie playlist"
```

### Migrate an existing local playlist

If you previously downloaded a playlist without `--playlist-directory`, you can relocate its audio and playlist file without downloading anything again. Select the most recently modified M3U/M3U8 file in `~/Music/Playlists/` (or `~/Music/playlists/`), or specify its name or exact filename.

```bash
# Preview the most recently modified playlist
ytmusic-assistant --dry-run 'Migrate latest playlist'

# Preview a specific playlist (both word orders are supported)
ytmusic-assistant --dry-run 'Migrate playlist "My Mix"'
ytmusic-assistant --dry-run 'Migrate "My Mix" playlist'

# Migrate after reviewing and confirming the plan
ytmusic-assistant 'Migrate playlist "My Mix"'

# Use the exact filename to distinguish M3U and M3U8 files
ytmusic-assistant 'Migrate playlist "My Mix.m3u8"'
```

This works entirely offline, without YouTube Music authentication, local AI or new dependencies. It reads the selected local manifest, preserves its entry order, repeated entries and comments, and places the referenced audio under `~/Music/<playlist>/`. The original playlist filename and extension are retained, and its paths are rewritten relative to the new directory.

Unshared audio is moved; audio referenced by another local M3U/M3U8 file is linked or copied instead, retaining the original to avoid breaking other playlists and album manifests. If other manifests cannot be inspected reliably, originals are retained conservatively. Different files with the same filename receive numbered suffixes; no existing different file or playlist is overwritten. Only empty directories on migrated source paths are removed. Missing tracks, remote entries and paths outside the music directory or through symbolic links cause preflight rejection. The destination playlist is published only after all referenced files are prepared and verified. An interrupted migration may leave extra copies rather than lose audio; if the old playlist remains, rerun the same migration. Avoid concurrent library changes while migrating. Playlists outside the music directory or in formats other than M3U/M3U8 are not checked for shared references.

Migration does not change the default layout of subsequent downloads. Use `--playlist-directory` for new downloads that should use the dedicated layout. `--yes` skips the migration confirmation; `--dry-run` never writes or moves files.

### Download directly from a URL

```bash
ytmusic-assistant \
    "Download https://music.youtube.com/watch?v=VIDEO_ID"
```

Album and playlist URLs can also be supplied where supported by the target resolver.

## Audio formats

YouTube Music primarily provides native AAC and Opus audio streams.

| Format | Codec | Native download |
|--------|-------|-----------------|
| WebM | Opus | Yes |
| M4A | AAC | Yes |
| MP3 | MP3 | No, conversion required |

Available bitrates vary by recording, client and account eligibility.

### Default format

Without additional parameters, the assistant requests the best available native audio format.

```bash
ytmusic-assistant "Download album Showbiz by Muse"
```

This commonly produces WebM files containing Opus audio.

Set a persistent default (`original`, `mp3` or `m4a`) in the configuration directory:

```bash
printf '%s\n' 'original' > ~/.config/ytmusic-assistant/download-format
```

A request ending in `as mp3`, `as m4a` or `as original` (also `in ...`) overrides the configured format. Unlike `--prefer-m4a`, `as m4a` requests yt-dlp audio extraction/conversion to M4A. `--convert-mp3` instead downloads/reuses original audio and creates an additional MP3.

### Prefer native M4A

```bash
ytmusic-assistant --prefer-m4a \
    "Download album Showbiz by Muse"
```

The downloader prefers:

```text
bestaudio[ext=m4a]/bestaudio
```

If native M4A is unavailable, the best available audio format is used.

This does not transcode WebM audio into AAC.

Existing valid WebM files are not automatically replaced merely because M4A preference is enabled.

### Convert audio to MP3

```bash
ytmusic-assistant --convert-mp3 \
    "Download album Showbiz by Muse"
```

Existing native audio can be reused for conversion.

MP3 conversion uses FFmpeg and the LAME encoder with V0 variable-bitrate quality.

Original source files are retained.

Generated playlists reference the MP3 versions when conversion is requested.

Converting an existing lossy audio format to MP3 introduces additional quality loss. Native audio is recommended when compatible with the intended playback device.

## Music directory structure

Downloaded files are normally stored below:

```text
~/Music/
```

Example:

```text
Music/
├── Muse/
│   ├── Showbiz/
│   │   ├── Sunburn.webm
│   │   ├── Muscle Museum.webm
│   │   ├── Fillip.webm
│   │   └── Showbiz.m3u
│   └── Absolution/
│       ├── Apocalypse Please.webm
│       ├── Time Is Running Out.webm
│       └── Absolution.m3u
├── Metallica/
│   └── Master of Puppets/
│       ├── Battery.m4a
│       ├── Master of Puppets.m4a
│       └── Master of Puppets.m3u
└── Playlists/
    └── Alternative Rock.m3u8
```

When `--playlist-directory` is enabled, tracks are stored in the dedicated playlist directory.

Tracks without an identifiable album may be stored in a `Singles` directory.

Album and playlist manifests preserve the available track order.

## Duplicate handling

The filesystem is the source of truth for downloaded music.

Downloads are not recorded in SQLite.

Duplicate detection is restricted to the intended destination directory.

The same song can exist independently on:

- Studio albums.
- Live albums.
- Compilation albums.
- Soundtracks.
- Deluxe editions.
- Remastered releases.
- Dedicated playlist directories.

Different albums are not automatically deduplicated against each other, even when YouTube Music references the same video ID. The explicit local hardlink maintenance command below compares complete file bytes, not catalogue identity.

This preserves the structure and contents of individual releases.

Different recordings with identical filenames within the same destination directory may still require manual disambiguation.

## Partial-download recovery

The assistant checks existing audio files before treating them as successfully downloaded.

### Recovery rules

| Condition | Action |
|-----------|--------|
| Complete and valid audio | Reuse existing file |
| Interrupted `.part` file | Attempt to resume |
| Corrupted audio | Attempt replacement |
| Empty file | Download replacement |
| Valid audio with mismatched duration | Investigate recording version |
| Matching replacement available | Download and validate replacement |
| No matching replacement available | Retain intact audio and warn |
| Replacement fails | Preserve the original file |

Audio validation uses FFmpeg to inspect and decode the audio stream.

A difference between the catalogue duration and actual audio duration is not sufficient evidence of corruption.

Radio edits, music videos and album recordings may have different durations.

Interrupted replacement downloads may be stored in:

```text
.ytmusic-partial/
```

inside the intended album directory.

Do not remove these files if you want to resume interrupted downloads.

Repeat the original download command to continue recovery.

## Parallel downloads

The downloader uses up to eight simultaneous workers.

Enable detailed yt-dlp output and active worker messages with:

```bash
ytmusic-assistant --verbose-downloads "Download album Showbiz by Muse"
```

Example verbose output:

```text
[ACTIVE 1/8] START: Sunburn — Muse
[ACTIVE 2/8] START: Muscle Museum — Muse
[ACTIVE 3/8] START: Fillip — Muse
```

The actual number of active workers depends on the number of pending tracks.

Existing complete files do not require new download workers.

YouTube does not provide a guaranteed safe concurrency limit. Rate limits depend on the account, IP address, request volume and other factors.

Eight workers are a local configuration choice, not a guaranteed service limit.

If YouTube reports rate limiting or bot verification, stop downloading and allow the restriction to clear.

Do not circumvent service restrictions.

## Download summary and retry files

After a confirmed download run, the assistant prints a compact summary, including on handled errors or interruption. For example:

```text
Download summary
  Files: 18 downloaded | 4 skipped | 2 failed | 0 not completed
  Recovery: 1 with partial data retained | 1 resume candidates | 3 retried | 0 duration warnings | 0 recovered from staging
  Other: 1 unavailable catalogue entries | 0 post-processing failures
  - Example Song — Example Artist [Album]: network timeout; partial data retained
  - Another Song — Example Artist [Album]: video unavailable
  - Missing Song [Album]: unavailable in catalogue
```

File counts are unique download destinations within the run, not playlist occurrences. A recovered staged file is counted separately from a new download. A resume candidate means partial yt-dlp data existed when a transfer started; it does not prove that the server accepted a resume. Retried files are those with repeated transfer attempts, an authenticated retry or observed yt-dlp retry messages. Recovery and post-processing counts can overlap the file outcomes. Duration warnings are not classified as corrupt audio. Failure reasons are short categories rather than raw subprocess logs. An unsuccessful post-processing operation (including tagging or MP3 conversion) is reported separately; successful audio is retained, and the run reports incomplete.

For incomplete or interrupted runs after planning and confirmation, a retry recipe is saved as `download-retry-*.json` under the application configuration directory (normally `~/.config/ytmusic-assistant/`), with permissions `0600`. The terminal prints the exact command to replay it. For example, replacing the filename with the actual reported path:

```bash
ytmusic-assistant 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
```

Use `--dry-run` to preview a retry without writing audio or retry files. New retry files (version 2) record only failed or unfinished track video IDs, unavailable entries, parent song/album/playlist IDs, selected audio format, relevant download flags and any requested album artist. On replay, only listed track IDs are eligible for transfer or post-processing. Successful tracks are not listed in the retry recipe; the current collection metadata is consulted and existing audio is inspected only to rebuild the complete M3U in catalogue order. If other required audio is missing, the existing manifest is retained and a warning is printed rather than downloading unrelated tracks. Manifest-only failures can be retried without transferring audio. Entries without a usable video ID are reported for manual resolution. If a failed track no longer appears in the collection, it remains unresolved rather than being replaced with an unrelated track. Legacy version-1 retry files still work, but because they contain only whole-target IDs, they cannot recover the original failed-track list and check the whole collection as before. Retry files are not a persistent download inventory. Catalogue contents may change since the original run. Retry files are local, contain no credentials or raw subprocess errors, and are not automatically deleted. Remove old retry files when no longer needed; never commit them. No retry file is created for a successful run, preview or declined confirmation. If the original target could not be resolved before planning, correct the request and retry it directly.

## Metadata management

The assistant attempts to enrich downloaded and existing audio with available metadata.

Supported fields include:

| Field | Description |
|-------|-------------|
| Title | Track title |
| Artist | Track artist credits |
| Album | Album title |
| Album artist | Primary album artist |
| Date | Release date or year |
| Track | Track number |
| Disc | Disc number |
| Genre | Musical genre |
| Composer | Composer credits when available |
| Genre source | Genre lookup origin where supported |

By default, valid existing metadata is preserved.

Missing, invalid or incomplete metadata is supplemented when reliable information is available.

Metadata updates normally use stream copying rather than re-encoding audio.

### Refresh existing metadata

```bash
ytmusic-assistant --overwrite-tags \
    "Download album Showbiz by Muse"
```

Existing files are reused where possible.

Unsupported or unavailable metadata fields are not deliberately cleared.

Embedded cover artwork is not currently managed.

## Complete albums from your local music library

```bash
# Preview albums with at least three distinct songs in ~/Music/
ytmusic-assistant --complete-albums 3 --dry-run

# Download qualifying albums after confirmation
ytmusic-assistant --complete-albums 3

# Choose between competing releases manually
ytmusic-assistant --complete-albums 3 --select-albums

# Apply without confirmation
ytmusic-assistant --complete-albums 3 --yes

# Natural-language equivalent
ytmusic-assistant 'Download every album that has at least 3 songs in ~/Music'
```

This mode reads embedded metadata from local audio files recursively using ffprobe. It discovers albums using artist/album tags and exact catalogue song searches for loose tracks without usable album metadata, then checks each real album's track list against local titles and artists throughout the library. It counts distinct matching normalized titles within each album, not copies, alternative encodings, hardlinks or duplicate catalogue rows. Hidden files, symlinks, incomplete downloads and unreadable files are excluded; absent or ambiguous artist/album tags may prevent discovery. Catalogue singles and EPs explicitly labeled as such are excluded.

Qualifying releases with different local-song evidence are downloaded separately. Competing editions of the same artist/title or same-artist releases backed by the identical set of local song titles are grouped, with one release selected by the existing local commercial-success ranker. This ranking is an estimate based on musical knowledge, not verified sales/chart data. Use `--select-albums` to choose one of the alternatives manually. Unresolved catalogue searches or rankings are reported and skipped. Local tags and the bounded catalogue searches cannot guarantee exhaustive discovery, and title/artist matches cannot guarantee recording or edition identity. No persistent inventory is created.

The existing download pipeline is reused, including authentication, format options, dry-run, confirmation, metadata, album directories and M3U generation, validation/resumption and retry files. Existing valid files in the chosen album directory are reused; a copy only present in a different directory is not automatically moved, linked or reused across albums. No existing playlist or separate recording is removed. Local tags are read only during discovery. This mode requires authenticated YouTube Music catalogue access; local AI is used for competing release rankings and existing metadata fallback.

## Hardlink identical local files

```bash
# Preview the complete plan without modifying files
ytmusic-assistant --hardlink-identical --dry-run

# Apply after confirmation
ytmusic-assistant --hardlink-identical

# Apply without confirmation
ytmusic-assistant --hardlink-identical --yes

# Natural-language equivalent
ytmusic-assistant 'Hardlink all identical files'
```

This explicit offline operation recursively scans visible, nonempty regular files owned by the current user in `~/Music/`, including audio, artwork and playlist files. Hidden directories/files, symbolic links, special files and recognizable partial/temporary downloads are excluded. Candidates must be on the same filesystem and match in size, SHA-256, full byte comparison, file mode, ownership and extended attributes (including ACLs). Existing links are reused when possible; different recordings or tags are never considered identical merely because the song title or audio matches. No YouTube Music authentication, AI, FFmpeg or additional packages are needed.

Every filename, directory and playlist reference remains in place. Before replacing a duplicate directory entry, the tool creates a temporary hardlink and revalidates the original files. Failures leave the affected file unchanged. Reports include planned or completed links, existing links and logical duplicate bytes potentially freed; actual allocated disk-space savings depend on the filesystem, existing links, snapshots and compression. No persistent inventory is created. Dry-run reads files but does not create links or write a cache.

**Important:** Hardlinked paths share one inode, including timestamps and metadata; in-place writes through any name modify all linked names. The selected source's timestamps are shared by all new links. Existing linked files outside the library may share this inode as well. Finish other library maintenance, especially `--refresh-genres`, before hardlinking: genre-only refresh deliberately skips multiply linked files, and atomic replacement by other tag editors may split links again. Back up the library, avoid concurrent downloads or edits, and rerun after changes if desired. This option is separate from ordinary downloads, whose layout and deduplication policy are unchanged.

## Genre detection

Genre lookup is primarily performed per album rather than per song. Existing nonempty valid genre tags are preserved during ordinary downloads unless `--overwrite-tags` is requested.

1. Explicit local genre corrections, when configured.
2. Genre supplied by YouTube Music, where available.
3. MusicBrainz release-group genre.
4. Constrained local language model classification using album metadata, release year, available track titles, descriptions, catalogue genre evidence and MusicBrainz artist genres.
5. MusicBrainz artist genre as fallback if the model abstains; otherwise leave unknown genres unchanged.

The local classifier chooses up to three labels from a compact built-in genre taxonomy plus catalogue evidence. Aliases are normalized and invented labels rejected. The taxonomy is curated, not an exhaustive copy of the MusicBrainz genre database. AI-generated genres remain estimates. Cached inferred results are versioned and associated with the identifiable local model, evidence and a qualitative confidence category, not a model-reported probability. Inferred results are reconsidered after 30 days or on a model change; unidentified external local server models do not reuse persistent inferred results. Verified catalogue entity lookups remain cached, and failed lookups expire after seven days. The older cache is preserved; new classification keys avoid reusing obsolete AI results.

### Refresh genres throughout the local library

```bash
# Preview proposed genre changes throughout ~/Music/
ytmusic-assistant --refresh-genres --dry-run

# Apply after confirming
ytmusic-assistant --refresh-genres

# Explicitly skip confirmation
ytmusic-assistant --refresh-genres --yes

# Natural-language equivalent
ytmusic-assistant 'Refresh genres'
```

This mode reads local audio tags, groups files by album and artist, and reclassifies existing genres including already-tagged files. It does not require YouTube Music authentication, download tracks, rename or move files, modify playlists, convert codecs or refresh other musical metadata. MusicBrainz is optional; the local model may start for inference. Dry-run does not change audio or playlists and uses an in-memory copy of the genre cache, but model setup may create its normal local logs or model-path setting. Uncertain genres remain as they were.

The implementation stages genre-only stream-copy remuxes with FFmpeg, compares the non-genre tags exposed by ffprobe, stream properties, chapters and encoded stream hashes before replacing files. Files that cannot pass verification, are not owned by the user or have multiple hard links are left unchanged and reported. Hidden directories and symbolic links are not traversed. File mode and modification time are preserved; container layout and muxer-generated technical duration tags may change, and unexposed container metadata cannot be guaranteed. Back up the library before a bulk edit. A genre-source tag already stored in the file is deliberately left alone in this mode. This is not a bit-for-bit container edit. The command summarizes changes, unchanged/unknown files, and failures. Avoid concurrent library changes while refreshing.

### Manual genre corrections

Create a private `genre-corrections.json` in the configuration directory (normally `~/.config/ytmusic-assistant/`). Use exact artist and album names, with an empty album for an artist-wide default. Album-specific corrections take priority. For example:

```json
[
  {"artist": "Example Artist", "album": "Example Album", "genres": ["Shoegaze", "Indie Rock"]},
  {"artist": "Example Artist", "album": "", "genres": ["Alternative Rock"]}
]
```

Corrections are read at resolver startup, do not expire and may supply genres outside the built-in vocabulary. They affect new or explicitly refreshed genre tags; ordinary downloads still preserve valid existing tags. Keep this personal file out of Git.

### MusicBrainz configuration

MusicBrainz requests require an identifying application User-Agent with suitable contact information.

Create the contact configuration:

```bash
printf '%s\n' 'your-email@example.com' \
    > ~/.config/ytmusic-assistant/musicbrainz-contact

chmod 600 ~/.config/ytmusic-assistant/musicbrainz-contact
```

Replace the placeholder with your actual contact information.

MusicBrainz:

https://musicbrainz.org/

API documentation:

https://musicbrainz.org/doc/MusicBrainz_API

### MusicBrainz availability

MusicBrainz is optional.

The assistant uses:

- One attempt per API request.
- A five-second socket timeout.
- Normal request spacing to respect API limits.
- No blocking retries after HTTP 503 or HTTP 429.
- A five-minute non-blocking cooldown after a failed request.
- Cached results or local model classification as fallback.

The socket timeout is not a guaranteed overall request deadline.

An unavailable MusicBrainz service should not prevent music downloads.

## Filename handling

Artist names, album titles and song titles can contain Unicode characters.

The assistant preserves legitimate Unicode characters while sanitizing filenames for filesystem use.

Common character-encoding errors are repaired.

Examples:

| Incorrect filename | Correct filename |
|--------------------|------------------|
| `Love‚Ä¶Hate.webm` | `Love…Hate.webm` |
| `Don‚Äôt Stop.webm` | `Don’t Stop.webm` |
| `BeyoncÃ©.webm` | `Beyoncé.webm` |
| `MÃ¼nchen.webm` | `München.webm` |

Existing malformed audio filenames can be corrected when encountered during download processing.

Filename collisions are not silently overwritten.

Album and playlist manifests are regenerated to reference the resulting filenames.

Existing incorrectly encoded artist or album directory names may require manual correction.

## Musical preferences and local caches

Liked-song curation reads the authenticated YouTube Music liked-songs playlist and uses local AI to select tracks for the requested theme. Catalogue results can supplement liked tracks unless the request explicitly restricts the selection to likes.

The current implementation stores genre and release-year information in local SQLite caches (`genres.sqlite3` and `release-years.sqlite3`). It does not expose `--show-taste` or `--refresh-taste`, and does not currently maintain a separate persistent taste database.

Audio download history and filesystem inventories are not stored in SQLite.

## Configuration files

### Application directory

```text
~/.local/share/ytmusic-assistant/
├── ytmusic-assistant
├── ytmusic_download.py
├── venv/
├── bin/                     # Installer-managed runtime/llama wrapper, if needed
├── llama.cpp-v1.1.1/        # Optional CPU source build
└── models/                  # Downloaded GGUF models, if needed
```

### Configuration directory

```text
~/.config/ytmusic-assistant/
├── browser.json
├── model-path
├── musicbrainz-contact
├── spotify-client-id        # Optional
├── download-format          # Optional
├── genres.sqlite3
├── release-years.sqlite3
├── llama-server.log         # Auto-started model server log
└── yt-dlp-venv-last-update   # Update timestamp
```

Not every optional file is necessarily present.

### Configuration reference

| File | Purpose |
|------|---------|
| `browser.json` | Authenticated YouTube Music request headers |
| `model-path` | Absolute GGUF model path |
| `musicbrainz-contact` | MusicBrainz API contact information |
| `spotify-client-id` | Spotify developer app client ID for optional direct imports |
| `download-format` | Default audio format: `original`, `mp3` or `m4a` |
| `genres.sqlite3` | Cached genre information |
| `release-years.sqlite3` | Cached catalogue release years |
| `llama-server.log` | Log from automatically started local inference server |
| `yt-dlp-venv-last-update` | Dependency update timestamp |

The obsolete `download-index.sqlite3` is not required. The main application and genre resolver honor `XDG_CONFIG_HOME` for their configuration directory; some downloader helpers still use `~/.config/ytmusic-assistant/` directly (including the dependency update timestamp). If you previously used a custom XDG directory, copy any old genre cache or MusicBrainz contact configuration there manually if needed.

Environment variables: `YTMUSIC_MODEL` selects the GGUF model, `YTMUSIC_LLAMA_SERVER` selects the local inference endpoint and `HF_HOME` adds a model discovery directory.

## Dry runs and confirmation

Preview planned operations:

```bash
ytmusic-assistant --dry-run \
    "Download all albums from Metallica"
```

Preview interactive album selections:

```bash
ytmusic-assistant --dry-run --select-albums \
    "Download albums from Metallica"
```

Skip supported confirmation prompts:

```bash
ytmusic-assistant --yes \
    "Download album Showbiz by Muse"
```

Interactive album selection still requires a selection.

Dry runs are intended to prevent playlist modifications, audio downloads and conversions.

Catalogue lookups and local model inference may still take place.

Dry runs return before downloader dependency updates, audio transfers, tagging and conversion. Catalogue lookups, Spotify authorization for direct imports, model discovery, model logs and local release-year cache writes may still take place. Do not treat dry runs as a strict filesystem sandbox.

## Dependency updates

The assistant checks whether its virtual-environment yt-dlp installation requires updating.

Automatic update checks are normally limited to once every 24 hours.

Update manually:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install --upgrade 'yt-dlp[default]'
```

Update ytmusicapi:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install --upgrade ytmusicapi
```

Display the installed versions:

```bash
~/.local/share/ytmusic-assistant/venv/bin/yt-dlp --version

~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip show ytmusicapi

ffmpeg -version

node --version
```

System dependencies remain managed by the distribution's package manager.

## Troubleshooting

### Authentication failed

Refresh the browser headers:

```bash
cd ~/.config/ytmusic-assistant

~/.local/share/ytmusic-assistant/venv/bin/ytmusicapi browser
```

Copy headers from a new authenticated YouTube Music request.

Check that the intended Google account is active.

### No cookies found in Mullvad Browser

Private browsing sessions may not have a usable persistent cookie database.

Use the authenticated request-header import procedure instead of relying on browser-cookie extraction.

### Sign in to confirm your age

The assistant attempts an authenticated retry when appropriate.

If this fails, verify that:

- The Google account can access the content in the browser.
- The imported session is current.
- The authentication file contains valid cookies.

### JavaScript runtime missing

Check for supported runtimes, including the installer's local binary directory:

```bash
export PATH="$HOME/.local/share/ytmusic-assistant/bin:$PATH"
command -v node || true
command -v nodejs || true
command -v deno || true
node --version 2>/dev/null || true
deno --version 2>/dev/null || true
```

The downloader requires Node.js 22+ or Deno 2.3+. Rerun the installer if neither is available; an older distribution Node.js package may not be sufficient.

Check the yt-dlp documentation for supported runtime versions:

https://github.com/yt-dlp/yt-dlp/wiki/EJS

### Model cannot be started

Verify the model path:

```bash
cat ~/.config/ytmusic-assistant/model-path
```

Verify the model is readable:

```bash
ls -lh "$(cat ~/.config/ytmusic-assistant/model-path)"
```

Check llama.cpp:

```bash
llama server --help
llama cli --help
```

If the machine runs out of memory, select a smaller quantized model.

### Invalid JSON returned by the model

Smaller models may produce invalid structured output for complex requests.

Try:

- Using a larger model.
- Reducing the number of requested songs.
- Splitting complex requests into smaller commands.
- Using a more explicit playlist description.

### MusicBrainz returns HTTP 503

MusicBrainz may be temporarily unavailable or rejecting requests.

The assistant should fall back immediately without blocking retries.

The download operation can continue using cached genres or local classification.

### MusicBrainz returns HTTP 429

The service is rate limiting requests.

The assistant temporarily disables further MusicBrainz requests.

Check that the configured contact information is valid and allow the rate limit to clear.

### Download reaches 100% but reports a duration mismatch

The selected recording may differ from the expected album recording.

For example, a radio edit may be shorter than the original album version.

The assistant attempts to locate a matching recording.

If none can be found, intact audio is retained with a warning instead of repeatedly downloading the same file.

### Interrupted download

Repeat the original command.

Existing `.part` files and recoverable fragment state are reused when compatible with the selected download format.

### Album selection displays internal release IDs

The interactive selector should display album titles and available release years.

If only IDs beginning with `MPRE` are displayed, the installed version may be missing the catalogue metadata enrichment update.

### HTTP 429 or bot verification from YouTube

Stop the download operation.

Allow the service restriction to clear before retrying.

High parallelism and shared VPN exit addresses may contribute to rate limiting.

### MP3 conversion fails

Verify that FFmpeg supports the LAME encoder:

```bash
ffmpeg -hide_banner -encoders | grep libmp3lame
```

Check available disk space and directory permissions.

Original audio files are retained.

### M4A preference still produces WebM

The selected recording may not provide a native M4A audio stream.

The assistant falls back to the best available native format.

Existing valid WebM files are also reused.

## Privacy

The language model runs locally.

The assistant does not require a cloud-based AI provider.

External network requests are nevertheless made to services required for music management:

- YouTube Music.
- YouTube media servers.
- MusicBrainz, when configured.
- Python package repositories during dependency updates.
- Spotify, only when using live Spotify API imports.
- Official runtime/model download hosts during automated installation when components are missing.

Genre and release-year caches are stored locally. Liked-song data is read from the authenticated account for curation; direct Spotify imports use read-only authorization.

Spotify Account data files are read locally; during import, track metadata is used for YouTube Music catalogue searches. Keep the entire export outside the repository and do not upload it to bug reports. Authentication headers and cookies remain sensitive even though they are stored locally.

## Recommended Git exclusions

If maintaining the application in a Git repository, add the following entries to `.gitignore`:

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
venv/
.pytest_cache/

# Authentication
browser.json
headers_auth.json
cookies.txt
cookies-*.txt
.env
.env.*

# Local configuration
model-path
musicbrainz-contact
spotify-client-id

# Spotify personal data exports
[Pp]laylist[0-9]*.json
[Pp]laylist.json
[Ss]potify*.[zZ][iI][pP]
Spotify Account Data/
my_spotify_data/

# Personal musical knowledge
*.sqlite3
*.sqlite3-wal
*.sqlite3-shm
*.sqlite3-journal

# Models
*.gguf
models/

# Download state and audio
*.part
*.ytdl
.ytmusic-partial/
*.webm
*.m4a
*.mp3
*.opus
*.flac
*.wav

# Local update state
yt-dlp-venv-last-update
```

Do not include real authentication credentials in example configurations.

## Uninstallation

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

## Limitations

- YouTube Music does not provide an official public API covering all assistant functionality.
- Changes to YouTube Music may temporarily break ytmusicapi or yt-dlp.
- Catalogue availability depends on account and region.
- Some recordings may be unavailable.
- Different album editions may have inconsistent metadata.
- Correct release years and genre information are not always available.
- Local models can produce inaccurate classifications or invalid structured output.
- Audio duration discrepancies do not necessarily indicate corruption.
- Complete audio decoding adds validation overhead.
- Download concurrency is not guaranteed to remain below service rate limits.
- Automatic cross-album download deduplication is deliberately disabled; explicit `--hardlink-identical` is limited to byte-identical local files.
- Identical filenames within a single album directory may require manual handling.
- Existing malformed directory names are not automatically migrated.
- Embedded cover artwork is not currently supported.
- Some external playlist imports may leave unmatched tracks that require manual resolution.
- Live Spotify API imports are subject to Premium, developer-app permissions and ownership restrictions. Local Account data exports are snapshots and may not include all current playlist entries; only the supported playlist JSON schema is read.
- Import matching is based on available catalogue metadata, not a guaranteed cross-service recording identity. Existing merge destinations must be uniquely named and confirmed editable.
- AI-ranked albums are catalogue-based estimates, not verified chart or sales rankings.

## Makefile shortcuts

With GNU Make installed (`sudo apt install make` on Debian/Ubuntu), run these commands from the repository root:

```bash
make                         # Show available targets
make install                 # Full installer, including local AI
make install MODEL=small     # Select the lightweight GGUF model
make install-dry-run         # Preview installation
make update                  # Reinstall, skipping system packages
make dev-deps                # Install Python dependencies and pytest
make syntax                  # Bash and Python syntax checks
make check                   # Syntax checks and pytest
make test                    # Regression tests only
make clean                   # Remove repository Python/pytest caches
```

`make update` reruns the installer with `--skip-system` using the current checkout. It updates Python dependencies and application files, reuses the configured model by default, and does not pull Git changes automatically. `MODEL`, `PYTHON` and `BUILD_JOBS` can be overridden on the command line. For example, `make install MODEL="/path/to/my model.gguf" BUILD_JOBS=4` selects an existing model. Install and update targets delegate to `install.sh`; they preserve user data. The clean target removes only the named repository-local caches, not the installed application, models, configuration or music.

## Updating the application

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
~/.local/share/ytmusic-assistant/venv/bin/python -m pip install -r requirements.txt
ytmusic-assistant --help
```

This leaves the existing configuration and downloaded music in place. See [CHANGELOG.md](CHANGELOG.md) for recorded changes.

## Development and validation

From the repository root (use a development virtual environment):

```bash
make dev-deps PYTHON=python
make check PYTHON=python
```

Alternatively, run the underlying commands directly:

```bash
python -m pip install -r requirements.txt pytest
bash -n install.sh
python -m py_compile ytmusic-assistant ytmusic_download.py
# Run when a tests/ directory is present:
python -m pytest -q
```

The GitHub Actions workflow is configured to validate syntax and run tests on Python 3.11–3.14. Private-repository workflow quota can prevent jobs from running; use `make check` locally when CI is unavailable. A quota-blocked run is not evidence that the regression tests failed. Use an isolated development virtual environment to avoid unrelated pytest plugins from the system Python installation. Automated tests must mock external services, not use real authenticated accounts. See [AGENTS.md](AGENTS.md) for development rules.

## Related projects

- ytmusicapi:
  https://github.com/sigma67/ytmusicapi
- yt-dlp:
  https://github.com/yt-dlp/yt-dlp
- llama.cpp:
  https://github.com/ggml-org/llama.cpp
- FFmpeg:
  https://ffmpeg.org/
- MusicBrainz:
  https://musicbrainz.org/
- Qwen:
  https://huggingface.co/Qwen

## Disclaimer

This is an independent tool and is not affiliated with Google, YouTube, MusicBrainz or the developers of its dependencies.

Use the assistant responsibly and in accordance with applicable laws and service terms.

The user is responsible for protecting authentication credentials and reviewing playlist modifications, download requests and file operations.

