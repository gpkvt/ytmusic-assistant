# YouTube Music Assistant

A local, AI-powered command-line assistant for YouTube Music on Linux. Manage playlists, search the YouTube Music catalogue, discover music, import playlists, download albums and discographies, and organize local audio and metadata using natural-language commands.

Uses local llama.cpp inference; no cloud AI account, AI subscription or API key is required. Spotify Account data imports work without Spotify Premium or Spotify OAuth. Optional [ListenBrainz taste integration](docs/configuration.md#listenbrainz-setup) supports live recent listens, love/hate feedback and offline history ZIP imports. Optional [Last.fm integration](docs/playlists.md#lastfm-history) supports loved tracks, recent history and local genre caching. [Soundtrack discovery](docs/downloads.md#film-and-game-soundtracks) uses Letterboxd film exports and Steam game sources (including local collection tags) for downloads and private playlists.

## Quick start

From a complete repository checkout, as your normal user:

```bash
make install
# Or, without GNU Make:
bash install.sh
```

Complete [YouTube Music authentication](docs/installation.md#youtube-music-authentication) and try:

```bash
ytmusic-assistant --help
ytmusic-assistant --version
ytmusic-assistant 'List my playlists'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse'
ytmusic-assistant --dry-run 'Download all songs I have ever listened to'
ytmusic-assistant --complete-albums 3 --dry-run
ytmusic-assistant --complete-all-albums --dry-run
ytmusic-assistant --recheck --dry-run
ytmusic-assistant --refresh-tag-cache
ytmusic-assistant --number-album-tracks --dry-run
ytmusic-assistant 'Show Music status'
ytmusic-assistant 'Refresh taste'
ytmusic-assistant 'Refresh Limusic taste'
ytmusic-assistant 'Refresh ListenBrainz taste'
ytmusic-assistant 'Show Taste status'
ytmusic-assistant 'Be my DJ'
ytmusic-assistant 'Generate taste tag cloud as HTML'
ytmusic-assistant 'Export monthly stats website from Limusic'
ytmusic-assistant 'Export monthly stats website from ListenBrainz'
ytmusic-assistant 'Export stats overview website'
```

The version command and help identify the installed build using the base version plus a PR suffix, for example `0.4.2+pr.88`. Release tags and package filenames retain the base version.

`make install` and `make update` install the [manual page](docs/installation.md#manual-page) (`man ytmusic-assistant`) and [Zsh tab completion](docs/installation.md#zsh-tab-completion). Debian packages also include both. Completion provides offline option, path and command-template suggestions.

For scripting, use `--json` to keep stdout machine-readable while progress and prompts stay on stderr. See [JSON output](docs/commands.md#json-output) for the result format.

Update an existing installation with `make install`, which pulls first, or with `git pull --ff-only` followed by `make update` to skip system packages. Use `make check` for development validation.

For additive MP3 copying to a local directory, USB drive or mounted NAS, use `ytmusic-assistant --sync-mp3 --destination DIR --dry-run`. See [MP3 sync](docs/library.md#fritznas-mp3-sync) for options and the legacy FRITZ!NAS helper.

## Releases

Versioned Debian packages and source tarballs are produced by the [release workflow](.github/workflows/release.yml) on matching Git tags. See [installation options](docs/installation.md#debian-package-versioned-releases) and [semantic versioning and releases](docs/development.md#semantic-versioning-and-releases). Build artifacts locally with `make release-build` from a clean committed checkout. Release packages do not contain the multi-gigabyte AI models or a bundled runtime.

## Documentation

| Guide | Contents |
|---|---|
| [Overview](docs/index.md) | Features and quick start |
| [Installation and setup](docs/installation.md) | Requirements, installer, local models, authentication, updates and uninstallation |
| [Command reference](docs/commands.md) | Examples for every supported command family, CLI flag, installer option and Makefile target |
| [Playlists and imports](docs/playlists.md) | Personal DJ, creation, recommendations, liked songs, M3U/CSV/Spotify imports |
| [Audio downloads](docs/downloads.md) | Songs, albums, ranked selections, playlists, formats, recovery and retry files |
| [Local music library](docs/library.md) | Album completion, hardlinks, tags, genres, SQLite metadata caching and locking |
| [Configuration and privacy](docs/configuration.md) | Configuration files, local state and security |
| [Troubleshooting](docs/troubleshooting.md) | Common errors and limitations |
| [Development](docs/development.md) | Makefile, tests, dependencies and documentation tooling |
| [About](docs/about.md) | Related projects and disclaimer |

## Browse the MkDocs site locally

From the repository root (the documentation targets create and use their own `.venv-docs/` virtual environment):

```bash
make docs-deps && make docs-build && xdg-open site/index.html
```

On Debian/Ubuntu, install `python3-venv` if virtual environment creation fails (`sudo apt install python3-venv`). No system pip installation or `--break-system-packages` is needed.

The generated `site/` directory is self-contained, including full-text search. Open `site/index.html` directly in your browser without a server or internet connection; keep the entire directory together if copying it elsewhere. For live editing, use `make docs-serve` and open http://127.0.0.1:8000/. Installing the optional documentation dependencies initially requires an internet connection or locally cached packages. No public deployment is configured.

See [CHANGELOG.md](CHANGELOG.md) for recent changes and [AGENTS.md](AGENTS.md) for development conventions.

## License

Released under the [MIT License](LICENSE). Dependencies and downloaded AI models have their own licenses.

Use this independent tool responsibly, with authorized access and in accordance with applicable laws and service terms.
