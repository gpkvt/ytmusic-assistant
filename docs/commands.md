# Command reference

## Usage

For an offline command reference with examples, run `man ytmusic-assistant` after installation.

Run the assistant with a natural-language request:

```bash
ytmusic-assistant "Create a playlist with 80s rock music"

# Download every playlist in your YouTube Music library
ytmusic-assistant --overwrite-tags --playlist-directory "Download all playlists"
```

Start interactive mode:

```bash
ytmusic-assistant
```

When stdin is a terminal and no command or maintenance flag is supplied, the assistant first offers any valid resume checkpoints, then shows a numbered command picker. Choose a category, choose a command and provide any requested parameters, or enter a free-form music request directly at either menu. Use `0` to go back or exit, `q`/`quit`/`exit` to exit, and a blank parameter to return without executing. EOF exits. After each finished command the main picker returns. The same confirmation and validation rules apply as for direct CLI requests; the picker does not start inference or authenticate before a selection. The menus work with `--no-progress` as ordinary numbered text and preserve startup options such as `--dry-run`; command-specific options can also be supplied on the original command line. Advanced requests can still be entered directly or passed to the CLI. JSON and redirected stdin do not open the picker.

Display available command-line options:

```bash
ytmusic-assistant --help
```

Use quotation marks around requests containing spaces or shell-special characters.

## Zsh completion

See [installation and setup](installation.md#zsh-tab-completion) to enable native Zsh completion. Press Tab after `ytmusic-assistant --` to see options, after `ytmusic-assistant --graph-style ` to choose a graph style, or within a quoted request such as `ytmusic-assistant 'Download al` to complete a command template. Paths are completed for path-valued CLI options. Completion never queries the music catalogue or personal library; enter artist, song and playlist names yourself.

## Command-line options

| Option | Description |
|--------|-------------|
| `-h`, `--help` | Display available options |
| `--version` | Display the installed version with PR build suffix without authentication |
| `--dry-run` | Preview planned actions |
| `--no-progress` | Disable the live terminal status display; retain ordinary logs |
| `--resume` | Choose a valid automatic download or maintenance checkpoint (noninteractive: newest) |
| `--clean-resume` | Discard managed resume checkpoints and work journals after confirmation |
| `--no-resume`, `--no-resume-notice` | Skip automatic resume and suppress the startup checkpoint announcement |
| `--graph-interval SECONDS` | Throughput sampling interval, 0.25–60 seconds (default 1) |
| `--graph-history SAMPLES` | Optional history limit, 10–240; default retains up to 4096 samples to fill the graph panel |
| `--progress-refresh SECONDS` | Screen redraw interval, 0.05–2 seconds (default 0.125) |
| `--graph-height auto\|ROWS` | Align to stats by default; use 4 rows when stacked or standalone, or fix at 2–12 plot rows |
| `--graph-style {braille,ascii,off}` | Graph rendering mode (default Braille) |
| `--progress-keys` / `--no-progress-keys` | Enable (default) or disable live terminal input |
| `--progress-mouse` / `--no-progress-mouse` | Enable (default with keys) or disable clickable graph controls and diagnostic-pane mouse scrolling |
| `--json` | Emit a single strict JSON object on stdout for a command or maintenance action |
| `--refresh-genres` | Reclassify genre tags recursively under `~/Music/`, batching distinct uncached releases per local AI request, without downloads or other tag edits |
| `--genre-batch-size N` | Set genre refresh or missing-metadata genre fallback batch size to 1–128 (default 4) |
| `--benchmark-genres` | Compare local inference batch sizes 4, 8, 16, 32, 64 and 128, repeat the baseline, and report agreement and available cached catalogue overlap |
| `--hardlink-identical`, `--hardlink` | Explicitly hardlink byte-identical local files under `~/Music/` |
| `--yes` | Accept supported confirmation prompts, including local migrations |
| `--model PATH` | Select a GGUF model for local inference; defaults to `YTMUSIC_MODEL`, saved `model-path` or discovery. With an existing server, the value is its model identifier |
| `--backend {auto,server,cli}` | `auto`: launch a local server as needed (default); `server`: use an existing local server; `cli`: run llama CLI per request |
| `--server URL` | Local HTTP inference endpoint (`YTMUSIC_LLAMA_SERVER` or `http://127.0.0.1:8080`) |
| `--auth PATH` | YouTube Music request-header JSON for API access; defaults to `browser.json` under `$XDG_CONFIG_HOME/ytmusic-assistant` or `~/.config/ytmusic-assistant`; restrict permissions with `chmod 600` |
| `--timeout SECONDS` | Local AI startup and per-request timeout in seconds (default: 180) |
| `--select-albums` | Interactively select artist releases or competing album-completion candidates |
| `--complete-albums N` | Download verified albums with at least N distinct matching local songs |
| `--complete-all-albums` | Complete all discoverable local albums; reuse verified local tracks and prefer canonical album hardlinks |
| `--recheck` | Bypass saved album discovery exclusions; alone, complete all local albums |
| `--number-album-tracks` | Prefix existing album audio filenames with verified track/disc numbers and update local M3U/M3U8 playlists |
| `--refresh-tag-cache` | Update the local SQLite audio metadata cache |
| `--download-artwork` | Download and cache missing album covers and artist photos in recognized library folders |
| `--letterboxd-file PATH` | Read a Letterboxd export ZIP, directory or selected film CSV |
| `--steam-file PATH` | Read a selected game CSV or Steam owned-games JSON snapshot |
| `--steam-collections-file PATH` | Read static collections from an explicit Steam cloud-storage JSON or legacy sharedconfig.vdf |
| `--steam-collection NAME` | Exact tag to select (default `favorite`); requires `--steam-collections-file` |
| `--lastfm-file PATH` | Read a local Last.fm CSV instead of live history; usable with list/create/download/cache/taste refresh commands |
| `--listenbrainz-file PATH` | Read a local ListenBrainz history ZIP for taste refresh or listening reports |
| `--limusic-db PATH` | Read an explicitly selected Limusic SQLite database for taste refresh or listening reports |
| `--stats-timezone ZONE` | IANA timezone for calendar reports; defaults to system timezone |
| `--stats-output PATH` | Explicit new HTML report filename, or directory for all-month exports or overview |
| `--db-limit N` | Rows per database browse/search page (1–200, default 25) |
| `--db-offset N` | Skip matching database rows (0–10000000, default 0) |
| `--prefer-m4a` | Prefer native M4A over other audio formats |
| `--convert-mp3` | Create MP3 versions of downloaded audio |
| `--overwrite-tags` | Refresh existing supported metadata |
| `--playlist-directory` | Store playlist tracks in a dedicated directory |
| `--verbose-downloads` | Show detailed album/track plans, qualifying releases, complete yt-dlp output and active worker start/end messages |

Compatible options can be combined. The maintenance flags (`--refresh-genres`, `--hardlink-identical`/`--hardlink`, `--complete-albums`, `--complete-all-albums`, `--refresh-tag-cache`, `--download-artwork`, `--benchmark-genres`, `--number-album-tracks`) are mutually exclusive.

The installed application's `--help` output is authoritative if options differ between versions.

## Terminal progress

Both CLI entry points use one shared terminal layout for all human output on a common foreground TTY, including argument errors, reports, previews, confirmations and final status. --no-progress, YTMUSIC_PROGRESS=0, redirected streams, JSON and native database commands use plain output rather than a second live layout; help and version remain plain. A fixed top row shows the application name and installed PR-suffixed version on the left and `Strg+C or q to quit` on the right when foreground keyboard input is active (otherwise `Strg+C to quit`). The entire top row uses the same continuous reverse video as the bottom status row, including blank padding, honoring NO_COLOR. It compacts on narrow terminals and is omitted below four rows to prioritize the active phase, items and footer. The btop-inspired processing-rate graph automatically aligns its full height to the side-by-side statistics block, including blank separators, with a minimum of one plot row for very short stats blocks. When stacked or standalone it uses four plot rows by default. An explicit fixed height of two to twelve plot rows overrides alignment; the graph never grows merely to fill the viewport. It uses two measured intervals per terminal cell, newest at the right edge, a high-to-low color gradient and baseline idle dots. Unsampled history is blank; ASCII terminals use one interval per cell. Once at least five positive samples exist, the visual ceiling is the smaller of the actual peak and twice the median of the latest sixty positive samples (idle intervals do not influence this ceiling). Extreme spikes are clipped at the top and the active cap is labeled in the heading, while the actual current and peak rates remain unchanged. A sustained throughput change can raise the scale; archived phases preserve their own capped relative heights. Independent scope transitions reset the current rate window; designated download phases retain it across nested and repeated item scopes. Logical-phase changes retain previous bars at their original relative scale, separated by five blank columns from the newly scaled phase. Planned phase transitions reuse the allocated terminal frame rather than clearing it or printing intermediate completion summaries. The collection dashboard also displays up to three lines describing saved positive musical taste, a compact weighted tag cloud (at most one line per category) with relative 0–100 scores, colored by displayed weight across all categories (blue, cyan, green, bold yellow, bold red from lowest to highest; honoring NO_COLOR), and separate cached consumption totals (Last.fm scrobbles, ListenBrainz listens and Limusic music plays with recorded listening hours where known). It uses the broadest nonempty saved listening snapshot per service and never sums overlapping windows or feedback. Daily listening aggregates remain cached from explicit dated taste refreshes but are not rendered in the terminal dashboard. Use the dedicated listening reports for detailed history. The first taste prose row and fitting tag categories take priority over additional prose and consumption details. Each tag category shows only its highest-ranked tags that fit on a single row; no continuation rows are rendered. Additional distinct counts appear when space permits. Collection, consumption totals, taste prose and tags are grouped separately with blank lines when room permits; separators yield to statistics on constrained screens. The stats and graph share an open UTF-8 table with no top or outer side borders, a spaced light dashed vertical divider on wide terminals, a horizontal divider when stacked, and a bottom rule. ASCII dividers are used for incompatible encodings. Divider rows and cells are included in the viewport budget; the graph controls remain clickable in their new positions. All are read from the existing taste cache on first visible use and refreshed every 15 seconds during long-running operations; the dashboard reserves room for diagnostics, the active phase and footer. When logical phases are known but the work-unit total is not, the footer bar counts completed prior phases out of the declared phase count; it does not estimate time or work remaining. The entire overall status line uses continuous reverse video, including its label, counts, timer, optional estimates and padding to the terminal edge; green and white bar segments distinguish completed and remaining work. Active items have separate rows directly below the phase header at every terminal width. The task-name column fills the available terminal width after reserving the existing numeric and timing fields, including room for ETA and throughput where supported, with no fixed maximum. It is padded or truncated by display cells so progress bars start at the same column at a given terminal width, including completed phase summaries. Completed and total counts use right-aligned fields of at least four digits, and percentages share a right-aligned four-character column across album phases; larger counts can expand the fields. On smaller terminals the bar can shrink. Parallel worker rows use the available stdout area (at most sixteen rows including the phase header); if active items exceed the viewport, the final visible row includes an overflow count. The renderer rechecks window size on each redraw and clips lines to avoid wrapping. Interactive terminals use an animated spinner, Unicode bars and worker bullets, colored progress/timing fields and static completion/interruption markers. Set `NO_COLOR=1` to disable ANSI colors while retaining progress and animation; incompatible terminal encodings use ASCII symbols. Permanent status messages use a white single-cell filled Braille grid (⠿), matching the spinner geometry for informational announcements, a green check for successful actions, a yellow exclamation mark for warnings and a red cross for failures or unresolved releases. Only the marker is colored; ordinary text, table rows and numeric summaries retain their formatting. Redirected output and JSON remain unstyled, and ASCII terminals use `>`, `+`, `!` and `x`. Where the number of items is known, the line includes a progress bar, completed/total count, percentage, elapsed time and the current track, album, artist or filename. Unknown-length scans and blocking calls use an elapsed timer instead of an invented percentage; streaming audio scans also count completed entries. The overall row stays anchored to the bottom of the terminal viewport, below the active phase and its items, and keeps the command-wide elapsed time across transitions. Unused stdout slots remain available to active work or ordinary output; changes in active work cannot move the footer. Only changed rows are redrawn in place, without clearing unchanged text or scrolling; identical frames are skipped to reduce flicker. The live frame adapts to terminal resizing. In a foreground human terminal session, startup messages, ordinary output and previews, warnings, errors, interactive questions and exit status stay in the same frame. The live screen has separate output regions: the header, up to fourteen stats/graph rows, sixteen stdout rows maximum (active phase, workers and ordinary output), a horizontal rule during work, flexible stderr using the remaining rows, and the footer. Small terminals shrink the stats and stdout areas to preserve readable stderr. The stats bottom rule is immediately followed by stdout, with no blank row. The transcript retains every sanitized message in a less-style temporary pager with preserved blank lines and table spacing; long lines reflow on resize. Questions appear once in the message history immediately above the editable input row and footer; after answering or cancelling, the live body clears, but earlier messages and questions remain available through scrollback. End returns to the new live output; Left/Right/Home/End edit, Up/Down and Page Up/Page Down scroll messages while answering, Ctrl+Home/Ctrl+End jump to the beginning or live tail, Enter submits, Ctrl+D on an empty line signals EOF, and Ctrl+C cancels. Graph and quit shortcuts are suspended during input. Typed answers are not retained in the transcript. When messages or questions exceed the available body height, use the live pager to review all earlier lines; they are not replayed into native scrollback during work. At command completion or session exit the live frame is cleared, the same cached collection and taste dashboard remains on the left, with the final inverted overall summary and per-phase benchmarks replacing the graph on the right, and the complete chronological log follows on stdout. Narrow terminals stack these sections. The log contains both original streams, including blank lines, with RFC 5424 timestamps, severity, application, PID and stdout/stderr message IDs. Long messages are not clipped or wrapped by the application, and there is no separate final stderr pane or blank reserved rows. Phase completion rows remain transient and are not printed as extra messages. Native JSON/database output, help/version and redirected or disabled progress retain their existing plain output behavior; arbitrary third-party terminal writes are not intercepted. The progress bar and timer remain on the same row. On terminals with at least 32 rows and 72 usable columns, the top of the live frame also shows cached local audio records, distinct song title/credit pairs, album credit/title/year groups, artist names and genres for the default music library. This is a read-only snapshot refreshed when first visible and every 15 seconds thereafter, shared across nested phases, not a live inventory; it may be stale or incomplete. The last successful snapshot is retained if a cache is temporarily busy or unreadable. The collection summary disappears on smaller terminals or when no cached records are available. It never triggers a library scan, network request or cache update. The dashboard also plots recent processing throughput in completed active-scope work units per minute, with `Avg` for the latest completed interval and `Peak` for the maximum retained interval average in the active phase. Each plotted sample is the total completed work divided by the actual elapsed interval, expressed per minute, including idle time (one-second intervals by default); neither metric is an instantaneous rate. It retains up to 4096 real samples by default so the entire graph panel can fill as measurements accumulate (or the explicit configured limit), includes observed idle intervals, and does not count parent and child scopes simultaneously; rates may represent different kinds of work across phases, not unique tracks. On terminals with at least 112 usable columns the chart sits beside the collection summary; on narrower eligible terminals it stacks beneath it, and remains available if cached statistics are missing. The inverted overall status row resembles a tmux or Powerline footer and honors NO_COLOR. Album completion shows the current phase out of eight (local scanning, loose-song matching, candidate verification, release selection, target resolution, track checks, transfers and post-processing); ordinary discography downloads distinguish artist lookup, catalogue retrieval, resolution, checking, transfer and post-processing. Dry runs omit write phases. When a plan is available, the footer displays completed planned work units: download checks, transfer decisions (including skipped or duplicate destinations), post-processing entries and collection decisions; combined taste counts services and NAS sync counts planned pending files. Average completed-item throughput is shown in items per second or minute once measured, including unknown-length scans; a known total and sufficient observed throughput permit an approximate remaining-time estimate (ETA~), not a guarantee or a byte-based estimate. Estimates may change substantially as phases change; unknown totals never receive an invented percentage or ETA. Stdout reserves sixteen rows when space permits, while stderr fills the remaining body rows; ordinary permanent diagnostics are preserved, with duplicate leading severity labels collapsed in shared status messages and live diagnostics. Warning lines use a yellow single-cell Braille grid (⠿) and errors a red cross (×), including the live diagnostic rows and explicitly labelled provider messages on terminals. Only the glyph is colored; NO_COLOR and ASCII fallbacks are supported. When the dashboard is visible, the active progress header is fixed beneath the compact stats/graph block with no extra blank separator row, workers and ordinary stdout directly below it, and flexible stderr immediately above the overall footer. Worker or diagnostic changes never move the active header; while answering, the question and editor move to the bottom of the body. Without a dashboard, human sessions keep active work above messages; other compact layouts retain diagnostics above the phase. Download commands use the same single full-width active-phase view as other commands, with worker rows directly beneath it. Only one logical download phase runs at a time; workers remain parallel inside that phase. Checking (including revalidation and canonical reuse) finishes before transfers start, and transfers finish before post-processing. The overall footer shows the declared phase position, and the diagnostic reserve, graph controls and phase-local rate graph remain unchanged. A one-row terminal prioritizes the current phase. Audio transfers, artwork fetches, concurrent catalogue jobs, local tag probes and duplicate-size hashing groups share the same worker-row renderer; each row exists only while a worker is running. Nested status updates stay on that worker's row, and an inner phase retains the active worker rows of its parent. Read-only independent catalogue search and matching jobs use separate browser-authenticated clients up to the available logical CPU count and job count; playlist writes, prompts and ordered result processing remain sequential. Parallel audio transfers start with two workers and paced requests; the first observed HTTP 429 pauses new admissions for at least 120 seconds and reduces concurrency to one, and another 429 or bot-verification challenge stops the queue for later retry. Unfinished tracks are counted only, with their IDs retained in the retry recipe. Parallel download counts reflect finished jobs, including failures; active rows show each worker's artist and track, with genre where available. Genre inference batches display each release and a representative track, then its classified genre or retry/unknown status. Detailed previews, warnings, failures and final summaries remain ordinary output. Confirmation prompts pause background redraws and use the in-frame editor in human sessions.

### Adjust the graph and screen refresh

```bash
ytmusic-assistant --graph-interval 1 --graph-history 120 --graph-height 6 --progress-refresh 0.25 --complete-all-albums
```

```bash
ytmusic-assistant --graph-style ascii --progress-keys --refresh-tag-cache
```

```bash
ytmusic-assistant --complete-all-albums
```

```bash
ytmusic-assistant --no-progress-mouse --complete-all-albums
```

```bash
ytmusic-assistant --no-progress-keys --complete-all-albums
```

The right side of the application header shows the system-wide 1-, 5- and 15-minute load averages, refreshed at most once per second. Narrow terminals show only the one-minute average or omit load if it does not fit. Load is omitted if unavailable; it is not CPU utilization. Every nonblank application stderr line uses the white informational dot rectangle unless already marked or explicitly labelled as a warning or error; the same symbols appear in the session history, scrollback and plain stderr, with ASCII fallbacks and no ANSI on redirected output. Stdout reports and JSON capture remain unchanged, and raw third-party writes are not intercepted.

The header also shows GPU busy percentages from supported Linux DRM drivers (including AMD) and NVIDIA when `nvidia-smi` is installed. It samples asynchronously at most once every two seconds; unavailable readings are omitted, and a labelled maximum can replace per-device values on narrow terminals. Intel and other drivers without a readable supported utilization counter are not currently measured. A horizontal rule marks the fixed boundary between the sixteen-row stdout area and flexible stderr area when space permits; prompts and final reports omit the rule.

During active work, stderr is bottom-aligned above the overall footer, separate from the stdout area containing the current phase, worker rows and ordinary output. Explicit warning/error messages are shown in the live stderr area even when originally printed to stdout; the final unified stdout log retains the original stream in its message ID. Model startup announcements and provider fallback warnings use stderr and remain in the scrollable message history. Explicit stderr messages and labelled warnings/errors never replace a current work item.

The human session pager retains every sanitized logical line in private temporary storage, rewraps on resize, and displays stream-specific pages using the shared chronological cursor. Stdout has at most sixteen rows, while stderr has no fixed row cap. Non-session diagnostics retain at most 4,096 lines and display at most sixteen. Use Up/Down for one line, Page Up/Page Down for a page, Home for the oldest retained page and End to return to the live tail. Scroll the mouse wheel over the diagnostic pane to move one line (with foreground mouse input enabled, even if the graph is off). New warnings do not move a scrolled-back view unless old entries are evicted. The header shows the visible range and available key hints when space permits. During compact interactive known-ID target resolution, track checking, transfers and audio processing, warnings and errors appear immediately in this pane. Nested album and worker scopes retain the same allocated terminal frame; permanent stdout and stderr messages stay in the pager until the final chronological stdout log is emitted. Verbose downloads, redirected logs and JSON retain their normal output behavior. Diagnostic history is not saved to disk. The same options work with `python3 sync_mp3.py`. Use `--graph-style off` to hide the chart while keeping cached statistics and progress. Sampling counts completed work over actual elapsed time, not screen frames. Download release selection, target resolution, checking, transfers and post-processing preserve phase-local history across album/item scopes and nested tasks; only primary release groups, targets, checked entries, transfer outcomes or processed entries contribute respectively. Other independent progress scopes retain their own sampling windows. Changing the sample interval preserves current and archived graph history, peak and the in-flight completion count and elapsed window; the new interval threshold applies at the next sampling check. Samples remain normalized to completed units per minute even when interval lengths differ; a logical phase change starts a fresh peak and sample window without erasing the preceding phase's bars; changing history or redraw speed does not alter provider request limits.

On a foreground terminal the graph sampling interval can be changed live:

```text
Now 2,500.0/min | Peak 25,000.0/min | [-] 1000ms [+]
```

The interval buttons sit on the average/peak metrics row instead of the full-width history label; on narrow panels repeated units and optional redraw information yield to the complete button group. Press or click `-` for the next lower 100 ms grid point (faster sampling), or `+` for the next higher one (slower sampling). The minimum is 250 ms, followed by 300, 400, 500 ms and so on up to 60 seconds; off-grid startup values snap in the requested direction. No extra flags are needed. Buttons are highlighted when color is enabled. Set history, graph height, graph style and screen redraw interval using their startup options. `--graph-style off` hides the graph and its controls. Use `--no-progress-mouse` for keyboard only, or `--no-progress-keys` to disable both (explicit `--progress-mouse` re-enables keyboard input). Input pauses during prompts, restores terminal settings on exit and never reads redirected stdin or background terminals. Press `q` to cancel via the same interruption path as Ctrl+C (Strg+C), preserving automatic download checkpoints. The quit key also works with the graph disabled, unless live input is disabled. Changing graph sampling preserves history and does not change provider pacing.

### Disable progress

```bash
ytmusic-assistant --no-progress --refresh-tag-cache
```

### Disable progress using an environment variable

```bash
YTMUSIC_PROGRESS=0 ytmusic-assistant --complete-albums 3 --dry-run
```

Live progress is automatically disabled when stderr is not a terminal or `TERM=dumb`. Database stdout remains JSON-only, even when stderr is a terminal. `--verbose-downloads` still shows detailed downloader output. The installer and external build tools retain their own native progress output.

## JSON output

Use `--json` with any single command or maintenance action, including dry runs, help and version. Stdout is one strict JSON object written at completion, suitable for jq or another program. Database inspection, search, browse and status (including `Show ... status`) keep their native structured object on success. Other commands return an object with `ok` (exit code is zero), `exit_code`, `messages` (ordinary output lines), `diagnostics` (application stderr messages) and `results` (structured entries with `type` and `data`). Structured entries are provided for playlist lists, Last.fm track lists, taste refreshes, listening report exports and download summaries; other operations retain their original text as message lines rather than inferring fields from it. Existing process exit codes are unchanged; a cancellation or preview with exit code zero does not mean changes were applied.

```bash
ytmusic-assistant --json 'Show Taste status' | jq '.tables[].stats'
```

```bash
ytmusic-assistant --json 'List all my loved tracks on Last.fm' | jq '.results[] | select(.type == "lastfm_tracks") | .data.tracks'
```

```bash
ytmusic-assistant --json --dry-run 'Download album Showbiz by Muse' > result.json
```

Progress continues on stderr, including when stdout is piped; diagnostics and prompts remain live on stderr. Any buffered preview is shown on stderr before input, so confirmations and required selections are unchanged. Output inherited from external subprocesses is directed to stderr rather than mixed into the JSON. Do not merge stderr into stdout when parsing the result. Combine with `--no-progress` to disable live redraws. The interactive command shell is not supported with `--json`; use one invocation per request. Output is buffered in memory, and JSON mode creates no additional persistent logs. Files such as downloaded audio and HTML reports retain their original formats. Without this flag all previous output formats remain unchanged.

## Complete command and option examples

All examples are for Linux. Commands are shown individually, not as a script to execute in full. Replace sample playlist names, local paths, model identifiers and uppercase URL identifiers with your own values. Preview operations with `--dry-run` before applying them. Catalogue operations require configured YouTube Music authentication; direct Spotify imports also require authorized Spotify API access. Natural-language examples cover supported operation families, not every possible phrasing. Local AI interpretation, search results and ranking may vary.

### Every command-line option

| Option | Example |
|---|---|
| `-h` | `ytmusic-assistant -h` |
| `--help` | `ytmusic-assistant --help` |
| `--version` | `ytmusic-assistant --version` |
| `--dry-run` | `ytmusic-assistant --dry-run 'Download album Showbiz by Muse'` |
| `--no-progress` | `ytmusic-assistant --no-progress --refresh-tag-cache` |
| `--resume` | `ytmusic-assistant --resume` |
| `--clean-resume` | `ytmusic-assistant --clean-resume --dry-run` |
| `--no-resume`, `--no-resume-notice` | `ytmusic-assistant --no-resume` |
| `--json` | `ytmusic-assistant --json 'Show Taste status'` |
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
| `--genre-batch-size N` | `ytmusic-assistant --refresh-genres --genre-batch-size 8 --dry-run` |
| `--benchmark-genres` | `ytmusic-assistant --benchmark-genres` |
| `--hardlink-identical` | `ytmusic-assistant --hardlink-identical --dry-run` |
| `--hardlink` | `ytmusic-assistant --hardlink --dry-run` |
| `--complete-albums N` | `ytmusic-assistant --complete-albums 3 --dry-run` |
| `--complete-all-albums` | `ytmusic-assistant --complete-all-albums --dry-run` |
| `--recheck` | `ytmusic-assistant --recheck --dry-run` |
| `--number-album-tracks` | `ytmusic-assistant --number-album-tracks --dry-run` |
| `--refresh-tag-cache` | `ytmusic-assistant --refresh-tag-cache --dry-run` |
| `--download-artwork` | `ytmusic-assistant --download-artwork --dry-run` |
| `--letterboxd-file PATH` | `ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'List soundtracks of my liked films on Letterboxd'` |
| `--steam-file PATH` | `ytmusic-assistant --steam-file "$HOME/steam-favorites.csv" 'List soundtracks of my favorite Steam games'` |
| `--steam-collections-file PATH` | `ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" 'List soundtracks of my favorite Steam games'` |
| `--steam-collection NAME` | `ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-collection Scores 'List soundtracks of my favorite Steam games'` |
| `--lastfm-file PATH` | `ytmusic-assistant --lastfm-file "$HOME/lastfm-recent.csv" 'List the last 25 Last.fm tracks'` |
| `--limusic-db PATH` | `ytmusic-assistant --limusic-db "$HOME/.local/share/com.limusic.desktop/limusic.sqlite" 'Refresh Limusic taste'` |
| `--db-limit N` | `ytmusic-assistant --db-limit 10 'Browse database audio_tags'` |
| `--db-offset N` | `ytmusic-assistant --db-offset 25 'Browse database audio_tags'` |

`--refresh-genres`, `--hardlink-identical` (including `--hardlink`), `--complete-albums`, `--complete-all-albums`, `--refresh-tag-cache`, `--download-artwork`, `--benchmark-genres` and `--number-album-tracks` are mutually exclusive. Maintenance flags do not need a positional music request. `--yes` skips supported confirmations, not ambiguity or safety checks. Explicit album selection can still prompt. Model/server options matter only when a command actually uses local AI. The server backend requires an already running local inference server. Examples containing `--dry-run` do not download audio or apply playlist/library changes.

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
Refresh audio tag cache
exit
```

`quit` and Ctrl+D also exit the interactive session. Interactive mode requires YouTube Music authentication at startup; use standalone maintenance commands or standalone export listing for operations that do not require authentication.

### Playlist creation, discovery and additions

#### Read-only YouTube Music catalogue search

```bash
ytmusic-assistant 'Search for die drei fragezeichen'
ytmusic-assistant 'Search albums for die drei fragezeichen' --no-progress
ytmusic-assistant 'Search YouTube Music for die drei fragezeichen' --json
```

`Search for QUERY` and `Search catalogue for QUERY` use a mixed catalogue search; `Search songs`, `videos`, `albums`, `artists` or `playlists for QUERY` select a provider filter. The assistant requests up to 50 candidates and prints the returned type, title, credits and available validated YouTube Music links. Results are not exhaustive. These commands use existing YouTube Music authentication, require no local AI inference, and do not download or change playlists. JSON includes a structured `catalogue_search` result. Local `Search database TABLE TEXT` is unchanged. Other sources retain their separate history and discovery commands.

#### Merge one playlist into another (additive, occurrence-aware)

Preview the merge:

```bash
ytmusic-assistant --dry-run 'Merge playlist "Road Trip" into playlist "Favorites"'
```

Apply it after reviewing the preview:

```bash
ytmusic-assistant 'Merge playlist "Road Trip" into playlist "Favorites"'
ytmusic-assistant 'Merge playlist 2 into playlist 5'
```

The source is unchanged. Only the editable destination is updated, adding each source track occurrence only when the destination has fewer copies of that track. Existing destination order and contents are preserved. Numeric references are 1-based positions from the current library listing; list them again immediately before use because playlist order can change. Duplicate or ambiguous playlist names are rejected; use `--yes` to skip the confirmation, and `--json` for structured output. If verification is uncertain, inspect the destination before retrying.

#### List the authenticated library; these are equivalent

```bash
ytmusic-assistant 'List all playlists'
ytmusic-assistant 'Show my playlists'
ytmusic-assistant 'Display all YouTube Music playlists'
ytmusic-assistant 'List playlists with numeric IDs'
```

#### Create a named, themed playlist (default 20 songs)

```bash
ytmusic-assistant --dry-run 'Create an Indie Rock playlist'
```

#### Explicit count with the deterministic Top N creation syntax

```bash
ytmusic-assistant --dry-run 'Create a Top 25 Alternative Rock playlist'
```

#### AI-interpreted free-form creation and release-era requests

```bash
ytmusic-assistant --dry-run 'Create a playlist with 25 alternative rock songs'
ytmusic-assistant --dry-run 'Create a playlist with rock songs released only between 1980 and 1989'
```

#### Create using liked songs as a starting point

```bash
ytmusic-assistant --dry-run 'Create a Top 50 Rock playlist based on my liked songs'
```

#### Restrict the source to liked songs

```bash
ytmusic-assistant --dry-run 'Create an 80s playlist using only my liked songs'
```

#### Enrich an existing playlist from liked songs (AI-interpreted)

```bash
ytmusic-assistant --dry-run 'Add 10 indie rock songs from my liked songs to my Indie playlist'
```

#### Ordinary artist additions

```bash
ytmusic-assistant --dry-run 'Add up to 25 songs by First Aid Kit to my Indie playlist'
```

Artist descriptions can suggest a genre for ranking. For example, “the rapper” suggests hip-hop. The assistant still checks artist credits, and explicit genre or date requirements take precedence.

```bash
ytmusic-assistant --dry-run 'Add 25 of the most successful songs from the rapper NMZS to my playlist NMZS'
```

Requests for the most successful or popular songs use available YouTube Music views and the artist's top-songs list, with catalogue order as a fallback. These are estimates within the returned catalogue results. The assistant prefers an original when it can match alternate versions by title and artist credits, and skips songs already represented in the playlist. A specific remix can also be added when it appears in the artist's top songs and has at least as many reported views as the original or ranks higher in that list. Explicitly named versions still use exact matching.

#### Exact named songs, using the quoted command grammar

```bash
ytmusic-assistant --dry-run 'Add 2 songs by "Muse" including "Sunburn" and "Muscle Museum" to my "Indie" playlist'
```

#### Include named songs and fill remaining slots with other suitable tracks

```bash
ytmusic-assistant --dry-run 'Add 5 songs by "Muse" like "Sunburn" and "Muscle Museum" to my "Indie" playlist'
```

#### Match the existing playlist's style

```bash
ytmusic-assistant --dry-run 'Add 10 songs that match my Indie playlist'
ytmusic-assistant --dry-run 'Add songs similar to First Aid Kit to my Indie playlist'
```

#### Personal DJ: playlists from your taste

```bash
ytmusic-assistant --dry-run 'Be my DJ'
ytmusic-assistant 'Be my DJ'
ytmusic-assistant 'Be my DJ with 2 playlists of 40 songs'
ytmusic-assistant 'Be my DJ, but make long playlists'
ytmusic-assistant 'Create 5 DJ playlists with 20 songs each'
```

Defaults to three playlists with 25 songs; supports 1–5 playlists with 10–50 songs. `long playlists` requests 50 songs each unless you give a number; a playlist can end up shorter if too few suitable songs are found. `Start my DJ` and `Create my DJ playlists` are aliases. No theme or local AI is needed. With `--json`, the `dj_playlists` result lists each playlist, the favorites it is based on, and its tracks. See [personal DJ](playlists.md#personal-dj) for how songs are chosen.

#### Recommendations only: no playlist modification

```bash
ytmusic-assistant 'Recommend 5 songs for my Indie playlist'
```

Remove, delete and replacement requests are not supported. New playlist creation, additions and imports are previewed before confirmation unless `--yes` is used. Ordinary addition/recommendation counts are 1–30; themed creation and liked-song append plans support 1–100.

### Playlist imports and conversions

#### Add local library playlists to YouTube Music

```bash
ytmusic-assistant --dry-run 'Add all local playlists to YouTube Music'
```

```bash
ytmusic-assistant 'Add all local playlists to YouTube Music'
```

```bash
ytmusic-assistant 'Add local playlist "My Mix" to YouTube Music'
```

```bash
ytmusic-assistant 'Add local playlist "Playlists/My Mix.m3u8" to YouTube Music'
```

`Import all local playlists` and `Sync local playlists` are additive aliases. The bulk command discovers M3U/M3U8 files under `~/Music`, classifying explicitly marked albums and playlists first, then using legacy folder, path and embedded album evidence. Albums and ambiguous manifests are skipped and counted separately; use an explicit file import if you intentionally want to convert one into a playlist. See [local library playlist imports](playlists.md#add-local-library-playlists-to-youtube-music) for matching, preview, privacy and limitations. Use `--yes` for supported confirmations and `--json` for verified import counts. The interactive command picker includes both selections.

#### Bidirectional playlist synchronization

```bash
ytmusic-assistant --dry-run 'Sync playlists bidirectionally with YouTube Music'
```

```bash
ytmusic-assistant 'Sync playlists bidirectionally with YouTube Music'
```

Synchronize uniquely named local M3U/M3U8 playlists and editable YouTube Music library playlists additively. Each side retains its existing order and occurrences; missing occurrences are appended, not deleted or reordered. Albums, ambiguous collections, system/read-only playlists, unsafe names and unresolved local recordings are excluded. Existing local manifest bytes are backed up in a private sibling directory before atomic updates; new local playlists are marked and created without overwriting existing files. Missing online tracks use the ordinary song downloader and its checkpoints, with fresh metadata and file checks before publication. Matching is metadata-based, not proof of recording identity. Use --dry-run for a read-only preview, --yes to approve, and --json for counts. If interrupted, resume incomplete audio downloads, inspect any uncertain online writes, then rerun the sync to recompute differences. No automatic replay of remote mutations, deletion propagation, audio upload, or cross-service writes. Spotify and other integrations retain their existing read-only import/history workflows.

#### Local playlists (use real file paths)

```bash
ytmusic-assistant --dry-run 'Import "~/Music/Playlists/My Mix.m3u" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import "~/Music/Playlists/My Mix.m3u8" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import "~/Downloads/tracks.csv" as "Imported CSV"'
```

#### Convert is an alias; to/into are alternatives to as

```bash
ytmusic-assistant --dry-run 'Convert local playlist "~/Music/Playlists/My Mix.m3u" to "Imported Mix"'
```

#### Omit a destination to use the source's default title

```bash
ytmusic-assistant --dry-run 'Import "~/Downloads/tracks.csv"'
```

#### Live Spotify by URL, URI, or exact quoted library name

```bash
ytmusic-assistant --dry-run 'Import Spotify playlist https://open.spotify.com/playlist/PLAYLIST_ID'
ytmusic-assistant --dry-run 'Import Spotify playlist spotify:playlist:PLAYLIST_ID'
ytmusic-assistant --dry-run 'Import Spotify playlist "My Mix" as "Imported Mix"'
ytmusic-assistant --dry-run 'Import private Spotify playlist "My Mix"'
ytmusic-assistant --dry-run 'Import private Spotify playlist https://open.spotify.com/playlist/PLAYLIST_ID'
```

#### Offline Spotify Account data listing: ZIP, extracted directory, JSON

```bash
ytmusic-assistant 'List playlists from "~/Downloads/spotify.zip"'
ytmusic-assistant 'List playlists from "~/Downloads/Spotify Account Data"'
ytmusic-assistant 'List playlists from "~/Downloads/Playlist1.json"'
```

#### Import one, optionally specifying a destination

```bash
ytmusic-assistant --dry-run 'Import "My Mix" from "~/Downloads/spotify.zip"'
ytmusic-assistant --dry-run 'Import "My Mix" from "~/Downloads/spotify.zip" as "Imported Mix"'
```

#### Import all playlists

```bash
ytmusic-assistant --dry-run 'Import all playlists from "~/Downloads/spotify.zip"'
```

Remove `--dry-run` to apply the verified import after confirmation. Imports merge into uniquely named editable destinations; the existing visibility and privacy rules still apply. If a same-name YouTube Music playlist is not confirmed editable, or multiple existing playlists share that title, the import creates a private duplicate named `Original title (Spotify)` (or `Original title (Spotify 2)`, etc. if that title is already occupied), leaving the existing playlists untouched. See [Import playlists](playlists.md#import-playlists) for setup and supported source formats.

### Download available listening-history songs, excluding dislikes

Download each distinct song observed in configured Last.fm, ListenBrainz and Limusic histories and available YouTube Music history. The operation reads full paginated Last.fm history or a selected CSV, full ListenBrainz listening history (live pagination or a selected ZIP), all available Limusic playback records and the YouTube Music history view. It deduplicates exact normalized title/artist-credit pairs, excludes explicitly disliked songs across all available feedback sources, validates YouTube Music catalogue matches and uses the ordinary checked, throttled, resumable song downloader. It does **not** download all albums, infer plays from loved tracks, overwrite existing audio or require local AI.

#### Preview, download and resume

```bash
ytmusic-assistant --dry-run 'Download all songs I have ever listened to'
ytmusic-assistant 'Download all songs I have ever listened to (except dislikes)'
ytmusic-assistant --yes 'Download all songs I have ever listened to'
ytmusic-assistant --resume
```

#### Supply complete local histories

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-history.csv" --listenbrainz-file "$HOME/listenbrainz-history.zip" 'Download all songs I have ever listened to'
ytmusic-assistant --limusic-db "$HOME/.local/share/com.limusic.desktop/limusic.sqlite" --dry-run 'Download all songs I have ever listened to'
```

A configured source failure stops the batch before downloading, so missing dislike evidence cannot silently be treated as permission to download. Last.fm live history can require account/API access; its CSV input is an alternative. A ListenBrainz ZIP contains listens but not its explicit hate feedback: configure ListenBrainz credentials for those checks or accept that other providers' known dislikes are the only filter. Limusic ratings are playback-time snapshots. YouTube Music history and library rating reads are partial API views and are **not proof of an exhaustive lifetime history or complete dislike collection**. Album labels and artist credits can differ across providers; unmatched or ambiguous recordings are reported rather than silently substituted. Local media may already exist under another catalogue ID or album edition; the downloader checks destination audio but does not perform cross-album identity deduplication.

The operation's private resume recipe retains source paths and original YouTube Music authentication path, not raw listening events. A resumed source-discovery phase starts again from current provider data; the separately checkpointed download phase retains verified target IDs and interrupted work. `--dry-run` writes neither checkpoints nor audio. Full histories can be large and provider rate limits still apply.

### Last.fm history and genre cache

#### List loved tracks or recent completed scrobbles

```bash
ytmusic-assistant 'List all my loved tracks on Last.fm'
ytmusic-assistant 'List the last 25 Last.fm tracks'
```

#### Create a private playlist from listening history

```bash
ytmusic-assistant --dry-run 'Create a playlist based on the last 25 Last.fm tracks as "Recent listens"'
ytmusic-assistant 'Create a playlist from my loved tracks on Last.fm'
```

#### Download verified matching tracks

```bash
ytmusic-assistant --dry-run 'Download all my liked songs on Last.fm'
ytmusic-assistant 'Download the last 10 Last.fm tracks'
```

#### Use a local CSV instead of live history

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-recent.csv" 'List the last 25 Last.fm tracks'
```

#### Preview or warm the local genre cache without changing music

```bash
ytmusic-assistant --dry-run 'Cache the last 100 Last.fm tracks'
ytmusic-assistant 'Cache all my loved tracks on Last.fm'
```

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-recent.csv" 'Cache the last 100 Last.fm tracks'
```

#### Inspect Last.fm genre evidence as JSON

```bash
ytmusic-assistant 'Search database genres source:lastfm' | jq '.rows'
ytmusic-assistant 'Search database genre_evidence confidence:community-tags'
```

History listing and cache warming do not require YouTube Music authentication or local AI. Cache warming always needs Last.fm metadata access, including when its history source is a CSV. The command writes only local genre evidence, not playlists, audio or raw history. Progress shows the most recently resolved artist or album and its genres or lookup outcome. The final summary distinguishes cached and new results, unavailable entities and lookup failures. Missing genres alone do not cause an error; failures retain successful entries outside dry-run. See [setup](configuration.md#lastfm-setup) and [history format](playlists.md#lastfm-history).

### Film and game soundtracks

#### List liked or highly rated Letterboxd films without catalogue access

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'List soundtracks of my liked films on Letterboxd'
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'List soundtracks of movies rated at least 4 stars on Letterboxd'
```

#### Preview soundtracks of liked films

```bash
ytmusic-assistant --dry-run --letterboxd-file "$HOME/letterboxd.zip" 'Download soundtracks of my liked movies on Letterboxd'
```

#### Choose and download soundtrack albums from selected favorite films

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd-favorites.csv" 'Download soundtracks of my favourite movies on Letterboxd'
```

#### Download or list favorites using short commands

```bash
ytmusic-assistant 'get my steam favs'
ytmusic-assistant 'get my letterboxd favs'
ytmusic-assistant 'get my letterboxd likes'
ytmusic-assistant 'get my letterboxd favs and likes'
ytmusic-assistant --steam-file "$HOME/steam-favorites.csv" 'get my steam favs'
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'list my letterboxd favs'
```

`get` and `download` select soundtrack discovery; `list` and `show` list source titles without searching YouTube Music. Use `favs`, `favorites` or `favourites`, optionally followed by `soundtrack` or `soundtracks`, or preceded by `soundtracks of/from/for` (for example `Download my Letterboxd favs soundtracks` or `Download soundtracks of my Steam favs`). For Letterboxd, `likes` or `liked films` selects all exported liked films, and `favs and likes` (or `likes and favs`) combines pinned favorites with liked films without duplicate normalized title/year pairs. `list`/`show` only list titles, and `get`/`download` discover soundtracks. An explicit selected CSV is treated as curated for the requested scope. For Steam favorites, the configured SteamID64 in `steam.json` enables automatic read-only detection of the matching local Steam collection cache (modern cloud-storage JSON preferred, legacy sharedconfig.vdf fallback). Explicit file flags take precedence. If no unique cache or explicit source is available, interactive non-JSON runs prompt for a collection JSON, VDF, favorites CSV or Letterboxd export; noninteractive/JSON runs require the matching file option. Both modes show source acquisition guidance when no file is supplied. Download the Letterboxd account ZIP from [Export your data](https://letterboxd.com/user/exportdata/). For Steam, sign in to [Steam Cloud files](https://store.steampowered.com/account/remotestorage) and download `sharedconfig.vdf` from the account configuration if present; otherwise select `Steam/userdata/<accountID>/config/cloudstorage/cloud-storage-namespace-1.json`, the legacy `7/remote/sharedconfig.vdf`, or a curated `Name,AppID` CSV. Steam collection tags still need authorized game metadata or a supplied snapshot; obtain an authorized key at [Steam Web API key](https://steamcommunity.com/dev/apikey). Username-only favorites retrieval is not supported by these flows. Soundtrack discovery omits albums with fewer than five distinct catalogue tracks with valid video IDs not marked unavailable, including previews and playlist discovery. Omit explicitly language-specific and orchestral editions (including orchestra/philharmonic album credits); retain only candidates tied at the best preference: Original Soundtrack/OST, Deluxe, then Remastered. Original scores remain eligible when no original soundtrack qualifies. Searches also include OST and media-specific soundtrack terms. Explicit conflicting film/game labels are rejected; radio and volume qualifiers and publisher-documented aliases scoped to the matching Steam AppID are supported. Explicit EPs, singles and samplers are omitted only when their available video IDs are a strict subset of a qualifying full release; distinct volumes remain eligible within the edition preference tier. Discovery reports aggregate rejection reasons and distinct eligible album counts, including in dry runs. These are catalogue heuristics, not verified cross-provider identities; explicit album-level artist fields take precedence in the preview; unresolved generic credits are labelled unverified, never guessed from track artists. For downloads, a sole eligible soundtrack album is selected automatically; multiple candidates still require a choice. The ordinary final confirmation remains. Playlist creation still requires explicit selection.

#### Choose soundtracks of selected favorite Steam games

```bash
ytmusic-assistant --steam-file "$HOME/steam-favorites.csv" 'Download soundtracks of my favourite Steam games'
```

#### Preview owned or most-played Steam games using authorized API access

```bash
ytmusic-assistant 'List soundtracks of my owned Steam games'
ytmusic-assistant --dry-run 'Download soundtracks of my 25 most played Steam games'
```

Without a number, select up to 25 games ranked by positive recorded playtime. Both `Steam most played games` and `most played Steam games` are accepted.

```bash
ytmusic-assistant 'download soundtracks of my steam most played games'
```

#### Use an owned-games JSON snapshot instead of live Steam access

```bash
ytmusic-assistant --steam-file "$HOME/steam-owned.json" 'Download soundtracks of my 25 most played Steam games'
```

#### Read pinned Letterboxd favorites from an export

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'List soundtracks of my favorite films on Letterboxd'
```

#### Read Steam favorites from local collection tags

```bash
ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-file "$HOME/steam-owned.json" 'List soundtracks of my favorite Steam games'
```

#### Select a named Steam collection and download soundtracks

```bash
ytmusic-assistant --steam-collections-file "$HOME/sharedconfig.vdf" --steam-collection Scores 'Download soundtracks of my favorite Steam games'
```

#### Create a private soundtrack playlist

```bash
ytmusic-assistant --letterboxd-file "$HOME/letterboxd.zip" 'Create a playlist from soundtracks of my favorite movies on Letterboxd as "Film Scores"'
```

```bash
ytmusic-assistant --steam-file "$HOME/steam-favorites.csv" 'Create a playlist from soundtracks of my favorite Steam games as "Game Scores"'
```

See [film and game soundtracks](downloads.md#film-and-game-soundtracks) for source formats, album selection and limitations. List commands show source titles only; download and playlist dry runs perform read-only catalogue discovery, not a transfer or write plan.

### Audio downloads and album discovery

#### One song, one album, multiple explicitly named albums (AI-interpreted)

```bash
ytmusic-assistant --dry-run 'Download song Sunburn by Muse'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse'
ytmusic-assistant --dry-run 'Download albums Showbiz and Absolution by Muse'
```

#### All albums, all releases, or a full discography including singles/EPs

```bash
ytmusic-assistant --dry-run 'Download all albums by Muse'
ytmusic-assistant --dry-run 'Download all albums by Muse including singles and EPs'
ytmusic-assistant --dry-run 'Download all releases by Muse'
ytmusic-assistant --dry-run 'Download the complete discography of Muse'
ytmusic-assistant --dry-run 'Download artist Muse'
```

#### Ranked release selection

```bash
ytmusic-assistant --dry-run 'Download the 3 most successful albums by Muse'
ytmusic-assistant --dry-run 'Download the 3 most representative albums by Muse'
ytmusic-assistant --dry-run 'Download the 2 latest albums by Muse'
ytmusic-assistant --dry-run 'Download the 2 oldest albums by Muse'
```

#### Choose from the discovered releases, or from the ranked shortlist

```bash
ytmusic-assistant --select-albums --dry-run 'Download all albums by Muse'
ytmusic-assistant --select-albums --dry-run 'Download the 5 most successful albums by Muse'
```

#### Personal or public playlist by title; liked songs have a dedicated shortcut

```bash
ytmusic-assistant --dry-run 'Download my Indie playlist'
ytmusic-assistant --dry-run 'Download playlist Alternative Rock'
ytmusic-assistant --dry-run 'Download all playlists'
ytmusic-assistant --dry-run 'Download all my liked songs'
ytmusic-assistant --playlist-directory --dry-run 'Download my Indie playlist'
```

#### Direct song links, short links, album browse links and playlist links

```bash
ytmusic-assistant --dry-run 'Download https://music.youtube.com/watch?v=VIDEO_ID'
ytmusic-assistant --dry-run 'Download https://youtu.be/VIDEO_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/browse/MPREb_ALBUM_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/playlist?list=OLAK5uy_ALBUM_ID'
ytmusic-assistant --dry-run 'Download https://music.youtube.com/playlist?list=PLAYLIST_ID'
```

#### Multiple explicit links in a single request

```bash
ytmusic-assistant --dry-run 'Download https://youtu.be/VIDEO_ID_1 and https://youtu.be/VIDEO_ID_2'
```

#### Resume long-running maintenance

```bash
ytmusic-assistant 'Add missing metadata'
ytmusic-assistant --resume
ytmusic-assistant --resume --dry-run
```

Non-preview metadata repair, genre refresh, tag-cache refresh, album filename numbering, hardlinking, artwork retrieval, MP3 sync (including standalone NAS sync), taste refresh and listening report exports create private `operation-resume-*.json` recipes and bounded work journals before work. Interactive `--resume` and ordinary interactive startup display one numbered list of all valid download and maintenance checkpoints, newest first, with local modification times, operation/scope and filenames. Enter selects the newest; choose another number or enter `0` to cancel (EOF also cancels). Cancellation retains all files; explicit resume exits and automatic startup continues to the shell. Invalid numbers prompt again. Noninteractive `--resume` selects the newest without asking. `--yes` bypasses normal operation confirmation, not interactive checkpoint selection. Explicit commands and `--no-resume` retain their existing priority; `--no-resume` suppresses startup selection, not checkpoint creation. Replay restores the original typed operation and local input options, not credentials or approval answers; re-supply any custom authentication or inference settings if needed. Normal confirmation still applies, and a declined resumed confirmation retains the recipe. A preview never creates or removes a checkpoint.

Unchanged complete allowlisted scan tags, successful catalogue lookup projections, duplicate hashes and completed genre updates can be restored; full byte comparisons and publication checks still apply. Combined taste refresh can skip a completed provider if its input and saved snapshot evidence match. Other maintenance steps re-plan from current filesystem/cache state (e.g. skip existing MP3 destinations and artwork). Completed results remain intact. A partially read listening history/report may be read again; raw history is not saved. Report periods are resolved to an explicit calendar label; partial periods and live-source cutoffs can change when restarted. A standalone NAS sync checkpoint retains the selected destination and SMB requirement; resume it with the main `ytmusic-assistant --resume` command. Migration, arbitrary remote playlist operations, benchmarks and ordinary read-only inspection do not yet have dedicated operation checkpoints. Never blindly replay uncertain playlist writes.

#### Clear saved download and maintenance progress

```bash
ytmusic-assistant 'Clean resume' --dry-run
ytmusic-assistant 'Clean resume'
ytmusic-assistant --clean-resume --yes
```

This offline standalone command discards automatic `download-resume-*.json` and `operation-resume-*.json` files and associated or orphan `.work.jsonl` journals, including malformed private managed files. It lists the files first and asks for confirmation unless `--yes` is given. Downloaded and partial audio, manual `download-retry-*.json` files, caches and provider cooldowns are untouched. Unsafe, busy or changed entries remain; the command refuses cleanup during an active download or checkpointed maintenance operation using the current shared lock. Stop older installed clients before cleanup (their existing journal locks are checked as an additional safeguard). The permanent cleanup lock is retained. `--dry-run` makes no changes; `--json` includes structured `resume_cleanup` counts. Lost saved progress cannot be resumed, but existing audio can be checked by a fresh download request.

#### Resume interrupted downloads

```bash
ytmusic-assistant --resume
```

Ctrl+C (Strg+C) stops an active download and preserves a private automatic checkpoint in the configuration directory. Checkpoints are written before deterministic local discovery or known-target resolution, before audio changes, periodically during post-processing and on interruption or failure. Successful runs remove their managed checkpoint; explicitly declining a new download removes its pre-confirmation checkpoint. A normal interactive startup without a command or maintenance action lists all valid checkpoints on stderr and asks which to load, retaining ordinary download confirmation unless `--yes` is given. Explicit commands and noninteractive input are never replaced. Use `--no-resume` (or `--no-resume-notice`) to skip automatic resume and its announcement, or `--resume` to explicitly choose a checkpoint (the newest is selected in noninteractive scripts). Replay retains the saved format, canonical album mode and discovery selection/recheck options, updates a managed checkpoint in place and retains it if confirmation is declined. A staged checkpoint must pass the startup reader; if a required checkpoint cannot be saved, the download stops before audio changes. A private companion `download-resume-*.work.jsonl` journal durably saves completed scan-tag reads, catalogue lookups, release choices, resolved track plans, the current phase and successful processing marks at unit boundaries. Completed phases retain their outputs and original order in the journal. Resume skips completed scanning, loose-song matching, release verification, selection and target resolution when their saved inputs remain valid; it resumes at the unfinished phase. During discovery the scan signature is checked, and after selection the canonical candidate index is restored without a library traversal. Previously committed catalogue work is reused, saved positive track checks are revalidated, pending queue decisions are restored (the transfer worker still checks actual audio), and the transfer stage is skipped when no jobs remain. Unchanged validated audio processing and identical manifests are not repeated. Failed or unavailable targets and stale filesystem evidence remain retryable. Keep the journal and recipe together. An in-flight item may be repeated if interrupted before its journal commit; older recipes without a journal cannot recover previously unsaved work. Requests without known IDs or a deterministic local completion threshold cannot be checkpointed before resolution. No raw command text, credentials or arbitrary provider responses are saved. Both files are removed after completion, and dry runs never write or retire them.

#### Retry only unfinished tracks from a saved retry recipe

```bash
ytmusic-assistant --dry-run 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
ytmusic-assistant 'Download retry file "~/.config/ytmusic-assistant/download-retry-EXAMPLE.json"'
```

`VIDEO_ID` placeholders must be replaced with actual 11-character video IDs. Album and playlist identifiers likewise must come from real catalogue URLs. The local model estimates commercial success for ranked selections; it does not verify sales/chart figures. Retry files restore their saved download format and layout flags. Use the actual resume or retry filename printed during an incomplete run.

### Audio format and metadata combinations

#### Explicit command suffixes override the configured default format

```bash
ytmusic-assistant --dry-run 'Download album Showbiz by Muse as original'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse as mp3'
ytmusic-assistant --dry-run 'Download album Showbiz by Muse in m4a'
```

#### Prefer native M4A, or convert to MP3 after downloading

```bash
ytmusic-assistant --prefer-m4a --dry-run 'Download album Showbiz by Muse'
ytmusic-assistant --convert-mp3 --dry-run 'Download album Showbiz by Muse'
```

#### Refresh supported tags on existing files during download processing

```bash
ytmusic-assistant --overwrite-tags 'Download album Showbiz by Muse'
```

#### Combine compatible download options

```bash
ytmusic-assistant --playlist-directory --prefer-m4a --verbose-downloads --dry-run 'Download my Indie playlist'
```

`--convert-mp3` takes precedence over a command format suffix; `--prefer-m4a` is a preference, not a guarantee of native M4A availability. Tag refresh during download processing is broader than the genre-only maintenance command.

### Local music-library maintenance

#### Complete every qualifying album (threshold = distinct matching songs)

```bash
ytmusic-assistant --complete-albums 3 --dry-run
ytmusic-assistant --complete-albums 3 --select-albums
ytmusic-assistant --complete-albums 3
ytmusic-assistant --dry-run 'Download every album that has at least 3 songs in ~/Music'
```

#### Migrate a central playlist, either latest or named

```bash
ytmusic-assistant --dry-run 'Migrate latest playlist'
ytmusic-assistant --dry-run 'Migrate playlist "My Mix"'
ytmusic-assistant --dry-run 'Migrate "My Mix" playlist'
ytmusic-assistant 'Migrate playlist "My Mix.m3u8"'
```

#### Reclassify genres without deliberately changing other tags

```bash
ytmusic-assistant --refresh-genres --dry-run
ytmusic-assistant --refresh-genres
ytmusic-assistant --dry-run 'Refresh genres'
ytmusic-assistant --dry-run 'Overhaul all genres in my library'
```

#### Add missing metadata to existing local audio

```bash
ytmusic-assistant 'Add missing metadata' --dry-run
ytmusic-assistant 'Add missing metadata'
ytmusic-assistant 'Add missing metadata' --yes --no-progress
```

Metadata scanning uses the available logical CPU count (respecting affinity) for independent filesystem identity reads, including cached/resumed files, and fresh audio probes. Cache hits avoid ffprobe; SQLite access and final freshness checks remain on the owning thread. Completed scan journal records are synchronized in bounded groups before results are released rather than syncing each file separately. On interruption, unfinished batches may be revalidated. Confirmed metadata repair stages and verifies independent files in parallel using the same CPU-scaled default. Final replacements and SQLite cache updates remain serialized, with original and temporary-file freshness checks; unpublished stages are removed on cancellation. The active phase counts staged decisions, while overall progress counts final publication outcomes.

Scans supported audio under `~/Music` recursively for missing or recognized placeholder title, artist, album, album artist, date, track/disc numbers and genre; composer is also filled when available during a matched repair. Fills missing titles from filenames, including the assistant's numbered-track naming convention; fills missing artist and album directly from the canonical `Music/Artist/Album/Title.ext` structure when consistent with existing metadata. Dedicated `Music/Playlist/Title.ext` folders contribute only the title, never an artist or album. Generic compilation artist folders and the `Singles` fallback are not treated as actual performer/release tags. Only remaining missing non-genre fields trigger authenticated YouTube Music lookups using exact effective local title/credit/release evidence, known duration and unique returned identity checked against the returned album tracks. Path-derived names are matched using the same sanitization as downloads. Verified catalogue spelling supersedes a path fallback when available; safe filesystem-derived changes remain eligible even if catalogue lookup fails. Preview and JSON counts identify filesystem-derived fields. Ambiguous or unresolved metadata is left unchanged; this is not proof of recording identity and not an exhaustive catalogue search. Missing genres use the existing optional Last.fm and MusicBrainz sources and batched local-model fallback; no AI request interpretation. Existing genre and other valid tags are preserved, and unknown disc positions are not guessed. Hard-linked files are skipped. Normal runs show a compact preview with file and field counts, including filesystem-derived fields, without repeating a line per track. Use `--dry-run` for the detailed per-file field/value preview. Confirmed writes stage and validate tags, other metadata, chapter/stream properties and stream hashes before atomic replacement. No audio download, conversion, renaming or playlist changes. Unsupported containers and read/write errors leave originals intact. Dry runs do not write audio or persistent tag/genre caches. JSON reports `missing_metadata` counts. Back up the library and avoid concurrent edits; rerun after resolving errors.

#### Refresh the derived metadata cache without changing music

```bash
ytmusic-assistant --refresh-tag-cache
ytmusic-assistant --refresh-tag-cache --dry-run
ytmusic-assistant 'Refresh audio tag cache'
```

#### Complete all discoverable albums with canonical hardlinks

```sh
ytmusic-assistant --complete-all-albums --dry-run
```

```sh
ytmusic-assistant 'Complete all albums'
```

```sh
ytmusic-assistant --complete-all-albums --yes --json
```

Complete every discoverable album represented by at least one distinct local song, retaining separately named qualifying releases and choosing among competing editions of the same artist/title with the existing ranker or `--select-albums`. Catalogue singles/EPs, unresolved or ambiguous album discoveries remain excluded; this is not an exhaustive discography download. Album folders are canonical. Before downloading a missing track, consider existing local paths only when fresh embedded album, album-artist, song, performer, track/disc position and known catalogue duration agree and audio integrity passes. Multiple candidate files must share an inode or be byte-identical with matching filesystem attributes; otherwise use the normal download path. This is conservative metadata-based reuse, not verified recording-ID identity. Existing destination paths (including dedicated playlist copies) are relinked from the canonical album only after full byte and attribute comparison; different recordings, playlist paths, and audio contents are preserved. Hardlinks share an inode and have no directional pointer. Unsupported filesystems, incompatible formats or incomplete metadata may require separate downloads; shared files are not retagged by this command. Do not combine with `--convert-mp3`, `--overwrite-tags` or `--playlist-directory`; use the normal download format setting or `Complete all albums as mp3`. Preview is read-only and lists catalogue candidates, not a confirmed link count; confirmed runs report reused, relinked, already shared and different copies. Rerun the same command to re-evaluate link candidates after partial failure. Normal download retries remain supported but do not perform the all-albums relinking pass.

#### Recheck excluded album candidates

```sh
ytmusic-assistant --complete-all-albums --recheck --yes
```

```sh
ytmusic-assistant --recheck --dry-run
```

```sh
ytmusic-assistant 'Browse database album_exclusions'
```

Album completion remembers red-cross discovery exclusions in the private SQLite `album_exclusions` table (`album-exclusions.sqlite3`). Normal runs skip matching unexpired entries before catalogue requests; `--recheck` bypasses them and refreshes the outcomes. The standalone `--recheck` shortcut means `--complete-all-albums --recheck`; it can also accompany `--complete-albums N` or the corresponding natural-language command. Negative catalogue results expire after seven days; lookup and ranking errors expire after one hour. Scope keys include the threshold and completion mode, insufficient-overlap entries also depend on a digest of current local title/artist evidence, and ranking failures depend on the set of competing catalogue IDs. Explicit album selection bypasses ranking exclusions. Successful rechecks remove the corresponding exclusions. The cache stores only normalized names, fixed reason codes, scope, evidence digest and timestamps, capped at 100,000 rows, not audio paths, credentials or download outcomes. Dry runs read but never modify this cache; `--recheck --dry-run` bypasses it without writing. Actual download, audio integrity and filesystem failures remain retryable and are not blacklisted. The `album_exclusions` JSON result reports skipped and saved counts. Inspect saved rows with `Browse database album_exclusions` or `Search database album_exclusions artist:NAME`. No previous terminal logs are imported.

#### Number existing album filenames

```sh
ytmusic-assistant --number-album-tracks --dry-run
```

```sh
ytmusic-assistant 'Rename album tracks'
```

```sh
ytmusic-assistant --number-album-tracks --yes --json
```

Use embedded album, title and track tags; no catalogue lookup or guessing. Only regular, visible files in a directory matching their sanitized album name are eligible. Files without valid track metadata, ambiguous disc numbers on multi-disc albums, unreadable files and filename collisions are skipped. Single-disc files use `01 - Title.ext`, multi-disc files use `01-01 - Title.ext`; larger track totals determine padding. Original audio bytes, tags, extension, directory and inode are preserved. Local M3U/M3U8 manifests under the music directory are updated before old names are removed, preserving order, repeated entries, comments and relative/absolute paths. Readable hardlinked, in-library symlinked and non-owned playlists are inspected without rewriting them; tracks they reference or reference through audio symlinks are protected and skipped, while unrelated tracks can be renamed. UTF-8, BOM-marked UTF-16 and legacy Windows-1252 M3U text are supported and preserved. Unreadable/unsupported playlists or playlist links outside the music directory still stop the operation before old names are removed, with a specific diagnostic. A failed/interrupted run can leave both names linked to the same inode; rerun to finish. Back up your library, avoid concurrent downloads/player edits, and rescan external players such as Limusic after renaming. External playlist files and player databases are not modified. The command operates offline and uses a read-only tag cache; optionally refresh the derived cache afterwards. Existing numbered tracks are recognized during future downloads when their filename and embedded title/track metadata agree. New downloads otherwise retain the ordinary layout until explicitly numbered. The JSON result `album_track_rename` contains planned/renamed counts, playlists updated, skipped reasons and the preview flag.

#### Deduplicate byte-identical complete regular files using hardlinks

```bash
ytmusic-assistant --hardlink-identical --dry-run
ytmusic-assistant --hardlink
ytmusic-assistant --dry-run 'Hardlink all identical files in ~/Music'
```

Run genre maintenance before hardlinking: the genre refresher skips multiply linked files. Review each plan separately; avoid concurrent library edits. Album completion requires catalogue authentication, while migration, hardlinking and genre-only refresh work without YouTube Music authentication when invoked directly. Genre inference may use the local model and optional MusicBrainz lookups.

### SQLite cache inspection and search

#### List cache tables, row counts and columns

```bash
ytmusic-assistant 'Inspect databases'
ytmusic-assistant 'Inspect database audio_tags'
```

#### Catalogue and technical status

```bash
ytmusic-assistant 'Catalog status'
ytmusic-assistant 'Technical status'
ytmusic-assistant 'Music status'
```

`Catalogue status` is an alias for `Catalog status`; `Database status` is an alias for `Music status`. These commands emit JSON, require no authentication and do not accept pagination flags. Prefix any status command with `Show` for a human-readable report instead:

```bash
ytmusic-assistant 'Show Catalog status'
ytmusic-assistant 'Show Technical status'
ytmusic-assistant 'Show Music status'
```

The `Show` variants use the same read-only data, with headings, formatted counts, coverage percentages and consistently labelled request intervals, durations, outcome counts and configured limits. Observed request rates are unavailable until consecutive starts have been measured; historical counts are retained. All metric values start in one report-wide column, including indented detail rows; the key width adapts to the displayed labels (up to 48 terminal cells), with an ellipsis for longer names. They are plain text even when redirected or piped. Music status includes separate cached personal taste profiles; the catalogue and technical reports omit them. See the [taste guide](library.md#musical-preferences-and-local-caches).

#### Refresh and inspect personal taste

Export your saved taste profiles as an offline HTML tag cloud:

```sh
ytmusic-assistant 'Generate taste tag cloud as HTML'
```

```sh
ytmusic-assistant --stats-output "$HOME/music-taste.html" 'Export taste tag cloud'
```

Use `--dry-run` to preview without creating a file and `--json` for the structured `taste_tag_cloud` result (path, profile count, preview flag and overview path on publication). The default output is the single managed `taste-cloud.html` file in the private configuration `stats/` directory. Regenerating it atomically replaces a verified generated cloud, retires older managed clouds and verified legacy timestamped exports in that directory, and preserves unrelated files, symlinks, hardlinks and unmarked custom-named legacy copies. The overview links only to the current cloud (or newest legacy cloud before regeneration). `index.html` is reserved for the managed overview. The cloud uses the same dark theme as the calendar reports. The export only reads saved aggregate profiles; it does not refresh services or require inference or authentication. The top section displays overall genre, artist, song and album clouds with relative taste scores (0–100), not play counts. It selects the broadest available listening snapshot and newest loved-track snapshot per service, normalizes each cached ranking by its largest count, takes the highest normalized value per service and averages the contributing services equally. Last.fm live and CSV count as one service. Hated feedback is not positive evidence; loved songs use membership counts, not history scrobbles. Existing overall artist scores receive a soft reduction of 5% per distinct disliked song, capped at 25%, using the strongest cached penalty per artist across Limusic and ListenBrainz rather than adding overlapping sources. Positive source counts, overall song, album and genre scores and listening totals are unchanged; disliked-only artists do not enter the overall ranking. The report names the selected evidence and contributing services. A written musical taste portrait describes the leading positive genres, artists, songs and albums from those same normalized rankings. The stats overview displays the prose from the current managed cloud after regeneration; weekly, monthly and yearly reports describe their own observed listening, genre coverage and preceding-period artist overlap in prose. No AI inference or additional service requests are used. Previously exported calendar reports remain unchanged. Each source and scope still has its own independently scaled genre, artist, song and album clouds, using up to ten cached tags per category with visible exact counts and units. Overall rankings also use at most ten leaders; omitted tags are not proof of no listening. Hated-track feedback has separate song and soft artist penalty clouds (older caches need a taste refresh to enable artist penalties). Overlapping histories are never added together. Source and timezone overrides are not supported for this cache-only export.

Refresh all configured taste sources without inference or YouTube Music authentication:

```sh
ytmusic-assistant 'Refresh taste'
```

`Refresh Taste status` and `Refresh taste from all services` are aliases. The command
refreshes Last.fm recent (up to 10,000 scrobbles), loved and all-time profiles,
ListenBrainz recent (up to ten pages of 1,000 listens) and love/hate feedback, and
both Limusic time windows. Independent services run concurrently with the available CPU core count, capped at three
workers; requests within each provider still obey its pacing and cooldowns, and
completed aggregate snapshots are saved serially. Progress identifies the service,
current phase, processed count or musical item, and completed service count.
ListenBrainz's bounded live sample may contain fewer than 10,000 listens, excludes
any unresolved final second at the page cap, and is not full history. Use a history
ZIP for more. Loved/hated collections are separately paginated, not limited to
1,000 favorites. Standalone smaller recent commands are unchanged. Missing
unconfigured sources are reported as skipped; failures do not prevent the remaining
services from being attempted and produce a nonzero exit code. Already saved
snapshots are retained. If no source is configured, the command also fails.

```sh
ytmusic-assistant --dry-run 'Refresh taste'
ytmusic-assistant --json 'Refresh taste'
```

Optional `--lastfm-file` and `--listenbrainz-file` replace live access for their
respective providers with local history imports (no loved/hated feedback is
inferred from history). `--limusic-db` selects a non-default database. Status
remains a separate read-only command.

```bash
ytmusic-assistant 'Refresh taste from all my Last.fm tracks'
ytmusic-assistant 'Refresh taste from the last 1000 Last.fm tracks'
ytmusic-assistant 'Refresh taste from all my loved tracks on Last.fm'
ytmusic-assistant 'Refresh Limusic taste'
```

The equivalent source-last syntax also bypasses local inference:

```sh
ytmusic-assistant 'Refresh taste from Limusic'
```

Limusic refresh (standalone or combined) reads explicit cached `DISLIKE` ratings from the read-only playback database and saves a separate bounded negative preference profile, even when empty. Repeated plays do not increase dislike weight; conflicting cached `LIKE` evidence for the same normalized song excludes it from the negative profile. These are potentially stale playback-time ratings, not a complete current account dislike list. No rating changes or account requests occur. The status and taste cloud label feedback separately from plays.

The live loved-track refresh also scans full available Last.fm history to rank all loved songs by observed scrobbles and refresh the all-time profile in the same operation. The standalone all-time and recent commands remain separate; CSV imports do not make live requests.

```bash
ytmusic-assistant --lastfm-file "$HOME/lastfm-recent.csv" 'Refresh taste from the last 1000 Last.fm tracks'
ytmusic-assistant --lastfm-file "$HOME/lastfm-history.csv" 'Refresh taste from all my Last.fm tracks'
```

```bash
ytmusic-assistant --limusic-db "$HOME/.local/share/com.limusic.desktop/limusic.sqlite" 'Refresh Limusic taste'
```

```bash
ytmusic-assistant 'Show Taste status'
ytmusic-assistant 'Taste status' | jq
```

ListenBrainz live refresh reads `listenbrainz.json` with optional environment overrides (`LISTENBRAINZ_USER` and `LISTENBRAINZ_TOKEN`); see [configuration](configuration.md#listenbrainz-setup). The combined command refreshes the latest 1,000 listens and both explicit feedback collections together. For a longer history, select a downloaded ZIP instead of paging through the live listens API.

```bash
ytmusic-assistant 'Refresh ListenBrainz taste'
ytmusic-assistant 'Refresh taste from ListenBrainz'
ytmusic-assistant 'Refresh taste from the last 500 ListenBrainz tracks'
ytmusic-assistant 'Refresh taste from all my loved tracks on ListenBrainz'
ytmusic-assistant 'Refresh taste from all my hated tracks on ListenBrainz'
```

```bash
ytmusic-assistant --listenbrainz-file "$HOME/listenbrainz-history.zip" 'Refresh taste from ListenBrainz export'
```

Use `--dry-run` with any taste refresh to compute without saving. Status commands never refresh sources.

```bash
ytmusic-assistant 'Technical status' | jq '.tables[] | {table, status, stats}'
```

```bash
ytmusic-assistant 'Technical status' | jq '.tables[] | select(.table == "request_metrics") | .stats'
```

```bash
ytmusic-assistant 'Browse database request_metrics'
```

#### Browse cached audio metadata

```bash
ytmusic-assistant 'Browse database audio_tags'
```

#### Search all supported columns in an audio tag row

```bash
ytmusic-assistant 'Search database audio_tags Muse'
```

#### Search a specific metadata field

```bash
ytmusic-assistant 'Search database audio_tags artist:Muse'
ytmusic-assistant 'Search database audio_tags album:Absolution'
ytmusic-assistant 'Search database audio_tags genre:Alternative Rock'
ytmusic-assistant 'Search database audio_tags title:Sunburn'
ytmusic-assistant 'Search database audio_tags date:2003'
```

#### Browse genre classifications and classification evidence

```bash
ytmusic-assistant 'Browse database genres'
ytmusic-assistant 'Search database genres genre:Rock'
ytmusic-assistant 'Browse database genre_evidence'
ytmusic-assistant 'Search database genre_evidence confidence:catalogue'
```

#### Browse cached release years

```bash
ytmusic-assistant 'Browse database release_years'
ytmusic-assistant 'Search database release_years year:1999'
```

#### Page through results

```bash
ytmusic-assistant --db-limit 10 'Search database audio_tags artist:Muse'
ytmusic-assistant --db-limit 10 --db-offset 10 'Search database audio_tags artist:Muse'
```

#### Filter database results with jq

```bash
ytmusic-assistant 'Inspect databases' | jq '.tables[] | {table, status, row_count}'
```

```bash
ytmusic-assistant 'Search database audio_tags artist:Muse' | jq -r '.rows[] | .title'
```

```bash
ytmusic-assistant --db-limit 100 'Browse database audio_tags' | jq '{count, has_more, next_offset}'
```

Standalone database commands emit one JSON document only on stdout, except explicit `Show ... status` reports; diagnostics go to stderr. Missing caches have explicit status fields; empty searches return an empty `rows` array. Use `jq` optionally for filtering and formatting.

These deterministic commands open existing caches read-only, with no authentication, local inference or filesystem rescan. The optional pagination flags require a standalone database command. Queries are literal case-insensitive Unicode substring matches, not SQL or regular expressions. See [SQLite cache inspector](library.md#sqlite-cache-inspector) for table names, output format and limitations.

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
make install UPDATE=0
make install-current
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

`make install` clears the terminal and pulls with fast-forward only before running the installer; `UPDATE=0` or `make install-current` skips the pull. `make update` installs from the current checkout; run `git pull --ff-only` separately if desired. See [Makefile shortcuts](development.md#makefile-shortcuts) for descriptions.

### Application environment variables

#### Select a model for this invocation

```bash
YTMUSIC_MODEL="$HOME/models/model.gguf" ytmusic-assistant --dry-run 'Create a Top 20 Rock playlist'
```

#### Connect to an already-running local server

```bash
YTMUSIC_LLAMA_SERVER=http://127.0.0.1:8080 ytmusic-assistant --backend server --dry-run 'Create a Top 20 Rock playlist'
```

#### Add a model discovery location (when no explicit/configured model takes precedence)

```bash
HF_HOME="$HOME/.cache/huggingface" ytmusic-assistant --dry-run 'Create a Top 20 Rock playlist'
```

#### Use an alternative config directory containing a prepared browser.json

```bash
XDG_CONFIG_HOME="$HOME/.config" ytmusic-assistant 'List all playlists'
```

Use [Configuration files](configuration.md#configuration-files) for persistent settings. Some downloader helpers still use their documented fixed home-directory paths.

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

### Prepare runtime only (for packaged installations)

```bash
bash install.sh --runtime-only --skip-system --dry-run
```

### Build release packages locally

```bash
make release-build
```

### Debian package setup

```bash
ytmusic-assistant-setup --help
```

### Documentation Makefile targets

```bash
make docs-deps
make docs-deps PYTHON=python3.12
make docs-build
make docs-serve
make docs-clean
```

See [Build and preview the documentation](development.md#build-and-preview-the-documentation). These targets are optional and do not install or run the music assistant. Documentation dependencies are isolated in `.venv-docs/`; no activation or system pip installation is required.

### Download missing library artwork

#### Preview artwork destinations without provider requests

```bash
ytmusic-assistant --download-artwork --dry-run
```

#### Download missing album and artist images

```bash
ytmusic-assistant --download-artwork
```

#### Apply without confirmation

```bash
ytmusic-assistant --download-artwork --yes
```

See [artwork maintenance](library.md#download-missing-artwork) for identity matching, persistent image caching and provider limitations.

#### Personalize catalogue recommendations

Refresh the loved/recent and Limusic taste profiles using the commands above, then use an ordinary themed playlist request:

```bash
ytmusic-assistant --dry-run 'Create a Top 30 Alternative Rock playlist'
```

The local model uses cached taste hints, with explicit Last.fm loved tracks prioritized over playback evidence. ListenBrainz hated tracks and Limusic cached disliked songs are strong negative hints for optional recommendations. Artists receive a softer 5% penalty per distinct disliked song, capped at 25%; use the strongest source penalty rather than summing overlapping dislikes. The model receives these bounded hints, not an artist exclusion list. Explicit positive song preferences outweigh artist penalties, and explicit source and theme constraints still apply. Refresh Limusic and ListenBrainz taste to populate the new artist evidence; no new history request occurs during curation. Last.fm has no supported explicit dislike collection, and ListenBrainz history exports alone contain no verified dislike feedback.

### Calendar listening reports

```bash
ytmusic-assistant 'Export weekly stats website for 2026-W48 from Last.fm'
ytmusic-assistant 'Export monthly stats website for 2026-11 from Limusic'
ytmusic-assistant 'Export yearly stats website for 2025 from Last.fm'
```

```bash
ytmusic-assistant --stats-timezone Europe/Amsterdam --stats-output "$HOME/listening-november.html" 'Export monthly stats website for 2026-11 from Last.fm'
ytmusic-assistant --lastfm-file "$HOME/lastfm-history.csv" 'Export monthly stats website from Last.fm'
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

Omit the period for the last completed calendar week, month or year. HTML reports read the selected period and preceding period directly, need no YouTube Music authentication or local AI, and are private offline files. Use `--dry-run` to read and summarize without creating output. See [calendar listening reports](library.md#calendar-listening-reports).

### Listening reports overview

```bash
ytmusic-assistant 'Export stats overview website'
```

Open the printed `index.html` path to browse and compare existing weekly, monthly and yearly reports. The index is also automatically rebuilt after successful report exports in the same directory, including all-month batches. Reports are grouped by period, newest first, with source, timezone, coverage, play count, unique artists/albums/tracks, active days, recorded duration where available and previous-period artist overlap. Columns have visible separators and alternating backgrounds, with right-aligned numeric headers and values. Each table scrolls within its own keyboard-accessible region and retains sticky column headers; print layouts repeat headers. Links open each report, with an additional link for opening it in a separate tab. New reports link back to the index; previously exported reports remain unmodified. Counts from different sources may overlap and are not summed; compare like periods and timezones and account for partial periods and incomplete coverage.

The default directory is `$XDG_CONFIG_HOME/ytmusic-assistant/stats/` (or `~/.config/ytmusic-assistant/stats/`). To rebuild an overview of reports saved in a custom directory:

```bash
ytmusic-assistant --stats-output "$HOME/listening-reports" 'Export stats overview website'
```

The index scans regular HTML files in the chosen directory only, including legacy reports and taste tag clouds with custom filenames. Only the current managed taste cloud (or newest legacy export when none is managed) appears in a dedicated section with its cached profile count. New cloud exports automatically refresh the index in their output directory, unless an unrelated index prevents replacement. An explicit overview rebuild selects a link without modifying or deleting existing clouds. It does not traverse subdirectories, follow file symlinks, import unrelated HTML or request live listening history. It replaces only its own marked generated index, never individual reports or an unrelated `index.html`. Use `--dry-run` to preview without writing and `--json` for the structured overview path, calendar-report count and separate `taste_clouds` count. No authentication, local inference or external resources are needed.

## Local MP3 copy and sync

The installed main tool copies missing audio files as MP3 to any explicit existing local or mounted destination directory. It preserves the relative directory structure and existing files, uses no YouTube Music authentication or local AI, and does not create a persistent inventory.

```bash
ytmusic-assistant --sync-mp3 --destination /media/usb/Music --dry-run
ytmusic-assistant --copy-mp3 --source ~/Music --destination /media/usb/Music --workers 16 --yes
ytmusic-assistant --destination /mnt/fritz-nas/Kingston --require-smb 'Copy music as MP3'
ytmusic-assistant --json --sync-mp3 --destination /media/usb/Music --quality 0 --dry-run
```

| Option | Meaning |
| --- | --- |
| `--sync-mp3`, `--copy-mp3` | Add missing MP3 files; also accepts the text commands Copy MP3, Sync MP3, Copy music as MP3 and Sync music as MP3 |
| `--source DIR` | Source directory (default ~/Music) |
| `--destination DIR` | Required existing destination directory; cannot overlap source |
| `--workers N`, `-j N` | 1–1024 concurrent jobs, default available CPU cores (maximum 1024) |
| `--quality N` | LAME VBR quality 0–9, default 2 |
| `--require-smb` | Require an SMB/GVFS destination mount, recommended for NAS synchronization |

Normal confirmation, `--yes`, `--dry-run`, progress options and `--json` apply. JSON includes an `mp3_sync` result with source, destination, preview/cancelled flags and missing, copied, existing and failed counts. MP3 copy options cannot be combined with unrelated commands. Existing destination files are not updated or deleted. Re-running after interruption skips completed files. A generic explicit destination may be an ordinary local directory; use `--require-smb` when it must be a NAS mount.

## Standalone FRITZ!NAS sync

From the repository checkout, run `python3 sync_mp3.py --help` for all options.
Case-only MP3 filename conflicts are disambiguated with deterministic suffixes; existing files are preserved. Ambiguous existing destination aliases and unresolved mixed-format source conflicts are reported. Mount the NAS first; see [FRITZ!NAS MP3 sync](library.md#fritznas-mp3-sync) for setup, all options and examples.

```bash
python3 sync_mp3.py --dry-run
python3 sync_mp3.py --yes
python3 sync_mp3.py --workers 1024 --yes
```

`--workers` (alias `-j`) accepts 1–1024 concurrent conversion/transfer/publication jobs; the default is the number of logical CPU cores available to the process (respecting Linux CPU affinity), capped at 1024. Actual concurrency is subject to available system and NAS resources.

### Delete local artist songs or playlists

Preview a specific artist's local audio:

```bash
ytmusic-assistant 'Delete all songs by ARTIST' --dry-run
```

Quarantine matching songs after confirmation:

```bash
ytmusic-assistant 'Delete all ARTIST songs'
```

Artist matching uses exact normalized performer credits (including semicolon-separated collaborators), with a conservative canonical artist/album filesystem fallback only when the embedded performer is missing. Writable local M3U/M3U8 playlists lose only matching entries; originals are backed up in the quarantine. Linked, non-owned, changed or otherwise unsafe files and protected playlist references are retained. Quarantines are private sibling directories named `~/.ytmusic-deleted-*`, with `audio/` and `playlists/` subtrees. Restore manually; disk space is not freed by quarantine.

Preview or remove a uniquely named local playlist without removing any audio:

```bash
ytmusic-assistant 'Delete local playlist "Playlist name"' --dry-run
ytmusic-assistant 'Delete playlist "Playlist name"'
```

If several local manifests share a title, specify the exact library-relative filename. The manifest is retained in `~/.ytmusic-deleted-playlist-*`. Neither command modifies YouTube Music, Spotify, Last.fm, ListenBrainz or Limusic databases/playlists. Stop external library writers first. Both accept `--yes` and `--json`; approved deletion scope is preserved on `--resume`. Use the original command with `--dry-run` for a fresh read-only preview.

### Remove disliked songs

Preview tracks explicitly disliked in either Limusic or ListenBrainz:

```sh
ytmusic-assistant 'Remove disliked songs' --dry-run
```

```sh
ytmusic-assistant 'Remove disliked songs from Limusic' --dry-run
ytmusic-assistant 'Remove disliked songs from Limusic'
```

```sh
ytmusic-assistant 'Remove disliked songs from ListenBrainz' --dry-run
ytmusic-assistant 'Remove disliked songs from ListenBrainz'
```

```sh
ytmusic-assistant 'Remove disliked songs from YouTube Music' --dry-run
```

If the live YouTube Music protection check fails, the normal command stops without moving audio. To intentionally limit protection to local playlists, Limusic and ListenBrainz, use:

```sh
ytmusic-assistant 'Remove disliked songs without YouTube Music' --dry-run
```

```sh
ytmusic-assistant 'Remove disliked songs from Limusic without YouTube Music'
```

The suffix also works with `from ListenBrainz`. Live YouTube Music liked songs and saved playlists will not be checked; tracks protected only by those online records may qualify. The command warns explicitly and preserves the narrower scope on resume. It does not silently bypass an unavailable service; other configured evidence failures still stop the run.

Only explicit, unambiguous title/performer matches with compatible album evidence qualify, not ordinary orphan files or artist penalties. The default uses either Limusic or ListenBrainz; the optional source restricts negative evidence. Known positive feedback and playlist references from all configured sources protect files, including local album manifests; referenced tracks and multiply linked files remain untouched. Limusic ratings are cached at playback, not current complete feedback, and YouTube Music history/library ratings have partial coverage. Last.fm does not expose a supported dislike collection. The command uses the same recoverable quarantine, confirmation, revalidation, private auth and database options, and exclusive scoped resume as orphan cleanup. No playlists, feedback or external player databases are changed. `--json` exposes `disliked_cleanup` counts and the selected source. Use `--dry-run` before moving files.

### Remove orphan files

```sh
ytmusic-assistant 'Remove orphan files' --dry-run
```

```sh
ytmusic-assistant --remove-orphan-files
```

Scans `~/Music` using fresh or revalidated audio tags and local M3U/M3U8 files. A track with a known title/artist, no album evidence and no known playlist reference is a candidate. Explicit YouTube Music, ListenBrainz and cached Limusic dislikes can also qualify when title/credit and available album evidence match an unambiguous local track. Known playlist references and positive feedback take precedence. With the existing private browser authentication (`--auth PATH` or the default `browser.json`), cleanup reads explicit `DISLIKE`/`LIKE` ratings from available YouTube Music history and library rows, checks liked songs and saved library playlists, and rejects ambiguous recording IDs, conflicting ratings or release matches. YouTube Music does not expose a complete dislike collection through ytmusicapi: missing and `INDIFFERENT` ratings are never dislikes. An absent default auth file skips live YouTube Music; a configured but unsafe or failing auth source stops cleanup. No account data or playlists are modified. Limusic uses its default local database or `--limusic-db PATH`; its ratings are playback-time snapshots, not a current complete dislike list. The local database does not guarantee complete remote playlist membership, and playlists outside the library are not scanned. Last.fm does not supply a supported explicit dislike collection. No negative feedback is inferred from absence of plays or likes.

The preview lists paths, reasons and byte sizes. Confirmation (or `--yes`) moves candidates into a private sibling directory named `~/.ytmusic-orphans-*`, preserving library-relative paths. Restore manually from this directory; the command does not permanently delete audio or free its disk space. Cross-filesystem moves are refused. Uncertain metadata, unsafe files and unreadable manifests are protected; configured provider failures stop cleanup before moves. Rechecks use fresh audio metadata, local references and renewed provider feedback; a saved operation retains its original authentication path, not credentials. The preview and JSON distinguish `youtube-music-dislike` candidates and whether live YouTube Music was checked. Stop external library writers while running. `--json` exposes counts and the quarantine path; `--resume` rechecks the approved scope and asks again. `--dry-run` does not create a quarantine or modify audio/cache data.

WebM/Matroska metadata and genre repairs allow FFmpeg to regenerate a container-level encoder only when its EBML `MuxingApp` origin can be verified in the original and staged files (including recognized redundant muxer-version tags). This works for previously unrecognized muxer identifiers without treating arbitrary encoder credits as bookkeeping. Ambiguous or malformed container metadata remains protected. Other encoder credits, musical tags, stream properties and chapters remain protected; media stream hashes must still match. A failed preservation check now identifies the differing field names without printing embedded values, and leaves the original audio unchanged.

The interactive terminal uses the former graph area for the final inverted command summary, with elapsed time and exit code, and a complete list of phase benchmarks. Benchmarks report actual elapsed wall-clock seconds, including idle time, and fresh counted work units and average units/minute when the phase has a designated or exactly named counting scope. Restored skips, phases not reached and interrupted/incomplete active phases are identified without invented times; repeated phase visits accumulate. Phase benchmarks show peak measured full-interval throughput when available and duration bars proportional to total measured phase time (not completion percentages). Short phases without a full sample have no fabricated peak. For operations without a declared plan, direct command scopes are timed. The collection and taste statistics retain their live layout, row priorities, cached counts, consumption, prose and weighted tags wherever they fit. When the graph is disabled, the full-width statistics remain above the summary; if statistics are absent or do not fit, the summary uses the full width. All benchmark and log rows remain available in normal terminal scrollback, even if the report exceeds the viewport, and the full chronological RFC 5424 log (stdout and stderr) is printed beneath the compact dashboard on stdout. For example, `<12>1 2026-01-01T12:00:00.000000Z - ytmusic-assistant 1234 stderr - Warning: example` denotes a warning. The log starts with the music request (`Request: be my dj`), also in plain and JSON mode on stderr, except for local database and status commands; check it before sharing a log, since requests can contain names or file paths. There is no separate final stderr section or persistent syslog file; the log is local stdout output, not transmitted to a syslog daemon. Plain, redirected, `--no-progress`, JSON and native database output retain their original semantics. In an interactive shell each finished command emits its pending log records; native database JSON results flush prior human records first, so none are repeated at session exit.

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

### Delete duplicate YouTube Music playlists

```bash
ytmusic-assistant 'Delete duplicate playlists' --dry-run
ytmusic-assistant --duplicate-playlist-tolerance 5 'Delete duplicate playlists' --dry-run
ytmusic-assistant 'Delete duplicate playlists'
```

Playlist titles are not used for duplicate comparison. A playlist is redundant when all its track occurrences are contained in a more complete playlist, regardless of order. In addition, near-duplicates may have up to three unmatched tracks in total across their endings: this fuzzy match requires at least five identical leading tracks in the same order, and all differences must be confined to the trailing portions of both playlists. Interior differences are never tolerated. Set `--duplicate-playlist-tolerance N` to change the total trailing difference limit (0–20; default 3; 0 disables fuzzy matching). The longer playlist is retained, with the earliest library entry breaking ties; therefore a tolerated tail difference may mean that a few unique ending tracks in the shorter playlist are discarded. Repeated tracks are compared by occurrence count for strict containment. The command skips system playlists and copies explicitly marked as not owned by the account. Ownership is taken from the library listing (`owned`); it does not rely on an `isEditable` field in `get_playlist()`. The command confirms by default, rechecks ownership and the exact track sequences before every deletion, and verifies each result. An unreadable playlist includes its ID and last read-failure reason in diagnostics. An incomplete scan excludes unreadable playlists from comparison but still deletes verified candidates found among readable, owned playlists; every candidate is rechecked against fresh playlist contents and ownership before deletion. The command emits an `INCOMPLETE` warning and summary explaining that unreadable playlists may contain a more complete copy, and sets `incomplete: true` in JSON. Dry-run previews the readable candidates without deleting them.