# YouTube Music Assistant

A local, AI-powered command-line assistant for YouTube Music.

Manage playlists, discover music, organize your music collection, download albums and complete discographies, import playlists and enrich audio metadata using natural-language commands.

The assistant uses a locally hosted language model through llama.cpp. No external AI service, subscription or API key is required.

## Features

### Music and playlist management

- Natural-language commands.
- Create, modify and populate YouTube Music playlists.
- Create unlisted playlists by default.
- Discover music based on personal preferences.
- Prefer liked songs when building playlists.
- Find similar artists and songs.
- Create genre-, theme- and decade-based playlists.
- Import external playlists, including M3U and Spotify playlists.
- Persist musical preferences between sessions.
- Preview changes before applying them.

### Downloads

- Download individual songs, albums and playlists.
- Download complete artist discographies.
- Interactively select multiple albums from an artist's catalogue.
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

### Music library management

- Organize files by artist and album.
- Preserve different recordings and album editions.
- Generate album and playlist M3U files.
- Optionally download playlists into dedicated directories.
- Correct malformed Unicode filenames.
- Enrich embedded audio metadata.
- Look up genres through MusicBrainz.
- Fall back to local AI-based genre classification.
- Cache musical knowledge to avoid redundant lookups.
- No persistent download inventory.
- No cross-album download deduplication.

## Requirements

The assistant is primarily intended for Linux.

Required software:

| Component | Purpose |
|-----------|---------|
| Python 3 | Assistant runtime |
| Python venv | Isolated Python dependencies |
| ytmusicapi | YouTube Music API access |
| yt-dlp | Audio downloads |
| FFmpeg | Validation, conversion and metadata |
| ffprobe | Audio metadata inspection |
| llama.cpp | Local language model inference |
| Node.js | YouTube JavaScript challenge support |
| GGUF model | Natural-language processing |

A Google account with access to YouTube Music is required for authenticated playlist management.

YouTube Music Premium is not required for basic functionality. Some audio formats and catalogue content may require an eligible Premium account.

## Installation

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

Some distributions instead provide `llama-server` and `llama-cli` as separate executables. These installations may require adapting the assistant's model launcher.

Use a sufficiently recent Node.js version supported by your installed yt-dlp release.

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

Install the Python dependencies:

```bash
~/.local/share/ytmusic-assistant/venv/bin/python \
    -m pip install ytmusicapi 'yt-dlp[default]'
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

The assistant uses a local GGUF language model through llama.cpp.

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

Test the model independently:

```bash
llama cli \
    -m "$(cat ~/.config/ytmusic-assistant/model-path)" \
    -p "Return the names of three rock bands." \
    -n 100
```

The assistant automatically starts its local model backend when required.

A permanently running inference server is not necessary.

### Select the backend

The default server backend is recommended for repeated requests:

```bash
ytmusic-assistant --backend server
```

The CLI backend can be used as an alternative:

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

Temporary cookie files are created with restricted permissions and removed after use.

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
| `--help` | Display available options |
| `--dry-run` | Preview planned actions |
| `--yes` | Accept supported confirmation prompts |
| `--model PATH` | Select a GGUF model |
| `--backend BACKEND` | Select server or CLI inference |
| `--show-taste` | Display stored musical preferences |
| `--refresh-taste` | Refresh musical preference analysis |
| `--select-albums` | Interactively select artist releases |
| `--prefer-m4a` | Prefer native M4A over other audio formats |
| `--convert-mp3` | Create MP3 versions of downloaded audio |
| `--overwrite-tags` | Refresh existing supported metadata |
| `--playlist-directory` | Store playlist tracks in a dedicated directory |

Options can be combined.

The installed application's `--help` output is authoritative if options differ between versions.

## Playlist management

### Create a playlist

```bash
ytmusic-assistant \
    "Create a playlist with 25 alternative rock songs"
```

New playlists are unlisted by default.

### Add songs to an existing playlist

```bash
ytmusic-assistant \
    "Add up to 25 songs by First Aid Kit to my indie playlist"
```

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

The assistant interprets requested time periods and attempts to validate release years against available catalogue information.

Uncertain release dates may be excluded or require further lookup.

### Import playlists

Import a local M3U playlist:

```bash
ytmusic-assistant \
    "Import the playlist from /home/user/Music/example.m3u"
```

Import a Spotify playlist:

```bash
ytmusic-assistant \
    "Import this Spotify playlist: https://open.spotify.com/playlist/PLAYLIST_ID"
```

The source playlist must be accessible.

Tracks are matched against the YouTube Music catalogue. Unavailable or ambiguous matches may require manual resolution.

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
    "Download the album Showbiz by Muse"
```

### Download multiple albums

```bash
ytmusic-assistant \
    "Download Showbiz and Absolution by Muse"
```

### Download a complete discography

```bash
ytmusic-assistant \
    "Download all albums from Metallica"
```

The assistant retrieves available releases from the artist catalogue, including different editions where available.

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

To store tracks in a dedicated playlist directory:

```bash
ytmusic-assistant --playlist-directory \
    "Download my indie playlist"
```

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
ytmusic-assistant "Download Showbiz by Muse"
```

This commonly produces WebM files containing Opus audio.

### Prefer native M4A

```bash
ytmusic-assistant --prefer-m4a \
    "Download Showbiz by Muse"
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
    "Download Showbiz by Muse"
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

Different albums are not deduplicated against each other, even when YouTube Music references the same video ID.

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

Example:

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
    "Download Showbiz by Muse"
```

Existing files are reused where possible.

Unsupported or unavailable metadata fields are not deliberately cleared.

Embedded cover artwork is not currently managed.

## Genre detection

Genre information is resolved using the following priority:

1. Genre supplied by YouTube Music, where available.
2. MusicBrainz release-group genre.
3. MusicBrainz artist genre.
4. Local language model classification.

Genre lookup is primarily performed per album rather than per song.

Results are cached to avoid repeated API calls and unnecessary model inference.

AI-generated genres are estimates and may be inaccurate.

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

## Persistent musical taste

The assistant remembers musical knowledge between sessions using local SQLite databases.

Stored information may include:

- Preferred artists.
- Preferred musical genres.
- Liked-track analysis.
- Musical themes.
- Genre classifications.
- Cached artist and album information.
- Release-year information where supported.

Display the currently stored preferences:

```bash
ytmusic-assistant --show-taste
```

Refresh the preference analysis:

```bash
ytmusic-assistant --refresh-taste
```

The stored knowledge is used to improve future music recommendations and playlist generation.

Audio download history and filesystem inventories are not stored in these databases.

## Configuration files

### Application directory

```text
~/.local/share/ytmusic-assistant/
├── ytmusic-assistant
├── ytmusic_download.py
├── venv/
└── models/                  # Optional
```

### Configuration directory

```text
~/.config/ytmusic-assistant/
├── browser.json
├── model-path
├── musicbrainz-contact
├── taste.sqlite3
├── genres.sqlite3
├── release-years.sqlite3     # Where supported
└── yt-dlp-venv-last-update   # Update timestamp
```

Not every optional file is necessarily present.

### Configuration reference

| File | Purpose |
|------|---------|
| `browser.json` | Authenticated YouTube Music request headers |
| `model-path` | Absolute GGUF model path |
| `musicbrainz-contact` | MusicBrainz API contact information |
| `taste.sqlite3` | Persistent musical preferences |
| `genres.sqlite3` | Cached genre information |
| `release-years.sqlite3` | Release-year cache, where supported |
| `yt-dlp-venv-last-update` | Dependency update timestamp |

The obsolete `download-index.sqlite3` is not required.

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
    "Download Showbiz by Muse"
```

Interactive album selection still requires a selection.

Dry runs are intended to prevent playlist modifications, audio downloads and conversions.

Catalogue lookups and local model inference may still take place.

Depending on the installed implementation, local cache writes or filename maintenance may also occur during planning. Do not treat dry runs as a strict filesystem sandbox.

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

Check Node.js:

```bash
command -v node
command -v nodejs
```

Update the supported Node.js system package if necessary.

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
- External playlist sources when importing playlists.

Musical preferences and cached classifications are stored locally.

Authentication headers and cookies remain sensitive even though they are stored locally.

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

This also removes models stored inside that directory.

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
- Cross-album duplicate detection is deliberately disabled.
- Identical filenames within a single album directory may require manual handling.
- Existing malformed directory names are not automatically migrated.
- Embedded cover artwork is not currently supported.
- Some external playlist imports may require manual track matching.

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

