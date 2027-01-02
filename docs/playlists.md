# Playlists and imports

## Catalogue search

```bash
ytmusic-assistant 'Search for die drei fragezeichen'
ytmusic-assistant 'Search albums for die drei fragezeichen'
```

Standalone search queries YouTube Music directly, returning a mixed list of catalogue candidates or a filtered list of songs, videos, albums, artists or playlists. It requests up to 50 candidates and displays real returned titles, credits and links where a valid identifier is available. It uses existing authentication but no local model and performs no playlist writes or downloads. Results are not exhaustive. Use `--json` for a structured result.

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
ytmusic-assistant "List playlists with numeric IDs"
```

These commands retrieve the entire authenticated YouTube Music library playlist list (all pages via `get_library_playlists(limit=None)`), print one title per entry in the order returned by YouTube Music, and display the total playlist count. The `with numeric IDs` variant prefixes each row with a 1-based numeric reference in that same order, allowing duplicate titles to be selected unambiguously. Same-name entries remain separate. No AI inference, confirmation or playlist writes are needed. The list is limited to playlists returned by the authenticated library API, not every public playlist on YouTube. For local Spotify exports, use `List playlists from "path/to/export.zip"` instead. Numeric references are 1-based positions in the current listing; list them again just before merging if playlist order may have changed.

### Personal DJ

```bash
ytmusic-assistant 'Refresh taste'
ytmusic-assistant 'Be my DJ'
```

The DJ picks the theme for you. It reads your saved Last.fm, ListenBrainz and Limusic taste profiles, up to 500 YouTube Music likes and your recent YouTube Music plays. It then groups favorites whose YouTube Music song radios share artists, and builds one playlist from each group. Songs that appear in several of those radios rank highest. Every fifth song is one you already know, as far as songs are available, with at most two songs per artist in a playlist.

- `Refresh taste` is optional but improves the result; the DJ never refreshes a service itself. Without saved profiles it uses YouTube Music likes and plays only.
- Known disliked songs are left out, and artists with several disliked songs rank lower. YouTube Music reports dislikes in the recent history only, so older ones can be missed.
- Songs from your ten latest DJ playlists are not offered as new again. The DJ recognizes these by their `DJ YYYY-MM-DD:` title, so renaming or deleting one makes its songs available again.
- Each playlist gets a made-up name, for example `DJ 2027-01-02: Neon Afterglow – Muse, Placebo`. The name does not describe a mood or genre. Names already in your library are skipped.
- "New to you" means not found in the sources above. It is not a complete listening history.
- YouTube Music changes its radios on every request, so a preview and a later run select different songs.

All playlists are previewed together and created as unlisted after one confirmation. Existing playlists are not changed. To keep a set offline, use `Download playlist` with its title.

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

#### Bidirectional playlist synchronization

```bash
ytmusic-assistant --dry-run 'Sync playlists bidirectionally with YouTube Music'
```

Synchronize uniquely named local M3U/M3U8 playlists and editable YouTube Music library playlists additively. Each side retains its existing order and occurrences; missing occurrences are appended, not deleted or reordered. Albums, ambiguous collections, system/read-only playlists, unsafe names and unresolved local recordings are excluded. Existing local manifest bytes are backed up in a private sibling directory before atomic updates; new local playlists are marked and created without overwriting existing files. Missing online tracks use the ordinary song downloader and its checkpoints, with fresh metadata and file checks before publication. Matching is metadata-based, not proof of recording identity. Use --dry-run for a read-only preview, --yes to approve, and --json for counts. If interrupted, resume incomplete audio downloads, inspect any uncertain online writes, then rerun the sync to recompute differences. No automatic replay of remote mutations, deletion propagation, audio upload, or cross-service writes. Spotify and other integrations retain their existing read-only import/history workflows.

#### Add local library playlists to YouTube Music

```bash
ytmusic-assistant --dry-run 'Add all local playlists to YouTube Music'
```

```bash
ytmusic-assistant 'Add all local playlists to YouTube Music'
```

```bash
ytmusic-assistant 'Add local playlist "Playlists/My Mix.m3u8" to YouTube Music'
```

Discover M3U/M3U8 files recursively under `~/Music` without following linked directories. Newly generated manifests contain an M3U comment identifying the collection: `#YTMUSIC-ASSISTANT-COLLECTION:album` or `#YTMUSIC-ASSISTANT-COLLECTION:playlist`. A unique valid marker takes precedence over filenames and layout, including dedicated playlist folders using M3U. Older unmarked collections use the shared Playlists directory, top-level playlist layout, conventional nested same-folder album manifests (including legacy generic album manifests), and other nested path and embedded album evidence. A playlist may contain only one album; album tags alone do not turn an explicitly classified playlist into an album. Uncertain legacy layouts and conflicting or invalid markers are skipped and reported separately from albums. No old manifests are rewritten by import. Select one actual playlist by exact normalized title or library-relative filename; to intentionally convert an excluded collection, use the existing explicit file import. Bulk imports reject duplicate eligible destination titles, unsafe or unreadable manifests, HLS streams, more than 100,000 discovered manifests or 10,000 eligible playlists, more than 100,000 entries per playlist or 250,000 entries overall. Each manifest is limited to 16 MiB. UTF-8, BOM-marked UTF-16 and legacy Windows-1252 M3U are supported.

The assistant matches existing supported local audio by embedded title/artist, preferring album evidence where available, with EXTINF title/artist fallback. Missing, remote or outside-library entries are unmatched; no external file is opened. Catalogue matching is not verified recording identity. New same-name destinations are unlisted; existing unique editable destinations retain visibility and contents. Repeated source occurrences are preserved and existing matched video-ID occurrences count toward the desired total. New additions follow source order, subject to destination playlist settings. Empty playlists are skipped. There is no audio upload, AI inference, local audio or manifest change, or remote removal. The normal confirmation is per playlist unless `--yes`; `--dry-run` previews without writes, and `--json` returns aggregate outcomes. All source manifests, destination names and catalogue matches are checked before publication; each destination and manifest is checked again. An uncertain write stops the batch; inspect the destination before retrying. Re-running matches and counts existing entries again, not a blind automatic resume. Explicit file imports, including files outside the library, still use the existing `Import "path" as "name"` syntax.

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

## Last.fm history

With [Last.fm API setup](configuration.md#lastfm-setup), list loved tracks or recent completed scrobbles, create private playlists and download matching music. Recent history retains repeated plays and excludes the currently playing track. Loved tracks are retrieved with pagination. Since December 1, 2026, the API key owner needs Last.fm Pro for live history reads unless separately authorized; no session password is needed. Local CSV listing does not require Pro or a key.

```bash
ytmusic-assistant 'List the last 25 Last.fm tracks'
```

```bash
ytmusic-assistant --dry-run 'Create a playlist based on the last 25 Last.fm tracks as "Recent listens"'
```

The existing import preview, confirmation, catalogue matching and safe merge behavior apply. Newly created destinations are private; existing public destinations are rejected. Recent history preserves intentional repeats; loved tracks do not require repeat preservation.

### Local CSV history

Supply a user-provided UTF-8 CSV with headers `artist,title,album` (album is optional; `track` is an alternative to `title`). For recent history put the newest completed plays first. For loved-track commands provide a CSV containing only loved tracks. The application cannot infer loved status from arbitrary history exports. Keep files outside the repository.

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-recent.csv" 'List the last 25 Last.fm tracks'
```

Local listing makes no network requests. Explicit `Refresh taste from all my Last.fm tracks`, `Refresh taste from the last N Last.fm tracks` and `Refresh taste from all my loved tracks on Last.fm` also support CSV input and save separate all-time, recent and loved aggregate [taste profiles](library.md#musical-preferences-and-local-caches). Creation and downloads still need YouTube Music access. [Genre cache warming](library.md#lastfm-genre-cache) requires Last.fm metadata access even with local history.

## Soundtrack playlists

Create a private YouTube Music playlist from selected film or game soundtrack albums. All sources described in [film and game soundtracks](downloads.md#film-and-game-soundtracks) are supported.

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'Create a playlist from soundtracks of my favorite movies on Letterboxd as "Film Scores"'
```

```bash
ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-file "$HOME/steam-owned.json" 'Create a playlist from soundtracks of my favorite Steam games as "Game Scores"'
```

Omit the quoted destination to use `Letterboxd Soundtracks` or `Steam Soundtracks`. Discovery omits albums with fewer than five distinct catalogue tracks with valid video IDs not marked unavailable, explicitly language-specific editions and orchestral releases. Only the highest preference tier survives (Original Soundtrack/OST, then Deluxe, then Remastered); see the soundtrack download guide for limitations. Select albums explicitly even with `--yes`; dry runs display candidates without selecting or writing. Selected album details are rechecked and their actual available video IDs are used in catalogue order, without re-searching titles or substituting recordings. Duplicate video IDs are skipped; distinct recordings with the same title remain eligible. The existing verified import writer creates a private playlist or merges missing IDs into a uniquely named editable private/unlisted destination. Existing visibility and entries remain unchanged. No audio is downloaded by playlist creation. Unavailable tracks are reported, and a changed album aborts before playlist writes.

### Delete duplicate YouTube Music playlists

Preview exact duplicate groups:

```bash
ytmusic-assistant 'Delete duplicate playlists' --dry-run
```

Delete after reviewing the preview:

```bash
ytmusic-assistant 'Delete duplicate playlists'
```

A playlist is considered a duplicate only when both its normalized title and its complete ordered track-ID sequence exactly match an earlier library entry. The first copy is kept. Different titles, different track contents, system playlists and non-editable copies are not deleted. The command rechecks both copies and their edit permissions immediately before each deletion, then verifies that the deleted playlist disappeared from the library. It stops on any uncertain API result; inspect the library before retrying. Use `--yes` to skip the confirmation or `--json` for structured counts.

Playlist writes are verified with up to three read-only fetch attempts to tolerate transient API failures or delayed indexing. A failed verification never triggers an automatic repeat of the write; inspect the playlist before retrying manually.
