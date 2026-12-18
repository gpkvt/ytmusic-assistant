# Local music library

## Complete albums from your local music library

### Preview albums with at least three distinct songs in ~/Music/

```bash
ytmusic-assistant --complete-albums 3 --dry-run
```

### Download qualifying albums after confirmation

```bash
ytmusic-assistant --complete-albums 3
```

### Choose between competing releases manually

```bash
ytmusic-assistant --complete-albums 3 --select-albums
```

### Apply without confirmation

```bash
ytmusic-assistant --complete-albums 3 --yes
```

### Natural-language equivalent

```bash
ytmusic-assistant 'Download every album that has at least 3 songs in ~/Music'
```

This mode reads embedded metadata from local audio files recursively using ffprobe. It discovers albums using artist/album tags and exact catalogue song searches for loose tracks without usable album metadata, then checks each real album's track list against local titles and artists throughout the library. It counts distinct matching normalized titles within each album, not copies, alternative encodings, hardlinks or duplicate catalogue rows. Hidden files, symlinks, incomplete downloads and unreadable files are excluded; absent or ambiguous artist/album tags may prevent discovery. Catalogue singles and EPs explicitly labeled as such are excluded.

Qualifying releases with different local-song evidence are downloaded separately. Competing editions of the same artist/title or same-artist releases backed by the identical set of local song titles are grouped, with one release selected by the existing local commercial-success ranker. This ranking is an estimate based on musical knowledge, not verified sales/chart data. Use `--select-albums` to choose one of the alternatives manually. Unresolved catalogue searches or rankings are reported and skipped. Local tags and the bounded catalogue searches cannot guarantee exhaustive discovery, and title/artist matches cannot guarantee recording or edition identity. No persistent inventory is created.

The existing download pipeline is reused, including authentication, format options, dry-run, confirmation, metadata, album directories and M3U generation, validation/resumption and retry files. Existing valid files in the chosen album directory are reused; a copy only present in a different directory is not automatically moved, linked or reused across albums. No existing playlist or separate recording is removed. Local tags are read only during discovery. This mode requires authenticated YouTube Music catalogue access; local AI is used for competing release rankings and existing metadata fallback.

## Complete all discoverable albums with canonical hardlinks

```sh
ytmusic-assistant --complete-all-albums --dry-run
```

```sh
ytmusic-assistant 'Complete all albums' --yes
```

Complete every discoverable album represented by at least one distinct local song, retaining separately named qualifying releases and choosing among competing editions of the same artist/title with the existing ranker or `--select-albums`. Catalogue singles/EPs, unresolved or ambiguous album discoveries remain excluded; this is not an exhaustive discography download. Album folders are canonical. Before downloading a missing track, consider existing local paths only when fresh embedded album, album-artist, song, performer, track/disc position and known catalogue duration agree and audio integrity passes. Multiple candidate files must share an inode or be byte-identical with matching filesystem attributes; otherwise use the normal download path. This is conservative metadata-based reuse, not verified recording-ID identity. Existing destination paths (including dedicated playlist copies) are relinked from the canonical album only after full byte and attribute comparison; different recordings, playlist paths, and audio contents are preserved. Hardlinks share an inode and have no directional pointer. Unsupported filesystems, incompatible formats or incomplete metadata may require separate downloads; shared files are not retagged by this command. Do not combine with `--convert-mp3`, `--overwrite-tags` or `--playlist-directory`; use the normal download format setting or `Complete all albums as mp3`. Preview is read-only and lists catalogue candidates, not a confirmed link count; confirmed runs report reused, relinked, already shared and different copies. Rerun the same command to re-evaluate link candidates after partial failure. Normal download retries remain supported but do not perform the all-albums relinking pass.

Album completion remembers red-cross discovery exclusions in the private SQLite `album_exclusions` table (`album-exclusions.sqlite3`). Normal runs skip matching unexpired entries before catalogue requests; `--recheck` bypasses them and refreshes the outcomes. The standalone `--recheck` shortcut means `--complete-all-albums --recheck`; it can also accompany `--complete-albums N` or the corresponding natural-language command. Negative catalogue results expire after seven days; lookup and ranking errors expire after one hour. Scope keys include the threshold and completion mode, insufficient-overlap entries also depend on a digest of current local title/artist evidence, and ranking failures depend on the set of competing catalogue IDs. Explicit album selection bypasses ranking exclusions. Successful rechecks remove the corresponding exclusions. The cache stores only normalized names, fixed reason codes, scope, evidence digest and timestamps, capped at 100,000 rows, not audio paths, credentials or download outcomes. Dry runs read but never modify this cache; `--recheck --dry-run` bypasses it without writing. Actual download, audio integrity and filesystem failures remain retryable and are not blacklisted. The `album_exclusions` JSON result reports skipped and saved counts. Inspect saved rows with `Browse database album_exclusions` or `Search database album_exclusions artist:NAME`. No previous terminal logs are imported.

## Number existing album filenames

```sh
ytmusic-assistant --number-album-tracks --dry-run
```

```sh
ytmusic-assistant --number-album-tracks
```

Use embedded album, title and track tags; no catalogue lookup or guessing. Only regular, visible files in a directory matching their sanitized album name are eligible. Files without valid track metadata, ambiguous disc numbers on multi-disc albums, unreadable files and filename collisions are skipped. Single-disc files use `01 - Title.ext`, multi-disc files use `01-01 - Title.ext`; larger track totals determine padding. Original audio bytes, tags, extension, directory and inode are preserved. Local M3U/M3U8 manifests under the music directory are updated before old names are removed, preserving order, repeated entries, comments and relative/absolute paths. Readable hardlinked, in-library symlinked and non-owned playlists are inspected without rewriting them; tracks they reference or reference through audio symlinks are protected and skipped, while unrelated tracks can be renamed. UTF-8, BOM-marked UTF-16 and legacy Windows-1252 M3U text are supported and preserved. Unreadable/unsupported playlists or playlist links outside the music directory still stop the operation before old names are removed, with a specific diagnostic. A failed/interrupted run can leave both names linked to the same inode; rerun to finish. Back up your library, avoid concurrent downloads/player edits, and rescan external players such as Limusic after renaming. External playlist files and player databases are not modified. The command operates offline and uses a read-only tag cache; optionally refresh the derived cache afterwards. Existing numbered tracks are recognized during future downloads when their filename and embedded title/track metadata agree. New downloads otherwise retain the ordinary layout until explicitly numbered.

## Hardlink identical local files

### Preview the complete plan without modifying files

```bash
ytmusic-assistant --hardlink-identical --dry-run
```

### Apply after confirmation

```bash
ytmusic-assistant --hardlink-identical
```

### Apply without confirmation

```bash
ytmusic-assistant --hardlink-identical --yes
```

### Natural-language equivalent

```bash
ytmusic-assistant 'Hardlink all identical files'
```

This explicit offline operation recursively scans visible, nonempty regular files owned by the current user in `~/Music/`, including audio, artwork and playlist files. Hidden directories/files, symbolic links, special files and recognizable partial/temporary downloads are excluded. Candidates must be on the same filesystem and match in size, SHA-256, full byte comparison, file mode, ownership and extended attributes (including ACLs). Existing links are reused when possible; different recordings or tags are never considered identical merely because the song title or audio matches. No YouTube Music authentication, AI, FFmpeg or additional packages are needed.

Every filename, directory and playlist reference remains in place. Before replacing a duplicate directory entry, the tool creates a temporary hardlink and revalidates the original files. Failures leave the affected file unchanged. Reports include planned or completed links, existing links and logical duplicate bytes potentially freed; actual allocated disk-space savings depend on the filesystem, existing links, snapshots and compression. No persistent inventory is created. Dry-run reads files but does not create links or write a cache.

**Important:** Hardlinked paths share one inode, including timestamps and metadata; in-place writes through any name modify all linked names. The selected source's timestamps are shared by all new links. Existing linked files outside the library may share this inode as well. Finish other library maintenance, especially `--refresh-genres`, before hardlinking: genre-only refresh deliberately skips multiply linked files, and atomic replacement by other tag editors may split links again. Back up the library, avoid concurrent downloads or edits, and rerun after changes if desired. This option is separate from ordinary downloads, whose layout and deduplication policy are unchanged.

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

## Genre detection

Genre lookup is primarily performed per album rather than per song. Existing nonempty valid genre tags are preserved during ordinary downloads unless `--overwrite-tags` is requested.

1. Explicit local genre corrections, when configured.
2. Genre supplied by YouTube Music, where available.
3. Recognized Last.fm community album tags when available, followed by MusicBrainz release-group genre.
4. Constrained local language model classification using album metadata, release year, available track titles, descriptions, catalogue genre evidence and Last.fm or MusicBrainz artist genre hints.
5. Artist genre as a labeled fallback if the model abstains; otherwise leave unknown genres unchanged.

The local classifier chooses up to three labels from a compact built-in genre taxonomy plus catalogue evidence. Aliases are normalized and invented labels rejected. The taxonomy is curated, not an exhaustive copy of the MusicBrainz genre database. AI-generated genres remain estimates. Cached inferred results are versioned and associated with the identifiable local model, evidence and a qualitative confidence category, not a model-reported probability. Inferred results are reconsidered after 30 days or on a model change; unidentified external local server models do not reuse persistent inferred results. Verified catalogue entity lookups remain cached, and failed lookups expire after seven days. The older cache is preserved; new classification keys avoid reusing obsolete AI results.

### Refresh genres throughout the local library

#### Preview proposed genre changes throughout ~/Music/

```bash
ytmusic-assistant --refresh-genres --dry-run
```

#### Apply after confirming

```bash
ytmusic-assistant --refresh-genres
```

#### Explicitly skip confirmation

```bash
ytmusic-assistant --refresh-genres --yes
```

#### Natural-language equivalent

```bash
ytmusic-assistant 'Refresh genres'
```

This mode reads local audio tags, groups files by album and artist, and reclassifies existing genres including already-tagged files. Uncached releases that need local AI are queried in batches of four distinct album/artist contexts by default (`--genre-batch-size N` allows 1–128; fewer at the end, for oversized prompts or exceptionally large pending groups); tracks of the same release share the classification. Catalogue and manual results bypass inference. MusicBrainz and Last.fm retain their existing request limits and cooldowns. Local genre inference uses temperature zero in both single-release and batch requests; other AI tasks retain their previous temperature. Batch results are validated by numbered release ID and each release's allowed vocabulary; missing or ambiguous rows retry individually. Previously inferred genre-cache records use the older classifier version and are reconsidered when needed; catalogue and manual results retain their existing priority. Cache writes and verified audio edits remain sequential. It does not require YouTube Music authentication, download tracks, rename or move files, modify playlists, convert codecs or refresh other musical metadata. MusicBrainz is optional; the local model may start for inference. Dry-run does not change audio or playlists and uses an in-memory copy of the genre cache, but model setup may create its normal local logs or model-path setting. Uncertain genres remain as they were.

The implementation stages genre-only stream-copy remuxes with FFmpeg, compares the non-genre tags exposed by ffprobe, stream properties, chapters and encoded stream hashes before replacing files. Files that cannot pass verification or are not owned by the user are left unchanged and reported as failures. Multiply linked, user-owned regular audio files are deliberately preserved and counted as `skipped_hardlinks`, not failures, in both real runs and previews. These paths bypass genre classification and remuxing (their tags may still be read for album context). A run with only intentional hardlink skips succeeds; genuine verification/write errors still fail. Hidden directories and symbolic links are not traversed. File mode and modification time are preserved; container layout and muxer-generated technical duration tags may change, and unexposed container metadata cannot be guaranteed. Back up the library before a bulk edit. A genre-source tag already stored in the file is deliberately left alone in this mode. This is not a bit-for-bit container edit. The command summarizes changes, unchanged/unknown files, intentional hardlink skips, and failures. Avoid concurrent library changes while refreshing.

### Manual genre corrections

Create a private `genre-corrections.json` in the configuration directory (normally `~/.config/ytmusic-assistant/`). Use exact artist and album names, with an empty album for an artist-wide default. Album-specific corrections take priority. For example:

```json
[
  {"artist": "Example Artist", "album": "Example Album", "genres": ["Shoegaze", "Indie Rock"]},
  {"artist": "Example Artist", "album": "", "genres": ["Alternative Rock"]}
]
```

Corrections are read at resolver startup, do not expire and may supply genres outside the built-in vocabulary. They affect new or explicitly refreshed genre tags; ordinary downloads still preserve valid existing tags. Keep this personal file out of Git.

### Last.fm genre cache

[Configure Last.fm](configuration.md#lastfm-setup) to automatically consult its read-only community tags when enriching genres. Album and artist names must match the returned entity. Only labels recognized by the built-in genre taxonomy are retained; personal tags, moods and arbitrary text are not accepted as genres. These are community-supplied hints, not verified recording identities, release dates or commercial rankings. Album tags are preferred; artist tags guide album classification rather than proving the album genre.

Warm the existing `genres.sqlite3` cache from your listening history without touching audio or playlists:

```bash
ytmusic-assistant --dry-run 'Cache the last 100 Last.fm tracks'
```

```bash
ytmusic-assistant 'Cache all my loved tracks on Last.fm'
```

The command deduplicates artist and album lookup targets, uses shared terminal progress and the existing SQLite writer lock, and persists normalized genre evidence with provenance. It needs no YouTube Music authentication or model. Positive Last.fm records expire after 30 days and successful empty tag results after seven days. Transient errors and mismatched responses are not persisted as negative results. On service failure, a five-minute cooldown avoids repeated requests; successful entries remain reusable. Dry runs use an in-memory cache and still perform authorized read-only lookups. Progress shows the last resolved artist or artist and album with its recognized genres or lookup outcome. The final summary separates newly recognized genres, valid empty results, cached results, unavailable entities, identity mismatches, malformed responses, request failures and cooldown skips. Unavailable entities and valid empty results are not errors; failed or rejected lookups identify the affected entity without logging raw responses or credentials and cause a nonzero exit. Failed requests and cooldown skips remain retryable.

```bash
ytmusic-assistant 'Search database genres source:lastfm' | jq '.rows'
```

No raw scrobble history, credentials or download inventory is stored. To stop new metadata requests, set `metadata` to false in the private configuration; cached results may still be reused. Without live access, existing cache entries, MusicBrainz and local classification remain available.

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
- Two-second minimum spacing between request starts, shared by assistant processes running as the same Linux user.
- No blocking retries after HTTP 503 or HTTP 429.
- A shared five-minute non-blocking cooldown after a failed request, extended by a longer valid Retry-After header.
- Cached results or local model classification as fallback.

The socket timeout is not a guaranteed overall request deadline. MusicBrainz and Last.fm share separate per-provider request locks and monotonic cooldown deadlines in a private per-user, per-boot Linux runtime directory under `/tmp`. They serialize requests across processes and configuration directories without holding the SQLite writer lock. Last.fm history, tag and identity requests share the same gate, including dashboard requests. Busy or cooling-down providers fall back or report a retryable error instead of waiting through long cooldowns. Live preview requests also respect the gate and may update temporary pacing state, but never write persistent metrics or genre caches. These limits cannot control requests from other users, machines or applications.

An unavailable MusicBrainz service should not prevent music downloads.

## Audio tag cache and database locking

The assistant stores metadata read from existing local audio in `audio-tags.sqlite3`, under `${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant/`. It caches title, artist, album artist, album, genre, date, track/disc numbers and other merged audio/container tags exposed by ffprobe. Common fields have dedicated SQL columns; the complete normalized tag dictionary is stored as JSON. Title, artist/album and genre indexes support future SQL queries.

```bash
ytmusic-assistant --refresh-tag-cache
ytmusic-assistant --refresh-tag-cache --dry-run
ytmusic-assistant 'Refresh audio tag cache'
```

The explicit refresh scans visible, supported local audio under `~/Music/`, reuses valid entries, probes new or changed files, and removes stale inode rows after a successful scan. It reports cache hits, probes, removed rows and failures. The command needs neither account authentication nor local AI. Preview reads an existing cache read-only and keeps newly read tags in memory; it does not persist them.

Album completion, genre refresh, metadata tagging during downloads and local playlist imports reuse this cache where eligible. The first scan still requires ffprobe. Each lookup checks device, inode, size, modification time and change time against the actual file; hard-linked names share an inode entry. File replacements or edits invalidate the old signature. Stale rows may remain until an explicit refresh, and recorded paths are representative rather than a complete list of aliases. Only existing audio files supply cached tags; the cache is not a download inventory or a substitute for checking file existence and integrity. Genre-only remux verification always reads actual stream properties, not cached values. If the optional cache cannot be accessed, ordinary metadata consumers fall back to probing audio directly; explicit refresh reports failures.

### SQLite cache inspector

Browse the existing cache contents without starting the local model, connecting to YouTube Music or changing the music library. These commands do not refresh, create or populate a missing database. Use `--refresh-tag-cache` separately when current local audio metadata is needed.

| Table | Database | Contents |
|---|---|---|
| `audio_tags` | `audio-tags.sqlite3` | Cached metadata, representative path, file identity, freshness attributes and complete tag JSON |
| `genres` | `genres.sqlite3` | Cached genres, source, key and check time |
| `genre_evidence` | `genres.sqlite3` | Genre inference evidence, model identity, classifier version and confidence |
| `release_years` | `release-years.sqlite3` | Catalogue identifiers, cached release years and check times |
| `request_metrics` | `request-metrics.sqlite3` | Aggregate request attempts, elapsed observation time and invocation counts |
| `taste_profiles` | `taste.sqlite3` | Private aggregate source/scope taste snapshots |
| `album_exclusions` | `album-exclusions.sqlite3` | Temporary negative album catalogue lookup knowledge, scoped by discovery phase and completion settings |

#### Catalogue and technical status

```bash
ytmusic-assistant 'Catalog status'
ytmusic-assistant 'Technical status'
ytmusic-assistant 'Music status'
```

The catalogue status reports distinct normalized artist names, song title/credit pairs, album credit/title/year groups, distinct semicolon-separated genre names, classified album/artist cache keys, source counts and known release-year IDs. These are stored snapshots and approximate name-based identities, not counts of verified unique recordings or the full remote catalogue. Genre-cache keys can refer to the same entity across providers; counts are separate from audio-tag counts and should not be added together.

Technical status (also included in music status) adds per-field tag completeness, combined core-tag presence (title, artist, album, genre, date, track), plausible four-digit year prefixes, evidence confidence counts and artwork coverage. Percentages use cached audio records as their metadata denominator; a zero denominator gives null. Completeness is not correctness. Artwork checks only cached canonical artist/album folders under ~/Music and counts existing nonempty regular image files with conventional names; it does not decode them, count sidecar attribution as an image, or scan the full library. Missing or inaccessible candidate folders are reported separately.

Request metrics are collected for MusicBrainz metadata, Last.fm tags/identity/history, artwork HTTP attempts, and local AI CLI/server inference. ListenBrainz history and feedback requests are also measured. All actions use the same aligned report fields and units. Observed attempts/minute is 60 times the number of measured intervals divided by their summed duration, based on consecutive same-action request starts within each invocation; isolated attempts cannot establish a rate. Separate average/minimum intervals, average operation duration, observed spans, total attempts, detailed and legacy attempts, invocation counts and fixed outcome categories are reported. Concurrent requests and independently running invocations are not a single combined provider timeline. HTTP exceptions are counted by status code; Last.fm API errors by numeric code. Completed means the measured operation returned normally, not necessarily valid catalogue metadata or model output. Legacy counts and spans remain intact; unavailable historical intervals, outcomes and durations are not reconstructed. The configured shared MusicBrainz interval is 2.0 seconds (30/minute), and shared Last.fm spacing is 1.2 seconds (50/minute across history, tags and identity, not a provider quota). Artwork retains per-origin concurrency limits; local inference has no artificial request rate limit. Metrics include application-level retries, not redirects, cache hits, YouTube Music API internals or yt-dlp internals. Metrics are saved once on CLI exit, including handled interruptions, with no request URLs, payloads, account names or music identifiers. Dry runs and genre benchmarks do not persist measurements. Set YTMUSIC_METRICS=0 to disable future collection; existing aggregates remain readable. An absent metrics cache is reported as missing, not zero historical traffic.

Status returns the same table/status structure as inspection with an additional stats object (null for missing caches). No status command creates a cache, performs network requests, starts a model or takes the writer lock. For a human-readable view, use `Show Catalog status`, `Show Technical status` or `Show Music status` (including the existing aliases). The same data are rendered as plain text with headings, counts, coverage, request rates and explicit missing-cache notices. All metric rows share one value column, using Unicode display-cell widths, preserved nested indentation and a minimum two-space gap. Long keys are truncated with an ellipsis; JSON retains full data. Commands without `Show` retain JSON output. Music status includes personal taste snapshots; use `Taste status` or `Show Taste status` for only those snapshots. Catalogue and technical status omit personal taste.

#### Inspect table structure and row counts

```bash
ytmusic-assistant 'Inspect databases'
ytmusic-assistant 'Inspect database genres'
```

#### Browse and search cached rows

```bash
ytmusic-assistant 'Browse database audio_tags'
ytmusic-assistant 'Search database audio_tags artist:Björk'
ytmusic-assistant 'Search database genres genre:Shoegaze'
```

`Inspect databases` lists all supported tables, their row counts and supported column names. A missing database or table is reported without creating it. `Browse database TABLE` lists stored rows; `Search database TABLE TEXT` searches all supported columns in one table. Use `FIELD:TEXT` for a specific column (the field name must appear in the inspector output). Table names are case-insensitive and accept hyphens in place of underscores. Search uses Unicode case folding and literal substring matches, including `%` and `_`; it is not a full-text index, SQL prompt or AI search. It may scan the selected table, so broad searches of large caches can be slower. Quote the full command in the shell.

Every standalone inspector, browse and search command emits exactly one JSON document on stdout, with no prose or progress messages. Diagnostics go to stderr; failed commands return a nonzero exit status without partial JSON. `Inspect databases` and `Inspect database TABLE` return a `tables` array containing `table`, `database`, `status`, `columns` and `row_count` (null when unavailable). Browse/search returns a `rows` array, `count` for the current page, `limit`, `offset`, `has_more`, `next_offset` (null at the end), and table/database/status information. Search also returns `field` (null for all columns) and `query`. The top-level `action`, `cached` and `read_only` fields describe the operation. Status is `ok`, `missing_database` or `missing_table`; missing caches and no matches are valid JSON results, with empty browse/search rows. JSON-valued metadata and evidence are decoded where possible; nonfinite numbers are represented as null and control characters are escaped. Results are ordered by stable table keys. The default page size is 25 rows; use `--db-limit N` (1–200) and `--db-offset N` (0–10000000) to browse further. Pages reflect the database at the time of each invocation; concurrent refreshes can change subsequent pages. Commands also work in the existing authenticated interactive session with default pagination.

The inspector opens only the five known cache files under the configured directory in SQLite read-only mode, rejects non-regular or non-user-owned cache files, and enables query-only mode. It does not acquire the writer lock or issue arbitrary SQL. Normal SQLite read locking still applies; a writer can temporarily delay reads. The existing caches are derived snapshots, not a live filesystem inventory: deleted or changed audio may still appear until refresh, and hardlinked names can share one representative row. Results can contain private music metadata and paths; avoid posting them publicly.

#### Process results with jq

Use standalone commands for machine-readable output, rather than the interactive prompt. Install `jq` separately if needed; the assistant itself does not depend on it.

```bash
ytmusic-assistant 'Inspect databases' | jq '.tables[] | {table, status, row_count}'
```

```bash
ytmusic-assistant 'Search database audio_tags artist:Muse' | jq -r '.rows[] | [.artist, .album, .title] | @tsv'
```

```bash
ytmusic-assistant --db-limit 100 'Browse database audio_tags' | jq '.next_offset'
```

See the [command reference](commands.md#sqlite-cache-inspection-and-search) for additional examples.

### Concurrent database writes

All persistent writes by the assistant to the audio tag, genre, release-year, request-metrics and taste SQLite caches use the same `sqlite-write.lock` file in the configuration directory. Linux advisory `flock` serializes schema creation and write transactions, including commits and rollbacks. The lock is reentrant within the same thread, released on exceptions or process exit, and retained as an empty file between invocations. Do not delete the lockfile while any assistant process may be using it. A busy lock times out after approximately 15 seconds. The lock is not held during network lookups, downloads or model inference; read-only lookups and in-memory preview writes do not acquire it. Other programs editing SQLite files directly must cooperate with the same lock if they need this additional serialization; SQLite's own transaction locking still applies.

Keep caches and their lockfile private. The assistant does not upload the cache or include it in Git. If necessary, stop all assistant processes before removing a derived cache; it can be rebuilt from the local audio files. Do not delete your authentication or genre correction configuration.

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

Refresh a private aggregate taste profile explicitly. To refresh all configured
sources together, including Last.fm, ListenBrainz and Limusic, use:

```sh
ytmusic-assistant 'Refresh taste'
```

The three independent services run concurrently, with provider-specific pacing
and serialized aggregate-cache publication. The combined command targets 10,000
recent Last.fm scrobbles and at most ten 1,000-row ListenBrainz listens pages;
this is a bounded sample, not full ListenBrainz history. The loved and hated
collections remain separately paginated within their existing safety limits.
Progress rows show the active source and phase, processed entries or current track.
See the [command guide](commands.md#refresh-and-inspect-personal-taste) for
source selection, offline inputs, partial failures and dry-run behavior.
Individual source commands remain available:

```bash
ytmusic-assistant 'Refresh taste from all my Last.fm tracks'
ytmusic-assistant 'Refresh taste from the last 1000 Last.fm tracks'
ytmusic-assistant 'Refresh taste from all my loved tracks on Last.fm'
ytmusic-assistant 'Refresh Limusic taste'
```

```bash
ytmusic-assistant 'Show Taste status'
```

Visualize saved taste as a private offline HTML document, including overall genre, artist, song and album clouds across saved services. Overall scores are relative (0–100), not combined play totals: the broadest available listening snapshot and newest loved snapshot per service contribute normalized rankings, with the highest score per service/tag averaged across contributing services. Last.fm live and CSV count as one service. Hated feedback remains separate from play counts; only cached leaders are compared. Existing overall artist scores are reduced by 5% per distinct disliked song (maximum 25%), using the strongest Limusic or ListenBrainz penalty rather than adding them. Song, album and genre scores remain unchanged; an artist with only negative evidence is not added to the overall ranking. The original source-specific counts and clouds remain available:

```sh
ytmusic-assistant 'Generate taste tag cloud as HTML'
```

The report shows independently sized clouds of cached genres, artists, songs and albums for each source and scope, with exact counts and refresh timestamps. Loved-song scrobble rankings remain distinct from favorite membership; negative feedback shows disliked songs and, after refreshing taste, separate soft artist penalty percentages. Each category contains at most ten saved leaders. No network request, inference, cache modification or combined overlapping history is involved. Use `--stats-output PATH` to select a new HTML filename, `--dry-run` for a read-only preview, or `--json` for structured output.

Last.fm uses the existing history client and access requirements, or an explicitly supplied `--lastfm-file` CSV. `Refresh taste from all my Last.fm tracks` streams the available completed listening history into a separate all-time aggregate; recent history counts completed scrobbles in the requested sample, and loved tracks are a separate preference signal, not play counts. The live `Refresh taste from all my loved tracks on Last.fm` command now also streams the available full listening history once. It matches every loved track by normalized artist credits and title, regardless of album, then ranks loved songs by observed scrobbles and updates the loved and all-time live profiles together after successful history consumption. Artist, album and genre counts in the loved profile still count loved-track entries; JSON song `count` retains that meaning and the new `scrobbles` field reports observed listening frequency. The report shows observed history size and unmatched loved-track count; zero observed scrobbles does not prove a song was never played. If no scrobbles are available, the loved collection is retained with zero observed counts and the previous all-time profile is preserved. Old profiles and standalone loved CSV imports show a membership sample instead; no play counts are inferred from loved tracks alone. The standalone all-time refresh still updates only the all-time profile, and recent/all-time rankings retain the diagnostic for snapshots without repeated identities. All-time refresh uses a fixed cutoff and up to 200 rows per API page with the existing 1.2-second request spacing. It is not subject to the 100,000-track limit for recent/loved collections; the existing 100,000-page response sanity bound and 64 MiB CSV size limit still apply. The snapshot is published only after the entire source is successfully consumed; a failed refresh preserves the previous profile.

ListenBrainz supports explicit live recent listening (1–1,000 listens), loved recordings and hated recordings, or a combined refresh of all three. Use the official [history export](https://listenbrainz.readthedocs.io/en/latest/users/api/export.html) for a longer history; download the ZIP from ListenBrainz and select it locally. Only monthly listen JSONL members are read, without extraction. Export history is not assumed to be complete, and feedback from the ZIP is not imported; use the live feedback commands instead. No raw listens or recording IDs are retained. The API uses a shared 1.2-second minimum request spacing and honors rate-limit headers. A failed combined refresh preserves the previous snapshots. Entries with unavailable feedback metadata are counted separately and cannot supply song hints. An empty successful live feedback collection replaces the old collection, so removed preferences do not remain active.

```bash
ytmusic-assistant 'Refresh ListenBrainz taste'
ytmusic-assistant 'Refresh taste from the last 500 ListenBrainz tracks'
ytmusic-assistant 'Refresh taste from all my loved tracks on ListenBrainz'
ytmusic-assistant 'Refresh taste from all my hated tracks on ListenBrainz'
```

```bash
ytmusic-assistant --listenbrainz-file "$HOME/listenbrainz-history.zip" 'Refresh taste from ListenBrainz export'
```

Direct Limusic refresh reads only the upstream [listens and listen_songs tables](https://github.com/SimoHypers/limusic/blob/main/src-tauri/src/db.rs) in its own local database, defaulting to `$XDG_DATA_HOME/com.limusic.desktop/limusic.sqlite` (or `~/.local/share/com.limusic.desktop/limusic.sqlite`). Set `--limusic-db PATH` for another location. It reads a consistent SQLite snapshot in read-only mode; no account/settings queries, writes, API calls or credentials are required. Older or different schemas are rejected explicitly. All-time and rolling 30-day profiles count playback rows and actual recorded seconds. Music rankings exclude episodes, videos longer than 15 minutes when duration is known, and unparseable entries. Credit matching uses linked artist names when available or the stored artist string; song and album counts are normalized name/credit groups, not exact catalogue IDs. Unlike Limusic's UI, rankings are by event count rather than listening time, and local album names can contribute even without a remote ID.

Profiles store only aggregate counts, top ten artists/songs/albums/genres, up to two unmatched loved-song hints, coverage, source, scope and refresh time under `taste.sqlite3`, protected by the shared SQLite writer lock. No raw event log, per-play timestamps or credentials are copied. Genres use consistent cached album matches and Last.fm artist hints, not new lookups; unmatched/ambiguous entries remain unknown. Multiple genres or artist credits can receive credit for one play. Sources and time windows may overlap; never add them together. Refresh replaces the relevant source/scope rather than incrementing counters; dry runs never write. Status reads the last saved profiles without network or Limusic database access. The bounded aggregate profiles can inform playlist selection as described below. Keep the private taste cache and CSV files outside Git.

Audio download history and filesystem inventories are not stored in SQLite.

### Download missing artwork

```bash
ytmusic-assistant --download-artwork --dry-run
```

```bash
ytmusic-assistant --download-artwork
```

This explicit artwork-only command scans canonical `~/Music/<artist>/<album>/` folders using audio tags, not guessed names. It skips mismatched or ambiguous folders, generic album artists, existing common artwork filenames, and symbolic links. Album art is saved as `cover.jpg` or `cover.png` in the album directory; artist art is saved as `artist.jpg` or `artist.png` in the artist directory. Each image has a corresponding `.source.json` sidecar with provenance and, for Commons images, licensing and attribution metadata. Audio files, embedded artwork, tags and playlists are never modified. No YouTube Music authentication or local inference is required. If a local ID and Last.fm identity are unavailable, the optional configured MusicBrainz search is used as a fallback; its normal cooldown remains in effect.

MusicBrainz IDs already present in tags take precedence. Otherwise the existing Last.fm configuration provides identity metadata through exact-name `album.getInfo` / `artist.getInfo` requests (subject to access requirements and the `metadata` opt-out). Last.fm artwork is excluded from its [API license](https://www.last.fm/api/tos); the assistant does not retrieve its image URLs, scrape pages or use placeholder images. Album front art is normally retrieved from the [Cover Art Archive](https://musicbrainz.org/doc/Cover_Art_Archive/API) using the supplied release or release-group ID, and artist photos use an unambiguous Wikidata MusicBrainz artist-ID mapping and a freely licensed [Wikimedia Commons](https://commons.wikimedia.org/) image. If no local or Last.fm ID is available, the documented free [TheAudioDB API](https://www.theaudiodb.com/free_music_api) can resolve an album by exact artist and album names with a single exact returned artist/album row and a valid provider album ID before attempting MusicBrainz. When a matching MBID is missing but the row offers eligible artwork, use the actual TheAudioDB album ID in a separate namespace; never send it to MusicBrainz-ID endpoints. Otherwise continue resolving an MBID. Its independent album covers and artist photos also serve as fallbacks for missing, failed or deferred primary images. With an existing ID the alternative must return that same ID; name lookup cannot override it. TheAudioDB album matches are release-group evidence, not exact-edition verification; artist fallback from TheAudioDB requires an existing verified artist MBID. When local and Last.fm artist MBIDs are unavailable, Wikidata can independently resolve an exact artist label or alias corroborated by the performer statement on an exact local album-title match (up to two local album names, bounded search). Reject competing artist identities and incomplete search result sets; use only the verified item's P18 photographs and the existing Commons license checks. Cache these by a distinct Wikidata QID namespace, not a fabricated MBID. TheAudioDB's [terms](https://www.theaudiodb.com/docs_terms_of_use.php) permit development-project artwork lookup; source notices are retained, and rights are not assumed to be Creative Commons. Its free metadata requests use shared 2.1-second minimum spacing (below the documented 30/minute limit), honoring cooldowns. IDs may be missing, and name matches alone do not prove the exact release edition or disambiguate all artists. Review results; cover art can be copyrighted and must only be used where authorized. Commons photos prefer a provider-generated thumbnail and may fall back to the original; retain the attribution/license sidecar when reusing them. Unsupported, ambiguous or unavailable images are skipped, not replaced with guesses.

#### Persistent image cache

The scan creates one missing-artwork target per album folder and one per artist folder, not per song. The private `${XDG_CONFIG_HOME:-$HOME/.config}/ytmusic-assistant/artwork-cache/` directory retains actual validated JPEG/PNG bytes and source/license metadata in atomic JSON records keyed by entity type and MusicBrainz ID, or separately by a real TheAudioDB album ID for validated name-matched albums without an MBID or an independently corroborated Wikidata artist QID. Existing MBID records remain compatible. Native-ID records carry their own version, provider identity and rights metadata. Distinct album IDs and artist IDs stay separate. Records include a SHA-256 integrity digest; invalid records are ignored and may be fetched again. Cached images are decoded before publication, and source metadata is copied with the image. Existing library artwork is checked first. An image whose identity is already known can be reused across runs or folders without another image request; if local tags do not contain the ID, a new Last.fm identity lookup may still be necessary. Missing/failed provider results are not persisted. No raw Last.fm responses or keys are stored in the image cache. The cache is not an audio download inventory and does not determine whether an audio file is complete. It grows with unique artwork; with the assistant stopped, remove the artwork-cache directory if desired without deleting library images.

Preview performs local inspection only and does not fetch images or modify the cache. Confirm a real run or use `--yes`. Up to four independent artwork jobs run concurrently using the shared worker-row progress display, replenishing slots as jobs finish, with one active metadata request per Wikimedia API host and at most two image requests per Cover Art Archive or Wikimedia upload origin. Identity resolution overlaps image fetching but keeps the existing Last.fm/MusicBrainz pacing; image publication and cache writes remain on the main thread. In-flight jobs sharing an entity ID reuse one payload. Image requests are bounded, restricted to HTTPS provider hosts (including Archive-managed subdomains for Cover Art Archive redirects), and decoded with FFmpeg before no-overwrite publication. Existing artwork (including alternate common extensions) is preserved. Ordinary timeouts and transient HTTP errors get one bounded retry and never disable all other album/artist requests. The archive tries 500px then 250px covers; artist photos can use Wikidata's Action API when its SPARQL endpoint fails, and multiple images of the same verified artist are tried (up to four). Commons prefers smaller thumbnails. Explicit HTTP 429 or HTTP 503 with Retry-After defers new attempts to that request origin until its retry window expires; already-running requests may complete. After three consecutive exhausted transient requests to a host, pause that host for 30 seconds; successful responses and HTTP 404 reset the streak. Try independent image providers before deferring a target, then retry deferred targets once after the initial pass with the alternative first, without waiting out a long rate limit. Provider names are shown for saved images. Last.fm identity timeouts retry without a category-wide cooldown; authorization/rate-limit failures retain a cooldown. After genuine album cover and artist photo retrieval (including deferred retries), reuse a compatible JPEG/PNG photo from a consistent canonical parent artist folder as a display fallback in a missing album folder. This is saved as `folder.jpg` or `folder.png` with `folder.source.json` identifying its artist-photo origin and digest, not a genuine cover. Existing artwork is never overwritten; later runs still attempt genuine covers, saved separately as `cover.jpg` or `cover.png`, retaining the fallback. Consumers should prefer the genuine cover over the folder fallback; player-specific precedence must be verified. Modified fallback files are preserved as existing artwork. The summary and JSON distinguish newly saved, existing, unavailable and failed fallbacks. Music status separately reports cover filename coverage, fallback-only coverage, total visual filename coverage and artist photos (cached canonical folders, not image decoding). The provider currently being queried appears in live progress. The summary reports per-provider logical identity and image outcomes (including retries, not raw HTTP attempts), disabled identity sources, and the number of published images by provider, including cache/shared publication. A received image is not a successfully published file. Last.fm has identity outcomes only; its images are never requested. Use `--json --download-artwork --yes` for the structured `artwork_summary` result on confirmed nonempty runs. The summary distinguishes no identity, no image, actual failure and rate-limit deferral; deferred entries remain retryable and unsuccessful runs report a nonzero exit. The artwork command is separate from audio downloads and genre refresh; run it after adding music. No additional Python dependencies are required.

### Benchmark local genre inference

```bash
ytmusic-assistant --benchmark-genres
```

Compare batch sizes 4, 8, 16, 32, 64 and 128 on the same first 12–128 distinct tagged albums found locally; omit sizes larger than the sample (up to 20 track titles per album). Warm the local model once, time each size including batch fallback and prompt splitting, and report throughput, nonempty classifications, exact agreement with batch size four (`Exact vs 4`), unordered genre-set agreement (`Set vs 4`), first-genre agreement (`Primary vs 4`), single-release retries, splits, model calls and the largest number of releases submitted in one call after splitting (`Max/request`). Two empty strings count as agreement in all three comparisons. `Catalogue` counts albums with at least one common genre among available previously matched album-level Last.fm/MusicBrainz cache records; the denominator is the number of eligible references, or `n/a` if none. No references are fed into inference. Compound/generic album artists and unverified inferred/artist-only cache records are excluded from reference matching. The final `4-repeat` row repeats the entire baseline with the same input order and temperature zero, measuring inherent repeatability; it is not included in throughput ranking. Internal server retries are included in elapsed time, not separately counted. Larger configured batch sizes may be split into the same actual request sizes; the benchmark does not enlarge the model context. The larger sample increases the runtime of the benchmark. No external metadata requests, audio edits or persistent genre-cache writes are performed; normal local model initialization may still write logs/settings. At least 12 distinct albums are required. Each candidate has one warmed timing sample, with a second baseline run to assess reproducibility; temperature zero reduces randomness but cannot guarantee identical outputs. Catalogue overlap is a partial reference, not ground truth or a selection criterion. Inspect the agreement columns before changing bulk tags; rerun to assess variability; the suggested size is the fastest measured size with at least the baseline's nonempty coverage and no additional row retries. Exact baseline agreement is informational, not an eligibility requirement. The absolute fastest measured size is reported separately. Neither coverage nor agreement proves genre accuracy. Four remains the default. Choose a measured size explicitly:

```bash
ytmusic-assistant --refresh-genres --genre-batch-size 8 --dry-run
```

```bash
ytmusic-assistant --refresh-genres --genre-batch-size 8
```

The local model's context and output limits still apply. The byte-size guard splits unusually long batch prompts conservatively; individual malformed or missing responses retain the established single-release fallback. Provider lookups and SQLite writes remain sequential.

#### Use listening preferences for recommendations

Refresh explicit Last.fm favorites (including full live history for play-count ranking), all-time or recent history, and Limusic listening statistics:

```bash
ytmusic-assistant 'Refresh taste from all my loved tracks on Last.fm'
ytmusic-assistant 'Refresh taste from all my Last.fm tracks'
ytmusic-assistant 'Refresh taste from the last 1000 Last.fm tracks'
ytmusic-assistant 'Refresh Limusic taste'
```

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-loved.csv" 'Refresh taste from all my loved tracks on Last.fm'
```

Use a CSV containing only loved tracks for the loved import. Live history access retains the existing Last.fm authorization requirements. Cached aggregate taste profiles are now supplied as optional bounded hints to local playlist search-query generation and candidate ranking, including liked-song curation. Explicit Last.fm and ListenBrainz loved tracks are stronger preference signals than listening alone; playback is not an explicit like. ListenBrainz hated tracks supply bounded negative song hints, never negative artist or genre hints. ListenBrainz recent and export-history profiles remain separate. When a live loved refresh has matched the full available history, recommendation hints prioritize the most-played loved songs and reserve up to two of the ten song slots for loved tracks without observed scrobbles when not already represented. The newest CSV or live snapshot for each Last.fm scope is used without adding overlapping counts. Limusic all-time and recent profiles stay separate. Only a small selection of artist, track, album and genre names enters the local model prompt; no raw events, counts, timestamps, account settings, paths or credentials. The requested artist, theme, era, source restrictions and catalogue verification remain authoritative. Refreshes are explicit; recommendations do not automatically query Last.fm or modify the taste cache. Missing or unreadable profiles do not prevent normal recommendations.

## Calendar listening reports

Each ranking (artists, albums, tracks and known genres) has its own numeric input and **All** button. Enter any positive whole number up to the number of observed entries; there are no fixed presets. The report embeds only aggregate labels and counts for the selected period, not individual listening events. A fixed local script updates the charts without a network connection or another history read. If scripting is disabled, the initial ten entries remain visible. Large reports can be larger than older exports, but the overview reads only the bounded summary prefix. Previously generated reports are unchanged; export a new file to use the controls. The separately cached taste cloud retains its existing bounded rankings.

Export weekly (ISO weeks starting Monday), monthly or yearly statistics as a responsive, self-contained dark HTML dashboard. The report includes music play counts, distinct artists/albums/tracks, freely adjustable rankings initially showing ten items per category, known genres and coverage, activity by day/month, hour and weekday, peak listening time, active days, longest streak and comparisons with the previous period. Taste comparison uses Jaccard overlap (shared distinct identities divided by combined distinct identities) of your own normalized artists and tracks, not other users or global popularity. The report displays the shared/combined counts and both period sizes, and the previous period's observed music dates, play count, source event count and excluded events. Limusic artist overlap uses linked artist IDs across both periods, unambiguous normalized-name fallback and the upstream lead-artist convention for plain credits; tracks and albums remain name-based. Horizontal bars use a shared three-column layout within each chart, with independent right-aligned values. Overlap and artists absent from the previous period are unavailable when either comparison set is empty; a genuine zero overlap requires two nonempty disjoint sets. Very small positive overlaps are displayed as <0.1% rather than zero. Observed dates do not prove complete coverage. Artists absent in the previous period are not necessarily first-ever discoveries. Limusic recorded duration includes excluded nonmusic/unreadable plays; Last.fm scrobbles and ListenBrainz listens do not establish actual listening duration.

```bash
ytmusic-assistant 'Export monthly stats website for 2026-11 from Last.fm'
ytmusic-assistant 'Export yearly stats website for 2025 from Limusic'
```


```bash
ytmusic-assistant 'Export weekly stats website from ListenBrainz'
ytmusic-assistant 'Export monthly stats website for 2026-11 from ListenBrainz'
```

```bash
ytmusic-assistant --listenbrainz-file "$HOME/listenbrainz-history.zip" 'Export yearly stats website for 2026 from ListenBrainz'
```

Live weekly and monthly ListenBrainz reports read the selected and preceding calendar periods using the existing private credentials and shared pacing, with at most ten 1,000-row API requests. If that limit is insufficient or a timestamp boundary cannot be safely traversed, the command fails without publishing a partial report. Yearly reports require a local history ZIP; the ZIP is also accepted for weekly and monthly reports, including larger histories. Include both periods in the export for meaningful comparisons. ListenBrainz recommends [history exports](https://listenbrainz.readthedocs.io/en/latest/users/api/export.html) for long histories. Counts describe submitted listens, not actual listening duration; no estimated hours, raw history or account comparisons are added.


### All-month reports

```bash
ytmusic-assistant 'Export monthly stats website from Last.fm for all months'
ytmusic-assistant 'Export monthly stats website from Limusic for all months'
ytmusic-assistant 'Export monthly stats website from ListenBrainz for all months'
```

All three services accept the same syntax, including `for all months from SOURCE`. Last.fm streams the available completed scrobbles once using existing credentials and shared pacing; Limusic reads its local database in one read-only snapshot. For explicit offline inputs:

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-history.csv" 'Export monthly stats website from Last.fm for all months'
```

```bash
ytmusic-assistant --limusic-db "$HOME/limusic.sqlite" 'Export monthly stats website from Limusic for all months'
```

```bash
ytmusic-assistant --listenbrainz-file "$HOME/listenbrainz-history.zip" 'Export monthly stats website from ListenBrainz for all months'
```

Each batch reads the selected history once, aggregates by local calendar month with a fixed cutoff and produces a separate report for every observed month, including an observed partial current month. Unobserved months are skipped; a missing previous month is not evidence of zero listening. Without a ZIP, ListenBrainz uses the configured account and at most ten 1,000-row API pages. This is a bounded recent sample, not the entire account history; its oldest month and the comparison using that month may be incomplete. Separate `listenbrainz-live-monthly-` filenames preserve room for ZIP reports. Last.fm live history is not guaranteed complete and may take a long time for large accounts; use a timestamped CSV to avoid live requests. Limusic retains recorded playback time and adjacent-period artist identity reconciliation. Listening durations are unavailable for Last.fm and ListenBrainz. The taste cache cannot reconstruct calendar history.

Existing reports are skipped, not overwritten, so reruns create missing reports only. Use `--stats-output DIRECTORY` to choose another output directory and `--dry-run` to preview without writing. Default output is the private configuration stats directory; JSON includes per-month paths, counts and publication statuses. A source-read failure aborts before any new reports are published. The directory overview is refreshed after a successful batch.

Activity and ranking charts use self-contained inline SVG bars; exact counts remain available in the labels or expandable value tables. Existing HTML exports are immutable snapshots: choose a new output filename to regenerate them with the current renderer.

Open the printed HTML path in a local browser. Default location: `$XDG_CONFIG_HOME/ytmusic-assistant/stats/` (or `~/.config/ytmusic-assistant/stats/`). Files are created with private permissions; existing reports are never overwritten. Choose `--stats-output PATH` to regenerate to a new file. No server, third-party scripts, remote assets, model or YouTube authentication is needed. HTML is the initial supported format; browser print/export can be used manually. PNG export, artwork, lifetime discovery, release decades and community rankings are not implemented.

Use `--stats-timezone Europe/Amsterdam` (or another IANA zone) for reproducible calendar boundaries and local hour bins; the default reads system local timezone including DST. Omitted period selects the last completed period; explicitly selected current periods are partial, with comparisons against full previous-period counts rather than misleading percentage changes. Week labels use YYYY-Www, month YYYY-MM and year YYYY. Future periods are rejected.

Live Last.fm uses the existing history API access requirements and pacing with date-bounded pages. A local `--lastfm-file` CSV must include artist, title/track and timestamp (or uts/played_at) containing Unix seconds or ISO 8601 with explicit offset; album is optional. The CSV may contain all periods, but the report only uses the requested window and its predecessor. The report cannot infer whether a local export or Limusic database is complete. Sources remain separate; no double counting or persisted raw history. Reports are generated directly from source data, not from existing taste snapshots, and no new statistics database is needed. Genre classifications use existing local cached metadata, without external lookups. Keep personal reports outside version control.

### Listening reports overview

```bash
ytmusic-assistant 'Export stats overview website'
```

Open the printed `index.html` path to browse and compare existing weekly, monthly and yearly reports. The index is also automatically rebuilt after successful report exports in the same directory, including all-month batches. Reports are grouped by period, newest first, with source, timezone, coverage, play count, unique artists/albums/tracks, active days, recorded duration where available and previous-period artist overlap. Columns have visible separators and alternating backgrounds, with right-aligned numeric headers and values. Each table scrolls within its own keyboard-accessible region and retains sticky column headers; print layouts repeat headers. Links open each report, with an additional link for opening it in a separate tab. New reports link back to the index; previously exported reports remain unmodified. Counts from different sources may overlap and are not summed; compare like periods and timezones and account for partial periods and incomplete coverage.

The default directory is `$XDG_CONFIG_HOME/ytmusic-assistant/stats/` (or `~/.config/ytmusic-assistant/stats/`). To rebuild an overview of reports saved in a custom directory:

```bash
ytmusic-assistant --stats-output "$HOME/listening-reports" 'Export stats overview website'
```

The index scans regular HTML files in the chosen directory only, including legacy reports and taste tag clouds with custom filenames. The index has a separate section with one link to the current managed taste cloud (or newest legacy export) and its cached profile count. The default cloud is `taste-cloud.html`, uses the same dark theme as calendar reports, and is atomically updated on regeneration. Verified older managed or timestamped clouds are retired after successful publication; unrelated files and unmarked custom legacy copies are preserved. Generating a cloud automatically refreshes its directory's managed index. An overview rebuild never deletes exports. It does not traverse subdirectories, follow file symlinks, import unrelated HTML or request live listening history. It replaces only its own marked generated index, never individual reports or an unrelated `index.html`. Use `--dry-run` to preview without writing and `--json` for the structured overview path, calendar-report count and separate `taste_clouds` count. No authentication, local inference or external resources are needed.

## FRITZ!NAS MP3 sync

The main tool supports generic additive MP3 copying to an existing local directory, USB drive or mounted network share. Set an explicit destination; the source defaults to `~/Music`. For NAS destinations, use `--require-smb` to prevent copying to an unmounted local fallback directory.

```bash
ytmusic-assistant --sync-mp3 --source ~/Music --destination /media/usb/Music --dry-run
ytmusic-assistant --sync-mp3 --destination /media/usb/Music --workers 16 --yes
ytmusic-assistant --sync-mp3 --destination /mnt/fritz-nas/Kingston --require-smb --yes
```

The original standalone `sync_mp3.py` helper remains available from a repository checkout, retains automatic FRITZ!NAS drive discovery, and always requires an SMB/GVFS mount. Both interfaces share the same conversion, no-clobber publication, mount identity checks and progress implementation. Neither requires YouTube Music authentication, inference, or a persistent inventory.

Mount the SMB share with your FRITZ!Box NAS user (Linux GIO/GVFS with SMB support
and FUSE mounting enabled). Substitute your router's hostname or IP if needed.

```bash
gio mount smb://fritz.box/FRITZ.NAS
```

Preview the missing files, then sync:

```bash
python3 sync_mp3.py --dry-run
python3 sync_mp3.py
```

The default drive selector matches a unique directory starting with
`Kingston`. The default share is `FRITZ.NAS` on `fritz.box`.
For a different server, share, or drive prefix:

```bash
python3 sync_mp3.py --host fritz.box --share FRITZ.NAS --drive Kingston --dry-run
```

For an existing CIFS/SMB mount, or an unusual GVFS mount path, specify the exact
mounted drive directory with `--destination`. An unmounted local directory
is rejected. The helper requires Linux, FFmpeg and ffprobe. Mount detection reads
`/proc/self/fdinfo` and `/proc/self/mountinfo` directly. Install the distribution's
GVFS SMB/FUSE components and libgio if using GIO mounting; neither `gio` nor
`findmnt` is launched during synchronization.

```bash
python3 sync_mp3.py --source ~/Music --destination /mnt/fritz-nas/Kingston --dry-run
```

The original artist/album folder layout and filenames are retained, with
extensions changed to `.mp3`. Existing nonempty regular destination files are
skipped, not updated or checked for audio integrity. A native MP3 is copied
without transcoding; other supported audio is encoded using LAME VBR quality
2 by default (common tags and attached pictures are mapped). Sidecar images,
playlists and hidden files are not copied. Ambiguous source extensions or
case-insensitive output collisions are reported instead of silently choosing a
file, except that a unique native MP3 wins over other encodings of the exact
same output path. Originals and existing destination files are never deleted.
New files are staged and checked before a no-clobber move. A disconnected
share, interrupted transfer or full drive may leave a hidden staging file;
a later run skips staging files and can retry the missing MP3.

The sync defaults to four concurrent conversion/transfer/publication jobs. Set `--workers 1`
(or `-j 1`) for sequential operation, or choose up to 1024 jobs. Each job stages
its own MP3 and publishes its distinct destination in parallel. On supported
mounts, Linux `renameat2(RENAME_NOREPLACE)` atomically moves the staged file
without replacing an existing target. If the operation is unsupported, the
helper calls libgio's native SMB move API without overwrite or copy/delete
fallback. The GVFS backend must support the requested move; its handling of
simultaneous writes by other clients is backend-dependent. For kernel-level
atomic no-replace semantics, prefer a supported CIFS mount. Unsafe or unsupported
moves fail rather than falling back to an ordinary overwrite-capable rename.
Shared directory creation tolerates concurrent workers.
The shared progress display shows active filenames and conversion, transfer and
publication phases. Outcome counts are collected on the caller thread; this
copy engine does not read or write a persistent sync inventory; the shared progress dashboard may read existing cached collection statistics.
On interruption or a detected mount loss, new jobs stop and active copies are
cancelled cooperatively; running FFmpeg conversions may need to finish before
cleanup. Higher concurrency may saturate the router, network, CPU, memory or temporary disk, or exhaust operating-system thread, process or file-descriptor limits. The maximum is a configurable ceiling, not a guarantee of available resources or higher throughput. Reduce `--workers` if the system cannot sustain the selected count.

```bash
python3 sync_mp3.py --workers 1024 --yes
```

Use `--quality 0` for the highest LAME VBR quality or `--quality 9` for the
smallest output, `--yes` for noninteractive runs and `--no-progress` (or
`YTMUSIC_PROGRESS=0`) to disable live progress. Dry runs do not create folders
or convert files. This is additive synchronization, not mirroring; source
deletions or edits do not delete or replace destination files.

### Clean up stale local playlist entries

Preview missing local references in all M3U/M3U8 playlists under `~/Music`:

```bash
ytmusic-assistant 'Playlist cleanup' --dry-run
```

Remove the previewed missing entries after confirmation:

```bash
ytmusic-assistant 'Playlist cleanup'
```

`Clean up local playlists` is an alias. Use `--yes` for noninteractive confirmation, `--json` for structured counts and `--resume` for an interrupted managed cleanup. Only missing in-library path occurrences and provably dangling in-library links are removed (including adjacent EXTINF metadata). Surviving hardlinks, existing audio, valid repeats, remote URLs, outside-library paths and linked or non-owned manifests are retained. Linux hardlinks do not expire. Original playlists are backed up in a private sibling directory next to the music directory; no audio or external player database is changed. Ensure the library and any storage it references are mounted before running cleanup.

### Replace instrumental versions in local playlists

Preview exact local replacement candidates:

```bash
ytmusic-assistant 'Replace instrumental versions' --dry-run
```

Apply approved replacements:

```bash
ytmusic-assistant 'Replace instrumental versions'
```

The command matches embedded titles such as `Song (Instrumental)` to `Song` by exact normalized performer credits and title, preferring the same album and skipping distinct ambiguous matches. It rewrites local M3U/M3U8 references only, preserving both audio files and unrelated entries, and removes stale adjacent EXTINF metadata from replaced entries. Original playlists are backed up. Existing normal versions are required; unavailable versions are reported, not automatically downloaded. Metadata does not establish that a recording contains vocals. Supports `--yes`, `--json`, `--resume` and Zsh completion; remote playlists and external player databases are unchanged.

### Generate local playlist covers

Preview all local playlist cover destinations:

```sh
ytmusic-assistant 'Generate playlist covers' --dry-run
```

Generate missing covers for all playlists or select a unique title or library-relative manifest filename:

```sh
ytmusic-assistant 'Generate playlist covers'
ytmusic-assistant 'Generate playlist cover My Mix'
```

The offline command uses FFmpeg and local audio tags to select up to four distinct existing JPEG/PNG album covers in playlist order, excluding managed artist-photo fallbacks. It writes a square 600×600 JPEG beside the manifest (for example `My Mix.jpg` for `My Mix.m3u8`) and `My Mix.source.json` recording source image paths, digests and attribution-sidecar locations. Existing same-name images or sidecars are preserved, and playlists without eligible art are reported rather than given invented covers. Album and ambiguous manifests are skipped. No audio, playlist contents, remote accounts or external player databases are changed; no new images are downloaded. `--yes`, `--json`, `--dry-run` and managed `--resume` are supported; unfinished covers are re-planned from current local evidence. Whether a player displays the sidecar image depends on its own playlist artwork support. No remote playlist cover upload is attempted.
