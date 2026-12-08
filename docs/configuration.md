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
├── download-format          # Optional
├── audio-tags.sqlite3       # Derived local audio metadata
├── sqlite-write.lock        # Shared advisory SQLite writer lock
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
| `audio-tags.sqlite3` | Derived local audio tags, file identity and freshness attributes |
| `sqlite-write.lock` | Shared advisory lock for SQLite writers; do not remove while the assistant runs |
| `genres.sqlite3` | Cached genre information |
| `release-years.sqlite3` | Cached catalogue release years |
| `llama-server.log` | Log from automatically started local inference server |
| `yt-dlp-venv-last-update` | Dependency update timestamp |

The obsolete `download-index.sqlite3` is not required. The main application and genre resolver honor `XDG_CONFIG_HOME` for their configuration directory; some downloader helpers still use `~/.config/ytmusic-assistant/` directly (including the dependency update timestamp). If you previously used a custom XDG directory, copy any old genre cache or MusicBrainz contact configuration there manually if needed.

Environment variables: `YTMUSIC_MODEL` selects the GGUF model, `YTMUSIC_LLAMA_SERVER` selects the local inference endpoint and `HF_HOME` adds a model discovery directory.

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
