# YouTube Music Assistant

A local, AI-powered command-line assistant for YouTube Music.

Manage playlists, discover music, organize your music collection, download albums and complete discographies, import playlists and enrich audio metadata using natural-language commands.

The assistant uses a locally hosted language model through llama.cpp. No cloud AI service, AI subscription or AI API key is required. Playlist imports from local files, including Spotify Account data (GDPR exports), do not require AI inference.

## Quick start

From a complete repository checkout on Linux, run as your normal user:

```bash
bash install.sh
```

With GNU Make available, `make install` does the same after pulling the latest changes. The installer sets up dependencies, llama.cpp and a compatible GGUF model, reusing existing components where possible. See [Installation](installation.md#installation) for model selection and supported platforms.

Complete [YouTube Music authentication](installation.md#youtube-music-authentication), then try:

```bash
ytmusic-assistant --help
ytmusic-assistant "List my playlists"
ytmusic-assistant --dry-run "Download album Showbiz by Muse"
```

**Migrating from Spotify without Premium?** Request your Account data ZIP and use the [local Spotify export importer](playlists.md#import-spotify-account-data-no-premium-or-spotify-oauth-required). Listing the export works offline; importing matches tracks against YouTube Music and merges into existing uniquely named editable playlists. Live Spotify API access is optional and subject to Spotify's Premium and app-access requirements.

To update an existing installation, run `make install`, or to skip system packages `git pull --ff-only` followed by `make update` (or `bash install.sh --skip-system`). For local development validation, use `make check`.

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
- List, import or download Last.fm loved tracks and recent history from authorized live access or local CSV; cache recognized Last.fm community genre evidence.
- Interpret musical eras using local AI and cache catalogue release years.
- Preview changes before applying them.

### Downloads

- Download individual songs, albums and playlists.
- Discover soundtrack albums from Letterboxd film exports (including pinned favorites) and Steam game sources (including local collection tags), with explicit release selection for downloads and private playlists.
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

## Documentation

- [Installation and setup](installation.md)
- [Command reference](commands.md)
- [Playlists and imports](playlists.md)
- [Audio downloads and recovery](downloads.md)
- [Local music library](library.md)
- [Configuration and privacy](configuration.md)
- [Troubleshooting](troubleshooting.md)
- [Development and maintenance](development.md)
- [About](about.md)
