# Configuration and privacy

## Configuration files

### Application directory

```text
~/.local/share/ytmusic-assistant/
├── ytmusic-assistant
├── ytmusic_download.py
├── VERSION                 # Installed source version
├── venv/
├── bin/                     # Installer-managed runtime/llama wrapper, if needed
├── llama.cpp-v1.1.1/        # Optional CPU source build
└── models/                  # Downloaded GGUF models, if needed
```

Debian installations keep application code and `VERSION` under `/usr/share/ytmusic-assistant/` instead, with documentation sources under `/usr/share/doc/ytmusic-assistant/`. They reuse the same user-owned runtime directories and configuration.

### Configuration directory

```text
~/.config/ytmusic-assistant/
├── browser.json
├── model-path
├── musicbrainz-contact
├── spotify-client-id        # Optional
├── lastfm.json              # Optional; private Last.fm credentials
├── listenbrainz.json        # Optional; private ListenBrainz credentials
├── steam.json               # Optional; private Steam API credentials
├── download-format          # Optional
├── audio-tags.sqlite3       # Derived local audio metadata
├── sqlite-write.lock        # Shared advisory SQLite writer lock
├── genres.sqlite3
├── release-years.sqlite3
├── request-metrics.sqlite3   # Aggregate request counts and timing, no payloads
├── taste.sqlite3             # Private aggregate listening preferences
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
| `lastfm.json` | Last.fm username, API key and optional metadata lookup switch; mode 600 |
| `listenbrainz.json` | ListenBrainz username and optional user token; mode 600 |
| `steam.json` | SteamID64 and authorized Steam Web API key for owned-game queries; mode 600 |
| `download-format` | Default audio format: `original`, `mp3` or `m4a` |
| `audio-tags.sqlite3` | Derived local audio tags, file identity and freshness attributes |
| `sqlite-write.lock` | Shared advisory lock for SQLite writers; do not remove while the assistant runs |
| `genres.sqlite3` | Cached genre information |
| `release-years.sqlite3` | Cached catalogue release years |
| `request-metrics.sqlite3` | Local aggregate attempt counts and observation times; set `YTMUSIC_METRICS=0` to disable collection |
| `taste.sqlite3` | Private aggregate Last.fm, ListenBrainz and Limusic taste snapshots; no raw events or credentials |
| `llama-server.log` | Log from automatically started local inference server |
| `yt-dlp-venv-last-update` | Dependency update timestamp |

The obsolete `download-index.sqlite3` is not required. The main application and genre resolver honor `XDG_CONFIG_HOME` for their configuration directory; some downloader helpers still use `~/.config/ytmusic-assistant/` directly (including the dependency update timestamp). If you previously used a custom XDG directory, copy any old genre cache or MusicBrainz contact configuration there manually if needed.

Environment variables: `YTMUSIC_MODEL` selects the GGUF model, `YTMUSIC_LLAMA_SERVER` selects the local inference endpoint and `HF_HOME` adds a model discovery directory.

## Last.fm setup

Live history and community genre lookups use the official read-only Last.fm API. Obtain an authorized key at https://www.last.fm/api/account/create and check current access requirements at https://www.last.fm/api. Since December 1, 2026, the account owning the API key must have Last.fm Pro for the read methods used here (unless separately authorized by Last.fm); the free scrobbling exceptions do not cover history or genre lookup. Never put your password or session cookie in this file.

Create the configuration privately (respecting `XDG_CONFIG_HOME`):

```bash
config="${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant"
mkdir -p "$config"
umask 077
touch "$config/lastfm.json"
chmod 600 "$config/lastfm.json"
"${EDITOR:-nano}" "$config/lastfm.json"
```

Enter your username and your own 32-character API key using the following JSON structure. Replace the illustrative values; do not share the real file.

```json
{"username":"YOUR_USERNAME","api_key":"YOUR_32_CHARACTER_API_KEY","metadata":true}
```

The optional boolean `metadata` defaults to true. Set it to false to disable new Last.fm community genre requests while retaining live history access. Existing local genre cache entries can still be reused. No Last.fm credentials are needed to list a local CSV; explicitly warming the genre cache from a CSV still needs API access. Keep the CSV outside the repository. See [Last.fm history](playlists.md#lastfm-history) and [Last.fm genre cache](library.md#lastfm-genre-cache).

## ListenBrainz setup

Save your username and optional user token from [ListenBrainz settings](https://listenbrainz.org/settings/) in a private local configuration file. This avoids entering credentials for each refresh.

```bash
config="${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant"
mkdir -p "$config"
umask 077
touch "$config/listenbrainz.json"
chmod 600 "$config/listenbrainz.json"
"${EDITOR:-nano}" "$config/listenbrainz.json"
```

Enter your own values (illustrative placeholders below):

```json
{"username":"YOUR_USERNAME","token":"YOUR_USER_TOKEN"}
```

The token is optional; omit it or use an empty string for public access. The file must be a private, user-owned regular file with no symlinks or additional hardlinks. The existing `LISTENBRAINZ_USER` and `LISTENBRAINZ_TOKEN` environment variables remain optional overrides; changing the username to a different account does not reuse the saved token unless an explicit environment token is supplied. Configuration is read only during explicit live taste refreshes or live listening reports; local export imports and ZIP-based reports need no credentials.

Requests use the official read-only API and never submit listens or change feedback. The token is not copied into the taste database, metrics or logs. Keep the file and exports outside Git. See [taste refresh commands](commands.md#refresh-and-inspect-personal-taste).

## Steam setup

Optional live owned-games and most-played queries use the official Steam Web API GetOwnedGames method. Obtain an authorized user key at https://steamcommunity.com/dev/apikey and use your own 17-digit SteamID64. The game details must already be visible to the authorized key; do not make a private library public just to use this feature. Use a local CSV/JSON instead if access is unavailable.

```bash
config="${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant"
mkdir -p "$config"
umask 077
touch "$config/steam.json"
chmod 600 "$config/steam.json"
"${EDITOR:-nano}" "$config/steam.json"
```

Enter your own values (illustrative placeholders below):

```json
{"steamid":"YOUR_17_DIGIT_STEAMID64","api_key":"YOUR_32_CHARACTER_API_KEY"}
```

The configuration must be a private user-owned regular file; redirects are rejected and errors do not display the request URL. Steam favorites commands also use this SteamID64 to locate the matching local Steam collection cache automatically (modern JSON or legacy VDF). Keep Steam synced; its local snapshot may lag the cloud. Explicit file options override detection. Letterboxd uses local exports only and requires no configuration. See [film and game soundtracks](downloads.md#film-and-game-soundtracks).

## Privacy

The language model runs locally.

The assistant does not require a cloud-based AI provider.

External network requests are nevertheless made to services required for music management:

- YouTube Music.
- YouTube media servers.
- MusicBrainz, when configured.
- Python package repositories during dependency updates.
- Spotify, only when using live Spotify API imports.
- Steam, only for explicitly requested live owned-game or most-played queries, or local collection AppID resolution when no game snapshot is supplied. Letterboxd exports, explicit Steam collection files and local snapshots are read locally; titles are sent to YouTube Music only for soundtrack searches.
- Last.fm, when reading live history, when configured for genre enrichment, or when explicitly downloading missing artwork and local MusicBrainz IDs are absent; only the relevant names and API key are sent for metadata lookups. Artwork maintenance sends MusicBrainz IDs to Cover Art Archive/Wikidata and Commons file identifiers to Wikimedia. If Last.fm does not supply an ID and MusicBrainz contact is configured, the existing MusicBrainz search may be used. It never uses Last.fm image URLs. Actual images and provenance are cached privately under `artwork-cache/`, not raw Last.fm responses.
- Official runtime/model download hosts during automated installation when components are missing.

Genre and release-year caches are stored locally. Last.fm cache warming retains normalized community genre evidence and entity names, not the API key, username, raw listening history or play timestamps. Live history imports use the supplied account name and API key only for read-only requests. Liked-song data is read from the authenticated account for curation; direct Spotify imports use read-only authorization.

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
lastfm.json
listenbrainz.json
steam.json
sharedconfig.vdf
[Ll]etterboxd*.zip
[Ll]etterboxd*.csv
[Ss]team*.csv
[Ss]team*.json
[Ll]ast[Ff][Mm]*.csv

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
