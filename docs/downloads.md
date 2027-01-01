# Audio downloads and recovery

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

`Download playlist` or `Download my playlist` without a name asks for a name or link; press Enter to cancel. Non-interactive and JSON runs stop and ask for a name instead. To download every playlist in your library, use `Download all playlists`, `Download every playlist` or `Download my playlists`.

To store tracks and the M3U together in a dedicated playlist directory:

```bash
ytmusic-assistant --playlist-directory \
    "Download my indie playlist"
```

### Migrate an existing local playlist

If you previously downloaded a playlist without `--playlist-directory`, you can relocate its audio and playlist file without downloading anything again. Select the most recently modified M3U/M3U8 file in `~/Music/Playlists/` (or `~/Music/playlists/`), or specify its name or exact filename.

#### Preview the most recently modified playlist

```bash
ytmusic-assistant --dry-run 'Migrate latest playlist'
```

#### Preview a specific playlist (both word orders are supported)

```bash
ytmusic-assistant --dry-run 'Migrate playlist "My Mix"'
ytmusic-assistant --dry-run 'Migrate "My Mix" playlist'
```

#### Migrate after reviewing and confirming the plan

```bash
ytmusic-assistant 'Migrate playlist "My Mix"'
```

#### Use the exact filename to distinguish M3U and M3U8 files

```bash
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

Independent local probes, catalogue reads, duplicate-size comparisons, artwork jobs and manifest checks default to the number of logical CPUs available to the process (respecting Linux CPU affinity), bounded by the available work where known. Explicit MP3 sync worker overrides and all provider pacing and per-origin ceilings remain in effect. Dependent writes and phase transitions remain serialized.

The downloader starts with the available CPU core count capped at two simultaneous workers and spaces new transfer or replacement-recording lookup admissions by at least three seconds. yt-dlp also uses one-second extractor-request spacing, a two-second pre-download delay, and at most one retry per configured HTTP, fragment and extractor retry category with a ten-second retry delay.

Enable detailed yt-dlp output and active worker messages with:

```bash
ytmusic-assistant --verbose-downloads "Download album Showbiz by Muse"
```

By default, album download plans show one row per selected album with aligned counts of tracks to check, unavailable entries and manifest-only context. The album title and its canonical folder artist identify each checking and post-processing phase. The preview does not inspect existing audio before confirmation, so the check count is not the number of missing tracks. Use `--verbose-downloads` for the previous detailed track/path preview and qualifying-release messages. Unqualified or unresolved albums are marked with a red cross on interactive terminals (plain cross or ASCII `x` when color or Unicode is unavailable); these markers do not change download eligibility or exit status.

Example verbose output:

```text
[ACTIVE 1/2] START: Sunburn — Muse
[ACTIVE 2/2] START: Muscle Museum — Muse
```

The actual number of active workers depends on the number of pending tracks.

Existing complete files do not require new download workers.

YouTube does not provide a guaranteed safe concurrency limit. Rate limits depend on the account, IP address, request volume and other factors.

On the first observed HTTP 429, the affected extractor is terminated without retrying under another authentication mode, new admissions pause for at least 120 seconds, and concurrency drops to one for the rest of the invocation. Already-admitted work can finish. A second 429 or a bot-verification challenge stops the remaining queue and preserves existing files and partial data for later retry. A private configuration-wide cooldown survives restarts: 120 seconds after an HTTP 429 and 30 minutes after a bot-verification challenge. Resuming before that deadline skips new transfers and network metadata without extending it, and continues independent local work. Bot verification is logged once per run. These are conservative local waiting periods, not proof the provider restriction has cleared; respect any longer service-specified wait. The state applies to new invocations using the same configuration, not already-running processes. The conservative limits reduce request pressure but cannot guarantee that YouTube will not rate-limit a connection. Local NAS sync is independent.

If YouTube reports rate limiting or bot verification, stop downloading and allow the restriction to clear.

Do not circumvent service restrictions.

## Download summary and retry files

If a known album, playlist or song ID cannot be resolved (including a catalogue response parser error), the tool reports its ID and a sanitized reason, defers that target and continues with independently resolvable targets. The final outcome is incomplete, and the automatic resume checkpoint retains the deferred target with its original track-only retry scope, if any. If no target can be resolved, no audio work starts. A dry run reports the same resolution problems without modifying a checkpoint. Named selections still require unambiguous resolution and ordinary confirmation.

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

File counts are unique download destinations within the run, not playlist occurrences. The derived local audio-tag cache is populated incrementally from actual embedded tags in freshly verified destinations, completed transfers, canonical reuse and completed local processing, even when network tagging is deferred. Dashboard statistics can therefore reflect new cached records during downloads; unchanged saved resume checks do not trigger extra probes just for statistics. When tagging replaces an inode, its cache record is retired only if an open descriptor confirms that no hardlinks survive. This remains a cache rather than an authoritative inventory, and an explicit tag-cache refresh is needed to reconcile older or stale records. A recovered staged file is counted separately from a new download. A resume candidate means partial yt-dlp data existed when a transfer started; it does not prove that the server accepted a resume. Retried files are those with repeated transfer attempts, an authenticated retry or observed yt-dlp retry messages. Recovery and post-processing counts can overlap the file outcomes. Duration warnings are not classified as corrupt audio. Failure reasons are short categories rather than raw subprocess logs. Unfinished/deferred tracks appear only in the not-completed count (including in JSON), not as individual issue lines. All unfinished IDs remain in the retry file. Existing collection manifests with deferred entries are retained. After a restriction stops the transfer stage or leaves its cooldown active, the run logs the reason and continues safe local collection work without network metadata requests. Complete ordinary collection manifests may be published from verified audio; manifests with deferred audio or dependent conversion/materialization are retained without probing unrelated manifest context. Deferred track processing is classified without opening unnecessary per-album progress scopes. Independent canonical hardlink work continues where it cannot prevent required later metadata tagging. Deferred metadata and dependent processing remain in the resume recipe, and the final outcome is incomplete. The structured throttle result reports observed 429 events, final concurrency limit, stopped state, stop reason, remaining invocation-local cooldown at the decision, deferred track and processing counts, and deferred manifest count. An unsuccessful post-processing operation (including tagging or MP3 conversion) is reported separately; successful audio is retained, and the run reports incomplete.

For incomplete or interrupted runs after planning and confirmation, a retry recipe is saved as `download-retry-*.json` under the application configuration directory (normally `~/.config/ytmusic-assistant/`), with permissions `0600`. The terminal prints the exact command to replay it. For example, replacing the filename with the actual reported path:

```bash
ytmusic-assistant 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
```

Use `--dry-run` to preview a retry without writing audio or retry files. New retry files (version 2) record only failed or unfinished track video IDs, unavailable entries, parent song/album/playlist IDs, selected audio format, relevant download flags and any requested album artist. On replay, only listed track IDs are eligible for transfer or post-processing. Successful tracks are not listed in the retry recipe; the current collection metadata is consulted and existing audio is inspected only to rebuild the complete M3U in catalogue order. If other required audio is missing, the existing manifest is retained and a warning is printed rather than downloading unrelated tracks. Manifest-only failures can be retried without transferring audio. Entries without a usable video ID are reported for manual resolution. If a failed track no longer appears in the collection, it remains unresolved rather than being replaced with an unrelated track. Legacy version-1 retry files still work, but because they contain only whole-target IDs, they cannot recover the original failed-track list and check the whole collection as before. Retry files are not a persistent download inventory. Catalogue contents may change since the original run. Retry files are local, contain no credentials or raw subprocess errors, and are not automatically deleted. Remove old retry files when no longer needed; never commit them. No retry file is created for a successful run, preview or declined confirmation. If the original target could not be resolved before planning, correct the request and retry it directly.

## Download Last.fm tracks

```bash
ytmusic-assistant --dry-run 'Download all my liked songs on Last.fm'
```

```bash
ytmusic-assistant 'Download the last 25 Last.fm tracks'
```

See [Last.fm history](playlists.md#lastfm-history) for live and local CSV input. Exact normalized track and artist matches are required, and album names must match when provided. Unmatched tracks are reported. Repeated scrobbles resolving to the same catalogue ID are downloaded once; separate catalogue editions and ordinary download safety remain intact. No YouTube Music playlist is created by a download command.

## Film and game soundtracks

Soundtrack discovery uses your explicitly supplied film/game preferences. The assistant does not buy or retrieve audio from Letterboxd or Steam; it searches YouTube Music and passes selected album IDs to the existing download pipeline. Use only material you are authorized to download.

### Letterboxd

Download your account export at https://letterboxd.com/user/exportdata/. Supply the ZIP directly, an extracted directory, or the relevant UTF-8 CSV. The liked-film mode reads only `likes/films.csv`; the rated-film mode reads only `ratings.csv` and filters half-star ratings. No archive files are extracted. Favorite films are distinct from likes and ratings. With a ZIP or directory, the favorites command reads the comma-separated `Favorite Films` URIs in `profile.csv` and joins them to `Letterboxd URI` in `watched.csv`, preserving profile order. Unresolved URIs are reported and skipped, without network resolution. The `Get my Letterboxd likes` shortcut reads all exported liked films, not only the four pinned favorites; `Get my Letterboxd favs and likes` combines both sources, retaining pinned order and removing duplicate normalized title/year pairs. `List`/`Show` versions list films without catalogue access. `Download soundtracks of my favorite and liked movies on Letterboxd` is the canonical combined form, also supported for private playlist creation. Letterboxd does not provide liked-song data; the assistant discovers soundtrack albums for the selected films. Alternatively provide a selected CSV with `Name,Year` headers (year may be blank). Export snapshots can be stale. No live Letterboxd API or scraping is used.

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" --dry-run 'Download soundtracks of my liked movies on Letterboxd'
```

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'Download soundtracks of movies rated at least 4 stars on Letterboxd'
```

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd-favorites.csv" 'Download soundtracks of my favourite movies on Letterboxd'
```

### Steam

Supply a selected UTF-8 CSV with `Name,AppID` headers for favorite games. For most-played selection include `playtime_forever` in minutes, or provide the unmodified JSON response from Steam's GetOwnedGames method (response.game_count and response.games with appid, name and playtime_forever). Owned and most-played modes can also use [authorized Steam API access](configuration.md#steam-setup). Most-played commands accept `Steam most played games` and `most played Steam games`, with an optional count (default 25, range 1–10,000), and exclude games with zero recorded playtime. Owned or played does not mean favorite. With the configured SteamID64, favorites commands automatically locate the matching user's local static collection cache under standard Linux Steam and Flatpak installations, preferring `userdata/<SteamID3>/config/cloudstorage/cloud-storage-namespace-1.json` over legacy `7/remote/sharedconfig.vdf`. Explicit `--steam-collections-file` accepts either format and takes precedence. The default is the system `favorite` collection; use `--steam-collection NAME` with an explicit file for an exact case-insensitive custom collection name/tag. Dynamic collections cannot be resolved from local snapshots. AppIDs are joined against an owned-games JSON/CSV snapshot supplied with `--steam-file`, or against the authorized Steam API if no snapshot is provided. Unmatched AppIDs are reported. Both local formats are undocumented snapshots and may be absent, stale or incompatible. Open Steam and sync its library before retrying; use an explicit collection file or curated CSV if necessary. No unconfigured account discovery, cloud collection scraping, visibility changes or purchases are performed.

```bash
ytmusic-assistant --steam-file "$HOME/steam-favorites.csv" 'Download soundtracks of my favourite Steam games'
```

```bash
ytmusic-assistant --dry-run 'Download soundtracks of my 25 most played Steam games'
```

### Pinned favorites and collections

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'Download soundtracks of my favorite movies on Letterboxd'
```

```bash
ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-file "$HOME/steam-owned.json" 'Download soundtracks of my favorite Steam games'
```

```bash
ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-collection Scores 'Download soundtracks of my favorite Steam games'
```

### Soundtrack playlists

Use the same sources and explicit album selection to [create a private soundtrack playlist](playlists.md#soundtrack-playlists).

### Selection and limitations

Short commands such as `Get my Steam favs`, `Get my Letterboxd favs`, `Download my Letterboxd favs soundtracks` and `Download soundtracks of my Steam favs` route directly to soundtrack downloads, while `List my Steam favs` and `List my Letterboxd favs` list the source titles. Steam favorites automatically use the matching configured account's unique local cache when available. Otherwise interactive non-JSON commands prompt for a source path; noninteractive and JSON commands require the matching file option. When a source is missing, the CLI prints the official [Letterboxd export](https://letterboxd.com/user/exportdata/) or [Steam Cloud files](https://store.steampowered.com/account/remotestorage) link, explains the local file fallback and (for Steam) links to [API key registration](https://steamcommunity.com/dev/apikey). Steam Cloud availability depends on the client and account; the legacy file may not be present. Username-only favorites retrieval is not supported: Letterboxd restricts personal-project API access and Steam's owned-games API has no library-favorites field. No unconfigured private account is discovered automatically. List commands show source titles without YouTube Music authentication or local AI. Letterboxd exports and complete local Steam inputs make no source-service requests. Steam collection files without a game metadata snapshot require authorized live access to game details. Download and playlist creation commands require YouTube Music access; dry-run shows bounded catalogue album candidates and performs no selection, writes or downloads. Candidates require a matching title prefix, a soundtrack/score marker, a valid catalogue ID, album credits and at least five distinct valid track video IDs not marked unavailable. Shorter releases are omitted before selection, including in dry runs and playlist discovery; the displayed count is the qualifying distinct track count, not a guarantee of downloadability. Explicit language-specific/localized editions and orchestra/orchestral/philharmonic labels in the edition suffix or album artist credits are excluded. Remaining candidates for each source title are ranked lexicographically by Original Soundtrack (including OST), Deluxe, then Remastered; only the highest-ranked candidates survive. Original scores remain eligible when no original soundtrack qualifies. Equal preferences are not broken by popularity or album length. Language and edition detection is based on catalogue labels, not audio inspection; unlabelled variants may still appear. Ordinary downloads and saved retries are unaffected. Common cover/tribute markers are excluded, but these checks cannot prove official status, correct composer or the identity of same-title films/games. Film years inform search and are displayed, not required to equal an album release year. Unconventionally titled soundtracks may be missed.

In a non-preview download, the sole eligible soundtrack album for a film or game is selected automatically and announced. If multiple candidates remain, select one or several numbered candidates per title (comma-separated), press Enter to skip, or type q to cancel the entire selection. Playlist creation still requires explicit selection even for a single candidate. `--yes` does not bypass a candidate-choice prompt. The ordinary download or playlist preview and confirmation then apply, respecting `--yes` for the final confirmation only. Duplicate album IDs are collapsed; distinct editions remain selectable. There is no persistent source history or download inventory. Keep private exports outside the repository. Input limits: 16 MiB per CSV/JSON/VDF, 128 MiB per Letterboxd ZIP, 10000 distinct titles.


Automatic download checkpoints are private version-3 recipes. Start `ytmusic-assistant` normally in an interactive terminal to choose from all valid download and maintenance checkpoints, or use `--resume` explicitly. The newest is listed first; Enter chooses it, another number selects that checkpoint, and 0 cancels. Noninteractive `--resume` selects the newest. The normal confirmation still applies. Use `--no-resume` (alias `--no-resume-notice`) to start without loading or announcing a checkpoint. Explicit commands and noninteractive input are not overridden. Managed checkpoints are atomically updated in place, validated before publication, retained on interruption and removed when work completes. A checkpoint write failure blocks new audio changes; declining a resumed download preserves the saved recipe. A managed recipe is accompanied by a private `download-resume-*.work.jsonl` journal, saved in the same configuration directory. Keep both files together. Each completed scan-tag read, catalogue search/album detail, release selection, resolved target and successful track-processing unit is journaled and synced before proceeding. The original phase sequence, completed phases and their outputs are retained. The saved furthest-reached phase never moves backward when an earlier phase is revisited; the live display still identifies the actual active phase. On managed selected-target replay the original pending recipe is preserved until the entire queue and completed processing marks have been reconstructed. Interrupting revalidation or earlier track checks repeatedly cannot replace it with a partial reconstruction or erase later valid work. Stale or missing files still require ordinary verification and recovery. The next unfinished phase is entered directly, rather than replaying the completed phase loops: local scan aggregates, loose-song release hints, verified candidate albums and selected releases can be restored as whole snapshots. During unfinished discovery, a quick library path/identity signature check invalidates a changed scan; after selection, canonical album completion restores its candidate index without a library scan and independently verifies each actual hardlink candidate on use. Target resolution restores completed target counts and submits only unsaved or failed targets. Once track checking or transfers have begun, available saved track work takes priority over missing plans and unavailable catalogue entries: unresolved targets remain in the recipe for a later retry instead of restarting resolution before committed transfers. When no saved available work remains, unresolved targets are resolved normally. A missing canonical reuse index is reported and omitted rather than restarting library discovery. New checkpoints preserve original queue membership for completed transfers, so verified restored decisions contribute to the resumed count but not fresh throughput or ETA. Successful in-flight workers that finish during Ctrl+C are checkpointed after they drain. If only some local releases could be discovered, their downloads can finish first; remaining discovery parameters stay in the journal and are restored to the recipe afterward, without repeating completed selected releases. Old journals cannot recover queue membership or catalogue plans that were never saved; missing or changed records require safe revalidation or resolution. Track checking restores saved destinations and pending transfer decisions inline while reconstructing the queue. An unchanged nonempty regular file with matching device, inode, size, nanosecond mtime and ctime is accepted from its committed per-run journal decision without a second audio probe or separate revalidation phase. Changed, missing, unsafe and unsaved destinations undergo ordinary audio and duration verification. This avoids repeated decoding but cannot detect corruption without a change in filesystem identity or timestamps. Fresh destination probes across albums and manifest-only context validation run with up to four concurrent local workers, showing active tracks and completed checks in the shared progress display. Multiple known-ID catalogue targets are resolved concurrently using up to four isolated browser-authenticated clients; named selections and unsupported clients retain sequential resolution. Filename repairs and canonical hardlink publication remain serialized, and manifest context is checked after selected audio writes to preserve ordering and avoid races. The journal remains read-only during inline restoration on the owning thread. All saved and fresh checks, filename repairs and canonical reuse decisions finish before transfers begin. Transfers finish before audio processing begins. Workers remain parallel within their respective phases, and completed phase checkpoints and the durable high-water mark are preserved. The terminal shows the current phase in a single full-width progress area, with the phase ordinal in the overall footer and the phase-local rate graph above. A pending transfer still checks whether its audio already exists before fetching, and the entire transfer stage is skipped when none remain. Existing audio and partial transfers are revalidated, completed post-processing is reused only for unchanged validated destinations, and identical completed manifests need not be rewritten. An in-flight item that had not committed its journal record can be retried after a crash. The journal stores only required musical fields, safe relative library locations and freshness stamps, is locked against concurrent replay, and is removed with the recipe on completion. Initial unresolved natural-language requests still cannot be saved before catalogue IDs are known; older checkpoints without a journal retain their original fallback behavior. Dry runs never open a writable journal.
